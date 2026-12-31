from pathlib import Path

import streamlit as st
import yaml

from analyst import digest, encode, trace
from app_title import TITLE
from cloud_session import keys_ui, private_store
from contract import diagnostic
from engines.v3_registry import PLUGINS
from funnel import calculate
from news import configured, ping, safe_review
from normalizer import Block
from sources import FROZEN, ONLINE, now
from ui.auto import reference
from ui.common import clear_mode, label, msg, reset, ss, theme
from ui.comparison import compare
from ui.history import history, save_panel
from ui.market import guard, load, reference_panel
from ui.midcycle import show_cycle
from ui.new_sectors import new_panel
from ui.overview import crosscheck, overview
from ui.review import review_panel
from ui.scenarios import assumptions, scenarios
from ui.screening import screening
from ui.sectors import sector_panel
from valuation import FALLBACK, select_basis


def render() -> None:
    CONFIG = yaml.safe_load(
        Path(__file__).parent.parent.joinpath("config.yaml").read_text(encoding="utf-8-sig")
    )
    PLAYBOOKS = yaml.safe_load(
        Path(__file__)
        .parent.parent.joinpath("sector_playbooks.yaml")
        .read_text(encoding="utf-8-sig")
    )
    theme()
    ss.setdefault("ticker", "HPG")
    ss.setdefault("page", "Định giá")
    store = private_store()
    with st.sidebar:
        st.markdown(
            f'<div class="brand"><span class="mark">◈</span> {TITLE}</div>',
            unsafe_allow_html=True,
        )
        mode = st.selectbox("Nguồn dữ liệu", [FROZEN, ONLINE], key="source", on_change=clear_mode)
        choice = st.radio(
            "Cơ sở định giá",
            ["TTM (4 quý gần nhất)", "BCTC Năm kiểm toán (FY)"],
            key="period_choice",
        )
        requested = "TTM" if choice.startswith("TTM") else "FY"
        st.caption("FY theo bảng năm của nguồn. API không xác nhận tình trạng kiểm toán.")
        demo = mode == FROZEN
        if demo:
            st.caption(
                "Dữ liệu mẫu đóng băng theo ngày ghi trên thẻ. Chọn Trực tuyến để dùng dữ liệu mới."
            )
        else:
            st.caption("Giá phiên đã kết thúc • Giờ Việt Nam")
        with st.form("lookup"):
            ticker = st.text_input("Mã cổ phiếu", max_chars=3, key="ticker").upper().strip()
            get = st.form_submit_button("Mở định giá", type="primary", width="stretch")
        force = st.button("Làm mới từ nguồn", disabled=demo, width="stretch")
        st.divider()
        label("Ngưỡng thanh khoản")
        floor = st.number_input(
            "Trung vị 20 phiên (tỷ đồng)", 0.0, 10000.0, float(CONFIG["median_billion"]), step=1.0
        )
        minimum = st.number_input(
            "Giá tối thiểu (đồng)", 0, 10000000, int(CONFIG["min_price"]), step=500
        )
        st.divider()
        label("Phản biện doanh nghiệp")
        keys_ui()
        st.caption(
            "Gemini → OpenRouter → LLMAPI · "
            + ("Đã cấu hình key" if configured() else "Chưa có key · Chỉ định lượng")
        )
        st.caption(
            "Kiểm tra gửi mẫu nhỏ tới từng cổng có key. Chỉ dùng Gemini Free không bật thanh toán."
        )
        if st.button("Kiểm tra kết nối AI", width="stretch", disabled=demo):
            ok, txt = ping(probe_model=True)
            (st.success if ok else st.warning)(txt)
        st.caption(
            "Chỉ gửi chỉ số và tin cho AI khi bấm yêu cầu phản biện. Xuất lịch sử trước khi đóng phiên Cloud."
        )
    expired = not demo and "data" in ss and ss.data.cafe.observed != now().date()
    if expired or get or force or ss.pop("load_now", False):
        ss.page = "Định giá"
        ss.pop("data", None)
        ss.pop("load_error", None)
        reset()
    page = st.segmented_control(
        "Trang",
        ["Định giá", "Bộ lọc HOSE", "Lịch sử", "Nhật ký giao dịch"],
        format_func=lambda x: "Bộ lọc 3 sàn" if x == "Bộ lọc HOSE" else x,
        key="page",
        label_visibility="collapsed",
        selection_mode="single",
    )
    if page == "Nhật ký giao dịch":
        from ui.journal import render as journal

        journal()
        return
    if "journal_version" in ss:
        from ui.journal import lock

        lock()
    if page == "Bộ lọc HOSE":
        screening(store, mode, floor, minimum, demo, CONFIG)
    elif page == "Lịch sử":
        history(store, mode)
    active_symbol = ss.data.symbol if "data" in ss else ticker
    manual_warning = (CONFIG.get("manual_overrides") or {}).get(active_symbol)
    if manual_warning:
        st.warning(manual_warning)

    if "data" not in ss and "load_error" not in ss:
        try:
            with st.spinner("Kiểm tra dữ liệu, giá và số cổ phiếu…"):
                ss.data = load(store, mode, force, ticker)
        except Exception as e:
            ss.load_error = msg(e)
    if "load_error" in ss:
        st.error(ss.load_error)
        st.info("Đã dừng tính toán. Kiểm tra mã và nguồn ở thanh bên. Không thay số liệu bằng 0.")
        st.stop()
    guard(ss.data, store)
    if ss.data.book in PLUGINS:
        try:
            new_panel(ss.data, store, mode, requested, PLAYBOOKS, floor, minimum)
        except (ValueError, KeyError, TypeError, IndexError, ArithmeticError) as exc:
            st.error("Tạm khóa định giá · " + msg(exc))
        reference_panel(ss.data)
        st.stop()
    if ss.data.book in ("BANK", "REAL_ESTATE"):
        try:
            sector_panel(ss.data, store, mode, requested, PLAYBOOKS, demo, floor, minimum)
        except (ValueError, KeyError, TypeError, IndexError, ArithmeticError) as exc:
            st.error("Tạm khóa định giá · " + msg(exc))
        reference_panel(ss.data)
        st.stop()
    db = select_basis(ss.data, requested)
    if db.basis_error:
        st.warning(FALLBACK)
        st.caption(db.basis_error)
    from sector_policy import AGRO, HEALTH

    play = PLAYBOOKS[db.book]
    if db.info["icb"] in HEALTH:
        play = play | {
            "focus": "Y tế và dược phẩm · kiểm tra dòng tiền cổ đông, tồn kho và cổ tức tiền mặt (FCFE + DDM)."
        }
    elif db.info["icb"] in AGRO or db.symbol == "PAN":
        play = play | {
            "focus": "Nông nghiệp và thủy sản · đối chiếu biên EBIT trung vị 5 năm, CAPEX và nợ vay."
        }
    price, n, cap = overview(db, mode, floor, minimum, play)
    left, right = st.columns([2.15, 1], gap="large")
    params, save_slot = assumptions(right, db)
    try:
        with left:
            if db.book == "FCFF" and (
                db.basis == "TTM" or db.info["icb"] in AGRO or db.symbol == "PAN"
            ):
                normalized = show_cycle(db, params["g"], params["WACC"], params["g dài hạn"], 20)
                if normalized and normalized["observed"] <= 0 and db.basis == "TTM":
                    with st.expander("Đối chiếu mô hình tái đầu tư V2.1", expanded=True):
                        reference(db, params)
            else:
                normalized = reference(db, params)
        q = calculate(db, params)
    except Exception as e:
        left.error("Tạm khóa định giá · " + msg(e))
        reference_panel(db)
        alt = select_basis(ss.data, "FY" if db.basis == "TTM" else "TTM")
        if alt.basis != db.basis:
            try:
                valid = calculate(alt, params) | {"period_warnings": alt.period_warnings}
                with left:
                    compare({db.basis: {"error": msg(e)}, alt.basis: valid}, db.symbol)
            except (ValueError, ArithmeticError, KeyError, TypeError) as exc:
                left.warning(msg(exc))
                with left:
                    compare(
                        {db.basis: {"error": msg(e)}, alt.basis: {"error": msg(exc)}}, db.symbol
                    )
        if (
            isinstance(e, Block)
            and db.basis == "FY"
            and str(e) in ("CAPEX_REVIEW", "INVALID_BALANCE")
        ):
            try:
                diag = diagnostic(db)
            except ValueError:
                st.stop()
            left.caption("Định giá vẫn bị khóa sau phản biện. Kiểm tra lại báo cáo năm gốc.")
            if ss.news and left.button(
                "Yêu cầu AI kiểm tra khoản mục", disabled=demo or bool(db.fallback)
            ):
                review = safe_review(diag, ss.news, True)
                left.caption(trace(review) or review.get("reason", ""))
                if "F12" in review["ai_flags"]:
                    c = review["critique"]
                    left.warning(
                        "F12 · " + c["warning"]["text"] + " · " + c["warning"]["evidence"]["ref"]
                    )
                    left.text(c["event"]["summary"])
                    left.link_button("Xem nguồn", c["event"]["url"])
                else:
                    left.info("Chưa có phản biện hợp lệ.")
        st.stop()
    if demo and db.symbol == "GVR":
        st.caption("Mẫu GVR · đối chiếu cổ phiếu theo thuyết minh quý III và Vietstock.")
    q["period_warnings"] = db.period_warnings
    pair = {db.basis: q.copy()}
    other = select_basis(ss.data, "FY" if db.basis == "TTM" else "TTM")
    try:
        if other.basis_error:
            raise Block(other.basis_error)
        pair[other.basis] = calculate(other, params) | {"period_warnings": other.period_warnings}
    except (ValueError, ArithmeticError, KeyError, TypeError) as err:
        pair[other.requested_basis] = {"error": msg(err)}
    q["comparison"] = pair
    q["recommendations"] = db.auto
    q["mid_cycle"] = normalized
    with left:
        compare(pair, db.symbol)
    finger = digest(encode(q))
    if ss.get("analysis") and ss.analysis[0] != finger:
        ss.analysis = None
    scenarios(left, db, q, price)
    reference_panel(db)
    save_panel(store, mode, db, params, q, save_slot)
    crosscheck(db, q, n, cap)
    review_panel(db, q, finger, demo)
