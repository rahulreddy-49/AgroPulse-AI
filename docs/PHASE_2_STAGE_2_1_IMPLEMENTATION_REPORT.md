# AgroPulse-AI — Phase 2 Stage 2.1 Implementation Report

**Milestone:** Phase 2 Stage 2.1 — Unified Design Foundation, Desktop/Mobile Shells & Navigation Architecture  
**Figma Source of Truth:** [`Tr4IOGOReXXiRbXMjXwFIU`](https://www.figma.com/design/Tr4IOGOReXXiRbXMjXwFIU) — Page `15 — Phase 2 Unified Platform Design Foundation` (`74:4`)  
**Visual Alignment:** Six Visual Reference Pack (`docs/design/visual-references/`) without third-party branding or synthetic metrics  
**Status:** Complete & Ready for ChatGPT Review (`Stage 2.1` scope strictly respected; Stage 2.2+ untouched)

---

## 1. Executive Summary

Phase 2 Stage 2.1 establishes the shared design token system, original agricultural vector asset library, reusable cross-module UI primitives, and three synchronized experience shells (**Desktop Website `1440px` / Tablet `1024px`**, **Responsive Mobile Web `390px` / `320px`**, and **Mobile App-Style Kisan Shell**) inside AgroPulse-AI's single React/Vite/TypeScript codebase, while resolving the `320px` card header wrapping carry-forward defect in `GeoEnrichmentAdminCard.tsx` and publishing Figma Page `15`.

- **Git Subgroups Pushed on `origin/main`:**
  - `da62578` — `feat(ui): add Phase 2 Stage 2.1 design system primitives, visual assets, and three-experience shell` (`18` files)
  - `ddd5d3c` — `docs(figma): add Phase 2 Stage 2.1 Page 15 PNG renders` (`14` Figma exports)
  - `1c75d18` — `fix(ui): pin mobile app bottom bar and prevent 430px desktop preview squeeze` (`4` fixes + `4` live QA PNGs)
  - Final Stage 2.1 evidence & documentation commit follows cleanly after report validation.

---

## 2. Design Foundation, Visual Assets & Shared Primitives Delivered

### 2.1 Semantic `--ap-*` Design Tokens ([`frontend/src/styles/tokens.css`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/styles/tokens.css))
- Preserved all P0.1 Light (`:root`) and Dark (`html.dark`) variables while adding Stage 2.1 tokens cleanly:
  - Elevation & hero backgrounds: `--ap-shadow-nav`, `--ap-surface-glass`, `--ap-bg-hero-emerald`, `--ap-bg-hero-sky`.
  - Agricultural category accents: `--ap-crop-grain`, `--ap-crop-spice`, `--ap-crop-produce`, `--ap-crop-pulse`, `--ap-crop-fiber`, `--ap-crop-horticulture`.
  - Multi-shell layout constants: `--ap-shell-max-mobile-app: 430px`, `--ap-header-height: 64px`, `--ap-app-bottom-height: 68px`, `--ap-grid-gutter: 16px`, `--ap-touch-target-min: 44px`.

### 2.2 Original Agricultural Visual Asset System ([`frontend/src/assets/agri/`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/assets/agri/ASSET_MANIFEST.md))
- Created 100% original inline/SVG vector assets with Light/Dark `--ap-*` contrast adaptation, accessible `role="img"` semantics, zero external flaky URLs, zero third-party branding, and zero baked-in synthetic figures:
  - [`cropVisuals.ts`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/assets/agri/cropVisuals.ts): 6 commodity categories (`grain`, `spice`, `produce`, `pulse`, `fiber`, `horticulture`) + `resolveCropCategory()` + `getCropCategoryMeta()` + 6 domain scene descriptors (`farm-panorama`, `mandi-market`, `weather-sky`, `soil-parcels`, `geo-atlas`, `assistant-pulse`).
  - [`AgriVisualAsset.tsx`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/components/ui/AgriVisualAsset.tsx): Clean SVG renderer with graceful fallback to `grain` / `farm-panorama`.
  - [`ASSET_MANIFEST.md`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/assets/agri/ASSET_MANIFEST.md): Full provenance and asset attribution registry.

### 2.3 Reusable Cross-Module UI Primitives ([`frontend/src/components/ui/`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/components/ui/index.ts))
- [`PageHeader.tsx`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/components/ui/PageHeader.tsx): Breadcrumbs, module provenance badge, title/subtitle, optional `heroScene` visual strip, and `320px`-safe wrapping actions.
- [`KpiCard.tsx`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/components/ui/KpiCard.tsx): Monospace tabular KPI card (`ap-font-mono`) supporting explicit `unitLabel`, `delta`, `provenance` badge, and honest withheld/planned values.
- [`ChartContainer.tsx`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/components/ui/ChartContainer.tsx): Unified host for Recharts/SVG analytics enforcing `LoadingState`, `ErrorState` with retry, `EmptyState`, and disclosure footnotes.
- [`FilterBar.tsx`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/components/ui/FilterBar.tsx): Responsive search box + filter group + accessible `TabBar` (`role="tablist"`, `>= 44px` touch targets).
- [`RadialProgressRing.tsx`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/components/ui/RadialProgressRing.tsx): Semi-circular and circular SVG gauges clamped strictly to `[0, 100]%`.
- **Carry-Forward Fix (`320px` Clip Resolution):** Updated [`Card.tsx`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/components/ui/Card.tsx) (`flex-wrap items-center gap-2 min-w-0 max-w-full w-full sm:w-auto`) and [`GeoEnrichmentAdminCard.tsx`](file:///c:/AgroPulseAI/AgroPulse-AI/frontend/src/components/admin/GeoEnrichmentAdminCard.tsx) (`sm:whitespace-nowrap break-words` on `"Open Global Explorer"`).
- Wired `PlannedModulePage.tsx` with `PageHeader` + dynamic `heroScene` while preserving explicit planned milestone guardrails verbatim.

---

## 3. Three Synchronized Experience Shells & RBAC Navigation

1. **Desktop Website (`1440px`) & Tablet Compact Rail (`1024px`):**
   - `AppShell.tsx` retains the persistent `248px` sidebar (`xl+`) collapsing cleanly into a `72px` compact rail (`md..lg`), sticky breadcrumb + module badge + `Mobile App View` shell toggle + search jump modal (`Ctrl`/button) + auth role badge + theme switch + `RuntimeMetadataBar`.
2. **Responsive Mobile Website (`390px` / `320px`):**
   - Preserves the 4 primary tabs (`Home`, `Markets`, `Forecasts`, `Explorer`) + `More` overflow `DetailSheet` containing secondary routes, shell switcher, theme control, and RBAC-gated directory.
3. **Mobile App-Style Kisan Shell (`mobile_app` via `ShellContext` / `?shell=mobile_app`):**
   - **5 Farmer-First Bottom Navigation Tabs:** `Home` (`/dashboard`), `Markets` (`/markets`), `Farm` (`/farm-economics`), `Marketplace` (`/marketplace`), `Assistant` (`/assistant`) via `getAppStyleBottomNavModules()`.
   - **RBAC Isolation:** `getVisibleModules(hasPermission)` and the 5-tab bar strictly hide `Data Lab & Admin` (`/admin`) unless the authenticated user holds `ADMIN_ML_UPLOAD`.
   - **Sticky & Preview-Frame Hardening:** `fixed md:sticky bottom-0` keeps the 5-tab bar anchored at `390px` real mobile scroll AND inside the `430px` centered desktop phone frame (`md:h-[min(844px,calc(100vh-2.5rem))] md:overflow-y-auto`), while `[data-shell-mode="mobile_app"]` CSS rules in `index.css` force single-column stacking inside the `430px` desktop preview so child `lg:flex-row` / `md:grid-cols-*` layouts never squeeze into `1ch` columns.

---

## 4. Figma Page `15` Deliverable (`Tr4IOGOReXXiRbXMjXwFIU`)

Preserved Pages `00–14` (`3:2`..`71:10`) and shared variable collections (`3:4`, `3:28`, `3:50`) untouched. Built **Page `15 — Phase 2 Unified Platform Design Foundation` (`74:4`)** containing `14` top-level frames (`790` editable Figma layers, `5` reusable local Stage 2.1 components including `P2_RadialProgressGauge_Low` `76:363`, `57` `Plus Jakarta Sans` + `287` `Inter` text nodes, `0` zero-width texts, `0` flat screenshots inside frames):

- `74:5`: Local Reusable Stage 2.1 Components (`P2_CropCategoryBadge`, `P2_AgriSceneBanner`, `P2_RadialProgressGauge`, `P2_RadialProgressGauge_Low`, `P2_MobileAppBottomNav`)
- `74:41` (`Section A`): Semantic Light/Dark tokens + 6 original crop category artworks + domain scene banners
- `74:137` / `74:267` (`B1 / B2`): Desktop Website Shell `1440×900` Light & Dark
- `74:397` / `74:454` (`C1 / C2`): Tablet Compact Rail `1024×768` Light & Dark
- `74:511` (`D`): Mobile Web `390×844` Light & Dark + dedicated `320px` `GeoEnrichmentAdminCard` Wrap Fix verification frame
- `74:584` / `74:629` (`E1 / E2`): Mobile App-Style Kisan Shell `390×844` Light & Dark (`#FFFFFF` dark hero contrast verified)
- `74:704` (`F`): Route-to-Navigation & RBAC Isolation Matrix
- `74:732` (`G`): Shared `PageHeader`, `KpiCard` & Provenance Honesty Patterns
- `74:758` (`H`): `FilterBar`, `ChartContainer` & proportional `RadialProgressRing` Gauges (`96.2%` & `12.8%`) in Dark mode
- `74:790` (`I`): Operational States (`EmptyState / Planned`, `Loading / Stale`, `ErrorState with Retry`)
- `74:802` (`J`): Cross-Experience Breakpoint Parity Matrix

All `14` Figma PNG exports are saved in [`docs/evidence/phase_2/stage_2_1/figma/`](file:///c:/AgroPulseAI/AgroPulse-AI/docs/evidence/phase_2/stage_2_1/figma/).

---

## 5. Verification, Protected Assets & Live Chrome QA

### 5.1 Automated Verification
- **Frontend Unit & Architecture Tests (`node --test tests/*.test.mjs`):** **`75 / 75` passed** (including `phase2Stage21Foundation.test.mjs`, `0` failed, `0` skipped).
- **TypeScript (`npx tsc --noEmit`):** **`0` errors**.
- **ESLint (`npm run lint`):** **`0` errors**.
- **Production Bundle (`npm run build`):** Succeeded (`39.95s` after final UI fix).
- **Frontend Production Dependencies (`npm audit --omit=dev`):** **`0` vulnerabilities**.
- **Backend Regression Suite (`python -m unittest discover -s tests -v`):** **`185 / 185` tests OK** (`179.349s`).

### 5.2 Protected Baseline Checksums (Verified Unchanged)
- `crop_price_v2.joblib`: `29799BD0AE5B9CECF431EFA7552B2E48EB96BD79F0002A7EDCBE23735060C82D`
- `metadata_v2.joblib`: `42760668E5E35055A1BECDB27234972011C56EC723CB0C107C601EACEE5059A1`
- `scaler_v2.joblib`: `E99A64F9E1B9E63376FCC1590BC2A2B4E6D211CD5CF320BCA7BECF2945E4B1BD`
- `agropulse_market.db`: `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6`
- `bhuvan_mandis_2026_12.gpkg.zip`: `6ED5E7B458CB27685E91EC274801FAF6043C43A61D1EF496F5DCB44D8F7256A0`
- `backend/.env`: `463214709B115BF6E311783CF19D4FA9333497BE9DA4763BE5A9BA9DB5109ED3`

### 5.3 Live Multi-Experience Chrome DevTools QA ([`docs/evidence/phase_2/stage_2_1/`](file:///c:/AgroPulseAI/AgroPulse-AI/docs/evidence/phase_2/stage_2_1/))
Every scenario ran against live `http://localhost:5173/` + FastAPI `http://127.0.0.1:8000` with **`0` uncaught JS errors** and **`0` unexpected API errors** (`401` only when logged out for `/auth/refresh` & `/auth/me`):
1. `qa_1_desktop_web_1440_light.png` (`1440×900` Light `/markets`) — Persistent `248px` sidebar (`11` non-admin modules), `PageHeader` with `Mandi Trade & Price Corridor` SVG scene, `Mobile App View` toggle, `RuntimeMetadataBar`.
2. `qa_2_desktop_mobile_app_preview_1440_dark.png` (`1440×900` Dark `/explorer?shell=mobile_app`) — Centered `430px` phone bezel preview after fix `1c75d18`: single-column banner & tabs wrap cleanly with zero `1ch` squeeze, 5-tab farmer bottom bar (`Home`, `Markets`, `Farm`, `Marketplace`, `Assistant`) pinned cleanly at viewport bottom, zero `Data Lab & Admin` leak when logged out.
3. `qa_3_tablet_rail_1024_light.png` (`1024×768` Light `/markets?shell=web`) — Crisp `72px` compact rail, clean header wrap.
4. `qa_4_mobile_web_390_more_sheet.png` (`390×844` Light `/forecasts?shell=web`) — `4 + More` sticky bottom bar and accessible `All AgroPulse Modules` overflow drawer.
5. `qa_5_mobile_app_390_dark.png` (`390×844` Dark `/markets?shell=mobile_app`) — Full-bleed emerald Kisan App top bar + fixed bottom 5-tab navigation (`Markets` active), high Dark mode contrast, zero clipping.
6. `qa_6a_narrow_mobile_320_light.png` (`320×700` Light `/markets?shell=web`) — Zero right-edge horizontal overflow across `PageHeader`, scene card, and banners.
7. `qa_6b_admin_320_wrap_fix.png` (`320×700` Light `/admin?shell=web`, authenticated `PLATFORM_ADMIN`) — Confirmed the P1.9 carry-forward item resolved: in `GeoEnrichmentAdminCard`, `"Run Selected Dry-Run"` and `"Open Global Explorer"` wrap neatly inside the card bounds with zero horizontal clipping.
