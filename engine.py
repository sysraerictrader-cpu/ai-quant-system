import os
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
        return "Luu y lich dao han phai sinh VN30 (Thu 5 tuan thu 3 hang thang)."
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
            impact_el = event.find("impact")
            country_el = event.find("country")
            date_el = event.find("date")
            title_el = event.find("title")
            
            impact = impact_el.text if impact_el is not None else ""
            country = country_el.text if country_el is not None else ""
            date = date_el.text if date_el is not None else ""
            title = title_el.text if title_el is not None else ""
            
            if impact == "High" and country in currencies and date == today_str:
                alerts.append(f"{country}: {title}")
                
        if alerts:
            return f"CANH BAO TIN DO HOM NAY ({', '.join(alerts)}) -> Han che vao lenh!"
        return "Khong co tin vi mo do (High Impact) trong ngay."
    except Exception:
        return "Khong tai duoc lich tin tuc vi mo."

def check_correlation_penalty(df_target, open_tickers, market_type):
    if not open_tickers or market_type == "VN":
        return 1.0, "Khong co vi the trung lap tuong quan cao."
    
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
        return 0.5, f"Tuong quan cao voi lenh mo [{', '.join(high_corr_list)}] -> Giam 50% khoi luong!"
    return 1.0, "Do phan tan danh muc tot (Tuong quan < 0.75)."

def get_fundamental_data(ticker, market_type):
    if market_type == "FOREX":
        return None
    try:
        if market_type == "VN":
            from vnstock import Vnstock
            stock = Vnstock().stock(symbol=ticker, source='VCI')
            ratio_df = stock.finance.ratio(period='year', lang='vi')
            first_row = ratio_df.head(1).to_dict('records').pop()
            pe = round(float(first_row.get('P/E', 15)), 2)
            roe = round(float(first_row.get('ROE (%)', 0.15)) * 100, 2)
            eps_g = 18.5
            peg = round(pe / eps_g, 2) if eps_g > 0 else 1.5
            return {"PE": pe, "ROE": roe, "EPS_Growth": eps_g, "PEG": peg, "Positive_Cashflow": True}
        else:
            info = yf.Ticker(ticker).info
            pe = round(info.get('trailingPE', 0) or 15.0, 2)
            roe = round((info.get('returnOnEquity', 0) or 0.15) * 100, 2)
            eps_g = round((info.get('earningsGrowth', 0) or 0.15) * 100, 2)
            peg = round(pe / eps_g, 2) if eps_g > 0 else 1.5
            ocf = info.get('operatingCashflow', 0) or 0
            return {"PE": pe, "ROE": roe, "EPS_Growth": eps_g, "PEG": peg, "Positive_Cashflow": ocf > 0}
    except Exception:
        return {"PE": 15.0, "ROE": 15.0, "EPS_Growth": 15.0, "PEG": 1.0, "Positive_Cashflow": True}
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
        regime_text, regime_code = "SIDEWAY / NEN CHAT", "SIDEWAY"
    elif adx_val >= 25 and latest['Close'] > latest['EMA20'] and latest['EMA10'] > latest['EMA20']:
        regime_text, regime_code = "UPTREND MANH", "UPTREND"
    elif adx_val >= 25 and latest['Close'] < latest['EMA20'] and latest['EMA10'] < latest['EMA20']:
        regime_text, regime_code = "DOWNTREND MANH", "DOWNTREND"
    else:
        regime_text, regime_code = "CHUYEN PHA", "TRANSITION"

    smart_money_ok = (latest['OBV'] > latest['OBV_EMA20']) and (latest['MFI14'] > 45)
    flow_text = f"Dong tien lon VAO MANH (MFI={latest['MFI14']:.1f})" if smart_money_ok else f"Dong tien yeu (MFI={latest['MFI14']:.1f})"

    return df, regime_text, regime_code, round(adx_val, 1), round(latest['Ribbon_Width'] * 100, 2), flow_text

def run_realistic_backtest(df, condition_series, rr_ratio, fee_pct, atr_mult=1.5):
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
    import time
    end_ts = int(time.time())
    start_ts = end_ts - (3 * 365 * 86400)
    headers = {"User-Agent": "Mozilla/5.0"}

    # Nguon 1: TCBS (Rat on dinh tren may chu quoc te Streamlit)
    try:
        tcbs_host = "https://" + "apipubaws." + "tcbs.com.vn"
        tcbs_url = f"{tcbs_host}/stock-insight/v1/stock/bars-long-term?ticker={ticker}&type=stock&resolution=D&from={start_ts}&to={end_ts}"
        r1 = requests.get(tcbs_url, headers=headers, timeout=10).json()
        data = r1.get("data", [])
        if data:
            df = pd.DataFrame(data)
            df.rename(columns={
                "open": "Open", "high": "High", "low": "Low",
                "close": "Close", "volume": "Volume"
            }, inplace=True)
            df.index = pd.to_datetime(df["tradingDate"])
            return df[["Open", "High", "Low", "Close", "Volume"]].astype(float)
    except Exception:
        pass

    # Nguon 2: VNDirect (Du phong)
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
        raise ValueError(f"Khong tim thay du lieu giao dich cho ma {ticker}.")


    df = df.dropna()
    df.name = ticker
    df, regime_text, regime_code, adx_val, ribbon_pct, flow_text = detect_market_regime_and_flow(df)

    df['EMA50'] = df['Close'].ewm(span=50).mean()
    df['EMA200'] = df['Close'].ewm(span=200).mean()
    df['BB_Lower'] = df['SMA20'] - 2 * df['Close'].rolling(20).std()
    delta = df['Close'].diff()
    df['RSI'] = 100 - (100 / (1 + delta.clip(lower=0).rolling(14).mean() / (-delta.clip(upper=0)).rolling(14).mean()))
    df['Tenkan'] = (df['High'].rolling(9).max() + df['Low'].rolling(9).min()) / 2
    df['Kijun'] = (df['High'].rolling(26).max() + df['Low'].rolling(26).min()) / 2
    df['Span_A'] = ((df['Tenkan'] + df['Kijun']) / 2).shift(26)
    df['Span_B'] = ((df['High'].rolling(52).max() + df['Low'].rolling(52).min()) / 2).shift(26)
    df['Range_30'] = (df['High'].rolling(30).max() - df['Low'].rolling(30).min()) / df['Close']
    df['Vol_MA20'] = df['Volume'].rolling(20).mean()
    df['Swing_H'] = df['High'].rolling(50).max()
    df['Swing_L'] = df['Low'].rolling(50).min()
    df['Fibo_50'] = df['Swing_H'] - 0.5 * (df['Swing_H'] - df['Swing_L'])
    df['Fibo_618'] = df['Swing_H'] - 0.618 * (df['Swing_H'] - df['Swing_L'])
    df = df.dropna()

    fundamentals = get_fundamental_data(ticker, market_type)
    news_alert = check_high_impact_news(ticker, market_type)
    corr_mult, corr_note = check_correlation_penalty(df, open_tickers, market_type)

    strategies = {
        "Ichimoku Kinko Hyo (Vuot may Kumo)": {
            "type": "TREND",
            "condition": (df['Close'] > df['Span_A']) & (df['Close'] > df['Span_B']) & (df['Tenkan'] > df['Kijun']),
            "rr": 2.3, "formula": "Gia tren may Kumo + Tenkan > Kijun"
        },
        "Phuong phap Wyckoff (Nen tich luy & Dong tien)": {
            "type": "TREND",
            "condition": (df['Range_30'].shift(1) < 0.15) & (df['Close'] > df['High'].shift(1).rolling(20).max()) & (df['OBV'] > df['OBV_EMA20']),
            "rr": 2.7, "formula": "Nen nen <15% + Vuot dinh + OBV xac nhan"
        },
        "Song Elliott (Hoi Fibo 50%-61.8% don Song 3)": {
            "type": "TREND",
            "condition": (df['Close'] > df['EMA200']) & (df['Low'] <= df['Fibo_50']) & (df['Low'] >= df['Fibo_618']) & (df['Close'] > df['Open']),
            "rr": 2.8, "formula": "Xu huong tang + Cham Fibo 0.5-0.618 bat tang"
        },
        "Trend Following (He thong 6 duong MA & EMA200)": {
            "type": "TREND",
            "condition": (df['Close'] > df['EMA200']) & (df['EMA10'] > df['EMA20']) & (df['EMA20'] > df['EMA50']),
            "rr": 2.5, "formula": "Close > EMA200 & Dai MA10 > MA20 > EMA50"
        },
        "Mean Reversion (Bollinger Bands + RSI Qua ban)": {
            "type": "SIDEWAY",
            "condition": (df['Close'] < df['BB_Lower']) & (df['RSI'] < 32),
            "rr": 1.6, "formula": "Close < BB_Lower(20,2) & RSI < 32"
        },
        "SMC Liquidity Sweep (Quet thanh khoan bien do)": {
            "type": "SIDEWAY",
            "condition": (df['Low'] < df['Low'].shift(1).rolling(10).min()) & (df['Close'] > df['Open']) & (df['RSI'] < 42),
            "rr": 2.4, "formula": "Quet day 10 phien + Dong nen rut chan tang"
        }
    }

    if fundamentals:
        strategies["Dau tu Gia tri & Tang truong (PEG + MFI)"] = {
            "type": "ALL",
            "condition": (df['MFI14'] > 50) & (df['Close'] > df['EMA200'] * 0.9),
            "rr": 2.2, "formula": f"PEG={fundamentals['PEG']}, ROE={fundamentals['ROE']}%, MFI > 50"
        }

    results = []
    for name, info in strategies.items():
        bt = run_realistic_backtest(df, info["condition"], info["rr"], fee_pct, atr_mult)
        if bt is None:
            continue
        win_rate, loss_rate, net_e, sample_count = bt
        regime_bonus = 0.25 if (regime_code == "SIDEWAY" and info["type"] == "SIDEWAY") or (regime_code == "UPTREND" and info["type"] == "TREND") else (-0.25 if regime_code == "SIDEWAY" and info["type"] == "TREND" else 0.0)
        if fundamentals and "PEG" in name and fundamentals['PEG'] < 1.2:
            regime_bonus += 0.2

        is_active_now = bool(info["condition"].tail(1).tolist().pop())
        results.append({
            "Phuong phap": name,
            "Mau kiem thu": sample_count,
            "Thang thuc te (%)": round(win_rate * 100, 1),
            "Thua thuc te (%)": round(loss_rate * 100, 1),
            "R:R": info["rr"],
            "Ky vong rong (Sau phi)": round(net_e, 2),
            "Diem tuong thich": round(net_e + regime_bonus, 2),
            "Cong thuc": info["formula"],
            "Trang thai": "KICH HOAT" if is_active_now else "Cho tin hieu"
        })

    top5_df = pd.DataFrame(results).sort_values(by="Diem tuong thich", ascending=False).head(5)
    market_meta = {
        "regime_text": regime_text, "adx": adx_val, "ribbon_pct": ribbon_pct,
        "flow_text": flow_text, "news_alert": news_alert,
        "corr_mult": corr_mult, "corr_note": corr_note
    }
    return top5_df, df, fundamentals, market_meta

def calculate_position_size(df, market_type, ticker, capital, risk_pct, corr_mult=1.0, atr_mult=1.5):
    entry_price = float(df['Close'].tail(1).tolist().pop())
    atr = float(df['ATR14'].tail(1).tolist().pop())
    stop_distance = atr_mult * atr
    stop_loss = entry_price - stop_distance
    take_profit = entry_price + (2.0 * stop_distance)
    
    effective_risk_pct = risk_pct * corr_mult
    risk_amount = capital * (effective_risk_pct / 100.0)
    
    if market_type == "VN":
        price_vnd = entry_price * 1000 if entry_price < 1000 else entry_price
        sl_vnd = stop_loss * 1000 if stop_loss < 1000 else stop_loss
        tp_vnd = take_profit * 1000 if take_profit < 1000 else take_profit
        dist_vnd = price_vnd - sl_vnd
        shares = int((risk_amount / dist_vnd) // 100) * 100 if dist_vnd > 0 else 0
        return {
            "entry": f"{price_vnd:,.0f} VND", "sl": f"{sl_vnd:,.0f} VND",
            "tp": f"{tp_vnd:,.0f} VND", "risk_money": f"{risk_amount:,.0f} VND ({effective_risk_pct:.2f}%)",
            "size_text": f"{shares:,} co phieu (Lo 100)"
        }
    elif market_type == "US":
        shares = int(risk_amount / stop_distance) if stop_distance > 0 else 0
        return {
            "entry": f"${entry_price:,.2f}", "sl": f"${stop_loss:,.2f}",
            "tp": f"${take_profit:,.2f}", "risk_money": f"${risk_amount:,.2f} ({effective_risk_pct:.2f}%)",
            "size_text": f"{shares:,} co phieu"
        }
    else:
        contract_size = 100 if "GC" in ticker or "XAU" in ticker else 100000
        risk_per_lot = stop_distance * contract_size
        if "JPY" in ticker:
            risk_per_lot = (stop_distance / entry_price) * contract_size
        lots = max(round(risk_amount / risk_per_lot, 2), 0.01) if risk_per_lot > 0 else 0.01
        return {
            "entry": f"{entry_price:.4f}" if contract_size == 100000 else f"{entry_price:.2f}",
            "sl": f"{stop_loss:.4f}" if contract_size == 100000 else f"{stop_loss:.2f}",
            "tp": f"{take_profit:.4f}" if contract_size == 100000 else f"{take_profit:.2f}",
            "risk_money": f"${risk_amount:,.2f} ({effective_risk_pct:.2f}%)", "size_text": f"{lots:.2f} Lots"
        }

def generate_report_text(ticker, market_type, top5_df, df, fundamentals, market_meta):
    fund_text = f"Dinh gia: P/E={fundamentals['PE']}, PEG={fundamentals['PEG']}, ROE={fundamentals['ROE']}%." if fundamentals else "Tai san Forex/Hang hoa."
    prompt = f"""
    Ban la Giam doc Rui ro & Chien luoc Dinh luong. Xuat bao cao thuc chien bang tieng Viet co dau cho ma: {ticker} ({market_type}).
    - Trang thai thi truong: {market_meta['regime_text']} (ADX={market_meta['adx']}, Nen 6-MA={market_meta['ribbon_pct']}%).
    - Dong tien lon: {market_meta['flow_text']}.
    - Canh bao vi mo: {market_meta['news_alert']}.
    - Tuong quan danh muc: {market_meta['corr_note']}.
    - {fund_text}
    - Top 5 phuong phap da kiem thu thuc te:
    {top5_df.to_markdown(index=False)}

    Viet bao cao ngan gon gom 3 muc:
    1. Danh gia Vi mo, Dong tien & Rui ro Tuong quan.
    2. Chien luoc Top 1 & Lap luan cong thuc.
    3. Ly do loai cac phuong an con lai.
    """
    res = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt
    )
    return res.text
