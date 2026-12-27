import statistics
from typing import Any

import altair as alt
import pandas as pd
import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from funnel import (
    history_growth,
    settings,
)
from normalizer import check
from ui.auto import controls
from ui.common import fmt, msg, pc


def position(
    price: float, base: float | None, low: float | None = None, high: float | None = None
) -> tuple[str, str]:
    if base is None:
        return (
            "info",
            "Xác nhận số cổ phiếu đang lưu hành để so sánh giá hiện tại với giá trị Cơ sở.",
        )
    if round(base) <= 0:
        if low is not None:
            return (
                "info",
                "Giá trị Cơ sở hiển thị 0 đ. Không tính chênh lệch. Nếu có thẻ “Giá trị chuẩn hóa giữa chu kỳ 5 năm”, hãy xem thêm để đối chiếu.",
            )
        return (
            "info",
            "Giá trị Cơ sở không dương sau khi làm tròn. Hãy kiểm tra lại giả định định giá.",
        )
    if round(price) <= 0 or (low is not None and high is not None and not low <= base <= high):
        return "info", "Chưa thể so sánh. Hãy kiểm tra lại giá và thứ tự các kịch bản."
    current, reference = round(price), round(base)
    delta = reference - current
    if not delta:
        return "info", f"Giá hiện tại {fmt(current)} đ bằng giá trị Cơ sở. Chênh lệch 0 đ (0,00%)."
    direction = "thấp" if delta > 0 else "cao"
    amount = f"{delta:+,.0f}".replace(",", ".")
    percent = f"{delta / current:+.2%}".replace(".", ",")
    summary = f"Giá hiện tại {fmt(current)} đ đang {direction} hơn giá trị Cơ sở {fmt(reference)} đ là {amount} đ ({percent})"
    if delta > 0:
        if low is not None and current < round(low):
            return (
                "success",
                f"{summary}, thấp hơn cả kịch bản Thận trọng {fmt(round(low) - current)} đ — biên an toàn rất dày. Chờ tín hiệu kỹ thuật xác nhận xu hướng tăng.",
            )
        return (
            "success",
            summary
            + " — Vùng định giá hấp dẫn, kết hợp đồ thị kỹ thuật xác nhận xu hướng tăng để nắm giữ.",
        )
    if high is not None and current > round(high):
        return (
            "warning",
            summary + " — Giá đã vượt cả kịch bản Tích cực. Siết chặt chặn lãi nếu đang nắm giữ.",
        )
    return "warning", summary + " — Đã vượt giá trị Cơ sở, giao dịch theo xu hướng kỹ thuật."


def price_panel(
    price: float,
    base: float | None,
    low: float | None = None,
    high: float | None = None,
) -> None:
    st.space(14)
    tone, message = position(price, base, low, high)
    with st.container(key="price_position"):
        {"info": st.info, "success": st.success, "warning": st.error}[tone](message)
        if tone != "info":
            st.caption(
                "Chênh lệch = Cơ sở − giá hiện tại. Tỷ lệ tính trên giá hiện tại. Ứng dụng chưa kiểm tra tín hiệu kỹ thuật."
            )


def scenarios(left: DeltaGenerator, db: Any, q: dict[str, Any], price: int) -> None:
    with left:
        st.subheader("Giá trị nội tại")
        with st.container(gap=None):
            cards = st.columns(3)
            for i, x in enumerate(q["scenarios"]):
                val = x["per_share"]
                if val < 0:
                    display_value = "0 đ"
                    caption = '<small style="color:#b42318;font-weight:600">Âm vốn chủ theo dòng tiền</small>'
                else:
                    display_value = fmt(val)
                    caption = f"<small>{val / price - 1:+.1%} so với giá đóng cửa</small>"
                cards[i].html(
                    f"""<div class="tile {"focus" if i == 1 else ""}"><div class="eyebrow">{x["name"]}</div>
                <div class="val">{display_value}</div>{caption}</div>""",
                )
            low, central, high = (row["per_share"] for row in q["scenarios"])
            price_panel(price, central, low, high)
        st.caption(
            "Thận trọng · giả định bất lợi hơn  |  Cơ sở · giả định đang chọn  |  Tích cực · giả định thuận lợi hơn."
        )
        if q["report_age_days"] > 0 and any("Độ trễ" in v for v in q["flags"]):
            st.error(f"Độ trễ BCTC > 6 tháng so với ngày giá · {q['report_age_days']} ngày")
        st.subheader("Tăng trưởng dòng tiền")
        try:
            growth = history_growth(db)
            mid = statistics.median(growth.values())
            rev = q["implied_growth"]
            check(rev is not None, "Không có nghiệm trong phạm vi tìm kiếm.")
            chart = pd.DataFrame(
                {"Chỉ tiêu": ["Hàm ý từ giá", f"Trung vị {len(growth)}/5 cặp"], "Tỷ lệ": [rev, mid]}
            )
            base = alt.Chart(chart).encode(
                y=alt.Y("Chỉ tiêu:N", sort=None, title=None, axis=alt.Axis(labelLimit=150)),
                x=alt.X(
                    "Tỷ lệ:Q",
                    axis=alt.Axis(format=".0%", title=None, grid=False),
                    scale=alt.Scale(domain=[min(0, rev, mid) - 0.05, max(0, rev, mid) + 0.1]),
                ),
            )
            bars = base.mark_bar(size=23, cornerRadius=4).encode(
                color=alt.Color(
                    "Chỉ tiêu:N", scale=alt.Scale(range=["#007660", "#7493ac"]), legend=None
                )
            )
            labels = base.mark_text(dx=5, align="left", fontWeight="bold").encode(
                text=alt.Text("Tỷ lệ:Q", format=".1%")
            )
            st.altair_chart((bars + labels).properties(height=105), width="stretch")
            st.caption(
                f"{db.book} chuẩn hóa · {min(growth)}–{max(growth)} · Trung vị {len(growth)}/5 cặp dương liền năm."
            )
            with st.expander("Chi tiết tăng trưởng và chiết khấu"):
                st.write(" · ".join(f"{y}  {pc(v)}" for y, v in growth.items()))
                st.table(
                    pd.DataFrame(
                        [
                            {
                                "Kịch bản": x["name"],
                                "g": pc(x["growth"]),
                                "Chiết khấu": pc(x["rate"]),
                                "g dài hạn": pc(x["terminal_growth"]),
                                "PV cuối kỳ": pc(x["terminal_fraction"]),
                            }
                            for x in q["scenarios"]
                        ]
                    )
                )
        except Exception as e:
            st.warning("Không đủ cơ sở so sánh · " + msg(e))
        st.caption(" • ".join(x for x in q["flags"] if "Độ trễ" not in x))


def assumptions(right: DeltaGenerator, db: Any) -> tuple[dict[str, float], DeltaGenerator]:
    with right:
        with st.container(border=True):
            st.subheader("Giả định cơ sở")
            st.caption("Thay đổi theo điểm phần trăm. Hai kịch bản biên dịch chuyển cùng cơ sở.")
            v = controls(db)
            save_slot = st.container()
    params = settings(db, v["g"], v["w"], v["ke"], v["m"], v["t"])
    if "payout" in v:
        params["payout"] = v["payout"]
    return params, save_slot
