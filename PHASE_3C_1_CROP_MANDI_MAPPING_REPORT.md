# AGROPULSE-AI — PHASE 3C.1: CROP & MANDI MAPPING IMPROVEMENT REPORT

**Date:** 2026-12-12  
**Project:** `C:\AgroPulseAI\AgroPulse-AI`  
**Phase Scope:** Expand the Indian crop & pulse catalogue to 12 agricultural categories, confirm verified AGMARKNET commodity aliases observed in Phase 3B.4 without merging distinct crops, harden mandi normalization & mismatch safeguards without inventing coordinates/aliases, and preserve all existing SQLite rows and `.joblib` artifacts.

---

## 1. Files Inspected and Modified

### Files Inspected
- Prior reports: `PHASE_3A_ML_DATA_AUDIT.md`, `PHASE_3B_3_DATA_PIPELINE_REPORT.md`, `PHASE_3B_4_LIVE_INTEGRATION_REPORT.md`
- Backend services & DB: `backend/services/crop_registry.py`, `backend/services/mandi_registry.py`, `backend/services/market_validator.py`, `backend/services/market_repository.py`, `backend/services/market_ingest_service.py`, `backend/services/market_price_service.py`, `backend/data/agropulse_market.db` (`50` stored observations, `30` stored `unmapped_markets`)
- Frontend & tests: `frontend/src/data/crops.json`, `frontend/src/data/worldLocations.json`, `frontend/src/components/MarketCharts.tsx`, `frontend/tests/dataProvenance.test.mjs`, `backend/tests/test_market_pipeline.py`

### Files Modified
- `frontend/src/data/crops.json` — Expanded into all **12 agricultural categories** (`193` unique crops, `0` duplicates, including `12` individual pulses & dals and common regional Indian crops).
- `backend/services/crop_registry.py` — Added whitespace/punctuation normalization (`normalize_crop_token`), `AMBIGUOUS_AGMARKNET_COMMODITIES` (`basil` -> `needs_review`), confirmed AGMARKNET commodity aliases, and category-wise summary reporting.
- `backend/services/mandi_registry.py` — Added punctuation normalization (`[,/()]+`), `STATE_OFFICIAL_ALIASES` (`orissa` -> `odisha`, `uttaranchal` -> `uttarakhand`, `keralam` -> `kerala`, `pondicherry` -> `puducherry`), and finer unmapped reason granularity (`district_not_in_registry` vs `market_not_in_district_registry`).
- `frontend/src/components/MarketCharts.tsx` — Added explicit `"Verified market data unavailable for this selection — showing synthetic fallback."` subtitle whenever selected catalogue crops lack curated market data.
- `backend/tests/test_market_pipeline.py` — Added unit tests for confirmed aliases, uncertain commodities, whitespace/punctuation normalization, non-merging of similar crops, state/district mismatch rejection, ambiguity handling, duplicate alias prevention, repeated initialization, and SQLite record preservation.
- `frontend/tests/dataProvenance.test.mjs` — Updated checks for the 12-category deduplicated `crops.json` and data-unavailable chart notice.

---

## 2. Original Mapping Coverage (Pre-Phase 3C.1 Baseline)

- **Stored SQLite Rows (`backend/data/agropulse_market.db`):** `50` live `data.gov.in` observations
  - **Crops Matched:** **`33` / `50` (`66.0%`)**
  - **Unmapped Commodity Rows (`17` rows across `12` strings):** `Coriander(Leaves)` (`3`), `Green Gram(Moong)(Whole)` (`2`), `Paddy(Common)` (`2`), `Red gram/Arhar/Tur(whole)` (`2`), `Amaranthus` (`1`), `Copra` (`1`), `Cucumbar(Kheera)` (`1`), `Elephant Yam(Suran)/Amorphophallus` (`1`), `Fish` (`1`), `Kabuli Chana(Chickpeas-White)` (`1`), `Linseed` (`1`), `basil` (`1`)
  - **Markets Matched:** **`0` / `50`** (`30` distinct regional APMCs recorded in `unmapped_markets`)
- **Pre-3C.1 Catalogue:** `144` unique crops across `8` groups (`21` verified, `10` needs_review, `113` unmapped).

---

## 3. Newly Confirmed Crop Aliases & Expanded 12-Category Catalogue

### 3.1 Confirmed AGMARKNET Commodity Mappings Resolved Without Conflation
| Observed AGMARKNET Commodity | Rows | Canonical Crop ID | Display Crop / Category | Safety & Separation Rationale |
|---|---:|---|---|---|
| `Paddy(Common)` | `2` | `rice` | `Rice` (`cereals_and_millets`) | Matches existing `Paddy(Dhan)(Common)` tier cleanly |
| `Green Gram(Moong)(Whole)` | `2` | `green_gram_moong` | `Green Gram (Moong)` (`pulses_and_dals`) | Fixed space before `(Moong)` via punctuation-aware normalization |
| `Red gram/Arhar/Tur(whole)` | `2` | `pigeonpea_tur` | `Pigeonpea (Tur)` (`pulses_and_dals`) | Verified synonym for Arhar / Tur; added slash-normalized form |
| `Cucumbar(Kheera)` | `1` | `cucumber` | `Cucumber` (`vegetables`) | Verified AGMARKNET spelling variant (`Cucumbar` + `Kheera`) |
| `Coriander(Leaves)` | `3` | `coriander_leaves` | `Coriander Leaves` (`vegetables`) | Kept **separate** from dry `Coriander` spice seeds |
| `Kabuli Chana(Chickpeas-White)` | `1` | `kabuli_chana` | `Kabuli Chana` (`pulses_and_dals`) | Kept **separate** from Desi `Bengal Gram(Gram)(Whole)` (`chickpea_chana`) |
| `Linseed` | `1` | `linseed` | `Linseed` (`oilseeds`) | Added oilseed specification (`Alsi` / `Flaxseed`) |
| `Copra` | `1` | `copra` | `Copra` (`plantation_and_beverage_crops`) | Kept **separate** from whole raw `Coconut` |
| `Amaranthus` | `1` | `amaranthus_greens` | `Amaranthus Greens` (`vegetables`) | Kept **separate** from `Amaranth Grain (Rajgira)` |
| `Elephant Yam(Suran)/Amorphophallus` | `1` | `elephant_foot_yam` | `Elephant Foot Yam (Suran)` (`regional_and_less_common_crops`) | Kept **separate** from `Yam` (`Dioscorea`) |

### 3.2 Comprehensive 12-Category Indian Crop Catalogue Counts (`crops.json` + `crop_registry.py`)
| # | Category Key | Crop Count | Individual Pulses / Notable Regional Additions |
|---:|---|---:|---|
| 1 | `cereals_and_millets` | `15` | Rice, Wheat, Maize, Barley, Oats, Rye, Sorghum, Pearl/Finger/Foxtail/Kodo/Little/Barnyard/Proso/Browntop Millets |
| 2 | `pulses_and_dals` | `12` | Chickpea (Chana), Kabuli Chana, Pigeonpea (Tur), Lentil (Masoor), Green Gram (Moong), Black Gram (Urad), Moth Bean (Matki), Horse Gram (Kulthi), Cowpea (Lobia), Field Pea (Matar Dry), Rajma (Kidney Bean), Lathyrus (Khesari) |
| 3 | `oilseeds` | `10` | Soybean, Groundnut, Mustard, Rapeseed, Sunflower, Sesame (Til), Linseed, Castor Seed, Safflower (Kardi), Niger Seed (Ramtil) |
| 4 | `vegetables` | `35` | Tomato, Onion, Garlic, Potato, Carrot, Cabbage, Cucurbits, Amaranthus Greens, Fenugreek Leaves (Methi), Coriander Leaves, Drumstick (Moringa), Pointed Gourd (Parwal), Ivy Gourd (Tindora), Cluster Beans, etc. |
| 5 | `fruits` | `34` | Apple, Banana, Mango, Orange, Sapota (Chikoo), Amla, Ber, Jamun, Wood Apple (Bael), Pomegranate, Guava, Lychee, etc. |
| 6 | `spices_and_condiments` | `22` | Black Pepper, Cardamom, Black Cardamom (Badi Elaichi), Turmeric, Ginger, Coriander, Cumin, Ajwain, Asafoetida (Hing), Tamarind, etc. |
| 7 | `fibre_crops` | `4` | Cotton, Jute, Mesta, Sunn Hemp |
| 8 | `sugar_and_commercial_crops` | `4` | Sugarcane, Sugar Beet, Tobacco, Guar Seed |
| 9 | `plantation_and_beverage_crops` | `9` | Tea, Coffee, Cocoa, Rubber, Coconut, Copra, Oil Palm, Arecanut, Cashew |
| 10 | `fodder_crops` | `14` | Alfalfa (alias Lucerne), Berseem, Napier Grass, Sudan Grass, Fodder Maize/Sorghum/Millet, Cowpea Fodder, etc. |
| 11 | `medicinal_and_aromatic_crops` | `22` | Aloe Vera, Ashwagandha, Tulsi, Neem, Mint, Lemongrass, Citronella, Palmarosa, Isabgol, Safed Musli, Stevia, etc. |
| 12 | `regional_and_less_common_crops` | `12` | Cassava, Yam, Elephant Foot Yam (Suran), Taro, Colocasia (Arbi), Teff, Quinoa, Amaranth Grain (Rajgira), Buckwheat, Makhana (Fox Nut), Water Chestnut (Singhara), Bamboo Shoot |
| **Total** | **12 Categories (`0` duplicates)** | **`193`** | **Verified AGMARKNET: `32` \| Needs Review: `20` \| Unmapped: `141`** |

---

## 4. Newly Confirmed Mandi Mappings & Remaining Unmapped Markets

- **Newly Confirmed / Normalized Registry Handling (`mandi_registry.py`):**
  - Punctuation and parenthetical variants (`"Vashi (APMC)"` -> `"Vashi APMC"`, `"Gultekdi (Market Yard)"`) and historical/regional official state aliases (`Orissa`->`Odisha`, `Uttaranchal`->`Uttarakhand`, `Keralam`->`Kerala`, `Pondicherry`->`Puducherry`) now normalize cleanly inside verified exact districts without inventing markets or coordinates.
- **Inspection of All `30` Unmapped Markets in `agropulse_market.db`:**
  - All `30` are distinct regional/sub-district APMCs absent from `worldLocations.json`:
    - **District/state absent from `worldLocations.json` (`26` markets):** `Karnataka / Gadag / Rona APMC`; `Keralam / Kasargod / Kanjangadu Market`; `Madhya Pradesh` markets in Dewas (`Haatpipliya`, `Kannod`, `Loharda`), Khandwa (`Harsood`, `Pandhana`), Mandsaur (`Piplya`, `Shamgarh`), Neemuch (`Javad`), Rajgarh (`Kurawar`, `Narsinghgarh`), Ratlam (`Jaora`, `Ratlam`, `Sailana`), Vidisha (`Shamshabad`); `Maharashtra / Dharashiv / APMC Paranda` & `Kolhapur / APMC Kolhapur`; `Telangana / Suryapet / Huzurnagar APMC`; `Tripura` (`Panisagar`, `Champaknagar`); `Uttar Pradesh` in Bulandshahar (`Anoop Shahar`), Chitrakut (`Karvi`), Jalaun (`Kalpi`), Jhansi (`Jhansi`), Mirzapur (`Ahirora`).
    - **Distinct sub-district mandis inside registered districts (`4` markets):** `Maharashtra / Nagpur` (`APMC Kamthi`, `APMC Katol`, distinct from `Kalamna Market Yard` & `Nagpur Orange Market`) and `Madhya Pradesh / Ujjain` (`Badnagar APMC`, `Khachrod APMC`, distinct from `Ujjain Soybean Mandi` & `Nagda Grain Market`).
  - Per strict policy against inventing coordinates or fuzzy-merging different markets, **all `30` remain accurately tracked as unmapped** (`0` invented coordinates, `0` false merges).

---

## 5. Remaining Unmapped and Ambiguous Commodities

Evaluated against all `50` stored SQLite observations:
- **`needs_review` (`1` row):** `"basil"` (cannot disambiguate culinary sweet basil from medicinal `Tulsi`).
- **`unmapped` (`1` row):** `"Fish"` (aquaculture commodity; intentionally excluded from crop taxonomy).

---

## 6. Updated Mapping Coverage (Exact Counts)

| Metric | Before Phase 3C.1 | After Phase 3C.1 |
|---|---:|---:|
| Unique Catalogue Crops (`crops.json` + `CropRegistry`) | `144` (`8` groups) | **`193` (`12` categories, `0` duplicates)** |
| Confirmed Verified AGMARKNET Crop Specs | `21` | **`32`** |
| Needs-Review Crop Specs | `10` | **`20`** |
| Unmapped Catalogue Crops | `113` | **`141`** |
| Stored DB Commodity Matches (`50` live rows) | `33 / 50` (**`66.0%`**) | **`48 / 50` (`96.0%`)** |
| Unmatched Stored Commodities | `17` rows (`12` strings) | **`2` rows (`1` `needs_review`: `basil`, `1` non-crop: `Fish`)** |
| Verified Registered Markets (`worldLocations.json`) | `127` (`93` India) | **`127` (`93` India)** *(no invented markets/coords)* |
| Stored Unmapped Regional Markets | `30` distinct | **`30` distinct** *(no false merges)* |

---

## 7. Database Preservation Verification

- Confirmed `backend/data/agropulse_market.db` retains all **`50`** original `market_observations` intact without row deletions, modified raw values, or unique-key changes.
- Automated test `test_existing_database_observations_preserved_and_readable_via_new_aliases` verified that querying `"Pigeonpea (Tur)"` at `Nagpur / APMC Katol` retrieves unmodified historical observation data stored under raw commodity `"Red gram/Arhar/Tur(whole)"` (`price_per_quintal=8850.0`, `HISTORICAL_OBSERVATION`).

---

## 8. Test Results

All checks executed cleanly after final code edits:
1. **Backend Unit Tests (`backend/`):** `.\venv\Scripts\python.exe -m unittest discover -s tests -v`
   - **Exit Code:** `0` — **`Ran 29 tests in 21.730s — OK`**
2. **Frontend TypeScript Checks (`frontend/`):**
   - `npx tsc -b --pretty false` -> **Exit Code: `0`**
   - `npx tsc -p tsconfig.json --noEmit --pretty false` -> **Exit Code: `0`**
3. **Frontend Unit Tests (`frontend/`):** `node --test tests\*.test.mjs`
   - **Exit Code: `0`** — **`5 passed, 0 failed`**
4. **Frontend Production Build (`frontend/`):** `npm run build`
   - **Exit Code: `0`** — `✓ built in 9.32s`
5. **Diff Check (`repo root`):** `git diff --check`
   - **Exit Code: `0`**

---

## 9. `.joblib` Artifact Integrity Confirmation

All three model files in `backend/models/` remain untouched:
- `crop_price_v2.joblib`: `13148337` bytes (`09-12-2026 22:47:50`)
- `metadata_v2.joblib`: `136` bytes (`09-12-2026 22:47:50`)
- `scaler_v2.joblib`: `967` bytes (`09-12-2026 22:47:50`)

---

## 10. Git Status and No-Commit Confirmation

No Git commit, push, or history rewrite occurred, no `.env` or secret values were changed, and no models were retrained.

