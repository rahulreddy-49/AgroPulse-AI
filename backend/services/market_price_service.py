from collections import defaultdict
from datetime import date, datetime, timezone
import random
from typing import Dict, List, Optional

import numpy as np

from schemas.prediction import DataClassification, SYNTHETIC_MARKET_DISCLAIMER
from services.crop_registry import CropRegistry, crop_registry
from services.mandi_registry import MandiRegistry, mandi_registry
from services.market_ingest_service import DATA_GOV_RESOURCE_DAILY, DATA_GOV_RESOURCE_HISTORICAL
from services.market_repository import MarketRepository
from services.ml_service import get_crop_baseline

MONTHLY_AGGREGATION_METHOD = "arithmetic_mean_of_verified_modal_prices"


class MarketPriceService:
    """
    Read service for crop market prices following Phase 3B.3 provenance resolution:
    1. Exact verified local market & variety/grade observation
       (LIVE_MARKET_PRICE only for current trading date, else HISTORICAL_OBSERVATION)
    2. Verified historical observations for the exact market series (HISTORICAL_OBSERVATION)
    3. Verified same-state aggregate estimate when explicitly allowed (ESTIMATED_VALUE)
    4. Honest no-verified-data response or synthetic demo fallback when enabled (SYNTHETIC_DEMO_DATA)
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

    def _build_daily_series(self, rows: List[dict]) -> List[dict]:
        """Return genuine chronological daily observations without interpolation or cross-date merging."""
        sorted_asc = sorted(rows, key=lambda r: (str(r["arrival_date"]), int(r.get("id") or 0)))
        daily = []
        for r in sorted_asc:
            src_id = str(r.get("source_dataset_id") or "")
            classification = (
                DataClassification.LIVE_MARKET_PRICE.value
                if src_id == DATA_GOV_RESOURCE_DAILY
                else DataClassification.HISTORICAL_OBSERVATION.value
            )
            daily.append(
                {
                    "arrival_date": str(r["arrival_date"]),
                    "min_price": round(float(r["min_price"]), 2),
                    "modal_price": round(float(r["modal_price"]), 2),
                    "max_price": round(float(r["max_price"]), 2),
                    "price_unit": str(r.get("price_unit") or "INR/quintal"),
                    "market": str(r.get("market") or ""),
                    "variety": str(r.get("variety") or ""),
                    "grade": str(r.get("grade") or ""),
                    "source_dataset_id": src_id,
                    "source_name": str(r.get("source_name") or "data.gov.in AGMARKNET"),
                    "data_classification": classification,
                    "observation_count": 1,
                }
            )
        return daily

    def _build_monthly_series(self, rows: List[dict]) -> List[dict]:
        """Compute arithmetic average of verified modal prices by YYYY-MM with full provenance counts."""
        buckets: Dict[str, List[dict]] = defaultdict(list)
        for row in rows:
            month_key = str(row["arrival_date"])[:7]  # YYYY-MM
            buckets[month_key].append(row)
        ordered_months = sorted(buckets.keys())[-24:]
        out = []
        for m in ordered_months:
            group = buckets[m]
            modals = [float(r["modal_price"]) for r in group]
            mins = [float(r["min_price"]) for r in group]
            maxs = [float(r["max_price"]) for r in group]
            dates = sorted({str(r["arrival_date"]) for r in group})
            out.append(
                {
                    "month": m,
                    "price_inr": round(sum(modals) / len(modals), 2),
                    "observation_count": len(group),
                    "distinct_dates": len(dates),
                    "min_price": round(min(mins), 2),
                    "max_price": round(max(maxs), 2),
                    "earliest_date": dates[0],
                    "latest_date": dates[-1],
                }
            )
        return out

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
        selected_variety: Optional[str],
        selected_grade: Optional[str],
        available_series: List[dict],
        series_disambiguation_required: bool,
        total_observations: Optional[int],
        limit: int,
        offset: int,
    ) -> dict:
        today = reference_date or datetime.now(timezone.utc).date()
        # Rows are sorted arrival_date DESC
        latest_date_str = str(rows[0]["arrival_date"])
        earliest_date_str = str(min(str(r["arrival_date"]) for r in rows))
        latest_date = date.fromisoformat(latest_date_str)

        latest_day_rows = [r for r in rows if r["arrival_date"] == latest_date_str]
        spot_price = round(sum(float(r["modal_price"]) for r in latest_day_rows) / len(latest_day_rows), 2)
        highest_price = round(max(float(r["max_price"]) for r in rows), 2)
        lowest_price = round(min(float(r["min_price"]) for r in rows), 2)

        daily_series = self._build_daily_series(rows)
        monthly_prices = self._build_monthly_series(rows)

        # Compute daily arithmetic mean per distinct arrival_date chronologically for volatility/trend
        day_buckets: Dict[str, List[float]] = defaultdict(list)
        for pt in daily_series:
            day_buckets[str(pt["arrival_date"])].append(float(pt["modal_price"]))
        distinct_dates = sorted(day_buckets.keys())
        daily_date_vals = [sum(day_buckets[d]) / len(day_buckets[d]) for d in distinct_dates]
        trend_status, volatility = self._compute_trend_and_volatility(daily_date_vals)

        price_unit = str(rows[0].get("price_unit") or "INR/quintal")
        raw_source = str(rows[0].get("source_name") or "data.gov.in AGMARKNET")
        source_dataset_id = str(rows[0].get("source_dataset_id") or "")

        distinct_dates_count = len(distinct_dates)
        distinct_months_count = len(monthly_prices)
        volatility_available = distinct_dates_count >= 2
        eff_total = total_observations if total_observations is not None else len(rows)
        returned_count = len(rows)
        has_more = (offset + returned_count) < eff_total

        variety_desc = f"{selected_variety or 'Standard'} / {selected_grade or 'Standard'}"

        if is_state_aggregate:
            classification = DataClassification.ESTIMATED_VALUE
            provenance_status = "estimated_state_aggregate"
            effective_market_label = f"{state_name} State Aggregate (requested: {market_label})"
            source_name = f"AgroPulse Verified State Aggregate ({state_name})"
            disclaimer = (
                f"Estimated Value — Exact mandi observation unavailable for {market_label}; "
                f"computed from {eff_total} verified record(s) across {state_name} ({earliest_date_str} to {latest_date_str})."
            )
        elif source_dataset_id != DATA_GOV_RESOURCE_HISTORICAL and latest_date == today:
            classification = DataClassification.LIVE_MARKET_PRICE
            provenance_status = "verified_real_data"
            effective_market_label = market_label
            source_name = raw_source
            disclaimer = (
                f"Verified market price observation from {raw_source} for {latest_date_str} "
                f"({variety_desc}, {eff_total} obs)."
            )
        else:
            classification = DataClassification.HISTORICAL_OBSERVATION
            provenance_status = "verified_real_data"
            effective_market_label = market_label
            source_name = raw_source
            note_multi = (
                f" Showing exact series {variety_desc} ({len(available_series)} variety/grade series exist at this mandi — no cross-variety averaging)."
                if series_disambiguation_required
                else f" Exact series: {variety_desc}."
            )
            disclaimer = (
                f"Historical Observation from {raw_source} ({earliest_date_str} to {latest_date_str}, "
                f"{eff_total} verified obs across {distinct_dates_count} arrival date(s)).{note_multi}"
            )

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
            "daily_series": daily_series,
            "monthly_aggregation_method": MONTHLY_AGGREGATION_METHOD,
            "data_classification": classification,
            "provenance_status": provenance_status,
            "is_verified_real_data": not is_state_aggregate,
            "price_unit": price_unit,
            "canonical_crop_id": canonical_crop_id,
            "canonical_market_id": canonical_market_id,
            "selected_variety": selected_variety,
            "selected_grade": selected_grade,
            "series_disambiguation_required": series_disambiguation_required,
            "available_series": available_series,
            "source_name": source_name,
            "as_of_date": latest_date_str,
            "earliest_date": earliest_date_str,
            "latest_date": latest_date_str,
            "is_synthetic": False,
            "disclaimer": disclaimer,
            "exact_mandi_available": not is_state_aggregate,
            "is_state_aggregate": is_state_aggregate,
            "state_aggregate_available": True,
            "observation_count": eff_total,
            "total_observations": eff_total,
            "returned_observations": returned_count,
            "limit": limit,
            "offset": offset,
            "has_more": has_more,
            "distinct_dates_count": distinct_dates_count,
            "distinct_months_count": distinct_months_count,
            "demand_available": False,
            "volatility_available": volatility_available,
        }

    def _build_no_data_response(
        self,
        *,
        crop_display: str,
        market_label: str,
        canonical_crop_id: Optional[str],
        canonical_market_id: Optional[str],
        state_name: str,
        has_state_agg: bool,
        state_rows_count: int,
        selected_variety: Optional[str],
        selected_grade: Optional[str],
        available_series: List[dict],
        limit: int,
        offset: int,
        custom_disclaimer: Optional[str] = None,
    ) -> dict:
        if custom_disclaimer:
            disclaimer = custom_disclaimer
        elif available_series and (selected_variety is not None or selected_grade is not None):
            disclaimer = (
                f"No verified AGMARKNET observations match variety='{selected_variety or ''}' / "
                f"grade='{selected_grade or ''}' for {crop_display} at {market_label}. "
                f"Select one of the {len(available_series)} available variety/grade series."
            )
        else:
            disclaimer = (
                f"No verified AGMARKNET observations exist for {crop_display} at {market_label}."
                + (
                    f" An estimated {state_name} state aggregate ({state_rows_count} record(s)) can be viewed separately."
                    if has_state_agg
                    else ""
                )
            )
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
            "daily_series": [],
            "monthly_aggregation_method": MONTHLY_AGGREGATION_METHOD,
            "data_classification": DataClassification.HISTORICAL_OBSERVATION,
            "provenance_status": "no_verified_market_data",
            "is_verified_real_data": False,
            "price_unit": "INR/quintal",
            "canonical_crop_id": canonical_crop_id,
            "canonical_market_id": canonical_market_id,
            "selected_variety": selected_variety,
            "selected_grade": selected_grade,
            "series_disambiguation_required": len(available_series) > 1,
            "available_series": available_series,
            "source_name": "data.gov.in AGMARKNET",
            "as_of_date": None,
            "earliest_date": None,
            "latest_date": None,
            "is_synthetic": False,
            "disclaimer": disclaimer,
            "exact_mandi_available": False,
            "is_state_aggregate": False,
            "state_aggregate_available": has_state_agg,
            "observation_count": 0,
            "total_observations": 0,
            "returned_observations": 0,
            "limit": limit,
            "offset": offset,
            "has_more": False,
            "distinct_dates_count": 0,
            "distinct_months_count": 0,
            "demand_available": False,
            "volatility_available": False,
        }

    def get_market_price(
        self,
        *,
        crop: str = "Rice",
        country: str = "India",
        state: str = "Telangana",
        district: str = "Hyderabad",
        market: str = "Bowenpally Market",
        canonical_market_id: Optional[str] = None,
        variety: Optional[str] = None,
        grade: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        limit: int = 500,
        offset: int = 0,
        reference_date: Optional[date] = None,
        allow_state_aggregate: bool = True,
        allow_synthetic_fallback: bool = True,
    ) -> dict:
        if limit < 1 or limit > 1000:
            raise ValueError("limit must be between 1 and 1000.")
        if offset < 0:
            raise ValueError("offset must be >= 0.")

        clean_from = date_from.strip() if isinstance(date_from, str) and date_from.strip() else None
        clean_to = date_to.strip() if isinstance(date_to, str) and date_to.strip() else None
        if clean_from:
            try:
                parsed_from = date.fromisoformat(clean_from)
            except ValueError:
                raise ValueError(f"Invalid date_from {clean_from!r}; expected ISO YYYY-MM-DD.")
        else:
            parsed_from = None
        if clean_to:
            try:
                parsed_to = date.fromisoformat(clean_to)
            except ValueError:
                raise ValueError(f"Invalid date_to {clean_to!r}; expected ISO YYYY-MM-DD.")
        else:
            parsed_to = None
        if parsed_from and parsed_to and parsed_from > parsed_to:
            raise ValueError("date_from must be less than or equal to date_to.")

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
        resolved_market_id = (
            canonical_market_id.strip()
            if isinstance(canonical_market_id, str) and canonical_market_id.strip()
            else (mandi_match.mandi.market_id if mandi_match.mandi else None)
        )
        market_label = f"{market}, {district}" if market and district else market or district or "Central APMC"

        if country.strip().lower() in {"india", ""}:
            commodity_names = (
                list(canonical_crop.aliases) + list(canonical_crop.official_agmarknet_names)
                if canonical_crop
                else [crop.strip()]
            )
            # Discover exact variety/grade series at this mandi before applying LIMIT so series are never mixed
            variants = self.repository.get_exact_series_variants(
                state=state.strip(),
                district=district.strip(),
                market=market.strip(),
                canonical_crop_id=canonical_crop_id,
                commodity_names=commodity_names,
                canonical_market_id=resolved_market_id,
                date_from=clean_from,
                date_to=clean_to,
            )

            if variants:
                caller_specified_series = variety is not None or grade is not None
                if caller_specified_series:
                    eff_variety = variety.strip() if variety is not None else None
                    eff_grade = grade.strip() if grade is not None else None
                    disambig_required = False
                else:
                    eff_variety = str(variants[0]["variety"])
                    eff_grade = str(variants[0]["grade"])
                    disambig_required = len(variants) > 1

                total_obs = self.repository.count_exact_market_observations(
                    state=state.strip(),
                    district=district.strip(),
                    market=market.strip(),
                    canonical_crop_id=canonical_crop_id,
                    commodity_names=commodity_names,
                    canonical_market_id=resolved_market_id,
                    variety=eff_variety,
                    grade=eff_grade,
                    date_from=clean_from,
                    date_to=clean_to,
                )
                exact_rows = self.repository.get_exact_market_observations(
                    state=state.strip(),
                    district=district.strip(),
                    market=market.strip(),
                    canonical_crop_id=canonical_crop_id,
                    commodity_names=commodity_names,
                    canonical_market_id=resolved_market_id,
                    variety=eff_variety,
                    grade=eff_grade,
                    date_from=clean_from,
                    date_to=clean_to,
                    limit=limit,
                    offset=offset,
                )
                if exact_rows:
                    resolved_var = str(exact_rows[0].get("variety") or "")
                    resolved_grade = str(exact_rows[0].get("grade") or "")
                    return self._build_verified_response(
                        rows=exact_rows,
                        crop_display=crop_display,
                        market_label=market_label,
                        canonical_crop_id=canonical_crop_id,
                        canonical_market_id=resolved_market_id,
                        is_state_aggregate=False,
                        state_name=state.strip(),
                        reference_date=reference_date,
                        selected_variety=resolved_var,
                        selected_grade=resolved_grade,
                        available_series=variants,
                        series_disambiguation_required=disambig_required,
                        total_observations=total_obs,
                        limit=limit,
                        offset=offset,
                    )

                if caller_specified_series:
                    return self._build_no_data_response(
                        crop_display=crop_display,
                        market_label=market_label,
                        canonical_crop_id=canonical_crop_id,
                        canonical_market_id=resolved_market_id,
                        state_name=state.strip(),
                        has_state_agg=False,
                        state_rows_count=0,
                        selected_variety=eff_variety,
                        selected_grade=eff_grade,
                        available_series=variants,
                        limit=limit,
                        offset=offset,
                    )

            # 3. Clearly labeled estimated aggregate from verified observations in the same state
            state_rows = (
                self.repository.get_state_observations(
                    state=state.strip(),
                    canonical_crop_id=canonical_crop_id,
                    commodity_names=commodity_names,
                    date_from=clean_from,
                    date_to=clean_to,
                    limit=limit,
                    offset=offset,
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
                    canonical_market_id=resolved_market_id,
                    is_state_aggregate=True,
                    state_name=state.strip(),
                    reference_date=reference_date,
                    selected_variety=str(state_rows[0].get("variety") or ""),
                    selected_grade=str(state_rows[0].get("grade") or ""),
                    available_series=[],
                    series_disambiguation_required=False,
                    total_observations=len(state_rows),
                    limit=limit,
                    offset=offset,
                )

            if not allow_synthetic_fallback:
                return self._build_no_data_response(
                    crop_display=crop_display,
                    market_label=market_label,
                    canonical_crop_id=canonical_crop_id,
                    canonical_market_id=resolved_market_id,
                    state_name=state.strip(),
                    has_state_agg=bool(state_rows),
                    state_rows_count=len(state_rows),
                    selected_variety=variety,
                    selected_grade=grade,
                    available_series=variants,
                    limit=limit,
                    offset=offset,
                )

        if not allow_synthetic_fallback:
            return self._build_no_data_response(
                crop_display=crop_display,
                market_label=market_label,
                canonical_crop_id=canonical_crop_id,
                canonical_market_id=resolved_market_id,
                state_name=state.strip(),
                has_state_agg=False,
                state_rows_count=0,
                selected_variety=variety,
                selected_grade=grade,
                available_series=[],
                limit=limit,
                offset=offset,
                custom_disclaimer=f"No verified official market price observations exist for {crop_display} at {market_label}, {country}.",
            )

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
            canonical_market_id=resolved_market_id,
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
            "daily_series": [],
            "monthly_aggregation_method": None,
            "data_classification": DataClassification.SYNTHETIC_DEMO_DATA,
            "provenance_status": "synthetic",
            "is_verified_real_data": False,
            "price_unit": "INR/quintal",
            "canonical_crop_id": canonical_crop_id,
            "canonical_market_id": canonical_market_id,
            "selected_variety": None,
            "selected_grade": None,
            "series_disambiguation_required": False,
            "available_series": [],
            "source_name": "AgroPulse Formulaic Market Simulator",
            "as_of_date": None,
            "earliest_date": None,
            "latest_date": None,
            "is_synthetic": True,
            "disclaimer": SYNTHETIC_MARKET_DISCLAIMER,
        }


market_price_service = MarketPriceService()
