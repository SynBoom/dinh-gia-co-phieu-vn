from typing import Any

import streamlit as st

from ui.audit_trail import audit
from ui.auto import chart_button
from ui.common import fmt, pc


def value(row: dict[str, Any]) -> float | None:
    return next((x["per_share"] for x in row.get("scenarios", []) if x["name"] == "Cơ sở"), None)


def compare(pair: dict[str, Any], symbol: str | None = None, header: bool = True) -> None:
    if header:
        st.subheader("Đối chiếu giá trị nội tại")
    for key, col in zip(("TTM", "FY"), st.columns(2), strict=True):
        row = pair[key]
        with col.container(border=True, key=f"comparison_{key}"):
            st.markdown("**" + row.get("period_label", key) + "**")
            if row.get("error"):
                st.warning(row["error"])
                if key == "FY" and symbol:
                    chart_button(symbol)
                continue
            st.caption(
                f"Chốt sổ {row['report_end']} · trễ {row['report_age_days']} ngày so với giá"
            )
            per = value(row)
            d = row.get("detail", {})
            if row.get("illustrative"):
                st.info("Tham chiếu cổ tức minh họa · " + fmt(row["models"]["DDM"]) + " đ/cp")
                st.caption(
                    "Không đưa vào Cơ sở. Cần tỷ lệ chọn và trung vị cùng ít nhất 3/5 năm chi trả từ 20%."
                )
            elif per is None:
                st.metric("Vốn chủ ước tính · tỷ đồng", fmt(d.get("ri", d.get("equity")) / 1e9))
                st.caption("Chờ xác nhận cổ phiếu")
            else:
                st.metric("Cơ sở · đồng/cp", fmt(max(0, per)) + " đ")
                if per < 0:
                    st.warning("Âm vốn chủ theo dòng tiền")
            m = row["metrics"]
            if row.get("v3"):
                if not row.get("illustrative"):
                    st.write(row["model_label"])
                st.caption(row["summary"])
            elif d:
                st.write(f"ROE thực tế {pc(m['ROE'])} · P/B {d['pb']:.2f} lần")
                st.caption(f"ROE áp dụng {pc(d['roe'])} · Vốn mẹ {fmt(m['parent'] / 1e9)} tỷ đ")
                st.caption(
                    (
                        "NIM ước tính "
                        + pc(m["nim"])
                        + " · Dự phòng / Thu nhập "
                        + pc(m["provision"])
                    )
                    if "nim" in m
                    else (
                        "Tồn kho / Tài sản "
                        + pc(m["inventory"])
                        + " · CFO "
                        + fmt(m["cfo"] / 1e9)
                        + " tỷ đ"
                    )
                )
            else:
                if row.get("method") == "FCFF":
                    if "bsa5" in m:
                        st.caption(
                            "Đã cộng toàn bộ bsa5 "
                            + fmt(m["bsa5"] / 1e9)
                            + " tỷ đ vào tiền. Kiểm tra tiền bị hạn chế hoặc cầm cố."
                        )
                        if "prior_bsa5" not in m:
                            st.warning("Thiếu bsa5 đầu kỳ, ROIC giữ cơ sở tiền mặt.")
                    else:
                        st.caption("Thiếu bsa5, cầu nối chỉ dùng tiền và tương đương tiền.")
                st.write("Doanh thu " + fmt(m["sales"] / 1e9) + " tỷ đ")
                st.caption(
                    f"LNST mẹ {fmt(m['parent_NI'] / 1e9)} tỷ đ · {row['method']} {fmt(m[row['method'] + '_' + key] / 1e9)} tỷ đ"
                )
            if "ddm" in row:
                st.caption(
                    "DDM đối chiếu · "
                    + (
                        fmt(row["ddm"]) + " đ/cp"
                        if row["ddm"] is not None
                        else "Chưa có cổ tức tiền mặt hợp lệ"
                    )
                )
            if row.get("period_warnings"):
                st.warning("Tạm tính · " + " • ".join(row["period_warnings"]))
            if key == "FY" and symbol:
                with st.container(gap=None):
                    st.space(14)
                    chart_button(symbol)
    a, b = value(pair["TTM"]), value(pair["FY"])
    if a is not None and b is not None and a >= 0 and b > 0:
        st.caption(
            f"TTM so với FY {a / b - 1:+.2%} · cùng số cổ phiếu tại phiên giá. Hai kỳ có thể trùng tháng, đây là chênh lệch định giá."
        )
    audit(pair)
