"""Book multiple plus one parent-attributable net adjustment, all outputs in VND."""

from dataclasses import dataclass
from datetime import date

from engines.v2_common import Confirmation, Snapshot, returns, unit, warnings
from normalizer import check, num


@dataclass(frozen=True)
class PropertyResult:
    basis: str
    roe: float
    pb: float
    parent_book: float
    base: float
    adjustment: float
    equity: float
    per_share: float | None
    inventory_ratio: float
    advances: float
    debt_to_equity: float
    cfo: float
    warning: str


def property_value(
    v: Snapshot,
    ke: float,
    g: float,
    land_delta_billion: float = 0,
    *,
    confirmation: Confirmation | None = None,
    ttm: bool = False,
    target_roe: float | None = None,
) -> PropertyResult:
    v.validate("REAL_ESTATE")
    t = v.trailing if ttm else None
    check(not ttm or t is not None, "TTM_MISSING")
    a = t if t else v.annual
    m = t.metrics if t else v.metrics
    check(m is not None, "MISSING_METRICS")
    assert m is not None
    check(num(a.closing.total, "bsa78") > 0, "LEVERAGE_DENOMINATOR")
    check(0 <= num(m.inventory, "bsa15") <= num(m.assets, "bsa53") and m.assets > 0, "ASSETS")
    check(
        min(num(m.advances, "bsa58"), num(m.short_debt, "bsa56"), num(m.long_debt, "bsa71")) >= 0,
        "INVALID_LIABILITY",
    )
    n = v.shares.resolve(v.symbol, v.day, confirmation)
    roe, pb = returns(a.income, a.opening, a.closing, ke, g, target_roe)
    base = num(a.closing.parent * pb, "base")
    delta = num(land_delta_billion, "net_delta") * 1_000_000_000
    equity = num(base + delta, "adjusted")
    return PropertyResult(
        t.label if t else f"FY{v.annual.year}",
        roe,
        pb,
        a.closing.parent,
        base,
        delta,
        equity,
        unit(equity, n),
        m.inventory / m.assets,
        m.advances,
        num((m.short_debt + m.long_debt) / a.closing.total, "leverage"),
        num(m.cfo, "cfa18"),
        warnings(
            v.day, t.end if t else date(v.annual.year, 12, 31), n, " · ".join(t.notes) if t else ""
        ),
    )
