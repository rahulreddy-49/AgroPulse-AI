"""
Canonical agricultural unit, price-unit, and currency conversion service for Farm Economics (P1.3).

Strict integrity rules:
- Only dimensionally valid, universal SI/agricultural conversions are supported:
  - Area: acre, hectare
  - Mass: kg, quintal (100 kg), tonne / metric_tonne (1000 kg)
  - Price-per-mass: INR/quintal, INR/kg, INR/tonne (plus matching currency variants)
- Rejects traditional/regional units with non-universal local definitions (e.g. bigha, katha, guntha)
  rather than guessing conversion factors.
- Never invents currency exchange rates; currency mismatches fail explicitly unless the caller
  supplies a user-declared exchange rate (`fx_rate_to_inr` with source metadata).
"""

from __future__ import annotations

import math
from typing import Dict, Optional, Tuple


# Exact international acre (4046.8564224 m^2) and hectare (10000 m^2)
HECTARE_TO_ACRE = 10000.0 / 4046.8564224  # 2.471053814671653...

AREA_TO_ACRES: Dict[str, float] = {
    "acre": 1.0,
    "acres": 1.0,
    "ac": 1.0,
    "hectare": HECTARE_TO_ACRE,
    "hectares": HECTARE_TO_ACRE,
    "ha": HECTARE_TO_ACRE,
}

MASS_TO_QUINTALS: Dict[str, float] = {
    "quintal": 1.0,
    "quintals": 1.0,
    "qtl": 1.0,
    "kg": 0.01,
    "kilogram": 0.01,
    "kilograms": 0.01,
    "tonne": 10.0,
    "tonnes": 10.0,
    "metric_tonne": 10.0,
    "metric_tonnes": 10.0,
    "mt": 10.0,
    "ton": 10.0,
}

SUPPORTED_CURRENCIES = {"INR", "USD", "EUR"}

UNSUPPORTED_TRADITIONAL_AREA_UNITS = {
    "bigha",
    "katha",
    "kattha",
    "biswa",
    "guntha",
    "gunta",
    "kanal",
    "marla",
    "cent",
    "killa",
}


class UnitConversionError(ValueError):
    """Raised when unit dimensions are incompatible, unsupported, or currency mismatches occur."""


def _clean_token(raw: Optional[str]) -> str:
    return (raw or "").strip().lower().replace("-", "_").replace(" ", "")


def normalize_area_unit(unit: str) -> str:
    key = _clean_token(unit)
    if key in UNSUPPORTED_TRADITIONAL_AREA_UNITS:
        raise UnitConversionError(
            f"Regional traditional unit '{unit}' does not have a universal conversion factor; use 'acre' or 'hectare'."
        )
    if key not in AREA_TO_ACRES:
        raise UnitConversionError(f"Unsupported area unit '{unit}'. Supported area units: acre, hectare.")
    if key in {"hectare", "hectares", "ha"}:
        return "hectare"
    return "acre"


def convert_area_to_acres(value: float, unit: str) -> float:
    canonical = normalize_area_unit(unit)
    if not math.isfinite(value) or value <= 0:
        raise UnitConversionError("Area value must be finite and > 0.")
    return round(value * AREA_TO_ACRES[canonical], 6)


def convert_area(value: float, from_unit: str, to_unit: str) -> float:
    acres = convert_area_to_acres(value, from_unit)
    target = normalize_area_unit(to_unit)
    return round(acres / AREA_TO_ACRES[target], 6)


def normalize_mass_unit(unit: str) -> str:
    key = _clean_token(unit)
    if key not in MASS_TO_QUINTALS:
        raise UnitConversionError(
            f"Unsupported mass unit '{unit}'. Supported mass units: kg, quintal, metric_tonne."
        )
    if key in {"kg", "kilogram", "kilograms"}:
        return "kg"
    if key in {"tonne", "tonnes", "metric_tonne", "metric_tonnes", "mt", "ton"}:
        return "tonne"
    return "quintal"


def convert_mass_to_quintals(value: float, unit: str) -> float:
    canonical = normalize_mass_unit(unit)
    if not math.isfinite(value) or value < 0:
        raise UnitConversionError("Mass value must be finite and >= 0.")
    return round(value * MASS_TO_QUINTALS[canonical], 6)


def convert_mass(value: float, from_unit: str, to_unit: str) -> float:
    quintals = convert_mass_to_quintals(value, from_unit)
    target = normalize_mass_unit(to_unit)
    return round(quintals / MASS_TO_QUINTALS[target], 6)


def parse_yield_unit(unit: str) -> Tuple[str, str]:
    """
    Parse compound yield unit like 'quintal/acre', 'kg/hectare', 'tonne/acre'.
    Returns `(canonical_mass_unit, canonical_area_unit)`.
    """
    raw = (unit or "").strip()
    if "/" not in raw:
        raise UnitConversionError(
            f"Invalid yield unit '{unit}'. Expected '<mass>/<area>' such as 'quintal/acre' or 'kg/hectare'."
        )
    left, right = [part.strip() for part in raw.split("/", 1)]
    return normalize_mass_unit(left), normalize_area_unit(right)


def compute_harvest_quintals_from_yield(area: float, area_unit: str, expected_yield: float, yield_unit: str) -> float:
    """Compute gross harvested production in quintals after checking area and yield compatibility."""
    if not math.isfinite(expected_yield) or expected_yield < 0:
        raise UnitConversionError("Expected yield must be finite and >= 0.")
    area_acres = convert_area_to_acres(area, area_unit)
    yield_mass_unit, yield_area_unit = parse_yield_unit(yield_unit)
    area_in_yield_unit = area_acres / AREA_TO_ACRES[yield_area_unit]
    gross_in_yield_mass = area_in_yield_unit * expected_yield
    return convert_mass_to_quintals(gross_in_yield_mass, yield_mass_unit)


def normalize_currency(currency: str) -> str:
    code = (currency or "INR").strip().upper()
    if code not in SUPPORTED_CURRENCIES:
        raise UnitConversionError(f"Unsupported currency '{currency}'. Supported currencies: INR, USD, EUR.")
    return code


def parse_price_unit(price_unit: str, expected_currency: Optional[str] = None) -> Tuple[str, str]:
    """
    Parse price unit string like 'INR/quintal', 'Rs/kg', 'INR/tonne', 'USD/tonne'.
    Rejects missing mass denominator or mismatched currency.
    """
    raw = (price_unit or "").strip()
    if "/" not in raw:
        raise UnitConversionError(
            f"Invalid price unit '{price_unit}'. Expected '<CURRENCY>/<mass>' such as 'INR/quintal'."
        )
    curr_part, mass_part = [p.strip() for p in raw.split("/", 1)]
    curr_clean = curr_part.upper()
    if curr_clean in {"RS", "RS.", "₹"}:
        curr_clean = "INR"
    currency_code = normalize_currency(curr_clean)
    if expected_currency is not None:
        exp = normalize_currency(expected_currency)
        if currency_code != exp:
            raise UnitConversionError(
                f"Currency mismatch: scenario uses '{exp}', but price unit '{price_unit}' is in '{currency_code}'."
            )
    mass_unit = normalize_mass_unit(mass_part)
    return currency_code, mass_unit


def convert_price_to_per_quintal(price: float, price_unit: str, scenario_currency: str = "INR") -> float:
    """Convert finite >=0 price in a compatible currency/mass unit into `<scenario_currency>/quintal`."""
    if not math.isfinite(price) or price < 0:
        raise UnitConversionError("Selling price must be finite and >= 0.")
    _curr, mass_unit = parse_price_unit(price_unit, expected_currency=scenario_currency)
    quintals_per_unit = MASS_TO_QUINTALS[mass_unit]
    if quintals_per_unit <= 0:
        raise UnitConversionError(f"Unsupported mass denominator in price_unit '{price_unit}'.")
    return round(price / quintals_per_unit, 4)


def convert_amount_currency(
    amount: float,
    from_currency: str,
    to_currency: str,
    *,
    user_declared_rate: Optional[float] = None,
) -> float:
    """
    Preserve identical currencies; require explicit positive user-declared exchange rate for cross-currency.
    Never invents hardcoded exchange rates.
    """
    if not math.isfinite(amount):
        raise UnitConversionError("Monetary amount must be finite.")
    src = normalize_currency(from_currency)
    dst = normalize_currency(to_currency)
    if src == dst:
        return round(amount, 2)
    if user_declared_rate is None or not math.isfinite(user_declared_rate) or user_declared_rate <= 0:
        raise UnitConversionError(
            f"Currency mismatch ({src} vs {dst}). AgroPulse does not invent exchange rates; "
            "align currencies or enter an explicit conversion factor."
        )
    return round(amount * user_declared_rate, 2)
