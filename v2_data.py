from datetime import date
from typing import Any

from engines.v2_common import (
    DISCLOSURE,
    ORIGINAL,
    VCB_REVISED,
    Annual,
    Equity,
    Metrics,
    Shares,
    Snapshot,
)
from normalizer import annual, check, eligible, field, raw, share_pair
from sector_policy import eligible_revision


def accounts(db: Any) -> tuple[Annual, Metrics | None, dict[str, float]]:
    s, y = db.symbol, db.fy
    bs, inc = (annual(db, s, k, y) for k in ("BS", "IS"))
    prior = annual(db, s, "BS", y - 1)
    opening = Equity(field(prior, "bsa78"), field(prior, "bsa210"))
    closing = Equity(field(bs, "bsa78"), field(bs, "bsa210"))
    profit = field(inc, "isa22")
    published = max(
        db.asof
        if getattr(db, "provider", "") == "CafeF"
        else date.fromisoformat(annual(db, s, k, y)["publicDate"][:10])
        for k in (("BS", "IS") if db.book == "BANK" else ("BS", "IS", "CF"))
    )
    version = f"FY{y}-API"
    if s == "VCB" and y == ORIGINAL.year - 1:
        revised = eligible_revision(DISCLOSURE.isoformat(), db.asof.isoformat())
        published = DISCLOSURE if revised else ORIGINAL
        version = VCB_REVISED if revised else "VCB-FY2025-original"
        expected = (
            (58777199, 3523691, -25255503, -3196898, 35211411, 2442324081, 224587750)
            if revised
            else (58771410, 3469867, -25242799, -3192186, 35177663, 2442279166, 224558726)
        )
        for k, v in zip(
            ("isb27", "isb30", "isb39", "isb41", "isa22", "bsa53", "bsa78", "bsb104", "bsb113"),
            (*expected, 1673525675, 1672534846),
            strict=True,
        ):
            check(
                field(bs if k.startswith("b") else inc, k) == v * 10**6,
                "VCB · Cần đối chiếu lại phiên bản " + k,
            )
    a = Annual(s, y, published, version, profit, opening, closing)
    metrics, indicators = indicate(
        db.book, bs, prior, inc, {} if db.book == "BANK" else annual(db, s, "CF", y)
    )
    return a, metrics, indicators


def indicate(
    book: str, bs: dict[str, Any], prior: dict[str, Any], inc: dict[str, Any], cf: dict[str, Any]
) -> tuple[Metrics | None, dict[str, float]]:
    opening = Equity(field(prior, "bsa78"), field(prior, "bsa210"))
    closing = Equity(field(bs, "bsa78"), field(bs, "bsa210"))
    profit = field(inc, "isa22")
    roe = profit / ((opening.parent + closing.parent) / 2)
    m = {"ROE": roe, "NCI": closing.nci, "parent": closing.parent}
    if book == "BANK":

        def earning(row: dict[str, Any]) -> float:
            values = [field(row, k) for k in ("bsb98", "bsb99", "bsb103", "bsb106")]
            check(min(values) >= 0 and sum(values) > 0, "Thiếu tài sản sinh lãi")
            return sum(values)

        total = field(inc, "isb38")
        check(total > 0, "Tổng thu nhập hoạt động không dương")
        m.update(
            nim=field(inc, "isb27") / ((earning(prior) + earning(bs)) / 2),
            provision=-field(inc, "isb41") / total,
        )
        return None, m
    metrics = Metrics(
        field(bs, "bsa53"),
        field(bs, "bsa15"),
        field(bs, "bsa58"),
        field(bs, "bsa56"),
        field(bs, "bsa71"),
        field(cf, "cfa18"),
    )
    check(metrics.assets > 0 and closing.total > 0, "Thiếu tài sản hoặc vốn chủ")
    m.update(
        inventory=metrics.inventory / metrics.assets,
        advances=metrics.advances,
        leverage=(metrics.short_debt + metrics.long_debt) / closing.total,
        cfo=metrics.cfo,
    )
    return metrics, m


def latest_view(db: Any, v: Snapshot) -> tuple[Snapshot, dict[str, float]]:
    from dataclasses import replace

    from engines.v2_common import Trailing
    from normalizer import report
    from periods import flows, latest

    y, q, end = latest(db)
    notes: list[str] = []
    bank = db.book == "BANK"
    keys = ("isa22", "isb27", "isb38", "isb41") if bank else ("isa22",)
    inc = flows(db, "IS", keys, notes)
    cf = {} if bank else flows(db, "CF", ("cfa18",), notes)
    bs, prior = (report(db, db.symbol, "BS", yr, q) for yr in (y, y - 1))
    if v.annual.version == VCB_REVISED:
        notes.append(
            f"Bản hồi tố {DISCLOSURE:%d/%m/%Y} · chưa xác định phân bổ điều chỉnh từng quý"
        )
    metrics, indicators = indicate(db.book, bs, prior, inc, cf)
    t = Trailing(
        v.symbol,
        v.annual.version,
        end,
        inc["isa22"],
        Equity(field(prior, "bsa78"), field(prior, "bsa210")),
        Equity(field(bs, "bsa78"), field(bs, "bsa210")),
        metrics,
        tuple(notes),
    )
    out = replace(v, trailing=t)
    out.validate(db.book)
    return out, indicators


def flags(m: dict[str, float]) -> list[str]:
    if "nim" in m:
        return ["BANK_PROVISION" if m["provision"] >= 0.1 else "BANK_NIM"] + (
            ["BANK_NCI"] if m["NCI"] else []
        )
    return (
        ["PROJECT"]
        + (["CASH"] if m["cfo"] < 0 else [])
        + (["DEBT"] if m["leverage"] >= 0.5 else [])
    )


def screen_sector(db: Any) -> dict[str, Any]:
    a, _, m = accounts(db)
    previous = field(annual(db, db.symbol, "IS", db.fy - 1), "isa22")
    prior = field(annual(db, db.symbol, "IS", db.fy - 2), "isa22")
    f = flags(m)
    return dict(
        years=3,
        flags=f,
        risks=len(set(f) & {"CASH", "DEBT", "BANK_PROVISION"}),
        severe=previous <= 0
        and a.income <= 0
        or prior > 0
        and a.income < 0
        and previous < prior * 0.6,
    )


def snapshot(db: Any) -> tuple[Snapshot, int, dict[str, float]]:
    s = db.symbol
    check(not db.fallback, "Nguồn đang lỗi. Hãy làm mới để xác minh giá, báo cáo và số cổ phiếu.")
    price = raw(db, s, str(db.asof))
    if getattr(db, "resolved", None):
        shares = Shares(db.resolved, db.resolved, db.asof)
    else:
        x, y = share_pair(db, s)
        shares = Shares(x, y, date.fromisoformat(eligible(db, s)["reportDate"]))
    a, m, indicators = accounts(db)
    v = Snapshot(s, db.asof, a, shares, icb=db.info["icb"], metrics=m)
    v.validate(db.book)
    return v, price, indicators
