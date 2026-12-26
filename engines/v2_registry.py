"""Offline common signature. Import each typed function for sector-specific options."""

from collections.abc import Callable, Mapping
from types import MappingProxyType

from engines.bank_ri import BankResult, bank
from engines.realestate_rnav import PropertyResult, property_value
from engines.v2_common import Snapshot

EngineV2 = Callable[[Snapshot, float, float], BankResult | PropertyResult]
OFFLINE_ENGINES: Mapping[str, EngineV2] = MappingProxyType(
    {"BANK": bank, "REAL_ESTATE": property_value}
)
