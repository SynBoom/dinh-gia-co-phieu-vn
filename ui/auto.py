import json
import re
from typing import Any

import streamlit as st

from cloud_session import private_store
from recommendations import cycle, suggest
from ui.common import fmt, ss


def prepare(feed: Any, db: Any) -> None:
    db.auto = suggest(feed, db)
    from sector_policy import HEALTH

    if db.book == "FCFE" and db.info["icb"] in HEALTH:
        from statistics import median

        from sector_rates import payouts

        try:
            db.auto["payout"] = min(100.0, median(payouts(feed, db).values()))
            db.auto["payout_source"] = "Trung vị chi trả từ lợi suất cổ tức × P/E cuối năm"
        except (KeyError, OSError, ValueError, ArithmeticError, TypeError):
            db.auto["payout"] = 0.0
            db.auto["payout_source"] = (
                "Thiếu lịch sử. Nhập tỷ lệ cổ tức tiền mặt trên lợi nhuận mẹ để đối chiếu DDM"
            )


def remember(scope: str, name: str, key: str) -> None:
    ss.setdefault(scope, {})[name] = ss[key]
    private_store().put(scope, "local:manual", json.dumps(ss[scope]).encode())


def restore(scope: str, keys: dict[str, float]) -> None:
    private_store().put(scope, "local:manual", b"{}")
    ss.pop(scope, None)
    for key, val in keys.items():
        ss[key] = val


def controls(db: Any, roe: float | None = None) -> dict[str, float]:
    r = db.auto
    s = db.symbol
    scope = f"manual:{db.mode}:{s}"
    if scope not in ss:
        saved = private_store().get(scope)
        ss[scope] = json.loads(saved[0]) if saved else {}
    manual = ss[scope]
    keys: dict[str, float] = {}
    values = {}

    def slider(
        name: str,
        title: str,
        lo: float,
        hi: float,
        note: str,
        key: str = "",
        disabled: bool = False,
    ) -> None:
        key = key or f"auto_{s}_{name}"
        val = round(float(r.get(name, roe)), 2)
        keys[key] = val
        initial = float(manual.get(name, val))
        values[name] = st.slider(
            title,
            min(float(lo), initial),
            max(float(hi), initial),
            initial,
            0.01,
            key=key,
            disabled=disabled,
        )
        if not disabled and abs(values[name] - initial) > 0.00001:
            remember(scope, name, key)
        if disabled:
            st.caption(note)
        else:
            st.caption(
                note
                + f" → {'Dự phòng' if 'Thiếu' in note else 'Đề xuất'} {val:.2f}"
                + (" điểm %" if name == "m" else "%")
                + (" · Đang chỉnh tay" if name in manual else "")
            )

    if r.get("missing"):
        st.warning("Thiếu chuỗi tài chính hợp lệ. Kiểm tra lại các mức dự phòng.")
    if r.get("missing_beta"):
        st.warning("Thiếu Beta 2 năm đã kiểm chứng. Chi phí vốn dùng mức dự phòng V2.1.")
    else:
        if r["r2"] < 0.25 or r["se"] > 0.20:
            st.warning("Beta có độ bất định cao. Thử thêm chi phí vốn ±1 điểm %.")
        with st.expander("Dữ liệu Beta 2 năm"):
            st.write(
                f"{r['n']} cặp tuần đến {r['end']} · R² {r['r2']:.3f} · Sai số chuẩn {r['se']:.3f}"
            )
            st.caption(
                "VNDIRECT adClose và VN-Index, đối chiếu chỉ số CafeF. Tuần loại theo ngày giao dịch cuối "
                + (", ".join(r["excluded"]) or "không có")
            )
    note = (
        "Thiếu Beta"
        if "beta" not in r
        else f"β {r['beta']:.3f} → (2β + 1)/3 = {r['shrink']:.3f} sau giới hạn → 4,48% + {r['shrink']:.3f} × 6,50% = {r['raw_ke']:.2f}% · vùng 9,5–22%"
    )
    blend = (
        "Thiếu lịch sử"
        if "mid" not in r
        else f"{r['label']} {r['now']:.2f}% · trung vị 5 năm {r['mid']:.2f}% → {r['alpha']:.0%} × chênh lệch = {r['change']:+.2f} điểm %"
    )
    if roe is None:
        firm = db.book == "FCFF"
        growth = (
            "Thiếu lịch sử"
            if "raw_g" not in r
            else f"Nhỏ hơn giữa tăng doanh thu {r['trend']:.2f}% và {r['b']:.0%} × {'ROIC' if firm else 'ROE'} {r['ret']:.2f}% → {r['raw_g']:.2f}% · vùng −2 đến 12%"
        )
        slider("g", "Tăng trưởng dòng tiền (%)", -20, 35, growth)
        w = (
            "Thiếu dữ liệu WACC"
            if "raw_w" not in r
            else f"E {fmt(r['cap'] / 1e9)} · D {fmt(r['debt'] / 1e9)} tỷ đ · Kd {r['kd']:.2f}% (sàn 4,48%) → (E × Ke + D × Kd × 80%)/(E+D) = {r['raw_w']:.2f}% · vùng 8–20%"
        )
        slider(
            "w", "WACC (%)", 6, 22, w if firm else "Bán lẻ chiết khấu bằng Ke.", disabled=not firm
        )
        slider(
            "ke",
            "Chi phí vốn chủ Ke (%)",
            7,
            25,
            note + (f" → Ke tính WACC {r['ke']:.2f}%" if firm else ""),
            disabled=firm,
        )
        slider(
            "m",
            "Δ biên " + ("hoạt động" if firm else "LNST công ty mẹ") + " (điểm %)",
            -5,
            5,
            blend,
        )
        slider(
            "t",
            "Tăng trưởng dài hạn (%)",
            1,
            7,
            "Mốc 2% · giới hạn theo chiết khấu cơ sở trừ 5 điểm % → 2,00%",
        )
        if r.get("raw_g", 0) < -2 or r.get("ret", 1) <= 0:
            st.warning("Rà soát tăng trưởng và khả năng tái đầu tư trước khi dùng.")
    else:
        slider(
            "roe",
            "ROE kỳ vọng (%)" if db.book == "BANK" else "ROE mục tiêu (%)",
            0,
            50,
            blend + " · cộng vào ROE hiện tại",
            f"sector_roe_{s}",
        )
        st.caption(
            "So với lợi nhuận và vốn mẹ trong BCTC hợp nhất. Dùng chung giả định cho hai cột."
        )
        slider("ke", "Chi phí vốn chủ Ke (%)", 1, 35, note, f"sector_ke_{s}")
        slider(
            "t",
            "Tăng trưởng dài hạn (%)",
            0,
            10,
            "Mốc 2% · lấy mức thấp nhất giữa 2%, nửa ROE đề xuất và Ke trừ 3 điểm %",
            f"sector_growth_{s}",
        )
    st.caption(
        "Rf và ERP là giả định cố định. Tham khảo HNX và báo cáo thường niên khi điều chỉnh. Sàn áp dụng cho đề xuất cơ sở."
    )
    if "payout" in r:
        slider("payout", "Chi trả cổ tức tiền mặt (%)", 0, 100, r["payout_source"])
    st.button("Dùng lại số đề xuất", on_click=restore, args=(scope, keys), width="stretch")
    return values


def chart_button(s: str) -> None:
    exchange = ss.get("exchange", "HOSE")
    if re.fullmatch("[A-Z0-9]{3}", s):
        with st.container(horizontal=True, horizontal_alignment="center"):
            st.link_button(
                f"Mở biểu đồ kỹ thuật TradingView ({exchange}:{s})",
                f"https://www.tradingview.com/chart/?symbol={exchange}%3A{s}",
                width="content",
            )


def reference(db: Any, params: dict[str, float]) -> dict[str, float] | None:
    try:
        c = cycle(db, params)
    except (ValueError, ArithmeticError, KeyError, TypeError) as e:
        st.warning("Chưa đủ điều kiện chuẩn hóa · " + str(e))
        return None
    if c:
        with st.container(border=True):
            st.subheader("Giá trị chuẩn hóa giữa chu kỳ 5 năm")
            st.metric("Tham chiếu riêng · đồng/cp", fmt(max(0, c["per_share"])) + " đ")
            st.caption(
                f"{db.book} quan sát {c['observed'] / 1e9:,.2f} tỷ đ · biên trung vị {c['margin']:.2f}% · dòng cơ sở chuẩn {c['core'] / 1e9:,.2f} tỷ đ"
            )
            st.caption(
                "Dùng trọn biên trung vị thay Δ biên, giữ tăng trưởng và chiết khấu hiện hành. "
                + (
                    "CAPEX duy trì giả định bằng khấu hao, tái đầu tư ròng 40%."
                    if db.book == "FCFF"
                    else "Dùng biên LNST mẹ, tái đầu tư 35%. Rà soát tồn kho và vay ròng."
                )
            )
            if c["equity"] <= 0:
                st.warning("Âm vốn chủ theo dòng tiền · " + fmt(c["equity"] / 1e9) + " tỷ đ")
    return c
