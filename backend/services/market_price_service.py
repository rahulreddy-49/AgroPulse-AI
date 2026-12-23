from collections import defaultdict
from datetime import date, datetime, timezone
import random
from typing import Dict, List, Optional

import numpy as np

from schemas.prediction import DataClassification, SYNTHETIC_MARKET_DISCLAIMER
from services.crop_registry import CropRegistry, crop_registry
from services.mandi_registry import MandiRegistry, mandi_registry
from services.market_ingest_service import DATA_GOV_RESOURCE_HISTORICAL
from services.market_repository import MarketRepository
from services.ml_service import get_crop_baseline


class MarketPriceService:
    """
    Read service for crop market prices following Phase 3B.3 provenance resolution:
    1. Exact verified local market observation (LIVE_MARKET_PRICE only for current trading date, else HISTORICAL_OBSERVATION)
    2. Verified historical observations for the market (HISTORICAL_OBSERVATION)
    3. Verified same-state aggregate estimate (ESTIMATED_VALUE)
    4. Synthetic demo fallback (SYNTHETIC_DEMO_DATA)
    """

    def __init__(
        self,
        repository: Optional[MarketRepository] = None,
        crops: CropRegistry = crop_registry,
        mandis: MandiRegistry = mandi_registry,
    ):
        self.repository = repository or MarketRepository()
        self.crops = crops
        self.mandis = mandis

    def _compute_trend_and_volatility(self, series_prices: List[float]) -> tuple[str, float]:
        if len(series_prices) >= 6:
            first_half = sum(series_prices[: len(series_prices) // 2]) / (len(series_prices) // 2)
            second_half = sum(series_prices[len(series_prices) // 2 :]) / (
                len(series_prices) - len(series_prices) // 2
            )
            if second_half > first_half * 1.025:
                trend = "Rising"
            elif second_half < first_half * 0.975:
                trend = "Falling"
            else:
                trend = "Stable"
        elif len(series_prices) >= 2:
            if series_prices[-1] > series_prices[0] * 1.025:
                trend = "Rising"
            elif series_prices[-1] < series_prices[0] * 0.975:
                trend = "Falling"
            else:
                trend = "Stable"
        else:
            trend = "Stable"

        mean_val = max(float(np.mean(series_prices)), 1.0)
        volatility = round((float(np.std(series_prices)) / mean_val) * 100, 1) if len(series_prices) > 1 else 0.0
        return trend, volatility

    def _build_monthly_series(self, rows: List[dict]) -> List[dict]:
        buckets: Dict[str, List[float]] = defaultdict(list)
        for row in rows:
            month_key = str(row["arrival_date"])[:7]  # YYYY-MM
            buckets[month_key].append(float(row["modal_price"]))
        ordered_months = sorted(buckets.keys())[-12:]
        return [
            {"month": m, "price_inr": round(sum(buckets[m]) / len(buckets[m]), 2)}
            for m in ordered_months
        ]

    def _build_verified_response(
        self,
        *,
        rows: List[dict],
        crop_display: str,
        market_label: str,
        canonical_crop_id: Optional[str],
        canonical_market_id: Optional[str],
        is_state_aggregate: bool,
        state_name: str,
        reference_date: Optional[date],
    ) -> dict:
        today = reference_date or datetime.now(timezone.utc).date()
        # Rows are sorted arrival_date DESC
        latest_date_str = str(rows[0]["arrival_date"])
        latest_date = date.fromisoformat(latest_date_str)

        latest_day_rows = [r for r in rows if r["arrival_date"] == latest_date_str]
        spot_price = round(sum(float(r["modal_price"]) for r in latest_day_rows) / len(latest_day_rows), 2)
        highest_price = round(max(float(r["max_price"]) for r in rows), 2)
        lowest_price = round(min(float(r["min_price"]) for r in rows), 2)

        monthly_prices = self._build_monthly_series(rows)
        series_vals = [p["price_inr"] for p in monthly_prices]
        trend_status, volatility = self._compute_trend_and_volatility(series_vals)

        price_unit = str(rows[0].get("price_unit") or "INR/quintal")
        raw_source = str(rows[0].get("source_name") or "data.gov.in AGMARKNET")
        source_dataset_id = str(rows[0].get("source_dataset_id") or "")

        if is_state_aggregate:
            classification = DataClassification.ESTIMATED_VALUE
            provenance_status = "estimated_state_aggregate"
            effective_market_label = f"{state_name} State Aggregate (requested: {market_label})"
            source_name = f"AgroPulse Verified State Aggregate ({state_name})"
            disclaimer = (
                f"Estimated Value — Exact mandi observation unavailable for {market_label}; "
                f"computed from {len(rows)} verified record(s) across {state_name} as of {latest_date_str}."
            )
        elif source_dataset_id != DATA_GOV_RESOURCE_HISTORICAL and latest_date == today:
            # Strictly same-day verified records from the current-daily feed qualify as LIVE_MARKET_PRICE
            classification = DataClassification.LIVE_MARKET_PRICE
            provenance_status = "verified_real_data"
            effective_market_label = market_label
            source_name = raw_source
            disclaimer = f"Verified market price observation from {raw_source} for {latest_date_str}."
        else:
            # Historical archive records or older cached rows are NEVER labeled as live
            classification = DataClassification.HISTORICAL_OBSERVATION
            provenance_status = "verified_real_data"
            effective_market_label = market_label
            source_name = raw_source
            disclaimer = (
                f"Historical Observation from {raw_source} (latest verified trading date: {latest_date_str})."
            )

        distinct_months_count = len(monthly_prices)
        volatility_available = distinct_months_count >= 2

        return {
            "crop": crop_display,
            "market": effective_market_label,
            "price_per_quintal": spot_price,
            "highest_price_inr": highest_price,
            "lowest_price_inr": lowest_price,
            "volatility": volatility,
            "demand_index": 0.0,  # Never fabricate buyer demand score when absent in AGMARKNET dataset
            "trend": trend_status if volatility_available else "Insufficient History",
            "monthly_prices": monthly_prices,
            "data_classification": classification,
            "provenance_status": provenance_status,
            "is_verified_real_data": not is_state_aggregate,
            "price_unit": price_unit,
            "canonical_crop_id": canonical_crop_id,
            "canonical_market_id": canonical_market_id,
            "source_name": source_name,
            "as_of_date": latest_date_str,
            "is_synthetic": False,
            "disclaimer": disclaimer,
            "exact_mandi_available": not is_state_aggregate,
            "is_state_aggregate": is_state_aggregate,
            "state_aggregate_available": True,
            "observation_count": len(rows),
            "distinct_months_count": distinct_months_count,
            "demand_available": False,
            "volatility_available": volatility_available,
        }

    def get_market_price(
        self,
        *,
        crop: str = "Rice",
        country: str = "India",
        state: str = "Telangana",
        district: str = "Hyderabad",
        market: str = "Bowenpally Market",
        reference_date: Optional[date] = None,
        allow_state_aggregate: bool = True,
        allow_synthetic_fallback: bool = True,
    ) -> dict:
        crop_norm = crop.strip().title() or "Rice"
        canonical_crop = self.crops.resolve_crop(crop)
        canonical_crop_id = canonical_crop.crop_id if canonical_crop else None
        crop_display = canonical_crop.display_name if canonical_crop else crop_norm

        mandi_match = self.mandis.resolve_mandi(
            country=country,
            state=state,
            district=district,
            market=market,
        )
        canonical_market_id = mandi_match.mandi.market_id if mandi_match.mandi else None
        market_label = f"{market}, {district}" if market and district else market or district or "Central APMC"

        if country.strip().lower() in {"india", ""}:
            commodity_names = (
                list(canonical_crop.aliases) + list(canonical_crop.official_agmarknet_names)
                if canonical_crop
                else [crop.strip()]
            )
            # 1 & 2. Exact verified local market observation (live if same day, else historical)
            exact_rows = self.repository.get_exact_market_observations(
                state=state.strip(),
                district=district.strip(),
                market=market.strip(),
                canonical_crop_id=canonical_crop_id,
                commodity_names=commodity_names,
                canonical_market_id=canonical_market_id,
            )
            if exact_rows:
                return self._build_verified_response(
                    rows=exact_rows,
                    crop_display=crop_display,
                    market_label=market_label,
                    canonical_crop_id=canonical_crop_id,
                    canonical_market_id=canonical_market_id,
                    is_state_aggregate=False,
                    state_name=state.strip(),
                    reference_date=reference_date,
                )

            # 3. Clearly labeled estimated aggregate from verified observations in the same state
            state_rows = (
                self.repository.get_state_observations(
                    state=state.strip(),
                    canonical_crop_id=canonical_crop_id,
                    commodity_names=commodity_names,
                )
                if state.strip()
                else []
            )
            if allow_state_aggregate and state_rows:
                return self._build_verified_response(
                    rows=state_rows,
                    crop_display=crop_display,
                    market_label=market_label,
                    canonical_crop_id=canonical_crop_id,
                    canonical_market_id=canonical_market_id,
                    is_state_aggregate=True,
                    state_name=state.strip(),
                    reference_date=reference_date,
                )

            if not allow_synthetic_fallback:
                has_state_agg = bool(state_rows)
                return {
                    "crop": crop_display,
                    "market": market_label,
                    "price_per_quintal": 0.0,
                    "highest_price_inr": 0.0,
                    "lowest_price_inr": 0.0,
                    "volatility": 0.0,
                    "demand_index": 0.0,
                    "trend": "Unavailable",
                    "monthly_prices": [],
                    "data_classification": DataClassification.HISTORICAL_OBSERVATION,
                    "provenance_status": "no_verified_market_data",
                    "is_verified_real_data": False,
                    "price_unit": "INR/quintal",
                    "canonical_crop_id": canonical_crop_id,
                    "canonical_market_id": canonical_market_id,
                    "source_name": "data.gov.in AGMARKNET",
                    "as_of_date": None,
                    "is_synthetic": False,
                    "disclaimer": (
                        f"No verified AGMARKNET observations exist for {crop_display} at {market_label}."
                        + (
                            f" An estimated {state.strip()} state aggregate ({len(state_rows)} record(s)) can be viewed separately."
                            if has_state_agg
                            else ""
                        )
                    ),
                    "exact_mandi_available": False,
                    "is_state_aggregate": False,
                    "state_aggregate_available": has_state_agg,
                    "observation_count": 0,
                    "distinct_months_count": 0,
                    "demand_available": False,
                    "volatility_available": False,
                }

        if not allow_synthetic_fallback:
            return {
                "crop": crop_display,
                "market": market_label,
                "price_per_quintal": 0.0,
                "highest_price_inr": 0.0,
                "lowest_price_inr": 0.0,
                "volatility": 0.0,
                "demand_index": 0.0,
                "trend": "Unavailable",
                "monthly_prices": [],
                "data_classification": DataClassification.HISTORICAL_OBSERVATION,
                "provenance_status": "no_verified_market_data",
                "is_verified_real_data": False,
                "price_unit": "INR/quintal",
                "canonical_crop_id": canonical_crop_id,
                "canonical_market_id": canonical_market_id,
                "source_name": "AGMARKNET Registry Check",
                "as_of_date": None,
                "is_synthetic": False,
                "disclaimer": f"No verified official market price observations exist for {crop_display} at {market_label}, {country}.",
                "exact_mandi_available": False,
                "is_state_aggregate": False,
                "state_aggregate_available": False,
                "observation_count": 0,
                "distinct_months_count": 0,
                "demand_available": False,
                "volatility_available": False,
            }

        # 4. Existing synthetic demo fallback (preserves current user experience when curated data is absent)
        return self._synthetic_fallback(
            crop_display=crop_display,
            crop_lookup=crop_norm,
            country=country,
            state=state,
            district=district,
            market=market,
            market_label=market_label,
            canonical_crop_id=canonical_crop_id,
            canonical_market_id=canonical_market_id,
        )

    def _synthetic_fallback(
        self,
        *,
        crop_display: str,
        crop_lookup: str,
        country: str,
        state: str,
        district: str,
        market: str,
        market_label: str,
        canonical_crop_id: Optional[str],
        canonical_market_id: Optional[str],
    ) -> dict:
        base_price = get_crop_baseline(crop_lookup)
        st_lower = state.strip().lower()
        region_premium = 1.0
        if st_lower in {"maharashtra", "punjab", "haryana", "karnataka"}:
            region_premium = 1.05
        elif st_lower in {"telangana", "andhra pradesh", "gujarat"}:
            region_premium = 1.03
        elif country.strip().lower() not in {"india", ""}:
            region_premium = 1.08

        seed_str = f"{crop_lookup}|{country}|{state}|{district}|{market}"
        rng = random.Random(seed_str)
        fluctuation = 1.0 + rng.uniform(-0.04, 0.05)

        months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        phase = (sum(ord(c) for c in crop_lookup) % 6) * 0.5
        monthly_prices = []
        for idx, m in enumerate(months):
            seasonality = 1.0 + 0.09 * np.sin(2 * np.pi * (idx + 1) / 12 + phase)
            noise = 1.0 + rng.uniform(-0.025, 0.025)
            hist_price = round(float(base_price * region_premium * seasonality * noise), 2)
            monthly_prices.append({"month": m, "price_inr": hist_price})

        prices = [p["price_inr"] for p in monthly_prices]
        current_price = round(float(base_price * region_premium * fluctuation), 2)
        trend_status, volatility = self._compute_trend_and_volatility(prices)
        demand_index = round(rng.uniform(5.8, 9.3), 1)

        return {
            "crop": crop_display,
            "market": market_label,
            "price_per_quintal": current_price,
            "highest_price_inr": round(max(prices + [current_price]), 2),
            "lowest_price_inr": round(min(prices + [current_price]), 2),
            "volatility": volatility,
            "demand_index": demand_index,
            "trend": trend_status,
            "monthly_prices": monthly_prices,
            "data_classification": DataClassification.SYNTHETIC_DEMO_DATA,
            "provenance_status": "synthetic",
            "is_verified_real_data": False,
            "price_unit": "INR/quintal",
            "canonical_crop_id": canonical_crop_id,
            "canonical_market_id": canonical_market_id,
            "source_name": "AgroPulse Formulaic Market Simulator",
            "as_of_date": None,
            "is_synthetic": True,
            "disclaimer": SYNTHETIC_MARKET_DISCLAIMER,
        }


market_price_service = MarketPriceService()

