from dataclasses import asdict
from datetime import date
from typing import Any

import streamlit as st

from analyst import digest, encode
from engines.bank_ri import bank
from engines.realestate_rnav import property_value
from engines.v2_common import DISCLOSURE, VCB_REVISED, Confirmation, Snapshot
from funnel import liquidity
from normalizer import Block
from sources import FROZEN
from store import Store
from ui.auto import controls
from ui.common import fmt, pc, ss
from ui.comparison import compare
from ui.history import save_panel
from ui.overview import closing, heading
from ui.review import review_panel
from ui.scenarios import price_panel
from ui.share_picker import picker
from v2_critic import TOPICS
from v2_data import flags, latest_view, snapshot


def confirm(store: Store, mode: str, v: Snapshot, guide: dict[str, str]) -> Confirmation | None:
    recalled = store.recall(mode, v)
    if recalled:
        st.caption(
            f"Đã nhớ {fmt(recalled.number)} cổ phiếu · {recalled.source} · xác nhận ngày {recalled.confirmed_on}. Kiểm tra lại nếu doanh nghiệp thay đổi vốn."
        )
        if st.button("Xóa xác nhận và nhập lại"):
            store.forget(mode, v.symbol)
            st.rerun()
        return recalled
    origin = "Thuyết minh quý III" if mode == FROZEN and v.symbol == "ACB" else "VNDIRECT"
    n = v.shares.resolve(v.symbol, v.day, None)
    if n is not None:
        st.caption(
            f"{fmt(n)} cổ phiếu đang lưu hành · {origin} {v.shares.reported:%d/%m/%Y} đối chiếu Vietstock."
        )
        return None
    status = st.empty()
    status.error(
        f"Khóa giá trị mỗi cổ phiếu · VNDIRECT {fmt(v.shares.vndirect)} và Vietstock {fmt(v.shares.vietstock)} lệch trên 0,1%."
    )
    picker(
        v.symbol,
        ss.get("exchange", "HOSE"),
        {origin: int(v.shares.vndirect), "Vietstock": int(v.shares.vietstock)},
        f"sector_shares_{v.symbol}",
    )
    number = st.number_input(
        guide["label"],
        min_value=1,
        max_value=9007199254740991,
        value=None,
        step=1,
        key=f"sector_shares_{v.symbol}",
    )
    st.caption(guide["help"])
    if number:
        st.caption(f"Đã nhập {fmt(number)} cổ phiếu {v.symbol}")
    source = st.selectbox(
        "Nguồn xác nhận",
        ["Vietstock", "CafeF", "HOSE"],
        index=None,
        key=f"sector_source_{v.symbol}",
    )
    st.caption("Chọn nơi bạn vừa kiểm tra số cổ phiếu có hiệu lực tại phiên giá.")
    if not number or not source:
        return None
    if st.checkbox(
        f"Tôi xác nhận {fmt(number)} cổ phiếu {v.symbol} tại ngày {v.day:%d/%m/%Y} theo {source}",
        key=f"sector_ok_{v.symbol}_{number}_{source}",
    ):
        status.empty()
        proof = Confirmation(v.symbol, v.day, number, source, str(v.day))
        store.confirm(mode, v, proof)
        return proof
    return None


def show_metrics(m: dict[str, float], is_bank: bool) -> None:
    rows = {
        "ROE thực tế của cổ đông mẹ": pc(m["ROE"]),
        "Lợi ích cổ đông thiểu số đã tách": fmt(m["NCI"] / 1e9) + " tỷ đ",
        "Vốn thuộc cổ đông mẹ": fmt(m["parent"] / 1e9) + " tỷ đ",
    }
    if is_bank:
        rows.update(
            {
                "NIM ước tính · biên lãi thuần": pc(m["nim"]),
                "Chi phí dự phòng / Tổng thu nhập hoạt động": pc(m["provision"]),
            }
        )
    else:
        rows.update(
            {
                "Hàng tồn kho / Tổng tài sản": pc(m["inventory"]),
                "Người mua trả trước ngắn hạn": fmt(m["advances"] / 1e9) + " tỷ đ",
                "Nợ vay / Vốn chủ hợp nhất": pc(m["leverage"]),
                "Dòng tiền kinh doanh": fmt(m["cfo"] / 1e9) + " tỷ đ",
            }
        )
    st.table([{"Chỉ tiêu kỳ chọn": " " + k, "Giá trị": v} for k, v in rows.items()])
    if is_bank:
        st.caption(
            "NIM ước tính bằng thu nhập lãi thuần chia bình quân tài sản sinh lãi đầu và cuối kỳ. Mẫu số dùng số thuần liên ngân hàng, cho vay khách hàng, chứng khoán kinh doanh và đầu tư. Có thể khác cách tính của ngân hàng."
        )
    for code in flags(m):
        st.caption(TOPICS[code][1])


def sector_panel(
    db: Any,
    store: Store,
    mode: str,
    requested: str,
    books: dict[str, Any],
    demo: bool,
    floor: float,
    minimum: int,
) -> None:
    s = db.symbol
    play = books[db.book]
    is_bank = db.book == "BANK"
    v, price, fy_metrics = snapshot(db)
    issue = ""
    current = None
    try:
        v, current = latest_view(db, v)
    except (ValueError, ArithmeticError, KeyError, TypeError, IndexError) as exc:
        issue = "Không dựng được TTM · " + str(exc)
        st.warning(issue + " · Hiển thị BCTC năm.")
    use = requested == "TTM" and current is not None
    m = current if use and current is not None else fy_metrics
    db.period_label = v.trailing.label if use and v.trailing else f"FY{db.fy}"
    end = v.trailing.end if use and v.trailing else date(db.fy, 12, 31)
    age = (db.asof - end).days
    title = heading(s, db.info["name"], play)
    st.markdown(
        f'<div class="quote"><div><small>{db.info.get("floor", "HOSE")} · {play["name"]} · {db.period_label}</small>{title}<small>Giá ngày {db.asof:%d/%m/%Y} · Báo cáo đến {end:%d/%m/%Y} · Trễ {age} ngày</small></div>{closing(price)}</div></div>',
        unsafe_allow_html=True,
    )
    tape = {r["date"]: r for r in db.files[s + "_price.json"]["data"] if r["date"] <= str(db.asof)}
    try:
        if liquidity(tape, sorted(tape, reverse=True)[:20]) < floor or price < minimum:
            st.error("Thanh khoản dưới chuẩn giao dịch")
    except Block:
        st.error("Chưa xác nhận được thanh khoản 20 phiên.")
    if v.annual.version == VCB_REVISED:
        st.info(
            f"VCB · Dùng số năm {db.fy} đã trình bày lại theo Kiểm toán Nhà nước, công bố ngày {DISCLOSURE:%d/%m/%Y}."
        )
    if not use and db.asof > date(db.fy + 1, 6, 30):
        st.warning("Độ trễ BCTC > 6 tháng so với ngày giá")
    left, right = st.columns([1.6, 1], gap="large")
    with right:
        st.subheader("Giả định định giá")
        label = "ROE kỳ vọng (%)" if is_bank else "ROE mục tiêu (%)"
        control = controls(db, m["ROE"] * 100)
        save_slot = st.container()
        roe, ke, growth = control["roe"], control["ke"], control["t"]
        delta = 0.0
        if not is_bank:
            delta = st.number_input(
                play["guide"]["label"], value=0.0, step=1.0, key=f"sector_land_{s}"
            )
            st.caption(books["HOLDING"]["guide"]["help"])
            st.caption(play["guide"]["help"])
    with left:
        if getattr(db, "resolved", None):
            proof = None
            st.caption(f"{fmt(db.resolved)} cổ phiếu · " + " / ".join(db.decision.sources))
        else:
            proof = confirm(store, mode, v, books["guidance"]["shares"])
        n = v.shares.resolve(s, v.day, proof)
        if n and proof:
            st.success(
                "Đã dùng số cổ phiếu xác nhận thủ công và lưu cho các lần sau khi dữ liệu nguồn còn khớp."
            )
        show_metrics(m, is_bank)
    if growth >= min(roe, ke):
        st.warning(
            "Chọn tăng trưởng dài hạn thấp hơn ROE và Ke. Nếu ROE không dương, mô hình ổn định chưa phù hợp."
        )
    applied_roe = roe / 100
    params = {label: applied_roe * 100, "Ke (%)": ke, "Tăng trưởng (%)": growth}
    if not is_bank:
        params["Chênh lệch đất (tỷ đồng)"] = delta
    pair: dict[str, Any] = {}
    for basis, ind in (("TTM", current), ("FY", fy_metrics)):
        ttm = basis == "TTM"
        t = v.trailing if ttm else None
        if ind is None:
            pair[basis] = {"error": issue}
            continue
        stop = t.end if t else date(db.fy, 12, 31)
        target = applied_roe
        try:
            if is_bank:
                b = bank(v, ke / 100, growth / 100, ttm=ttm, target_roe=target, confirmation=proof)
                per = b.ri_per_share
                detail = asdict(b)
            else:
                r = property_value(
                    v, ke / 100, growth / 100, delta, ttm=ttm, target_roe=target, confirmation=proof
                )
                per = r.per_share
                detail = asdict(r)
        except Block as exc:
            pair[basis] = {"error": "Kiểm tra giả định · " + str(exc)}
            continue
        pair[basis] = dict(
            symbol=s,
            method=db.book,
            icb=v.icb,
            as_of=str(db.asof),
            price=price,
            basis=basis,
            requested=requested,
            report_end=str(stop),
            report_age_days=(db.asof - stop).days,
            version=v.annual.version,
            metrics=ind,
            flags=flags(ind),
            shares=n,
            confirmation=asdict(proof) | {"day": str(v.day)} if proof else None,
            detail=detail,
            scenarios=[dict(name="Cơ sở", per_share=per)] if n else [],
            period_label=detail["basis"],
            period_warnings=list(t.notes) if t else [],
            ke=ke / 100,
            growth=growth / 100,
        )
    compare(pair, s)
    q = pair["TTM" if use else "FY"].copy()
    if "error" in q:
        return
    q["comparison"] = pair
    q["recommendations"] = db.auto
    detail = q["detail"]
    with st.container(gap=None):
        with st.container(key="sector_result"):
            if is_bank:
                st.subheader("Thu nhập thặng dư và cổ tức")
                if n:
                    for col, name, k in zip(
                        st.columns(3),
                        ("Thu nhập thặng dư (RI)", "Chiết khấu cổ tức (DDM)", "Đối chiếu P/B"),
                        ("ri_per_share", "ddm_per_share", "pb_per_share"),
                        strict=True,
                    ):
                        col.metric(name, fmt(detail[k]) + " đ")
                    st.caption(
                        f"Giá trị sổ sách mỗi cổ phiếu {fmt(detail['bvps'])} đ · Ba phép tính cùng giả định tăng trưởng ổn định nên có thể trùng nhau."
                    )
            else:
                st.subheader("Giá trị sổ sách điều chỉnh")
                st.caption(
                    f"Giá trị theo P/B {fmt(detail['base'] / 1e9)} tỷ đồng · Chênh lệch ròng {delta:g} tỷ đồng, cộng một lần."
                )
            st.caption(f"P/B hợp lý theo ROE · {detail['pb']:.2f} lần")
        price_panel(price, q["scenarios"][0]["per_share"] if n else None)
    finger = digest(encode(q))
    if ss.analysis and ss.analysis[0] != finger:
        ss.analysis = None
    if n:
        save_panel(store, mode, db, params, q, save_slot)
    else:
        st.info("Chờ xác nhận số cổ phiếu để tính giá trị mỗi cổ phiếu và lưu phân tích.")
    review_panel(db, q, finger, demo)
