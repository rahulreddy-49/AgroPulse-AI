# AgroPulse-AI — Implementation Dependency Map

```mermaid
flowchart TD
  D0["P0.1 Design System & CSS Tokens<br/>(--ap-* Light/Dark, ProvenanceBadge, AppShell)"] --> F1["P1 Core Modules<br/>(Workspace, Markets, Forecasts, Global Explorer)"]
  D0 --> F2["P2 Farmer Decision Modules<br/>(Weather Windows, Economics, Crop & Soil)"]
  D0 --> F3["P3 Ecosystem & Shared AI<br/>(e-NAM Prep, Rural Services, 4-Part AI Copilot)"]
  D0 --> F4["P4 Data Lab & Admin Console"]

  AUTH["P0.2 Auth, 7-Role RBAC & Consent Model"] --> WP["User Workspace Persistence<br/>(Followed Crops/Mandis, Budgets, Lots)"]
  AUTH --> F3
  AUTH --> F4

  INFRA["P0.3 Production Hardening<br/>(SQLite WAL + Forecast Cache + Redis Rate Limit)"] --> F1
  INFRA --> F4

  GEO["Verified Geocoding Expansion<br/>(133 -> 1,000+ Mandis w/ LGD Coords)"] --> COMP["Real Cross-Mandi Comparison<br/>(Replacing APMC_HUBS Demo)"]
  GEO --> NASA["NASA POWER Batch Expansion<br/>(7 -> 150+ Anchors)"]
  AGMARK["AGMARKNET Coverage Densification<br/>(12 -> 50+ Eligible Forecast Series)"] --> COMP
  AGMARK --> ECON["Farm Economics & Hold-vs-Sell Scenarios"]
  NASA --> ECON
  NASA --> CROP["Crop Planning & Harvest Windows"]

  LEGAL["External Licensing & Audits<br/>(CIB&RC, WDRA/NHB, IMD, FAOSTAT Dual-Gate)"] -. Blocked Until Cleared .-> DIRS["Rural Directories & Live e-NAM/SHC APIs"]
```

---

## Critical Topological Sequencing Rules

1. **Design Tokens & `AppShell` BEFORE Screen Refactors (`D0 -> All Modules`):**
   Refactor `App.tsx`, CSS semantic tokens (`Light` + `Dark`), `ProvenanceBadge`, `DataStateBanner`, `ContextSelector`, and `MobileBottomNav + More Drawer` **before** building new screens so `Dashboard.tsx` (`1,629` lines) is retired cleanly instead of patched repeatedly.
2. **Dynamic Metadata Binding BEFORE Admin or Dashboard Build (`M6/P0`):**
   Bind `/model-info` (`v2.1.0` live), `/health`, `/market/coverage`, and `/forecast/statistical/coverage` dynamically into the shared shell header/footer so mock numbers from Figma (`v2.0.0`, `R²=0.9582`, static source counts) never enter code.
3. **SQLite `WAL` + Forecast Cache BEFORE Expanding Concurrent Traffic (`INFRA -> P1`):**
   Enable `PRAGMA journal_mode=WAL` and WAL-keyed bounded forecast caching before launching Workspace/Comparison views that issue parallel `/market/*`, `/forecast/statistical/*`, and `/geo/*` reads.
4. **Verified Market Geocoding & Freshness BEFORE Replacing `ArbitragePanel` (`GEO + AGMARK -> COMP`):**
   Real cross-mandi net comparison strictly depends on having both fresh verified `market_observations` AND verified `lat/lng` on `agricultural_markets` (`currently 133/2,361`). Keep unlocated markets out of pin plots and distance math.
5. **User Auth / Consent Gate BEFORE Saving User Budgets, Soil Cards, Lots, or Admin RBAC (`AUTH -> WP/F3/F4`):**
   Do not store farmer budgets, Soil Health Cards, pre-mandi lots, or admin audit trails in unauthenticated browser `localStorage` or unguarded endpoints.
6. **Legal & Dataset Clearance BEFORE Ingesting Rural Directories, FAOSTAT, or Live Exchange Flows (`LEGAL -> DIRS`):**
   Independent offline tools (`Helpline`, `PMFBY Calculator`, `SHC Bag Calculator`, `Pre-Mandi Lot Draft`, `Commission Calculator`) can ship in `P2/P3`; external directories (`Dealers`, `Cold Storage`, `Labs`, `Veterinary`), live `e-NAM/SHC/PMFBY` APIs, and `FAOSTAT` stay gated behind dataset license verification (`BLOCKED_BY_DEPENDENCY`).
