from calendar import monthrange
from collections.abc import Sequence
from dataclasses import asdict
from datetime import date
from typing import Any

from engines.financials import FALLBACK, inputs
from engines.models import CASES, PARAMS, YEARS, Assumptions, Case, Sector
from normalizer import Block, D, check, market, num
from sector_policy import guard_v1


def validate(cases: Sequence[Case]) -> None:
    check(len(cases) == 3 and [c.name for c in cases] == [c.name for c in CASES], "SCENARIO_NAMES")
    for c in cases:
        for k in ("growth", "wacc", "ke", "terminal_growth"):
            num(getattr(c, k), k)
        check(-1 < c.growth and 0 <= c.terminal_growth < min(c.wacc, c.ke), "TERMINAL_LIMIT")
    a, b, c = cases
    check(
        a.wacc >= b.wacc >= c.wacc and a.ke >= b.ke >= c.ke and a.growth <= b.growth <= c.growth,
        "ORDER",
    )


RED = "🔴 Độ trễ BCTC > 6 tháng so với ngày giá"
FY_END = date(2025, 12, 31)


def stale(end: date, price_date: date) -> bool:
    check(price_date >= end, "AS_OF")
    y, m = divmod(end.year * 12 + end.month - 1 + 6, 12)
    return price_date > date(y, m + 1, min(end.day, monthrange(y, m + 1)[1]))


def core(profit: float, reinvest: float) -> float:
    check(0 <= num(reinvest, "reinvestment") < 1, "DCF_DOMAIN")
    return num(profit, "profit") * (1 - reinvest)


def dcf(
    profit: float,
    g: float,
    rate: float,
    terminal: float,
    reinvest: float,
    stable_return: float,
    detail: bool = False,
) -> Any:
    return cash_dcf(core(profit, reinvest), g, rate, terminal, reinvest, stable_return, detail)


def cash_dcf(
    cash0: float,
    g: float,
    rate: float,
    terminal: float,
    reinvest: float,
    stable_return: float,
    detail: bool = False,
) -> Any:
    """FCFF = NOPAT - net operating investment. FCFE = NI - net equity investment."""
    for v in (cash0, g, rate, terminal, reinvest, stable_return):
        num(v, "DCF")
    check(cash0 > 0 and -1 < g and 0 <= reinvest < 1, "DCF_DOMAIN")
    check(0 <= terminal < rate and terminal < stable_return, "TERMINAL_LIMIT")
    rows = []
    for year in range(1, YEARS + 1):
        cash = cash0 * (1 + g) ** year
        earnings = cash / (1 - reinvest)
        rows.append(
            dict(
                year=year,
                earnings=earnings,
                reinvestment=earnings * reinvest,
                cash=cash,
                pv=cash / (1 + rate) ** year,
            )
        )
    next_cash = earnings * (1 + terminal) * (1 - terminal / stable_return)
    tv = next_cash / (rate - terminal)
    tv_pv = tv / (1 + rate) ** YEARS
    total = num(sum(x["pv"] for x in rows) + tv_pv, "PV")
    if detail:
        return dict(
            years=rows,
            terminal_cash=next_cash,
            terminal_value=tv,
            pv_terminal=tv_pv,
            terminal_fraction=tv_pv / total,
            pv=total,
        )
    return total


def implied(
    target: float,
    profit: float,
    rate: float,
    terminal: float,
    reinvest: float,
    stable_return: float,
) -> float:
    return implied_cash(target, core(profit, reinvest), rate, terminal, reinvest, stable_return)


def implied_cash(
    target: float, cash0: float, rate: float, terminal: float, reinvest: float, stable_return: float
) -> float:
    """Solve a strictly increasing positive-cash-flow model. No extrapolation."""

    def pv(g: float) -> float:
        return float(cash_dcf(cash0, g, rate, terminal, reinvest, stable_return))

    lo, hi = -0.90, 1.0
    check(num(target, "market target") > 0 and pv(lo) <= target <= pv(hi), "NO_ROOT")
    for _ in range(100):
        mid = (lo + hi) / 2
        if pv(mid) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def discounted_value(
    sector: Sector,
    db: Any,
    s: str,
    cases: Sequence[Case],
    params: Assumptions | None,
    margin_delta: float,
) -> dict[str, Any]:
    guard_v1(db, s)
    method = sector.code
    check(method in PARAMS and getattr(db, "symbol", s) == s, "SKIP")
    asof = getattr(db, "asof", D)
    end = getattr(db, "period_end", date(getattr(db, "fy", 2025), 12, 31))
    basis = getattr(db, "basis", "FY")
    period = getattr(db, "period_label", f"FY{end.year}")
    validate(cases)
    price, n, cap = market(db, s)
    p = PARAMS[method] if params is None else params
    a = inputs(db, s, p.maintenance_da)
    ev = cap + a["debt"] + a["NCI"] - a["cash"]
    bridge = sector.bridge(a)
    base = sector.earnings(a, num(margin_delta, "margin_delta"))
    check(base > 0, "NONPOSITIVE_EARNINGS")
    a.update(
        PE=cap / a["parent_NI"] if a["parent_NI"] > 0 else None,
        PS=cap / a["sales"],
        EV_EBITDA=ev / a["EBITDA"] if a["EBITDA"] > 0 else None,
    )
    rows = []
    flags = [
        "CP khớp ngưỡng, chưa xác minh ngày hiệu lực",
        f"Dùng FY{end.year} và giá {asof:%d/%m/%Y}, không phải TTM",
    ]
    if basis == "TTM":
        flags[-1] = f"Dùng {period} và giá {asof:%d/%m/%Y}"
    elif getattr(db, "basis_error", None):
        flags.append(FALLBACK)
    cash0 = core(base, p.reinvest)
    if stale(end, asof):
        flags.insert(0, RED)
    if a[method + "_FY"] <= 0:
        flags.append("Dòng tiền thực tế không dương, kết quả phụ thuộc giả định chuẩn hóa")
    if a["CFO_NI"] is None or a["CFO_NI"] < 0.5:
        flags.append("CFO/LNST dưới 0,5 hoặc không xác định")
    if a["spend_less_maintenance"] < 0:
        flags.append("Chi đầu tư thấp hơn giả định duy trì, cần rà soát")
    flags.extend(sector.warnings(a, cases[1], period))
    for c in cases:
        rate = sector.discount(c)
        row = cash_dcf(cash0, c.growth, rate, c.terminal_growth, p.reinvest, p.stable_return, True)
        equity = row["pv"] + bridge
        row.update(asdict(c), rate=rate, equity=equity, per_share=equity / n)
        if equity <= 0:
            flags.append(c.name + " | Giá trị vốn chủ theo mô hình không dương")
        rows.append(row)
    rate = rows[1]["rate"]
    g: float | None
    error: float | None
    args = (rate, cases[1].terminal_growth, p.reinvest, p.stable_return)
    try:
        g = implied_cash(cap - bridge, cash0, *args)
        error = cash_dcf(cash0, g, *args) + bridge - cap
    except Block as exc:
        if str(exc) != "NO_ROOT":
            raise
        g = error = None
        flags.append("NO_ROOT | Không có nghiệm trong khoảng tìm kiếm")
    if basis == "TTM":
        for code in ("FCFF", "FCFE"):
            a[code + "_TTM"] = a.pop(code + "_FY")
    return dict(
        symbol=s,
        basis=basis,
        requested_basis=getattr(db, "requested_basis", basis),
        basis_error=getattr(db, "basis_error", None),
        period_label=period,
        as_of=asof.isoformat(),
        margin_delta=margin_delta,
        method=method,
        price=price,
        shares=n,
        market_cap=cap,
        metrics=a,
        bridge=bridge,
        assumptions=asdict(p),
        scenarios=rows,
        reverse_variable=method,
        core_cash0=cash0,
        report_end=end.isoformat(),
        report_age_days=(asof - end).days,
        implied_growth=g,
        reverse_error_vnd=error,
        flags=flags,
    )
