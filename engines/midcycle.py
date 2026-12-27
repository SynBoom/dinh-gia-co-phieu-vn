from datetime import date
from statistics import median

from engines.v3_cash import pv
from normalizer import check, field, num
from v3_data import Reports


def normalized(
    r: Reports,
    end: date,
    last: int,
    shares: int,
    g: float,
    wacc: float,
    terminal: float,
    tax: float,
    required: bool = False,
) -> dict[str, float] | None:
    check(r.branch in ("FCFF", "TECH", "INFRA") and end <= r.day, "CYCLE_SCOPE")
    check(0 <= tax < 1 and shares > 0 and int(shares) == shares, "CYCLE_INPUT")
    flags: set[str] = set()
    cfo, interest, spend = (r.flow("CF", k, end, flags) for k in ("cfa18", "cfa14", "cfa19"))
    check(spend <= 0 and interest <= 0, "CASH_SIGN")
    observed = cfo - interest * (1 - tax) + spend
    if observed > 0 and not required:
        return None
    margins = []
    for y in range(last - 4, last + 1):
        row = r.get("IS", y)
        sales = field(row, "isa3")
        check(sales > 0, "SALES")
        margins.append(sum(field(row, k) for k in ("isa5", "isa9", "isa10")) / sales)
    margin = median(margins)
    revenue = r.flow("IS", "isa3", end, flags)
    da = r.flow("CF", "cfa2", end, flags)
    check(revenue > 0 and da > 0, "CYCLE_DA")
    maintenance = 1.1 * da
    cash = revenue * margin * (1 - tax) + da - maintenance
    check(
        cash > 0,
        f"FCFF chuẩn hóa 5 năm {cash / 1e9:,.1f} tỷ đ không dương (biên EBIT {margin:.2%}). Không ngoại suy giá trị.",
    )
    bs = r.get("BS", end.year, 5 if r.annual_basis else end.month // 3)
    money, short, long, nci = (field(bs, k) for k in ("bsa2", "bsa56", "bsa71", "bsa210"))
    check(min(money, short, long, nci) >= 0, "BALANCE_SIGN")
    if r.branch == "FCFF":
        from engines.financials import deposits

        extra = deposits(bs)
        if extra is not None:
            money += extra
    years = 10 if r.branch == "INFRA" else 5
    equity = num(pv(cash, wacc, g, terminal, years) + money - short - long - nci, "EQUITY")
    return dict(
        observed=observed,
        bridge=money - short - long - nci,
        debt_including_finance_leases=short + long,
        core=cash,
        maintenance=maintenance,
        da=da,
        margin=100 * margin,
        equity=equity,
        per_share=equity / shares,
        years=years,
        actual_capex=-spend,
    )
