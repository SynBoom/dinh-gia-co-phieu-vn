from statistics import mean

from engines.v3_common import Case, Result
from normalizer import check, field


def broker(c: Case) -> Result:
    c.validate("BROKER")
    p = c.plan
    last = c.end.year - int(c.end.month != 12)

    if not c.db.annual_basis and not all(c.db.has_year(k, last) for k in ("IS", "BS")):
        last -= 1

    def equity(y: int) -> float:
        row = c.db.get("BS", y)
        nci = field(row, "bsa210")
        parent = field(row, "bsa78") - nci
        check(nci >= 0 and parent > 0, "BOOK")
        return parent

    roes = [
        2 * field(c.db.get("IS", y), "isa22") / (equity(y) + equity(y - 1))
        for y in range(last - 4, last + 1)
    ]
    roe = mean(roes)
    check(roe > p.terminal, "ROE_LIMIT")
    start = c.parent()
    book = start
    ri = start
    for year in range(1, 6):
        ri += (roe - p.ke) * book / (1 + p.ke) ** year
        book *= 1 + p.terminal
    ri += (roe - p.ke) * book / (p.ke - p.terminal) / (1 + p.ke) ** 5
    multiple = (roe - p.terminal) / (p.ke - p.terminal)
    flags: set[str] = set()
    metrics = {
        "ROE_5Y": roe,
        "PB": multiple,
        "parent": start,
        "loans": c.bs("bss215"),
        "FVTPL": c.bs("bsa6"),
    }
    for key in ("iss115", "iss124", "iss42", "iss120", "isa22"):
        metrics[key] = c.flow(key, flags)
    if metrics["iss124"] > 0 or metrics["iss115"] < 0:
        flags.add("FVTPL_SIGN")
    return c.finish("PB", {"PB": multiple * start, "RI": ri}, metrics, flags)
