# AgroPulse-AI Phase 2 Stage 2.5 Implementation Report

**Milestone:** Phase 2 — Stage 2.5: Crop & Soil Intelligence (`/crop-soil`)  
**Status:** **CODE, TESTS, AND CHROME QA COMPLETE; FIGMA PAGE 19 DEFERRED (PER OPTION B)**  
**Branch / Repo:** `main` (`AgroPulse-AI`)  
**Verified Commits:**  
- `f8f514b` — `feat(crop-soil): implement Stage 2.5 data integrity, SHC validation, and nutrient math` (Workstream 1)  
- `b4915ec` — `feat(crop-soil): promote /crop-soil with Crop Explorer, SHC estimator, and IPM` (Workstreams 2 & 3)  
- `1397d1a` — `fix(crop-soil): prevent mid-word classification badge wrapping on cards` (Chrome QA layout polish)  
**Figma Page 19 Status:** **DEFERRED — BLOCKED PENDING FIGMA EDUCATION ACCOUNT REAUTHENTICATION**

---

## 1. Executive Summary

Phase 2 Stage 2.5 promotes `/crop-soil` off `PlannedModulePage` (`P2.3`) into a full, non-fabricated **Crop & Soil Intelligence** experience inside `AppShell`, aligned with Reference `03_weather_and_crop_soil_intelligence.webp`, Stage 2.1 semantic `--ap-*` tokens, and ChatGPT's 6 mandatory data-integrity safeguards:

1. **Crop Explorer (`/crops/registry` & `/crops/discovery`, Workspace Sync):** Surfaces all `198` canonical crops while strictly separating `VERIFIED_CROP` (`121`), `NEEDS_REVIEW` (`3`), and `UNKNOWN` (`74`) badges, search across aliases/local/AGMARKNET names, category & season filters, detailed provenance panels, and authenticated `/workspace/crops` bookmarking.
2. **User-Entered Soil Health Card & Nutrient Carrier Calculator:** Validates user-entered `N (kg/ha)`, `P` (`elemental P` vs `P₂O₅`, explicit conversion `×2.2914`), `K` (`elemental K` vs `K₂O`, explicit conversion `×1.2046`), `Soil pH`, and `Organic Carbon (%)`. Blank inputs remain `"Withheld — Enter Lab Values"`, fertilizer weights (`Urea 46% N`, `SSP 16% P₂O₅`, `DAP 18% N + 46% P₂O₅` with automatic N-credit deduction against Urea, `MOP 60% K₂O`) compute strictly from user-entered target doses and never infer prescriptions from pH/NPK status alone.
3. **NASA POWER `GWETROOT` Root-Zone Soil Wetness (`7` Anchors Only):** Exposes `GWETROOT` (`0–1` model index) strictly for the `7` verified NASA POWER market anchors by exact `canonicalMarketId` (`Gridded Index != Probe`), never extending coverage to unanchored locations.
4. **Heuristic Leaf Screening (`DiseaseScanner`) & Educational IPM Library:** Reuses existing `DiseaseScanner` (`POST /api/ai/detect-disease`) while keeping `"Heuristic Simulation — Not Verified Pathology CV Model"` prominent alongside a searchable cultural IPM reference library explicitly requiring local KVK & CIBRC label verification.
5. **Honest Unavailable Capabilities:** Explicitly discloses unavailable Direct Soil Sensors, Soil Lab Lookup DB, Field Parcel Geometry / Satellite NDVI, Verified CV Pathology Models, and Farm-Specific Soil-Suitability ML Models without synthetic parcel maps or invented greenness scores.

---

## 2. Modified & Created Files Inventory

| File | Purpose | Commit |
|---|---|---|
| [`frontend/src/components/cropSoil/cropSoilHelpers.ts`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/components/cropSoil/cropSoilHelpers.ts) | Pure crop classification, SHC validation, elemental/oxide P & K conversions, Urea/SSP/DAP(N-credit)/MOP formulas, `GWETROOT` boundary, IPM & unavailable capability registry | `f8f514b` |
| [`frontend/src/components/cropSoil/CropSoilIntelligenceView.tsx`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/components/cropSoil/CropSoilIntelligenceView.tsx) | Three-tab Stage 2.5 module (`Crop Explorer`, `SHC & Nutrient Math`, `Leaf Screening & IPM`), `RadialProgressRing`, saved-crop CRUD & honest unavailability disclosures | `b4915ec`, `1397d1a` |
| [`frontend/src/pages/CropSoilIntelligencePage.tsx`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/pages/CropSoilIntelligencePage.tsx) | `<AppShell>` page container for `/crop-soil` | `b4915ec` |
| [`frontend/src/App.tsx`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/App.tsx) | Promotes `/crop-soil` off `PlannedModulePage` onto lazy `CropSoilIntelligencePage` | `b4915ec` |
| [`frontend/src/config/navigation.ts`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/config/navigation.ts) | Marks `cropSoil` module `'implemented'` | `b4915ec` |
| [`frontend/tests/phase2Stage25CropSoil.test.mjs`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/tests/phase2Stage25CropSoil.test.mjs) | Unit & regression suite for Workstreams 1–3 (`89` total passing frontend tests) | `f8f514b`, `b4915ec` |
| [`docs/evidence/phase_2/stage_2_5/live_*.png`](file:///c:/AgroPulseAI/AgroPulse-AI/docs/evidence/phase_2/stage_2_5/) | `10` verified Chrome QA screenshots across all required viewports & Light/Dark modes | Final doc commit |

---

## 3. Verification Results & Baseline Integrity

1. **Frontend (`node --test tests/*.test.mjs`):** `89 / 89` passed (`0` failed, `0` skipped; `4` Stage 2.5 tests in `phase2Stage25CropSoil.test.mjs`).
2. **TypeScript / ESLint / Vite / npm audit:** `npx tsc --noEmit` (`0` errors), `npm run lint` (`0` errors), `npm run build` (`vite build` in `19.18s`), `npm audit --omit=dev` (`0` vulnerabilities).
3. **Backend (`python -m unittest discover -s tests -v`):** Ran `185` tests in `190.449s` — `OK` (`0` failures, `0` errors).
4. **Live Chrome Multi-Experience QA (`http://localhost:5173/`, `http://127.0.0.1:8000`):** Verified `10` captures (`live_01`–`live_10`) covering `/crop-soil` Tabs `01`–`03`, SHC default `"Withheld"` + `Load Illustrative SHC Example` (`RadialProgressRing` pH `6.8`, Urea `141.6 kg`, DAP `88 kg` with `15.8 kg` N credit, MOP `54 kg`, `GWETROOT` `0.51`), `1440×900` Light/Dark, `1024×768`, `390×844` Mobile Web, `320×700` Narrow Mobile, `390×844` Mobile App-Style (`?shell=mobile_app`) Light/Dark, and `/dashboard?tab=ai-health` regression (`0` uncaught JS/5xx errors; all API requests `HTTP 200` except expected guest `401` on `/auth/refresh` & `/auth/me`). Re-captured `live_01` & `live_05` after fixing mid-word card badge wrapping (`1397d1a`).
5. **Protected Asset SHA-256 Checksums (`6 / 6` exact baseline match):**
   - `crop_price_v2.joblib`: `29799BD0AE5B9CECF431EFA7552B2E48EB96BD79F0002A7EDCBE23735060C82D`
   - `metadata_v2.joblib`: `42760668E5E35055A1BECDB27234972011C56EC723CB0C107C601EACEE5059A1`
   - `scaler_v2.joblib`: `E99A64F9E1B9E63376FCC1590BC2A2B4E6D211CD5CF320BCA7BECF2945E4B1BD`
   - `agropulse_market.db`: `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6`
   - `bhuvan_mandis_2026_12.gpkg.zip`: `6ED5E7B458CB27685E91EC274801FAF6043C43A61D1EF496F5DCB44D8F7256A0`
   - `backend/.env`: `463214709B115BF6E311783CF19D4FA9333497BE9DA4763BE5A9BA9DB5109ED3`
   - Six untracked Phase 2C audit documents in `docs/audits/` preserved untouched.

---

## 4. Deferred Figma Backlog

- **Figma Page 18 (`18 — Phase 2.4 Weather & Climate Intelligence`):** `DEFERRED — EDUCATION ACCOUNT REAUTHENTICATION REQUIRED`.
- **Figma Page 19 (`19 — Phase 2.5 Crop & Soil Intelligence`):** `DEFERRED — EDUCATION ACCOUNT REAUTHENTICATION REQUIRED` in [`Tr4IOGOReXXiRbXMjXwFIU`](https://www.figma.com/design/Tr4IOGOReXXiRbXMjXwFIU). Will be built sequentially alongside Page 18 once `24eg107c49@anurag.edu.in` is reconnected in Antigravity Plugins Manager.
