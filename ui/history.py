from typing import Any

import pandas as pd
import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from cloud_session import transfer
from sources import now
from store import Store, diff, pack
from ui.common import go, ss
from ui.comparison import compare, value
from valuation import FALLBACK


def history(store: Store, mode: str) -> None:
    st.title("Lịch sử định giá")
    transfer(store)
    with store.conn() as conn:
        names = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT symbol FROM snapshots WHERE mode=? ORDER BY symbol", (mode,)
            )
        ]
    if not names:
        st.info("Chưa có bản lưu cho nguồn này. Mở định giá rồi chọn Lưu phân tích.")
        st.stop()
    s = st.selectbox("Doanh nghiệp", names)
    hist = store.history(s, mode)
    series = [
        {
            "Lần": h["id"],
            **{
                k + " (đ/cp)": value(h["detail"].get("comparison", {}).get(k, {}))
                for k in ("TTM", "FY")
            },
            "Thời điểm": h["time"],
            "Cơ sở dữ liệu": h["detail"].get("basis", "FY"),
            "Kết thúc kỳ": h["detail"].get("report_end"),
            "Độ trễ (ngày)": h["detail"].get("report_age_days"),
            "Ngày giá": h["detail"]["as_of"],
            "Đóng cửa": h["detail"]["price"],
            **{x["name"]: round(x["per_share"]) for x in h["detail"]["scenarios"]},
        }
        for h in hist
    ]
    table = pd.DataFrame(series)
    st.dataframe(table, hide_index=True, width="stretch")
    if len(hist) > 1:
        st.line_chart(
            table.sort_values("Lần").set_index("Lần")[
                [key for key in ("Đóng cửa", "Cơ sở", "Thận trọng", "Tích cực") if key in table]
            ]
        )
    pick = st.selectbox(
        "Xem bản đã lưu",
        range(len(hist)),
        format_func=lambda i: str(hist[i]["id"]) + " · " + hist[i]["time"],
    )
    h = hist[pick]
    st.caption(
        f"Kỳ đã lưu · {h['detail'].get('basis', 'FY')} · {h['detail'].get('report_end', '—')}"
    )
    if h["detail"].get("basis_error"):
        st.warning(FALLBACK)
    if pick + 1 < len(hist):
        changes = diff(hist[pick + 1]["inputs"], h["inputs"])
        if changes:
            st.table(pd.DataFrame(changes, columns=["Giả định", "Lần trước", "Bản này"]))
        else:
            st.caption("Không thay đổi giả định so với bản liền trước.")
    if h["detail"].get("comparison"):
        compare(h["detail"]["comparison"])
    st.json(h["inputs"])
    st.caption("Kết quả tại thời điểm lưu, không tính lại theo giá mới.")
    st.text(" · ".join(h["detail"]["flags"]))
    if h["news"].get("review"):
        with st.expander("Phản biện đã lưu"):
            st.json(h["news"]["review"])
    if h["news"].get("events"):
        with st.expander("Tin đã lưu"):
            for ev in h["news"]["events"]:
                st.text(ev["published"] + " • " + ev["summary"])
    st.download_button(
        "Tải dữ liệu và dấu vết nguồn",
        pack(h),
        file_name=s + "_" + str(h["id"]) + ".json",
        mime="application/json",
    )
    st.button("Mở lại " + s, on_click=go, args=(s,))
    st.stop()


def save_panel(
    store: Store,
    mode: str,
    db: Any,
    params: dict[str, float],
    q: dict[str, Any],
    save_slot: DeltaGenerator,
) -> None:
    s = db.symbol
    hist = store.history(s, mode)
    if hist:
        previous = hist[0]["detail"]
        if (previous.get("basis", "FY"), previous.get("report_end")) != (
            q["basis"],
            q["report_end"],
        ):
            st.info(
                f"Kỳ dữ liệu thay đổi · {previous.get('basis', 'FY')} {previous.get('report_end', '')} → {db.period_label}"
            )
        changes = diff(hist[0]["inputs"], params)
        if changes:
            st.markdown("**Thay đổi so với lần lưu gần nhất**")
            st.dataframe(
                pd.DataFrame(changes, columns=["Giả định", "Lần trước", "Hiện tại"]),
                hide_index=True,
                width="stretch",
            )
        else:
            st.caption("Giả định giống bản lưu #" + str(hist[0]["id"]) + " · " + hist[0]["time"])
    else:
        st.caption("Chưa có lần lưu trước cho " + s + " trong chế độ này.")
    with save_slot:
        if st.button("Lưu phân tích", type="primary", width="stretch"):
            ident = store.save(
                now().isoformat(timespec="seconds"),
                mode,
                params,
                q,
                dict(events=ss.news, review=ss.analysis[1] if ss.analysis else None),
                db.provenance,
            )
            st.success(f"Đã lưu #{ident} · {db.period_label}")
