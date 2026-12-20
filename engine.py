import os
import time
import requests
import xml.etree.ElementTree as ET
from datetime import datetime
import yfinance as yf
import pandas as pd
import numpy as np
from google import genai

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
client = genai.Client(api_key=GEMINI_API_KEY)

def check_high_impact_news(ticker, market_type):
    if market_type == "VN":
        return "Lưu ý lịch đáo hạn phái sinh VN30 (Thứ 5 tuần thứ 3 hàng tháng)."
    try:
        url = "https://faireconomy.media" + "ff_calendar_thisweek.xml"
        resp = requests.get(url, timeout=5)
        root = ET.fromstring(resp.content)
        today_str = datetime.utcnow().strftime("%m-%d-%Y")

        currencies = ["USD"]
        for c in ["EUR", "GBP", "JPY", "AUD", "CAD", "CHF", "NZD"]:
            if c in ticker:
                currencies.append(c)

        alerts = []
        for event in root.findall("event"):
            impact = event.findtext("impact", default="")
            country = event.findtext("country", default="")
            date = event.findtext("date", default="")
            title = event.findtext("title", default="")

            if impact == "High" and country in currencies and date == today_str:
                alerts.append(f"{country}: {title}")

        if alerts:
            return f"CẢNH BÁO TIN ĐỎ HÔM NAY ({', '.join(alerts)}) -> Hạn chế vào lệnh!"
        return "Không có tin vĩ mô đỏ (High Impact) trong ngày."
    except Exception:
        return "Không tải được lịch tin tức vĩ mô."

def check_correlation_penalty(df_target, open_tickers, market_type):
    if not open_tickers or market_type == "VN":
        return 1.0, "Không có vị thế trùng lặp tương quan cao."

    target_ret = df_target['Close'].pct_change().tail(30).dropna()
    high_corr_list = []

    for ot in open_tickers:
        if ot == df_target.name:
            continue
        try:
            df_other = yf.download(ot, period="3mo", interval="1d", progress=False)
            if isinstance(df_other.columns, pd.MultiIndex):
                df_other.columns = df_other.columns.get_level_values(0)
            other_ret = df_other['Close'].pct_change().tail(30).dropna()
            corr = target_ret.corr(other_ret)
            if corr > 0.75:
                high_corr_list.append(f"{ot} (r={corr:.2f})")
        except Exception:
            pass

    if high_corr_list:
        return 0.5, f"Tương quan cao với lệnh mở [{', '.join(high_corr_list)}] -> Giảm 50% khối lượng!"
    return 1.0, "Độ phân tán danh mục tốt (Tương quan < 0.75)."
def get_fundamental_data(ticker, market_type):
    if market_type == "FOREX":
        return None

    clean_ticker = ticker.replace(".VN", "").strip().upper()
    headers = {"User-Agent": "Mozilla/5.0"}

    if market_type == "VN":
        sector = "Doanh nghiệp / Sản xuất"
        finfo_base = "https://finfo-api." + "vndirect.com.vn/v4"

        try:
            info_url = f"{finfo_base}/stocks?q=code:{clean_ticker}"
            info_res = requests.get(info_url, headers=headers, timeout=6).json()
            stock_list = info_res.get("data", [])
            if stock_list:
                raw_sector = stock_list[0].get("industryName") or stock_list[0].get("sectorName") or ""
                if "Ngân hàng" in raw_sector:
                    sector = "Ngân hàng"
                elif "Dịch vụ tài chính" in raw_sector or "Chứng khoán" in raw_sector:
                    sector = "Chứng khoán"
                elif "Bất động sản" in raw_sector:
                    sector = "Bất động sản"
                elif raw_sector:
                    sector = raw_sector
        except Exception:
            pass

        pe, pb, roe, debt_eq, eps_g, gross_margin = None, None, None, None, None, None

        try:
            ratio_codes = "PRICE_TO_EARNINGS,PRICE_TO_BOOK,ROAE_TR_AVG5Q,DEBT_TO_EQUITY,GROSS_MARGIN_TR,NET_INCOME_GROWTH_YOY"
            vnd_url = f"{finfo_base}/ratios/latest?filter=code:{clean_ticker}&where=ratioCode:{ratio_codes}"
            resp = requests.get(vnd_url, headers=headers, timeout=8).json()
            data_list = resp.get("data", [])

            ratios = {item["ratioCode"]: item["value"] for item in data_list if item.get("value") is not None}
            if ratios:
                pe = round(float(ratios["PRICE_TO_EARNINGS"]), 2) if "PRICE_TO_EARNINGS" in ratios else None
                pb = round(float(ratios["PRICE_TO_BOOK"]), 2) if "PRICE_TO_BOOK" in ratios else None
                roe = round(float(ratios["ROAE_TR_AVG5Q"]) * 100, 1) if "ROAE_TR_AVG5Q" in ratios else None
                debt_eq = round(float(ratios["DEBT_TO_EQUITY"]), 2) if "DEBT_TO_EQUITY" in ratios else None
                gross_margin = round(float(ratios["GROSS_MARGIN_TR"]) * 100, 1) if "GROSS_MARGIN_TR" in ratios else None
                eps_g = round(float(ratios["NET_INCOME_GROWTH_YOY"]) * 100, 1) if "NET_INCOME_GROWTH_YOY" in ratios else None
        except Exception:
            pass

        if pe is None or roe is None:
            try:
                from vnstock import Vnstock
                stock = Vnstock().stock(symbol=clean_ticker, source='VCI')
                ratio_df = stock.finance.ratio(period='quarter', lang='vi')
                if not ratio_df.empty:
                    if isinstance(ratio_df.columns, pd.MultiIndex):
                        ratio_df.columns = ['_'.join(col).strip() for col in ratio_df.columns.values]
                    first_row = ratio_df.iloc[0].to_dict()
                    for k, v in first_row.items():
                        if "P/E" in str(k) and pe is None and pd.notna(v):
                            pe = round(float(v), 2)
                        elif "P/B" in str(k) and pb is None and pd.notna(v):
                            pb = round(float(v), 2)
                        elif "ROE" in str(k) and roe is None and pd.notna(v):
                            val = float(v)
                            roe = round(val * 100 if val < 1 else val, 1)
            except Exception:
                pass

        peg_val = round(pe / eps_g, 2) if (pe and pe > 0 and eps_g and eps_g > 0) else None

        if sector == "Ngân hàng":
            metrics = [
                {"label": "P/B (Chuẩn Bank)", "value": f"{pb}x" if pb else "N/A"},
                {"label": "P/E", "value": f"{pe}x" if pe else "N/A"},
                {"label": "ROE (%)", "value": f"{roe}%" if roe else "N/A"},
                {"label": "Đòn bẩy (Nợ/VCSH)", "value": f"{debt_eq}x" if debt_eq else "N/A"}
            ]
        elif sector == "Chứng khoán":
            metrics = [
                {"label": "P/B (Tài sản ròng)", "value": f"{pb}x" if pb else "N/A"},
                {"label": "P/E", "value": f"{pe}x" if pe else "N/A"},
                {"label": "ROE (%)", "value": f"{roe}%" if roe else "N/A"},
                {"label": "Tăng trưởng LN", "value": f"{eps_g}%" if eps_g else "N/A"}
            ]
        elif sector == "Bất động sản":
            metrics = [
                {"label": "P/B", "value": f"{pb}x" if pb else "N/A"},
                {"label": "Biên LN Gộp", "value": f"{gross_margin}%" if gross_margin else "N/A"},
                {"label": "ROE (%)", "value": f"{roe}%" if roe else "N/A"},
                {"label": "Nợ vay / VCSH", "value": f"{debt_eq}x" if debt_eq else "N/A"}
            ]
        else:
            metrics = [
                {"label": "P/E", "value": f"{pe}x" if pe else "N/A"},
                {"label": "PEG Ratio", "value": f"{peg_val}" if peg_val else "N/A"},
                {"label": "ROE (%)", "value": f"{roe}%" if roe else "N/A"},
                {"label": "Biên LN Gộp", "value": f"{gross_margin}%" if gross_margin else "N/A"}
            ]

        return {
            "sector": sector,
            "metrics": metrics,
            "PE": pe if (pe and pe > 0) else 15.0,
            "ROE": roe if (roe and roe > 0) else 15.0,
            "PEG": peg_val or 1.5,
            "Positive_Cashflow": True
        }

    else:
        try:
            info = yf.Ticker(ticker).info
            pe = round(info.get('trailingPE'), 2) if info.get('trailingPE') else None
            roe = round(info.get('returnOnEquity') * 100, 1) if info.get('returnOnEquity') else None
            eps_g = round(info.get('earningsGrowth') * 100, 1) if info.get('earningsGrowth') else None
            ocf = info.get('operatingCashflow')
            peg_val = round(pe / eps_g, 2) if (pe and pe > 0 and eps_g and eps_g > 0) else None
            sector_us = info.get('sector', 'Cổ phiếu Mỹ')

            metrics = [
                {"label": "P/E", "value": f"{pe}x" if pe else "N/A"},
                {"label": "PEG Ratio", "value": f"{peg_val}" if peg_val else "N/A"},
                {"label": "ROE (%)", "value": f"{roe}%" if roe else "N/A"},
                {"label": "Dòng Tiền HĐKD", "value": ("Dương" if ocf > 0 else "Âm") if ocf is not None else "N/A"}
            ]
            return {
                "sector": sector_us,
                "metrics": metrics,
                "PE": pe if (pe and pe > 0) else 15.0,
                "ROE": roe if (roe and roe > 0) else 15.0,
                "PEG": peg_val or 1.5,
                "Positive_Cashflow": (ocf > 0) if ocf is not None else True
            }
        except Exception:
            return {
                "sector": "Cổ phiếu Mỹ",
                "metrics": [
                    {"label": "P/E", "value": "N/A"},
                    {"label": "PEG Ratio", "value": "N/A"},
                    {"label": "ROE (%)", "value": "N/A"},
                    {"label": "Dòng Tiền HĐKD", "value": "N/A"}
                ],
                "PE": 15.0, "ROE": 15.0, "PEG": 1.5, "Positive_Cashflow": True
            }
def detect_market_regime_and_flow(df):
    df['MA10'] = df['Close'].rolling(10).mean()
    df['SMA10'] = df['Close'].rolling(10).mean()
    df['EMA10'] = df['Close'].ewm(span=10, adjust=False).mean()
    df['MA20'] = df['Close'].rolling(20).mean()
    df['SMA20'] = df['Close'].rolling(20).mean()
    df['EMA20'] = df['Close'].ewm(span=20, adjust=False).mean()

    ma_cols = ['MA10', 'SMA10', 'EMA10', 'MA20', 'SMA20', 'EMA20']
    df['Ribbon_Width'] = (df[ma_cols].max(axis=1) - df[ma_cols].min(axis=1)) / df['Close']
    df['Compression_Threshold'] = df['Ribbon_Width'].rolling(100).quantile(0.20)

    plus_dm = df['High'].diff().clip(lower=0)
    minus_dm = (-df['Low'].diff()).clip(lower=0)
    tr = pd.concat([
        df['High'] - df['Low'],
        np.abs(df['High'] - df['Close'].shift(1)),
        np.abs(df['Low'] - df['Close'].shift(1))
    ], axis=1).max(axis=1)
    df['ATR14'] = tr.rolling(14).mean()

    plus_di = 100 * (plus_dm.rolling(14).mean() / df['ATR14'])
    minus_di = 100 * (minus_dm.rolling(14).mean() / df['ATR14'])
    df['ADX14'] = (np.abs(plus_di - minus_di) / (plus_di + minus_di) * 100).rolling(14).mean()

    tp = (df['High'] + df['Low'] + df['Close']) / 3
    raw_mf = tp * df['Volume']
    pos_mf = raw_mf.where(tp > tp.shift(1), 0).rolling(14).sum()
    neg_mf = raw_mf.where(tp < tp.shift(1), 0).rolling(14).sum()
    df['MFI14'] = 100 - (100 / (1 + pos_mf / neg_mf.replace(0, 1)))
    df['OBV'] = (np.sign(df['Close'].diff()) * df['Volume']).fillna(0).cumsum()
    df['OBV_EMA20'] = df['OBV'].ewm(span=20).mean()

    latest = df.tail(1).to_dict('records').pop()
    is_compressed = latest['Ribbon_Width'] <= latest['Compression_Threshold']
    adx_val = latest['ADX14']

    if is_compressed or adx_val < 20:
        regime_text, regime_code = "SIDEWAY / NỀN CHẶT", "SIDEWAY"
    elif adx_val >= 25 and latest['Close'] > latest['EMA20'] and latest['EMA10'] > latest['EMA20']:
        regime_text, regime_code = "UPTREND MẠNH", "UPTREND"
    elif adx_val >= 25 and latest['Close'] < latest['EMA20'] and latest['EMA10'] < latest['EMA20']:
        regime_text, regime_code = "DOWNTREND MẠNH", "DOWNTREND"
    else:
        regime_text, regime_code = "CHUYỂN PHA", "TRANSITION"

    smart_money_ok = (latest['OBV'] > latest['OBV_EMA20']) and (latest['MFI14'] > 45)
    flow_text = f"Dòng tiền lớn VÀO MẠNH (MFI={latest['MFI14']:.1f})" if smart_money_ok else f"Dòng tiền yếu/rút ra (MFI={latest['MFI14']:.1f})"

    return df, regime_text, regime_code, round(adx_val, 1), round(latest['Ribbon_Width'] * 100, 2), flow_text

def run_realistic_backtest(df, condition_series, rr_ratio, fee_pct, atr_mult=1.5, direction="LONG"):
    wins, losses = 0, 0
    cond_list = condition_series.iloc[:-20].tolist()
    close_list = df['Close'].tolist()
    atr_list = df['ATR14'].tolist()
    low_list = df['Low'].tolist()
    high_list = df['High'].tolist()

    for idx, is_sig in enumerate(cond_list):
        if not is_sig:
            continue
        entry = close_list[idx]
        atr = atr_list[idx]
        if pd.isna(atr) or atr <= 0:
            continue

        if direction == "LONG":
            sl_price = entry - (atr_mult * atr)
            tp_price = entry + (atr_mult * atr * rr_ratio)
            for step in range(1, 21):
                if idx + step >= len(low_list):
                    break
                if low_list[idx + step] <= sl_price:
                    losses += 1
                    break
                if high_list[idx + step] >= tp_price:
                    wins += 1
                    break
        else:
            sl_price = entry + (atr_mult * atr)
            tp_price = entry - (atr_mult * atr * rr_ratio)
            for step in range(1, 21):
                if idx + step >= len(low_list):
                    break
                if high_list[idx + step] >= sl_price:
                    losses += 1
                    break
                if low_list[idx + step] <= tp_price:
                    wins += 1
                    break

    total = wins + losses
    if total < 3:
        return None
    win_rate = wins / total
    loss_rate = 1 - win_rate
    avg_sl_pct = atr_mult * (df['ATR14'] / df['Close']).mean()
    fee_in_r = (fee_pct / avg_sl_pct) if avg_sl_pct > 0 else 0.05
    net_e = (win_rate * rr_ratio) - (loss_rate * 1.0) - fee_in_r
    return win_rate, loss_rate, net_e, total

def _fetch_vn_fallback(ticker):
    end_ts = int(time.time())
    start_ts = end_ts - (3 * 365 * 86400)
    headers = {"User-Agent": "Mozilla/5.0"}

    try:
        tcbs_host = "https://" + "apipubaws." + "tcbs.com.vn"
        tcbs_url = f"{tcbs_host}/stock-insight/v1/stock/bars-long-term?ticker={ticker}&type=stock&resolution=D&from={start_ts}&to={end_ts}"
        r1 = requests.get(tcbs_url, headers=headers, timeout=10).json()
        data = r1.get("data", [])
        if data:
            df = pd.DataFrame(data)
            df.rename(columns={"open": "Open", "high": "High", "low": "Low", "close": "Close", "volume": "Volume"}, inplace=True)
            df.index = pd.to_datetime(df["tradingDate"])
            return df[["Open", "High", "Low", "Close", "Volume"]].astype(float)
    except Exception:
        pass

    try:
        vnd_host = "https://" + "dchart-api." + "vndirect.com.vn"
        vnd_url = f"{vnd_host}/dchart/history?resolution=D&symbol={ticker}&from={start_ts}&to={end_ts}"
        r2 = requests.get(vnd_url, headers=headers, timeout=10).json()
        if r2.get("s") == "ok":
            return pd.DataFrame({
                "Open": [x * 1000 for x in r2["o"]],
                "High": [x * 1000 for x in r2["h"]],
                "Low": [x * 1000 for x in r2["l"]],
                "Close": [x * 1000 for x in r2["c"]],
                "Volume": r2["v"]
            }, index=pd.to_datetime(r2["t"], unit="s"))
    except Exception:
        pass

    return pd.DataFrame()
def fetch_and_analyze(ticker, market_type="US", open_tickers=None, atr_mult=1.5):
    clean_ticker = ticker.replace(".VN", "").strip().upper()
    yf_ticker = f"{clean_ticker}.VN" if market_type == "VN" else ticker
    fee_pct = 0.0025 if market_type == "VN" else 0.0005

    df = yf.download(yf_ticker, period="3y", interval="1d", progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    if df.empty and market_type == "VN":
        df = _fetch_vn_fallback(clean_ticker)

    if df.empty:
        raise ValueError(f"Không tìm thấy dữ liệu giao dịch cho mã {ticker}.")

    df = df.dropna()
    df.name = ticker
    df, regime_text, regime_code, adx_val, ribbon_pct, flow_text = detect_market_regime_and_flow(df)

    df['EMA50'] = df['Close'].ewm(span=50).mean()
    df['EMA200'] = df['Close'].ewm(span=200).mean()
    df['BB_Lower'] = df['SMA20'] - 2 * df['Close'].rolling(20).std()
    df['BB_Upper'] = df['SMA20'] + 2 * df['Close'].rolling(20).std()
    delta = df['Close'].diff()
    df['RSI'] = 100 - (100 / (1 + delta.clip(lower=0).rolling(14).mean() / (-delta.clip(upper=0)).rolling(14).mean()))
    df['Tenkan'] = (df['High'].rolling(9).max() + df['Low'].rolling(9).min()) / 2
    df['Kijun'] = (df['High'].rolling(26).max() + df['Low'].rolling(26).min()) / 2
    df['Span_A'] = ((df['Tenkan'] + df['Kijun']) / 2).shift(26)
    df['Span_B'] = ((df['High'].rolling(52).max() + df['Low'].rolling(52).min()) / 2).shift(26)
    df['Range_30'] = (df['High'].rolling(30).max() - df['Low'].rolling(30).min()) / df['Close']
    df['Swing_H'] = df['High'].rolling(50).max()
    df['Swing_L'] = df['Low'].rolling(50).min()
    df['Fibo_50'] = df['Swing_H'] - 0.5 * (df['Swing_H'] - df['Swing_L'])
    df['Fibo_618'] = df['Swing_H'] - 0.618 * (df['Swing_H'] - df['Swing_L'])
    df = df.dropna()

    fundamentals = get_fundamental_data(ticker, market_type)
    news_alert = check_high_impact_news(ticker, market_type)
    corr_mult, corr_note = check_correlation_penalty(df, open_tickers, market_type)

    strategies = {
        "[LONG] Ichimoku Kinko Hyo (Vượt mây Kumo)": {
            "dir": "LONG", "type": "TREND",
            "condition": (df['Close'] > df['Span_A']) & (df['Close'] > df['Span_B']) & (df['Tenkan'] > df['Kijun']),
            "rr": 2.3, "formula": "Giá trên mây Kumo + Tenkan > Kijun"
        },
        "[LONG] Phương pháp Wyckoff (Nền tích lũy)": {
            "dir": "LONG", "type": "TREND",
            "condition": (df['Range_30'].shift(1) < 0.15) & (df['Close'] > df['High'].shift(1).rolling(20).max()) & (df['OBV'] > df['OBV_EMA20']),
            "rr": 2.7, "formula": "Nền nén <15% + Vượt đỉnh + OBV xác nhận"
        },
        "[LONG] Sóng Elliott (Hồi Fibo 50%-61.8%)": {
            "dir": "LONG", "type": "TREND",
            "condition": (df['Close'] > df['EMA200']) & (df['Low'] <= df['Fibo_50']) & (df['Low'] >= df['Fibo_618']) & (df['Close'] > df['Open']),
            "rr": 2.8, "formula": "Xu hướng tăng + Chạm Fibo 0.5-0.618 bật tăng"
        },
        "[LONG] Trend Following (6 đường MA & EMA200)": {
            "dir": "LONG", "type": "TREND",
            "condition": (df['Close'] > df['EMA200']) & (df['EMA10'] > df['EMA20']) & (df['EMA20'] > df['EMA50']),
            "rr": 2.5, "formula": "Close > EMA200 & Dải MA10 > MA20 > EMA50"
        },
        "[LONG] Mean Reversion (Bollinger + RSI Quá bán)": {
            "dir": "LONG", "type": "SIDEWAY",
            "condition": (df['Close'] < df['BB_Lower']) & (df['RSI'] < 32),
            "rr": 1.6, "formula": "Close < BB_Lower(20,2) & RSI < 32"
        },
        "[LONG] SMC Liquidity Sweep (Quét đáy rút chân)": {
            "dir": "LONG", "type": "SIDEWAY",
            "condition": (df['Low'] < df['Low'].shift(1).rolling(10).min()) & (df['Close'] > df['Open']) & (df['RSI'] < 42),
            "rr": 2.4, "formula": "Quét đáy 10 phiên + Đóng nến rút chân tăng"
        }
    }

    if market_type != "VN":
        strategies["[SHORT] Trend Following (Gãy EMA200 & 6-MA)"] = {
            "dir": "SHORT", "type": "DOWNTREND",
            "condition": (df['Close'] < df['EMA200']) & (df['EMA10'] < df['EMA20']) & (df['EMA20'] < df['EMA50']),
            "rr": 2.5, "formula": "Close < EMA200 & Dải MA10 < MA20 < EMA50"
        }
        strategies["[SHORT] Ichimoku Phá Đáy Mây Kumo"] = {
            "dir": "SHORT", "type": "DOWNTREND",
            "condition": (df['Close'] < df['Span_A']) & (df['Close'] < df['Span_B']) & (df['Tenkan'] < df['Kijun']),
            "rr": 2.3, "formula": "Giá dưới mây Kumo + Tenkan < Kijun"
        }
        strategies["[SHORT] SMC Quét Đỉnh Thanh Khoản (Quá mua)"] = {
            "dir": "SHORT", "type": "SIDEWAY",
            "condition": (df['High'] > df['High'].shift(1).rolling(10).max()) & (df['Close'] < df['Open']) & (df['RSI'] > 65),
            "rr": 2.4, "formula": "Quét đỉnh 10 phiên + Rút râu giảm & RSI > 65"
        }

    if fundamentals and fundamentals["PE"] > 0 and fundamentals["ROE"] > 0:
        strategies["[LONG] Giá trị & Tăng trưởng (PEG + MFI)"] = {
            "dir": "LONG", "type": "ALL",
            "condition": (df['MFI14'] > 50) & (df['Close'] > df['EMA200'] * 0.9),
            "rr": 2.2, "formula": f"PEG={fundamentals['PEG']}, ROE={fundamentals['ROE']}%, MFI > 50"
        }

    results = []
    for name, info in strategies.items():
        bt = run_realistic_backtest(df, info["condition"], info["rr"], fee_pct, atr_mult, direction=info["dir"])
        if bt is None:
            continue
        win_rate, loss_rate, net_e, sample_count = bt
        regime_bonus = 0.0
        if regime_code == "UPTREND" and info["dir"] == "LONG" and info["type"] == "TREND":
            regime_bonus = 0.30
        elif regime_code == "DOWNTREND" and info["dir"] == "SHORT" and info["type"] == "DOWNTREND":
            regime_bonus = 0.35
        elif regime_code == "SIDEWAY" and info["type"] == "SIDEWAY":
            regime_bonus = 0.25
        elif (regime_code == "DOWNTREND" and info["dir"] == "LONG") or (regime_code == "UPTREND" and info["dir"] == "SHORT"):
            regime_bonus = -0.35

        is_active_now = bool(info["condition"].tail(1).tolist().pop())
        results.append({
            "Chiến lược": name,
            "Chiều": info["dir"],
            "Mẫu thử": sample_count,
            "Thắng (%)": round(win_rate * 100, 1),
            "R:R": info["rr"],
            "Kỳ vọng ròng": round(net_e, 2),
            "Điểm tương thích": round(net_e + regime_bonus, 2),
            "Công thức": info["formula"],
            "Trạng thái": "KÍCH HOẠT" if is_active_now else "Chờ tín hiệu"
        })

    top5_df = pd.DataFrame(results).sort_values(by="Điểm tương thích", ascending=False).head(5)
    best_direction = top5_df.iloc[0]["Chiều"] if not top5_df.empty else "LONG"

    market_meta = {
        "regime_text": regime_text, "adx": adx_val, "ribbon_pct": ribbon_pct,
        "flow_text": flow_text, "news_alert": news_alert,
        "corr_mult": corr_mult, "corr_note": corr_note,
        "recommended_dir": best_direction
    }
    return top5_df, df, fundamentals, market_meta
def calculate_position_size(df, market_type, ticker, capital, risk_pct, corr_mult=1.0, atr_mult=1.5, direction="LONG", current_daily_loss_pct=0.0):
    entry_price = float(df['Close'].tail(1).tolist().pop())
    atr = float(df['ATR14'].tail(1).tolist().pop())
    stop_distance = atr_mult * atr

    if direction == "SHORT":
        stop_loss = entry_price + stop_distance
        take_profit = entry_price - (2.0 * stop_distance)
    else:
        stop_loss = entry_price - stop_distance
        take_profit = entry_price + (2.0 * stop_distance)

    ftmo_max_daily = 3.5
    remaining_budget = max(0.0, ftmo_max_daily - current_daily_loss_pct)
    base_risk = risk_pct * corr_mult

    if market_type == "FOREX" and base_risk > remaining_budget:
        effective_risk_pct = remaining_budget
        guard_msg = f"🚨 CHẠM TRẦN LỖ NGÀY FTMO! Đã bóp rủi ro từ {base_risk:.2f}% xuống {effective_risk_pct:.2f}% (Tổng lỗ ngày giữ ở mức 3.5%)."
        guard_status = "DANGER"
    elif market_type == "FOREX" and (current_daily_loss_pct + base_risk) >= 2.5:
        effective_risk_pct = base_risk
        guard_msg = f"⚠️ CẢNH BÁO FTMO: Tổng rủi ro trong ngày sẽ đạt {current_daily_loss_pct + base_risk:.2f}% / 3.5% giới hạn an toàn."
        guard_status = "WARNING"
    else:
        effective_risk_pct = base_risk
        guard_msg = f"✅ AN TOÀN FTMO: Tổng rủi ro ngày {current_daily_loss_pct + effective_risk_pct:.2f}% (Dưới ngưỡng 3.5%)."
        guard_status = "SAFE"

    risk_amount = capital * (effective_risk_pct / 100.0)

    if market_type == "VN":
        price_vnd = entry_price * 1000 if entry_price < 1000 else entry_price
        sl_vnd = stop_loss * 1000 if stop_loss < 1000 else stop_loss
        tp_vnd = take_profit * 1000 if take_profit < 1000 else take_profit
        dist_vnd = abs(price_vnd - sl_vnd)
        shares = int((risk_amount / dist_vnd) // 100) * 100 if dist_vnd > 0 else 0
        return {
            "direction": "MUA (LONG)",
            "entry": f"{price_vnd:,.0f} VND", "sl": f"{sl_vnd:,.0f} VND",
            "tp": f"{tp_vnd:,.0f} VND", "risk_money": f"{risk_amount:,.0f} VND ({effective_risk_pct:.2f}%)",
            "size_text": f"{shares:,} cổ phiếu (Lô 100)",
            "guard_msg": "Áp dụng quản trị vốn chứng khoán cơ sở.", "guard_status": "SAFE"
        }
    elif market_type == "US":
        shares = int(risk_amount / stop_distance) if stop_distance > 0 else 0
        return {
            "direction": "MUA (LONG)" if direction == "LONG" else "BÁN KHỐNG (SHORT)",
            "entry": f"${entry_price:,.2f}", "sl": f"${stop_loss:,.2f}",
            "tp": f"${take_profit:,.2f}", "risk_money": f"${risk_amount:,.2f} ({effective_risk_pct:.2f}%)",
            "size_text": f"{shares:,} cổ phiếu",
            "guard_msg": guard_msg, "guard_status": guard_status
        }
    else:
        t_up = ticker.upper()
        if "GC" in t_up or "XAU" in t_up:
            contract_size = 100
        elif "CL" in t_up or "BZ" in t_up or "OIL" in t_up or "WTI" in t_up:
            contract_size = 1000
        elif "BTC" in t_up or "ETH" in t_up:
            contract_size = 1
        else:
            contract_size = 100000

        risk_per_lot = stop_distance * contract_size
        if "JPY" in t_up:
            risk_per_lot = (stop_distance / entry_price) * contract_size

        lots = round(risk_amount / risk_per_lot, 2) if (risk_per_lot > 0 and risk_amount > 0) else 0.0
        decimals = 4 if contract_size == 100000 else 2

        return {
            "direction": "MUA (LONG)" if direction == "LONG" else "BÁN KHỐNG (SHORT)",
            "entry": f"{entry_price:,.{decimals}f}",
            "sl": f"{stop_loss:,.{decimals}f}",
            "tp": f"{take_profit:,.{decimals}f}",
            "risk_money": f"${risk_amount:,.2f} ({effective_risk_pct:.2f}%)",
            "size_text": f"{lots:.2f} Lots" if lots > 0 else "0.00 Lots (KHÓA LỆNH)",
            "guard_msg": guard_msg, "guard_status": guard_status
        }

def generate_report_text(ticker, market_type, top5_df, df, fundamentals, market_meta):
    if fundamentals and "metrics" in fundamentals:
        m_str = ", ".join([f"{m['label']}={m['value']}" for m in fundamentals["metrics"]])
        fund_text = f"Nhóm ngành: {fundamentals['sector']} | Chỉ số cơ bản: {m_str}."
    else:
        fund_text = "Tài sản Forex/Hàng hóa/Crypto."

    prompt = f"""
    Bạn là Giám đốc Rủi ro & Chiến lược Định lượng của hệ thống SYSRAERIC. Xuất báo cáo thực chiến bằng tiếng Việt có dấu cho mã: {ticker} ({market_type}).
    - Trạng thái thị trường: {market_meta['regime_text']} (ADX={market_meta['adx']}, Nén 6-MA={market_meta['ribbon_pct']}%).
    - Chiều ưu tiên đề xuất: {market_meta['recommended_dir']}.
    - Dòng tiền lớn: {market_meta['flow_text']}.
    - Cảnh báo vĩ mô: {market_meta['news_alert']}.
    - Tương quan danh mục: {market_meta['corr_note']}.
    - {fund_text}
    - Top 5 phương pháp đã kiểm thử thực tế:
    {top5_df.to_markdown(index=False)}

    Viết báo cáo ngắn gọn gồm 3 mục:
    1. Đánh giá Vĩ mô, Dòng tiền & Rủi ro Tương quan.
    2. Chiến lược Top 1 ({market_meta['recommended_dir']}) & Lập luận công thức.
    3. Lý do loại các phương án còn lại.
    """
    res = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt
    )
    return res.text
