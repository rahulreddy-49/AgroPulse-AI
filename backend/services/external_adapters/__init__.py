"""Verified external agricultural and climate data adapters (Phase 3D.2 & 3D.2.1 hardening)."""

from .ec_cereal_adapter import (
    EC_CEREAL_ENDPOINT,
    EC_CEREAL_SOURCE_ID,
    EC_CEREAL_SOURCE_NAME,
    EcAgriFoodCerealAdapter,
)
from .nasa_power_adapter import (
    APPROVED_NASA_PARAMETERS,
    DEFAULT_AUTO_MARKETS,
    MAX_AUTO_MARKETS,
    MAX_DATE_RANGE_DAYS,
    MAX_EXPLICIT_MARKETS,
    NASA_POWER_ENDPOINT,
    NASA_POWER_SOURCE_ID,
    NASA_POWER_SOURCE_NAME,
    NasaPowerClimateAdapter,
)
from .world_bank_pink_sheet_adapter import (
    WB_PINK_SHEET_DEFAULT_URL,
    WB_PINK_SHEET_SOURCE_ID,
    WB_PINK_SHEET_SOURCE_NAME,
    WorldBankPinkSheetAdapter,
)

__all__ = [
    "EC_CEREAL_ENDPOINT",
    "EC_CEREAL_SOURCE_ID",
    "EC_CEREAL_SOURCE_NAME",
    "EcAgriFoodCerealAdapter",
    "APPROVED_NASA_PARAMETERS",
    "DEFAULT_AUTO_MARKETS",
    "MAX_AUTO_MARKETS",
    "MAX_DATE_RANGE_DAYS",
    "MAX_EXPLICIT_MARKETS",
    "NASA_POWER_ENDPOINT",
    "NASA_POWER_SOURCE_ID",
    "NASA_POWER_SOURCE_NAME",
    "NasaPowerClimateAdapter",
    "WB_PINK_SHEET_DEFAULT_URL",
    "WB_PINK_SHEET_SOURCE_ID",
    "WB_PINK_SHEET_SOURCE_NAME",
    "WorldBankPinkSheetAdapter",
]
