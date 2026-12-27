"""Frozen Windows input. No extraction, network, rolling system clock or inferred zeros."""

import hashlib
import html
import io
import json
import math
import re
import zipfile
from datetime import date
from pathlib import Path
from typing import Any, Never, TypeVar

T = TypeVar("T")
Row = dict[str, Any]

ROOT = Path(__file__).resolve().parent
ZIP = ROOT / "fixtures" / "P0_Golden_Candidate_20261222_202121_431312.zip"
SHA = "72b37eb3cce81c53550d76c7d7192c42e83a1a55f02ad3de48990ebe2c7c1637"
D = date.fromisoformat(ZIP.stem.split("_")[3])


class Block(ValueError):
    """Fail closed. Do not turn this exception into a numeric result."""


def check(ok: object, message: str) -> None:
    if not ok:
        raise Block(message)


def num(v: object, name: str) -> float:
    if not isinstance(v, (float, int)) or type(v) not in (float, int) or not math.isfinite(v):
        raise Block("MISSING_OR_INVALID " + name)
    return v


def field(row: Row, name: str) -> float:
    return num(row.get(name), name)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify(data: bytes) -> None:
    check(digest(data) == SHA, "ZIP_HASH")


class Frozen:
    def __init__(self) -> None:
        blob = ZIP.read_bytes()
        verify(blob)
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            rawfiles = {k: z.read(k) for k in z.namelist()}
        lines = rawfiles["SHA256SUMS.txt"].decode().splitlines()
        for line in lines:
            h, k = line.split()
            check(digest(rawfiles[k]) == h, "FILE_HASH " + k)
        manifest = json.loads(rawfiles["manifest.json"])
        check(
            manifest["environment"]["windows"] and date.fromisoformat(manifest["start"][:10]) == D,
            "ENV",
        )
        for log in manifest["requests"].values():
            check(
                log["status"] == 200 and digest(rawfiles[log["file"]]) == log["sha256"],
                "REQUEST_HASH",
            )
        self.checked, self.responses = len(lines), len(manifest["requests"])
        check((len(rawfiles), self.checked, self.responses) == (48, 47, 44), "INCOMPLETE")
        self.files: dict[str, Any] = {
            k: json.loads(v) if k.endswith(".json") else v.decode("utf-8-sig")
            for k, v in rawfiles.items()
        }


def single(rows: list[T], label: str) -> T:
    check(len(rows) == 1, label)
    return rows[0]


def eligible(db: Any, s: str, asof: date | None = None) -> Row:
    asof = asof or getattr(db, "asof", D)
    assert asof is not None
    check(asof <= getattr(db, "asof", D), "AS_OF")
    candidates = []
    for r in db.files[s + "_shares.json"]["data"]:
        if date.fromisoformat(r["reportDate"]) > asof:
            continue
        check(r["code"] == s and r["ratioCode"] == "OUTSTANDING_SHARES", "SHARE_TYPE")
        candidates.append(r)
    check(candidates, "NO_SHARES")
    latest = max(r["reportDate"] for r in candidates)
    return single([r for r in candidates if r["reportDate"] == latest], "DUPLICATE_SHARES")


def count(v: float, vs: float) -> int:
    for n in (v, vs):
        check(num(n, "shares") > 0 and int(n) == n, "INVALID_SHARES")
    check(
        abs(int(v) - int(vs)) * 1000 <= int(v),
        f"MANUAL_SHARES {int(v)} vs {int(vs)} | Cần xác nhận thủ công",
    )
    return int(v)


def share_pair(db: Any, s: str) -> tuple[float, int]:
    row = eligible(db, s)
    page = html.unescape(db.files[s + "_vs.html"])
    check("<title>" + s + ":" in page, "SHARE_SYMBOL")
    text = single(re.findall(r"Khối lượng lưu hành.{1,350}?([\d,]{8,})", page, re.S), "SHARE_HTML")
    return field(row, "value"), int(text.replace(",", ""))


def pair(a: float, lo: float, hi: float, b: float, low: float, high: float) -> int:
    for v in (a, lo, hi, b, low, high):
        check(num(v, "price") > 0, "PRICE_INVALID")
    check(lo <= a <= hi and low <= b <= high, "PRICE_RANGE | Khóa vốn hóa")
    if a == b * 1000 or b == a * 1000:
        a = b = min(a, b)
    check(a == b, "PRICE_MISMATCH | Khóa vốn hóa")
    check(abs(a * 1000 - round(a * 1000)) < 1e-6, "PRICE_UNIT")
    return round(a * 1000)


def raw(db: Any, s: str, day: str) -> int:
    t = date.fromisoformat(day)
    check(t <= getattr(db, "asof", D), "AS_OF")
    ex = s == "VNM" and any(
        r.get("date") == day for r in db.files.get("VNM_ex.json", {}).get("data", [])
    )
    a = db.files[s + ("_ex.json" if ex else "_price.json")]["data"]
    b = db.files[s + ("_exc.json" if ex else "_cafe.json")]["Data"]["Data"]
    x = single(
        [
            r
            for r in a
            if r["date"] == day
            and r["code"] == s
            and r["floor"] == getattr(db, "info", {}).get("floor", "HOSE")
        ],
        "PRICE_VNDIRECT",
    )
    y = single(
        [r for r in b if r["Ngay"] == t.strftime("%d/%m/%Y") and r["Symbol"] == s], "PRICE_CAFEF"
    )
    price = pair(
        *(x.get(k) for k in ("close", "low", "high")),
        *(y.get(k) for k in ("GiaDongCua", "GiaThapNhat", "GiaCaoNhat")),
    )
    n = field(x, "nmVolume")
    check(n > 0, "PRICE_SCALE")
    avg = field(x, "average")
    traded = field(x, "nmValue") / n
    tolerance = {"HOSE": 0.51, "HNX": 1.01, "UPCOM": 50.01}[x["floor"]]
    scale = 1 if x["close"] == 1000 * y["GiaDongCua"] else 1000
    check(avg > 0 and traded > 0, "PRICE_SCALE")
    if x["close"] != y["GiaDongCua"]:
        check(
            x["low"] * scale - tolerance <= traded <= x["high"] * scale + tolerance, "PRICE_SCALE"
        )
        if abs(traded - avg) <= tolerance:
            return price
    check(abs(traded - avg * 1000) <= tolerance, "PRICE_SCALE")
    return price


def market(db: Any, s: str, day: str | None = None) -> tuple[int, int, int]:
    today = getattr(db, "asof", D).isoformat()
    day = day or today

    price = raw(db, s, day)
    check(day == today, "AS_OF | No historical share snapshot")
    resolved = getattr(db, "resolved", None)
    shares = count(resolved, resolved) if resolved is not None else count(*share_pair(db, s))
    return price, shares, price * shares


def report(db: Any, s: str, section: str, y: int, q: int) -> Row:
    cutoff = getattr(db, "asof", D)
    group = "years" if q == 5 else "quarters"
    rows = db.files[s + "_" + section + ".json"]["data"][group]
    period_end = date(y, 12, 31) if q == 5 else date(y, q * 3, 30 if q in (2, 3) else 31)

    def allowed(r: Row) -> bool:
        if (r.get("ticker"), r.get("yearReport"), r.get("lengthReport")) != (s, y, q):
            return False
        pub = r.get("publicDate")
        if r.get("provider") == "CafeF" and r.get("availableFor") == str(cutoff):
            pub = r["availableFor"]
        update = r.get("updateDate")
        return (
            isinstance(pub, str)
            and bool(pub)
            and period_end <= date.fromisoformat(pub[:10]) <= cutoff
            and (not update or date.fromisoformat(update[:10]) <= cutoff)
        )

    return single(
        [r for r in rows if allowed(r)],
        ("ANNUAL" if q == 5 else "QUARTER") + f"_MISSING_OR_DUPLICATE {s} {section} {y}",
    )


def annual(db: Any, s: str, section: str, y: int) -> Row:
    return report(db, s, section, y, 5)


def quarters(db: Any, s: str, y: int, n: int, key: str) -> Never:
    """Diagnostic only. A sum can never be requested as an annual input."""
    check(key in ("cfa18", "cfa19", "isa8") and n in (3, 4), "UNSUPPORTED_PERIOD")
    section = "IS" if key == "isa8" else "CF"
    if n == 4:
        published = field(annual(db, s, section, y), key)
    else:
        check((s, y, key) == ("DGW", D.year, "cfa19"), "NO_CUMULATIVE_REFERENCE")

        published = -1958650728
    delta = sum(field(report(db, s, section, y, q), key) for q in range(1, n + 1)) - published
    check(delta == 0, f"QUARTER_GAP {s} {y} {key} {delta:+.0f}")
    raise Block("ANNUAL_ONLY | Tổng quý chỉ dùng để đối chiếu")
