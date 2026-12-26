"""Steady-state bank valuation. Clean surplus and sustainable retention g/ROE."""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date

from engines.v2_common import (
    DISCLOSURE,
    VCB_REVISED,
    Confirmation,
    Equity,
    Snapshot,
    returns,
    unit,
    warnings,
)
from normalizer import Block, check, num


@dataclass(frozen=True)
class BankResult:
    basis: str
    version: str
    rate: float
    roe: float
    parent_book: float
    bvps: float | None
    ri: float
    ddm: float
    pb: float
    ri_per_share: float | None
    ddm_per_share: float | None
    pb_per_share: float | None
    warning: str


def _trailing(v: Snapshot) -> tuple[float, Equity, Equity, date]:
    a = v.annual
    check(v.latest and v.quarters, "TTM_MISSING")
    assert v.latest is not None
    year, q = v.latest
    check(year == a.year + 1 and 1 <= q <= 4, "TTM_PERIOD")
    end = date(year, q * 3, monthrange(year, q * 3)[1])
    rows = v.quarters
    check(len(rows) == 4 + q, "TTM_LENGTH")
    for i, row in enumerate(rows):
        check(
            (row.symbol, row.year, row.quarter) == (v.symbol, a.year + i // 4, i % 4 + 1),
            "TTM_SEQUENCE",
        )
        check(row.version == a.version, "TTM_VERSION")
        month = row.quarter * 3
        check(
            date(row.year, month, monthrange(row.year, month)[1]) <= row.published <= v.day,
            "TTM_PUBLICATION",
        )
        if a.version == VCB_REVISED:
            check(row.published >= DISCLOSURE, "TTM_VERSION_DATE")
        num(row.income, "isa22")
    check(rows[3].closing == a.closing, "TTM_BALANCE")
    gap = abs(sum(r.income for r in rows[:4]) - a.income)
    check(gap * 100 < abs(a.income) if a.income else gap == 0, "TTM_RECONCILIATION")
    opening, closing = rows[-5].closing, rows[-1].closing
    check(opening.parent > 0 and closing.parent > 0, "TTM_BOOK")
    return sum(r.income for r in rows[-4:]), opening, closing, end


def bank(
    v: Snapshot,
    ke: float,
    g: float,
    *,
    ttm: bool = False,
    confirmation: Confirmation | None = None,
    target_roe: float | None = None,
) -> BankResult:
    v.validate("BANK")
    a = v.annual
    n = v.shares.resolve(v.symbol, v.day, confirmation)
    income, opening, closing, end = a.income, a.opening, a.closing, date(a.year, 12, 31)
    basis, reason = f"FY{a.year}", ""
    if ttm and v.trailing:
        t = v.trailing
        income, opening, closing, end = t.income, t.opening, t.closing, t.end
        basis, reason = t.label, " · ".join(t.notes)
    elif ttm:
        try:
            income, opening, closing, end = _trailing(v)
            basis = f"TTM Q{end.month // 3}/{end.year}"
        except Block as exc:
            reason = f"{exc} · Tự động dùng BCTC năm"
    roe, pb = returns(income, opening, closing, ke, g, target_roe)
    book = closing.parent
    residual = (roe - ke) * book
    dividend = book * roe * (1 - g / roe)
    ri = num(book + residual / (ke - g), "RI")
    ddm = num(dividend / (ke - g), "DDM")
    return BankResult(
        basis,
        a.version,
        ke,
        roe,
        book,
        unit(book, n),
        ri,
        ddm,
        pb,
        unit(ri, n),
        unit(ddm, n),
        unit(book * pb, n),
        warnings(v.day, end, n, reason),
    )
