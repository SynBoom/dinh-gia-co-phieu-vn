from statistics import median
from typing import Any

from engines.financials import deposits, inputs, select_basis
from funnel import calculate
from normalizer import annual, check, field, market
from risk import history
from v2_data import latest_view, snapshot


def clip(x: float, lo: float, hi: float) -> float:
    return min(hi, max(lo, x))


def cost(beta: float) -> dict[str, float]:
    shrink = clip((2 * beta + 1) / 3, 0.5, 1.8)
    raw = 4.48 + shrink * 6.5
    return dict(shrink=shrink, raw_ke=raw, ke=clip(raw, 9.5, 22))


def fundamentals(db: Any) -> dict[str, Any]:
    s = db.symbol
    firm = db.book == "FCFF"
    retail = db.book == "FCFE"

    def equity(y: int) -> float:
        row = annual(db, s, "BS", y)
        return field(row, "bsa78") - field(row, "bsa210")

    years = range(db.fy - 4, db.fy + 1)

    def roe(y: int) -> float:
        base = (equity(y - 1) + equity(y)) / 2
        check(base > 0, "Vốn bình quân không dương")
        return field(annual(db, s, "IS", y), "isa22") / base * 100

    if not (firm or retail):
        v, _, fm = snapshot(db)
        try:
            _, m = latest_view(db, v)
            label = "TTM"
        except (ValueError, KeyError, ArithmeticError, TypeError, IndexError):
            m, label = fm, "FY"
        now = m["ROE"] * 100
        mid = median(roe(y) for y in years)
        alpha = 0.0 if db.book == "BANK" else 0.5
        change = alpha * (mid - now)
        goal = now + clip(change, -3, 3)
        return dict(
            roe=goal,
            now=now,
            mid=mid,
            alpha=alpha,
            change=change,
            t=max(0.0, min(2.0, goal / 2)),
            label=label,
        )
    t = select_basis(db, "TTM")
    a = inputs(t, s)

    def sales(y: int) -> float:
        x = field(annual(db, s, "IS", y), "isa3")
        check(x > 0, "Doanh thu không dương")
        return x

    def profit(y: int) -> float:
        inc = annual(db, s, "IS", y)
        return (
            sum(field(inc, k) for k in ("isa5", "isa9", "isa10")) if firm else field(inc, "isa22")
        )

    def capital(y: int) -> float:
        row = annual(db, s, "BS", y)
        liquid = field(row, "bsa2")
        deposit = deposits(row)
        if deposit is not None:
            liquid += deposit
        return field(row, "bsa78") + field(row, "bsa56") + field(row, "bsa71") - liquid

    def roic(y: int) -> float:
        base = (capital(y) + capital(y - 1)) / 2
        check(base > 0, "Vốn đầu tư không dương")
        return profit(y) * 80 / base

    mid = median(100 * profit(y) / sales(y) for y in years)
    now = 100 * a["EBIT" if firm else "parent_NI"] / a["sales"]
    limit = 3.0 if firm else 1.5
    trend = median(100 * (sales(y) / sales(y - 1) - 1) for y in years)
    ret = median(roic(y) if firm else roe(y) for y in years)
    b = 0.4 if firm else 0.35
    raw = min(trend, b * ret)
    result: dict[str, Any] = dict(
        now=now,
        mid=mid,
        alpha=0.5,
        change=(mid - now) / 2,
        m=clip((mid - now) / 2, -limit, limit),
        ret=ret,
        trend=trend,
        b=b,
        raw_g=raw,
        g=clip(raw, -2, 12),
        t=2.0,
        label=t.basis,
        observed=a[db.book + "_FY"],
        da=a["maintenance_estimate"],
    )
    if firm:
        prior = t.ttm_rows[3] if t.ttm_rows else annual(db, s, "BS", db.fy - 1)
        debt = a["debt"]
        avg = (debt + field(prior, "bsa56") + field(prior, "bsa71")) / 2
        check(avg > 0 or debt == 0, "Thiếu nợ bình quân")
        kd = -100 * a["isa8"] / avg if avg > 0 else 0.0
        result.update(debt=debt, cap=market(db, s)[2], kd=kd)
    return result


def suggest(feed: Any, db: Any) -> dict[str, Any]:
    r: dict[str, Any] = dict(
        ke=13.0 if db.book in ("FCFF", "FCFE") else 12.0, w=11.0, g=7.0, t=2.0, m=0.0
    )
    try:
        r.update(fundamentals(db))
    except (ValueError, TypeError, KeyError, ArithmeticError, IndexError):
        r["missing"] = True
    try:
        info = history(feed, db.symbol, db.asof)
        r.update(info)
        r.update(cost(info["beta"]))
        if "cap" in r:
            e, d = r["cap"], r["debt"]
            raw = (e * r["ke"] + d * 0.8 * max(r["kd"], 4.48)) / (e + d)
            r.update(raw_w=raw, w=clip(raw, 8, 20))
    except Exception:
        r["missing_beta"] = True
    return r


def cycle(db: Any, params: dict[str, float]) -> dict[str, float] | None:
    r = db.auto
    if r.get("label") != "TTM" or r.get("observed", 1) > 0:
        return None
    check(r["mid"] > 0, "Biên giữa chu kỳ không dương")
    p = params | {"Δ biên": r["mid"] - r["now"]}
    q = calculate(select_basis(db, "TTM"), p)
    return dict(
        observed=r["observed"],
        core=q["core_cash0"],
        equity=q["scenarios"][1]["equity"],
        per_share=q["scenarios"][1]["per_share"],
        margin=r["mid"],
        da=r["da"],
    )
