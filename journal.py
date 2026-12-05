import os
import json
from datetime import datetime, timezone, timedelta
import yfinance as yf
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials

SHEET_NAME = "Nhat_Ky_Dau_Tu_AI"

def _get_workbook():
    creds_json = os.environ.get("GOOGLE_CREDENTIALS_JSON")
    if not creds_json:
        return None
    creds_dict = json.loads(creds_json)
    scopes = [
        "https://" + "https://googleapis.com",
        "https://" + "https://googleapis.com"
    ]
    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    client = gspread.authorize(creds)
    return client.open(SHEET_NAME)

def get_optimal_atr_multiplier(default_mult=1.5):
    wb = _get_workbook()
    if not wb:
        return default_mult
    try:
        cfg = wb.worksheet("Config_Toi_Uu")
        records = cfg.get_all_records()
        for r in records:
            if r.get("Tham_So") == "ATR_SL_MULTIPLIER":
                return float(r.get("Gia_Tri", default_mult))
    except Exception:
        pass
    return default_mult

def _parse_price(val_str):
    clean = str(val_str).replace("VND", "").replace("VNĐ", "").replace("$", "").replace(",", "").strip()
    try:
        num = float(clean)
        return num / 1000.0 if ("VND" in str(val_str) or "VNĐ" in str(val_str)) and num > 1000 else num
    except Exception:
        return None

def auto_close_open_trades():
    wb = _get_workbook()
    if not wb:
        return "Chua ket noi Sheets"
    sheet = wb.sheet1
    records = sheet.get_all_records()
    if not records:
        return "Chua co lenh trong nhat ky"

    closed_count = 0
    for idx, row in enumerate(records, start=2):
        status_val = str(row.get("Ket qua thuc te", ""))
        if "Dang mo" in status_val or "Đang mở" in status_val:
            date_str = str(row.get("Thoi gian (GMT+7)", "")).split(" ").pop(0)
            ticker = str(row.get("Ma tai san", ""))
            market = str(row.get("Thi truong", ""))
            sl_price = _parse_price(row.get("Dung lo (SL)", ""))
            tp_price = _parse_price(row.get("Chot loi (TP)", ""))
            if not sl_price or not tp_price or not date_str:
                continue

            try:
                if market == "VN":
                    from vnstock import Vnstock
                    stock = Vnstock().stock(symbol=ticker, source='VCI')
                    df = stock.quote.history(start=date_str, end=datetime.now().strftime("%Y-%m-%d"))
                    highs, lows = df['high'].tolist(), df['low'].tolist()
                else:
                    df = yf.download(ticker, start=date_str, interval="1d", progress=False)
                    if isinstance(df.columns, pd.MultiIndex):
                        df.columns = df.columns.get_level_values(0)
                    highs, lows = df['High'].tolist(), df['Low'].tolist()

                outcome = None
                for h, l in zip(highs, lows):
                    if l <= sl_price:
                        outcome = "THUA"
                        break
                    if h >= tp_price:
                        outcome = "THANG"
                        break

                if outcome:
                    sheet.update_cell(idx, 14, outcome)
                    closed_count += 1
            except Exception as e:
                print(f"Loi doi soat {ticker}: {e}")

    return f"Da tu dong chot so {closed_count} lenh cu."

def get_portfolio_risk_status(default_risk=1.5):
    wb = _get_workbook()
    if not wb:
        return default_risk, "Binh thuong", list()
    sheet = wb.sheet1
    records = sheet.get_all_records()
    total_r = 0.0
    open_tickers = list()

    for row in records:
        res = str(row.get("Ket qua thuc te", "")).strip()
        if res in ["THANG", "THẮNG"]:
            total_r += 2.0
        elif res == "THUA":
            total_r -= 1.0
        elif "Dang mo" in res or "Đang mở" in res:
            open_tickers.append(str(row.get("Ma tai san", "")))
        else:
            try:
                total_r += float(res)
            except ValueError:
                pass

    if total_r <= -5.0:
        return 0.5, f"CHE DO PHONG THU (Tong R = {total_r:.1f} <= -5R -> Giam rui ro xuong 0.5%)", open_tickers
    return default_risk, f"Trang thai chuan (Tong R luy ke = {total_r:+.1f}R)", open_tickers

def log_to_google_sheets(ticker, market_type, top5_df, pos, market_meta, only_triggered=True):
    wb = _get_workbook()
    if not wb:
        return False
    sheet = wb.sheet1

    try:
        top_method = top5_df.head(1).to_dict('records').pop()
        status = top_method["Trang thai"]
        if only_triggered and status != "KICH HOAT":
            return False

        if len(sheet.get_all_values()) == 0:
            headers = [
                "Thoi gian (GMT+7)", "Ma tai san", "Thi truong", "Trang thai tin hieu",
                "Phuong phap Top 1", "Xac suat thang (%)", "Ky vong rong (R)",
                "Boi canh thi truong", "Khoi luong vao", "Diem vao (Entry)",
                "Dung lo (SL)", "Chot loi (TP)", "Rui ro toi da", "Ket qua thuc te"
            ]
            sheet.append_row(headers)

        vn_tz = timezone(timedelta(hours=7))
        now_str = datetime.now(vn_tz).strftime("%Y-%m-%d %H:%M")

        row_data = [
            now_str, ticker, market_type, status,
            top_method["Phuong phap"], float(top_method["Thang thuc te (%)"]),
            float(top_method["Ky vong rong (Sau phi)"]),
            f"{market_meta['regime_text']} (ADX: {market_meta['adx']})",
            pos["size_text"], pos["entry"], pos["sl"], pos["tp"],
            pos["risk_money"], "Dang mo"
        ]
        sheet.append_row(row_data)

        if market_type == "FOREX" and "CANH BAO TIN DO" not in market_meta.get("news_alert", ""):
            try:
                q_sheet = wb.worksheet("Lenh_Cho_MT5")
            except Exception:
                q_sheet = wb.add_worksheet(title="Lenh_Cho_MT5", rows="100", cols="8")
                q_sheet.append_row(["Signal_ID", "Ticker", "Action", "Lots", "SL", "TP", "Status"])
            sig_id = datetime.now(vn_tz).strftime("%Y%m%d%H%M")
            lots_val = pos["size_text"].replace("Lots", "").strip()
            q_sheet.append_row([sig_id, ticker, "BUY", lots_val, pos["sl"], pos["tp"], "PENDING"])

        return True
    except Exception as e:
        print(f"Loi ghi Google Sheets: {e}")
        return False
