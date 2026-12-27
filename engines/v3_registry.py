from collections.abc import Callable, Mapping
from types import MappingProxyType

from engines.broker_ri import broker
from engines.holding import holding
from engines.insurance_ddm import insurer
from engines.v3_cash import construction, infrastructure, technology
from engines.v3_common import Case, Result
from normalizer import check
from v3_data import ROUTES

PLUGINS: Mapping[str, Callable[[Case], Result]] = MappingProxyType(
    {
        "HOLDING": holding,
        "BROKER": broker,
        "INSURER": insurer,
        "INFRA": infrastructure,
        "TECH": technology,
        "BUILD": construction,
    }
)


def evaluate(c: Case) -> Result:
    branch = ROUTES.get(c.db.symbol, c.db.branch)
    check(branch in PLUGINS, "UNCOVERED")
    return PLUGINS[branch](c)
