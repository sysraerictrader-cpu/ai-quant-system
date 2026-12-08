import streamlit as st
from engine import fetch_and_analyze, generate_report_text, calculate_position_size
from journal import log_to_google_sheets, get_optimal_atr_multiplier

st.set_page_config(page_title="AI Quant Strategy Analyzer", layout="wide")
st.title("Hệ Thống Phân Tích Chiến Lược SYSRAERIC & Quản Trị Vốn")

if "analysis_data" not in st.session_state:
    st.session_state.analysis_data = None

with st.sidebar:
    st.header("1. CHỌN TÀI SẢN")
    market = st.selectbox("Thị Trường ", ["VN (Chứng Khoán Việt Nam)", "US (Chứng Khoán Mỹ)", "FOREX (Ngoại Hối / Vàng)"])
    market_code = market.split(" ").pop(0)
    
    default_ticker = "FPT" if market_code == "VN" else ("NVDA" if market_code == "US" else "EURUSD=X")
    ticker = st.text_input("Mã tài sản", value=default_ticker).upper()
    
    st.header("2. QUẢN TRỊ VỐN")
    currency_label = "VND" if market_code == "VN" else "USD ($)"
    default_cap = 100000000.0 if market_code == "VN" else 10000.0
    capital = st.number_input(f"Tổng Vốn ({currency_label})", min_value=100.0, value=default_cap, step=1000.0)
    risk_pct = st.slider("Mức Chịu Lỗ Tối Đa Mỗi Giao Dịch (%)", min_value=0.5, max_value=5.0, value=1.5, step=0.5)
    
    run_btn = st.button("Phân Tích Vầ Tính Khối Lượng", type="primary")

if run_btn:
    with st.spinner(f"Đang chạy dữ liệu định lượng cho {ticker}..."):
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

    st.info(f"TRẠNG THÁI: {market_meta['regime_text']} (ADX: {market_meta['adx']} | NẾN 6-MA: {market_meta['ribbon_pct']}%) | {market_meta['flow_text']}")
    st.warning(f"TIN TỨC VĨ MÔ: {market_meta['news_alert']}")

    st.subheader(f"KẾ HOẠCH VÀO LỆNH & QUẢN TRỊ VỐN ({data['risk_pct']}% Rủii ro)")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Khối Lượng Đề Xuất", pos['size_text'])
    m2.metric("Điểm vào (Entry)", pos['entry'])
    m3.metric(f"Dừng lỗ (SL - {data['atr_mult']} ATR)", pos['sl'])
    m4.metric("Chốt lời (TP)", pos['tp'])

    if fundamentals:
        st.subheader(f"ĐỊNH GIÁ & TÀI CHÍNH CƠ BẢN: {data['ticker']}")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("P/E", fundamentals['PE'])
        c2.metric("PEG Ratio", fundamentals['PEG'])
        c3.metric("ROE (%)", f"{fundamentals['ROE']}%")
        c4.metric("Dòng Tiền HĐKD", "Dương" if fundamentals['Positive_Cashflow'] else "Âm")

    st.subheader("TOP 5 PHƯƠNG PHÁP CÓ KỲ VỌNG TOÁN HỌC TỐT NHẤT")
    st.dataframe(data["top5_df"], use_container_width=True)

    st.subheader("BIỂU ĐỒ XU HƯỚNG GIÁ")
    st.line_chart(data["df"][['Close', 'EMA50', 'EMA200']].tail(150))

    st.subheader("BÁO CÁO LẬP LUẬN CHI TIẾT TỪ HT SYSRAERIC")
    st.markdown(data["report"])

    if st.button("Lưu kèo này vào nhật ký Google Sheets"):
        if log_to_google_sheets(data["ticker"], data["market_code"], data["top5_df"], pos, market_meta, only_triggered=False):
            st.success("Da ghi thanh cong vao file Nhat_Ky_Dau_Tu")
        else:
            st.error("Loi ket noi Google Sheets. Kiem tra lai quyen Share Editor cho email robot.")
