from typing import Any

import streamlit as st

from ui.common import fmt


def cash_path(
    cash: float, growth: float, rate: float, terminal: float, years: int, last: float | None = None
) -> list[str]:
    steps = [f"Dòng nền {fmt(cash)} × (1 + {growth:.2%})^n · chiết khấu {rate:.2%}"]
    total = 0.0
    for i in range(1, years + 1):
        flow = cash * (1 + growth) ** i
        present = flow / (1 + rate) ** i
        total += present
        steps.append(f"Năm {i} · {fmt(flow)} / (1 + {rate:.2%})^{i} = {fmt(present)}")
    next_cash = last if last is not None else cash * (1 + growth) ** years * (1 + terminal)
    tv = next_cash / (rate - terminal)
    pv = tv / (1 + rate) ** years
    return [
        *steps,
        f"Giá trị vĩnh viễn TV = {fmt(next_cash)} / ({rate:.2%} − {terminal:.2%}) = {fmt(tv)} · hiện giá {fmt(pv)}",
        f"Tổng hiện giá = {fmt(total)} + {fmt(pv)} = {fmt(total + pv)}",
    ]


def steps(row: dict[str, Any]) -> list[str]:
    if row.get("error"):
        return [str(row["error"])]
    m = row["metrics"]
    d = row.get("detail", {})
    p = row.get("plan", {})
    method = row["method"]
    lines = [f"{method} · đơn vị đồng · làm tròn khi hiển thị"]
    if row.get("illustrative"):
        lines.append("Chỉ tham chiếu cổ tức minh họa")
    if "parent" in m:
        lines.append("Vốn chủ mẹ " + fmt(m["parent"]))
    if "NCI" in m:
        lines.append("Lợi ích không kiểm soát (NCI) " + fmt(m["NCI"]))
    if d:
        equity = d["ri"] if "ri" in d else d["equity"]
        lines.append(
            f"P/B = ({d['roe']:.3%} − {row['growth']:.3%}) / ({row['ke']:.3%} − {row['growth']:.3%}) = {d['pb']:.5f}"
        )
        if "ri" in d:
            book = d["parent_book"]
            residual = book * (d["roe"] - row["ke"])
            lines.append(
                f"RI năm đầu {fmt(residual)} · vốn mẹ {fmt(book)} + {fmt(residual)} / ({row['ke']:.2%} − {row['growth']:.2%}) = {fmt(equity)}"
            )
            lines.append(
                f"DDM đối chiếu · D1 {fmt(book * (d['roe'] - row['growth']))} · giá trị {fmt(d['ddm'])}"
            )
        else:
            lines.append(
                f"Vốn mẹ {fmt(d['parent_book'])} × P/B + RNAV ròng {fmt(d['adjustment'])} = {fmt(equity)}"
            )
    elif row.get("v3"):
        equity = row["values"][method]
        if method == "FCFF":
            if "maintenance" in m:
                lines.append(
                    f"Biên EBIT {m['margin']:.3f}% · khấu hao {fmt(m['da'])} · CAPEX duy trì {fmt(m['maintenance'])}"
                )
            else:
                lines.append(
                    f"CFO {fmt(m['CFO'])} + CAPEX có dấu {fmt(m['capex'])} − lãi đã trả có dấu {fmt(m['interest'])} × (1 − {p['tax']:.2%}) + chỉnh biên {fmt(m.get('margin_adjustment', 0))}"
                )
            lines.extend(
                cash_path(m["FCFF"], p["growth"], p["wacc"], p["terminal"], int(m["years"]))
            )
            lines.append(
                f"Tiền {fmt(m['cash'])} − nợ vay {fmt(m['debt'])} − NCI {fmt(m['NCI'])} = cầu nối {fmt(m['bridge'])}"
            )
            lines.append(
                f"EV {fmt(equity - m['bridge'])} + cầu nối {fmt(m['bridge'])} = {fmt(equity)}"
            )
        elif method == "DDM":
            lines.append(
                f"LNST mẹ {fmt(m['income'])} × tỷ lệ chi {m['payout']:.2%} = D1 {fmt(m['D1'])}"
            )
            lines.append(
                f"DDM = {fmt(m['D1'])} / ({p['ke']:.2%} − {p['terminal']:.2%}) = {fmt(equity)}"
            )
            if row.get("payout_history"):
                lines.append(
                    "Chi trả ước tính · "
                    + " · ".join(f"{y} {v:.3f}%" for y, v in sorted(row["payout_history"].items()))
                )
        else:
            lines.append(
                f"P/B theo ROE = ({m['ROE_5Y']:.3%} − {m.get('growth', p['terminal']):.3%}) / ({p['ke']:.3%} − {m.get('growth', p['terminal']):.3%}) = {m.get('PB_ROE', m['PB']):.5f}"
            )
            if "PB_5Y" in m:
                if row.get("shares"):
                    lines.append(
                        "Giá theo ROE trước áp sàn "
                        + fmt(m["before_floor"] / row["shares"])
                        + " đ/cp"
                    )
                lines.append(
                    "Trung vị P/B từng năm VNDIRECT · "
                    + " · ".join(f"{y} {v:.4f}" for y, v in sorted(row["pb_history"].items()))
                    + f" → sàn {m['PB_5Y']:.4f}"
                )
            lines.append(
                f"{fmt(m['parent'])} × {m['PB']:.5f} + điều chỉnh {fmt(m.get('SOTP_delta', 0))} = {fmt(equity)}"
            )
            if method == "SOTP" and row.get("shares"):
                shares = row["shares"]
                lines.append(
                    f"Giá nền {row['values']['PB'] / shares:,.2f} đ/cp + SOTP ({m['SOTP_delta'] / shares:+,.2f} đ/cp) = {equity / shares:,.2f} đ/cp"
                )
            if "RI" in row["values"]:
                lines.append("RI đối chiếu " + fmt(row["values"]["RI"]))
    else:
        c = next(x for x in row["scenarios"] if x["name"] == "Cơ sở")
        equity = c["equity"]
        firm = method == "FCFF"
        lines.append(
            f"{'NOPAT' if firm else 'LNST mẹ'} {fmt(m['NOPAT' if firm else 'parent_NI'])} + {fmt(m['sales'])} × {row['margin_delta']:.2%} × {0.8 if firm else 1} · sau đó nhân (1 − {row['assumptions']['reinvest']:.2%})"
        )
        lines.append(
            f"Dòng sau dự báo = lợi nhuận năm 5 {fmt(c['years'][-1]['earnings'])} × (1 + {c['terminal_growth']:.2%}) × (1 − {c['terminal_growth']:.2%} / {row['assumptions']['stable_return']:.2%})"
        )
        lines.extend(
            cash_path(
                row["core_cash0"],
                c["growth"],
                c["rate"],
                c["terminal_growth"],
                5,
                c["terminal_cash"],
            )
        )
        if firm:
            lines.append(
                f"Tiền {fmt(m.get('bsa2', m['cash']))} + đầu tư ngắn hạn bsa5 {fmt(m.get('bsa5'))} − nợ vay {fmt(m['debt'])} − NCI {fmt(m['NCI'])} = {fmt(row['bridge'])}"
            )
            lines.append(
                f"ROIC = {fmt(m['NOPAT'])} / {fmt(m['invested_capital_avg'])} = {m['ROIC']:.3%}"
            )
        else:
            lines.append("FCFE đã thuộc cổ đông, không điều chỉnh tiền và nợ lần nữa.")
        lines.append(f"{fmt(c['pv'])} + cầu nối {fmt(row['bridge'])} = {fmt(equity)}")
    n = row.get("shares")
    lines.append(
        f"{fmt(equity)} / {fmt(n)} cổ phiếu = {fmt(equity / n)} đ/cp"
        if n
        else "Chưa thể chia vì chưa xác nhận số CP"
    )
    return lines


def audit(pair: dict[str, Any]) -> None:
    with st.expander("Soi chi tiết từng bước tính toán (Kiểm chứng công thức)"):
        for key in ("TTM", "FY"):
            st.markdown("**" + pair[key].get("period_label", key) + "**")
            st.text("\n".join(steps(pair[key])))
