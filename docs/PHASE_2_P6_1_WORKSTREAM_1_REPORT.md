# AgroPulse-AI — Phase 2 P6.1 Workstream 1 Report
## Botanical Design System, Application Shell & Landing Page

**Milestone:** Phase 2 **P6.1 — Visual Reference Alignment & Botanical UI Upgrade** — **Workstream 1**  
**Starting Baseline Commit (`HEAD == origin/main`):** `c6fd84b08c0607ba746d0737bf497300e89ab2ab` (`docs(admin): close P4.1 and track remaining deferrals`)  
**Boundary:** Frontend design tokens, shared application shell, reusable visual primitives, original agricultural visual assets, and landing page only (`0` backend files edited; P4.1 Admin sections preserved intact; Workstreams 2–4 not started).

---

## 1. Visual Design System & Token Architecture

Refined `frontend/src/styles/tokens.css` and `frontend/src/index.css` into a unified Light + deliberate Dark botanical design language inspired by References `01` and `06`:

- **Light Mode Surface & Accent Tokens (`:root`):**
  - `--ap-bg-canvas: #f3f7f4` (warm botanical sage mist replacing flat cool slate `#f8fafc`)
  - `--ap-bg-warm: #f6f9f7`, `--ap-bg-surface: #ffffff`, `--ap-bg-subtle: #ebf2ed`
  - `--ap-border-subtle: #dce7df`, `--ap-border-strong: #bed2c4`
  - `--ap-action-primary: #15803d` (botanical green), `--ap-accent-emerald: #10b981`, `--ap-accent-gold: #b45309`, `--ap-accent-blue: #0284c7`
  - `--ap-nav-active-bg: #e7f6ec`, `--ap-nav-active-text: #15803d`, `--ap-nav-active-border: #bbf7d0`
  - Card radii upgraded cleanly (`--ap-radius-sm: 10px`, `--ap-radius-md: 16px`, `--ap-radius-lg: 20px`) with soft restrained elevation shadows (`--ap-shadow-card`).
- **Deliberate Deep Botanical Dark Mode (`html.dark`):**
  - `#08100c` canvas, `#0f1b15` elevated card surfaces, `#16261e` subtle containers, `#203429` borders, `#10b981`/`#34d399` emerald highlights, `#38bdf8` sky, `#fbbf24` harvest amber — preserving WCAG contrast across cards, forms, and navigation rather than inverting the light palette.

---

## 2. Shared Application Shell (`AppShell.tsx`)

Upgraded `frontend/src/components/layout/AppShell.tsx` to align with References `01` and `06` while keeping every existing route, permission check, `min-h-[44px] min-w-[44px]` touch target, and Mobile App-Style Shell contract intact:

- **Botanical White Sidebar (`md:w-[72px] xl:w-[var(--ap-sidebar-width)]`):** Updated top brand header with botanical `Sprout` emblem (`AgroPulse-AI · Smart Farm OS`), active navigation items styled with `--ap-nav-active-bg` / `--ap-nav-active-text` pills, and quiet provenance footer card.
- **Uncluttered Greeting Header:** Added time-of-day personal greeting (`Good Morning / Afternoon / Evening, <Name>`) on dashboard/workspace views alongside clean rounded-full utility pills (`Search`, `App View`, `Workspace`, `Sign In`/`Sign Out`, Theme toggle).
- **Header De-Cluttering:** `RuntimeMetadataBar` now renders automatically only on `/admin` (`activeModule?.id === 'admin'`) or when explicitly requested (`showRuntimeBar`), removing diagnostic system clutter from farmer-facing headers while keeping all `RuntimeMetadataBar` functionality and tests intact.
- **Tablet & Keyboard Fixes:** Fixed `1024×768` header action wrapping (`flex-wrap`, `min-w-[min(100%,16rem)] flex-1`) and added `Escape` key dismissal to the `Global module search` modal.

---

## 3. Reusable Visual Primitives (`frontend/src/components/ui/`)

1. **`RadialProgressRing.tsx` (`semicircle` | `circle` | `segmented`):**
   - Supports `value`, optional explicit `max`, `unit`, `showAsPercentage`, `status`, and accessible `aria-label`.
   - Clamps cleanly without divide-by-zero; renders explicit **`Unavailable`** with dashed neutral track when `value` or `max` is missing/invalid/non-positive (never invents denominators or fake percentages); adds Reference `06`-inspired `segmented` semi-circular gauge variant.
2. **`KpiCard.tsx`:**
   - Supports `loading` skeleton state, `unavailable` / nullish handling (`Unavailable` badge + text), and optional real SVG `sparkline` (`>= 2` valid numeric points only — zero invented trend lines).
3. **`BotanicalFieldHero.tsx` *(new)*:**
   - Reusable image-led agricultural hero card pairing generated field photography with clean readable scrim overlays, CTA slot, and optional caller-verified bottom telemetry strip (`graceful vector AgriVisualAsset fallback on media error`).
4. **`DomainStatusBadge` (`Card.tsx`):**
   - Canonical status pill (`available`, `configured`, `not_configured`, `unavailable`, `simulated` -> `Simulated (Heuristic)`, `success`, `warning`, `failed`), ensuring `Configured` never implies live operational availability.
5. **`AgriVisualAsset.tsx`:**
   - Preserves 100% of existing vector SVG category glyphs & scenes while adding optional `photo` rendering backed by original WebPs and automatic `<img onError>` vector fallback.

---

## 4. Original Generated Visual Assets (`frontend/public/assets/agri/`)

Generated 6 original editorial agricultural photographs (zero watermarks, zero logos, zero embedded text/numbers, zero identifiable people) and optimized them to WebP:

- `/assets/agri/hero-farm-aerial.webp` (`1344×756`, `206,062` bytes) — Landing hero & `farm-panorama`
- `/assets/agri/farm-field-morning.webp` (`1200×675`, `179,312` bytes) — Field rows panorama & weather/soil scenes
- `/assets/agri/crop-wheat-grain.webp` (`640×640`, `32,832` bytes) — `grain` domain showcase
- `/assets/agri/crop-turmeric-spice.webp` (`640×640`, `83,496` bytes) — `spice` domain showcase
- `/assets/agri/crop-tomato-produce.webp` (`640×640`, `71,400` bytes) — `produce` domain showcase
- `/assets/agri/crop-cotton-fiber.webp` (`640×640`, `51,910` bytes) — `fiber` domain showcase

Documented in `frontend/src/assets/agri/ASSET_MANIFEST.md` and `frontend/src/assets/agri/cropVisuals.ts`.

---

## 5. Landing Page Redesign (`frontend/src/pages/LandingPage.tsx`)

- Replaced the minimal glowing-orb hero with a clean botanical top navigation bar (`Dashboard`, `FORECASTS`, `Explorer`, `AI Assistant`, `Sign In`, Theme toggle), 2-column editorial hero featuring `/assets/agri/hero-farm-aerial.webp` + verified platform capability strip (`AGMARKNET (₹/quintal)`, `Open-Meteo + NASA`, `Source-Grounded AI`), 4 **Commodity Coverage Domains** visual photo cards (`Illustrative Category Artwork`), and 3 **Core Decision Workspaces** cards preserving all tested routes (`/dashboard`, `/forecasts`, `/explorer`, `/dashboard?mode=demo`, `/weather`). Zero fabricated numbers or CV claims.

---

## 6. Reference-to-Implementation Alignment Checklist

| Reference Image | Primary Visual Characteristic | Workstream 1 Component | Visual Similarity Result | Remaining Gap (Workstreams 2–3) |
| :--- | :--- | :--- | :--- | :--- |
| **`01` & `06`** | Sage-mist canvas, white rounded cards, botanical white sidebar w/ emerald pill, field photo hero & greeting header | `tokens.css`, `index.css`, `AppShell.tsx`, `LandingPage.tsx`, `BotanicalFieldHero.tsx` | **Strong alignment** on shell, palette, landing hero & surface hierarchy (`1440px`/`1024px`/`390px`/`320px`) | Authenticated `/dashboard` (`FarmerDashboardOverview`) still uses legacy vector scene strip & old metric grid until **Workstream 2**. |
| **`02`** | Clean KPI cards + +/- delta & sparklines; Market & Farm Economics trend/donut clarity | `KpiCard.tsx` (`sparkline`, `Unavailable`) | **Primitive ready** for verified sparklines | Market & Farm Economics page visual layout refresh deferred to **Workstream 2**. |
| **`03`** | Sky weather hero banner & 3-column soil range/field map studio | `tokens.css` (`--ap-bg-hero-sky`) | **Tokens aligned** | Soil range bars & Weather/Crop-Soil layout polish deferred to **Workstream 2**. |
| **`04`** | Clean crop photo card grid & structured AI assistant hero | `/assets/agri/crop-*.webp`, `AgriVisualAsset.tsx` (`photo`), `LandingPage.tsx` | **Landing crop grid aligned** | `/marketplace` & `/assistant` visual integration deferred to **Workstream 3**. |
| **`05`** | Semi-circular Data Quality / Coverage gauges & executive governance summary | `RadialProgressRing.tsx` (`semicircle`, `segmented`, `max`, `Unavailable`) | **Primitive upgraded & tested** | Admin Overview executive gauge cards & Explorer map/chart polish deferred to **Workstream 3**. |

---

## 7. Exact Files Modified & Created (Workstream 1 Only)

- **Modified:**
  1. `frontend/src/styles/tokens.css`
  2. `frontend/src/index.css`
  3. `frontend/src/assets/agri/ASSET_MANIFEST.md`
  4. `frontend/src/assets/agri/cropVisuals.ts`
  5. `frontend/src/components/ui/AgriVisualAsset.tsx`
  6. `frontend/src/components/ui/Card.tsx`
  7. `frontend/src/components/ui/KpiCard.tsx`
  8. `frontend/src/components/ui/RadialProgressRing.tsx`
  9. `frontend/src/components/ui/index.ts`
  10. `frontend/src/components/layout/AppShell.tsx`
  11. `frontend/src/pages/LandingPage.tsx`
- **Created:**
  12. `frontend/src/components/ui/BotanicalFieldHero.tsx`
  13. `frontend/tests/p61BotanicalSystemWorkstream1.test.mjs`
  14. `frontend/public/assets/agri/hero-farm-aerial.webp`
  15. `frontend/public/assets/agri/farm-field-morning.webp`
  16. `frontend/public/assets/agri/crop-wheat-grain.webp`
  17. `frontend/public/assets/agri/crop-turmeric-spice.webp`
  18. `frontend/public/assets/agri/crop-tomato-produce.webp`
  19. `frontend/public/assets/agri/crop-cotton-fiber.webp`
  20. `docs/evidence/phase_2/p6_1/workstream_1/before/01_before_landing_1440_light.png` through `06_before_dashboard_shell_390_light.png`
  21. `docs/evidence/phase_2/p6_1/workstream_1/after/01_after_landing_1440_light.png` through `10_after_admin_shell_1440_light.png`
  22. `docs/PHASE_2_P6_1_WORKSTREAM_1_REPORT.md`

---

## 8. Verification Results & Browser QA Evidence

- **Frontend Unit Tests (`node --test tests/*.test.mjs`):** **`122 / 122` passed** (`0` failed, `0` skipped, `7397.8101ms` — includes `5` new tests in `p61BotanicalSystemWorkstream1.test.mjs`).
- **TypeScript (`npx tsc --noEmit`):** **Passed (`0` errors)**.
- **ESLint (`npm run lint`):** **Passed (`0` errors)**.
- **Vite Production Build (`npm run build`):** **Passed (`47.41s`)**.
- **Production Dependency Audit (`npm audit --omit=dev`):** **Passed (`found 0 vulnerabilities`)**.
- **Browser Visual & Keyboard QA (Chrome DevTools Emulation — not physical devices):**
  - Captured **6 baseline ("Before") screenshots** and **10 "After" screenshots** (`1440×900` Light/Dark, `1024×768` Tablet Light, `390×844` Mobile Light, `320×700` Narrow Mobile Light, and `/admin` shell check with `RuntimeMetadataBar` + all 9 Admin tabs intact).
  - Verified all `/assets/agri/*.webp` assets load cleanly (`200`/`304`), `FORECASTS` CTA navigates cleanly to `/forecasts`, `Search` dialog dismisses cleanly on `Escape`, `More` drawer opens/closes cleanly at `320×700`, and zero unexpected JS errors or 4xx/5xx failures occurred. *(Initial `1024×768` header clip spotted during QA was fixed via `flex-wrap` and re-verified cleanly on a fresh `1.0x`-scale `1024×768` tab in `07_after_dashboard_shell_1024_tablet.png`.)*

---

## 9. Protected Assets & Staged Phase 2C Preservation

- **Protected Assets (`6 / 6` SHA-256 Unchanged):**
  - `backend/models/crop_price_v2.joblib`: `29799BD0AE5B9CECF431EFA7552B2E48EB96BD79F0002A7EDCBE23735060C82D`
  - `backend/models/metadata_v2.joblib`: `42760668E5E35055A1BECDB27234972011C56EC723CB0C107C601EACEE5059A1`
  - `backend/models/scaler_v2.joblib`: `E99A64F9E1B9E63376FCC1590BC2A2B4E6D211CD5CF320BCA7BECF2945E4B1BD`
  - `backend/data/agropulse_market.db`: `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6`
  - `backend/data/geo/bhuvan_mandis_2026_12.gpkg.zip`: `6ED5E7B458CB27685E91EC274801FAF6043C43A61D1EF496F5DCB44D8F7256A0`
  - `backend/.env`: `463214709B115BF6E311783CF19D4FA9333497BE9DA4763BE5A9BA9DB5109ED3`
- **Staged Phase 2C Documents (`6 / 6` Untouched in `A` State):** All 6 files under `docs/audits/phase_2c/` retain their exact staged state and original blob hashes.
