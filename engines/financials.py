"""Gate 2. All amounts VND, all rates decimal."""

from copy import copy
from datetime import date
from typing import Any

from engines.models import BOOKS as BOOKS
from engines.models import TAX
from normalizer import Block, D, annual, check, field, num, report
from periods import flows, latest
from sector_policy import guard_v1


def route(s: str) -> str:
    check(s in BOOKS, "SKIP | Ngoài mẫu V1 hoặc chưa xác nhận ngành")
    return BOOKS[s]


FLOWS = {
    "IS": ("isa3", "isa4", "isa5", "isa8", "isa9", "isa10", "isa20", "isa22"),
    "CF": ("cfa2", "cfa14", "cfa18", "cfa19", "cfa29", "cfa30", "cfa31"),
}
FALLBACK = "Không dựng được TTM an toàn · đang dùng BCTC năm"


def four_flows(db: Any, section: str, year: int, quarter: int) -> dict[str, float]:
    rows = []
    for index in range(year * 4 + quarter - 4, year * 4 + quarter):
        y, q = divmod(index, 4)
        rows.append(report(db, db.symbol, section, y, q + 1))
    return {k: sum(field(row, k) for row in rows) for k in FLOWS[section]}


def select_basis(source: Any, requested: str) -> Any:
    """Build a per-run view. Keep cached raw rows and the annual screening series intact."""
    check(requested in ("FY", "TTM"), "BASIS")
    db = copy(source)
    db.requested_basis = requested
    db.basis = "FY"
    db.period_label = f"FY{db.fy}"
    db.period_end = date(db.fy, 12, 31)
    db.ttm_rows = None
    db.basis_error = None
    db.period_warnings = []
    if requested == "FY":
        return db
    try:
        y, q, end = latest(db)
        inc, cf = (flows(db, k, FLOWS[k], db.period_warnings) for k in ("IS", "CF"))
        bs = report(db, db.symbol, "BS", y, q)
        prior = report(db, db.symbol, "BS", y - 1, q)
        for row in (bs, prior):
            for k in ("bsa78", "bsa56", "bsa71", "bsa2", "bsa15"):
                field(row, k)
        field(bs, "bsa210")
    except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError, IndexError) as exc:
        db.basis_error = str(exc) if isinstance(exc, Block) else "Dữ liệu quý không hợp lệ"
        return db
    if q == 3:
        from v3_data import Reports

        rows = {k: db.files[db.symbol + "_" + k + ".json"]["data"] for k in ("IS", "CF")}
        if Reports(db.symbol, db.asof, rows).scope_break(end):
            db.period_warnings.append(
                "Thay đổi phạm vi hợp nhất trong kỳ TTM — nên đối chiếu thêm cơ sở BCTC Năm kiểm toán (FY) · Dấu hiệu thống kê, có thể do mùa vụ."
            )
    db.ttm_rows = (inc, cf, bs, prior)
    db.period_end = end
    db.period_label = f"TTM Q{q}/{y}"
    db.basis = "TTM"
    return db


def deposits(row: dict[str, Any]) -> float | None:
    if row.get("bsa5") is None:
        return None
    v = field(row, "bsa5")
    check(v >= 0, "DEPOSIT_SIGN")
    return v


def inputs(db: Any, s: str, maintenance_da: float = 1.0) -> dict[str, Any]:
    guard_v1(db, s)
    if not hasattr(db, "book"):
        route(s)
    year = getattr(db, "fy", getattr(db, "asof", D).year - 1)
    check(num(maintenance_da, "maintenance_da") > 0, "MAINTENANCE")
    if getattr(db, "ttm_rows", None):
        inc, cf, bs, prior = db.ttm_rows
    else:
        inc, cf, bs = [annual(db, s, k, year) for k in ("IS", "CF", "BS")]
        prior = annual(db, s, "BS", year - 1)

    firm = getattr(db, "book", BOOKS.get(s)) == "FCFF"
    funds = deposits(bs) if firm else None
    old = deposits(prior) if firm else None
    extra: dict[str, Any] = {}
    if funds is not None:
        extra.update(bsa5=funds, bsa2=field(bs, "bsa2"))

    def ic(b: dict[str, Any]) -> float:
        return field(b, "bsa78") + field(b, "bsa56") + field(b, "bsa71") - field(b, "bsa2")

    i = field(inc, "isa8")
    cfo = field(cf, "cfa18")
    capex = field(cf, "cfa19")
    check(i <= 0, "INTEREST_SIGN")
    check(capex < 0, "CAPEX_REVIEW")
    cash_i = field(cf, "cfa14")
    check(cash_i <= 0, "CASH_INTEREST_SIGN")
    sales = field(inc, "isa3")
    gross = field(inc, "isa5")
    ebit = gross + field(inc, "isa9") + field(inc, "isa10")
    da = field(cf, "cfa2")
    debt = field(bs, "bsa56") + field(bs, "bsa71")
    cash = field(bs, "bsa2")
    if funds is not None:
        check(cash >= 0, "CASH_SIGN")
        cash += funds
    nci = field(bs, "bsa210")
    ni = field(inc, "isa20")
    parent = field(inc, "isa22")
    net_debt_issued = sum(field(cf, k) for k in ("cfa29", "cfa30", "cfa31"))
    investment = (ic(prior) + ic(bs)) / 2
    if funds is not None and old is not None:
        investment -= (old + funds) / 2
        extra["prior_bsa5"] = old
    inventory = (field(prior, "bsa15") + field(bs, "bsa15")) / 2
    check(
        min(sales, investment, inventory, da) > 0 and min(cash, nci, debt) >= 0, "INVALID_BALANCE"
    )
    nopat = ebit * (1 - TAX)
    maintenance = da * maintenance_da
    return dict(
        **extra,
        isa8=i,
        cfa18=cfo,
        cfa19=capex,
        interest_paid=cash_i,
        net_borrowing=net_debt_issued,
        FCFF_FY=cfo - cash_i * (1 - TAX) + capex,
        FCFE_FY=cfo + capex + net_debt_issued,
        owner_earnings_proxy=cfo - maintenance,
        maintenance_estimate=maintenance,
        spend_less_maintenance=-capex - maintenance,
        capex_da=-capex / da,
        invested_capital_avg=investment,
        ROIC=nopat / investment,
        EBIT=ebit,
        EBITDA=ebit + da,
        NOPAT=nopat,
        NI=ni,
        parent_NI=parent,
        sales=sales,
        debt=debt,
        cash=cash,
        NCI=nci,
        gross_margin=gross / sales,
        inventory_turns=-field(inc, "isa4") / inventory,
        CFO_NI=cfo / ni if ni > 0 else None,
    )
