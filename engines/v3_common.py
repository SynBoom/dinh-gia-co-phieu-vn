from dataclasses import dataclass
from datetime import date

from cafef_v3 import Decision, count
from normalizer import check, field, num
from v3_data import ROUTES, Reports, fiscal


@dataclass(frozen=True)
class Plan:
    ke: float
    terminal: float
    wacc: float | None = None
    growth: float | None = None
    tax: float | None = None
    next_dividend: float | None = None
    receivable_limit: float = 0.30
    conversion_floor: float = 0.8
    margin_delta: float = 0.0
    sotp_billion: float = 0.0
    pb_history: tuple[float, ...] = ()


@dataclass(frozen=True)
class Result:
    symbol: str
    period: str
    method: str
    values: dict[str, float]
    per_share: dict[str, float] | None
    metrics: dict[str, float]
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class Case:
    db: Reports
    end: date
    decision: Decision
    plan: Plan

    def validate(self, branch: str) -> None:
        p = self.plan
        check(ROUTES.get(self.db.symbol, self.db.branch) == branch, "WRONG_PLUGIN")
        check(
            self.db.symbol == self.decision.symbol and self.db.day == self.decision.day, "IDENTITY"
        )
        check(self.end <= self.db.day, "FUTURE")
        fiscal(self.end, self.db.close)
        check(0 <= num(p.terminal, "gT") < num(p.ke, "Ke"), "KE_LIMIT")
        check(self.db.symbol != "CTD" or self.db.close == 6, "CTD_YEAR")

    def bs(self, key: str, prior: int = 0) -> float:
        return field(
            self.db.get(
                "BS", self.end.year - prior, 5 if self.db.annual_basis else self.end.month // 3
            ),
            key,
        )

    def parent(self, prior: int = 0) -> float:
        total, nci = self.bs("bsa78", prior), self.bs("bsa210", prior)
        check(total > nci >= 0, "EQUITY")
        return total - nci

    def flow(self, key: str, flags: set[str]) -> float:
        return self.db.flow("CF" if key.startswith("cf") else "IS", key, self.end, flags)

    def finish(
        self, method: str, values: dict[str, float], metrics: dict[str, float], flags: set[str]
    ) -> Result:
        check(method in values, "METHOD")
        for key, value in (values | metrics).items():
            num(value, key)
        d = self.decision
        if d.status != "MATCH":
            flags.add(d.status)
        per = None
        if d.shares is not None:
            check(
                (d.status == "MANUAL" and len(d.sources) == 1 and bool(d.sources[0].strip()))
                or len(set(d.sources)) >= 2
                and d.status in ("MATCH", "WITHIN_TOLERANCE_CHECK_DATE", "ISSUER_CONFIRMED"),
                "SHARE_EVIDENCE",
            )
            per = {k: v / count(d.shares) for k, v in values.items()}
        return Result(
            self.db.symbol,
            "TTM " + fiscal(self.end, self.db.close),
            method,
            values,
            per,
            metrics,
            tuple(sorted(flags)),
        )


def sustainable(payout: float, history: dict[int, float], fy: int) -> bool:
    from statistics import median

    values = [v for y, v in history.items() if fy - 4 <= y <= fy]
    return (
        20 <= payout <= 100
        and sum(20 <= v <= 100 for v in values) >= 3
        and 20 <= median(values) <= 100
    )


def ddm(p: Plan) -> float:
    d = num(p.next_dividend, "D1_PARENT_VND")
    check(d > 0 and 0 <= p.terminal < p.ke, "DDM_DOMAIN")
    return d / (p.ke - p.terminal)
