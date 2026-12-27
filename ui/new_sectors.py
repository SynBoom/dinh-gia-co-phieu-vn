import json
from calendar import monthrange
from datetime import date
from typing import Any

import streamlit as st

from cloud_session import private_store
from engines.v3_common import Case, Plan, ddm, sustainable
from engines.v3_registry import evaluate
from funnel import liquidity
from normalizer import Block, check, raw
from sector_rates import LIMITS, reports_for
from store import Store
from ui.auto import remember, restore
from ui.common import fmt, ss
from ui.comparison import compare
from ui.history import save_panel
from ui.midcycle import show_cycle
from ui.overview import closing, heading
from ui.scenarios import price_panel
from v3_data import fiscal

MESSAGES = {
    "NCI_RISK": "Rà soát tỷ trọng lợi ích cổ đông thiểu số.",
    "DEBT_RISK": "Kiểm tra nợ vay hợp nhất và khả năng chuyển tiền về công ty mẹ.",
    "FVTPL_SIGN": "Dấu lãi/lỗ FVTPL bất thường. Giữ số gốc, kiểm tra thuyết minh. RI và P/B dùng lợi nhuận mẹ.",
    "HIGH_RECEIVABLES": "Phải thu khách hàng từ 30% tài sản",
    "LOW_CASH_CONVERSION": "CFO dưới 0,8 lần lợi nhuận",
    "NON_CALENDAR_TTM": "Bốn quý rời, niên độ tháng 6",
    "NONPOSITIVE_FCFE": "FCFE không dương",
    "MISSING_D1": "Thiếu cổ tức dự kiến",
    "WITHIN_TOLERANCE_CHECK_DATE": "Số cổ phiếu gần khớp, kiểm tra ngày hiệu lực",
    "MANUAL": "Số cổ phiếu xác nhận thủ công",
}


FIELDS = {
    "ke": ("Ke (%)", 9.5, 25.0),
    "t": ("Tăng trưởng dài hạn (%)", 0.0, 8.0),
    "w": ("WACC (%)", 8.0, 25.0),
    "g": ("Tăng trưởng dòng tiền (%)", -2.0, 15.0),
    "tax": ("Thuế suất (%)", 0.0, 40.0),
    "m": ("Δ biên hoạt động (điểm %)", -5.0, 5.0),
    "payout": ("Tỷ lệ lợi nhuận dự kiến trả cổ tức (%)", 0.0, 100.0),
}


def controls(db: Any) -> dict[str, float]:
    scope = f"manual:v3:{db.mode}:{db.symbol}"
    if scope not in ss:
        saved = private_store().get(scope)
        ss[scope] = json.loads(saved[0]) if saved else {}
    manual = ss[scope]
    reset = {}
    values = {}
    st.subheader("Giả định định giá")
    if db.book == "BROKER":
        st.caption(
            "ROE chu kỳ = bình quân 5 năm của LNST mẹ / vốn mẹ bình quân đầu và cuối năm. Xem kết quả từng kỳ ở cột đối chiếu."
        )
    for name, (value, note) in db.auto.items():
        title, low, high = FIELDS[name]
        if name == "g":
            low, high = map(float, LIMITS[db.book])
        key = f"sector_v3_{db.symbol}_{name}"
        reset[key] = round(float(value), 2)
        initial = float(manual.get(name, reset[key]))
        values[title] = st.slider(
            title,
            low,
            high,
            initial,
            step=0.01,
            key=key,
            on_change=remember,
            args=(scope, name, key),
        )
        unit = " điểm %" if name == "m" else "%"
        st.caption(
            f"{note} → Đề xuất {reset[key]:.2f}{unit}"
            + (" · Đang chỉnh tay" if name in manual else "")
        )
        if name == "payout":
            st.caption(
                "D1 = tỷ lệ chi trả × LNST mẹ. Đối chiếu nghị quyết cổ tức tiền mặt, không dùng tỷ lệ trên mệnh giá."
            )
    if db.book == "HOLDING":
        from sources import PLAY

        guide = PLAY["HOLDING"]["guide"]
        st.error(
            "**Cảnh báo Tập đoàn Đa ngành:** Khi SOTP = 0, giá trị Cơ sở dựa trên vốn chủ sổ sách thuộc cổ đông mẹ và P/B có áp sàn lịch sử nếu đủ dữ liệu. "
            "Hệ thống CHƯA định giá riêng phần chênh lệch theo thị trường của các công ty con/liên kết niêm yết. "
            "Chỉ nhập thêm phần chênh lệch chưa phản ánh trong giá nền để tránh tính trùng."
        )
        values[guide["label"]] = st.number_input(
            guide["label"], value=0.0, key="sector_sotp_" + db.symbol
        )
        st.caption(
            "**1. Tìm số liệu** · Xem mục “Định giá từng phần (SOTP)” trong báo cáo của SSI, VNDIRECT, Vietcap hoặc HSC. "
            "Hoặc xem thuyết minh đầu tư vào công ty con/liên kết trên BCTC hợp nhất, đối chiếu BCTC riêng để lấy giá trị ghi sổ khoản đầu tư nếu cần. "
            "Chênh lệch = số CP sở hữu × thị giá hiện tại − giá trị ghi sổ tương ứng. Nếu chiết khấu 20% trên phần chênh lệch, nhân phần này với 0,8 một lần."
        )
        st.caption(
            "**2. Nhập theo TỶ ĐỒNG** · Mặc định 0. Chia số đồng cho 1 tỷ. Chỉ nhập phần ròng sau thuế thuộc cổ đông mẹ, có thể âm. "
            "Không nhập toàn bộ vốn hóa hoặc giá mục tiêu. Sàn P/B vẫn giữ nguyên khi nhập."
        )
        st.caption(
            "**3. Ví dụ VIC** · Với khoảng 7,76 tỷ CP và giá nền 64.628 đ/cp, giả sử chênh lệch ròng của các khoản đầu tư như VHM, VRE, VPL là +200.000 tỷ đồng. "
            "Nhập `200000` sẽ cộng khoảng 25.766 đ/cp, lên khoảng 90.394 đ/cp. Để bằng thị giá minh họa 236.800 đ/cp cần khoảng 1.336.000 tỷ đồng chênh lệch. "
            "Đây là phép tính ngược, không phải số liệu sở hữu hay giá mục tiêu."
        )
    st.button("Dùng lại số đề xuất", on_click=restore, args=(scope, reset), width="stretch")
    return values


def one(db: Any, params: dict[str, float], basis: str, price: int) -> dict[str, Any]:
    s = db.symbol
    reports = reports_for(db, basis == "FY")
    if basis == "FY":
        check(
            reports.close == 12,
            "CTD chốt năm 30/06. Chưa xác minh BCTC năm cùng niên độ, không dùng năm lịch thay thế.",
        )
        end = date(db.fy, 12, 31)
    else:
        check(db.latest_quarter is not None, "Thiếu báo cáo quý")
        y, q = db.latest_quarter
        end = date(y, q * 3, monthrange(y, q * 3)[1])
    alerts: set[str] = set()
    if db.book in ("TECH", "BUILD", "INFRA", "HOLDING") and reports.scope_break(end):
        alerts.add(
            "Thay đổi phạm vi hợp nhất trong kỳ TTM — nên đối chiếu thêm cơ sở BCTC Năm kiểm toán (FY) · Dấu hiệu thống kê, có thể do mùa vụ."
        )
    d1 = None
    income = 0.0
    payout = 0.0
    illustrative = False
    if db.book in ("INSURER", "INFRA"):
        payout = params["Tỷ lệ lợi nhuận dự kiến trả cổ tức (%)"] / 100
        income = reports.flow("IS", "isa22", end, alerts)
        if income > 0 and payout:
            d1 = income * payout
    p = Plan(
        params["Ke (%)"] / 100,
        params["Tăng trưởng dài hạn (%)"] / 100,
        params.get("WACC (%)", 10) / 100,
        params.get("Tăng trưởng dòng tiền (%)", 5) / 100,
        params.get("Thuế suất (%)", 20) / 100,
        d1,
        sotp_billion=next((v for k, v in params.items() if "(SOTP," in k), 0.0),
        pb_history=tuple(getattr(db, "pb_history", {}).values()),
        margin_delta=params.get("Δ biên hoạt động (điểm %)", 0) / 100,
    )
    case = Case(reports, end, db.decision, p)
    try:
        result = evaluate(case)
    except Block as e:
        if (
            db.book != "INFRA"
            or (str(e) != "CASH_DOMAIN" and not str(e).startswith("FCFF chuẩn hóa"))
            or d1 is None
        ):
            raise
        illustrative = not sustainable(payout * 100, getattr(db, "payout_history", {}), db.fy)
        result = case.finish(
            "DDM",
            {"DDM": ddm(p)},
            {},
            {
                "FCFF không dương. DDM chỉ minh họa vì tỷ lệ chọn hoặc lịch sử chi tiền mặt ít nhất 3 trong 5 năm chưa đạt 20%."
                if illustrative
                else "FCFF không dương. Dùng DDM theo tỷ lệ chi trả ước tính từ 20% trong ít nhất 3 trong 5 năm."
            },
        )
    check(result.per_share, "Chưa đủ số cổ phiếu")
    per = result.per_share or {}
    metrics = result.metrics
    if db.book in ("HOLDING", "BROKER", "INSURER"):
        metrics["NCI"] = case.bs("bsa210")
    notes = [
        MESSAGES.get(x, x.replace("FY_GAP_", "Lệch tổng quý tại "))
        for x in sorted(set(result.warnings) | alerts)
    ]
    if d1 is not None:
        metrics.update(D1=d1, income=income, payout=payout)
    lines = []
    for k, label in [
        ("NCI_ratio", "Lợi ích thiểu số / vốn hợp nhất"),
        ("Debt_ratio", "Nợ vay hợp nhất / vốn mẹ"),
        ("ROE_5Y", "ROE 5 năm"),
        ("ROE", "ROE"),
        ("receivables_assets", "Phải thu / tài sản"),
        ("CFO_NET", "CFO / LNST"),
        ("FCFF", "FCFF"),
        ("D1", "Cổ tức giả định"),
    ]:
        if k in metrics:
            v = metrics[k]
            text = (
                f"{v:.2f} lần"
                if k == "CFO_NET"
                else f"{fmt(v / 1e9)} tỷ đ"
                if k in ("D1", "FCFF")
                else f"{v:.2%}"
            )
            lines.append(label + " " + text)
    return dict(
        v3=True,
        illustrative=illustrative,
        values=result.values,
        plan=vars(p),
        pb_history=getattr(db, "pb_history", {}),
        payout_history=getattr(db, "payout_history", {}),
        symbol=s,
        price=price,
        as_of=str(db.asof),
        basis=basis,
        report_end=str(end),
        report_age_days=(db.asof - end).days,
        period_label="TTM " + fiscal(end, reports.close) if basis == "TTM" else f"FY{db.fy}",
        model_label=" · ".join(k + " " + fmt(v) + " đ" for k, v in per.items()),
        summary=" · ".join(lines),
        metrics=metrics,
        method=result.method,
        flags=notes,
        period_warnings=notes,
        shares=db.resolved,
        scenarios=[] if illustrative else [dict(name="Cơ sở", per_share=per[result.method])],
        models=per,
        exchange=db.info["floor"],
    )


def new_panel(
    db: Any,
    store: Store,
    mode: str,
    requested: str,
    books: dict[str, Any],
    floor: float,
    minimum: int,
) -> None:
    s = db.symbol
    price = raw(db, s, str(db.asof))
    play = books[db.book]
    title = heading(s, db.info["name"], play)
    st.markdown(
        f'<div class="quote"><div><small>{db.info["floor"]} · {play["name"]} · Giá ngày {db.asof:%d/%m/%Y}</small>{title}</div>{closing(price)}</div></div>',
        unsafe_allow_html=True,
    )
    if db.fallback:
        st.warning("Cache cũ · " + ", ".join(db.fallback))
    tape = {r["date"]: r for r in db.files[s + "_price.json"]["data"] if r["date"] <= str(db.asof)}
    try:
        med = liquidity(tape, sorted(tape, reverse=True)[:20])
        st.caption(f"Trung vị khớp lệnh 20 phiên · {med:.2f} tỷ đồng")
        if med < floor or price < minimum:
            st.error("Thanh khoản dưới chuẩn giao dịch")
    except Block:
        st.error("Chưa xác nhận được thanh khoản 20 phiên.")
    left, right = st.columns([2, 1], gap="large")
    with right, st.container(border=True):
        params = controls(db)
        slot = st.container()
    pair: dict[str, Any] = {}
    for key in ("TTM", "FY"):
        try:
            pair[key] = one(db, params, key, price)
        except (ValueError, TypeError, KeyError, ArithmeticError) as exc:
            label = "TTM" if key == "TTM" else "FY · 30/06" if s == "CTD" else f"FY{db.fy}"
            reason = {
                "CASH_DOMAIN": "Dòng tiền không dương nên chưa thể chiết khấu tăng trưởng đều.",
                "ROE_LIMIT": "ROE phải lớn hơn tăng trưởng dài hạn.",
                "KE_LIMIT": "Ke phải lớn hơn tăng trưởng dài hạn.",
                "WACC_TAX": "Kiểm tra WACC và tăng trưởng dài hạn.",
                "DDM_DOMAIN": "Cần cổ tức tiền mặt dương.",
                "MISSING_OR_INVALID D1_PARENT_VND": "Thiếu giả định cổ tức tiền mặt dương.",
            }.get(str(exc), str(exc))
            pair[key] = dict(period_label=label, error=reason)
    with left:
        compare(pair, s)
        cycle = None
        if requested == "TTM" and db.book in ("TECH", "INFRA"):
            cycle = show_cycle(
                db,
                params[FIELDS["g"][0]],
                params[FIELDS["w"][0]],
                params[FIELDS["t"][0]],
                params[FIELDS["tax"][0]],
            )
        current = pair[requested]
        if current.get("illustrative"):
            slot.button("Lưu phân tích", disabled=True, width="stretch")
            with st.container(key="price_position"):
                st.info("Chưa thể so sánh với thị giá hoặc lưu khi thiếu Cơ sở chính thức.")
            return
        if "error" in current:
            with st.container(key="price_position"):
                st.info("Chưa thể so sánh giá khi thiếu giá trị Cơ sở hợp lệ.")
            if db.book == "INFRA" and params[FIELDS["payout"][0]] == 0:
                slot.button("Lưu phân tích", disabled=True, width="stretch")
                st.caption(
                    "Tỷ lệ chi trả đang đặt ở 0% sau làm tròn. Chỉ thử DDM nếu có bằng chứng về cổ tức tiền mặt."
                )
            if cycle:
                st.caption(
                    "Chỉ có tham chiếu chuẩn hóa. Chưa có giá trị Cơ sở để lưu hoặc so sánh với thị giá."
                )
                return
            st.info("Kỳ đã chọn bị khóa. Kiểm tra giả định hoặc chọn kỳ còn lại.")
            return
        q: dict[str, Any] = dict(current, comparison=pair, recommendations=db.auto, mid_cycle=cycle)
        db.period_label = q["period_label"]
        st.subheader("Giá trị nội tại · " + db.period_label)
        st.caption("Phương pháp chính " + q["method"] + " · " + q["model_label"])
        if db.book == "BROKER":
            st.caption(
                "RI và P/B dùng chung ROE và tăng trưởng ổn định, không phải hai xác nhận độc lập."
            )
        if "FCFF" not in q["models"] and db.book == "INFRA":
            st.info(
                "DDM dự phòng dựa trên chi trả ước tính từ 20% ba năm liên tiếp. Kiểm tra khả năng duy trì cổ tức."
            )
        price_panel(price, q["scenarios"][0]["per_share"])
        with st.expander("Chi tiết chỉ số kỳ đã chọn"):
            st.json(q["metrics"])
    save_panel(store, mode, db, params, q, slot)
