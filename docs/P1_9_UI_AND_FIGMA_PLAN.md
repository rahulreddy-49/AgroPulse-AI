# AgroPulse-AI — Six-Reference UI Architecture & Figma Page 14 Plan

**Date:** 2026-12-29  
**Figma Source of Truth:** [`Tr4IOGOReXXiRbXMjXwFIU`](https://www.figma.com/design/Tr4IOGOReXXiRbXMjXwFIU) (Education Workspace, `24eg107c49@anurag.edu.in`)  
**Visual Reference Archive:** [README_REFERENCE_GUIDE.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/design/visual-references/README_REFERENCE_GUIDE.md) (`01`–`06` `.webp`)

---

## 1. Visual Inspection of All 6 Reference Images (`Phase 1`)

Direct inspection of the 6 supplied reference `.webp` files identifies concrete layout, visual, and responsive patterns to adapt cleanly to AgroPulse-AI's existing token system (`--ap-*`) without copying third-party branding (`Helios`, `Ez.Farm`, `Aura`, `Validio`, `Farmering`, `GROEW`, `AgriAI`) or inventing synthetic metrics:

1. **`01_farm_dashboard_and_crop_overview.webp` + `06_farm_management_dashboard_full_reference.webp` (Smart Farming & Farm Management Dashboards):**
   - **Visual Hierarchy:** Greeting + location header, weather hero widget alongside aerial/field crop card (status + planting/harvest dates), 2–4 clean KPI cards (`Land Area`, `Revenue/Costs`, `Active Crops`), split row with `AreaChart` (`Monthly Yield / Price Trend`) + crop category progress bars (`Wheat`, `Turmeric`, `Soybean`, `Onion`), followed by an actionable task/activity table (`New Action`, filter pills, status badges).
   - **Mobile Reference (bottom-right of Ref 01):** Emerald gradient header card (`Good Morning`, city + live temperature/humidity/wind), 4-icon category strip, rich product/crop visual carousel with high-contrast action button (`+ Add Note / Scenario`), and dedicated 4–5 item bottom navigation bar.
2. **`02_market_intelligence_and_farm_economics.webp` (Market Prices & Farm Accounting):**
   - **Market Side:** Country/mandi flag/state selector grid paired with large high-contrast single-unit headline price (`₹3,770 / quintal` + `30-day delta`), provenance disclosure callout card (`About Our Prices`), and multi-series Recharts trend chart with checkbox origin toggles + timeframe scrubber (`1M / 3M / 1Y / MAX`).
   - **Economics Side:** Sub-tab header (`Financial | Operations | Inventory`), 6-card 3×2 summary KPI grid (`Cash/Gross Value`, `Revenue`, `Expenses`, `Net Profit`, `Storage/Receivables`, `Deductions/Payables`), side-by-side `Revenue & Expenses Trend` bar/area chart + `Expense Breakdown` donut chart.
3. **`03_weather_and_crop_soil_intelligence.webp` (Weather Hero & Field/Soil Map):**
   - **Weather Hero:** Crisp sky-blue gradient weather banner (`-5° / 28°C`, `OPEN-METEO` provenance badge, Sunrise/Sunset, Wind, Pressure, Humidity) above advisory cards (`Frost / Spray Condition Risk`, `Precipitation Forecast`, `Growing Degree Days / Forecast BarChart`).
   - **Soil Health Dashboard (`P2.3 Planned`):** Left collapsible parcel tree (`Farm -> Parcel`), center linear pH/moisture range meters + lime/nutrient semi-gauge, right interactive parcel map with color-coded soil legend & zoom controls. *(Must stay clearly gated behind `P2.3` until real SHC/parcel inputs ship.)*
4. **`04_digital_marketplace_and_ai_assistant.webp` (Mobile Marketplace & AI Assistant):**
   - **Mobile App Sequence (4 screens):** Vibrant category/quick-action home banner -> searchable crop photo tile grid (`All Commodities` vs `My Lots`) -> Commodity Detail screen (`Apple/Wheat`, price + observed sparkline + range tabs `1M / 3M / 6M` + active orders/offers below) -> `My Orders / Dispatches` segmented tabs (`Ongoing` vs `Delivered/Settled`) with status pills.
   - **AI Assistant Screen:** Centered dark-indigo conversational workspace with compact top header nav, clear provider transparency badge, clean right-aligned user prompts / left-aligned citation-grounded AI responses, and multi-pill **Quick Questions** row at the bottom.
5. **`05_global_explorer_and_data_lab_admin.webp` (Global Map & Data Quality Governance):**
   - **Global Explorer:** Deep-navy cartographic choropleth + pin map occupying the left 40% alongside stacked multi-series time-series analytics on the right (`World Production / Verified Coverage Trends`), regional filter pills (`Country | Regional | Markets`).
   - **Data Lab & Admin:** Left governance sidebar (`Overview | Observability -> Sources, Catalog, Lineage | Issues | Notifications`), crisp Source/Users/Validators summary list card, two clean semi-circular radial gauges (`Data-Quality / Verified Coverage` & `Schema / LGD Completeness`), and timestamped **Recent Activity / Audit Incident Feed** on the right.

---

## 2. Six-Reference Mapping Across Desktop, Responsive Mobile Web & Mobile App-Style UI

All three experiences share **one React/Vite/TypeScript codebase, domain service layer, RBAC boundary, and `--ap-*` semantic design tokens** (no separate React Native / Flutter fork).

| Ref | Module Pillar | Experience A: Desktop Website (`1440px` / `1024px`) | Experience B: Responsive Mobile Web (`390px` / `320px`) | Experience C: Mobile App-Style UI (`390px` App-Shell Mode / Mobile Viewport) | Real API vs Missing Dependency & Fallback State |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **01 & 06** | **Dashboard & Workspace** (`/dashboard`, `/workspace`) | Left persistent sidebar (`AppShell`), weather + crop imagery hero split, 4-KPI row, Yield/Price `AreaChart` + `My Crops` bar strip, saved activity feed | Compact collapsible header, stacked weather + KPI 2×2 grid, scrollable `My Crops` pills, sticky 5-tab mobile bottom nav + `More` drawer | App-style Home card: emerald greeting header + weather tile, swipeable verified crop cards (original SVG/photo crop art), quick-action row (`Check Mandi`, `Add Lot`, `Ask AI`), compact activity list | **Real:** `/workspace/overview`, `/weather/*`, `/crops`. **Missing:** User task reminders (`P2.x`). **Empty:** Guided onboarding cards ("Add your crop / mandi") with zero fake numbers. |
| **02** | **Market Intelligence & Forecasts** (`/markets`, `/forecasts`, `/markets/compare`) | Standalone `/markets` route (`P1.1`), state/mandi comparison selector grid, headline `₹/q` KPI + provenance card, interactive multi-mandi overlay chart | Stacked mandi selector drawer, large modal price + unit badge, `30d/90d` toggle chart, swipeable cross-mandi spread cards | Markets App view: horizontal crop chips (`Wheat`, `Turmeric`, `Onion`), mandi cards showing verified pin badge, distance, latest arrival date & `Compare` CTA | **Real:** `/market-history`, `/market-benchmarks`, `/forecasts/statistical/*`, `/markets/compare`. **Debt:** Promote `/markets` off `PlannedModulePage`. |
| **02** | **Farm Economics** (`/farm-economics`) | Sub-tabs (`Overview | Scenarios | Break-Even`), 6 KPI cards (`3×2`), Revenue vs Expense bar chart + Expense Donut chart | Accordion expense groups, scrollable KPI pairs, compact Recharts donut above scenario ledger | Step-by-step cost wizard cards with clear INR/quintal unit conversion pills & `"Withheld — incomplete cost inputs"` alert | **Real:** `/farm-economics/*` & `economics_units`. **Guardrail:** Withhold profit if user cost line is incomplete. |
| **03** | **Weather & Crop/Soil** (`/weather`, `/crop-soil`) | Standalone `/weather` route (`P2.1`) with sky-gradient hero banner, 7d Open-Meteo `AreaChart` & NASA POWER history; `/crop-soil` (`P2.3`) cleanly marked **Planned** with SHC input preview | Stacked weather hero (`Temp / Wind / Rain`), scrollable 7-day forecast strip, honest `Planned P2.3` banner on `/crop-soil` | Weather App card + simple spray/harvest advisory badge (rule-based only after P2.1); locked Soil card transparently showing planned roadmap | **Real:** `/weather/*`. **Missing:** Deterministic Spray rules (`P2.1`), SHC N/P/K calculator & parcel boundaries (`P2.3`). Zero fake soil gauges. |
| **04** | **Digital Marketplace & AI Assistant** (`/marketplace`, `/assistant`) | Trade prep split view: crop visual cards + Produce Lots (`CRUD`), Linked Dispatches, Manual Offers & Benchmark comparison; standalone `/assistant` route (`P3.1`) | Stacked Trade segment pills (`Lots | Offers | Dispatches | Storage`), full-width action sheets; sticky bottom chat composer | Mobile-first App Marketplace flow: Crop photo grid -> Lot/Mandi Price Detail with sparkline -> Ongoing/Completed prep tabs (`e-NAM Prep` disclosure); AI Tutor sheet with tap quick-prompts | **Real:** `/marketplace/prep/*`, `/chat`, `/advice`. **Missing:** Standalone `/assistant` epistemic 4-part UI (`P3.1`) & voice (`Bhashini`). |
| **05** | **Global Explorer, Review Queue & Data Lab** (`/explorer`, `/admin`) | Desktop split: Leaflet boundary/pin map + analytics gauges (Verified `12.76%` India, Freshness, Rejections); `/admin` left Data Lab nav + P1.9 Split Identity Resolution Workspace | Map/Markets/Audit segment tabs, `IndianAgriVisualBanner` (`320px` safe), horizontal-scroll tables, bottom detail sheet on pin tap | Farmer-first Kisan Explorer App view (`Map` + `Nearby Verified Mandis` distance cards + latest price freshness); **Admin tools strictly hidden from farmer views** | **Real:** `/geo/*`, `/health`, `/model-info`. **P1.9 Needed:** Review comparison context, polygon inspection, 6 outcomes, audit timeline & rollback. |

---

## 3. Shared Frontend & Mobile App-Style Architecture (`Phase 3`)

1. **No Framework Split:** Desktop Website, Responsive Mobile Web (`390px`/`320px`), and Mobile App-Style UI reuse `AuthContext`, `ThemeContext`, `axios` services, `explorerHelpers`, `economics_units`, and `--ap-*` CSS variables.
2. **Existing Primitives to Extend (Avoid Duplication):**
   - `AppShell.tsx` + `config/navigation.ts`: Support clean standalone routes for `/markets`, `/weather`, and `/assistant`; refine mobile bottom nav (`5` primary icons + `More` `DetailSheet`) with touch targets `>= 44×44px` and optional compact `"Farmer Quick Home"` layout toggle on mobile.
   - `ui/Card.tsx`, `Button.tsx`, `StateViews.tsx` (`LoadingState`, `ErrorState`, `EmptyState`), `FormControls.tsx`, `MarketCharts.tsx`, `GeoIntelligenceMap.tsx`.
3. **New Shared Cross-Module Components to Introduce in P1.9 -> Phase 2:**
   - `IdentityComparisonSplit` (canonical vs external tuple diff card, reusable in Admin P1.9 and Duplicate Audit).
   - `CoordinatePolygonInspector` (compact Leaflet single-item polygon + point + Haversine delta overlay).
   - `AuditTimelineList` (actor, timestamp, transition badge, reason note, one-click rollback trigger).
   - `ResolutionConfirmSheet` (responsive `ConfirmDialog` on desktop / bottom `DetailSheet` on mobile requiring sanitized rationale).
   - `RadialCoverageGauge` (Ref 05 semi-circular SVG/Recharts gauge for Data Quality & Verified Coverage `%`).
   - `CropVisualTile` (original documented SVG/canvas-free crop category badges/illustrations stored cleanly under `frontend/src/assets/crops/` with attribution).

---

## 4. Existing Figma Audit (`Tr4IOGOReXXiRbXMjXwFIU`)

Verified read-only via `use_figma`:
- **Existing Pages (`14` total, all preserved untouched):**
  - `00 — Design System & Components` (`3:2`) — `54` reusable components & variant sets (`ProvenanceBadge` `3:83`, `SidebarNavItem` `3:90`, `ActionButton` `3:97`, `ContextSelector` `3:98`, `FilterChip` `3:106`, `KpiMetricCard` `3:107`, `MobileMarketCard` `3:111`, `CompactRailItem` `3:122`, `MobileBottomNav` `3:123`, `DataStateBanner` `3:148`, plus module cards).
  - `01`–`11` Module Pages (`0:1`, `3:3`, `8:2`, `11:4`, `15:4`, `21:4`, `24:4`, `28:4`, `31:4`, `37:42`, `42:50`) covering Desktop Light/Dark, Tablet `1024px`, Mobile `390px` Light/Dark, and Operational States.
  - `12 — P1.7 Market Acquisition & Geo Verification` (`51:776`, `27` frames including local components `52:4`: `P17ReviewQueueItem`, `P17DryRunItemRow`, `P17MarketListCard`, `P17ProvenanceDetailKV`, `P17BatchHistoryCard`).
  - `13 — P1.8 Expanded Market Coverage` (`61:4`, `29` frames including local components `62:4`: `P18AgriHeroBanner`, `P18SourceFreshnessRow`, `P18MobileMandiAppCard`).
- **Variable Collections (`3`):** `AgroPulse Primitives` (`38` vars), `AgroPulse Semantic (Light)` (`Light` `3:1` & `Dark` `3:2`, `21` vars), `AgroPulse Layout` (`9` vars).

---

## 5. Figma Page `14 — P1.9 Human Identity Resolution` Blueprint (`Phase 4`)

Preserve Pages `00–13` and shared variables verbatim. Build **Page 14 (`14 — P1.9 Human Identity Resolution`)** reusing `ProvenanceBadge`, `ActionButton`, `FilterChip`, `KpiMetricCard`, `DataStateBanner`, `MobileBottomNav`, `P17ReviewQueueItem`, `P18SourceFreshnessRow` + Page 14 local review comparison & timeline components across **Light & Dark modes**:

| Area | Frame ID Code | Target Breakpoints & Modes | Key Views & States Covered |
| :--- | :---: | :--- | :--- |
| **14.1 Reviewer Workspace Overview** | `A1 / A2` | `1440px` Light & Dark, `1024px` Tablet | Queue KPI strip (`491 Pending`, `362 Twins`, `129 Geom Rejected`, `0 Resolved`), multi-filter bar (State/District/Assignee/Cause/Sort), paginated table/list |
| **14.2 Identity Comparison Workspace** | `B1 / B2` | `1440px` Light & Dark | Side-by-side Bhuvan source tuple vs Candidate Canonical Markets (`787` IDs in twins), normalized name diff, price obs count, district LGD badge, distinct/duplicate action rail |
| **14.3 Geometry & Polygon Investigation** | `C1 / C2` | `1440px` Light & Dark, `1024px` Tablet | Leaflet district polygon boundary overlay (`OUTSIDE_STORED_DISTRICT_POLYGON` `27`), shared coordinate collision cluster (`102`), Haversine distance delta readout |
| **14.4 Evidence Provenance & Source Matrix** | `D1 / D2` | `1440px` Light & Dark | Immutable raw external payload metadata, `geo_pilot_runs` batch IDs, nearby peer mandis within `<= 2 km` |
| **14.5 Review Decision Confirmation Sheet** | `E1 / E2` | `1440px` Light & Dark | Explicit `6`-outcome selector (`CONFIRMED_DISTINCT`, `CONFIRMED_DUPLICATE`, `NEEDS_MORE_EVIDENCE`, `GEOMETRY_RECHECK`, `SOURCE_CONFLICT`, `UNRESOLVED`), mandatory rationale textarea, pin-impact toggle, confirm button |
| **14.6 Audit History & One-Click Rollback** | `F1 / F2` | `1440px` Light & Dark | Chronological `market_identity_review_resolutions` timeline, reviewer attribution, batch link, reversible pre-image rollback dialog |
| **14.7 Queue Analytics & Backlog Telemetry** | `G1 / G2` | `1440px` Light & Dark | Ref 05 radial progress gauges + Recharts state backlog (`MP 130`, `UP 115`, `MH 107`...), queue ageing histogram & reviewer throughput |
| **14.8 Mobile Reviewer Triage & Overview** | `M1 / M2` | `390px` Light & Dark (Mobile Web + App-Style Sheet) | Compact KPI pills, stacked queue cards, swipe/tap bottom sheet for identity & geometry quick triage, empty/resolved states |

### Subsequent Phase 2 Visual-Redesign Page Plan (After P1.9)
- Dedicated Figma Polish Page (`15 — Phase 2 Unified Visual System & Mobile App Shell`) showcasing **Desktop (`1440px`), Responsive Mobile Web (`390px`), and App-Style Mobile Screens (`390px`)** side-by-side in Light & Dark for all 6 visual reference groups (`Dashboard`, `Market/Compare`, `Economics`, `Weather`, `Marketplace/AI`, `Explorer/Data Lab`) before frontend Phase 2 implementation.

---

## 6. Verification, Screenshot & QA Strategy
- **Unit & Integration Tests:** Backend `unittest` (`test_p19_identity_resolution.py` testing all 6 outcomes, candidate validation, non-destructive `agricultural_markets`, single-lock atomicity, and full rollback) + Frontend `node --test` (`RBAC`, confirmation rationale validation, comparison view rendering, mobile responsive nav).
- **Live Chrome Multi-Experience QA:** Mandatory verification at `1440×900` (Desktop Light/Dark), `1024×768` (Tablet), `390×844` (Mobile Web + Mobile App-Style Light/Dark), and `320×700` (narrow mobile overflow check), verifying `0` uncaught JS errors, `0` unexpected `4xx/5xx` responses, and `docs/evidence/` PNG archival alongside Figma PNG exports.
