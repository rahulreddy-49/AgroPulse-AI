"""
P1.3 Real Farm Economics & Profit Intelligence Service.

Deterministic, transparent cost-of-cultivation, yield/revenue, selling-cost,
break-even, sensitivity, side-by-side scenario comparison, cross-mandi preview,
and authenticated user scenario persistence (`agropulse_app.db`).

Design rules:
- Never invents agricultural costs, yields, transport costs, or profit guarantees.
- Clearly classifies every input & output by provenance (`USER_INPUT`,
  `PLATFORM_OBSERVATION`, `PLATFORM_FORECAST`, `EXTERNAL_REFERENCE`, `ASSUMPTION`).
- Distinguishes cash expenses vs non-cash/allocated costs and reports Net Return
  strictly before financing and taxes.
- Handles incomplete quantities or cost bases explicitly without zero-substitution
  for missing prices or yields.
"""

from __future__ import annotations

import copy
from datetime import datetime, timezone
import html
import json
import math
import re
from typing import Any, Dict, List, Optional, Tuple
import uuid

from pydantic import BaseModel, Field, field_validator, model_validator

from services.app_db import AppDatabase
from services.economics_units import (
    UnitConversionError,
    convert_amount_currency,
    convert_area_to_acres,
    convert_mass_to_quintals,
    convert_price_to_per_quintal,
    compute_harvest_quintals_from_yield,
    normalize_area_unit,
    normalize_currency,
    normalize_mass_unit,
)


CULTIVATION_COST_CATEGORIES: Tuple[str, ...] = (
    "land_preparation",
    "seeds",
    "nursery_transplantation",
    "fertilizers",
    "pesticides_protection",
    "irrigation_water",
    "electricity_fuel",
    "labour",
    "machinery_rental",
    "harvesting",
    "packaging",
    "other",
)

SELLING_EXPENSE_CATEGORIES: Tuple[str, ...] = (
    "transportation",
    "loading",
    "unloading",
    "market_commission",
    "handling",
    "packaging",
    "storage",
    "weighing_other",
    "other",
)

SOURCE_CLASSIFICATIONS: Tuple[str, ...] = (
    "USER_INPUT",
    "PLATFORM_OBSERVATION",
    "PLATFORM_FORECAST",
    "EXTERNAL_REFERENCE",
    "ASSUMPTION",
)

EXPENSE_TYPES: Tuple[str, ...] = ("cash", "non_cash")


_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _sanitize_text(val: Optional[str], max_len: int = 200) -> str:
    cleaned = _CONTROL_CHAR_RE.sub("", str(val or "").strip())
    return cleaned[:max_len]


def _safe_plain_text(val: Optional[str], max_len: int = 200) -> str:
    # Escape HTML-significant characters when echoing descriptions to keep API safe
    return html.escape(_sanitize_text(val, max_len=max_len), quote=True)


class CostLineItem(BaseModel):
    category: str = Field(..., min_length=1, max_length=64)
    description: str = Field("", max_length=200)
    quantity: Optional[float] = Field(None, ge=0, le=1_000_000)
    quantity_unit: Optional[str] = Field(None, max_length=40)
    unit_cost: Optional[float] = Field(None, ge=0, le=100_000_000)
    total_cost: float = Field(..., ge=0, le=1_000_000_000)
    currency: str = Field("INR", min_length=3, max_length=8)
    expense_type: str = Field("cash")
    source_classification: str = Field("USER_INPUT")
    applicable: bool = Field(True)

    @field_validator("description")
    @classmethod
    def sanitize_desc(cls, v: str) -> str:
        return _safe_plain_text(v, max_len=200)

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, v: str) -> str:
        return normalize_currency(v)

    @field_validator("expense_type")
    @classmethod
    def validate_expense_type(cls, v: str) -> str:
        cleaned = str(v or "cash").strip().lower()
        if cleaned not in EXPENSE_TYPES:
            raise ValueError(f"expense_type must be one of {list(EXPENSE_TYPES)}")
        return cleaned

    @field_validator("source_classification")
    @classmethod
    def validate_source_cls(cls, v: str) -> str:
        cleaned = str(v or "USER_INPUT").strip().upper()
        if cleaned not in SOURCE_CLASSIFICATIONS:
            raise ValueError(f"source_classification must be one of {list(SOURCE_CLASSIFICATIONS)}")
        return cleaned

    @model_validator(mode="after")
    def verify_finite_numbers(self) -> "CostLineItem":
        if not math.isfinite(self.total_cost):
            raise ValueError("total_cost must be finite.")
        if self.quantity is not None and not math.isfinite(self.quantity):
            raise ValueError("quantity must be finite.")
        if self.unit_cost is not None and not math.isfinite(self.unit_cost):
            raise ValueError("unit_cost must be finite.")
        return self


class FarmDetailsInput(BaseModel):
    country: str = Field("India", min_length=1, max_length=80)
    state: str = Field("", max_length=80)
    district: str = Field("", max_length=80)
    village: str = Field("", max_length=80)
    farm_area: float = Field(..., gt=0, le=100_000)
    area_unit: str = Field("acre", min_length=1, max_length=32)
    crop_id: str = Field(..., min_length=1, max_length=80)
    crop_name: Optional[str] = Field(None, max_length=80)
    variety: Optional[str] = Field(None, max_length=80)
    cultivation_season: str = Field("Kharif", min_length=1, max_length=40)
    cultivation_method: Optional[str] = Field(None, max_length=80)

    @field_validator("country", "state", "district", "village", "crop_id", "cultivation_season")
    @classmethod
    def sanitize_str_fields(cls, v: str) -> str:
        return _safe_plain_text(v, max_len=80)

    @field_validator("crop_name", "variety", "cultivation_method")
    @classmethod
    def sanitize_opt_fields(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = _safe_plain_text(v, max_len=80)
        return cleaned or None

    @field_validator("area_unit")
    @classmethod
    def validate_area_unit(cls, v: str) -> str:
        return normalize_area_unit(v)


class YieldProductionInput(BaseModel):
    expected_yield: Optional[float] = Field(None, ge=0, le=1_000_000)
    yield_unit: str = Field("quintal/acre", min_length=3, max_length=40)
    harvested_quantity: Optional[float] = Field(None, ge=0, le=10_000_000)
    quantity_unit: str = Field("quintal", min_length=1, max_length=32)
    loss_percentage: float = Field(0.0, ge=0, le=100)
    is_actual_harvest: bool = Field(False)

    @field_validator("quantity_unit")
    @classmethod
    def validate_qty_unit(cls, v: str) -> str:
        return normalize_mass_unit(v)

    @model_validator(mode="after")
    def validate_numbers(self) -> "YieldProductionInput":
        if self.expected_yield is not None and not math.isfinite(self.expected_yield):
            raise ValueError("expected_yield must be finite.")
        if self.harvested_quantity is not None and not math.isfinite(self.harvested_quantity):
            raise ValueError("harvested_quantity must be finite.")
        return self


class RevenueAssumptionInput(BaseModel):
    expected_selling_price: Optional[float] = Field(None, ge=0, le=10_000_000)
    price_unit: str = Field("INR/quintal", min_length=3, max_length=40)
    currency: str = Field("INR", min_length=3, max_length=8)
    selected_market_id: Optional[str] = Field(None, max_length=120)
    selected_market_name: Optional[str] = Field(None, max_length=120)
    source_observation_date: Optional[str] = Field(None, max_length=32)
    price_source_classification: str = Field("USER_INPUT")
    quantity_expected_to_sell: Optional[float] = Field(None, ge=0, le=10_000_000)
    sell_quantity_unit: str = Field("quintal", min_length=1, max_length=32)

    @field_validator("currency")
    @classmethod
    def validate_curr(cls, v: str) -> str:
        return normalize_currency(v)

    @field_validator("sell_quantity_unit")
    @classmethod
    def validate_sell_unit(cls, v: str) -> str:
        return normalize_mass_unit(v)

    @field_validator("price_source_classification")
    @classmethod
    def validate_price_src(cls, v: str) -> str:
        cleaned = str(v or "USER_INPUT").strip().upper()
        if cleaned not in SOURCE_CLASSIFICATIONS:
            raise ValueError(f"price_source_classification must be one of {list(SOURCE_CLASSIFICATIONS)}")
        return cleaned

    @field_validator("selected_market_id", "selected_market_name", "source_observation_date")
    @classmethod
    def sanitize_meta_fields(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = _safe_plain_text(v, max_len=120)
        return cleaned or None


class SensitivityAssumptionsInput(BaseModel):
    price_delta_pct: List[float] = Field(default_factory=lambda: [-20.0, -10.0, 0.0, 10.0, 20.0])
    yield_delta_pct: List[float] = Field(default_factory=lambda: [-20.0, -10.0, 0.0, 10.0, 20.0])
    transport_delta_pct: List[float] = Field(default_factory=lambda: [-25.0, 0.0, 25.0, 50.0])
    cultivation_delta_pct: List[float] = Field(default_factory=lambda: [-15.0, 0.0, 15.0])

    @field_validator("price_delta_pct", "yield_delta_pct", "transport_delta_pct", "cultivation_delta_pct")
    @classmethod
    def bound_deltas(cls, vals: List[float]) -> List[float]:
        if len(vals) > 9:
            raise ValueError("Sensitivity vector cannot exceed 9 points.")
        cleaned: List[float] = []
        for x in vals:
            fx = float(x)
            if not math.isfinite(fx) or fx < -95.0 or fx > 300.0:
                raise ValueError("Sensitivity percentages must stay within -95% to +300%.")
            cleaned.append(round(fx, 2))
        return cleaned


class FarmEconomicsScenarioInput(BaseModel):
    title: str = Field("Farm Profit Scenario", min_length=1, max_length=120)
    notes: str = Field("", max_length=500)
    currency: str = Field("INR", min_length=3, max_length=8)
    farm_details: FarmDetailsInput
    cultivation_costs: List[CostLineItem] = Field(default_factory=list, max_length=40)
    yield_production: YieldProductionInput
    selling_expenses: List[CostLineItem] = Field(default_factory=list, max_length=40)
    revenue_assumptions: RevenueAssumptionInput
    sensitivity: Optional[SensitivityAssumptionsInput] = None
    include_non_cash_in_total_cost: bool = Field(True)

    @field_validator("title")
    @classmethod
    def sanitize_title(cls, v: str) -> str:
        cleaned = _safe_plain_text(v, max_len=120)
        if not cleaned:
            raise ValueError("Scenario title cannot be blank.")
        return cleaned

    @field_validator("notes")
    @classmethod
    def sanitize_notes(cls, v: str) -> str:
        return _safe_plain_text(v, max_len=500)

    @field_validator("currency")
    @classmethod
    def validate_scenario_currency(cls, v: str) -> str:
        return normalize_currency(v)


def _aggregate_cost_items(
    items: List[CostLineItem],
    scenario_currency: str,
    allowed_categories: Tuple[str, ...],
) -> Dict[str, Any]:
    cash_total = 0.0
    non_cash_total = 0.0
    by_category: Dict[str, float] = {}
    sources_used = set()
    applicable_count = 0

    for item in items:
        if not item.applicable:
            continue
        if item.category not in allowed_categories:
            raise UnitConversionError(
                f"Unsupported expense category '{item.category}'. Allowed categories: {list(allowed_categories)}"
            )
        amt = convert_amount_currency(item.total_cost, item.currency, scenario_currency)
        applicable_count += 1
        sources_used.add(item.source_classification)
        by_category[item.category] = round(by_category.get(item.category, 0.0) + amt, 2)
        if item.expense_type == "non_cash":
            non_cash_total += amt
        else:
            cash_total += amt

    return {
        "cash_total": round(cash_total, 2),
        "non_cash_total": round(non_cash_total, 2),
        "total": round(cash_total + non_cash_total, 2),
        "applicable_count": applicable_count,
        "by_category": by_category,
        "source_classifications": sorted(sources_used),
    }


def _compute_production_and_sale_quantities(scenario: FarmEconomicsScenarioInput) -> Dict[str, Any]:
    area_acres = convert_area_to_acres(scenario.farm_details.farm_area, scenario.farm_details.area_unit)
    yp = scenario.yield_production
    ra = scenario.revenue_assumptions

    gross_harvest_qtl: Optional[float] = None
    production_basis = "INCOMPLETE"

    if yp.harvested_quantity is not None:
        gross_harvest_qtl = convert_mass_to_quintals(yp.harvested_quantity, yp.quantity_unit)
        production_basis = "ACTUAL_HARVESTED" if yp.is_actual_harvest else "ESTIMATED_HARVEST_QUANTITY"
    elif yp.expected_yield is not None:
        gross_harvest_qtl = compute_harvest_quintals_from_yield(
            scenario.farm_details.farm_area,
            scenario.farm_details.area_unit,
            yp.expected_yield,
            yp.yield_unit,
        )
        production_basis = "ESTIMATED_FROM_AREA_YIELD"

    net_marketable_qtl: Optional[float] = None
    if gross_harvest_qtl is not None:
        net_marketable_qtl = round(gross_harvest_qtl * max(0.0, (100.0 - yp.loss_percentage) / 100.0), 6)

    qty_to_sell_qtl: Optional[float] = None
    sell_basis = "INCOMPLETE"
    if ra.quantity_expected_to_sell is not None:
        qty_to_sell_qtl = convert_mass_to_quintals(ra.quantity_expected_to_sell, ra.sell_quantity_unit)
        sell_basis = "USER_EXPLICIT_SELL_QUANTITY"
    elif net_marketable_qtl is not None:
        qty_to_sell_qtl = net_marketable_qtl
        sell_basis = "DERIVED_AFTER_LOSS"

    return {
        "area_acres": area_acres,
        "gross_harvest_quintals": gross_harvest_qtl,
        "net_marketable_quintals": net_marketable_qtl,
        "quantity_expected_to_sell_quintals": qty_to_sell_qtl,
        "production_basis": production_basis,
        "sell_quantity_basis": sell_basis,
    }


def _compute_core_metrics(
    *,
    gross_harvest_qtl: Optional[float],
    qty_to_sell_qtl: Optional[float],
    area_acres: float,
    price_per_qtl: Optional[float],
    cultivation_cash: float,
    cultivation_non_cash: float,
    selling_cash: float,
    selling_non_cash: float,
    include_non_cash: bool,
) -> Dict[str, Any]:
    cultivation_total = round(cultivation_cash + (cultivation_non_cash if include_non_cash else 0.0), 2)
    selling_total = round(selling_cash + (selling_non_cash if include_non_cash else 0.0), 2)
    total_cost = round(cultivation_total + selling_total, 2)
    total_cash_cost = round(cultivation_cash + selling_cash, 2)

    missing_reasons: List[str] = []
    if gross_harvest_qtl is None or gross_harvest_qtl <= 0:
        missing_reasons.append("harvest_or_yield_quantity")
    if qty_to_sell_qtl is None or qty_to_sell_qtl <= 0:
        missing_reasons.append("quantity_expected_to_sell")
    if price_per_qtl is None:
        missing_reasons.append("expected_selling_price")

    gross_revenue: Optional[float] = None
    gross_margin_before_selling: Optional[float] = None
    net_estimated_return: Optional[float] = None
    net_return_before_non_cash: Optional[float] = None
    net_return_per_acre: Optional[float] = None
    profit_margin_pct: Optional[float] = None

    if qty_to_sell_qtl is not None and price_per_qtl is not None:
        gross_revenue = round(qty_to_sell_qtl * price_per_qtl, 2)
        gross_margin_before_selling = round(gross_revenue - cultivation_total, 2)
        net_estimated_return = round(gross_revenue - total_cost, 2)
        net_return_before_non_cash = round(gross_revenue - total_cash_cost, 2)
        if area_acres > 0:
            net_return_per_acre = round(net_estimated_return / area_acres, 2)
        if gross_revenue > 0:
            profit_margin_pct = round((net_estimated_return / gross_revenue) * 100.0, 2)

    cost_per_production_quintal: Optional[float] = (
        round(total_cost / gross_harvest_qtl, 2) if (gross_harvest_qtl is not None and gross_harvest_qtl > 0) else None
    )
    break_even_price_per_quintal: Optional[float] = (
        round(total_cost / qty_to_sell_qtl, 2) if (qty_to_sell_qtl is not None and qty_to_sell_qtl > 0) else None
    )

    is_complete = (
        gross_revenue is not None
        and break_even_price_per_quintal is not None
        and cost_per_production_quintal is not None
        and len(missing_reasons) == 0
    )

    return {
        "calculation_status": "COMPLETE" if is_complete else "INCOMPLETE",
        "missing_inputs": missing_reasons,
        "total_cultivation_cost": cultivation_total,
        "cultivation_cash_cost": round(cultivation_cash, 2),
        "cultivation_non_cash_cost": round(cultivation_non_cash, 2),
        "total_selling_cost": selling_total,
        "selling_cash_cost": round(selling_cash, 2),
        "selling_non_cash_cost": round(selling_non_cash, 2),
        "total_cost": total_cost,
        "total_cash_cost": total_cash_cost,
        "total_non_cash_cost": round(cultivation_non_cash + selling_non_cash, 2),
        "gross_revenue": gross_revenue,
        "gross_margin_before_selling": gross_margin_before_selling,
        "net_estimated_return": net_estimated_return,
        "net_return_cash_basis": net_return_before_non_cash,
        "cost_per_quintal": cost_per_production_quintal,
        "break_even_price_per_quintal": break_even_price_per_quintal,
        "net_return_per_acre": net_return_per_acre,
        "profit_margin_pct": profit_margin_pct,
    }


def _build_sensitivity_analysis(
    scenario: FarmEconomicsScenarioInput,
    qty_info: Dict[str, Any],
    price_per_qtl: Optional[float],
    cult_agg: Dict[str, Any],
    sell_agg: Dict[str, Any],
) -> Dict[str, Any]:
    sens = scenario.sensitivity or SensitivityAssumptionsInput()
    include_non_cash = scenario.include_non_cash_in_total_cost
    base_harvest = qty_info["gross_harvest_quintals"]
    base_sell = qty_info["quantity_expected_to_sell_quintals"]
    area_acres = qty_info["area_acres"]
    transport_base = float(sell_agg["by_category"].get("transportation", 0.0))
    other_sell_cash = max(0.0, float(sell_agg["cash_total"]) - transport_base)

    def _run_var(
        *,
        sell_price: Optional[float],
        harvest_qty: Optional[float],
        sell_qty: Optional[float],
        cult_cash: float,
        cult_non_cash: float,
        sell_cash: float,
        sell_non_cash: float,
    ) -> Dict[str, Any]:
        m = _compute_core_metrics(
            gross_harvest_qtl=harvest_qty,
            qty_to_sell_qtl=sell_qty,
            area_acres=area_acres,
            price_per_qtl=sell_price,
            cultivation_cash=cult_cash,
            cultivation_non_cash=cult_non_cash,
            selling_cash=sell_cash,
            selling_non_cash=sell_non_cash,
            include_non_cash=include_non_cash,
        )
        return {
            "gross_revenue": m["gross_revenue"],
            "total_cost": m["total_cost"],
            "net_estimated_return": m["net_estimated_return"],
            "break_even_price_per_quintal": m["break_even_price_per_quintal"],
            "profit_margin_pct": m["profit_margin_pct"],
        }

    price_series = []
    for pct in sens.price_delta_pct:
        adj_price = round(price_per_qtl * (1.0 + pct / 100.0), 2) if price_per_qtl is not None else None
        out = _run_var(
            sell_price=adj_price,
            harvest_qty=base_harvest,
            sell_qty=base_sell,
            cult_cash=cult_agg["cash_total"],
            cult_non_cash=cult_agg["non_cash_total"],
            sell_cash=sell_agg["cash_total"],
            sell_non_cash=sell_agg["non_cash_total"],
        )
        price_series.append({"delta_pct": pct, "adjusted_price_per_quintal": adj_price, **out})

    yield_series = []
    for pct in sens.yield_delta_pct:
        factor = max(0.0, 1.0 + pct / 100.0)
        adj_harvest = round(base_harvest * factor, 4) if base_harvest is not None else None
        adj_sell = round(base_sell * factor, 4) if base_sell is not None else None
        out = _run_var(
            sell_price=price_per_qtl,
            harvest_qty=adj_harvest,
            sell_qty=adj_sell,
            cult_cash=cult_agg["cash_total"],
            cult_non_cash=cult_agg["non_cash_total"],
            sell_cash=sell_agg["cash_total"],
            sell_non_cash=sell_agg["non_cash_total"],
        )
        yield_series.append({"delta_pct": pct, "adjusted_sell_quintals": adj_sell, **out})

    transport_series = []
    for pct in sens.transport_delta_pct:
        adj_transport = round(max(0.0, transport_base * (1.0 + pct / 100.0)), 2)
        out = _run_var(
            sell_price=price_per_qtl,
            harvest_qty=base_harvest,
            sell_qty=base_sell,
            cult_cash=cult_agg["cash_total"],
            cult_non_cash=cult_agg["non_cash_total"],
            sell_cash=other_sell_cash + adj_transport,
            sell_non_cash=sell_agg["non_cash_total"],
        )
        transport_series.append({"delta_pct": pct, "adjusted_transport_cost": adj_transport, **out})

    cultivation_series = []
    for pct in sens.cultivation_delta_pct:
        factor = max(0.0, 1.0 + pct / 100.0)
        adj_c_cash = round(cult_agg["cash_total"] * factor, 2)
        adj_c_non_cash = round(cult_agg["non_cash_total"] * factor, 2)
        out = _run_var(
            sell_price=price_per_qtl,
            harvest_qty=base_harvest,
            sell_qty=base_sell,
            cult_cash=adj_c_cash,
            cult_non_cash=adj_c_non_cash,
            sell_cash=sell_agg["cash_total"],
            sell_non_cash=sell_agg["non_cash_total"],
        )
        cultivation_series.append({"delta_pct": pct, "adjusted_cultivation_cost": round(adj_c_cash + adj_c_non_cash, 2), **out})

    return {
        "disclaimer": (
            "Sensitivity variations apply user-configured percentage deltas to baseline assumptions. "
            "Neither upside nor downside points represent predicted or guaranteed farm outcomes."
        ),
        "selling_price_sensitivity": price_series,
        "yield_sensitivity": yield_series,
        "transportation_cost_sensitivity": transport_series,
        "cultivation_cost_sensitivity": cultivation_series,
    }


def calculate_farm_economics(scenario: FarmEconomicsScenarioInput) -> Dict[str, Any]:
    """Deterministically evaluate a Farm Economics scenario with full unit normalization and provenance."""
    curr = scenario.currency
    if scenario.revenue_assumptions.currency != curr:
        raise UnitConversionError(
            f"Currency mismatch between scenario ('{curr}') and revenue assumption ('{scenario.revenue_assumptions.currency}')."
        )

    cult_agg = _aggregate_cost_items(scenario.cultivation_costs, curr, CULTIVATION_COST_CATEGORIES)
    sell_agg = _aggregate_cost_items(scenario.selling_expenses, curr, SELLING_EXPENSE_CATEGORIES)
    qty_info = _compute_production_and_sale_quantities(scenario)

    price_per_qtl: Optional[float] = None
    if scenario.revenue_assumptions.expected_selling_price is not None:
        price_per_qtl = convert_price_to_per_quintal(
            scenario.revenue_assumptions.expected_selling_price,
            scenario.revenue_assumptions.price_unit,
            scenario_currency=curr,
        )

    metrics = _compute_core_metrics(
        gross_harvest_qtl=qty_info["gross_harvest_quintals"],
        qty_to_sell_qtl=qty_info["quantity_expected_to_sell_quintals"],
        area_acres=qty_info["area_acres"],
        price_per_qtl=price_per_qtl,
        cultivation_cash=cult_agg["cash_total"],
        cultivation_non_cash=cult_agg["non_cash_total"],
        selling_cash=sell_agg["cash_total"],
        selling_non_cash=sell_agg["non_cash_total"],
        include_non_cash=scenario.include_non_cash_in_total_cost,
    )

    warnings: List[str] = [
        "Illustrative calculation before financing charges, interest, crop insurance payouts, and income taxes.",
        "Only valid if all applicable cultivation expenses, selling charges, losses, and quantities have been entered accurately.",
    ]
    if metrics["calculation_status"] == "INCOMPLETE":
        warnings.append(
            "Incomplete calculation: supply expected/harvested quantity and expected selling price to compute full revenue, break-even price, and net return."
        )
    if cult_agg["applicable_count"] == 0:
        warnings.append("No cultivation cost items entered; estimated net return does not reflect unentered cultivation outlays.")
    if sell_agg["applicable_count"] == 0:
        warnings.append("No selling/transport/commission expenses entered; post-harvest deductions are zero in this scenario.")
    if scenario.revenue_assumptions.price_source_classification == "PLATFORM_OBSERVATION":
        warnings.append(
            "Selected price uses a historical platform market observation date; historical spot prices are not guaranteed future realization prices."
        )
    elif scenario.revenue_assumptions.price_source_classification == "PLATFORM_FORECAST":
        warnings.append(
            "Selected price references a statistical forecast; forecasts carry statistical uncertainty and are not price guarantees."
        )

    sensitivity = _build_sensitivity_analysis(scenario, qty_info, price_per_qtl, cult_agg, sell_agg)

    return {
        "title": scenario.title,
        "currency": curr,
        "accounting_basis": "before_financing_and_taxes",
        "include_non_cash_in_total_cost": scenario.include_non_cash_in_total_cost,
        "normalized_units": {
            "area_acres": qty_info["area_acres"],
            "original_area": scenario.farm_details.farm_area,
            "original_area_unit": scenario.farm_details.area_unit,
            "gross_harvest_quintals": qty_info["gross_harvest_quintals"],
            "net_marketable_quintals": qty_info["net_marketable_quintals"],
            "quantity_expected_to_sell_quintals": qty_info["quantity_expected_to_sell_quintals"],
            "expected_price_per_quintal": price_per_qtl,
            "canonical_mass_unit": "quintal",
            "canonical_price_unit": f"{curr}/quintal",
            "production_basis": qty_info["production_basis"],
            "sell_quantity_basis": qty_info["sell_quantity_basis"],
        },
        "cost_breakdown": {
            "cultivation_by_category": cult_agg["by_category"],
            "selling_by_category": sell_agg["by_category"],
            "cultivation_items_count": cult_agg["applicable_count"],
            "selling_items_count": sell_agg["applicable_count"],
        },
        "metrics": metrics,
        "provenance": {
            "price_source_classification": scenario.revenue_assumptions.price_source_classification,
            "selected_market_id": scenario.revenue_assumptions.selected_market_id,
            "selected_market_name": scenario.revenue_assumptions.selected_market_name,
            "source_observation_date": scenario.revenue_assumptions.source_observation_date,
            "cost_source_classifications": sorted(
                set(cult_agg["source_classifications"]) | set(sell_agg["source_classifications"])
            ),
            "platform_reference_cost_status": "UNAVAILABLE_USER_INPUT_REQUIRED",
        },
        "sensitivity": sensitivity,
        "disclaimers": warnings,
        "calculated_at": datetime.now(timezone.utc).isoformat(),
    }


def compare_farm_scenarios(scenarios: List[FarmEconomicsScenarioInput]) -> Dict[str, Any]:
    """Compare 2..6 farm economics scenarios side-by-side without recommending an optimistic outlier."""
    if len(scenarios) < 2:
        raise ValueError("Provide at least 2 scenarios for comparison.")
    if len(scenarios) > 6:
        raise ValueError("Scenario comparison supports at most 6 scenarios per request.")

    evaluated = []
    for idx, sc in enumerate(scenarios):
        res = calculate_farm_economics(sc)
        m = res["metrics"]
        evaluated.append(
            {
                "index": idx,
                "title": res["title"],
                "crop_id": sc.farm_details.crop_id,
                "selected_market_name": sc.revenue_assumptions.selected_market_name,
                "price_source_classification": res["provenance"]["price_source_classification"],
                "source_observation_date": res["provenance"]["source_observation_date"],
                "calculation_status": m["calculation_status"],
                "expected_price_per_quintal": res["normalized_units"]["expected_price_per_quintal"],
                "quantity_expected_to_sell_quintals": res["normalized_units"]["quantity_expected_to_sell_quintals"],
                "gross_revenue": m["gross_revenue"],
                "total_cultivation_cost": m["total_cultivation_cost"],
                "total_selling_cost": m["total_selling_cost"],
                "total_cost": m["total_cost"],
                "net_estimated_return": m["net_estimated_return"],
                "break_even_price_per_quintal": m["break_even_price_per_quintal"],
                "cost_per_quintal": m["cost_per_quintal"],
                "net_return_per_acre": m["net_return_per_acre"],
                "profit_margin_pct": m["profit_margin_pct"],
            }
        )

    baseline = evaluated[0]
    deltas = []
    for item in evaluated:
        net_delta = None
        rev_delta = None
        if item["net_estimated_return"] is not None and baseline["net_estimated_return"] is not None:
            net_delta = round(item["net_estimated_return"] - baseline["net_estimated_return"], 2)
        if item["gross_revenue"] is not None and baseline["gross_revenue"] is not None:
            rev_delta = round(item["gross_revenue"] - baseline["gross_revenue"], 2)
        deltas.append(
            {
                "index": item["index"],
                "title": item["title"],
                "gross_revenue_delta_vs_baseline": rev_delta,
                "net_return_delta_vs_baseline": net_delta,
            }
        )

    return {
        "currency": scenarios[0].currency,
        "scenario_count": len(evaluated),
        "scenarios": evaluated,
        "deltas_vs_first": deltas,
        "disclaimer": (
            "Side-by-side comparison reflects caller-supplied assumptions per scenario. "
            "Higher selling price alone does not imply higher net return when transport or selling expenses increase."
        ),
    }


def evaluate_cross_mandi_illustrative_scenarios(
    scenario: FarmEconomicsScenarioInput,
    cross_mandi_comparison: Dict[str, Any],
    *,
    market_transport_overrides_inr: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """
    Pair base scenario costs with observed P1.1 Cross-Mandi market prices strictly as illustrative
    scenarios. Never invents transport/commission or ranks markets by net profit when costs are missing.
    """
    base_eval = calculate_farm_economics(scenario)
    base_metrics = base_eval["metrics"]
    qty_sell = base_eval["normalized_units"]["quantity_expected_to_sell_quintals"]
    cult_cost = base_metrics["total_cultivation_cost"]
    base_sell_cost = base_metrics["total_selling_cost"]
    overrides = market_transport_overrides_inr or {}

    markets_out: List[Dict[str, Any]] = []
    crop_label = (
        cross_mandi_comparison.get("crop_display_name")
        or cross_mandi_comparison.get("canonical_crop_id")
        or cross_mandi_comparison.get("crop")
        or scenario.farm_details.crop_id
    )
    for row in cross_mandi_comparison.get("markets", []):
        m_id = str(row.get("market_key") or row.get("market_name") or row.get("market") or "")
        observed_price = row.get("latest_modal_price")
        if observed_price is None:
            observed_price = row.get("modal_price_inr_quintal")
        obs_date = row.get("latest_arrival_date") or row.get("arrival_date")
        market_label = row.get("market_name") or row.get("market")
        override_transport = overrides.get(m_id)
        has_verified_transport = override_transport is not None and override_transport >= 0

        # Only compute market net return if user supplied transport override OR explicit scenario selling costs exist
        illust_gross = (
            round(float(qty_sell) * float(observed_price), 2)
            if (qty_sell is not None and observed_price is not None)
            else None
        )
        effective_selling_cost: Optional[float] = None
        cost_completeness = "INCOMPLETE_TRANSPORT_COST"
        if has_verified_transport:
            effective_selling_cost = round(base_sell_cost + float(override_transport), 2)
            cost_completeness = "USER_TRANSPORT_SUPPLIED"

        illust_net = (
            round(illust_gross - (cult_cost + effective_selling_cost), 2)
            if (illust_gross is not None and effective_selling_cost is not None)
            else None
        )
        markets_out.append(
            {
                "market_key": m_id,
                "market_name": market_label,
                "state": row.get("state"),
                "district": row.get("district"),
                "observed_modal_price_inr_quintal": observed_price,
                "observation_date": obs_date,
                "freshness_status": row.get("freshness_status"),
                "commodity": row.get("commodity") or crop_label,
                "variety": row.get("variety"),
                "grade": row.get("grade"),
                "location_verified": bool(row.get("coordinates_verified", row.get("has_verified_coordinates"))),
                "distance_km": row.get("distance_km"),
                "illustrative_gross_revenue_inr": illust_gross,
                "applied_additional_transport_inr": float(override_transport) if has_verified_transport else None,
                "illustrative_net_return_inr": illust_net,
                "cost_completeness": cost_completeness,
                "missing_cost_note": (
                    None
                    if has_verified_transport
                    else "Market-specific transport & mandi handling costs were not provided; net profit ranking is withheld."
                ),
            }
        )

    return {
        "crop": crop_label,
        "base_cultivation_cost": cult_cost,
        "base_scenario_selling_cost": base_sell_cost,
        "quantity_expected_to_sell_quintals": qty_sell,
        "markets": markets_out,
        "ranking_withheld_for_incomplete_costs": True,
        "notice": (
            "A higher observed market price does not necessarily produce a higher net farm return. "
            "Observed modal prices reflect past arrivals on their stated dates and require verified "
            "per-market transport and commission deductions before net profit comparison."
        ),
    }


class FarmEconomicsScenarioStore:
    """User-owned persisted Farm Economics scenarios stored strictly in `agropulse_app.db`."""

    def __init__(self, app_db: AppDatabase) -> None:
        self.db = app_db

    def list_for_user(self, user_id: str, *, limit: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
        safe_limit = max(1, min(100, int(limit)))
        safe_offset = max(0, int(offset))
        with self.db.connect(write=False) as conn:
            rows = conn.execute(
                """
                SELECT id, user_id, title, crop_id, market_id, scenario_json, summary_json, created_at, updated_at
                FROM farm_economics_scenarios
                WHERE user_id = ?
                ORDER BY updated_at DESC
                LIMIT ? OFFSET ?
                """,
                (user_id, safe_limit, safe_offset),
            ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def get_owner_user_id(self, scenario_id: str) -> Optional[str]:
        with self.db.connect(write=False) as conn:
            row = conn.execute(
                "SELECT user_id FROM farm_economics_scenarios WHERE id = ?",
                (scenario_id,),
            ).fetchone()
        return str(row["user_id"]) if row is not None else None

    def get_owned(self, scenario_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        with self.db.connect(write=False) as conn:
            row = conn.execute(
                """
                SELECT id, user_id, title, crop_id, market_id, scenario_json, summary_json, created_at, updated_at
                FROM farm_economics_scenarios
                WHERE id = ?
                """,
                (scenario_id,),
            ).fetchone()
        if row is None or str(row["user_id"]) != user_id:
            return None
        return self._row_to_dict(row)

    def create_for_user(self, user_id: str, scenario: FarmEconomicsScenarioInput) -> Dict[str, Any]:
        evaluation = calculate_farm_economics(scenario)
        scenario_id = f"econ_{uuid.uuid4().hex[:16]}"
        now_iso = datetime.now(timezone.utc).isoformat()
        payload_json = json.dumps(scenario.model_dump(), separators=(",", ":"))
        summary_json = json.dumps(evaluation, separators=(",", ":"))
        with self.db.connect(write=True) as conn:
            conn.execute(
                """
                INSERT INTO farm_economics_scenarios (
                    id, user_id, title, crop_id, market_id, scenario_json, summary_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    scenario_id,
                    user_id,
                    scenario.title,
                    scenario.farm_details.crop_id,
                    scenario.revenue_assumptions.selected_market_id or "",
                    payload_json,
                    summary_json,
                    now_iso,
                    now_iso,
                ),
            )
        return {
            "id": scenario_id,
            "user_id": user_id,
            "title": scenario.title,
            "crop_id": scenario.farm_details.crop_id,
            "market_id": scenario.revenue_assumptions.selected_market_id or "",
            "scenario": scenario.model_dump(),
            "evaluation": evaluation,
            "created_at": now_iso,
            "updated_at": now_iso,
        }

    def update_owned(
        self, scenario_id: str, user_id: str, scenario: FarmEconomicsScenarioInput
    ) -> Optional[Dict[str, Any]]:
        evaluation = calculate_farm_economics(scenario)
        now_iso = datetime.now(timezone.utc).isoformat()
        payload_json = json.dumps(scenario.model_dump(), separators=(",", ":"))
        summary_json = json.dumps(evaluation, separators=(",", ":"))
        with self.db.connect(write=True) as conn:
            existing = conn.execute(
                "SELECT id, user_id, created_at FROM farm_economics_scenarios WHERE id = ?",
                (scenario_id,),
            ).fetchone()
            if existing is None or str(existing["user_id"]) != user_id:
                return None
            conn.execute(
                """
                UPDATE farm_economics_scenarios
                SET title = ?, crop_id = ?, market_id = ?, scenario_json = ?, summary_json = ?, updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (
                    scenario.title,
                    scenario.farm_details.crop_id,
                    scenario.revenue_assumptions.selected_market_id or "",
                    payload_json,
                    summary_json,
                    now_iso,
                    scenario_id,
                    user_id,
                ),
            )
            created_at = str(existing["created_at"])
        return {
            "id": scenario_id,
            "user_id": user_id,
            "title": scenario.title,
            "crop_id": scenario.farm_details.crop_id,
            "market_id": scenario.revenue_assumptions.selected_market_id or "",
            "scenario": scenario.model_dump(),
            "evaluation": evaluation,
            "created_at": created_at,
            "updated_at": now_iso,
        }

    def duplicate_owned(self, scenario_id: str, user_id: str, new_title: Optional[str] = None) -> Optional[Dict[str, Any]]:
        owned = self.get_owned(scenario_id, user_id)
        if owned is None:
            return None
        cloned_data = copy.deepcopy(owned["scenario"])
        base_title = str(cloned_data.get("title") or "Scenario").strip()
        cloned_data["title"] = _safe_plain_text(new_title or f"{base_title} (Copy)", max_len=120)
        parsed = FarmEconomicsScenarioInput(**cloned_data)
        return self.create_for_user(user_id, parsed)

    def delete_owned(self, scenario_id: str, user_id: str) -> bool:
        with self.db.connect(write=True) as conn:
            existing = conn.execute(
                "SELECT user_id FROM farm_economics_scenarios WHERE id = ?",
                (scenario_id,),
            ).fetchone()
            if existing is None or str(existing["user_id"]) != user_id:
                return False
            conn.execute(
                "DELETE FROM farm_economics_scenarios WHERE id = ? AND user_id = ?",
                (scenario_id, user_id),
            )
        return True

    @staticmethod
    def _row_to_dict(row: Any) -> Dict[str, Any]:
        return {
            "id": str(row["id"]),
            "user_id": str(row["user_id"]),
            "title": str(row["title"]),
            "crop_id": str(row["crop_id"]),
            "market_id": str(row["market_id"]),
            "scenario": json.loads(row["scenario_json"]),
            "evaluation": json.loads(row["summary_json"]),
            "created_at": str(row["created_at"]),
            "updated_at": str(row["updated_at"]),
        }
