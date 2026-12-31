# AgroPulse-AI — Phase 2 Stage 2.7 Final Closure Report

**Module / Stage:** Phase 2, Stage 2.7 — Source-Grounded AI Agricultural Assistant (`/assistant`, P3.1)  
**Starting Git Baseline:** `1c8af28fb2150aff177fce5e4bf2c6c873fe561e` (Pre-Workstream 1) / `10e88c9af3afdc073c5accb59bc61275021e05c6` (Workstream 4 Start)  
**Final Milestone Classification:** **`PARTIALLY COMPLETE`** *(Implemented & QA-Verified across Backend, Frontend, Security/Consent, Accessibility & Live Browser Tests; Figma Page 09 & Pages 18–20 remain **DEFERRED** awaiting Education Figma Authentication)*  

---

## Clear Three-Way Classification

| Pillar | Status & Exact Scope |
|---|---|
| **Implemented** | Complete `POST /chat/grounded` backend engine (`Workstream 1`), dedicated `/assistant` React workspace (`Workstream 2`), legacy `AITutor` non-competing alignment + `DetailSheet` keyboard focus trap + screen-reader & stale-epoch hardening (`Workstream 3`), with zero chat/consent persistence and strict 7-scope opt-in consent. |
| **Verified** | Fresh Workstream 4 verification passed `16 / 16` focused Stage 2.7 backend tests (`2.727s`), `201 / 201` full backend regression tests (`202.851s`), `105 / 105` frontend unit tests (`1936.39ms`), `0` TypeScript errors, `0` ESLint errors, `vite build` (`19.83s`), `0` `npm audit --omit=dev` vulnerabilities, `6 / 6` protected SHA-256 baseline checks, `6 / 6` untouched Phase 2C audit docs, Workstream 2 (`11` PNGs), Workstream 3 (`7` PNGs + live DevTools `POST /chat/grounded` payload inspection across Journeys A–E), and Workstream 4 live Chrome keyboard focus-trap verification (`390×844` & `320×700`, `2` PNGs, `0` uncaught JS/React errors). |
| **Deferred / Excluded** | Figma documentation updates for Page `09` (`AI Agricultural Assistant`) and previously deferred Pages `18–20` remain **`DEFERRED`** (`figma_figma` MCP unauthenticated; Education account `24eg107c49@anurag.edu.in` unavailable). Voice STT/TTS (Bhashini), CV disease diagnosis, pesticide dosage prescribing, live DBT/PMFBY/e-NAM APIs, chat history persistence, and Admin UI remain explicitly excluded per Stage 2.7 boundaries. |

---

## A. Executive Summary

- **Purpose:** Deliver an evidence-anchored, consent-first Agricultural Decision Assistant (`/assistant`) that separates verified AgroPulse platform data from user-entered assumptions, AI explanations, and explicit knowledge gaps without fabricating market prices, local station weather, disease diagnoses, or government approvals.
- **What Was Implemented:**
  - Dedicated FastAPI endpoint `POST /chat/grounded` with 7 opt-in consent booleans defaulting `False`, PII/injection sanitization, bounded JSON context assembly across AgroPulse stores, `Groq -> Gemini -> deterministic EN/HI/TE local fallback` orchestration, and strict output validation (`Workstream 1`, plus scheme provenance parity fix for all 7 Stage 2.6 schemes).
  - Dedicated `/assistant` route (`GroundedAssistantPage`) integrated into `AppShell` and `navigation.ts` (`status: 'implemented'`, Mobile App Tab 5 `Assistant`), 7-scope `GroundedConsentPanel`, 4-part `GroundedResponseCard`, EN/HI/TE localization, and zero persistent browser/DB storage (`Workstream 2`).
  - Legacy `AITutor` cleanup (replacing the floating drawer popup with a clean `<Link to="/assistant">` pill clear of mobile bottom nav and adding an embedded `/dashboard?tab=tutor` migration banner without broad `Dashboard.tsx` refactoring), `DetailSheet` `Tab`/`Shift+Tab`/`Escape` focus management and opener restoration, `sessionEpochRef` stale-request guards, and `sr-only` status live announcements (`Workstream 3`).
- **Final Classification:** **`PARTIALLY COMPLETE`** — full codebase, privacy/security guarantees, automated tests, and multi-viewport live browser & keyboard QA are complete; **Figma Page `09`** (and carry-over Figma Pages `18–20`) remain **`DEFERRED`** due to external Figma plugin sign-in unavailability.

---

## B. Workstream Completion Summary

1. **Workstream 1 (`27aacce`, `6797466`) — Backend Grounding & Safety:** Created `grounded_assistant.py`, `assistant_safety.py`, `assistant_context_service.py`, `grounded_assistant_service.py`, `test_stage27_grounded_assistant.py`, and wired `POST /chat/grounded` in `backend/main.py` while keeping legacy `POST /chat` intact. Applied the targeted scheme parity fix (`6797466`) restoring all 7 Stage 2.6 schemes (`pm-kisan`, `pmfby`, `kcc-miss`, `soil-health-card`, `e-nam`, `pm-kusum`, `agriculture-infrastructure-fund`), `portal_review_status`, `eligibility_review_status` (`NEEDS_REVIEW` on 5 schemes), `required_documents_review_status` (`NEEDS_REVIEW` on all 7), and `live_status_lookup_available = False`.
2. **Workstream 2 (`90951cb`) — Dedicated Frontend & API Integration:** Built `assistantService.ts`, `groundedAssistantHelpers.ts`, `GroundedConsentPanel.tsx`, `GroundedResponseCard.tsx`, `GroundedAssistantView.tsx`, `GroundedAssistantPage.tsx`, and `phase2Stage27Assistant.test.mjs`, promoted `/assistant` in `App.tsx` and `navigation.ts`, and verified across `11` live Chrome captures (`docs/evidence/phase_2/stage_2_7/workstream_2/`).
3. **Workstream 3 (`10e88c9`) — Legacy Alignment, Accessibility & Security QA:** Aligned `AITutor.tsx`, hardened `DetailSheet` focus trapping (`StateViews.tsx`), scoped mobile sticky behavior, added `sessionEpochRef` + `inFlightConsentCount` + `role="status"` announcements, inspected live `POST /chat/grounded` network payloads across Journeys A–E, and captured `7` PNGs (`docs/evidence/phase_2/stage_2_7/workstream_3/`). Recorded the post-patch `DetailSheet` live keyboard re-test as an open gap for Workstream 4.
4. **Workstream 4 (Current Closure) — Final Verification, Evidence Closure & Documentation Consolidation:** Audited all Workstream 1–3 code and historical reports, **closed the live `DetailSheet` keyboard focus-trap gap** on `390×844` and `320×700` (`docs/evidence/phase_2/stage_2_7/workstream_4/`), re-ran every backend and frontend suite freshly, verified `6 / 6` protected asset hashes and `6 / 6` Phase 2C docs, inspected Figma plugin status (`DEFERRED`), and consolidated closure documentation.

---

## C. Final System Architecture

- **API Endpoint (`backend/main.py`):** `POST /chat/grounded` protected by `Depends(rate_limit_chat)` and bounded body reader (`GroundedChatRequest -> GroundedChatResponse`); legacy `POST /chat` preserved unchanged.
- **Deterministic Context Assembly (`AssistantContextAssembler`):** Builds `AssembledGroundedContext` (`MAX_CONTEXT_CHAR_BUDGET = 5500`) across strictly consented scopes only:
  - AGMARKNET exact variety/grade spot series (`allow_state_aggregate=False, allow_synthetic_fallback=False`, stale >30 days flagged) & walk-forward `StatisticalForecastService` (`FORECAST_AVAILABLE` only).
  - Live Open-Meteo weather (rejects `is_synthetic=True`) vs NASA POWER `GRIDDED_CLIMATOLOGY` (`is_direct_station_measurement=False`).
  - Canonical 198-crop registry & Stage 2.6 schemes/helplines (`PMFBY` `2% / 1.5% / 5%` statutory caps, `KCC 1800-180-1551`, unavailable rural directories).
  - User-entered SHC nutrient carrier math (`Urea 46%`, `SSP 16%`, `DAP 18/46`, `MOP 60%`) and `calculate_farm_economics(...)`.
- **Consent Handling:** All 7 scopes (`crop_context`, `location_context`, `market_context`, `weather_context`, `soil_context`, `economics_context`, `scheme_context`) initialize `False` on both server Pydantic schema and client helper (`createDefaultAssistantConsent()`). Disabled scopes are stripped client-side by `buildGroundedChatPayload()` and ignored server-side (`metadata.context_scopes_excluded`).
- **AI Provider & Fallback (`GroundedAssistantOrchestrator`):** Chained `Groq -> Gemini -> deterministic EN/HI/TE fallback`, strict JSON (`summary`, `bullet_points`, `cited_fact_ids`), `validate_ai_explanation_safety` anti-fabrication checks (prices, URLs, pesticide dosages, disease diagnosis, govt transaction claims, deprecated tab names), and `pii_redacted_count` tracking.
- **Four-Part Response & Session-Only UI:** `GroundedResponseCard` isolates `(1) Verified Data`, `(2) User Inputs & Derived Calculations`, `(3) AI Explanation` + runtime telemetry pill, and `(4) Unknown Gaps & Next Steps`. `GroundedAssistantView` stores turns strictly in React memory (`0` `localStorage`/`sessionStorage`/DB chat history) with `AbortController` and `sessionEpochRef` protection.

---

## D. Evidence & Verification Results (Fresh Workstream 4 Execution)

### Automated Verification
- **Backend Focused Stage 2.7 (`python -m unittest tests/test_stage27_grounded_assistant.py -v`):** **`16 / 16` passed** (`2.727s`, `0` failed, `0` skipped)
- **Backend Full Suite (`python -m unittest discover -s tests -p "test_*.py"`):** **`201 / 201` passed** (`202.851s`, `0` failed, `0` skipped)
- **Frontend Unit & Regression Tests (`node --test tests/*.test.mjs`):** **`105 / 105` passed** (`1936.39ms`, `0` failed, `0` skipped)
- **TypeScript (`npx tsc --noEmit`):** **`0` errors**
- **ESLint (`npm run lint`):** **`0` errors**
- **Vite Production Build (`npm run build`):** **Passed (`19.83s`, `3001` modules, `GroundedAssistantPage-DgHVB_JD.js: 61.91 kB | gzip: 16.70 kB`)**
- **Production Dependency Audit (`npm audit --omit=dev`):** **`0` vulnerabilities**

### Live `DetailSheet` Keyboard Verification (Gap Closed in Workstream 4)
- **Environment:** Live Chrome DevTools session on `http://localhost:5173/assistant?shell=web` (`390×844` Light and `320×700` Light).
- **Observed Results via Chrome `press_key` & Accessibility Tree (`focusable focused`):**
  - Clicking `button "Consent (0/7)"` opened modal `dialog "Explicit Context Permissions"` (`DetailSheet`).
  - **Forward `Tab` (9 presses):** Stepped sequentially from `"Close sheet"` through `"Crop Context"` … `"Govt Schemes & Services Context"` (last control) and wrapped cleanly back to `"Close sheet"` inside the open dialog without escaping to background textarea (`Ask a crop...`) on both `390×844` and `320×700`.
  - **Reverse `Shift+Tab`:** Wrapped cleanly from `"Close sheet"` back to `"Govt Schemes & Services Context"` and stepped backward inside the dialog on both `390×844` and `320×700`.
  - **`Escape` Close & Focus Restoration:** Pressing `Escape` closed `DetailSheet` and restored `focusable focused` directly to the opener `button "Consent (0/7)"` on both `390×844` and `320×700`.
  - **Console Errors:** `0` uncaught JS/React errors.
  - **Saved Evidence (`docs/evidence/phase_2/stage_2_7/workstream_4/`):** `01_detailsheet_keyboard_390.png`, `02_detailsheet_keyboard_320.png` *(note: Chrome MCP `evaluate_script` was not invoked due to the Windows OS dialog timeout, so verification relied on live DevTools keyboard events, accessibility tree `focusable focused` inspection, and visual focus-ring captures; narrow `<400px` full-viewport DevTools screenshot cropping on Windows does not reflect CSS overflow, which remained clean in `06_mobile_320_light_hardened.png`)*.

### Cross-Workstream Visual & Network Evidence (`20` Real Chromium PNGs Total)
- **Workstream 2 (`11` PNGs):** Desktop `1440×900` Light/Dark welcome & 4-part live response (`01`–`03`), Tablet `1024×768` (`04`), Mobile Web `390×844` Light/Dark + Telugu consent drawer (`05`–`07`), `?shell=mobile_app` Tab 5 `Assistant` (`08`), Narrow Mobile `320×700` (`09`), loading state (`10`), offline error + retry (`11`).
- **Workstream 3 (`7` PNGs + `get_network_request` Payloads):** Legacy `AITutor` non-competing mobile launcher (`01`), Journey A `0/7` zero-consent payload `reqid=1245` (`02`), Journey C 7-scheme `NEEDS_REVIEW` + `Disable All Scopes` `reqid=1248` (`03`) alongside Journey B Market-only `reqid=1247`, Journey D Hindi `language: "hi"` `reqid=1249` (`04`), Mobile `390×844` Dark (`05`), Narrow `320×700` Light (`06`), Offline/Retry `reqid=1607`/New Session (`07`).
- **Workstream 4 (`2` PNGs):** `01_detailsheet_keyboard_390.png`, `02_detailsheet_keyboard_320.png`.

### Audit Observations (Preserved Honestly Without History Rewriting)
- `frontend/src/utils/ruralServicesHelpers.ts` exports `STAGE_2_6_VERIFICATION_DATE = '2026-12-31'`, while `backend/services/assistant_safety.py` exports `STAGE_2_6_REFERENCE_VERIFICATION_DATE = '2026-12-30'`; this 1-day static verification-date offset is recorded as-is without modifying backend behavior.
- Historical Workstream 1–3 reports remain intact as point-in-time records (`Workstream 2`: `104/104` / `27.49s`; `Workstream 3`: `105/105` / `20.80s`; `TECHNICAL_DOCUMENTATION.md` §23.1 cited `26.18s` prior to the whitespace-trim commit build, updated cleanly in §23.2 with final `19.83s`).

---

## E. Security & Epistemic Limitations

1. **Consent & Zero Persistence:** All 7 consent flags default `False`; disabled scopes omit user context fields on the wire and bypass retrieval server-side; zero conversation or consent persistence exists in `localStorage`, `sessionStorage`, or SQLite.
2. **Stale Request Isolation:** `AbortController` + `sessionEpochRef` + `inFlightConsentCount` prevent aborted or pre-reset requests from mutating active session turns.
3. **Strict Epistemic Boundaries:** Runtime telemetry (`groq`/`gemini`/`rule_based_fallback`) never attests agricultural certainty; static Stage 2.6 scheme references stay separate from live AGMARKNET/Open-Meteo data; NASA POWER `GRIDDED_CLIMATOLOGY` never impersonates station sensors; user-entered SHC/Economics assumptions stay isolated in Section 2; AI outputs pass `cited_fact_ids` allowlist filtering + anti-fabrication regex gates (`validate_ai_explanation_safety`).
4. **Scheme & Integration Boundaries:** Official `.gov.in` portals (`PORTAL: VERIFIED`) stay distinct from per-scheme `ELIGIBILITY: NEEDS_REVIEW` and `REQUIRED DOCS: NEEDS_REVIEW`; live DBT, e-KYC, PMFBY claims, e-NAM auctions, and rural directories (dealers, soil labs, cold storages, KVKs, vets) remain explicitly `UNAVAILABLE`. Formal WCAG certification is **not** claimed.

---

## F. Deferred & Excluded Items

| Item | Classification | Status / Notes |
|---|---|---|
| Figma Page `09` (`AI Agricultural Assistant`) & Pages `18–20` (`Tr4IOGOReXXiRbXMjXwFIU`) | **DEFERRED** | `figma_figma` plugin unauthenticated (`24eg107c49@anurag.edu.in` unavailable); source-of-truth file untouched; Starter backup & Figma AI Agent unused. |
| Formal third-party WCAG conformance audit | **DEFERRED / NOT CLAIMED** | Live keyboard `DetailSheet` focus-trap check passed cleanly (`390×844`, `320×700`), but full accessibility certification is not claimed. |
| Voice STT/TTS (Bhashini) | **EXCLUDED (Stage 2.7 Scope)** | Explicitly withheld and surfaced in UI capabilities card. |
| Image/CV crop disease diagnosis & chemical dosages | **EXCLUDED (Stage 2.7 Scope)** | Withheld by design & blocked by backend safety gate. |
| Chat history DB / cross-session memory / RAG uploads | **EXCLUDED (Stage 2.7 Scope)** | Session-only React state only (`0` DB/storage persistence). |
| Admin governance UI & background cron automation | **EXCLUDED (Stage 2.7 Scope)** | Zero Admin/cron/retraining additions in Stage 2.7. |

---

## G. Git, Asset & Audit Integrity

- **Stage 2.7 Commit Chain on `main`:**
  - `27aacce` — `feat(phase2): add Stage 2.7 grounded agricultural AI backend` (Workstream 1)
  - `6797466` — `fix(phase2): preserve complete Stage 2.7 scheme provenance` (Workstream 1 parity fix)
  - `90951cb` — `feat(phase2): build grounded agricultural assistant frontend` (Workstream 2)
  - `10e88c9` — `fix(phase2): harden grounded assistant accessibility and integration` (Workstream 3)
  - Workstream 4 closure commit: `docs(phase2): close Stage 2.7 grounded agricultural assistant`
- **Protected Asset SHA-256 Verification (`6 / 6` Unchanged Throughout Stage 2.7):**
  - `backend/models/crop_price_v2.joblib`: `29799BD0AE5B9CECF431EFA7552B2E48EB96BD79F0002A7EDCBE23735060C82D`
  - `backend/models/metadata_v2.joblib`: `42760668E5E35055A1BECDB27234972011C56EC723CB0C107C601EACEE5059A1`
  - `backend/models/scaler_v2.joblib`: `E99A64F9E1B9E63376FCC1590BC2A2B4E6D211CD5CF320BCA7BECF2945E4B1BD`
  - `backend/data/agropulse_market.db`: `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6`
  - `backend/data/bhuvan_mandis_2026_12.gpkg.zip`: `6ED5E7B458CB27685E91EC274801FAF6043C43A61D1EF496F5DCB44D8F7256A0`
  - `backend/.env`: `463214709B115BF6E311783CF19D4FA9333497BE9DA4763BE5A9BA9DB5109ED3`
- **Untracked Phase 2C Audit Documents (`6 / 6` Intact in `docs/audits/phase_2c/`):** `DATA_AND_INTEGRATION_READINESS.md` (`7,012`), `FIGMA_TO_FRONTEND_TRACEABILITY.md` (`10,400`), `FRONTEND_BACKEND_API_GAP_MATRIX.md` (`7,327`), `IMPLEMENTATION_DEPENDENCY_MAP.md` (`3,435`), `PHASE_2C_IMPLEMENTATION_ROADMAP.md` (`10,929`), `PHASE_2C_READINESS_AUDIT.md` (`13,712`).

---

## H. Final Acceptance Statement

Phase 2 Stage 2.7 (`Source-Grounded AI Agricultural Assistant`, `/assistant`) is hereby closed as **`PARTIALLY COMPLETE`**:
- **Application Engineering, Privacy/Consent Security, Regression Suites & Multi-Viewport / Keyboard QA (`Workstreams 1–4`):** **Complete & Verified**.
- **Design Documentation (`Figma Page 09` & carry-over `Pages 18–20` in `Tr4IOGOReXXiRbXMjXwFIU`):** **Deferred** strictly due to `figma_figma` Education authentication unavailability (`24eg107c49@anurag.edu.in`).
