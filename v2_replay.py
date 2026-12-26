"""P0 Windows replay only. Historical accounting versions are not historical market quotes."""

import json
from datetime import date
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from engines.v2_common import (
    DISCLOSURE,
    ORIGINAL,
    VCB_REVISED,
    Annual,
    Equity,
    Metrics,
    Quarter,
    Shares,
    Snapshot,
)
from normalizer import check, eligible, field, raw, share_pair, single
from sector_policy import eligible_revision

ROOT = Path(__file__).parent / "fixtures" / "v2_p0"
DIGEST = "6d382a004dbad595423bd2f5ec47e99321bcbe6958ff1353100e8c4699d1097a"


def verify(root: Path = ROOT) -> None:
    index = (ROOT.parent / "FREEZE_V2.json").read_bytes()
    check(sha256(index).hexdigest() == DIGEST, "FREEZE_INDEX")
    hashes = json.loads(index)["sha256"]
    check(
        set(hashes) == {f.name for f in root.iterdir() if f.is_file()} and len(hashes) == 30,
        "FILE_SET",
    )
    for name, digest in hashes.items():
        check(sha256((root / name).read_bytes()).hexdigest() == digest, "CHECKSUM " + name)
    manifest = json.loads((root / "manifest.json").read_bytes())
    check(not manifest["errors"] and len(manifest["files"]) == 28, "MANIFEST")
    for name, item in manifest["files"].items():
        check(
            hashes[name + (".html" if name.endswith("vs") else ".json")] == item["sha256"],
            "MANIFEST_HASH",
        )


def _rows(symbol: str, table: str, period: str = "years") -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = json.loads((ROOT / f"{symbol}{table}.json").read_bytes())["data"][
        period
    ]
    check(all(x["ticker"] == symbol for x in rows), "WRONG_TICKER")
    return rows


def _year(symbol: str, table: str, year: int = 2025) -> dict[str, Any]:
    return single(
        [x for x in _rows(symbol, table) if x["yearReport"] == year and x["lengthReport"] == 5],
        "YEAR",
    )


def _book(row: dict[str, Any]) -> Equity:
    return Equity(field(row, "bsa78"), field(row, "bsa210"))


def _published(row: dict[str, Any]) -> date:
    return date.fromisoformat(row["publicDate"][:10])


def vcb_version(day: date) -> Annual:
    verify()
    opening = _book(_year("VCB", "BS", 2024))
    closing = _book(_year("VCB", "BS"))
    if eligible_revision(DISCLOSURE.isoformat(), day.isoformat()):
        return Annual(
            "VCB",
            2025,
            DISCLOSURE,
            VCB_REVISED,
            field(_year("VCB", "IS"), "isa22"),
            opening,
            closing,
        )

    published = ORIGINAL
    check(day > published, "NO_PUBLISHED_FY")
    return Annual(
        "VCB",
        2025,
        published,
        "VCB-FY2025-original",
        35177663000000,
        opening,
        Equity(224558726000000, 71521000000),
    )


def frozen(symbol: str) -> Snapshot:
    verify()
    check(symbol in {"VCB", "MBB", "KDH", "NLG"}, "SYMBOL")
    audit = json.loads((ROOT / "checks.json").read_bytes())[symbol]
    day = date.fromisoformat(audit["price"][0])
    files = {
        symbol + "_" + t + ".json": json.loads((ROOT / f"{symbol}{t}.json").read_bytes())
        for t in ("price", "shares", "cafe")
    }
    files[symbol + "_vs.html"] = (ROOT / f"{symbol}vs.html").read_text(encoding="utf-8-sig")
    db = SimpleNamespace(files=files, asof=day)
    price = raw(db, symbol, day.isoformat())
    check(audit["price"][1:] == [price, price], "PRICE")
    reported = eligible(db, symbol)["reportDate"]
    a, b = share_pair(db, symbol)
    check(audit["shares"][:3] == [reported, a, b], "SHARES")
    shares = Shares(a, b, date.fromisoformat(reported))
    bs, isrow, cf = (_year(symbol, k) for k in ("BS", "IS", "CF"))
    annual = (
        vcb_version(day)
        if symbol == "VCB"
        else Annual(
            symbol,
            2025,
            max(map(_published, (bs, isrow, cf))),
            "FY2025-original",
            field(isrow, "isa22"),
            _book(_year(symbol, "BS", 2024)),
            _book(bs),
        )
    )
    if symbol in {"KDH", "NLG"}:
        metrics = Metrics(
            field(bs, "bsa53"),
            field(bs, "bsa15"),
            field(bs, "bsa58"),
            field(bs, "bsa56"),
            field(bs, "bsa71"),
            field(cf, "cfa18"),
        )
        return Snapshot(symbol, day, annual, shares, metrics=metrics)
    balances = _rows(symbol, "BS", "quarters")
    quarters = []
    for r in _rows(symbol, "IS", "quarters"):
        y, q = r["yearReport"], r["lengthReport"]
        if not (2025, 1) <= (y, q) <= (2026, 3):
            continue
        balance = single(
            [x for x in balances if (x["yearReport"], x["lengthReport"]) == (y, q)], "QUARTER"
        )

        quarters.append(
            Quarter(
                symbol,
                y,
                q,
                max(_published(r), _published(balance)),
                None,
                field(r, "isa22"),
                _book(balance),
            )
        )
    return Snapshot(symbol, day, annual, shares, quarters=tuple(quarters), latest=(2026, 3))


if __name__ == "__main__":
    from dataclasses import asdict

    from engines.bank_ri import bank
    from engines.realestate_rnav import property_value

    samples: dict[str, Any] = {"illustrative_only": True, "ke": 0.12, "growth": 0.02, "unit": "VND"}
    for code in ("VCB", "MBB", "KDH", "NLG"):
        snap = frozen(code)
        result = (
            bank(snap, 0.12, 0.02, ttm=True)
            if not snap.metrics
            else property_value(snap, 0.12, 0.02)
        )
        samples[code] = {
            "as_of": snap.day.isoformat(),
            "shares": asdict(snap.shares),
            "result": asdict(result),
        }
    print(json.dumps(samples, indent=2, default=str, allow_nan=False))
