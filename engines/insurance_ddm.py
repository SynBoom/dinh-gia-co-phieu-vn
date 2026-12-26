from engines.v3_common import Case, Result, ddm
from normalizer import check


def insurer(c: Case) -> Result:
    c.validate("INSURER")
    p = c.plan
    flags: set[str] = set()
    m = {
        key: c.flow(key, flags)
        for key in ("isi51", "isi105", "isi64", "isi65", "isi86", "isi87", "isa22")
    }
    check(m["isi105"] > 0 and m["isi86"] <= 0 and m["isi65"] <= 0, "INSURANCE_SIGN")
    book = c.parent()
    roe = 2 * m["isa22"] / (book + c.parent(1))
    check(roe > p.terminal, "ROE_LIMIT")
    pb = (roe - p.terminal) / (p.ke - p.terminal)
    m.update(ROE=roe, PB=pb, parent=book)
    return c.finish("DDM", {"DDM": ddm(p), "PB": pb * book}, m, flags)
