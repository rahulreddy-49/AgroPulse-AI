# AgroPulse-AI — Phase 2C: Product-Wide Design-to-Engineering Readiness Audit

**Audit Classification:** STRICT READ-ONLY TECHNICAL AUDIT (No Application Code, DB, Model, `.env`, Figma, or Git Changes)
**Repository:** `C:\AgroPulseAI\AgroPulse-AI` (`https://github.com/rahulreddy-49/AgroPulse-AI`)
**GitHub Baseline Inspected:** Branch `main`, `HEAD = ba35ccd10c4e4f9ab7c13cc3ed6b4a1613c5bf4d`, Pre-audit working tree: clean (`0` modified, `0` untracked, `0` staged)
**Figma Source of Truth Inspected:** `https://www.figma.com/design/Tr4IOGOReXXiRbXMjXwFIU` (`12` pages, `3` variable collections, `8` text styles, `1` effect style, `54` component/variant nodes)

---

## 1. Executive Verdict & Readiness Summary

AgroPulse-AI has completed all **12 Phase 2B Figma design milestones** (`00 — Design System & Components` through `11 — Data Lab & Admin`) with disciplined data provenance, responsive desktop/tablet/mobile Light & Dark specifications, zero Figma AI Agent calls, and a stabilized pre-Figma codebase (`M6.1–M6.3` committed cleanly on `main`; `41/41` frontend tests and `npx tsc --noEmit` passing read-only).

However, **the application is NOT ready for ad-hoc feature coding across all 12 screens**. Bridging the approved Figma designs to production software reveals **seven structural readiness gaps**:

1. **Fragmented Frontend Shell & Legacy Monolith:** `frontend/src/App.tsx` exposes only 4 routes (`/`, `/dashboard`, `/explorer`, `/forecasts`), while `Dashboard.tsx` (`1,629` lines) crowds 10 disparate tabs into one legacy dark-default component (`useState(true)`). Only **1** of the **11** screen pillars (`/explorer` + `/forecasts` sub-pieces) approaches the unified Figma shell; **6** modules (Comparison net-margin, Digital Marketplace Prep, Farm Economics v2, Crop & Soil Intelligence, Rural Services/Kisan Suvidha, Full Data Lab & Admin Console) are mostly `MISSING` or `DEMO OR SIMULATED`.
2. **UI Theme & Design System Token Gap:** `frontend/src/index.css` relies on ad-hoc Tailwind classes rather than the Figma `--ap-*` semantic light/dark token architecture (`AgroPulse Semantic`, `VariableCollectionId:3:28`).
3. **Zero User Authentication, RBAC, or Workspace Persistence:** Only `require_admin_api_key` (`X-Admin-API-Key`) protects `POST /upload`, `/admin/ingest/data-gov`, and `/admin/ingest/data-gov/historical`. None of the 7 Figma roles (`Farmer`, `Trader`, `FPO`, `AgriBusiness`, `Researcher`, `Advisor`, `Platform Admin`) has login sessions, saved locations/crops, lot drafts, budgets, or audit trails.
4. **Figma-to-Code Fact Discrepancies Identified (Must Fix Dynamically):**
   - **ML Artifact Metadata Drift:** `backend/models/metadata_v2.joblib` on disk is **`v2.1.0`** (`R2 = 0.8753`, `samples = 160`, `training_source = "uploaded_csv"`), whereas Step 12 Figma mockups referenced `v2.0.0` (`R² = 0.9582`). Live UI must bind `/model-info` dynamically instead of hardcoding version/R².
   - **AI Provider Model ID Drift:** `groq_service.py` defaults to `qwen/qwen3.8-27b` (`openai/gpt-oss-120b` is in `FALLBACK_GROQ_MODELS`), and `gemini_service.py` defaults to `gemini-flash-latest` (`gemma-4-31b-it` fallback), whereas Step 12 Figma displayed `openai/gpt-oss-120b` and `gemini-3.8-flash`.
   - **Mobile Bottom Nav Divergence:** `MobileBottomNav` (`3:123`) defines 5 slots (`Home`, `Markets`, `Compare`, `Trade`, `AI`), while `FIGMA_DESIGN_BRIEF.md` defines `Home / Markets / Field Care / AI Tutor / More`. A shared `More` overflow sheet is required so all 11 modules stay reachable on `320px–390px` screens.
5. **Market & Weather Coverage Constraints (Hard Data Limits):** Only `133 / 2,361` markets have verified coordinates (`2,228` unlocated), NASA POWER gridded weather covers `7` markets (`10,285` rows), and only `12 / 153` statistical forecast series qualify at `h=1,3` (`11 / 153` at `h=7`). Missing directory datasets (input dealers, WDRA warehouses, soil labs, CIB&RC IPM, PMFBY rules) do not exist in SQLite yet.
6. **Production Database & Distributed Infra Prerequisites:** SQLite `agropulse_market.db` runs in `journal_mode=delete` (not `WAL`), Redis is unprovisioned locally (single-worker in-memory sliding window active in `rate_limiter.py`), and TLS/offsite backups/monitoring remain operational prerequisites.
7. **Simulated Features Requiring Quarantine/Replacement:** `ArbitragePanel` (`APMC_HUBS` PRNG), `DiseaseScanner` (SHA-256 byte-hash templates), `/predict` (synthetic RF CSV schema), and `ProfitSimulator` (toy math) cannot serve as production intelligence.

---

## 2. Verified Git Baseline

| Check | Verified Read-Only Output |
| :--- | :--- |
| Current Branch | `main` |
| Current `HEAD` Commit | `ba35ccd10c4e4f9ab7c13cc3ed6b4a1613c5bf4d` |
| Recent Commits (`main`) | `ba35ccd` Phase 2A Blueprint -> `96a1802` M6.3 Rate Limiting -> `81ccfcb` M6.2 Geo AbortError -> `98684dd` M6.1 Gemini Client -> `ca43841` M5 Stabilization |
| Pre-Audit Working Tree | Clean (`git status --short` empty) |
| Post-Audit App/DB/Model/Figma Status | Unchanged (new proposed reports placed solely in `docs/audits/phase_2c/`) |

---

## 3. Complete Figma 12-Page Structural Audit (`Tr4IOGOReXXiRbXMjXwFIU`)

Verified via read-only Figma Plugin API inspection across all 12 pages:

| Page # | Figma Page Name (ID) | Primary Frame Dimensions & Themes Verified | Operational States Frame | Key Consistency & Implementation Observations |
| :---: | :--- | :--- | :--- | :--- |
| **00** | `00 — Design System & Components` (`3:2`) | 3 Variable Collections (`Primitives`, multi-mode `AgroPulse Semantic`, `Layout`), `8` Text Styles, `1` Effect Style, `54` component/variant nodes (`36` component families) | Reference library | Complete shared token system (`Light` + high-contrast `Dark`) + clean Indic Noto typography verified (`Telugu`, `Devanagari`, `Tamil`, `Kannada`, `Bengali`). |
| **01** | `01 — Desktop Dashboard` (`0:1`) | `7:2` Desktop (`1440×999`), `7:175` Tablet (`1024×984`), `7:275` Mobile (`390×1412`) | `7:165` States Reference | Single Light base frame (Dark tokens verified across all subsequent pages); `3-Day Statistical Baseline (h=3)` + owner cost breakdown; needs live workspace persistence (`P1`). |
| **02** | `02 — Market Intelligence` (`3:3`) | `4:2` Desktop (`1440×1886`), `5:118` Tablet (`1024×1296`), `5:272` Mobile (`390×1728`) | `5:382` (11 States) | Strong provenance & stage-split benchmark alignment (`AGMARKNET ₹/qtl`, `EC EUR/t`, `WB USD/mt`). |
| **03** | `03 — Market Comparison` (`8:2`) | `9:4` Light (`1440×1931`), `10:447` Dark (`1440×1931`), `9:628` Tablet (`1024×1021`), `9:768` Mobile (`390×1351`) | `9:867` (12 States) | Requires real SQLite cross-mandi spread calculation + unit/variety compatibility checks (`currently MISSING in backend`). |
| **04** | `04 — Digital Marketplace` (`11:4`) | `13:4` Light (`1440×2491`), `13:379` Dark (`1440×2491`), `13:754` Tablet (`1024×913`), `13:862` Mob L, `13:943` Mob D | `13:1024` (14 States) | Clean 4-tier e-NAM guardrail (`AUTH_FINANCIAL_OP` deferred); requires backend Lot Prep & Fee Calculator tables. |
| **05** | `05 — Weather & Climate Intelligence` (`15:4`) | `17:4` Light (`1440×1975`), `17:286` Dark (`1440×1975`), `19:344` Tablet (`1024×1069`), `19:461` Mob L, `19:541` Mob D | `19:621` (16 States) | Separates Open-Meteo Forecast from NASA POWER `7`-anchor gridded history cleanly. |
| **06** | `06 — Farm Economics` (`21:4`) | `22:4` Light (`1440×1618`), `22:269` Dark (`1440×1618`), `23:258` Tablet (`1024×706`), `23:352` Mob L, `23:413` Mob D | `23:474` (22 States) | `A–I` cost categories (`₹56,200`) + break-even (`₹892/qtl`) + 5×4 sensitivity matrix; legacy `ProfitSimulator.tsx` only has 3 sliders today. |
| **07** | `07 — Crop & Soil Intelligence` (`24:4`) | `25:4` Light (`1440×1489`), `27:433` Dark (`1440×1489`), `25:428` Tablet (`1024×474`), `25:503` Mob L, `25:561` Mob D | `26:360` (22 States) | Separates SHC inputs (`Urea/DAP/MOP`), ICAR IPM safety, and real vs heuristic leaf scanner (`no backend calculator yet`). |
| **08** | `08 — Rural Services & Kisan Suvidha` (`28:4`) | `29:4` Light (`1440×1593`), `29:228` Dark (`1440×1593`), `29:452` Tablet (`1024×414`), `29:519` Mob L, `29:570` Mob D | `30:370` (24 States) | All 13 Kisan Suvidha categories + verification tiers + masked PII (`XXXX-4821`); directories unimplemented in backend. |
| **09** | `09 — AI Agricultural Assistant` (`31:4`) | `33:4` Light (`1440×1048`), `33:189` Dark (`1440×1048`), `34:180` Tablet (`1024×488`), `34:250` Mob L, `34:303` Mob D | `35:292` (26 States) | 4-part epistemic answer separation, consent context rail, 7 roles, Groq/Gemini fallback; needs backend SSE/citation/session store. |
| **10** | `10 — Global Explorer` (`37:42`) | `38:4` Light (`1440×2238`), `41:390` Dark (`1440×2238`), `39:308` Tablet (`1024×712`), `39:411` Mob L, `39:470` Mob D | `39:529` (26 States) | Exact parity with SQLite (`252`/`234`/`6`/`12`, `133/2,361` pins, `FAOSTAT BLOCKED`). Existing `/explorer` lacks search disambiguation & spatial geodesic view. |
| **11** | `11 — Data Lab & Admin` (`42:50`) | `43:4` Light (`1440×2377`), `44:390` Dark (`1440×2377`), `43:940` Tablet (`1024×712`), `43:1026` Mob L, `43:1084` Mob D | `43:1142` (28 States) | Covers all 12 governance areas; currently only CSV `/upload` (`DataUpload.tsx`) and read-only `/external/import-runs` & `/market/coverage` exist. |

---

## 4. Critical Architectural Risks & Recommended First Milestone

### Top 5 Architectural Risks (Fact vs Inference)
1. **Verified Fact — Monolithic `Dashboard.tsx` & Token Mismatch:** Building the new 11 modules inside `Dashboard.tsx` (`1,629` lines) without first building the Shared Design Token Shell + Router Architecture will duplicate navigation, theme toggles, provenance badges, and context selectors across every milestone.
2. **Verified Fact — Static AI/Model Facts Risk:** Hardcoding Figma specimen numbers (`v2.0.0 / R² 0.9582`, `qwen` vs `openai/gpt-oss-120b`, `5 + 1` sources) into React components would immediately misrepresent the actual live `v2.1.0 / R² 0.8753` artifact and `groq_service.py` defaults.
3. **Inferred Risk — Client Auth & PII Leak Without RBAC Foundation:** Implementing Farm Economics, Lot Prep, Soil Card Vaults, or Admin Governance views before designing server-side authentication & RBAC risks putting owner financial/PII data into unauthenticated browser storage or unguarded routes.
4. **Verified Fact — Simulated Tools Still Mounted in `/dashboard`:** `ArbitragePanel.tsx`, `DiseaseScanner.tsx`, and `PredictionCard.tsx` (`/predict`) remain visible in the active frontend bundle; leaving them unreplaced or under-gated during incremental rollout weakens user trust.
5. **Verified Fact — Operational Single-Worker & `delete` Journal Mode:** Multi-worker Uvicorn scaling without Redis + SQLite `WAL` mode risks SQLite `database is locked` errors and bypassed rate limits.

### Recommended First Implementation Milestone (`P0 — Foundation, Token System & Shared App Shell`)
Begin implementation **NOT** with full feature screens, but with **P0: Unified Application Shell, Semantic Design System, Dynamic Runtime Metadata Strip & Operational Foundation** (plus small surgical PRs for Forecast Result Caching & Real Cross-Mandi Read Queries):
1. Implement CSS custom property tokens (`--ap-*` matching `AgroPulse Semantic` Light + Dark) + Tailwind v4 theme bridge and shared core component kit (`ProvenanceBadge`, `DataStateBanner`, `ContextSelector`, `KpiMetricCard`, `AppShell` desktop/tablet rail + configurable mobile `MobileBottomNav` + `More` drawer).
2. Refactor `App.tsx` routing structure so `/`, `/workspace`, `/markets`, `/forecasts`, `/explorer`, and placeholder coming-soon routes cleanly load inside the unified shell without breaking existing verified functionality (`41+` frontend tests preserved).
3. Wire all system badges (`Model Version`, `AI Provider Config`, `Coverage Counters`) dynamically from `/model-info`, `/health`, `/market/coverage`, and `/forecast/statistical/coverage`.
4. Provision SQLite `PRAGMA journal_mode=WAL` + bounded Forecast result cache + Redis rate-limit config validation readiness.

---

## 5. Sub-Documents in This Audit Package

| Document | Contents |
| :--- | :--- |
| [FIGMA_TO_FRONTEND_TRACEABILITY.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/audits/phase_2c/FIGMA_TO_FRONTEND_TRACEABILITY.md) | Page-by-page & component-by-component traceability matrix (`IMPLEMENTED` / `PARTIALLY IMPLEMENTED` / `MISSING` / `REQUIRES REFACTOR` / `BLOCKED BY DEPENDENCY`) + cross-module nav & theme reconciliation |
| [FRONTEND_BACKEND_API_GAP_MATRIX.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/audits/phase_2c/FRONTEND_BACKEND_API_GAP_MATRIX.md) | Full audit of all `42` existing API routes + exact missing backend endpoints, schemas, auth requirements & AI/rate-limit audits |
| [DATA_AND_INTEGRATION_READINESS.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/audits/phase_2c/DATA_AND_INTEGRATION_READINESS.md) | Verified SQLite table audit (`30` tables), `.joblib` artifact audit (`v2.1.0`), AI model defaults, external sources, and strict safety/blockage rules |
| [IMPLEMENTATION_DEPENDENCY_MAP.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/audits/phase_2c/IMPLEMENTATION_DEPENDENCY_MAP.md) | Topological dependency graph linking Design System, Auth/RBAC, Data Pipelines, AI Grounding, Core Market Modules, Farmer Utilities & Infra |
| [PHASE_2C_IMPLEMENTATION_ROADMAP.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/audits/phase_2c/PHASE_2C_IMPLEMENTATION_ROADMAP.md) | Prioritized `P0–P5` engineering roadmap with scope, dependencies, tests, acceptance criteria, risks & `S/M/L/XL` complexity sizing |
