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


def dividend_value(income: float, shares: int, payout: float, ke: float, g: float) -> float | None:
    from normalizer import check, num

    check(0 <= payout <= 1 and 0 <= g < ke and shares > 0, "DDM_DOMAIN")
    if income <= 0 or not payout:
        return None
    return num(income * payout * (1 + g) / (ke - g) / shares, "DDM")
