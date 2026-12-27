import hashlib
import html
import json
import re
from calendar import monthrange
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from cafef_v3 import Decision, IssuerProof, Overview, count, decide, read
from normalizer import Block, check, field

FROZEN = Path(__file__).parent / "fixtures" / "v3" / "P0_V3_20261226_171831.zip"
SAMPLE_DAY = date.fromisoformat(FROZEN.stem.split("_")[2])
HASH = "d5d651eba013c5d4729037bce469528edc01ef8983b2760004856a9071f66a7f"
ROUTES = {
    s: kind
    for kind, tickers in {
        "BROKER": "SSI VND HCM",
        "INSURER": "BVH BMI MIG",
        "INFRA": "REE GAS GMD",
        "TECH": "FPT",
        "BUILD": "CTD",
    }.items()
    for s in tickers.split()
}


def replay() -> dict[str, bytes]:
    check(hashlib.sha256(FROZEN.read_bytes()).hexdigest() == HASH, "FREEZE")
    with ZipFile(FROZEN) as z:
        result = {}
        for prefix in ("", "repeat/"):
            for entry in json.loads(z.read(prefix + "manifest.json")):
                name = prefix + entry["file"]
                raw = z.read(name)
                check(
                    entry["status"] == 200 and hashlib.sha256(raw).hexdigest() == entry["sha256"],
                    "MANIFEST",
                )
                result[name] = raw
    check(len(result) == 90, "COUNT")
    return result


def votes(
    raw: dict[str, bytes], s: str, day: date, proof: IssuerProof | None = None
) -> tuple[Decision, Overview]:
    check(day == SAMPLE_DAY, "SNAPSHOT_DATE")
    cafe = read(s, day, lambda url: raw[s + "_" + url.split("/")[-1].split(".")[0] + ".json"])
    errors = list(cafe.errors)
    quotes: dict[str, tuple[str, date, int]] = {}
    try:
        rows = json.loads(raw[s + "_vnd.json"])["data"]
        valid = [
            r
            for r in rows
            if r["code"] == s
            and r["ratioCode"] == "OUTSTANDING_SHARES"
            and date.fromisoformat(r["reportDate"]) <= day
        ]
        latest = max(r["reportDate"] for r in valid)
        (row,) = [r for r in valid if r["reportDate"] == latest]
        quotes["VNDIRECT"] = (s, date.fromisoformat(latest), count(row["value"]))
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        errors.append("VNDIRECT:" + type(exc).__name__)
    try:
        page = html.unescape(raw[s + "_vs.html"].decode("utf-8-sig"))
        check("<title>" + s + ":" in page, "SYMBOL")
        (value,) = re.findall(r"Khối lượng lưu hành.{1,350}?([\d,]{8,})", page, re.S)
        quotes["Vietstock"] = (s, day, count(int(value.replace(",", ""))))
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        errors.append("Vietstock:" + type(exc).__name__)
    cafe = replace(cafe, errors=tuple(errors))
    return decide(s, day, quotes, cafe, proof), cafe


def fiscal(end: date, close: int) -> str:
    check(
        close in (3, 6, 9, 12)
        and end.month % 3 == 0
        and end.day == monthrange(end.year, end.month)[1],
        "FISCAL",
    )
    return f"Q{(end.month - close - 1) % 12 // 3 + 1} FY{end.year + int(end.month > close)}"


@dataclass(frozen=True)
class Reports:
    symbol: str
    day: date
    rows: dict[str, dict[str, list[dict[str, Any]]]]
    close: int = 12
    branch: str = ""
    annual_basis: bool = False
    icb: str = ""
    latest_fy: int | None = None

    def get(self, k: str, y: int, q: int = 5) -> dict[str, Any]:
        check(q != 5 or self.close == 12, "NON_CALENDAR_YEAR")
        return self._calendar(k, y, q)

    def _calendar(self, k: str, y: int, q: int = 5) -> dict[str, Any]:
        check(q in range(1, 6), "PERIOD")
        m = min(q, 4) * 3
        end = date(y, m, monthrange(y, m)[1])
        group = "years" if q == 5 else "quarters"
        matches = [
            r
            for r in self.rows[k][group]
            if (r["ticker"], r["yearReport"], r["lengthReport"]) == (self.symbol, y, q)
        ]
        check(len(matches) == 1, "MISSING_OR_DUPLICATE")
        row = matches[0]
        pub = row.get("publicDate")
        if row.get("provider") == "CafeF" and row.get("availableFor") == str(self.day):
            pub = row["availableFor"]
        update = row.get("updateDate")
        check(
            pub
            and end <= date.fromisoformat(pub[:10]) <= self.day
            and (not update or date.fromisoformat(update[:10]) <= self.day),
            "PUBLICATION",
        )
        if q != 5 and k != "BS":
            check(
                not any(row.get(flag) for flag in ("isCumulative", "isYTD", "cumulative")),
                "UNVERIFIED_DISCRETE_QUARTERS",
            )
        return row

    def has_year(self, k: str, y: int) -> bool:
        return any(
            a.get("ticker") == self.symbol
            and a["yearReport"] == y
            and a.get("lengthReport") == 5
            and str(date(y, 12, 31))
            <= (a.get("publicDate") or a.get("availableFor") or "")[:10]
            <= str(self.day)
            and (not a.get("updateDate") or a["updateDate"][:10] <= str(self.day))
            for a in self.rows[k]["years"]
        )

    def scope_break(self, end: date) -> bool:
        if self.annual_basis or self.close != 12 or end.month != 9:
            return False

        def split(section: str, key: str) -> tuple[float, float]:
            last = end.year - 1

            def nine(year: int) -> float:
                return sum(field(self.get(section, year, q), key) for q in (1, 2, 3))

            return field(self.get(section, last), key) - nine(last), nine(end.year)

        try:
            q_sales, sales = split("IS", "isa3")
            q_cash, cash = split("CF", "cfa18")
            return (
                min(sales, q_sales) > 0
                and abs(sales / (3 * q_sales) - 1) >= 0.30
                and abs(q_cash / q_sales - cash / sales) >= 0.15
            )
        except (ValueError, KeyError, TypeError, ArithmeticError):
            return False

    def flow(self, k: str, key: str, end: date, flags: set[str]) -> float:
        check(k in ("IS", "CF"), "FLOW_ONLY")
        fiscal(end, self.close)
        q = end.month // 3
        y = end.year
        if self.close != 12:
            flags.add("NON_CALENDAR_TTM")
            annual_check = field(self._calendar(k, y - 1), key)
            total_check = sum(field(self.get(k, y - 1, i), key) for i in range(1, 5))
            check(
                total_check == annual_check
                or abs(total_check - annual_check) < 0.01 * abs(annual_check),
                "UNVERIFIED_DISCRETE_QUARTERS",
            )
            return sum(field(self.get(k, y - int(i > q), i), key) for i in range(1, 5))
        fy = y - int(q < 4)
        if not self.annual_basis and not self.has_year(k, fy):
            flags.add("Chờ BCTC năm · dùng bốn quý rời đã công bố")
            return sum(field(self.get(k, y - int(i > q), i), key) for i in range(1, 5))
        annual = field(self.get(k, fy), key)
        if q == 4:
            return annual
        try:
            total = sum(field(self.get(k, fy, i), key) for i in range(1, 5))
            if abs(total - annual) >= abs(annual) * 0.01 and total != annual:
                flags.add("FY_GAP_" + key)
        except Block:
            flags.add("INCOMPLETE_CHECK_" + key)
        return annual + sum(
            field(self.get(k, y, i), key) - field(self.get(k, fy, i), key) for i in range(1, q + 1)
        )


def reports(raw: dict[str, bytes], s: str, day: date) -> Reports:
    return Reports(
        s,
        day,
        {k: json.loads(raw[s + "_" + k + ".json"])["data"] for k in ("IS", "BS", "CF")},
        6 if s == "CTD" else 12,
    )
