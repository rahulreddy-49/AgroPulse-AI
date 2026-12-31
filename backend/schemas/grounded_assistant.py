"""
Phase 2 Stage 2.7 Workstream 1 — Grounded Agricultural AI Assistant Contracts.

Pydantic schemas enforcing:
1. Explicit granular consent defaults (`False` across all optional context scopes).
2. Strict epistemic separation across 4 sections:
   - `verified_data` (retrieved from approved backend stores with provenance)
   - `user_inputs_and_derived` (user-supplied assumptions + deterministic math)
   - `ai_explanation` (LLM or local synthesis constrained to cited facts)
   - `unknown_gaps_and_next_steps` (missing records, unavailable sources, stale data)
3. Transparent provider telemetry separated strictly from agricultural evidence.
"""

from __future__ import annotations

import math
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


SupportedAssistantLanguage = Literal["en", "hi", "te"]
VerificationStatus = Literal[
    "VERIFIED_OFFICIAL",
    "LIVE_EXTERNAL_FORECAST",
    "GRIDDED_CLIMATOLOGY",
    "VERIFIED_STATIC_REFERENCE",
    "NEEDS_REVIEW",
]
VerifiedCategory = Literal[
    "market_price",
    "statistical_forecast",
    "weather_live",
    "climate_history",
    "crop_registry",
    "scheme_reference",
    "international_benchmark",
]
GapStatus = Literal[
    "MISSING_RECORDS",
    "UNAVAILABLE_INTEGRATION",
    "STALE_DATA",
    "INSUFFICIENT_COVERAGE",
    "MISSING_USER_INPUT",
    "UNVERIFIED_REQUIREMENT",
    "UNCONSENTED_SCOPE",
]


class AssistantConsentScopes(BaseModel):
    """Granular opt-in context scopes. Every optional scope defaults strictly to False."""

    model_config = ConfigDict(extra="forbid")

    crop_context: bool = False
    location_context: bool = False
    weather_context: bool = False
    soil_context: bool = False
    economics_context: bool = False
    market_context: bool = False
    scheme_context: bool = False


class CropContextInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    crop_name: str = Field(..., min_length=1, max_length=80)
    variety: Optional[str] = Field(None, max_length=80)
    grade: Optional[str] = Field(None, max_length=80)


class LocationContextInput(BaseModel):
    """Minimum location granularity required for regional agricultural grounding (no exact street addresses or GPS PII)."""

    model_config = ConfigDict(extra="forbid")

    country: str = Field("India", min_length=2, max_length=60)
    state: Optional[str] = Field(None, max_length=80)
    district: Optional[str] = Field(None, max_length=80)
    market_name: Optional[str] = Field(None, max_length=120)
    canonical_market_id: Optional[str] = Field(None, max_length=120)


class SoilContextInput(BaseModel):
    """Optional user-entered Soil Health Card & nutrient dose assumptions."""

    model_config = ConfigDict(extra="forbid")

    nitrogen_kg_ha: Optional[float] = Field(None, ge=0, le=2000)
    phosphorus_value: Optional[float] = Field(None, ge=0, le=2000)
    phosphorus_unit: Literal["elemental_P_kg_ha", "P2O5_kg_ha"] = "elemental_P_kg_ha"
    potassium_value: Optional[float] = Field(None, ge=0, le=2000)
    potassium_unit: Literal["elemental_K_kg_ha", "K2O_kg_ha"] = "elemental_K_kg_ha"
    soil_ph: Optional[float] = Field(None, ge=0.0, le=14.0)
    organic_carbon_pct: Optional[float] = Field(None, ge=0.0, le=20.0)
    area_value: Optional[float] = Field(None, gt=0, le=100_000)
    area_unit: Literal["acre", "hectare"] = "acre"
    target_n_kg_ha: Optional[float] = Field(None, ge=0, le=1000)
    target_p2o5_kg_ha: Optional[float] = Field(None, ge=0, le=1000)
    target_k2o_kg_ha: Optional[float] = Field(None, ge=0, le=1000)
    phosphorus_source: Literal["SSP_16", "DAP_18_46"] = "DAP_18_46"

    @model_validator(mode="after")
    def _ensure_finite_numbers(self) -> "SoilContextInput":
        for fname in (
            "nitrogen_kg_ha",
            "phosphorus_value",
            "potassium_value",
            "soil_ph",
            "organic_carbon_pct",
            "area_value",
            "target_n_kg_ha",
            "target_p2o5_kg_ha",
            "target_k2o_kg_ha",
        ):
            val = getattr(self, fname)
            if val is not None and not math.isfinite(float(val)):
                raise ValueError(f"{fname} must be finite.")
        return self


class EconomicsContextInput(BaseModel):
    """Optional user-entered cultivation/revenue budget assumptions (never verified external truth)."""

    model_config = ConfigDict(extra="forbid")

    currency: Literal["INR"] = "INR"
    area_acres: Optional[float] = Field(None, gt=0, le=100_000)
    expected_yield_qtl_per_acre: Optional[float] = Field(None, gt=0, le=1000)
    total_cultivation_cost_inr: Optional[float] = Field(None, ge=0, le=1_000_000_000)
    expected_selling_cost_inr: Optional[float] = Field(0.0, ge=0, le=1_000_000_000)
    expected_price_inr_per_qtl: Optional[float] = Field(None, gt=0, le=1_000_000)

    @model_validator(mode="after")
    def _ensure_finite_numbers(self) -> "EconomicsContextInput":
        for fname in (
            "area_acres",
            "expected_yield_qtl_per_acre",
            "total_cultivation_cost_inr",
            "expected_selling_cost_inr",
            "expected_price_inr_per_qtl",
        ):
            val = getattr(self, fname)
            if val is not None and not math.isfinite(float(val)):
                raise ValueError(f"{fname} must be finite.")
        return self


class GroundedChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(..., min_length=1, max_length=2000)
    language: SupportedAssistantLanguage = "en"
    consent: AssistantConsentScopes = Field(default_factory=AssistantConsentScopes)
    crop: Optional[CropContextInput] = None
    location: Optional[LocationContextInput] = None
    soil: Optional[SoilContextInput] = None
    economics: Optional[EconomicsContextInput] = None

    @field_validator("question")
    @classmethod
    def _validate_non_blank_question(cls, val: str) -> str:
        clean = str(val or "").strip()
        if not clean:
            raise ValueError("question must contain non-whitespace characters.")
        return clean


class VerifiedDataFact(BaseModel):
    fact_id: str
    category: VerifiedCategory
    label: str
    value: str
    unit: Optional[str] = None
    source_name: str
    source_type: str
    source_reference: Optional[str] = None
    observed_at: Optional[str] = None
    retrieved_at: Optional[str] = None
    as_of_date: Optional[str] = None
    geographic_scope: Optional[str] = None
    verification_status: VerificationStatus
    variety: Optional[str] = None
    grade: Optional[str] = None
    data_classification: Optional[str] = None
    is_direct_station_measurement: Optional[bool] = None
    is_fresh: Optional[bool] = None
    scheme_id: Optional[str] = None
    portal_review_status: Optional[Literal["VERIFIED", "NEEDS_REVIEW", "UNAVAILABLE"]] = None
    eligibility_review_status: Optional[Literal["VERIFIED", "NEEDS_REVIEW", "UNAVAILABLE"]] = None
    required_documents_review_status: Optional[Literal["VERIFIED", "NEEDS_REVIEW", "UNAVAILABLE"]] = None
    live_status_lookup_available: Optional[bool] = None


class UserInputAndDerivedItem(BaseModel):
    item_id: str
    label: str
    value: str
    unit: Optional[str] = None
    is_user_provided: bool
    provenance_label: Literal["USER_ENTERED_DATA", "DETERMINISTIC_CALCULATION"]
    calculation_basis: Optional[str] = None
    disclosures: List[str] = Field(default_factory=list)


class AiExplanationSection(BaseModel):
    summary: str
    bullet_points: List[str] = Field(default_factory=list)
    cited_fact_ids: List[str] = Field(default_factory=list)
    is_ai_generated: bool = True
    explanation_mode: Literal["groq", "gemini", "deterministic_local_fallback"]
    safety_disclosures: List[str] = Field(default_factory=list)


class UnknownGapItem(BaseModel):
    gap_id: str
    category: str
    reason: str
    status: GapStatus
    next_step: str


class GroundedChatSections(BaseModel):
    verified_data: List[VerifiedDataFact] = Field(default_factory=list)
    user_inputs_and_derived: List[UserInputAndDerivedItem] = Field(default_factory=list)
    ai_explanation: AiExplanationSection
    unknown_gaps_and_next_steps: List[UnknownGapItem] = Field(default_factory=list)


class GroundedChatMetadata(BaseModel):
    provider: Literal["groq", "gemini", "rule_based_fallback"]
    fallback_used: bool
    grounding_mode: Literal["evidence_backed", "evidence_sparse", "no_evidence_fallback"]
    as_of_dates: Dict[str, str] = Field(default_factory=dict)
    context_scopes_used: List[str] = Field(default_factory=list)
    context_scopes_excluded: List[str] = Field(default_factory=list)
    language: SupportedAssistantLanguage
    context_char_count: int = Field(ge=0)
    pii_redacted_count: int = Field(ge=0)


class GroundedChatResponse(BaseModel):
    sections: GroundedChatSections
    metadata: GroundedChatMetadata
    disclaimers: List[str] = Field(default_factory=list)
