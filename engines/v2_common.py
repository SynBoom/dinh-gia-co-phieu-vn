"""Pure P2 input contracts. VND, decimal rates and calendar quarters."""

from dataclasses import dataclass
from datetime import date

from normalizer import check, count, num
from sector_policy import eligible_revision, reserved

VCB_REVISED = "VCB-FY2025-KTNN"
ORIGINAL = date(2026, 3, 27)
DISCLOSURE = date(2026, 10, 30)


@dataclass(frozen=True)
class Equity:
    total: float
    nci: float

    @property
    def parent(self) -> float:
        value = num(self.total, "bsa78") - num(self.nci, "bsa210")
        check(value > 0, "NONPOSITIVE_PARENT_BOOK")
        return num(value, "parent")


@dataclass(frozen=True)
class Annual:
    symbol: str
    year: int
    published: date
    version: str
    income: float
    opening: Equity
    closing: Equity


@dataclass(frozen=True)
class Quarter:
    symbol: str
    year: int
    quarter: int
    published: date
    version: str | None
    income: float
    closing: Equity


@dataclass(frozen=True)
class Confirmation:
    symbol: str
    day: date
    number: int
    source: str
    confirmed_on: str = ""


@dataclass(frozen=True)
class Shares:
    vndirect: float
    vietstock: float
    reported: date

    def resolve(self, symbol: str, day: date, proof: Confirmation | None) -> int | None:
        check(self.reported <= day, "FUTURE_SHARES")
        a = count(self.vndirect, self.vndirect)
        b = count(self.vietstock, self.vietstock)
        if abs(a - b) * 1000 <= a:
            check(proof is None, "UNNEEDED_OVERRIDE")
            return a
        if proof is None:
            return None
        check(
            proof.symbol == symbol and proof.day == day and proof.source.strip(),
            "INVALID_CONFIRMATION",
        )
        return count(proof.number, proof.number)


@dataclass(frozen=True)
class Metrics:
    assets: float
    inventory: float
    advances: float
    short_debt: float
    long_debt: float
    cfo: float


@dataclass(frozen=True)
class Trailing:
    symbol: str
    version: str
    end: date
    income: float
    opening: Equity
    closing: Equity
    metrics: Metrics | None
    notes: tuple[str, ...]

    @property
    def label(self) -> str:
        return f"TTM Q{self.end.month // 3}/{self.end.year}"


@dataclass(frozen=True)
class Snapshot:
    symbol: str
    day: date
    annual: Annual
    shares: Shares
    icb: str = ""
    quarters: tuple[Quarter, ...] = ()
    latest: tuple[int, int] | None = None
    metrics: Metrics | None = None

    trailing: Trailing | None = None

    def validate(self, sector: str) -> None:
        a = self.annual
        if self.trailing:
            t = self.trailing
            check(
                t.symbol == self.symbol
                and t.version == a.version
                and date(a.year, 12, 31) <= t.end <= self.day
                and t.end.month in (3, 6, 9, 12),
                "TTM_VERSION",
            )
        check(
            reserved(self.symbol, self.icb) == sector and a.symbol == self.symbol,
            "SECTOR_OR_SYMBOL",
        )
        check(
            a.version.strip() and date(a.year, 12, 31) <= a.published <= self.day, "FY_PUBLICATION"
        )
        if self.symbol == "VCB" and a.year == ORIGINAL.year - 1:
            revised = eligible_revision(DISCLOSURE.isoformat(), self.day.isoformat())

            expected = (35211411, 224587750) if revised else (35177663, 224558726)
            check(
                (a.income, a.closing.total, a.closing.nci)
                == (expected[0] * 10**6, expected[1] * 10**6, 71521 * 10**6),
                "VCB_VERSION_VALUES",
            )
            if revised:
                check(
                    a.version == VCB_REVISED and a.published == DISCLOSURE, "VCB_REVISION_REQUIRED"
                )
            else:
                check(
                    a.version == "VCB-FY2025-original"
                    and a.published == ORIGINAL
                    and self.day > ORIGINAL,
                    "VCB_LOOKAHEAD",
                )


def returns(
    income: float,
    opening: Equity,
    closing: Equity,
    ke: float,
    g: float,
    target_roe: float | None = None,
) -> tuple[float, float]:
    roe = num(income, "isa22") / ((opening.parent + closing.parent) / 2)
    if target_roe is not None:
        roe = num(target_roe, "ROE")
    check(0 <= num(g, "growth") < min(num(ke, "Ke"), num(roe, "ROE")), "GROWTH_DOMAIN")
    return roe, num((roe - g) / (ke - g), "P/B")


def warnings(day: date, end: date, n: int | None, reason: str = "") -> str:
    month = (end.month + 5) % 12 + 1
    year = end.year + int(end.month > 6)
    limit = date(year, month, min(end.day, 30 if month in (6, 9) else 31))
    return " | ".join(
        x
        for x in (
            reason,
            "MANUAL_SHARES" if n is None else "",
            "Độ trễ BCTC > 6 tháng so với ngày giá" if day > limit else "",
        )
        if x
    )


def unit(value: float, n: int | None) -> float | None:
    return None if n is None else num(value / n, "per_share")
