# AgroPulse-AI — Phase 2 Stage 2.7 Workstream 2 Report

**Stage / Workstream:** Phase 2 Stage 2.7 — Workstream 2 (`Dedicated Source-Grounded AI Agricultural Assistant — Frontend Implementation`)  
**Starting Git Baseline:** `6797466880cb772be6001b9530a6b4f0c13052b1` (`main == origin/main`)  
**Status:** **Workstream 2 Complete (Workstreams 3–4 Gated; Figma Page 09 Workstream 2 Documentation Explicitly Deferred)**  

---

## 1. Frontend Architecture & Promoted Route

- **Route Promoted:** `/assistant` in `frontend/src/App.tsx` now lazy-loads `GroundedAssistantPage` (`frontend/src/pages/GroundedAssistantPage.tsx`), replacing `<PlannedModulePage milestone="P3.1">`.
- **Navigation Sync:** `frontend/src/config/navigation.ts` updates the `assistant` module status from `'partial'` to `'implemented'` (`subLabel: 'Grounded 4-Part Decision Copilot'`). Mobile App-Style bottom navigation (`?shell=mobile_app`, tab 5 `Assistant`) routes directly into `/assistant` inside the shared `AppShell`.
- **Legacy Tutor Alignment:** `frontend/src/components/AITutor.tsx` adds a non-competing `Grounded Assistant` link to `/assistant` and removes stale demo disease-dosage copy (`targeted treatment dosages`) in favor of non-prescriptive guidance routing to `/crop-soil` and `/assistant`, without refactoring `Dashboard.tsx`.

---

## 2. Implemented Files (`16` Deliverables + `11` QA Screenshots)

### New Frontend Modules & Tests
1. `frontend/src/api/assistantService.ts` — Typed `POST /chat/grounded` client aligned 1-to-1 with `backend/schemas/grounded_assistant.py`, strict `buildGroundedChatPayload` (strips unconsented context objects cleanly), fail-closed `validateGroundedResponseShape`, and `normalizeGroundedApiError`.
2. `frontend/src/components/assistant/groundedAssistantHelpers.ts` — Zero-default consent builder (`createDefaultAssistantConsent`), EN/HI/TE localization dictionary (`translateAssistantText`), category prompt definitions, semantic status badge helpers, grounded follow-up derivation, and clipboard formatter.
3. `frontend/src/components/assistant/GroundedConsentPanel.tsx` — Independent opt-in consent toggles (all 7 default `OFF`), `Disable All Scopes`, active counter, and opt-in user input controls for Crop, Location, Soil, and Economics scopes.
4. `frontend/src/components/assistant/GroundedResponseCard.tsx` — Four-part epistemic renderer (`1. Verified Data`, `2. User Inputs & Derived Calculations`, `3. AI Explanation`, `4. Unknown Gaps & Next Steps`) with separated runtime telemetry pill, scheme review flags (`Portal` vs `Eligibility` vs `Required Docs`), Copy Answer, Loading, and Error/Retry recovery.
5. `frontend/src/components/assistant/GroundedAssistantView.tsx` — Complete responsive Light/Dark workspace integrated with `AppShell`, `PageHeader` (`assistant-pulse`), welcome capability boundaries, suggested categories, in-memory session chat stream (`0` `localStorage`/`sessionStorage`/DB persistence), and mobile `DetailSheet` consent drawer.
6. `frontend/src/pages/GroundedAssistantPage.tsx` — Route page wrapping `GroundedAssistantView` inside `AppShell`.
7. `frontend/tests/phase2Stage27Assistant.test.mjs` — Deterministic Node unit & component tests covering route promotion, 7-scope consent defaults, disabled-scope wire exclusion, EN/HI/TE localization, zero persistent browser storage, 4-part epistemic rendering, `NEEDS_REVIEW` scheme badges, error retry, and fallback telemetry.

### Modified Existing Files
8. `frontend/src/App.tsx`
9. `frontend/src/config/navigation.ts`
10. `frontend/src/components/AITutor.tsx`
11. `docs/TECHNICAL_DOCUMENTATION.md`

---

## 3. Consent, Provenance & Accessibility Behavior

- **Strict Opt-In Privacy:** All 7 consent flags (`crop_context`, `location_context`, `weather_context`, `soil_context`, `economics_context`, `market_context`, `scheme_context`) initialize `false` in React session memory and stay untouched across questions unless toggled manually by the user (`Disable All Scopes` clears all flags; `New Session` clears session turns and aborts in-flight requests).
- **No Persistence:** Verified zero `localStorage`, `sessionStorage`, or backend chat DB persistence.
- **Scheme Metadata Parity:** Curated scheme cards (`pm-kusum`, `pmfby`, `kcc-miss`, `pm-kisan`, `soil-health-card`, `e-nam`, `agriculture-infrastructure-fund`) display `Portal: Verified` independently from `Eligibility: Needs Review`, `Required Docs: Needs Review`, and `No Live Status API` badges.
- **Form Accessibility:** Every toggle, textarea, select, and optional numeric input declares explicit `id`, `name`, `label`/`aria-label`, and `>=36px–56px` touch targets.

---

## 4. Verification, Build & Browser QA Results

### Automated Checks (Post-Final Edit)
- **Frontend Unit Tests (`node --test tests/*.test.mjs`):** **`104 / 104` passed** (`1850.95ms`, `0` failed, `0` skipped — includes `4` new Stage 2.7 test blocks).
- **TypeScript (`npx tsc --noEmit`):** **`0` errors**.
- **ESLint (`npm run lint`):** **`0` errors**.
- **Production Vite Build (`npm run build`):** **Passed (`27.49s`)** (`GroundedAssistantPage-BGQorRwe.js: 61.10 kB | gzip: 16.46 kB`).
- **Production Dependency Audit (`npm audit --omit=dev`):** **`0` vulnerabilities**.

### Live Browser Multi-Viewport QA (`docs/evidence/phase_2/stage_2_7/workstream_2/`)
Verified live against FastAPI (`127.0.0.1:8000`) & Vite (`localhost:5173`) with `0` uncaught JS/React errors across `11` saved PNG captures:
1. `01_desktop_1440_light_welcome.png` (`1440x900` Light Welcome & `0/7` consent)
2. `02_desktop_1440_light_consent_and_response.png` (`1440x900` Light 5/7 consent live Nizamabad Turmeric `16,006.00 INR/qtl` + weather + PMFBY 4-section response)
3. `03_desktop_1440_dark_response.png` (`1440x900` Dark 4-section response contrast)
4. `04_tablet_1024_light_welcome.png` (`1024x768` Tablet header/grid)
5. `05_mobile_web_390_light_welcome.png` (`390x844` Mobile Web welcome + sticky bar)
6. `06_mobile_web_390_consent_sheet_and_telugu.png` (`390x844` Telugu consent `DetailSheet` drawer)
7. `07_mobile_web_390_dark_response.png` (`390x844` Dark Telugu PM-KUSUM/KCC response)
8. `08_mobile_app_390_light_assistant_tab.png` (`390x844` `?shell=mobile_app` 5th tab Assistant active on `/assistant`)
9. `09_mobile_narrow_320_light.png` (`320x700` narrow mobile wrapping, 0 overflow)
10. `10_loading_state.png` (`1440x900` live `"Grounding evidence..."` loading skeleton)
11. `11_desktop_error_retry.png` (`1440x900` Offline error alert + working `Retry` recovery)

---

## 5. Figma Deferral & Exclusions Preserved

- **Figma Status (`DEFERRED`):** `list_plugin_accounts` confirmed `figma_figma` plugin is not signed in (`24eg107c49@anurag.edu.in` Education authentication unavailable in this session). Figma updates for Page `09` (`AI Agricultural Assistant`) and deferred Pages `18–20` remain strictly `DEFERRED` without fabrication or Starter backup substitution.
- **Explicitly Excluded:** Chat persistence/DB history, voice STT/TTS (Bhashini), CV leaf diagnosis/dosage prescriptions, freeform document RAG, live govt APIs, Admin UI, cron jobs, and `Dashboard.tsx` refactoring.
