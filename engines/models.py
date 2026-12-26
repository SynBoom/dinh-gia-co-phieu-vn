from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

BOOKS = {"HPG": "FCFF", "VNM": "FCFF", "MWG": "FCFE", "PNJ": "FCFE", "DGW": "FCFE", "FRT": "FCFE"}
TAX = 0.20
YEARS = 5


@dataclass(frozen=True)
class Case:
    name: str
    growth: float
    wacc: float
    ke: float
    terminal_growth: float


CASES = (
    Case("Thận trọng", 0.03, 0.125, 0.145, 0.02),
    Case("Cơ sở", 0.07, 0.11, 0.13, 0.03),
    Case("Tích cực", 0.11, 0.095, 0.115, 0.035),
)


@dataclass(frozen=True)
class Assumptions:
    reinvest: float
    stable_return: float
    maintenance_da: float


PARAMS = {"FCFF": Assumptions(0.40, 0.12, 1.0), "FCFE": Assumptions(0.35, 0.15, 1.0)}


class Sector(Protocol):
    code: str

    def earnings(self, metrics: dict[str, Any], margin: float) -> float: ...
    def bridge(self, metrics: dict[str, Any]) -> float: ...
    def discount(self, case: Case) -> float: ...
    def warnings(self, metrics: dict[str, Any], base: Case, period: str) -> list[str]: ...


class Engine(Protocol):
    def __call__(
        self,
        db: Any,
        s: str,
        cases: Sequence[Case],
        params: Assumptions | None,
        margin_delta: float,
    ) -> dict[str, Any]: ...
