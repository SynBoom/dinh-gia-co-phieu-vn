from typing import Any

import pandas as pd
import streamlit as st

from analyst import trace
from evidence import figures
from funnel import (
    FLAGS,
)
from news import safe_review
from ui.common import ss


def review_panel(db: Any, q: dict[str, Any], finger: str, demo: bool) -> None:
    st.subheader("Công bố và phản biện")
    if getattr(db, "news_partial", False):
        st.caption("CafeF chỉ trả được một phần danh sách tin trong kỳ.")
    if ss.news_warning:
        st.warning(ss.news_warning)
    if not ss.news:
        st.info("quant_only · Không có tin phù hợp sau chốt sổ trong 90 ngày tính đến phiên giá.")
    else:
        st.caption(
            "CafeF • Chỉ dùng tiêu đề gắn đúng mã. AI nhận tin sau chốt sổ trong 90 ngày, ưu tiên tiêu đề mới nhất có số liệu kinh doanh, chỉ số và cờ kiểm tra. Không tự sửa giả định."
        )
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Ngày": e["published"],
                        "Số trong tin": " · ".join(figures(e).values()),
                        "Tiêu đề": e["summary"],
                        "Nguồn": e["url"],
                    }
                    for e in ss.news
                ]
            ),
            column_config={"Nguồn": st.column_config.LinkColumn(display_text="Đọc tin")},
            hide_index=True,
            width="stretch",
        )
        if st.button("Yêu cầu AI phản biện", disabled=demo or bool(db.fallback)):
            with st.spinner("Đang kiểm tra bằng chứng…"):
                ss.analysis = (finger, safe_review(q, ss.news, True))
        if demo:
            st.caption("Mẫu Windows không gửi dữ liệu ra ngoài. Chuyển Trực tuyến để dùng AI.")
        if ss.analysis:
            review = ss.analysis[1]
            st.caption(trace(review))
            c = review["critique"]
            if c:
                if "figure" in c:
                    f = c["figure"]
                    st.info(
                        f"{f['category']} · {f['value']} · CafeF ngày {f['published']} · Kiểm tra tiêu đề trước khi tự chỉnh giả định."
                    )
                st.text(c["event"]["summary"])
                st.write(c["event"]["impact"])
                for flag in review.get("ai_flags", []):
                    st.warning(flag + " · " + FLAGS[flag])
                st.warning(c["warning"]["text"] + " · " + c["warning"]["evidence"]["ref"])
                if "sensitivity" in c:
                    st.caption("Thử độ nhạy ROE · " + c["sensitivity"] + " · Chưa áp dụng")
                    st.link_button("Xem nguồn", c["event"]["url"])
                    return
                st.table(
                    pd.DataFrame(
                        [
                            {
                                "Biến": c[key]["variable"],
                                "Khoảng thử (điểm cơ bản)": str(c[key]["sensitivity_bp"]),
                                "Chỉ số": c[key]["evidence"]["ref"],
                            }
                            for key in ("growth", "margin")
                        ]
                    )
                )
                st.link_button("Xem nguồn", c["event"]["url"])
                st.caption("Khoảng thử do cấu hình đặt, chưa áp dụng.")
            else:
                st.info("quant_only · " + str(review["reason"]))
        else:
            st.caption("quant_only · Luồng định lượng hoạt động độc lập.")
