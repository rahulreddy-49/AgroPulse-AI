# AgroPulse-AI — Figma Product Design Brief

**Baseline Commit:** `96a18025cf9bd3681b6ba6a4f3ee810987314c8d`
**Prerequisite Context:** Milestone 6.1–6.3 engineering stabilization completed; Phase 2A feature blueprint finalized. This brief governs **subsequent Figma exploration**—do not fabricate unverified datasets or hidden UI capabilities inside screens.

---

## 1. Product Positioning & Target Audiences

- **Positioning:** **Global Agricultural Decision Intelligence Platform**
- **Core Promise:** *From agricultural data to smarter decisions.*
- **Visual Persona:** Calm, authoritative agritech utility built for bright-sunlight rural phone legibility (`Light Mode` primary usability in fields) AND prolonged desktop analytical sessions (`Dark Mode` option), never flashy "crypto-neon" aesthetics that distract from data clarity.
- **Target Audiences Covered:** Farmers, Traders, FPOs, Agribusinesses, Researchers, Agricultural Advisors, and Platform Administrators.

---

## 2. Unified Information Architecture

Design a single, coherent responsive shell eliminating duplicated dashboards:

| Pillar | Route / Module | Core Purpose | Desktop Nav | Mobile Nav (`<=767px`) |
| :--- | :--- | :--- | :--- | :--- |
| **1. Workspace** | `/` / `/workspace` | Shared `My Agricultural Workspace` (pinned location/crops/mandis, today's weather & price cards, urgent alerts, saved scenarios) | Primary Top Rail Item 1 | Bottom Bar Tab 1 (`Home`) |
| **2. Markets & Trade** | `/markets`, `/forecasts` | Daily/Historical Market Curves, Causal `h=1,3,7` Forecasts (`/forecasts`), Real Spread/Arbitrage Comparator, Pre-Mandi Lot Prep & Bid Evaluator, Warehousing & Transport | Primary Top Rail Item 2 | Bottom Bar Tab 2 (`Markets`) |
| **3. Advisory & Field Care** | `/advisory` | Live 7-Day Weather & Alerts, NASA POWER Historical Soil Wetness/Rainfall, Plant Health Triage & Safe IPM Library, Soil Health Card Calculator & Lab Locator | Primary Top Rail Item 3 | Bottom Bar Tab 3 (`Field Care`) |
| **4. Farm Economics** | `/farm` | Cost-of-Cultivation Budgets, Break-Even Yield/Price, Hold-vs-Sell Storage Scenario, Crop Planning Matrix | Primary Top Rail Item 4 | Inside `More` / Quick Action |
| **5. Rural Services & Schemes** | `/services` | Kisan Call Center Helpline (`1800-180-1551`), KVK Directory, Input Dealers, Veterinary Care, PMFBY Insurance Estimator, Govt Schemes Eligibility Finder | Primary Top Rail Item 5 | Inside `More` |
| **6. Global Explorer & Data** | `/explorer` | Interactive Country -> Admin -> Village -> Market Boundary Map (`252` Countries, `243k`+ Admin Divisions), `198`+ Crop Registry, International Benchmarks (`EC` / `World Bank`), Data Coverage Matrix | Primary Top Rail Item 6 | Bottom Bar Tab 5 (`Explore` / `More`) |
| **7. Persistent AI Assistant** | Slide-Over Drawer + `/assistant` | Grounded AI Agronomy & Selling Copilot (text + future voice mic slot cleanly badged as future/P2 unless active) inheriting active Context Pill | Persistent Header Trigger + Split Drawer | Bottom Bar Tab 4 (`AI Tutor`) |
| **8. Operator / Admin** | `/admin` (Gated) | Readiness/Rate-Limit Health, Ingestion & Quarantine Audit, Crop/Mandi Mapping Queue, CSV Model Lab (`/upload`) | Secondary Role Footer Link | Secondary Role Menu |

**Persistent Global Context Header (Every Core Screen):**
- Interactive Context Selector: `[Flag / Country] • [State / District] • [Active Crop / Variety / Grade]`
- Quick Actions: Theme Switcher (`Light` / `Dark`), Role Focus Switcher (`Farmer / Trader / FPO / Researcher`), AI Assistant Trigger.

---

## 3. Complete Screen Inventory (`18` Core Frames for Figma Exploration)

### Brand & Onboarding (`2` Frames)
1. **Landing / Platform Overview (`/`):** Honest value proposition, live capability highlights vs transparent coverage metrics, primary CTA -> `Open Workspace` / `Check Statistical Forecasts`.
2. **Onboarding / Workspace Setup Modal or Flow:** Choose Role (`Farmer`, `Trader`, `FPO`, `Researcher`, `Agribusiness`, `Advisor`), Country -> District -> Mandi, and 1–5 Followed Crops.

### Primary Decision & Intelligence Screens (`10` Frames)
3. **My Agricultural Workspace (Personalized Home):** Followed crops summary cards, today's verified price or explicit `"No Quote Today"` state, 7-day rain/heat alert, quick actions (`Evaluate Bid`, `Soil Calculator`, `Ask AI`), Demo Mode Banner when `?mode=demo`.
4. **Market Intelligence Hub (`/markets`):** Observed Daily History / Monthly Avg / Price Spread switcher, Variety & Grade chips, arrival-volume availability disclosure, International Benchmarks side panel (`EUR/tonne`, `USD/mt` strictly separated).
5. **Causal Statistical Forecasting (`/forecasts`):** Coverage summary bar (`12` eligible / `153` series), explicit `(market, crop, variety, grade)` disambiguation selectors, `h=1 / 3 / 7` tabs, `p10–p90` interval band chart, all `7` eligibility/unavailable states designed explicitly (never zero-substituted!).
6. **Trade Prep & Smart Selling (`/markets/trade`):**
   - Bid / Offer Evaluator (`Entered Bid vs Verified Modal & Freight-Adjusted Mandis`)
   - Cross-Mandi Net Margin Comparator (verified coords only!)
   - Pre-Mandi Lot Prep Sheet (clearly badged `Internal Prep Note — Not Official e-NAM Gate Receipt`) + External Official e-NAM Portal Handoff link.
7. **Weather & Agroclimatology (`/advisory/weather`):** 7-day live forecast with WMO icons + spray/harvest risk posture + separated 365-day NASA POWER historical rainfall & root wetness chart (`gridded non-station` disclosure).
8. **Crop Protection & Plant Health (`/advisory/protection`):** Dual-tab: (a) Verified IPM Pest & Safe Chemical PHI Reference Library, (b) Leaf Screening Triage (prominently disclosing current heuristic simulation status / future CV confidence gate + instant Helpline/KVK escalation card).
9. **Soil Health Card & Lab Finder (`/advisory/soil`):** Manual `N/P/K/pH/OC` form + future OCR upload slot -> exact Urea/DAP/MOP bag dosage output + District Soil Lab Directory cards.
10. **Farm Economics & Crop Budgeting (`/farm`):** Cost-of-Cultivation line items, Break-Even Price marker vs current/forecast price, Storage vs Immediate Sale net gain calculator (`en-IN` `₹12,34,567` formatting throughout).
11. **Rural Ecosystem & Government Services (`/services`):** Unified directory tabs (`Input Dealers`, `Cold Storage & WDRA Warehouses`, `Veterinary Care`) + PMFBY Premium Estimator & `72h` Loss Checklist + Central/State Scheme Eligibility Matcher + One-Tap `1800-180-1551` KCC Helpline Bar.
12. **Global Agricultural Intelligence Explorer (`/explorer`):** Full-width Leaflet map with country boundary polygons (`234` validated), L1–L5 India LGD hierarchy tree drawer, electoral boundary isolation toggle, Coordinate-Verified vs Missing-Coordinate Market Disclosure pill (`133 / 2,361`), and `198`-Crop Catalog table.

### AI & Governance Screens (`6` Frames)
13. **AI Strategy Assistant (Drawer + Full Screen):** Grounded Q&A thread, context badge (`Crop • Mandi`), clickable prompt chips, structured markdown bullet responses, explicit source/fallback provider badge (`Groq` / `Gemini` / `Built-in Rule Engine`), multiline `<textarea>` composer (`Shift+Enter`), future Voice Mic slot clearly badged.
14. **GeoSpatial Intelligence Overlay (`/dashboard` Map Card & Expanded Modal):** OSM/Satellite/EOX basemaps, Visual Sensitivity slider (with disclosure that mm/day values stay untouched), State Filter checkbox, Layer toggles, Leaflet Polygon Hectare Estimator.
15. **Admin Governance & Ingestion Monitor (`/admin`):** Health & Redis/Rate-Limit status (`/health`, `/health/ready`), Ingestion Run Audit, Quarantine/Rejected Record Inspector, FAOSTAT Legal Lock Status Badge (`BLOCKED_PENDING_CLEARANCE`).
16. **Admin CSV Model Lab (`/admin/data-lab`):** Ephemeral `X-Admin-API-Key` prompt (cleared immediately in `finally`), 5 MB CSV dropzone, validation errors, `Admin Setup Required (503)` state.
17. **Responsive Breakpoint Showcase Frames:** Side-by-side layout artboards for `1440×900` Desktop, `768×1024` Tablet, and `390×844` / `320×700` Small Mobile (showing bottom nav, wrapped chips, zero horizontal scroll).
18. **Component & State Design System Library:** Color/type tokens, Buttons, Inputs/Selects, Chart states, Provenance Badges, Data Freshness Pills, Loading/Error/Empty/Rate-Limited (`429`) templates.

---

## 4. Key User Workflows to Prototype in Figma

1. **Farmer Check -> Bid Evaluation -> Sell Decision:** Launch Workspace (`Nizamabad • Turmeric`) -> check latest verified modal price & 7-day rain warning -> tap `Evaluate Gate Bid` -> enter offered ₹ -> see net margin comparison against neighboring verified mandis -> inspect `Hold 30d in Storage` break-even.
2. **Trader Statistical Forecast Inspection:** Navigate to `/forecasts` -> filter `Wheat` -> select `Banthara APMC` -> resolve `(variety: Dara, grade: FAQ)` explicitly -> toggle `h=1`, `h=3`, `h=7` -> hover `p10–p90` interval band -> inspect a series with `GAP_EXCLUSION` to verify honest unavailable UI.
3. **Rapid Crop / Country Exploration Without Flicker:** On `/explorer` or GeoMap, switch `IN -> US` and `Turmeric -> Wheat -> Soybean` -> view clean skeleton loading state (`0` false error flashes) -> click verified market pin popup showing observation date & coordinates.
4. **Farmer Offline / Rate-Limited (`429`) & Helpline Recovery:** Show graceful `Offline` cached state badge + `HTTP 429` countdown banner (`Retry after 42s`) + instant offline `tel:18001801551` helpline fallback.

---

## 5. Responsive & Accessibility Requirements

- **Required Viewports:** `1440×900` (Desktop), `1024×768` (Small Laptop/Landscape Tablet), `768×1024` (Portrait Tablet), `390×844` (Mobile), `320×700` (Compact Android Phone).
- **WCAG 2.1 AA Compliance:**
  - Text contrast `>= 4.5:1` (`>= 3:1` for large labels/icons) across **both Light Mode & Dark Mode**—avoid pale slate/emerald text on dark or translucent backgrounds!
  - High-visibility `2px` focus rings (`focus-visible`) on every interactive element, checkbox, slider, and tab.
  - Touch targets `>= 44×44px` on mobile/tablet controls (`min-h-[44px]`).
  - Proper semantic `<label>` binding (`for`, `id`, `name`) on every input/select/slider.
  - Never communicate meaning by color alone (pair red/green price arrows with `+`/`-` labels and status icons).
- **Zero Layout Shift & Overflow:** Fixed card/subtitle heights where async data arrives; `min-w-0` and `break-words` everywhere; zero horizontal scrollbar at `320px`.

---

## 6. Visual Design Direction & System Tokens

- **Light Mode (Outdoor/Field Default Consideration):** Warm natural paper canvas (`#FAF9F6` / `#FFFFFF`), crisp Slate-800/900 primary ink (`#0F172A`), Deep Emerald primary action (`#047857`), Earth Amber warnings (`#B45309`), Terracotta/Rose errors (`#BE123C`), subtle `#E2E8F0` hairlines.
- **Dark Mode (Analyst/Night Workspace):** Deep Slate-950 canvas (`#020617`), Slate-900 elevated surfaces (`#0F172A`), crisp `#F8FAFC` primary ink, `#CBD5E1` secondary copy, Emerald-400 (`#34D399`) accents, high-legibility `#1E293B` borders.
- **Typography:** Crisp sans-serif (`Inter` / `Plus Jakarta Sans` UI + `JetBrains Mono` / tabular-nums `tabular-nums` for all rupee prices, quintals, dates, and coordinates so column alignment never shifts).
- **Number Formatting:** Strict `en-IN` grouping for INR (`₹12,34,567.50`, `-₹47,500`), exact source currency symbols (`€211.15/tonne`, `$245.00/mt`) untouched for international series.

---

## 7. Required Component States & Data Provenance Patterns

Every data-driven component in Figma **must design all 7 explicit states**:
1. **Verified Data Loaded** (with source pill + exact `As of YYYY-MM-DD` timestamp)
2. **Loading / Pending Switch** (skeleton shimmer preserving layout geometry—no spinner jump)
3. **Empty / No Verified Observations** (e.g., `"No verified AGMARKNET observations exist for this (market, crop, variety, grade)"`)
4. **Partial / Disambiguation Required** (e.g., select exact `(variety, grade)`, or `"133 of 2,361 markets geocoded"`)
5. **Simulated / Demo Disclosure State** (distinct amber border + `"SYNTHETIC DEMO / HEURISTIC ONLY — NOT LIVE DATA"` badge)
6. **Genuine Error State** (`Network/5xx` retry button; distinct HTTP `429 Retry-After` countdown banner; `Admin Setup Required 503` banner)
7. **Blocked / Unverified External Access State** (e.g., `"Legal Clearance Required"` / `"Official Portal Handoff Required"`—never greyed-out fake buttons implying active execution).

### Mandatory Provenance & Freshness Badge Vocabulary
Design standardized pill tokens used everywhere across AgroPulse-AI:
- `Verified Official (AGMARKNET / EC / WB)` — Emerald outline/fill + checkmark icon
- `Live Telemetry (Open-Meteo)` — Sky Blue + timestamp (`Updated 10m ago`)
- `Gridded Model Weather (NASA POWER — Non-Station)` — Indigo/Teal + satellite icon
- `Causal Statistical Baseline (h=1,3,7)` — Violet/Emerald + sample/origin count
- `Estimated / Heuristic / Demo Only` — Amber warning badge (`is_synthetic=true` disclosure)
- `External Official Portal` — Neutral slate + external-link icon (for unintegrated e-NAM / PMFBY / Gov portals).

---

## 8. Readiness Handoff Checklist for Figma Phase

- [x] Existing capabilities audited honestly against code & SQLite (`AGROPULSE_FEATURE_MASTER_BLUEPRINT.md`)
- [x] All `13` Kisan Suvidha categories mapped (`KISAN_SUVIDHA_COVERAGE_MATRIX.md`)
- [x] All `18` e-NAM workflows mapped with legal/financial tiers (`ENAM_COVERAGE_MATRIX.md`)
- [x] All external datasets & licenses inventoried (`GLOBAL_DATA_API_REGISTER.md`)
- [x] All `7` user roles + `12` AI features specified (`USER_ROLES_AND_JOURNEYS.md`)
- [x] P0–P3 dependencies & release slices defined (`PRODUCT_ROADMAP_AND_PRIORITIES.md`)
- [x] `18` Figma screen artboards + 7 component states + WCAG AA rules specified (`FIGMA_DESIGN_BRIEF.md`)
