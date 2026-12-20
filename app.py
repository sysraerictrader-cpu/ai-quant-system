import streamlit as st
import plotly.graph_objects as go
from engine import fetch_and_analyze, calculate_position_size, generate_report_text

st.set_page_config(page_title="Hệ Thống Phân Tích Định Lượng AI", layout="wide")
st.title("📊 HỆ THỐNG PHÂN TÍCH ĐỊNH LƯỢNG & QUẢN TRỊ RỦI RO AI")

# --- THANH BÊN (SIDEBAR) CẤU HÌNH NHANH ---
with st.sidebar:
    st.header("⚙️ Cấu Hình Giao Dịch")
    market_type = st.selectbox(
        "1. Chọn Thị Trường",
        options=["VN", "FOREX", "US"],
        format_func=lambda x: {
            "VN": "🇻🇳 Chứng Khoán Việt Nam (HOSE/HNX)",
            "FOREX": "🌍 Vàng, Dầu, Crypto & Forex (FTMO/MT5)",
            "US": "🇺🇸 Chứng Khoán Mỹ (US Stocks)"
        }[x]
    )

    # Tự động đổi giao diện nhập mã theo từng thị trường cho dễ thao tác
    if market_type == "FOREX":
        quick_assets = {
            "🥇 Vàng Thế Giới (GC=F)": "GC=F",
            "🛢️ Dầu Thô WTI (CL=F)": "CL=F",
            "₿ Bitcoin (BTC-USD)": "BTC-USD",
            "Ξ Ethereum (ETH-USD)": "ETH-USD",
            "💶 EUR/USD (EURUSD=X)": "EURUSD=X",
            "💷 GBP/USD (GBPUSD=X)": "GBPUSD=X",
            "💴 USD/JPY (USDJPY=X)": "USDJPY=X",
            "✏️ Nhập mã khác thủ công...": "CUSTOM"
        }
        selected_label = st.selectbox("2. Chọn Tài Sản Giao Dịch", list(quick_assets.keys()))
        if quick_assets[selected_label] == "CUSTOM":
            ticker = st.text_input("Nhập ký hiệu mã Yahoo Finance:", value="GC=F").strip().upper()
        else:
            ticker = quick_assets[selected_label]
    elif market_type == "VN":
        ticker = st.text_input("2. Nhập Mã Cổ Phiếu VN (VD: MBB, MBS, FPT):", value="MBB").strip().upper()
    else:
        ticker = st.text_input("2. Nhập Mã Cổ Phiếu Mỹ (VD: NVDA, AAPL):", value="NVDA").strip().upper()

    st.divider()
    st.subheader("🛡️ Quản Trị Vốn & Rủi Ro")
    default_cap = 100000000 if market_type == "VN" else 10000
    cap_label = "Vốn đầu tư (VND)" if market_type == "VN" else "Vốn tài khoản ($ USD)"
    capital = st.number_input(cap_label, min_value=100, value=default_cap, step=1000)

    risk_pct = st.slider("Rủi ro tối đa mỗi lệnh (%)", min_value=0.25, max_value=3.0, value=1.0, step=0.25)
    atr_mult = st.slider("Hệ số cắt lỗ ATR (SL = ATR x Hệ số)", min_value=1.0, max_value=3.0, value=1.5, step=0.1)

    open_pos_raw = st.text_input("Các mã đang mở lệnh (cách nhau dấu phẩy):", value="")
    open_tickers = [x.strip().upper() for x in open_pos_raw.split(",") if x.strip()]

    run_btn = st.button("🚀 CHẠY PHÂN TÍCH NGAY", type="primary", use_container_width=True)

# --- LƯU TRỮ TRẠNG THÁI ĐỂ KHÔNG BỊ MẤT DỮ LIỆU KHI BẤM NÚT ---
if "analysis_result" not in st.session_state:
    st.session_state.analysis_result = None

if run_btn and ticker:
    with st.spinner(f"Đang tải dữ liệu thực tế & kiểm thử chiến lược cho {ticker}..."):
        try:
            top5_df, df, fundamentals, market_meta = fetch_and_analyze(
                ticker=ticker,
                market_type=market_type,
                open_tickers=open_tickers,
                atr_mult=atr_mult
            )
            pos_size = calculate_position_size(
                df=df,
                market_type=market_type,
                ticker=ticker,
                capital=capital,
                risk_pct=risk_pct,
                corr_mult=market_meta["corr_mult"],
                atr_mult=atr_mult
            )
            ai_report = generate_report_text(ticker, market_type, top5_df, df, fundamentals, market_meta)

            st.session_state.analysis_result = {
                "ticker": ticker,
                "market_type": market_type,
                "top5_df": top5_df,
                "df": df,
                "fundamentals": fundamentals,
                "market_meta": market_meta,
                "pos_size": pos_size,
                "ai_report": ai_report
            }
        except Exception as e:
            st.error(f"Lỗi khi phân tích mã {ticker}: {e}")

# --- HIỂN THỊ KẾT QUẢ PHÂN TÍCH ---
if st.session_state.analysis_result:
    res = st.session_state.analysis_result
    tk = res["ticker"]
    meta = res["market_meta"]
    fund = res["fundamentals"]
    pos = res["pos_size"]
    df_plot = res["df"].tail(120)

    # 1. Trạng thái thị trường & Vĩ mô
    st.subheader(f"🌐 BỐI CẢNH THỊ TRƯỜNG: {tk}")
    c1, c2, c3 = st.columns(3)
    c1.info(f"**Trạng thái:** {meta['regime_text']} (ADX: {meta['adx']})")
    c2.info(f"**Dòng tiền lớn:** {meta['flow_text']}")
    c3.warning(f"**Tin tức & Tương quan:** {meta['news_alert']}")

    # 2. Định giá & Tài chính cơ bản theo từng nhóm ngành (Chỉ hiện cho Cổ phiếu)
    if fund and "metrics" in fund:
        st.divider()
        st.subheader(f"🏢 ĐỊNH GIÁ & TÀI CHÍNH CƠ BẢN: {tk} ({fund.get('sector', '')})")
        f_cols = st.columns(4)
        for idx, m in enumerate(fund["metrics"]):
            f_cols[idx].metric(label=m["label"], value=m["value"])

    # 3. Quản trị vốn & Khối lượng vào lệnh chuẩn xác
    st.divider()
    st.subheader("🎯 KẾ HOẠCH VÀO LỆNH & QUẢN TRỊ RỦI RO")
    p1, p2, p3, p4, p5 = st.columns(5)
    p1.metric("Giá hiện tại (Entry)", pos["entry"])
    p2.metric("Điểm cắt lỗ (SL)", pos["sl"])
    p3.metric("Chốt lời mục tiêu (TP)", pos["tp"])
    p4.metric("Rủi ro tối đa", pos["risk_money"])
    p5.metric("Khối lượng chuẩn", pos["size_text"])

    # 4. Biểu đồ kỹ thuật với hệ thống 6 đường MA
    st.divider()
    st.subheader(f"📈 BIỂU ĐỒ KỸ THUẬT & HỆ THỐNG 6 ĐƯỜNG MA ({tk})")
    fig = go.Figure()
    fig.add_trace(go.Candlestick(
        x=df_plot.index, open=df_plot['Open'], high=df_plot['High'],
        low=df_plot['Low'], close=df_plot['Close'], name="Giá"
    ))
    ma_colors = {
        "MA10": "#00E5FF", "SMA10": "#2979FF", "EMA10": "#651FFF",
        "MA20": "#FFEA00", "SMA20": "#FF9100", "EMA20": "#FF1744"
    }
    for ma_name, color in ma_colors.items():
        if ma_name in df_plot.columns:
            fig.add_trace(go.Scatter(
                x=df_plot.index, y=df_plot[ma_name],
                mode="lines", name=ma_name, line=dict(width=1.2, color=color)
            ))
    fig.update_layout(height=480, xaxis_rangeslider_visible=False, template="plotly_dark")
    st.plotly_chart(fig, use_container_width=True)

    # 5. Bảng xếp hạng Top 5 chiến lược Backtest thực tế
    st.divider()
    st.subheader("🏆 TOP 5 CHIẾN LƯỢC TƯƠNG THÍCH NHẤT (ĐÃ TRỪ PHÍ)")
    st.dataframe(res["top5_df"], use_container_width=True, hide_index=True)

    # 6. Báo cáo nhận định từ AI
    st.divider()
    st.subheader("🤖 BÁO CÁO PHÂN TÍCH TỪ GIÁM ĐỐC RỦI RO AI")
    st.markdown(res["ai_report"])
