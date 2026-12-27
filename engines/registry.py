from functools import partial

from engines.dcf import discounted_value
from engines.manufacturing_fcff import Manufacturing
from engines.models import Engine
from engines.retail_fcfe import Retail
from engines.v2_registry import OFFLINE_ENGINES
from engines.v3_registry import PLUGINS

ENGINES: dict[str, Engine] = {
    "FCFF": partial(discounted_value, Manufacturing()),
    "FCFE": partial(discounted_value, Retail()),
}

SUPPORTED = frozenset(ENGINES) | frozenset(OFFLINE_ENGINES) | frozenset(PLUGINS)
