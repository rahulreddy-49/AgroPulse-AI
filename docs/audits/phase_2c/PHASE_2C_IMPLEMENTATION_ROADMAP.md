# AgroPulse-AI — Phase 2C Prioritized Implementation Roadmap (`P0–P5`)

**Governing Rule:** Every milestone delivers independently testable end-to-end slices grounded in real verified data. No milestone may present synthetic heuristics (`ArbitragePanel`, `DiseaseScanner`, `/predict`), blocked feeds (`FAOSTAT`), or unverified partner APIs (`e-NAM` settlement) as live production features.

---

## P0 — Foundation & Critical Blockers

### P0.1 Unified App Shell, `--ap-*` Design System & Core Route Refactor (`Complexity: L`)
- **Scope:** Introduce semantic Light+Dark CSS tokens (`AgroPulse Semantic`), build core reusable React primitives (`AppShell`, `SidebarNavItem`, `CompactRailItem`, configurable `MobileBottomNav` + `More` overflow sheet, `ProvenanceBadge`, `DataStateBanner`, `ContextSelector`, `KpiMetricCard`, `ActionButton` `>=44px` touch targets), refactor `App.tsx` multi-route architecture with `Dashboard.tsx` cleanly decomposed, and bind live metadata (`/model-info` `v2.1.0`, `/market/coverage`, `/forecast/statistical/coverage`) dynamically.
- **Dependencies:** Approved Figma `00 — Design System & Components` (`3:2`).
- **Frontend Work:** Shared `src/styles/tokens.css`, `src/components/ui/*`, Light/Dark mode persistence, global context provider `(country, state, district, market, crop, role)`.
- **Backend Work:** Add non-secret `ai_providers` & `rate_limiter` summary fields cleanly to `GET /health` so shell badges inspect live state accurately.
- **Data Requirements:** Existing SQLite read APIs.
- **Tests:** Existing `41` frontend tests + new unit/DOM tests covering token contrast, mobile `320px/390px` `>=44px` targets, dynamic `/model-info` rendering, and `More` sheet routing.
- **Acceptance Criteria:** Zero horizontal overflow at `320px–1440px`, both Light and Dark themes pass `>=4.5:1` text contrast, zero hardcoded Figma placeholder numbers (`v2.0.0` / `0.9582`).
- **Risks:** Breaking existing `Dashboard.tsx` tab deep-links -> mitigate via compatibility redirect routes & preserving all existing test IDs/labels until deprecated.

### P0.2 SQLite `WAL` Migration, Bounded Forecast Cache & Auth Foundation (`Complexity: L`)
- **Scope:** Enable SQLite `PRAGMA journal_mode=WAL`, verify `StatisticalForecastService` read cache across concurrent load, lock down `GET /external/import-runs` behind admin/auth policy if needed, and scaffold JWT/session User Auth + `7`-Role RBAC schema (`users`, `user_sessions`, `audit_logs`).
- **Dependencies:** `backend/main.py`, `rate_limiter.py`, `statistical_forecast_service.py`.
- **Frontend Work:** Login / Role Selector modal + explicit Guest vs Authenticated Workspace disclosure + protected `/admin` route guard.
- **Backend Work:** Passwordless OTP / email or dev-seeded credential auth routes (`/auth/*`), RBAC middleware (`PLATFORM_ADMIN`, `FARMER`, `TRADER`, `FPO`, etc.), WAL init script.
- **Data Requirements:** Isolated relational tables (`users`, `user_workspaces`, `audit_logs`) without altering `market_observations`.
- **Tests:** Backend unit + integration tests proving least-privilege (`403 Forbidden` for Farmer on `/admin/*`), WAL read concurrency, and forecast cache parity (`20`-client p95 `<300ms`).
- **Risks:** Mixing operational user tables into `agropulse_market.db` -> mitigate by isolating `agropulse_app.db` (users/lots/budgets/audit) from `agropulse_market.db` (market observations/geo).

---

## P1 — Core Agricultural Intelligence (`Workspace`, `Markets`, `Comparison`, `Global Explorer`)

### P1.1 Workspace Home & Market Intelligence Hub (`Complexity: M`)
- **Scope:** Implement Figma `01 — Desktop Dashboard` (`Workspace Home`) and `02 — Market Intelligence` aligned screens, connected with persisted `followed_crops` & `followed_mandis` (authenticated) or ephemeral session state (guest), plus `h=3` statistical baseline card & isolated EC/World Bank benchmark views.
- **Dependencies:** `P0.1`, `P0.2`.
- **Tests:** API persistence tests for `GET/PUT /workspace/preferences`, live preset verification (`Nizamabad · Turmeric`), and Light/Dark Playwright/DOM checks.
- **Acceptance Criteria:** Explicit `"Arrival Volume Unavailable in AGMARKNET"` & `"No Verified Quote Today"` states render cleanly without fallback synthesis.

### P1.2 Real Cross-Mandi Spread Comparator & Verified Geocoding Wave 1 (`Complexity: L`)
- **Scope:** Replace static `ArbitragePanel` (`APMC_HUBS` PRNG) with Figma `03 — Market Comparison`: real SQLite cross-mandi spread calculation (`GET /market/compare-spreads`), strict `(crop, variety, grade)` + unit matching, verified `lat/lng` geodesic distance (`133` -> target `>=600` verified Indian APMC coordinates via LGD crosswalk), and separate listing of unlocated estimates (`Abohar` Incomplete Estimate pattern).
- **Dependencies:** `P0.1`, verified LGD/APMC geocoding batch script (provenance-checked, never guessed coords!).
- **Tests:** Backend unit tests verifying grade mismatch rejection, unlocated market exclusion from pins/freight math, and exact net margin arithmetic.

### P1.3 Enhanced Global Explorer v2 (`Complexity: M`)
- **Scope:** Upgrade existing `/explorer` (`GlobalExplorerPage.tsx`) to match Figma `10 — Global Explorer`: disambiguated multi-country `/geo/search` (`Hyderabad IN` vs `PK`), 6 independent toggleable layers (Admin Boundaries separating Electoral `4,659`, Market Network strictly showing `133` verified pins vs `2,228` unlocated, Crop/Soil unavailable honesty overlays, NASA `7`-anchor vs Open-Meteo split), standalone Brazil/Region Coverage Comparison Compatibility Gate, Straight-Line Geodesic disclosure, 6-card Provenance Register (`FAOSTAT BLOCKED`), and Coverage Gap Planning view.
- **Dependencies:** `P0.1`, existing `/geo/*` endpoints.
- **Tests:** Search disambiguation tests + assertion that zero unlocated markets render coordinates on Leaflet.

---

## P2 — Farmer Decision Tools & Workflows (`Weather`, `Farm Economics`, `Crop & Soil`)

### P2.1 Weather & Climate Farm Activity Windows (`Complexity: M`)
- **Scope:** Implement Figma `05 — Weather & Climate Intelligence` matching screens combining 7-day Open-Meteo forecast with deterministic agronomy activity windows (`Spraying`, `Irrigation`, `Harvest`, `Storage` confirm rules) and explicit NASA POWER `7`-anchor gridded agroclimatology (`expandable to geocoded hubs in separate ingestion batches`).
- **Dependencies:** `P0.1`, `/weather`, `/weather/history`.

### P2.2 Real Farm Economics & Profitability Planner (`Complexity: L`)
- **Scope:** Replace toy 3-slider `ProfitSimulator.tsx` with Figma `06 — Farm Economics`: 9 Cost Categories (`A–I`) cleanly separating recorded vs owner-estimated inputs, exact break-even price/yield formulas, statistical `p10–p90` scenario cards, `5×4` sensitivity grid, and Hold-vs-Sell storage margin comparison persisted per user workspace.
- **Dependencies:** `P0.2` (`agropulse_app.db`), `P1.1`.

### P2.3 Soil Health Card Interpreter, IPM Library & Leaf Scanner Guard (`Complexity: L`)
- **Scope:** Implement Figma `07 — Crop & Soil Intelligence`: Soil Health Card manual form + deterministic `Urea/DAP/MOP` bag calculator, verified ICAR Crop Suitability & IPM/PHI reference viewer (`once licensed`), and relabeled `DiseaseScanner` enforcing pre-upload non-CV disclosure + KVK escalation (`until a real ONNX/PyTorch vision model is trained & validated in P4/P5`).
- **Dependencies:** `P0.1`, ICAR/SHC nutrient sufficiency thresholds table.

---

## P3 — AI Intelligence Layer, Digital Marketplace Prep & Rural Services

### P3.1 Provenance-Structured 4-Part AI Copilot & Context Permissions (`Complexity: L`)
- **Scope:** Upgrade `AITutor.tsx` + `POST /chat` / `GET /advice` to match Figma `09 — AI Agricultural Assistant`: persistent Slide-Over Drawer + Full Workspace, toggleable user consent permissions rail, structured 4-part cards (`What Data Shows` / `What System Calculates` / `AI Explains` / `What Remains Unknown`), expandable citations with source timestamps, 7-role response framing, and human confirmation gates before drafted workflow actions. Voice/OCR attachment slots added cleanly only once STT/OCR provider terms & pipelines are verified.
- **Dependencies:** `P0.2`, `groq_service.py`, `gemini_service.py`.

### P3.2 Digital Marketplace Prep (`e-NAM` Compliant Non-Financial Workflows) (`Complexity: M`)
- **Scope:** Implement Figma `04 — Digital Marketplace`: Pre-Mandi Dispatch/Lot Prep cards, Reserve Floor & Bid/Offer Evaluator against live AGMARKNET curves, APMC Commission Calculator (`configurable state fees`), and external official `enam.gov.in` deep-links. Live e-NAM bidding/payment settlement (`AUTH_FINANCIAL_OP`) remains hard-disabled behind future partner integration flags.
- **Dependencies:** `P0.2`, `P1.2`.

### P3.3 Rural Services & Kisan Suvidha Companion Hub (`Complexity: M–L`)
- **Scope:** Implement Figma `08 — Rural Services & Kisan Suvidha`: Offline-ready Helpline bar (`tel:18001801551`), independent PMFBY premium share calculator & `72h` loss checklist, official scheme eligibility checklist with citation dates, regional language toggles (`Noto Sans` scripts verified), and directory shells for Soil Labs / Input Dealers / Cold Storage / Vet Hospitals populated **strictly after dataset license audits clear**.
- **Dependencies:** `P0.1`, official directory license audits (`REQUIRES_INVESTIGATION`).

---

## P4 — Enterprise Administration & Advanced Governance (`Data Lab & Admin`)

### P4.1 Unified 12-Area Data Lab & Admin Console (`Complexity: XL`)
- **Scope:** Upgrade `DataUpload.tsx` into full Figma `11 — Data Lab & Admin` behind `PLATFORM_ADMIN` RBAC: Live Overview Health, Source Registry (`ACTIVE`, `LIMITED`, `CANDIDATE`, `BLOCKED: FAOSTAT`), Pipeline & Ingestion Monitor (`NOT CONFIGURED` cron honesty), Schema Data Dictionary (`₹/qtl` vs `EUR/t` vs `°C` strict isolation), Data Quality Quarantine/Review Queue (`HUMAN REVIEW REQUIRED`), 9-Step CSV Upload Schema/Unit/Confirm Workflow, Live Model Registry (`metadata_v2.joblib` `v2.1.0` + `12/153` forecast series), AI Provider Ops, 7-Role RBAC Manager, Persistent `audit_logs` Viewer, and Security Incident / Infrastructure Prerequisites checklist.
- **Dependencies:** `P0.2`, `P1–P3`.

---

## P5 — Production Readiness, Multi-Worker Scale & External Legal Clearances

### P5.1 Provisioned Multi-Worker Cloud Stack & Security Sign-Off (`Complexity: M–L`)
- **Scope:** Provision live Redis instance (`RATE_LIMIT_BACKEND=redis`), configure explicit `TRUSTED_PROXY_CIDRS` behind TLS Nginx, verify multi-worker Uvicorn `--no-proxy-headers` rate-limit enforcement, configure automated encrypted backups on `/var/lib/agropulse/`, APM latency alerts, penetration test, and conditional future waves (`Real CV Vision Model`, `Multilingual Bhashini Voice`, cleared `FAOSTAT` dual-gate ingestion).
- **Dependencies:** All P0–P4 milestones + hosting environment & legal approvals.
