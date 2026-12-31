"""
Phase 2 Stage 2.7 Workstream 1 — Deterministic Agricultural Context Assembly Engine.

Retrieves and normalizes strictly permitted evidence from existing AgroPulse-AI stores:
- Market observations & statistical forecasts (read-only SQLite, exact series isolation, zero synthetic fallback)
- Live Open-Meteo vs gridded NASA POWER climatology (strictly separated; synthetic weather rejected)
- Canonical Crop & Mandi Registries
- User-entered Soil Health Card & nutrient carrier calculations (zero fabricated lab values)
- User-entered Farm Economics calculations via `farm_economics_service.calculate_farm_economics`
- Verified Stage 2.6 scheme/helpline references & unavailable rural directory disclosures

All optional consent scopes default to False and are ignored completely unless consented.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
import inspect
import json
import re
from typing import Any, Awaitable, Callable, Dict, List, Optional, Set, Tuple

from schemas.grounded_assistant import (
    EconomicsContextInput,
    GroundedChatRequest,
    SoilContextInput,
    UnknownGapItem,
    UserInputAndDerivedItem,
    VerifiedDataFact,
)
from services.assistant_safety import (
    CURATED_RURAL_REFERENCES,
    PMFBY_STATUTORY_CAPS,
    STAGE_2_6_REFERENCE_VERIFICATION_DATE,
    UNAVAILABLE_RURAL_DIRECTORIES,
    redact_pii,
    sanitize_untrusted_text,
)
from services.farm_economics_service import (
    CostLineItem,
    FarmDetailsInput,
    FarmEconomicsScenarioInput,
    RevenueAssumptionInput,
    SensitivityAssumptionsInput,
    YieldProductionInput,
    calculate_farm_economics,
)

# Nutrient / Soil Health Card carrier constants aligned with Stage 2.5 Crop & Soil domain engine
UREA_N_FRACTION = 0.46
SSP_P2O5_FRACTION = 0.16
DAP_N_FRACTION = 0.18
DAP_P2O5_FRACTION = 0.46
MOP_K2O_FRACTION = 0.60
ELEMENTAL_P_TO_P2O5 = 2.2914
ELEMENTAL_K_TO_K2O = 1.2046
ACRE_TO_HECTARE = 0.404686

MAX_CONTEXT_CHAR_BUDGET = 5500
FRESHNESS_STALE_DAYS = 30
_NUMBER_TOKEN_RE = re.compile(r"\d+(?:,\d+)*(?:\.\d+)?")


@dataclass
class AssembledGroundedContext:
    sanitized_question: str
    pii_redacted_count: int
    consent_scopes_used: List[str] = field(default_factory=list)
    consent_scopes_excluded: List[str] = field(default_factory=list)
    verified_data: List[VerifiedDataFact] = field(default_factory=list)
    user_inputs_and_derived: List[UserInputAndDerivedItem] = field(default_factory=list)
    unknown_gaps: List[UnknownGapItem] = field(default_factory=list)
    as_of_dates: Dict[str, str] = field(default_factory=dict)
    allowed_urls: Set[str] = field(default_factory=set)
    allowed_numeric_tokens: Set[str] = field(default_factory=set)
    serialized_prompt_context: str = ""
    context_char_count: int = 0
    grounding_mode: str = "no_evidence_fallback"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _days_between_iso(date_str: Optional[str]) -> Optional[int]:
    if not date_str:
        return None
    try:
        parsed = date.fromisoformat(str(date_str)[:10])
        return (date.today() - parsed).days
    except ValueError:
        return None


def _collect_numeric_tokens(text: Optional[str], out: Set[str]) -> None:
    if not text:
        return
    for tok in _NUMBER_TOKEN_RE.findall(str(text)):
        clean = tok.replace(",", "")
        out.add(clean)
        try:
            out.add(str(int(round(float(clean)))))
        except ValueError:
            pass


class AssistantContextAssembler:
    """Deterministic builder converting consented scope inputs + local stores into verified evidence."""

    def __init__(
        self,
        *,
        market_price_service: Any,
        statistical_forecast_service: Any,
        external_data_repository: Any,
        crop_registry: Any,
        mandi_registry: Any,
        weather_fetcher: Callable[..., Awaitable[dict]] | Callable[..., dict],
        economics_calculator: Callable[[FarmEconomicsScenarioInput], Dict[str, Any]] = calculate_farm_economics,
    ) -> None:
        self.market_price_service = market_price_service
        self.statistical_forecast_service = statistical_forecast_service
        self.external_data_repository = external_data_repository
        self.crop_registry = crop_registry
        self.mandi_registry = mandi_registry
        self.weather_fetcher = weather_fetcher
        self.economics_calculator = economics_calculator

    async def assemble(self, req: GroundedChatRequest) -> AssembledGroundedContext:
        clean_q = sanitize_untrusted_text(req.question, max_len=2000)
        redacted_q, q_redactions = redact_pii(clean_q)

        consent_map = req.consent.model_dump()
        used_scopes = [k for k, v in consent_map.items() if v is True]
        excluded_scopes = [k for k, v in consent_map.items() if v is False]

        ctx = AssembledGroundedContext(
            sanitized_question=redacted_q,
            pii_redacted_count=q_redactions,
            consent_scopes_used=used_scopes,
            consent_scopes_excluded=excluded_scopes,
        )
        retrieved_at = _utc_now_iso()

        resolved_crop_id: Optional[str] = None
        resolved_crop_name: Optional[str] = None
        resolved_variety: Optional[str] = None
        resolved_grade: Optional[str] = None

        resolved_country = "India"
        resolved_state: Optional[str] = None
        resolved_district: Optional[str] = None
        resolved_market_name: Optional[str] = None
        resolved_market_id: Optional[str] = None
        resolved_lat: Optional[float] = None
        resolved_lng: Optional[float] = None

        # 1. Crop Context (strictly gated)
        if req.consent.crop_context:
            if req.crop and sanitize_untrusted_text(req.crop.crop_name, max_len=80):
                raw_crop = sanitize_untrusted_text(req.crop.crop_name, max_len=80)
                resolved_variety = sanitize_untrusted_text(req.crop.variety, max_len=80) or None
                resolved_grade = sanitize_untrusted_text(req.crop.grade, max_len=80) or None
                canonical = self.crop_registry.resolve_crop(raw_crop)
                if canonical is not None:
                    resolved_crop_id = canonical.crop_id
                    resolved_crop_name = canonical.display_name
                    ctx.verified_data.append(
                        VerifiedDataFact(
                            fact_id="crop_registry_1",
                            category="crop_registry",
                            label=f"Canonical Crop: {canonical.display_name}",
                            value=f"{canonical.category} | Season: {canonical.season} | Classification: {canonical.classification}",
                            unit=canonical.price_unit,
                            source_name="AgroPulse Canonical Crop Registry",
                            source_type="curated_local_registry",
                            source_reference=canonical.provenance,
                            retrieved_at=retrieved_at,
                            geographic_scope="Canonical Taxonomic Catalog (198 crops)",
                            verification_status="VERIFIED_OFFICIAL" if canonical.classification == "VERIFIED_CROP" else "NEEDS_REVIEW",
                            data_classification=canonical.classification,
                        )
                    )
                else:
                    resolved_crop_name = raw_crop
                    ctx.unknown_gaps.append(
                        UnknownGapItem(
                            gap_id="gap_crop_unmapped",
                            category="crop_registry",
                            reason=f"Crop '{raw_crop}' did not map to a verified canonical entry in AgroPulse Crop Registry.",
                            status="MISSING_RECORDS",
                            next_step="Verify spelling or check Crop & Soil Intelligence (/crop-soil) for mapped crop names.",
                        )
                    )
            else:
                ctx.unknown_gaps.append(
                    UnknownGapItem(
                        gap_id="gap_crop_input_missing",
                        category="crop_registry",
                        reason="Crop context consent was enabled, but no crop name was supplied.",
                        status="MISSING_USER_INPUT",
                        next_step="Provide a crop name or keep crop context unselected for general agronomic guidance.",
                    )
                )

        # 2. Location Context (strictly gated; minimum district/mandi granularity only)
        if req.consent.location_context:
            loc = req.location
            has_loc_val = bool(
                loc and any(
                    sanitize_untrusted_text(getattr(loc, f), max_len=120)
                    for f in ("state", "district", "market_name", "canonical_market_id")
                )
            )
            if loc and has_loc_val:
                resolved_country = sanitize_untrusted_text(loc.country, max_len=60) or "India"
                resolved_state = sanitize_untrusted_text(loc.state, max_len=80) or None
                resolved_district = sanitize_untrusted_text(loc.district, max_len=80) or None
                resolved_market_name = sanitize_untrusted_text(loc.market_name, max_len=120) or None
                resolved_market_id = sanitize_untrusted_text(loc.canonical_market_id, max_len=120) or None

                mandi_match = self.mandi_registry.resolve_mandi(
                    country=resolved_country,
                    state=resolved_state or "",
                    district=resolved_district or "",
                    market=resolved_market_name or "",
                )
                matched_mandi = getattr(mandi_match, "mandi", None)
                if matched_mandi is not None:
                    resolved_market_id = resolved_market_id or getattr(matched_mandi, "market_id", None)
                    resolved_state = resolved_state or getattr(matched_mandi, "state", None)
                    resolved_district = resolved_district or getattr(matched_mandi, "district", None)
                    resolved_market_name = resolved_market_name or getattr(matched_mandi, "market_name", None)
                    if resolved_market_id:
                        verified_geo = self.external_data_repository.get_market_with_verified_coords(resolved_market_id)
                        if verified_geo:
                            resolved_lat = verified_geo.get("lat")
                            resolved_lng = verified_geo.get("lng")
                elif resolved_market_id:
                    verified_geo = self.external_data_repository.get_market_with_verified_coords(resolved_market_id)
                    if verified_geo:
                        resolved_lat = verified_geo.get("lat")
                        resolved_lng = verified_geo.get("lng")
                        resolved_state = resolved_state or verified_geo.get("admin_level_1")
                        resolved_district = resolved_district or verified_geo.get("admin_level_2")
                        resolved_market_name = resolved_market_name or verified_geo.get("market_name")
            else:
                ctx.unknown_gaps.append(
                    UnknownGapItem(
                        gap_id="gap_location_input_missing",
                        category="location",
                        reason="Location context consent was enabled, but no state, district, or mandi was provided.",
                        status="MISSING_USER_INPUT",
                        next_step="Specify a state/district or market yard for regional prices and weather.",
                    )
                )

        # 3. Market Intelligence + Statistical Forecasts + Int'l Benchmarks (strictly gated)
        if req.consent.market_context:
            await self._assemble_market_context(
                ctx=ctx,
                retrieved_at=retrieved_at,
                crop_consented=req.consent.crop_context,
                location_consented=req.consent.location_context,
                crop_name=resolved_crop_name,
                crop_id=resolved_crop_id,
                variety=resolved_variety,
                grade=resolved_grade,
                country=resolved_country,
                state=resolved_state,
                district=resolved_district,
                market_name=resolved_market_name,
                market_id=resolved_market_id,
            )

        # 4. Weather & Climate Context (strictly gated; Open-Meteo vs NASA POWER separated)
        if req.consent.weather_context:
            await self._assemble_weather_context(
                ctx=ctx,
                retrieved_at=retrieved_at,
                location_consented=req.consent.location_context,
                district=resolved_district or resolved_state or resolved_market_name,
                market_id=resolved_market_id,
                lat=resolved_lat,
                lng=resolved_lng,
            )

        # 5. Soil Health Card & Nutrient Math (strictly user-entered + deterministic; zero lab claims)
        if req.consent.soil_context:
            self._assemble_soil_context(ctx=ctx, soil=req.soil)

        # 6. Farm Economics (strictly user assumptions + deterministic `calculate_farm_economics`)
        if req.consent.economics_context:
            self._assemble_economics_context(
                ctx=ctx,
                econ=req.economics,
                crop_name=resolved_crop_name if req.consent.crop_context else None,
            )

        # 7. Rural Services & Government Scheme References (Stage 2.6 aligned + directory warnings)
        if req.consent.scheme_context:
            self._assemble_scheme_context(ctx=ctx, question=redacted_q, retrieved_at=retrieved_at)

        # If no evidence was found at all, record explicit gap so response stays grounded
        if not ctx.verified_data and not ctx.user_inputs_and_derived:
            if not ctx.consent_scopes_used:
                ctx.unknown_gaps.append(
                    UnknownGapItem(
                        gap_id="gap_no_consented_context",
                        category="consent",
                        reason="All optional agricultural context scopes remained disabled (default privacy boundary).",
                        status="UNCONSENTED_SCOPE",
                        next_step="Enable specific context toggles (crop, location, weather, market, soil, economics, or schemes) for data-backed answers.",
                    )
                )

        self._finalize_prompt_package(ctx)
        return ctx

    async def _assemble_market_context(
        self,
        *,
        ctx: AssembledGroundedContext,
        retrieved_at: str,
        crop_consented: bool,
        location_consented: bool,
        crop_name: Optional[str],
        crop_id: Optional[str],
        variety: Optional[str],
        grade: Optional[str],
        country: str,
        state: Optional[str],
        district: Optional[str],
        market_name: Optional[str],
        market_id: Optional[str],
    ) -> None:
        if not crop_consented or not crop_name:
            ctx.unknown_gaps.append(
                UnknownGapItem(
                    gap_id="gap_market_requires_crop",
                    category="market_price",
                    reason="Verified AGMARKNET price lookup requires an explicit consented crop selection.",
                    status="MISSING_USER_INPUT" if crop_consented else "UNCONSENTED_SCOPE",
                    next_step="Enable crop context and choose a commodity, or browse /markets.",
                )
            )
            return

        if location_consented and (market_name or district or state or market_id):
            try:
                mkt_resp = self.market_price_service.get_market_price(
                    crop=crop_name,
                    country=country,
                    state=state or "",
                    district=district or "",
                    market=market_name or "",
                    canonical_market_id=market_id,
                    variety=variety,
                    grade=grade,
                    limit=30,
                    allow_state_aggregate=False,
                    allow_synthetic_fallback=False,
                )
            except Exception:
                mkt_resp = {"is_verified_real_data": False, "provenance_status": "lookup_error"}

            if mkt_resp.get("is_verified_real_data") and float(mkt_resp.get("price_per_quintal") or 0) > 0:
                latest_d = mkt_resp.get("latest_date") or mkt_resp.get("as_of_date")
                age_days = _days_between_iso(latest_d)
                is_fresh = age_days is not None and age_days <= FRESHNESS_STALE_DAYS
                sel_var = mkt_resp.get("selected_variety") or "Unspecified"
                sel_grade = mkt_resp.get("selected_grade") or "Unspecified"
                scope_label = str(mkt_resp.get("market") or market_name or district or state or "Specified Mandi")

                ctx.verified_data.append(
                    VerifiedDataFact(
                        fact_id="market_price_exact_1",
                        category="market_price",
                        label=f"{mkt_resp.get('crop', crop_name)} Modal Price ({scope_label})",
                        value=(
                            f"{float(mkt_resp['price_per_quintal']):,.2f} {mkt_resp.get('price_unit', 'INR/quintal')} "
                            f"(Range {float(mkt_resp.get('lowest_price_inr', 0)):,.2f}–{float(mkt_resp.get('highest_price_inr', 0)):,.2f}; "
                            f"Trend: {mkt_resp.get('trend', 'Unavailable')}; Obs: {mkt_resp.get('observation_count', 0)})"
                        ),
                        unit=str(mkt_resp.get("price_unit") or "INR/quintal"),
                        source_name=str(mkt_resp.get("source_name") or "data.gov.in AGMARKNET"),
                        source_type="sqlite_curated_market_observations",
                        source_reference=str(mkt_resp.get("canonical_market_id") or market_id or "agropulse_market.db"),
                        observed_at=str(latest_d) if latest_d else None,
                        retrieved_at=retrieved_at,
                        as_of_date=str(latest_d) if latest_d else None,
                        geographic_scope=scope_label,
                        verification_status="VERIFIED_OFFICIAL",
                        variety=str(sel_var),
                        grade=str(sel_grade),
                        data_classification=str(getattr(mkt_resp.get("data_classification"), "value", mkt_resp.get("data_classification"))),
                        is_fresh=is_fresh,
                    )
                )
                if latest_d:
                    ctx.as_of_dates["agmarknet_market"] = str(latest_d)
                if age_days is not None and age_days > FRESHNESS_STALE_DAYS:
                    ctx.unknown_gaps.append(
                        UnknownGapItem(
                            gap_id="gap_market_stale",
                            category="market_price",
                            reason=f"Latest verified AGMARKNET observation for {scope_label} is {age_days} days old ({latest_d}).",
                            status="STALE_DATA",
                            next_step="Treat price as historical reference and confirm current day rates directly at the mandi or e-NAM.",
                        )
                    )
                if mkt_resp.get("series_disambiguation_required"):
                    ctx.unknown_gaps.append(
                        UnknownGapItem(
                            gap_id="gap_market_series_disambiguation",
                            category="market_price",
                            reason="Multiple distinct variety/grade series exist at this market; only the primary series is shown without blending.",
                            status="INSUFFICIENT_COVERAGE",
                            next_step="Specify exact variety and grade (or inspect all series in /markets).",
                        )
                    )
            else:
                # Check read-only recommended verified series for matching state/district without blending
                matched_district_series: List[dict] = []
                try:
                    rec = self.market_price_service.repository.get_recommended_series(
                        crops=self.crop_registry,
                        crop=crop_name,
                        limit=20,
                    )
                    candidates = rec.get("series") or rec.get("recommended_series") or []
                    dist_norm = (district or "").strip().lower()
                    state_norm = (state or "").strip().lower()
                    for item in candidates:
                        i_dist = str(item.get("district") or "").strip().lower()
                        i_state = str(item.get("state") or "").strip().lower()
                        if dist_norm and i_dist == dist_norm and (not state_norm or i_state == state_norm):
                            matched_district_series.append(item)
                except Exception:
                    matched_district_series = []

                if matched_district_series:
                    top_d = matched_district_series[0]
                    d_mkt = str(top_d.get("market") or district)
                    d_date = str(top_d.get("latest_arrival_date") or "")
                    d_age = _days_between_iso(d_date)
                    ctx.verified_data.append(
                        VerifiedDataFact(
                            fact_id="market_price_district_series_1",
                            category="market_price",
                            label=f"{top_d.get('commodity', crop_name)} Modal Price ({d_mkt}, {top_d.get('district')})",
                            value=(
                                f"{float(top_d.get('latest_modal_price') or 0):,.2f} INR/quintal "
                                f"(Latest date: {d_date}; Obs: {top_d.get('observation_count', 0)})"
                            ),
                            unit="INR/quintal",
                            source_name="data.gov.in AGMARKNET",
                            source_type="sqlite_curated_market_observations",
                            source_reference=str(top_d.get("canonical_market_id") or "agropulse_market.db"),
                            observed_at=d_date or None,
                            retrieved_at=retrieved_at,
                            as_of_date=d_date or None,
                            geographic_scope=f"{d_mkt}, {top_d.get('district')}, {top_d.get('state')}",
                            verification_status="VERIFIED_OFFICIAL",
                            variety=top_d.get("variety"),
                            grade=top_d.get("grade"),
                            is_fresh=(d_age is not None and d_age <= FRESHNESS_STALE_DAYS),
                        )
                    )
                    if d_date:
                        ctx.as_of_dates["agmarknet_market"] = d_date
                    if not mkt_resp.get("canonical_market_id") and top_d.get("canonical_market_id"):
                        mkt_resp["canonical_market_id"] = top_d.get("canonical_market_id")
                    if not mkt_resp.get("canonical_crop_id") and top_d.get("canonical_crop_id"):
                        mkt_resp["canonical_crop_id"] = top_d.get("canonical_crop_id")
                    if len(matched_district_series) > 1:
                        ctx.unknown_gaps.append(
                            UnknownGapItem(
                                gap_id="gap_market_series_disambiguation",
                                category="market_price",
                                reason=f"Multiple verified series exist inside {district}; showing top populated series without blending varieties/grades.",
                                status="INSUFFICIENT_COVERAGE",
                                next_step="Specify exact APMC yard, variety, and grade or compare all series in /markets.",
                            )
                        )
                else:
                    ctx.unknown_gaps.append(
                        UnknownGapItem(
                            gap_id="gap_market_no_exact_series",
                            category="market_price",
                            reason=f"No verified AGMARKNET observations matched exact {crop_name} at {market_name or district or state}.",
                            status="MISSING_RECORDS",
                            next_step="Check top verified markets for this commodity on /markets or /markets/compare.",
                        )
                    )

            # Statistical Forecast (only when both canonical IDs resolve cleanly)
            eff_mkt_id = mkt_resp.get("canonical_market_id") or market_id
            eff_crop_id = mkt_resp.get("canonical_crop_id") or crop_id
            eff_var = variety if variety is not None else mkt_resp.get("selected_variety")
            eff_grd = grade if grade is not None else mkt_resp.get("selected_grade")
            if eff_mkt_id and eff_crop_id:
                try:
                    fc = self.statistical_forecast_service.get_series_forecasts(
                        market_id=str(eff_mkt_id),
                        crop_id=str(eff_crop_id),
                        variety=str(eff_var) if eff_var is not None else None,
                        grade=str(eff_grd) if eff_grd is not None else None,
                    )
                    forecasts_map = fc.get("forecasts") or {}
                    eligible_entries = [
                        (h_key, h_val)
                        for h_key, h_val in forecasts_map.items()
                        if isinstance(h_val, dict) and h_val.get("status") == "FORECAST_AVAILABLE"
                    ]
                    if eligible_entries:
                        h_key, top_fc = eligible_entries[0]
                        src_prov = fc.get("source_provenance") or top_fc.get("source_provenance") or {}
                        curr = str(src_prov.get("currency") or "INR")
                        low_b = top_fc.get("prediction_interval_lower")
                        high_b = top_fc.get("prediction_interval_upper")
                        band_str = (
                            f"80% empirical band: {low_b:,.2f}–{high_b:,.2f}"
                            if low_b is not None and high_b is not None
                            else f"Interval status: {top_fc.get('prediction_interval_status', 'UNAVAILABLE')}"
                        )
                        ctx.verified_data.append(
                            VerifiedDataFact(
                                fact_id="stat_forecast_1",
                                category="statistical_forecast",
                                label=f"Statistical Walk-Forward Forecast ({h_key}, {top_fc.get('selected_method')})",
                                value=(
                                    f"Point estimate {float(top_fc.get('forecast_value') or 0):,.2f} {curr}/qtl "
                                    f"({band_str}; Selection: {top_fc.get('selection_status')})"
                                ),
                                unit=f"{curr}/quintal",
                                source_name="AgroPulse Causal Walk-Forward Statistical Engine",
                                source_type="derived_statistical_baseline",
                                source_reference=str(eff_mkt_id),
                                as_of_date=str(src_prov.get("latest_observation_date") or ""),
                                retrieved_at=retrieved_at,
                                geographic_scope=str(fc.get("market_name") or eff_mkt_id),
                                verification_status="VERIFIED_OFFICIAL",
                                variety=fc.get("variety"),
                                grade=fc.get("grade"),
                            )
                        )
                    else:
                        ctx.unknown_gaps.append(
                            UnknownGapItem(
                                gap_id="gap_stat_forecast_ineligible",
                                category="statistical_forecast",
                                reason="Exact series has insufficient contiguous walk-forward observations (<50 dense points) for statistical baseline forecasts.",
                                status="INSUFFICIENT_COVERAGE",
                                next_step="Use /forecasts to review series eligibility rules.",
                            )
                        )
                except Exception:
                    pass
        else:
            # Location not consented or absent: summarize crop-level AGMARKNET coverage without leaking location
            rec = self.market_price_service.repository.get_recommended_series(
                crops=self.crop_registry,
                crop=crop_name,
                limit=3,
            )
            series_list = rec.get("series") or rec.get("recommended_series") or []
            if series_list:
                top_s = series_list[0]
                ctx.verified_data.append(
                    VerifiedDataFact(
                        fact_id="market_coverage_top_1",
                        category="market_price",
                        label=f"Verified AGMARKNET Coverage for {crop_name}",
                        value=(
                            f"Top populated series: {top_s.get('market')} ({top_s.get('state')}) — "
                            f"Latest modal ₹{top_s.get('latest_modal_price')}/qtl across {top_s.get('observation_count')} obs"
                        ),
                        unit="INR/quintal",
                        source_name="data.gov.in AGMARKNET",
                        source_type="sqlite_curated_market_observations",
                        source_reference=str(top_s.get("canonical_market_id") or "agropulse_market.db"),
                        as_of_date=str(top_s.get("latest_arrival_date") or ""),
                        retrieved_at=retrieved_at,
                        geographic_scope=f"{top_s.get('market')}, {top_s.get('state')}",
                        verification_status="VERIFIED_OFFICIAL",
                        variety=top_s.get("variety"),
                        grade=top_s.get("grade"),
                    )
                )
            else:
                ctx.unknown_gaps.append(
                    UnknownGapItem(
                        gap_id="gap_market_crop_unavailable",
                        category="market_price",
                        reason=f"No verified AGMARKNET price series found for '{crop_name}'.",
                        status="MISSING_RECORDS",
                        next_step="Explore all verified series in /markets or /explorer.",
                    )
                )

        # International benchmarks (native currency preserved)
        if crop_id:
            try:
                bench = self.external_data_repository.query_international_benchmarks(crop_id=crop_id, limit=1)
                items = bench.get("items") or []
                if items:
                    b = items[0]
                    ctx.verified_data.append(
                        VerifiedDataFact(
                            fact_id="intl_benchmark_1",
                            category="international_benchmark",
                            label=f"International Reference Benchmark ({b.get('original_product_name')})",
                            value=f"{b.get('price_value')} {b.get('currency')} ({b.get('measurement_unit')}) — Period {b.get('reference_period')}",
                            unit=f"{b.get('currency')} / {b.get('measurement_unit')}",
                            source_name=str(b.get("source_id") or "International Benchmark Archive"),
                            source_type="sqlite_international_commodity_benchmarks",
                            source_reference=b.get("source_url"),
                            observed_at=b.get("observation_end_date"),
                            as_of_date=b.get("observation_end_date"),
                            retrieved_at=retrieved_at,
                            geographic_scope=str(b.get("country_code") or b.get("market_name") or "International"),
                            verification_status="VERIFIED_OFFICIAL",
                            data_classification=str(b.get("data_classification") or "HISTORICAL_OBSERVATION"),
                        )
                    )
                    if b.get("source_url"):
                        ctx.allowed_urls.add(str(b["source_url"]))
            except Exception:
                pass

    async def _assemble_weather_context(
        self,
        *,
        ctx: AssembledGroundedContext,
        retrieved_at: str,
        location_consented: bool,
        district: Optional[str],
        market_id: Optional[str],
        lat: Optional[float],
        lng: Optional[float],
    ) -> None:
        if not location_consented or not district:
            ctx.unknown_gaps.append(
                UnknownGapItem(
                    gap_id="gap_weather_requires_location",
                    category="weather_live",
                    reason="Weather context requires location consent and a district or market region.",
                    status="MISSING_USER_INPUT" if location_consented else "UNCONSENTED_SCOPE",
                    next_step="Enable location consent with your district/market, or open /weather.",
                )
            )
            return

        # 4a. Live Open-Meteo (NEVER admit synthetic weather fallback into verified facts)
        wx_raw = self.weather_fetcher(district, lat=lat, lng=lng)
        wx = await wx_raw if inspect.isawaitable(wx_raw) else wx_raw
        if isinstance(wx, dict) and not wx.get("is_synthetic") and wx.get("forecast_status") == "LIVE_FORECAST":
            daily = wx.get("forecast_daily") or []
            next_rain = sum(float(d.get("precipitation_mm") or 0) for d in daily[:3] if isinstance(d, dict))
            ctx.verified_data.append(
                VerifiedDataFact(
                    fact_id="weather_live_1",
                    category="weather_live",
                    label=f"Open-Meteo Live Weather ({wx.get('location', district)})",
                    value=(
                        f"{wx.get('condition')}, Temp {wx.get('temperature')}°C, Humidity {wx.get('humidity')}%, "
                        f"Wind {wx.get('wind_speed')} km/h, Next-3d Precip Est {round(next_rain, 1)} mm"
                    ),
                    unit="°C / % / km/h / mm",
                    source_name="Open-Meteo External Weather API",
                    source_type="live_external_weather_api",
                    observed_at=str(wx.get("last_updated") or ""),
                    as_of_date=str(wx.get("as_of_date") or date.today().isoformat()),
                    retrieved_at=retrieved_at,
                    geographic_scope=(
                        f"{wx.get('location')} (coords {wx.get('resolved_latitude')}, {wx.get('resolved_longitude')}; "
                        f"source={wx.get('coordinate_source') or 'geocoder'})"
                    ),
                    verification_status="LIVE_EXTERNAL_FORECAST",
                    data_classification="LIVE_WEATHER",
                    is_direct_station_measurement=False,
                    is_fresh=True,
                )
            )
            ctx.as_of_dates["open_meteo_live"] = str(wx.get("as_of_date") or date.today().isoformat())
        else:
            ctx.unknown_gaps.append(
                UnknownGapItem(
                    gap_id="gap_open_meteo_unavailable",
                    category="weather_live",
                    reason=f"Live Open-Meteo weather forecast is currently unavailable for '{district}' (synthetic fallback withheld).",
                    status="UNAVAILABLE_INTEGRATION",
                    next_step="Retry /weather shortly or consult IMD district bulletins directly.",
                )
            )

        # 4b. NASA POWER Gridded Historical Archive (strictly separate from Open-Meteo & ground stations)
        if market_id:
            try:
                hist = self.external_data_repository.query_weather_history_series(market_id=market_id, limit=30)
                series = hist.get("daily_series") or []
                if series:
                    valid_temps = [float(pt["temp_avg_c"]) for pt in series if pt.get("temp_avg_c") is not None]
                    valid_rain = [float(pt["rainfall_mm"]) for pt in series if pt.get("rainfall_mm") is not None]
                    avg_t = round(sum(valid_temps) / len(valid_temps), 1) if valid_temps else None
                    tot_r = round(sum(valid_rain), 1) if valid_rain else None
                    ctx.verified_data.append(
                        VerifiedDataFact(
                            fact_id="climate_nasa_power_1",
                            category="climate_history",
                            label=f"NASA POWER Gridded Agroclimatology ({hist.get('market_name') or market_id})",
                            value=(
                                f"Recent {len(series)}-day gridded window ({hist.get('earliest_date')} to {hist.get('latest_date')}): "
                                f"Mean Temp {avg_t if avg_t is not None else 'N/A'}°C, Cumulative Precip {tot_r if tot_r is not None else 'N/A'} mm "
                                "[Gridded 0.5° satellite/reanalysis model — NOT a local mandi weather station]"
                            ),
                            unit="°C / mm",
                            source_name="NASA POWER Daily Agroclimatology",
                            source_type="sqlite_gridded_climate_archive",
                            source_reference=str(market_id),
                            observed_at=str(hist.get("latest_date") or ""),
                            as_of_date=str(hist.get("latest_date") or ""),
                            retrieved_at=retrieved_at,
                            geographic_scope=f"Grid cell anchored to {hist.get('market_name') or market_id}",
                            verification_status="GRIDDED_CLIMATOLOGY",
                            data_classification="GRIDDED_SATELLITE_AND_REANALYSIS_MODEL",
                            is_direct_station_measurement=False,
                        )
                    )
                    if hist.get("latest_date"):
                        ctx.as_of_dates["nasa_power_gridded"] = str(hist["latest_date"])
                else:
                    ctx.unknown_gaps.append(
                        UnknownGapItem(
                            gap_id="gap_nasa_power_no_anchor",
                            category="climate_history",
                            reason=f"Market '{market_id}' does not have an ingested NASA POWER historical climate archive.",
                            status="MISSING_RECORDS",
                            next_step="Open /climate-history to inspect the 7 verified NASA POWER anchor markets.",
                        )
                    )
            except Exception:
                pass

    def _assemble_soil_context(
        self,
        *,
        ctx: AssembledGroundedContext,
        soil: Optional[SoilContextInput],
    ) -> None:
        if soil is None:
            ctx.unknown_gaps.append(
                UnknownGapItem(
                    gap_id="gap_soil_input_missing",
                    category="soil",
                    reason="Soil context was consented, but no user-entered Soil Health Card or nutrient target values were provided.",
                    status="MISSING_USER_INPUT",
                    next_step="Enter your lab Soil Health Card values on /crop-soil or include them in soil context.",
                )
            )
            return

        disclosures = [
            "Strictly user-entered lab/field figures; AgroPulse-AI did not test your soil or verify lab NABL accreditation.",
            "Does not constitute an official fertilizer or agrochemical prescription.",
        ]
        added_any = False

        if soil.soil_ph is not None:
            added_any = True
            ph = float(soil.soil_ph)
            ph_band = "Acidic (<6.5)" if ph < 6.5 else ("Alkaline (>7.5)" if ph > 7.5 else "Neutral (6.5–7.5)")
            ctx.user_inputs_and_derived.append(
                UserInputAndDerivedItem(
                    item_id="soil_ph_user",
                    label="User-Entered Soil pH",
                    value=f"{ph:.2f} ({ph_band})",
                    unit="pH",
                    is_user_provided=True,
                    provenance_label="USER_ENTERED_DATA",
                    disclosures=disclosures,
                )
            )

        if soil.nitrogen_kg_ha is not None:
            added_any = True
            n_val = float(soil.nitrogen_kg_ha)
            n_band = "Low (<280)" if n_val < 280 else ("High (>560)" if n_val > 560 else "Medium (280–560)")
            ctx.user_inputs_and_derived.append(
                UserInputAndDerivedItem(
                    item_id="soil_n_user",
                    label="User-Entered Available Nitrogen (N)",
                    value=f"{n_val:.1f} ({n_band})",
                    unit="kg/ha",
                    is_user_provided=True,
                    provenance_label="USER_ENTERED_DATA",
                    disclosures=disclosures,
                )
            )

        if soil.phosphorus_value is not None:
            added_any = True
            p_raw = float(soil.phosphorus_value)
            p_elem = p_raw if soil.phosphorus_unit == "elemental_P_kg_ha" else p_raw / ELEMENTAL_P_TO_P2O5
            ctx.user_inputs_and_derived.append(
                UserInputAndDerivedItem(
                    item_id="soil_p_user",
                    label="User-Entered Soil Phosphorus",
                    value=f"{p_raw:.1f} {soil.phosphorus_unit} (~{p_elem:.1f} kg/ha elemental P)",
                    unit=soil.phosphorus_unit,
                    is_user_provided=True,
                    provenance_label="USER_ENTERED_DATA",
                    calculation_basis="Converted P2O5 to elemental P via factor 2.2914 when entered as P2O5.",
                    disclosures=disclosures,
                )
            )

        if soil.potassium_value is not None:
            added_any = True
            k_raw = float(soil.potassium_value)
            k_elem = k_raw if soil.potassium_unit == "elemental_K_kg_ha" else k_raw / ELEMENTAL_K_TO_K2O
            ctx.user_inputs_and_derived.append(
                UserInputAndDerivedItem(
                    item_id="soil_k_user",
                    label="User-Entered Soil Potassium",
                    value=f"{k_raw:.1f} {soil.potassium_unit} (~{k_elem:.1f} kg/ha elemental K)",
                    unit=soil.potassium_unit,
                    is_user_provided=True,
                    provenance_label="USER_ENTERED_DATA",
                    calculation_basis="Converted K2O to elemental K via factor 1.2046 when entered as K2O.",
                    disclosures=disclosures,
                )
            )

        # Deterministic fertilizer carrier math only when area + at least one target dose exist
        has_dose = any(v is not None for v in (soil.target_n_kg_ha, soil.target_p2o5_kg_ha, soil.target_k2o_kg_ha))
        if has_dose and soil.area_value is not None:
            added_any = True
            area_ha = float(soil.area_value) * (ACRE_TO_HECTARE if soil.area_unit == "acre" else 1.0)
            req_n = float(soil.target_n_kg_ha or 0.0) * area_ha
            req_p = float(soil.target_p2o5_kg_ha or 0.0) * area_ha
            req_k = float(soil.target_k2o_kg_ha or 0.0) * area_ha

            dap_kg = 0.0
            ssp_kg = 0.0
            dap_n_credit = 0.0
            if soil.phosphorus_source == "DAP_18_46" and req_p > 0:
                dap_kg = req_p / DAP_P2O5_FRACTION
                dap_n_credit = dap_kg * DAP_N_FRACTION
            elif req_p > 0:
                ssp_kg = req_p / SSP_P2O5_FRACTION
            rem_n = max(0.0, req_n - dap_n_credit)
            urea_kg = rem_n / UREA_N_FRACTION if rem_n > 0 else 0.0
            mop_kg = req_k / MOP_K2O_FRACTION if req_k > 0 else 0.0

            ctx.user_inputs_and_derived.append(
                UserInputAndDerivedItem(
                    item_id="soil_carrier_math",
                    label=f"Deterministic Nutrient Carrier Estimate ({area_ha:.2f} ha; {soil.phosphorus_source})",
                    value=(
                        f"Urea: {urea_kg:.1f} kg | "
                        + (f"DAP (18-46-0): {dap_kg:.1f} kg (N credit {dap_n_credit:.1f} kg)" if soil.phosphorus_source == "DAP_18_46" else f"SSP (16%): {ssp_kg:.1f} kg")
                        + f" | MOP (60%): {mop_kg:.1f} kg"
                    ),
                    unit="kg",
                    is_user_provided=False,
                    provenance_label="DETERMINISTIC_CALCULATION",
                    calculation_basis="Urea 46% N, DAP 18% N / 46% P2O5 (credited), SSP 16% P2O5, MOP 60% K2O; 1 acre = 0.404686 ha.",
                    disclosures=disclosures,
                )
            )
        elif has_dose and soil.area_value is None:
            ctx.unknown_gaps.append(
                UnknownGapItem(
                    gap_id="gap_soil_area_missing",
                    category="soil",
                    reason="Target N/P2O5/K2O doses were supplied without plot area; carrier kg estimate withheld.",
                    status="MISSING_USER_INPUT",
                    next_step="Provide plot area (acres or hectares) to compute Urea/DAP/SSP/MOP bag weights.",
                )
            )

        if not added_any:
            ctx.unknown_gaps.append(
                UnknownGapItem(
                    gap_id="gap_soil_empty_fields",
                    category="soil",
                    reason="No numeric Soil Health Card fields were entered.",
                    status="MISSING_USER_INPUT",
                    next_step="Enter pH, NPK, or target nutrient doses in /crop-soil.",
                )
            )

    def _assemble_economics_context(
        self,
        *,
        ctx: AssembledGroundedContext,
        econ: Optional[EconomicsContextInput],
        crop_name: Optional[str],
    ) -> None:
        if econ is None or econ.area_acres is None:
            ctx.unknown_gaps.append(
                UnknownGapItem(
                    gap_id="gap_economics_incomplete",
                    category="farm_economics",
                    reason="Economics context requires at least cultivated area (acres) and cost/yield assumptions.",
                    status="MISSING_USER_INPUT",
                    next_step="Use /farm-economics to build a full 9-category cost & break-even scenario.",
                )
            )
            return

        disclosures = [
            "Derived strictly from user-entered cost, yield, and price assumptions (before financing and taxes).",
            "Do not treat assumed margins or yields as verified market guarantees.",
        ]

        cost_items: List[CostLineItem] = []
        if econ.total_cultivation_cost_inr is not None and econ.total_cultivation_cost_inr > 0:
            cost_items.append(
                CostLineItem(
                    category="other",
                    description="User total cultivation cost input",
                    total_cost=float(econ.total_cultivation_cost_inr),
                    currency=econ.currency,
                    expense_type="cash",
                    source_classification="USER_INPUT",
                )
            )
        selling_items: List[CostLineItem] = []
        if econ.expected_selling_cost_inr and econ.expected_selling_cost_inr > 0:
            selling_items.append(
                CostLineItem(
                    category="transportation",
                    description="User expected selling/freight cost input",
                    total_cost=float(econ.expected_selling_cost_inr),
                    currency=econ.currency,
                    expense_type="cash",
                    source_classification="USER_INPUT",
                )
            )

        scenario = FarmEconomicsScenarioInput(
            title="Assistant Consented Economics Snapshot",
            currency=econ.currency,
            farm_details=FarmDetailsInput(
                farm_area=float(econ.area_acres),
                area_unit="acre",
                crop_id=(crop_name or "general").strip().lower() or "general",
                crop_name=crop_name or "Crop",
            ),
            cultivation_costs=cost_items,
            yield_production=YieldProductionInput(
                expected_yield=float(econ.expected_yield_qtl_per_acre)
                if econ.expected_yield_qtl_per_acre is not None
                else None,
                yield_unit="quintal/acre",
                quantity_unit="quintal",
            ),
            selling_expenses=selling_items,
            revenue_assumptions=RevenueAssumptionInput(
                expected_selling_price=float(econ.expected_price_inr_per_qtl)
                if econ.expected_price_inr_per_qtl is not None
                else None,
                price_unit=f"{econ.currency}/quintal",
                currency=econ.currency,
                price_source_classification="USER_INPUT",
            ),
            sensitivity=SensitivityAssumptionsInput(
                price_delta_pct=[-10.0, 0.0, 10.0],
                yield_delta_pct=[-10.0, 0.0, 10.0],
                transport_delta_pct=[0.0],
                cultivation_delta_pct=[0.0],
            ),
        )
        calc = self.economics_calculator(scenario)
        summary = calc.get("metrics") or {}

        ctx.user_inputs_and_derived.append(
            UserInputAndDerivedItem(
                item_id="econ_user_inputs",
                label="User-Entered Farm Economics Assumptions",
                value=(
                    f"Area: {econ.area_acres} acres | "
                    f"Cultivation Cost: ₹{econ.total_cultivation_cost_inr or 0:,.2f} | "
                    f"Selling Cost: ₹{econ.expected_selling_cost_inr or 0:,.2f} | "
                    f"Yield Assumption: {econ.expected_yield_qtl_per_acre if econ.expected_yield_qtl_per_acre is not None else 'Missing'} qtl/acre | "
                    f"Assumed Price: {f'₹{econ.expected_price_inr_per_qtl:,.2f}/qtl' if econ.expected_price_inr_per_qtl is not None else 'Missing'}"
                ),
                unit=econ.currency,
                is_user_provided=True,
                provenance_label="USER_ENTERED_DATA",
                disclosures=disclosures,
            )
        )

        if summary.get("calculation_status") == "COMPLETE":
            ctx.user_inputs_and_derived.append(
                UserInputAndDerivedItem(
                    item_id="econ_derived_calc",
                    label="Deterministic Break-Even & Net Return Estimate",
                    value=(
                        f"Total Cost: ₹{summary.get('total_cost', 0):,.2f} | "
                        f"Gross Revenue: ₹{summary.get('gross_revenue', 0):,.2f} | "
                        f"Net Return (pre-tax/finance): ₹{summary.get('net_estimated_return', 0):,.2f} | "
                        f"Break-Even Price: ₹{summary.get('break_even_price_per_quintal', 0):,.2f}/qtl"
                    ),
                    unit="INR",
                    is_user_provided=False,
                    provenance_label="DETERMINISTIC_CALCULATION",
                    calculation_basis="farm_economics_service.calculate_farm_economics (explicit user inputs; zero missing substitution).",
                    disclosures=disclosures,
                )
            )
        else:
            missing = ", ".join(summary.get("missing_inputs") or ["yield/price assumptions"])
            ctx.unknown_gaps.append(
                UnknownGapItem(
                    gap_id="gap_econ_missing_revenue_inputs",
                    category="farm_economics",
                    reason=f"Break-even / net-return calculation is INCOMPLETE; missing: {missing}.",
                    status="MISSING_USER_INPUT",
                    next_step="Provide expected yield per acre and target selling price to compute break-even margin.",
                )
            )

    def _assemble_scheme_context(
        self,
        *,
        ctx: AssembledGroundedContext,
        question: str,
        retrieved_at: str,
    ) -> None:
        q_tokens = set(re.findall(r"[a-z0-9-]+", question.lower()))
        scored: List[Tuple[int, Dict[str, Any]]] = []
        for entry in CURATED_RURAL_REFERENCES:
            kws = set(str(entry["keywords"]).split())
            score = len(q_tokens.intersection(kws))
            scored.append((score, entry))
        scored.sort(key=lambda pair: (-pair[0], str(pair[1]["id"])))

        selected = [entry for s, entry in scored if s > 0][:4]
        if not selected:
            # Default safe starter refs: KCC helpline + PMFBY scheme
            selected = [CURATED_RURAL_REFERENCES[0], CURATED_RURAL_REFERENCES[2]]

        any_needs_review = False
        for idx, entry in enumerate(selected, start=1):
            portal_status = str(entry.get("review_status") or "VERIFIED")
            elig_status = entry.get("eligibility_review_status")
            doc_status = entry.get("required_documents_review_status")
            if elig_status == "NEEDS_REVIEW" or doc_status == "NEEDS_REVIEW":
                any_needs_review = True

            review_note = (
                f" | Portal Reference Status: {portal_status}"
                + (f" | Eligibility Review: {elig_status}" if elig_status else "")
                + (f" | Required Documents Review: {doc_status}" if doc_status else "")
                + " | NOTE: Curated reference only; portal VERIFIED never establishes individual eligibility or document approval."
            )
            detail_value = (
                f"{entry['summary']} Eligibility: {entry.get('eligibility_summary', '')} "
                f"Documents: {entry.get('required_document_note', '')}{review_note}"
            ).strip()

            ctx.verified_data.append(
                VerifiedDataFact(
                    fact_id=f"scheme_ref_{idx}",
                    category="scheme_reference",
                    label=str(entry["title"]),
                    value=detail_value,
                    source_name=str(entry["source_title"]),
                    source_type="curated_static_reference",
                    source_reference=str(entry["source_url"]),
                    as_of_date=str(entry["verification_date"]),
                    retrieved_at=retrieved_at,
                    geographic_scope="India Central Framework (state notifications vary)",
                    verification_status="VERIFIED_STATIC_REFERENCE",
                    data_classification="VERIFIED_OFFICIAL_REFERENCE",
                    scheme_id=str(entry["scheme_id"]) if entry.get("scheme_id") else None,
                    portal_review_status=portal_status,  # type: ignore[arg-type]
                    eligibility_review_status=str(elig_status) if elig_status else None,  # type: ignore[arg-type]
                    required_documents_review_status=str(doc_status) if doc_status else None,  # type: ignore[arg-type]
                    live_status_lookup_available=False,
                )
            )
            ctx.allowed_urls.add(str(entry["source_url"]))

        if any(str(e["id"]) == "pmfby" for e in selected):
            caps_str = "; ".join(f"{c['label']}: max {c['max_farmer_share_pct']}%" for c in PMFBY_STATUTORY_CAPS)
            ctx.verified_data.append(
                VerifiedDataFact(
                    fact_id="pmfby_statutory_caps",
                    category="scheme_reference",
                    label="PMFBY Maximum Statutory Farmer Share Ceilings",
                    value=f"{caps_str} of Sum Insured (indicative statutory cap only, not exact payable premium).",
                    unit="%",
                    source_name="PMFBY Operational Guidelines / PIB",
                    source_type="curated_static_reference",
                    source_reference="https://pmfby.gov.in/",
                    as_of_date=STAGE_2_6_REFERENCE_VERIFICATION_DATE,
                    retrieved_at=retrieved_at,
                    geographic_scope="National Statutory Ceiling",
                    verification_status="VERIFIED_STATIC_REFERENCE",
                    scheme_id="pmfby",
                    portal_review_status="VERIFIED",
                    eligibility_review_status="VERIFIED",
                    required_documents_review_status="NEEDS_REVIEW",
                    live_status_lookup_available=False,
                )
            )
            ctx.allowed_urls.add("https://pmfby.gov.in/")

        if any_needs_review:
            ctx.unknown_gaps.append(
                UnknownGapItem(
                    gap_id="gap_scheme_eligibility_docs_needs_review",
                    category="rural_services",
                    reason=(
                        "Portal VERIFIED status confirms only the official .gov.in reference URL; individual eligibility rules "
                        "and state/lender required document lists marked NEEDS_REVIEW require direct official portal verification."
                    ),
                    status="UNVERIFIED_REQUIREMENT",
                    next_step="Verify exact eligibility, cut-off dates, and required documents on the linked official .gov.in portal.",
                )
            )

        ctx.as_of_dates["rural_services_reference"] = STAGE_2_6_REFERENCE_VERIFICATION_DATE
        ctx.unknown_gaps.append(
            UnknownGapItem(
                gap_id="gap_rural_live_ops_unavailable",
                category="rural_services",
                reason=(
                    "Live government operations (PM-KISAN DBT/e-KYC, PMFBY claims/enrollment, KCC/AIF lending, PM-KUSUM quotas, e-NAM live auctions) "
                    "and live local directories (" + "; ".join(UNAVAILABLE_RURAL_DIRECTORIES) + ") are UNAVAILABLE."
                ),
                status="UNAVAILABLE_INTEGRATION",
                next_step="Verify records or directories directly on official .gov.in portals or dial KCC 1800-180-1551.",
            )
        )

    def _finalize_prompt_package(self, ctx: AssembledGroundedContext) -> None:
        """Build bounded JSON context string & allowlists for model explanation validation."""
        for fact in ctx.verified_data:
            if fact.source_reference:
                ctx.allowed_urls.add(fact.source_reference)
            _collect_numeric_tokens(fact.value, ctx.allowed_numeric_tokens)
            _collect_numeric_tokens(fact.label, ctx.allowed_numeric_tokens)
        for item in ctx.user_inputs_and_derived:
            _collect_numeric_tokens(item.value, ctx.allowed_numeric_tokens)

        payload = {
            "verified_data": [
                {
                    "fact_id": f.fact_id,
                    "category": f.category,
                    "label": f.label,
                    "value": f.value,
                    "source_name": f.source_name,
                    "as_of_date": f.as_of_date,
                    "verification_status": f.verification_status,
                    **(
                        {
                            "scheme_id": f.scheme_id,
                            "portal_review_status": f.portal_review_status,
                            "eligibility_review_status": f.eligibility_review_status,
                            "required_documents_review_status": f.required_documents_review_status,
                            "live_status_lookup_available": f.live_status_lookup_available,
                        }
                        if f.category == "scheme_reference"
                        else {}
                    ),
                }
                for f in ctx.verified_data
            ],
            "user_inputs_and_derived": [
                {
                    "item_id": u.item_id,
                    "label": u.label,
                    "value": u.value,
                    "provenance": u.provenance_label,
                }
                for u in ctx.user_inputs_and_derived
            ],
            "unknown_gaps": [
                {"gap_id": g.gap_id, "status": g.status, "reason": g.reason}
                for g in ctx.unknown_gaps
            ],
            "excluded_scopes": ctx.consent_scopes_excluded,
        }
        serialized = json.dumps(payload, ensure_ascii=False)
        if len(serialized) > MAX_CONTEXT_CHAR_BUDGET:
            # Trim verified/user values conservatively if oversized while keeping JSON valid
            while len(serialized) > MAX_CONTEXT_CHAR_BUDGET and len(payload["verified_data"]) > 1:
                payload["verified_data"].pop()
                serialized = json.dumps(payload, ensure_ascii=False)
            while len(serialized) > MAX_CONTEXT_CHAR_BUDGET and len(payload["user_inputs_and_derived"]) > 1:
                payload["user_inputs_and_derived"].pop()
                serialized = json.dumps(payload, ensure_ascii=False)

        ctx.serialized_prompt_context = serialized
        ctx.context_char_count = len(serialized)

        if ctx.verified_data:
            ctx.grounding_mode = "evidence_backed"
        elif ctx.user_inputs_and_derived:
            ctx.grounding_mode = "evidence_sparse"
        else:
            ctx.grounding_mode = "no_evidence_fallback"
