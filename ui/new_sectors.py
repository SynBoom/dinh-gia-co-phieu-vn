from calendar import monthrange
from datetime import date
from typing import Any

import streamlit as st

from engines.v3_common import Case, Plan, ddm
from engines.v3_registry import evaluate
from funnel import liquidity
from normalizer import Block, check, raw
from store import Store
from ui.common import fmt, ss
from ui.comparison import compare
from ui.history import save_panel
from ui.overview import heading
from ui.scenarios import price_panel
from v3_data import Reports, fiscal

MESSAGES = {
    "HIGH_RECEIVABLES": "Phải thu khách hàng từ 30% tài sản",
    "LOW_CASH_CONVERSION": "CFO dưới 0,8 lần lợi nhuận",
    "NON_CALENDAR_TTM": "Bốn quý rời, niên độ tháng 6",
    "NONPOSITIVE_FCFE": "FCFE không dương",
    "MISSING_D1": "Thiếu cổ tức dự kiến",
    "WITHIN_TOLERANCE_CHECK_DATE": "Số cổ phiếu gần khớp, kiểm tra ngày hiệu lực",
    "MANUAL": "Số cổ phiếu xác nhận thủ công",
}


def defaults(values: dict[str, float]) -> None:
    for k, v in values.items():
        ss[k] = v


def controls(db: Any) -> dict[str, float]:
    fields = [("Ke (%)", 12.0, 6.0, 25.0), ("Tăng trưởng dài hạn (%)", 2.0, 0.0, 8.0)]
    if db.book not in ("BROKER", "INSURER"):
        fields.extend(
            [
                ("WACC (%)", 10.0, 8.0, 25.0),
                ("Tăng trưởng dòng tiền (%)", 5.0, -2.0, 12.0),
                ("Thuế suất (%)", 20.0, 0.0, 40.0),
            ]
        )
    if db.book in ("INFRA", "INSURER"):
        fields.append(("Tỷ lệ lợi nhuận dự kiến trả cổ tức (%)", 30.0, 0.0, 100.0))
    values = {}
    reset = {}
    st.subheader("Giả định định giá")
    st.caption(
        "Các mốc ban đầu là giả định thử. Dùng báo cáo kiểm toán và kế hoạch kinh doanh để điều chỉnh."
    )
    for i, (name, v, low, high) in enumerate(fields):
        key = f"sector_v3_{db.symbol}_{i}"
        reset[key] = v
        values[name] = st.slider(name, low, high, v, step=0.25, key=key)
        if "cổ tức" in name:
            st.caption(
                "Cổ tức năm tới giả định bằng tỷ lệ này nhân LNST cổ đông mẹ của kỳ. Đối chiếu nghị quyết ĐHĐCĐ. Đây không phải tỷ lệ trên mệnh giá."
            )
    st.button("Dùng lại số đề xuất", on_click=defaults, args=(reset,), width="stretch")
    return values


def one(db: Any, params: dict[str, float], basis: str, price: int) -> dict[str, Any]:
    s = db.symbol
    reports = Reports(
        s,
        db.asof,
        {k: db.files[s + "_" + k + ".json"]["data"] for k in ("IS", "BS", "CF")},
        6 if s == "CTD" else 12,
        db.book,
        basis == "FY",
    )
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
    d1 = None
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
    )
    case = Case(reports, end, db.decision, p)
    try:
        result = evaluate(case)
    except Block as e:
        if db.book != "INFRA" or str(e) != "CASH_DOMAIN" or d1 is None:
            raise
        result = case.finish(
            "DDM",
            {"DDM": ddm(p)},
            {},
            {"FCFF âm hoặc bằng 0. Chỉ minh họa DDM theo giả định cổ tức."},
        )
    check(result.per_share, "Chưa đủ số cổ phiếu")
    per = result.per_share or {}
    metrics = result.metrics
    notes = [
        MESSAGES.get(x, x.replace("FY_GAP_", "Lệch tổng quý tại "))
        for x in sorted(set(result.warnings) | alerts)
    ]
    if d1 is not None:
        metrics["D1"] = d1
    lines = []
    for k, label in [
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
        scenarios=[dict(name="Cơ sở", per_share=per[result.method])],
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
        f'<div class="quote"><div><small>{db.info["floor"]} · {play["name"]}</small>{title}</div><div><small>Đóng cửa {db.asof:%d/%m/%Y}</small><div class="hero-price">{fmt(price)} đ</div></div></div>',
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
        current = pair[requested]
        if "error" in current:
            st.info("Kỳ đã chọn bị khóa. Kiểm tra giả định hoặc chọn kỳ còn lại.")
            return
        q: dict[str, Any] = dict(current, comparison=pair)
        db.period_label = q["period_label"]
        st.subheader("Giá trị nội tại · " + db.period_label)
        st.caption("Phương pháp chính " + q["method"] + " · " + q["model_label"])
        if db.book == "BROKER":
            st.caption(
                "RI và P/B dùng chung ROE và tăng trưởng ổn định, không phải hai xác nhận độc lập."
            )
        if "FCFF" not in q["models"] and db.book == "INFRA":
            st.info(
                "Chưa có FCFF dương. DDM chỉ minh họa nếu doanh nghiệp thực sự có thể trả cổ tức đều."
            )
        else:
            price_panel(price, q["scenarios"][0]["per_share"])
        with st.expander("Chi tiết chỉ số kỳ đã chọn"):
            st.json(q["metrics"])
    save_panel(store, mode, db, params, q, slot)
