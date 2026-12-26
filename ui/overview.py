import html
from typing import Any

import streamlit as st

from funnel import (
    FLAGS,
    evaluate,
    liquidity,
)
from normalizer import market
from ui.common import fmt, label, pc


def heading(symbol: str, name: str, play: dict[str, Any], locked: bool = False) -> str:
    investors = html.escape(" / ".join(play["investors"]))
    title = "Triết lý dự kiến · V2 chưa mở" if locked else "Triết lý định giá"
    return (
        f'<div class="co">{html.escape(symbol)}　{html.escape(name)}</div>'
        f'<div class="philosophy">{title} · {investors}</div>'
        f'<div class="focus-line">{html.escape(play["focus"])}</div>'
    )


def closing(price: int) -> str:
    return (
        '<div class="quote-price"><div class="quote-credit">Thiết kế &amp; Phát triển bởi <strong>PHAM THANH</strong></div>'
        f'<small>Đóng cửa · đồng/cp</small><div class="hero-price">{fmt(price)}</div>'
    )


def overview(
    db: Any, mode: str, floor: float, minimum: int, play: dict[str, Any]
) -> tuple[int, int, int]:
    s = db.symbol
    price, n, cap = market(db, s)
    try:
        tape = {
            r["date"]: r for r in db.files[s + "_price.json"]["data"] if r["date"] <= str(db.asof)
        }
        days = sorted(tape, reverse=True)[:20]
        med = liquidity(tape, days)
    except Exception:
        med = None
    st.markdown(
        f"""<div class="quote"><div><small>{db.info.get("floor", "HOSE")}　 /　 {html.escape(db.info["industry"])}　 /　 {db.book}</small>
    {heading(s, db.info["name"], play)}
    <small>Giá ngày {db.asof:%d/%m/%Y}　 ·　 {db.period_label} · {db.period_end:%d/%m/%Y} · Trễ {(db.asof - db.period_end).days} ngày　 ·　 {html.escape(mode)}</small></div>
    {closing(price)}<small>GTKL 20 phiên · {f"{med:.1f}" if med is not None else "—"} tỷ</small></div></div>""",
        unsafe_allow_html=True,
    )
    if (med is not None and med < floor) or price < minimum:
        st.error("Thanh khoản dưới chuẩn giao dịch")
    if med is None:
        st.error("Không đủ dữ liệu để xác nhận thanh khoản 20 phiên.")
    if db.fallback:
        st.error("Đang dùng dữ liệu lưu trước do lỗi nguồn · " + ", ".join(db.fallback))
    try:
        f = evaluate(db)
        if f["severe"]:
            st.error(
                "Doanh nghiệp suy giảm nghiêm trọng. Đã loại ở tầng 1, chỉ hiển thị theo truy vấn trực tiếp."
            )
        if f["flags"]:
            st.caption(
                f"Sàng lọc FY{db.fy} · " + "  •  ".join(k + " " + FLAGS[k] for k in f["flags"])
            )
    except Exception:
        st.warning("Thiếu lịch sử sàng lọc nhiều năm.")
    return price, n, cap


def crosscheck(db: Any, q: dict[str, Any], n: int, cap: int) -> None:
    st.divider()
    metric = q["metrics"]
    label("Kiểm tra chéo • " + db.period_label)
    for col, (name, v) in zip(
        st.columns(5),
        [
            ("ROIC", pc(metric["ROIC"])),
            ("CFO/LNST", pc(metric["CFO_NI"])),
            ("P/E", metric["PE"]),
            ("P/S", metric["PS"]),
            ("EV/EBITDA", metric["EV_EBITDA"]),
        ],
        strict=True,
    ):
        col.metric(name, (f"{v:.2f}×" if isinstance(v, float) else v or "—"))
    with st.expander("Dòng tiền, nguồn và kỳ dữ liệu"):
        period = (
            f"Q{db.latest_quarter[1]}/{db.latest_quarter[0]}" if db.latest_quarter else "chưa có"
        )
        st.write(f"Số cổ phiếu {fmt(n)} · Vốn hóa {fmt(cap / 1e9)} tỷ · Kỳ quý mới nhất {period}")
        st.write(
            f"FCFF {fmt(metric['FCFF_' + db.basis] / 1e9)} tỷ · FCFE {fmt(metric['FCFE_' + db.basis] / 1e9)} tỷ · Owner Earnings ước tính {fmt(metric['owner_earnings_proxy'] / 1e9)} tỷ · Vòng quay tồn kho {metric['inventory_turns']:.2f} lần."
        )
        st.caption(
            "Chi duy trì giả định bằng khấu hao. Năm tài chính lấy từ bảng năm. API không tự xác nhận kiểm toán. TTM kiểm tra từng khoản mục dòng tiền và kết quả kinh doanh với FY gần nhất (lệch từ 1% sẽ cảnh báo từng dòng). Bảng cân đối lấy tại thời điểm cuối kỳ và cùng kỳ năm trước."
        )
        st.json(db.provenance, expanded=False)
