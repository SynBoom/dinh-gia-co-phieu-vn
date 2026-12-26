"""Stable V1 API and dispatch. Each registry entry owns its valuation model."""

from collections.abc import Sequence
from typing import Any

from engines.dcf import FY_END as FY_END
from engines.dcf import RED as RED
from engines.dcf import cash_dcf as cash_dcf
from engines.dcf import core as core
from engines.dcf import dcf as dcf
from engines.dcf import implied as implied
from engines.dcf import implied_cash as implied_cash
from engines.dcf import stale as stale
from engines.dcf import validate as validate
from engines.financials import BOOKS as BOOKS
from engines.financials import FALLBACK as FALLBACK
from engines.financials import FLOWS as FLOWS
from engines.financials import four_flows as four_flows
from engines.financials import inputs as inputs
from engines.financials import route as route
from engines.financials import select_basis as select_basis
from engines.models import CASES as CASES
from engines.models import PARAMS as PARAMS
from engines.models import TAX as TAX
from engines.models import YEARS as YEARS
from engines.models import Assumptions as Assumptions
from engines.models import Case as Case
from engines.registry import ENGINES
from normalizer import check
from sector_policy import guard_v1


def value(
    db: Any,
    s: str,
    cases: Sequence[Case] = CASES,
    params: Assumptions | None = None,
    margin_delta: float = 0.0,
) -> dict[str, Any]:
    guard_v1(db, s)
    method = db.book if hasattr(db, "book") else route(s)
    check(method in ENGINES and getattr(db, "symbol", s) == s, "SKIP")
    return ENGINES[method](db, s, cases, params, margin_delta)
