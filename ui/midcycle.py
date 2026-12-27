from calendar import monthrange
from datetime import date
from typing import Any

import streamlit as st

from engines.midcycle import normalized
from normalizer import market
from sector_rates import reports_for
from ui.common import fmt


def show_cycle(
    db: Any, g: float, wacc: float, terminal: float, tax: float
) -> dict[str, float] | None:
    if not db.latest_quarter:
        return None
    try:
        y, q = db.latest_quarter
        end = date(y, q * 3, monthrange(y, q * 3)[1])
        data = normalized(
            reports_for(db),
            end,
            db.fy,
            market(db, db.symbol)[1],
            g / 100,
            wacc / 100,
            terminal / 100,
            tax / 100,
        )
    except (KeyError, ValueError, ArithmeticError, TypeError) as exc:
        st.caption("Chưa đủ điều kiện tham chiếu giữa chu kỳ · " + str(exc))
        return None
    if data:
        with st.container(border=True, key="normalized_reference"):
            st.subheader(
                "Định giá chuẩn hóa theo biên EBIT trung vị 5 năm & CAPEX duy trì (= 1.1 × Khấu hao)"
            )
            st.warning(
                "Chỉ tham chiếu. FCFF quan sát không dương. Kịch bản này giả định chi đầu tư trở về mức duy trì và vốn lưu động không tăng. Kiểm tra dự án mở rộng và khả năng trả nợ."
            )
            st.metric("Tham chiếu chuẩn hóa · đồng/cp", fmt(max(0, data["per_share"])) + " đ")
            st.caption(
                f"TTM đến {end:%d/%m/%Y} · FCFF {data['observed'] / 1e9:,.1f} tỷ đ · CAPEX thực chi {data['actual_capex'] / 1e9:,.1f} tỷ đ · khấu hao {data['da'] / 1e9:,.1f} tỷ đ · duy trì {data['maintenance'] / 1e9:,.1f} tỷ đ"
            )
            st.caption(
                f"Doanh thu TTM × biên EBIT {data['margin']:.2f}% (FY{db.fy - 4}–FY{db.fy}) × (1 − thuế {tax:.2f}%) + khấu hao − CAPEX duy trì = {data['core'] / 1e9:,.1f} tỷ đ. Chiết khấu {data['years']} năm với WACC {wacc:.2f}%, g {g:.2f}%, dài hạn {terminal:.2f}%."
            )
            if data["equity"] <= 0:
                st.warning("Âm vốn chủ theo dòng tiền. Thẻ hiển thị sàn 0 đ.")
    return data
