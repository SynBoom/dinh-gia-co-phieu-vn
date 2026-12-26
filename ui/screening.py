from typing import Any

import pandas as pd
import streamlit as st

from cloud_session import public_store
from funnel import (
    FLAGS,
    from_csv,
    scan,
    screen,
    symbols,
)
from market_v3 import MarketFeed as Feed
from store import Store, pack
from ui.common import go, msg, ss


def screening(
    store: Store, mode: str, floor: float, minimum: int, demo: bool, config: dict[str, Any]
) -> None:
    st.title("Bộ lọc thanh khoản")
    exchange = st.selectbox("Sàn giao dịch", ["HOSE", "HNX", "UPCOM"])
    store = public_store(store)
    if exchange == "UPCOM":
        st.warning("UPCOM · Biên độ thông thường ±15%. Cẩn trọng với phiên không có thanh khoản.")
    st.caption("01   Thanh khoản     /     02   Sức khỏe doanh nghiệp     /     03   Định giá")
    group = st.radio("Đầu vào", ["Toàn sàn", "Danh sách mã", "CSV FireAnt"], horizontal=True)
    selected = None
    if group == "Danh sách mã":
        selected = symbols(
            st.text_area(
                "Nhập mã, cách nhau bằng dấu phẩy hoặc xuống dòng", "HPG, MWG, PNJ, FRT, DGW, VNM"
            )
        )
    elif group == "CSV FireAnt":
        upload = st.file_uploader("CSV có cột Mã, Mã CK, Symbol hoặc Ticker", type="csv")
        selected = []
        if upload:
            try:
                selected = from_csv(upload.getvalue())
            except Exception as e:
                st.error(msg(e))
        st.caption(f"Đọc được {len(selected)} mã")
    c1, c2 = st.columns(2)
    cap = c1.slider("Số mã tối đa sang tầng 1", 30, 100, config["max_scan"], 5)
    final = c2.slider("Số ứng viên tối đa", 5, 12, config["shortlist"])
    fingerprint = pack([exchange, mode, floor, minimum, selected, cap, final])
    if st.button("Quét thanh khoản", type="primary", disabled=selected == []):
        ss.pop("stage", None)
        ss.pop("scan", None)
        try:
            feed = Feed(store, mode)
            feed.floor = exchange
            with st.spinner("Đang đọc phiên và phân ngành…"):
                day, rows = scan(feed, selected, floor, minimum)
            ss.scan = (fingerprint, day, rows, feed.stale)
        except Exception as e:
            st.error(msg(e))
    if ss.get("scan") and ss.scan[0] == fingerprint:
        _, day, rows, stale = ss.scan
        if stale:
            st.error("Đang dùng cache cũ cho " + ", ".join(stale))
        passed = [r for r in rows if r["Trạng thái"] == "Đạt"]
        todo = [
            r
            for r in passed
            if not demo
            or r["Mã"]
            in (
                "HPG",
                "MWG",
                "PNJ",
                "DGW",
                "FRT",
                "VNM",
                "VCB",
                "MBB",
                "KDH",
                "NLG",
                "ACB",
                "TCB",
                "GVR",
                "NKG",
                "PVS",
                "SHS",
                "IDC",
                "ACV",
                "VEA",
            )
        ][:cap]
        a, b, c = st.columns(3)
        a.metric("Mã đã kiểm tra", len(rows))
        b.metric("Đạt thanh khoản và ngành", len(passed))
        c.metric("Tới tầng 1", len(todo))
        st.caption(
            f"Phiên cuối {day} • Xếp theo trung vị giá trị khớp lệnh. Không tính thỏa thuận."
        )
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=300)
        if demo:
            st.info(
                "Bộ lọc mẫu HOSE giữ mốc V2.1. HNX và UPCOM chỉ có mẫu đại diện. Chuyển sang Trực tuyến để mở rộng."
            )
        if st.button(
            "Sàng lọc báo cáo tài chính", disabled=not todo or bool(stale), type="primary"
        ):
            bar = st.progress(0)

            def progress(i: int, n: int, s: str) -> None:
                bar.progress(i / n, text=f"Đang đọc {s} · {i + 1}/{n}")

            ss.stage = (fingerprint, screen(Feed(store, mode), todo, day, final, progress))
            bar.empty()
        if ss.get("stage") and ss.stage[0] == fingerprint:
            stage = ss.stage[1]
            if len(stage) < len(todo):
                st.warning("Nguồn giới hạn truy cập. Đã giữ các mã xử lý xong. Thử tiếp sau.")
            st.subheader("Kết quả sàng lọc")
            st.dataframe(pd.DataFrame(stage), hide_index=True, width="stretch")
            choices = [r["Mã"] for r in stage if r["Kết quả"] == "Ứng viên"]
            if choices:
                choice = st.selectbox("Ứng viên để phân tích", choices)
                st.button("Xem định giá " + choice, on_click=go, args=(choice,), type="primary")
            else:
                st.warning("Không còn ứng viên đủ điều kiện.")
    with st.expander("Quy tắc F01–F12 và điều kiện loại"):
        st.write(
            "Loại nếu vốn chủ không dương, lỗ công ty mẹ hai năm liên tiếp hoặc doanh thu giảm ít nhất 40% sau hai năm kèm CFO không dương. Xếp theo số cờ rủi ro rồi thanh khoản. F10 chỉ để rà soát đầu tư. F09 và F12 dành riêng cho AI sau khi đối chiếu tin và dữ liệu hợp lệ."
        )
        for k, v in FLAGS.items():
            st.write(k + " · " + v)
    st.stop()
