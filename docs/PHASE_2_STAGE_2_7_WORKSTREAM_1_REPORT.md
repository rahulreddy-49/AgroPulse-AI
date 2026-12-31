# AgroPulse-AI — Phase 2 Stage 2.7 Workstream 1 Report

**Stage / Workstream:** Phase 2 Stage 2.7 — Workstream 1 (`Backend Grounded Context & Structured Epistemic Response Engine`)  
**Starting Git Baseline:** `1c8af28fb2150aff177fce5e4bf2c6c873fe561e` (`main == origin/main`)  
**Status:** **Workstream 1 Complete (Workstreams 2–4 NOT Started / Strictly Gated)**  

---

## 1. Architecture Summary & Routing Decision

Workstream 1 implements a deterministic, source-grounded context assembly and four-part epistemic response engine behind a dedicated FastAPI endpoint:

- **`POST /chat/grounded`** (declared in `backend/main.py`, protected by `Depends(rate_limit_chat)` and bounded via `read_bounded_json_body(request, max_body_bytes)`).
- **Backward Compatibility Decision:** Legacy `POST /chat` (`{response, provider, fallback_used}` used by `AITutor.tsx`) was kept 100% intact with zero schema breakage. Introducing `/chat/grounded` cleanly separates the strict consent-gated epistemic envelope (`GroundedChatRequest` -> `GroundedChatResponse`) from legacy callers until Workstream 2 promotes `/assistant`.
- **Zero Persistence / Zero Frontend Scope:** No database migrations, no chat-history storage tables, and zero `/assistant` UI components were added in Workstream 1 (`frontend/src/App.tsx` `/assistant` remains `PlannedModulePage`).

---

## 2. Files Created and Modified

### New Backend Modules
1. `backend/schemas/grounded_assistant.py` — Typed request/response Pydantic schemas (`AssistantConsentScopes`, `CropContextInput`, `LocationContextInput`, `SoilContextInput`, `EconomicsContextInput`, `GroundedChatRequest`, `VerifiedDataFact`, `UserInputAndDerivedItem`, `AiExplanationSection`, `UnknownGapItem`, `GroundedChatMetadata`, `GroundedChatResponse`).
2. `backend/services/assistant_safety.py` — Control-character/injection tag sanitization (`sanitize_untrusted_text`), PII/secret redaction (`redact_pii`), output anti-fabrication & non-prescription safety gate (`validate_ai_explanation_safety`), and curated Stage 2.6 reference definitions (`PMFBY_STATUTORY_CAPS`, `CURATED_RURAL_REFERENCES`, `UNAVAILABLE_RURAL_DIRECTORIES`).
3. `backend/services/assistant_context_service.py` — `AssistantContextAssembler` building bounded deterministic JSON evidence (`MAX_CONTEXT_CHAR_BUDGET = 5500`) across strictly consented scopes.
4. `backend/services/grounded_assistant_service.py` — `GroundedAssistantOrchestrator` chaining bounded `Groq -> Gemini -> localized EN/HI/TE deterministic_local_fallback`, strict JSON parsing, `cited_fact_ids` allowlist filtering, and safety gate enforcement.
5. `backend/tests/test_stage27_grounded_assistant.py` — 15 deterministic tests covering retrieval, consent/privacy, PII redaction, safety rejections, provider fallback, rate limiting, and `/chat` backward compatibility.

### Modified Backend Files
1. `backend/services/groq_service.py` — Added `structured_chat_completion(...)` bounded completion helper reusing existing auth-disable and 60s quota cooldown guards.
2. `backend/services/gemini_service.py` — Added `structured_completion(...)` REST completion helper reusing existing auth, cooldown, and httpx shutdown lifecycle guards.
3. `backend/main.py` — Wired `assistant_context_assembler`, `grounded_assistant_service`, and `POST /chat/grounded` without changing `/chat`, auth, or middleware.

---

## 3. Consent & Privacy Contract

- `AssistantConsentScopes` enforces explicit opt-in booleans defaulting strictly to `False`:
  `crop_context`, `location_context`, `weather_context`, `soil_context`, `economics_context`, `market_context`, `scheme_context`.
- Unconsented scopes are never retrieved from platform stores, never inspected from request context payloads, never serialized into LLM prompts, and explicitly recorded in `metadata.context_scopes_excluded`.
- PII minimization strips email addresses, Indian phone numbers (while preserving official toll-free numbers `1800-180-1551`, `14447`, `1962`), 12-digit Aadhaar-like IDs, JWTs, and API keys (`metadata.pii_redacted_count`).
- Anonymous and authenticated callers observe identical privacy and grounding rules with zero conversation persistence.

---

## 4. Source Grounding & Four-Part Epistemic Envelope

1. **`sections.verified_data`**:
   - **Market Prices (`market_price`)**: Read-only `MarketPriceService.get_market_price(..., allow_state_aggregate=False, allow_synthetic_fallback=False)` plus non-blending district series lookup; preserves `variety`, `grade`, `INR/quintal`, `as_of_date`, `source_name = "data.gov.in AGMARKNET"`, and flags stale data (`>30` days).
   - **Statistical Forecasts (`statistical_forecast`)**: Causal walk-forward baselines (`naive_last` / `rolling_mean_3`) via `StatisticalForecastService.get_series_forecasts`, admitted only when `status == "FORECAST_AVAILABLE"`.
   - **International Benchmarks (`international_benchmark`)**: Preserves original currency/units via `ExternalDataRepository.query_international_benchmarks`.
   - **Weather vs Climate (`weather_live` vs `climate_history`)**: Live Open-Meteo forecasts reject synthetic weather fallback (`is_synthetic == True` -> `UNAVAILABLE_INTEGRATION` gap). NASA POWER gridded daily archive (`ExternalDataRepository.query_weather_history_series`) is strictly tagged `GRIDDED_CLIMATOLOGY` with `is_direct_station_measurement = False`.
   - **Crop Registry & Stage 2.6 Schemes (`crop_registry`, `scheme_reference`)**: Reuses canonical 198-crop registry plus PMFBY `2% / 1.5% / 5%` statutory caps and KCC `1800-180-1551` references (`as_of_date = "2026-12-30"`).
2. **`sections.user_inputs_and_derived`**:
   - User-entered Soil Health Card values and Urea (46% N) / DAP (18% N / 46% P2O5) / SSP (16% P2O5) / MOP (60% K2O) math (`USER_ENTERED_DATA` / `DETERMINISTIC_CALCULATION`), zero lab accreditation claims.
   - Farm Economics calculations via existing `farm_economics_service.calculate_farm_economics(...)` strictly labeled as user assumptions & pre-tax/financing estimates.
3. **`sections.ai_explanation`**:
   - Constrained to JSON output (`summary`, `bullet_points`, `cited_fact_ids`), filtered against genuine assembled `fact_id` values, and checked by `validate_ai_explanation_safety` against pesticide dosage prescriptions, disease diagnosis claims, government transaction claims, deprecated tab names, unverified URLs, and ungrounded price figures.
4. **`sections.unknown_gaps_and_next_steps`**:
   - Explicitly surfaces missing records, unavailable rural directories (Input Dealers, Soil Labs, Cold Storage/WDRA, KVK Centres, Veterinary Clinics), unavailable DBT/PMFBY/e-NAM APIs, synthetic weather rejections, stale market series, and unconsented scopes.
5. **`metadata`**:
   - Tracks `provider` (`groq` | `gemini` | `rule_based_fallback`), `fallback_used`, `grounding_mode`, `as_of_dates`, `context_scopes_used`, `context_scopes_excluded`, `language` (`en` | `hi` | `te`), `context_char_count`, and `pii_redacted_count`.

---

## 5. Verification Results (Executed Post-Final Edit)

- **Focused Workstream 1 Suite (`python -m unittest tests/test_stage27_grounded_assistant.py -v`)**: **`15 / 15` passed** (`5.407s`, `0` failed, `0` skipped).
- **Full Backend Regression Suite (`python -m unittest discover -s tests -p "test_*.py"`)**: **`200 / 200` passed** (`308.308s`, `0` failed, `0` skipped).
- **Frontend Regression & Static Checks (`frontend/`)**:
  - `node --test tests/*.test.mjs`: **`100 / 100` passed** (`0` failed, `0` skipped)
  - `npx tsc --noEmit`: **`0` errors**
  - `npm run lint`: **`0` errors**
  - `npm audit --omit=dev`: **`0` vulnerabilities**

---

## 6. Known Limitations & Workstream 2 Readiness

- Workstream 2 (`/assistant` React workspace, granular consent toggles UI, EN/HI/TE localization chrome, optional signed-in persistence review) has **NOT** started and awaits formal review and acceptance of this Workstream 1 deliverable.
- Live voice STT/TTS (Bhashini), ML plant-pathology CV inference, and live government DBT/PMFBY/WDRA/e-NAM integrations remain explicitly `UNAVAILABLE` / excluded in Stage 2.7.

---

## 7. Targeted Scheme Provenance Correction (`fix(phase2): preserve complete Stage 2.7 scheme provenance`)

- **Original Discrepancies Caught During Clarification Audit**:
  1. `CURATED_RURAL_REFERENCES` included 4 of the 7 `GOVERNMENT_SCHEMES_CATALOG` entries (`pmfby`, `pm-kisan`, `soil-health-card`, `e-nam`) alongside KCC helpline, WDRA, and KVK, omitting `kcc-miss` (`https://fasalrin.gov.in/`), `pm-kusum` (`https://pmkusum.mnre.gov.in/`), and `agriculture-infrastructure-fund` (`https://agriinfra.dac.gov.in/`).
  2. `_assemble_scheme_context` emitted `verification_status="VERIFIED_STATIC_REFERENCE"` without carrying per-scheme `eligibility_review_status` (`NEEDS_REVIEW` on 5 schemes) and `required_documents_review_status` (`NEEDS_REVIEW` on all 7 schemes).
- **Exact Correction Implemented**:
  - Updated `backend/services/assistant_safety.py` with explicit `STAGE_2_6_SCHEME_IDS` and all 7 Stage 2.6 schemes (`pm-kisan`, `pmfby`, `kcc-miss`, `soil-health-card`, `e-nam`, `pm-kusum`, `agriculture-infrastructure-fund`) plus existing KCC helpline `1800-180-1551`, WDRA, and KVK disclosures.
  - Extended `VerifiedDataFact` (`backend/schemas/grounded_assistant.py`) and `AssistantContextAssembler._assemble_scheme_context` / `_finalize_prompt_package` (`backend/services/assistant_context_service.py`) to preserve `scheme_id`, `portal_review_status`, `eligibility_review_status`, `required_documents_review_status`, `live_status_lookup_available = False`, and explicit `UNVERIFIED_REQUIREMENT` (`gap_scheme_eligibility_docs_needs_review`) gaps in both API responses and serialized `CONTEXT_JSON`.
- **Correction Verification**:
  - `python -m unittest tests/test_stage27_grounded_assistant.py -v`: **`16 / 16` passed** (`3.705s`).
  - `python -m unittest discover -s tests -p "test_*.py"`: **`201 / 201` passed** (`360.235s`).
