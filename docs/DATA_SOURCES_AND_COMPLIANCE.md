# AgroPulse-AI — Data Sources, Provenance & Licensing Compliance

**Policy Status (Authoritative):**
```text
REAL_MARKET_DATA_ONLY        = TRUE
SYNTHETIC_PRICE_GENERATION = PROHIBITED
FAOSTAT_LEGAL_APPROVAL       = NOT_GRANTED
FAOSTAT_INGESTION_STATUS     = BLOCKED_PENDING_CLEARANCE
```

---

## 1. Standard Provenance Classifications (`backend/schemas/prediction.py`)

Every backend response exposing market, weather, or ML values includes structured provenance metadata (`data_classification`, `source_name`, `as_of_date`, `is_synthetic`, `disclaimer`):
- `LIVE_MARKET_PRICE` / `HISTORICAL_OBSERVATION`: Only verified external/AGMARKNET records (`verification_status = 'verified_official'`).
- `MODEL_PREDICTION`: ML inference output (current `/predict` explicitly carries `is_synthetic=true` & `training_source='synthetic_baseline'` warning unless retrained from verified CSV -> marked unverified uploaded CSV).
- `ESTIMATED_VALUE`: Non-historical derived calculations.
- `SYNTHETIC_DEMO_DATA`: Formula-generated `/market-price`, `/market-data`, `/api/ai/market-arbitrage`, and offline weather simulator fallback.

---

## 2. Active Verified & Approved Data Sources

| Source ID / System | Provider & Portal | Current Rows in DB | Unit / Scope | Access & Reuse Conditions |
| :--- | :--- | :---: | :--- | :--- |
| **AGMARKNET Daily & Historical** (`9ef84268-d588-465a-a308-a864a43d0070`, `35985678-0d79-46b4-9ed6-6f13308a1d24`) | Open Government Data Platform India (`data.gov.in`) / Ministry of Agriculture | `12,427` (`50` daily + `12,377` historical; `2024-06-06`–`2026-12-18`) | `INR/quintal` (min/max/modal; no arrival qty in API) | Requires server-side `DATA_GOV_API_KEY`; open gov attribution (NDSAP India); never scraped HTML |
| **EC Agri-Food Cereal Prices** (`global_ec_agrifood_cereal_prices`) | European Commission (`api.tech.ec.europa.eu`) | `2,269` (`2026-01-05`–`2026-12-06`) | `EUR/tonne` by EU Member State & market stage | Unauthenticated public EU API; isolated in `international_commodity_benchmarks` |
| **World Bank Pink Sheet** (`global_worldbank_pink_sheet`) | World Bank Commodity Markets | `2,836` (`2020-01-01`–`2026-11-30`) | `USD/mt`, `USD/kg` monthly global series | Public workbook download; derivative series excluded; never presented as local spot price |
| **NASA POWER Agroclimatology** (`climate_nasa_power_agroclimatology`) | NASA Langley Research Center (`power.larc.nasa.gov`) | `10,285` (`2025-11-01`–`2026-12-15`) | Daily agroclimatology at `133` coord-verified markets | Open NASA data; strictly labeled gridded/model-derived (`is_direct_station_measurement = false`) |
| **Open-Meteo Weather** | Open-Meteo API | Live cached (`10 min` TTL) | Temp, humidity, wind, precipitation | Real external weather telemetry; falls back transparently to simulated weather when offline |
| **Global Boundaries & India LGD** | geoBoundaries (`CC BY 4.0`), Natural Earth (Public Domain), India LGD | `243,716` admin units, `5,714` polygons, `252` countries | GeoJSON `EPSG:4326` + hierarchy | Preserved in `source_licensing_register.json`; `193` geoBoundaries refs remain metadata-only (`6` imported geometry sets validated) |

---

## 3. Excluded & Restricted Sources

### 3.1 CEDA Agri-Market API (`https://api.ceda.ashoka.edu.in/v1`) — EXCLUDED
- Bearer token works (`HTTP 200` on `/agmarknet/commodities` & `/geographies`), **but** website terms pages returned `HTTP 403` during automated checks and CEDA emphasizes academic/non-commercial use while originating from AGMARKNET. To avoid commercial license violation and double-counting AGMARKNET rows, **zero CEDA rows are ingested or stored**.

### 3.2 FAOSTAT — STRICTLY BLOCKED (`BLOCKED_PENDING_CLEARANCE`)
- **`FAOSTAT_LEGAL_APPROVAL = NOT_GRANTED`** / **`FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`** (`0` FAOSTAT rows ingested).
- Preserved legal compliance records in `backend/experiments/compliance/` (`faostat_dataset_rights_matrix.json`, `faostat_use_case_eligibility_matrix.json`, `faostat_official_source_register.json`, `faostat_third_party_rights_review.json`, `faostat_authorization_tracker.json`, `faostat_revision_log_schema.sql`):
  1. **Dual-Gate Model:** Any future ingestion requires satisfying **both** `DATASET_GATE(dataset_code, intended_use)` and 12-attribute `RECORD_GATE(record_evidence_12, intended_use)`.
  2. **Five-Axis Rights Rule:** Statistical provenance flags (`A`, `E`, `I`, `M`, `L`, `X`) are **not** legal ownership or license grants. Verified `Flag = 'X'` counts observed during audit: `QCL: 111,118`, `PP: 4,649`, `RL: 9,289`, `RFN: 22,699`, `RP: 7,333`; `CP` and `TCL` (`17.14M` trade rows) are permanently `BLOCKED`. `QCL/PP/RL/FBS/QI/QV/ESB` stay at `LICENSE_REVIEW_PENDING`; `RFN/RP/RFB/TCLI` stay at `MANUAL_REVIEW_REQUIRED` awaiting written FAO & external rightsholder clarification (outreach package drafted, `0` external messages sent).
  3. **13-Stage Cleanup-Before-Commit Spec:** Prohibits retaining blocked/restricted `Flag = 'X'` numerical values in archives, logs, caches, or JSONL fallback incident stores prior to clearing persistent commit gates.

---

## 4. Mapping & Restricted Ingestion Limitations
- Only `133 / 2,361` agricultural markets possess verified coordinates; missing-coordinate markets are blocked from NASA POWER weather API calls and excluded from Leaflet map pins (`0` guessed coordinates).
- Unmapped source commodities stay isolated in `needs_review` / `unmapped` (`2,272` unmapped rural/regional APMC names recorded transparently in `unmapped_markets`) rather than risking false merges.
- External benchmarks (`EUR/tonne`, `USD/mt`) are never mixed into Indian `INR/quintal` mandi forecasting tables.
