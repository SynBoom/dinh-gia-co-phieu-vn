from engines.v3_common import Case, Result, ddm
from normalizer import check, num


def pv(cash: float, rate: float, g: float, t: float, years: int) -> float:
    check(cash > 0 and 0 <= t < rate and -1 < g, "CASH_DOMAIN")
    ratio = (1 + g) / (1 + rate)
    return cash * (sum(ratio**i for i in range(1, years + 1)) + ratio**years * (1 + t) / (rate - t))


def operating(c: Case, branch: str) -> Result:
    check(branch in ("INFRA", "TECH", "BUILD"), "CASH_BRANCH")
    c.validate(branch)
    p = c.plan
    flags: set[str] = set()
    w = num(p.wacc, "WACC")
    g = num(p.growth, "growth")
    tax = num(p.tax, "tax")
    check(0 <= tax < 1 and w > p.terminal, "WACC_TAX")
    cfo, capex, interest = (c.flow(k, flags) for k in ("cfa18", "cfa19", "cfa14"))
    check(capex <= 0 and interest <= 0, "CASH_SIGN")
    cash, short, long, nci = (c.bs(k) for k in ("bsa2", "bsa56", "bsa71", "bsa210"))
    check(min(cash, short, long, nci) >= 0, "BALANCE_SIGN")
    delta = num(p.margin_delta, "margin_delta")
    check(abs(delta) <= 0.05 and (not delta or branch in ("TECH", "BUILD")), "MARGIN")
    adjustment = c.flow("isa3", flags) * delta * (1 - tax) if delta else 0.0
    fcff = cfo + capex - interest * (1 - tax) + adjustment
    bridge = cash - short - long - nci
    years = 10 if branch == "INFRA" else 5
    m = {
        "cash": cash,
        "debt": short + long,
        "NCI": nci,
        "interest": interest,
        "capex": capex,
        "FCFF": fcff,
        "bridge": bridge,
        "years": years,
        "CFO": cfo,
    }
    if delta:
        m["margin_adjustment"] = adjustment
    if branch == "BUILD":
        assets, ar = c.bs("bsa53"), c.bs("bsa9")
        ni = c.flow("isa20", flags)
        check(assets > 0 and 0 <= ar <= assets and ni > 0, "BUILD_DATA")
        check(
            0 < num(p.receivable_limit, "limit") <= 1 and num(p.conversion_floor, "floor") > 0,
            "LIMITS",
        )
        m.update(receivables_assets=ar / assets, CFO_NET=cfo / ni)
        if ar / assets >= p.receivable_limit:
            flags.add("HIGH_RECEIVABLES")
        if cfo / ni < p.conversion_floor:
            flags.add("LOW_CASH_CONVERSION")
    values = {"FCFF": pv(fcff, w, g, p.terminal, years) + bridge}
    if branch == "TECH":
        fcfe = cfo + capex + adjustment + sum(c.flow(k, flags) for k in ("cfa29", "cfa30", "cfa31"))
        m["FCFE_group"] = fcfe
        if fcfe > 0:
            values["FCFE"] = pv(fcfe, p.ke, g, p.terminal, years) - nci
        else:
            flags.add("NONPOSITIVE_FCFE")
    if branch == "INFRA":
        if p.next_dividend is None:
            flags.add("MISSING_D1")
        else:
            values["DDM"] = ddm(p)
    return c.finish("FCFF", values, m, flags)


def infrastructure(c: Case) -> Result:
    from engines.midcycle import normalized
    from sector_policy import cycle_required

    if not cycle_required(c.db.symbol, c.db.icb):
        return operating(c, "INFRA")
    c.validate("INFRA")
    p = c.plan
    last = c.db.latest_fy or c.end.year - int(c.end.month != 12)
    if not c.db.annual_basis and not c.db.has_year("IS", last):
        last -= 1
    shares = c.decision.shares
    check(shares is not None, "SHARE_EVIDENCE")
    assert shares is not None
    cycle = normalized(
        c.db,
        c.end,
        last,
        shares,
        num(p.growth, "growth"),
        num(p.wacc, "WACC"),
        p.terminal,
        num(p.tax, "tax"),
        True,
    )
    assert cycle is not None
    valuations = {"FCFF": cycle["equity"]}
    if p.next_dividend is not None:
        valuations["DDM"] = ddm(p)
    return c.finish(
        "FCFF",
        valuations,
        dict(
            cycle,
            FCFF=cycle["core"],
            cash=c.bs("bsa2"),
            debt=c.bs("bsa56") + c.bs("bsa71"),
            NCI=c.bs("bsa210"),
        ),
        {"FCFF chuẩn hóa 5 năm · nợ vay và thuê tài chính đã gộp"},
    )


def technology(c: Case) -> Result:
    return operating(c, "TECH")


def construction(c: Case) -> Result:
    return operating(c, "BUILD")
