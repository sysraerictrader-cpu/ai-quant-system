import streamlit as st
import plotly.graph_objects as go
from engine import fetch_and_analyze, calculate_position_size, generate_report_text

st.set_page_config(page_title="Hệ Thống Phân Tích Định Lượng SYSRAERIC", layout="wide")
st.title("📊 HỆ THỐNG PHÂN TÍCH ĐỊNH LƯỢNG & QUẢN TRỊ RỦI RO SYSRAERIC")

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

        trade_dir_choice = st.radio(
            "3. Chiều Giao Dịch Ưu Tiên",
            options=["AUTO", "LONG", "SHORT"],
            format_func=lambda x: {
                "AUTO": "🤖 Tự động (Theo Top 1)",
                "LONG": "📈 Mua (LONG)",
                "SHORT": "📉 Bán khống (SHORT)"
            }[x]
        )
    elif market_type == "VN":
        ticker = st.text_input("2. Nhập Mã Cổ Phiếu VN (VD: MBB, MBS, FPT):", value="MBB").strip().upper()
        trade_dir_choice = "LONG"
    else:
        ticker = st.text_input("2. Nhập Mã Cổ Phiếu Mỹ (VD: NVDA, AAPL):", value="NVDA").strip().upper()
        trade_dir_choice = st.radio(
            "3. Chiều Giao Dịch Ưu Tiên",
            options=["AUTO", "LONG", "SHORT"],
            format_func=lambda x: {
                "AUTO": "🤖 Tự động (Theo Top 1)",
                "LONG": "📈 Mua (LONG)",
                "SHORT": "📉 Bán khống (SHORT)"
            }[x]
        )
    st.divider()
    st.subheader("🛡️ Quản Trị Vốn & Lá Chắn FTMO")
    default_cap = 100000000 if market_type == "VN" else 10000
    cap_label = "Vốn đầu tư (VND)" if market_type == "VN" else "Vốn tài khoản ($ USD)"
    capital = st.number_input(cap_label, min_value=100, value=default_cap, step=1000)

    risk_pct = st.slider("Rủi ro tối đa mỗi lệnh (%)", min_value=0.25, max_value=3.0, value=1.0, step=0.25)
    atr_mult = st.slider("Hệ số cắt lỗ ATR (SL = ATR x Hệ số)", min_value=1.0, max_value=3.0, value=1.5, step=0.1)

    if market_type == "FOREX":
        daily_loss_used = st.number_input(
            "Lỗ / Rủi ro đã dùng trong ngày (%):",
            min_value=0.0, max_value=5.0, value=0.0, step=0.25,
            help="FTMO giới hạn lỗ ngày 5%. SYSRAERIC tự khóa ở ngưỡng an toàn 3.5%."
        )
    else:
        daily_loss_used = 0.0

    open_pos_raw = st.text_input("Các mã đang mở lệnh (cách nhau dấu phẩy):", value="")
    open_tickers = [x.strip().upper() for x in open_pos_raw.split(",") if x.strip()]

    run_btn = st.button("🚀 CHẠY PHÂN TÍCH NGAY", type="primary", use_container_width=True)

if "analysis_result" not in st.session_state:
    st.session_state.analysis_result = None

if run_btn and ticker:
    with st.spinner(f"SYSRAERIC đang tải dữ liệu thực tế & kiểm thử 2 chiều cho {ticker}..."):
        try:
            top5_df, df, fundamentals, market_meta = fetch_and_analyze(
                ticker=ticker,
                market_type=market_type,
                open_tickers=open_tickers,
                atr_mult=atr_mult
            )
            final_dir = market_meta["recommended_dir"] if trade_dir_choice == "AUTO" else trade_dir_choice
            pos_size = calculate_position_size(
                df=df,
                market_type=market_type,
                ticker=ticker,
                capital=capital,
                risk_pct=risk_pct,
                corr_mult=market_meta["corr_mult"],
                atr_mult=atr_mult,
                direction=final_dir,
                current_daily_loss_pct=daily_loss_used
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
    c3.warning(f"**Tin tức:** {meta['news_alert']}")

    # 2. Định giá & Tài chính cơ bản theo ngành
    if fund and "metrics" in fund:
        st.divider()
        st.subheader(f"🏢 ĐỊNH GIÁ & TÀI CHÍNH CƠ BẢN: {tk} ({fund.get('sector', '')})")
        f_cols = st.columns(4)
        for idx, m in enumerate(fund["metrics"]):
            f_cols[idx].metric(label=m["label"], value=m["value"])

        # 3. Lá chắn FTMO & Kế hoạch vào lệnh 2 chiều (Kèm khóa an toàn)
    st.divider()
    top1_row = res["top5_df"].iloc[0] if not res["top5_df"].empty else None
    top1_score = float(top1_row["Điểm tương thích"]) if top1_row is not None else -1.0
    top1_status = str(top1_row["Trạng thái"]) if top1_row is not None else "Chờ tín hiệu"

    # Kiểm tra điều kiện an toàn trước khi cho phép giải ngân
    if top1_score <= 0:
        st.subheader("🎯 KẾ HOẠCH VÀO LỆNH: ⛔ ĐỨNG NGOÀI QUAN SÁT")
        st.error(f"🚫 KHÓA GIẢI NGÂN: Chiến lược Top 1 có Điểm tương thích âm ({top1_score}). Bối cảnh thị trường hiện tại bất lợi cho chiều {pos['direction']}, rủi ro cao.")
        display_size = "0 (KHÓA)"
    elif top1_status != "KÍCH HOẠT":
        st.subheader(f"🎯 KẾ HOẠCH VÀO LỆNH: ⏳ CHỜ TÍN HIỆU ({pos['direction']})")
        st.warning(f"⚠️ CHƯA ĐẠT ĐIỂM MUA/BÁN: Chiến lược Top 1 ({top1_row['Chiến lược']}) đang ở trạng thái '{top1_status}'. Chỉ đặt lệnh chờ, chưa vào tiền ngay.")
        # Rút gọn chữ: chỉ lấy số cổ phiếu/lot (bỏ chữ "Dự kiến:" và "(Lô 100)")
        short_size = pos["size_text"].replace(" (Lô 100)", "")
        display_size = f"{short_size} (Chờ)"
    else:
        st.subheader(f"🎯 KẾ HOẠCH VÀO LỆNH: ✅ {pos['direction']} (ĐÃ KÍCH HOẠT)")
        if pos["guard_status"] == "DANGER":
            st.error(pos["guard_msg"])
        elif pos["guard_status"] == "WARNING":
            st.warning(pos["guard_msg"])
        else:
            st.success(pos["guard_msg"])
        display_size = pos["size_text"].replace(" (Lô 100)", "")

    # Tách phần trăm rủi ro lên tiêu đề cột để số tiền bên dưới gọn đẹp 100%
    risk_parts = pos["risk_money"].split(" (")
    risk_val_short = risk_parts[0]
    risk_pct_label = f"Rủi ro ({risk_parts[1]}" if len(risk_parts) > 1 else "Rủi ro tối đa"

    p1, p2, p3, p4, p5 = st.columns(5)
    p1.metric("Giá hiện tại (Entry)", pos["entry"])
    p2.metric("Điểm cắt lỗ (SL)", pos["sl"])
    p3.metric("Chốt lời mục tiêu (TP)", pos["tp"])
    p4.metric(risk_pct_label, risk_val_short)
    p5.metric("Khối lượng chuẩn", display_size)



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

        # 5. Bảng xếp hạng Top 5 & Hiệu suất lợi nhuận 3 năm (Quy ra tiền)
    st.divider()
    st.subheader("🏆 TOP 5 CHIẾN LƯỢC TƯƠNG THÍCH NHẤT & HIỆU SUẤT 3 NĂM")
    st.dataframe(res["top5_df"], use_container_width=True, hide_index=True)

    if not res["top5_df"].empty:
        top1 = res["top5_df"].iloc[0]
        total_r_val = float(top1["Tổng lãi 3N (R)"])
        one_r_money = capital * (risk_pct / 100.0)
        net_profit_money = total_r_val * one_r_money
        currency_unit = "VND" if res["market_type"] == "VN" else "USD"

        st.markdown(f"**📈 Đánh giá tổng quan 3 năm của Chiến lược Top 1 ({top1['Chiến lược']}):**")
        s1, s2, s3, s4 = st.columns(4)
        s1.metric("Tổng số lệnh (3 năm)", f"{top1['Mẫu thử']} lệnh")
        s2.metric("Tổng Lãi/Lỗ (Đơn vị R)", f"{total_r_val:+.2f}R")
        s3.metric("Lãi/Lỗ quy đổi (1R = 1 lệnh)", f"{net_profit_money:+,.0f} {currency_unit}")
        s4.metric("Sụt giảm tối đa (Max DD)", str(top1["Max DD (R)"]))

        eq_df = meta.get("best_eq_df")
        if eq_df is not None and len(eq_df) > 1:
            fig_eq = go.Figure()
            fig_eq.add_trace(go.Scatter(
                x=eq_df["Ngày"], y=eq_df["Lợi nhuận (R)"],
                mode="lines+markers", name="Tăng trưởng vốn (R)",
                line=dict(color="#00E676" if total_r_val >= 0 else "#FF5252", width=2)
            ))
            fig_eq.update_layout(
                title="Đường Tăng Trưởng Lợi Nhuận Tích Lũy 3 Năm (Đơn vị: R)",
                height=300, template="plotly_dark", margin=dict(t=40, b=20, l=20, r=20)
            )
            st.plotly_chart(fig_eq, use_container_width=True)


    # 6. Báo cáo nhận định mang thương hiệu SYSRAERIC
    st.divider()
    st.subheader("🤖 BÁO CÁO PHÂN TÍCH TỪ GIÁM ĐỐC RỦI RO SYSRAERIC")
    st.markdown(res["ai_report"])
