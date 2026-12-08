import streamlit as st
from engine import fetch_and_analyze, generate_report_text, calculate_position_size
from journal import log_to_google_sheets, get_optimal_atr_multiplier

st.set_page_config(page_title="AI Quant Strategy Analyzer", layout="wide")
st.title("He thong AI Phan tich Chien luoc & Quan tri Von")

if "analysis_data" not in st.session_state:
    st.session_state.analysis_data = None

with st.sidebar:
    st.header("1. Chon Tai san")
    market = st.selectbox("Thi truong", ["VN (Chung khoan Viet Nam)", "US (Chung khoan My)", "FOREX (Ngoai hoi / Vang)"])
    market_code = market.split(" ").pop(0)
    
    default_ticker = "FPT" if market_code == "VN" else ("NVDA" if market_code == "US" else "EURUSD=X")
    ticker = st.text_input("Ma tai san", value=default_ticker).upper()
    
    st.header("2. Quan tri Von")
    currency_label = "VND" if market_code == "VN" else "USD ($)"
    default_cap = 100000000.0 if market_code == "VN" else 10000.0
    capital = st.number_input(f"Tong von ({currency_label})", min_value=100.0, value=default_cap, step=1000.0)
    risk_pct = st.slider("Muc chiu lo toi da moi lenh (%)", min_value=0.5, max_value=5.0, value=1.5, step=0.5)
    
    run_btn = st.button("Phan tich & Tinh Khoi luong", type="primary")

if run_btn:
    with st.spinner(f"Dang chay du lieu dinh luong cho {ticker}..."):
        try:
            atr_mult = get_optimal_atr_multiplier(1.5)
            top5_df, df, fundamentals, market_meta = fetch_and_analyze(ticker, market_code, None, atr_mult)
            pos = calculate_position_size(df, market_code, ticker, capital, risk_pct, 1.0, atr_mult)
            report = generate_report_text(ticker, market_code, top5_df, df, fundamentals, market_meta)
            
            st.session_state.analysis_data = {
                "ticker": ticker,
                "market_code": market_code,
                "risk_pct": risk_pct,
                "atr_mult": atr_mult,
                "top5_df": top5_df,
                "df": df,
                "fundamentals": fundamentals,
                "market_meta": market_meta,
                "pos": pos,
                "report": report
            }
        except Exception as e:
            st.error(f"Loi khi xu ly ma {ticker}: {e}")

if st.session_state.analysis_data:
    data = st.session_state.analysis_data
    market_meta = data["market_meta"]
    pos = data["pos"]
    fundamentals = data["fundamentals"]

    st.info(f"Trang thai: {market_meta['regime_text']} (ADX: {market_meta['adx']} | Nen 6-MA: {market_meta['ribbon_pct']}%) | {market_meta['flow_text']}")
    st.warning(f"Tin tuc vi mo: {market_meta['news_alert']}")

    st.subheader(f"Ke hoach Vao lenh & Quan tri Von ({data['risk_pct']}% Rui ro)")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Khoi luong de xuat", pos['size_text'])
    m2.metric("Diem vao (Entry)", pos['entry'])
    m3.metric(f"Dung lo (SL - {data['atr_mult']} ATR)", pos['sl'])
    m4.metric("Chot loi (TP)", pos['tp'])

    if fundamentals:
        st.subheader(f"Dinh gia & Tai chinh Co ban: {data['ticker']}")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("P/E", fundamentals['PE'])
        c2.metric("PEG Ratio", fundamentals['PEG'])
        c3.metric("ROE (%)", f"{fundamentals['ROE']}%")
        c4.metric("Dong tien HDKD", "Duong" if fundamentals['Positive_Cashflow'] else "Am")

    st.subheader("Top 5 Phuong phap co Ky vong Toan hoc Tot nhat")
    st.dataframe(data["top5_df"], use_container_width=True)

    st.subheader("Bieu do Xu huong Gia")
    st.line_chart(data["df"][['Close', 'EMA50', 'EMA200']].tail(150))

    st.subheader("Bao cao Lap luan Chi tiet tu AI")
    st.markdown(data["report"])

    if st.button("Luu keo nay vao Nhat ky Google Sheets"):
        if log_to_google_sheets(data["ticker"], data["market_code"], data["top5_df"], pos, market_meta, only_triggered=False):
            st.success("Da ghi thanh cong vao file Nhat_Ky_Dau_Tu_AI!")
        else:
            st.error("Loi ket noi Google Sheets. Kiem tra lai quyen Share Editor cho email robot.")
