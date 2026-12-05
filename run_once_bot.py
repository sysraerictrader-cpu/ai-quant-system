import os
import time
import requests
from engine import fetch_and_analyze, generate_report_text, calculate_position_size
from journal import (
    auto_close_open_trades,
    get_portfolio_risk_status,
    get_optimal_atr_multiplier,
    log_to_google_sheets
)

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")

CAPITAL_VN = 100_000_000
CAPITAL_USD = 10_000
BASE_RISK_PCT = 1.5
WATCHLIST = [
    ("FPT", "VN"),
    ("VCB", "VN"),
    ("NVDA", "US"),
    ("EURUSD=X", "FOREX"),
    ("GC=F", "FOREX")
]
def send_telegram_message(text):
    url = "https://api.telegram.org" + "/bot" + str(TELEGRAM_TOKEN) + "/sendMessage"
    for i in range(0, len(text), 4000):
        payload = {"chat_id": CHAT_ID, "text": text[i:i+4000]}
        requests.post(url, json=payload)

if __name__ == "__main__":
    close_summary = auto_close_open_trades()
    active_risk_pct, risk_status_msg, open_tickers = get_portfolio_risk_status(BASE_RISK_PCT)
    atr_mult = get_optimal_atr_multiplier(1.5)
    
    header_msg = (
        f"BAO CAO QUY DINH LUONG TU DONG BUOI SANG\n"
        f"- Doi soat so cai: {close_summary}\n"
        f"- Quan tri Rui ro: {risk_status_msg}\n"
        f"- He so SL ATR hien hanh: {atr_mult}x ATR\n"
        f"- Vi the dang mo: {', '.join(open_tickers) if open_tickers else 'Trong'}"
    )
    send_telegram_message(header_msg)

    for ticker, market in WATCHLIST:
        try:
            top5_df, df, fundamentals, market_meta = fetch_and_analyze(ticker, market, open_tickers, atr_mult)
            cap = CAPITAL_VN if market == "VN" else CAPITAL_USD
            pos = calculate_position_size(df, market, ticker, cap, active_risk_pct, market_meta['corr_mult'], atr_mult)
            
            sizing_box = (
                f"MA: {ticker} ({market})\n"
                f"- Boi canh: {market_meta['regime_text']} | {market_meta['flow_text']}\n"
                f"- Tin tuc: {market_meta['news_alert']}\n"
                f"- Tuong quan: {market_meta['corr_note']}\n"
                f"- Ke hoach Von (Rui ro {pos['risk_money']}):\n"
                f"  + Khoi luong: {pos['size_text']}\n"
                f"  + Entry: {pos['entry']} | SL: {pos['sl']} | TP: {pos['tp']}\n\n"
            )
            
            report = generate_report_text(ticker, market, top5_df, df, fundamentals, market_meta)
            send_telegram_message(sizing_box + report)
            
            if log_to_google_sheets(ticker, market, top5_df, pos, market_meta, only_triggered=True):
                open_tickers.append(ticker)
                
            time.sleep(3)
        except Exception as e:
            print(f"Loi {ticker}: {e}")
