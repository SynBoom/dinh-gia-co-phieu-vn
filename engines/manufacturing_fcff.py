from typing import Any

from engines.models import TAX, Case


class Manufacturing:
    code = "FCFF"

    def earnings(self, metrics: dict[str, Any], margin: float) -> float:
        base: float = metrics["NOPAT"]
        sales: float = metrics["sales"]
        base += margin * sales * (1 - TAX)
        return base

    def bridge(self, metrics: dict[str, Any]) -> float:
        adjustment: float = metrics["cash"] - metrics["debt"] - metrics["NCI"]
        return adjustment

    def discount(self, case: Case) -> float:
        return case.wacc

    def warnings(self, metrics: dict[str, Any], base: Case, period: str) -> list[str]:
        if metrics["ROIC"] < base.wacc:
            return [f"ROIC {period} dưới WACC cơ sở"]
        return []
