import os
import json
import requests
import gspread
import pandas as pd
from google.oauth2.service_account import Credentials

SHEET_NAME = "Nhat_Ky_Dau_Tu_AI"
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")

def run_monthly_optimization():
    creds_json = os.environ.get("GOOGLE_CREDENTIALS_JSON")
    if not creds_json:
        return

    scopes = [
        "https://googleapis.com" + "spreadsheets",
        "https://googleapis.com" + "drive"
    ]
    creds = Credentials.from_service_account_info(json.loads(creds_json), scopes=scopes)
    client = gspread.authorize(creds)
    wb = client.open(SHEET_NAME)
    data_sheet = wb.sheet1
    
    records = data_sheet.get_all_records()
    if len(records) < 10:
        print("Chua du du lieu de chay toi uu hoa.")
        return

    df = pd.DataFrame(records)
    closed_df = df[df["Ket qua thuc te"].isin(["THANG", "THUA", "THẮNG"])]
    
    total_trades = len(closed_df)
    if total_trades < 5:
        return

    wins = len(closed_df[closed_df["Ket qua thuc te"].isin(["THANG", "THẮNG"])])
    win_rate = (wins / total_trades) * 100

    new_atr_mult = 1.5
    advice = "Giu nguyen tham so chuan 1.5x ATR."
    if win_rate < 40.0:
        new_atr_mult = 1.8
        advice = "Ty le thang thuc te < 40% -> Tu dong noi rong SL len 1.8x ATR."
    elif win_rate > 65.0:
        new_atr_mult = 1.3
        advice = "Ty le thang thuc te > 65% -> Tu dong siet SL ve 1.3x ATR."

    try:
        cfg_sheet = wb.worksheet("Config_Toi_Uu")
    except gspread.WorksheetNotFound:
        cfg_sheet = wb.add_worksheet(title="Config_Toi_Uu", rows="10", cols="5")
    
    cfg_sheet.clear()
    cfg_sheet.append_row(["Tham_So", "Gia_Tri", "Ghi_Chu"])
    cfg_sheet.append_row(["ATR_SL_MULTIPLIER", str(new_atr_mult), advice])

    msg = (
        f"BAO CAO TU TOI UU HOA CUOI THANG\n"
        f"- Tong lenh da dong: {total_trades}\n"
        f"- Ty le thang thuc te: {win_rate:.1f}%\n"
        f"- Hanh dong: {advice}"
    )
    tg_url = "https://telegram.org" + "bot" + str(TELEGRAM_TOKEN) + "/sendMessage"
    requests.post(tg_url, json={"chat_id": CHAT_ID, "text": msg})

if __name__ == "__main__":
    run_monthly_optimization()
