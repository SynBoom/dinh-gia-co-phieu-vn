from typing import Any

from engines.models import Case


class Retail:
    code = "FCFE"

    def earnings(self, metrics: dict[str, Any], margin: float) -> float:
        base: float = metrics["parent_NI"]
        sales: float = metrics["sales"]
        base += margin * sales * 1
        return base

    def bridge(self, metrics: dict[str, Any]) -> float:
        return 0

    def discount(self, case: Case) -> float:
        return case.ke

    def warnings(self, metrics: dict[str, Any], base: Case, period: str) -> list[str]:
        return []
