from statistics import mean

from engines.v3_common import Case, Result
from normalizer import check, field, num


def holding(c: Case) -> Result:
    c.validate("HOLDING")
    last = c.end.year - int(c.end.month != 12)
    if not c.db.annual_basis and not all(c.db.has_year(k, last) for k in ("IS", "BS")):
        last -= 1

    def parent(y: int) -> float:
        row = c.db.get("BS", y)
        total, nci = field(row, "bsa78"), field(row, "bsa210")
        check(total > nci >= 0, "BOOK")
        return total - nci

    roe = mean(
        2 * field(c.db.get("IS", y), "isa22") / (parent(y) + parent(y - 1))
        for y in range(last - 4, last + 1)
    )
    book = c.parent()
    rate = c.plan.ke
    growth = min(c.plan.terminal, max(0, roe / 2))
    check(roe > 0, "ROE 5 năm không dương, chưa đủ cơ sở áp dụng P/B ổn định")
    pb = (roe - growth) / (rate - growth)
    delta = num(c.plan.sotp_billion, "SOTP") * 1e9
    short, long = c.bs("bsa56"), c.bs("bsa71")
    check(min(short, long) >= 0, "DEBT")
    metrics = dict(
        ROE_5Y=roe,
        PB=pb,
        parent=book,
        growth=growth,
        NCI_ratio=c.bs("bsa210") / c.bs("bsa78"),
        Debt_ratio=(short + long) / book,
        SOTP_delta=delta,
    )
    flags = {"NCI_RISK", "DEBT_RISK"}
    if growth != c.plan.terminal:
        flags.add("Tăng trưởng dài hạn giới hạn ở 50% ROE 5 năm")
    return c.finish("SOTP", {"PB": book * pb, "SOTP": book * pb + delta}, metrics, flags)
