# AgroPulse-AI — Phase 3C.9 Universal Crop Mapping & Discovery Report

**Generated:** 2026-12-13T15:28:39.257127+00:00  
**Audit Data File:** [`PHASE_3C_9_CROP_MAPPING_AUDIT.json`](file:///C:/AgroPulseAI/AgroPulse-AI/PHASE_3C_9_CROP_MAPPING_AUDIT.json)  
**Canonical Crops Total:** **198** across **12** categories (`source_duplicates_detected = []`)

---

## 1. Executive Summary & Progress vs. Phase 3C.8 Baseline

| Metric | Pre-3C.9 (Phase 3C.8) | Post-3C.9 Verified Actual | Notes |
| :--- | :---: | :---: | :--- |
| Canonical Crops Registered | 195 | **198** | All 195 preserved; added 3 AGMARKNET-verified crops (`Sweet Lime (Mosambi)`, `Round Gourd (Tinda)`, `Kohlrabi (Knool Khol)`) |
| `VERIFIED_CROP` Mappings | 62 | **121** | **+59** crops resolved with verified AGMARKNET live evidence & observation counts |
| `NEEDS_REVIEW` Registry Entries | 3 | **3** | Explicitly retained: `coconut` (mixed nuts vs qtl), `ginger` (green vs dry), `chili_pepper` (green vs dry) |
| Registered Crops Without Source Match (`UNKNOWN` / `NEEDS_MAPPING_REVIEW` total) | 133 (`NEEDS_MAPPING_REVIEW`) | **77** (`74` unmapped + `3` review) | Down from 133; every single remaining crop accounted for explicitly |
| External `SOURCE_AVAILABLE` (Uncollected Verified) | 0 | **59** | Verified AGMARKNET strings (`total > 0`) confirmed on `data.gov.in` resource `35985678` |
| `PARTIALLY_COLLECTED` (In SQLite DB) | 59 | **59** | Real verified observations persisted in `market_observations` |
| `NO_SOURCE_DATA_FOUND` | 3 | **3** | Empty partitions completed cleanly (`banana`, `papaya` empty partition probes where applicable) |
| Non-Crop Labels Segregated | 7 | **7** | `Firewood`, `Wood`, `Cow`, `She Buffalo`, `Ox`, `Goat`, `Fish` (`NON_CROP`) |
| Explicitly Ambiguous Commodity Strings | 5 | **11** | Held out of canonical auto-merge (`basil`, `buttery`, `Banana - Green`, `Mango(Raw-Ripe)`, `Sweet Pumpkin`, `Papaya (Raw)`, `Tamarind Seed`, `Squash(Chappal Kadoo)`, `Kinnow`, `Raya`, `Pegeon Pea (Arhar Fali)`) |
| ML Readiness Distribution | `TRAINING_READY`: 1, `EXPLORATORY`: 17, `NOT_READY`: 177 | `TRAINING_READY`: **1**, `EXPLORATORY`: **17**, `NOT_READY`: **180** | No ML retraining performed in Phase 3C.9 |

---

## 2. Repeatable Commodity Discovery & Review Queue (`CropDiscoveryService`)

- **Service Module:** [`crop_discovery_service.py`](file:///C:/AgroPulseAI/AgroPulse-AI/backend/services/crop_discovery_service.py)
- **Persistence Tables:** `crop_registry_catalog` (198 rows) and `crop_discovery_queue` in SQLite.
- **SQLite Scan Summary:**
  - Unique normalized commodities scanned (observations + quarantined + rejected): **72**
  - Classification breakdown: `{"VERIFIED_ALIAS": 61, "NON_CROP": 6, "NEEDS_REVIEW": 5}`
  - Duplicate variant groups collapsed safely via whitespace/punctuation normalization: **1**
  - Items held in active review queue (`review_queue_count = 5`):

| Raw Commodity | Classification | Suggested Crop ID | Sample Rows | Evidence / Reason |
| :--- | :--- | :--- | :---: | :--- |
| `basil` | `NEEDS_REVIEW` | `None` | 1 | Culinary sweet basil vs. medicinal Holy Basil (Tulsi) cannot be resolved without botanical variety. |
| `buttery` | `NEEDS_REVIEW` | `None` | 1 | Ambiguous raw AGMARKNET commodity string ('buttery'); cannot determine botanical identity safely. |
| `Chili Red` | `NEEDS_REVIEW` | `chili_pepper` | 1 | Held in NEEDS_REVIEW: fresh 'Green Chilli' (2.32M) and dried spice 'Dry Chillies'/'Chili Red' (150k+) span incompatible price bands. |
| `Ginger(Dry)` | `NEEDS_REVIEW` | `ginger` | 1 | Held in NEEDS_REVIEW: AGMARKNET separates 'Ginger(Green)' (1.03M) from 'Ginger(Dry)' with 4x-10x moisture price spread. |
| `Green Chilli` | `NEEDS_REVIEW` | `chili_pepper` | 1 | Held in NEEDS_REVIEW: fresh 'Green Chilli' (2.32M) and dried spice 'Dry Chillies'/'Chili Red' (150k+) span incompatible price bands. |

---

## 3. Observed Non-Crop / Unmapped Source Commodities in `market_observations`

| Source Commodity String | Registry Status | Observations | Distinct Dates | Distinct States |
| :--- | :--- | :---: | :---: | :---: |
| `Firewood` | `non_crop` | 53 | 4 | 1 |
| `Cow` | `non_crop` | 2 | 2 | 2 |
| `Fish` | `non_crop` | 1 | 1 | 1 |
| `Goat` | `non_crop` | 1 | 1 | 1 |
| `Ox` | `non_crop` | 1 | 1 | 1 |
| `She Buffalo` | `non_crop` | 1 | 1 | 1 |
| `basil` | `needs_review` | 1 | 1 | 1 |
| `buttery` | `needs_review` | 1 | 1 | 1 |

---

## 4. Complete Universal Matrix — All 198 Canonical Crops

Every single registered crop is listed below (including zero-observation entries, never silently excluded):

| # | Canonical ID | Display Name | Category | Classification | Collection Status | Confidence | Price Unit | Official AGMARKNET Aliases | Local Names | SQLite Obs | Dates | Quarantined | ML Readiness |
| :---: | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | `rice` | Rice | cereals_and_millets | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Paddy(Common), Rice, Paddy(Dhan)(Common), Paddy(Dhan)(Basmati), Paddy(Basmati) | — | 295 | 6 | 0 | `EXPLORATORY` |
| 2 | `wheat` | Wheat | cereals_and_millets | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Wheat | — | 4503 | 74 | 1 | `TRAINING_READY` |
| 3 | `maize` | Maize | cereals_and_millets | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Maize | — | 227 | 7 | 2 | `EXPLORATORY` |
| 4 | `barley` | Barley | cereals_and_millets | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Barley (Jau) | Jau | 0 | 0 | 0 | `NOT_READY` |
| 5 | `oats` | Oats | cereals_and_millets | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 6 | `rye` | Rye | cereals_and_millets | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 7 | `sorghum` | Sorghum | cereals_and_millets | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Jowar(Sorghum) | — | 54 | 2 | 0 | `NOT_READY` |
| 8 | `pearl_millet` | Pearl Millet | cereals_and_millets | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Bajra(Pearl Millet/Cumbu) | — | 35 | 4 | 0 | `EXPLORATORY` |
| 9 | `finger_millet` | Finger Millet | cereals_and_millets | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Ragi (Finger Millet) | Ragi, Nachni, Kelvaragu | 0 | 0 | 0 | `NOT_READY` |
| 10 | `foxtail_millet` | Foxtail Millet | cereals_and_millets | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | INR/quintal | — | — | 0 | 0 | 0 | `NOT_READY` |
| 11 | `kodo_millet` | Kodo Millet | cereals_and_millets | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Kodo Millet(Varagu) | — | 1 | 1 | 0 | `NOT_READY` |
| 12 | `little_millet` | Little Millet | cereals_and_millets | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Same/Savi | Kutki, Sama, Same, Savi | 0 | 0 | 0 | `NOT_READY` |
| 13 | `barnyard_millet` | Barnyard Millet | cereals_and_millets | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | INR/quintal | — | — | 0 | 0 | 0 | `NOT_READY` |
| 14 | `proso_millet` | Proso Millet | cereals_and_millets | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | INR/quintal | — | — | 0 | 0 | 0 | `NOT_READY` |
| 15 | `browntop_millet` | Browntop Millet | cereals_and_millets | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | INR/quintal | — | — | 0 | 0 | 0 | `NOT_READY` |
| 16 | `chickpea_chana` | Chickpea (Chana) | pulses_and_dals | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Bengal Gram(Gram)(Whole) | — | 674 | 8 | 0 | `EXPLORATORY` |
| 17 | `kabuli_chana` | Kabuli Chana | pulses_and_dals | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Kabuli Chana(Chickpeas-White) | — | 4 | 3 | 0 | `NOT_READY` |
| 18 | `pigeonpea_tur` | Pigeonpea (Tur) | pulses_and_dals | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Arhar (Tur/Red Gram)(Whole), Red gram/Arhar/Tur(whole) | — | 195 | 8 | 0 | `EXPLORATORY` |
| 19 | `lentil_masoor` | Lentil (Masoor) | pulses_and_dals | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Lentil(Masur)(Whole), Lentil (Masur)(Whole) | — | 3 | 3 | 0 | `NOT_READY` |
| 20 | `green_gram_moong` | Green Gram (Moong) | pulses_and_dals | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Green Gram(Moong)(Whole), Green Gram (Moong)(Whole) | — | 118 | 5 | 0 | `EXPLORATORY` |
| 21 | `black_gram_urad` | Black Gram (Urad) | pulses_and_dals | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Black Gram (Urd Beans)(Whole), Black Gram(Urd Beans)(Whole) | — | 8 | 2 | 0 | `NOT_READY` |
| 22 | `moth_bean_matki` | Moth Bean (Matki) | pulses_and_dals | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | INR/quintal | — | — | 0 | 0 | 0 | `NOT_READY` |
| 23 | `horse_gram_kulthi` | Horse Gram (Kulthi) | pulses_and_dals | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Kulthi(Horse Gram) | Kulthi, Gahat, Ulavalu, Kollu | 0 | 0 | 0 | `NOT_READY` |
| 24 | `cowpea_lobia` | Cowpea (Lobia) | pulses_and_dals | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Cowpea (Lobia/Karamani), Karamani | Lobia, Karamani, Chawli, Alasande | 0 | 0 | 0 | `NOT_READY` |
| 25 | `field_pea_matar_dry` | Field Pea (Matar Dry) | pulses_and_dals | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Peas(Dry) | Matar, Sukha Matar | 0 | 0 | 0 | `NOT_READY` |
| 26 | `rajma_kidney_bean` | Rajma (Kidney Bean) | pulses_and_dals | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | INR/quintal | — | — | 0 | 0 | 0 | `NOT_READY` |
| 27 | `lathyrus_khesari` | Lathyrus (Khesari) | pulses_and_dals | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Lak(Teora) | — | 2 | 2 | 0 | `NOT_READY` |
| 28 | `soybean` | Soybean | oilseeds | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Soyabean, Soybean | — | 308 | 6 | 0 | `EXPLORATORY` |
| 29 | `groundnut` | Groundnut | oilseeds | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Groundnut | — | 253 | 8 | 0 | `EXPLORATORY` |
| 30 | `mustard` | Mustard | oilseeds | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Mustard | — | 95 | 4 | 0 | `EXPLORATORY` |
| 31 | `rapeseed` | Rapeseed | oilseeds | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Toria | Toria, Lahi | 0 | 0 | 0 | `NOT_READY` |
| 32 | `sunflower` | Sunflower | oilseeds | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Sunflower | Surajmukhi, Suryakanthi | 0 | 0 | 0 | `NOT_READY` |
| 33 | `sesame_til` | Sesame (Til) | oilseeds | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Sesamum(Sesame,Gingelly,Til) | — | 11 | 3 | 0 | `NOT_READY` |
| 34 | `linseed` | Linseed | oilseeds | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Linseed | — | 4 | 3 | 0 | `NOT_READY` |
| 35 | `castor_seed` | Castor Seed | oilseeds | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Castor Seed | Arandi, Erand, Amudalu | 0 | 0 | 0 | `NOT_READY` |
| 36 | `safflower_kardi` | Safflower (Kardi) | oilseeds | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Safflower | Kardi, Kusum, Kusuma | 0 | 0 | 0 | `NOT_READY` |
| 37 | `niger_seed_ramtil` | Niger Seed (Ramtil) | oilseeds | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Niger Seed(Ramtil) | Ramtil, Kalatil, Valasulu | 0 | 0 | 0 | `NOT_READY` |
| 38 | `tomato` | Tomato | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Tomato | — | 56 | 1 | 0 | `NOT_READY` |
| 39 | `onion` | Onion | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Onion | — | 60 | 4 | 2 | `EXPLORATORY` |
| 40 | `garlic` | Garlic | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Garlic | — | 30 | 3 | 5 | `EXPLORATORY` |
| 41 | `potato` | Potato | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Potato | — | 456 | 4 | 0 | `EXPLORATORY` |
| 42 | `sweet_potato` | Sweet Potato | vegetables | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Sweet Potato | Shakarkand, Ratalu, Chilakada Dumpa | 0 | 0 | 0 | `NOT_READY` |
| 43 | `carrot` | Carrot | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Carrot | — | 3 | 3 | 0 | `NOT_READY` |
| 44 | `cabbage` | Cabbage | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Cabbage | — | 36 | 2 | 0 | `NOT_READY` |
| 45 | `cauliflower` | Cauliflower | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Cauliflower | — | 78 | 1 | 0 | `NOT_READY` |
| 46 | `broccoli` | Broccoli | vegetables | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Brocoli | — | 0 | 0 | 0 | `NOT_READY` |
| 47 | `spinach` | Spinach | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Spinach | — | 12 | 1 | 9 | `NOT_READY` |
| 48 | `amaranthus_greens` | Amaranthus Greens | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Amaranthus | — | 1 | 1 | 0 | `NOT_READY` |
| 49 | `fenugreek_leaves_methi` | Fenugreek Leaves (Methi) | vegetables | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Methi(Leaves) | Methi Bhaji, Hari Methi | 0 | 0 | 0 | `NOT_READY` |
| 50 | `coriander_leaves` | Coriander Leaves | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Coriander(Leaves) | — | 19 | 3 | 13 | `NOT_READY` |
| 51 | `lettuce` | Lettuce | vegetables | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 52 | `eggplant` | Eggplant | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Brinjal | — | 133 | 1 | 0 | `NOT_READY` |
| 53 | `okra` | Okra | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Bhindi(Ladies Finger) | — | 131 | 1 | 0 | `NOT_READY` |
| 54 | `cucumber` | Cucumber | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Cucumbar(Kheera), Cucumber(Kheera) | — | 31 | 2 | 0 | `NOT_READY` |
| 55 | `pumpkin` | Pumpkin | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Pumpkin | — | 111 | 2 | 0 | `NOT_READY` |
| 56 | `bottle_gourd` | Bottle Gourd | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Bottle gourd | — | 121 | 1 | 0 | `NOT_READY` |
| 57 | `bitter_gourd` | Bitter Gourd | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Bitter gourd | — | 26 | 2 | 0 | `NOT_READY` |
| 58 | `ridge_gourd` | Ridge Gourd | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Ridgeguard(Tori), Ridge Gourd | — | 69 | 5 | 0 | `EXPLORATORY` |
| 59 | `snake_gourd` | Snake Gourd | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Snakeguard, Snake Gourd | — | 3 | 1 | 0 | `NOT_READY` |
| 60 | `ash_gourd` | Ash Gourd | vegetables | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Ashgourd | Petha, Safed Kaddu, Boodidha Gummadi | 0 | 0 | 0 | `NOT_READY` |
| 61 | `sponge_gourd` | Sponge Gourd | vegetables | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Sponge gourd | Gilki, Nenua, Ghosale | 0 | 0 | 0 | `NOT_READY` |
| 62 | `pointed_gourd_parwal` | Pointed Gourd (Parwal) | vegetables | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Pointed gourd (Parval) | Parwal, Parval, Potol | 0 | 0 | 0 | `NOT_READY` |
| 63 | `ivy_gourd_tindora` | Ivy Gourd (Tindora) | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Thondekai, Tindora, Tendli, Kovakkai | — | 59 | 4 | 0 | `EXPLORATORY` |
| 64 | `drumstick_moringa` | Drumstick (Moringa) | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Drumstick | — | 13 | 1 | 0 | `NOT_READY` |
| 65 | `cluster_beans_guar_phali` | Cluster Beans (Guar Phali) | vegetables | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Cluster beans | Gawar Phali, Goruchikkudu | 0 | 0 | 0 | `NOT_READY` |
| 66 | `radish` | Radish | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Raddish, Radish | — | 83 | 5 | 5 | `EXPLORATORY` |
| 67 | `turnip` | Turnip | vegetables | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Turnip | Shalgam | 0 | 0 | 0 | `NOT_READY` |
| 68 | `beetroot` | Beetroot | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Beetroot | — | 6 | 1 | 0 | `NOT_READY` |
| 69 | `kohlrabi_knool_khol` | Kohlrabi (Knool Khol) | vegetables | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Knool Khol | Ganth Gobhi, Navil Kosu, Nolkol | 0 | 0 | 0 | `NOT_READY` |
| 70 | `round_gourd_tinda` | Round Gourd (Tinda) | vegetables | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Tinda | Tinda, Dilpasand | 0 | 0 | 0 | `NOT_READY` |
| 71 | `zucchini` | Zucchini | vegetables | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 72 | `green_beans` | Green Beans | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | French Beans(Frasbean), French Beans (Frasbean) | — | 1 | 1 | 0 | `NOT_READY` |
| 73 | `peas` | Peas | vegetables | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Green Peas, Peas Wet | — | 7 | 3 | 0 | `NOT_READY` |
| 74 | `bell_pepper` | Bell Pepper | vegetables | `VERIFIED_CROP` | `NO_SOURCE_DATA_FOUND` | high | INR/quintal | Capsicum | — | 0 | 0 | 0 | `NOT_READY` |
| 75 | `apple` | Apple | fruits | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Apple | — | 1 | 1 | 0 | `NOT_READY` |
| 76 | `banana` | Banana | fruits | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Banana | — | 5 | 2 | 0 | `NOT_READY` |
| 77 | `mango` | Mango | fruits | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Mango | — | 1 | 1 | 0 | `NOT_READY` |
| 78 | `orange` | Orange | fruits | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Orange | — | 1 | 1 | 0 | `NOT_READY` |
| 79 | `sweet_lime_mosambi` | Sweet Lime (Mosambi) | fruits | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Mousambi(Sweet Lime) | Mosambi, Mousambi, Bathayi, Sathukudi | 0 | 0 | 0 | `NOT_READY` |
| 80 | `lemon` | Lemon | fruits | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Lemon | — | 16 | 1 | 0 | `NOT_READY` |
| 81 | `lime` | Lime | fruits | `VERIFIED_CROP` | `NO_SOURCE_DATA_FOUND` | high | INR/quintal | Lime | — | 0 | 0 | 0 | `NOT_READY` |
| 82 | `papaya` | Papaya | fruits | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Papaya | — | 28 | 1 | 2 | `NOT_READY` |
| 83 | `pineapple` | Pineapple | fruits | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Pineapple | Ananas | 0 | 0 | 0 | `NOT_READY` |
| 84 | `grapes` | Grapes | fruits | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Grapes | Angoor, Draksha | 0 | 0 | 0 | `NOT_READY` |
| 85 | `watermelon` | Watermelon | fruits | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Water Melon | Tarbooz, Puchakaya | 0 | 0 | 0 | `NOT_READY` |
| 86 | `muskmelon` | Muskmelon | fruits | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Karbuja(Musk Melon) | Kharbuja, Karbuja | 0 | 0 | 0 | `NOT_READY` |
| 87 | `pomegranate` | Pomegranate | fruits | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Pomegranate | Anar, Dalimb, Danimma | 0 | 0 | 0 | `NOT_READY` |
| 88 | `guava` | Guava | fruits | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Guava | Amrud, Peru, Jama | 0 | 0 | 0 | `NOT_READY` |
| 89 | `sapota_chikoo` | Sapota (Chikoo) | fruits | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Chikoos(Sapota), Sapota | — | 12 | 2 | 0 | `NOT_READY` |
| 90 | `amla_indian_gooseberry` | Amla (Indian Gooseberry) | fruits | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Amla(Nelli Kai) | Amla, Nelli Kai, Usirikaya | 0 | 0 | 0 | `NOT_READY` |
| 91 | `ber_indian_jujube` | Ber (Indian Jujube) | fruits | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Borehannu | Ber, Borehannu, Regu Pandu | 0 | 0 | 0 | `NOT_READY` |
| 92 | `jamun` | Jamun | fruits | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Jamun(Narale Hannu) | Jamun, Narale Hannu, Neredu | 0 | 0 | 0 | `NOT_READY` |
| 93 | `wood_apple_bael` | Wood Apple (Bael) | fruits | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 94 | `strawberry` | Strawberry | fruits | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 95 | `blueberry` | Blueberry | fruits | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 96 | `cherry` | Cherry | fruits | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Cherry | — | 0 | 0 | 0 | `NOT_READY` |
| 97 | `peach` | Peach | fruits | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Peach | Aadoo | 0 | 0 | 0 | `NOT_READY` |
| 98 | `pear` | Pear | fruits | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Pear(Marasebu) | Nashpati, Marasebu | 0 | 0 | 0 | `NOT_READY` |
| 99 | `plum` | Plum | fruits | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Plum | Aloobukhara | 0 | 0 | 0 | `NOT_READY` |
| 100 | `apricot` | Apricot | fruits | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 101 | `kiwi` | Kiwi | fruits | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 102 | `dragon_fruit` | Dragon Fruit | fruits | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 103 | `lychee` | Lychee | fruits | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Litchi | Litchi | 0 | 0 | 0 | `NOT_READY` |
| 104 | `jackfruit` | Jackfruit | fruits | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Jack Fruit | Kathal, Phanas, Panasa | 0 | 0 | 0 | `NOT_READY` |
| 105 | `avocado` | Avocado | fruits | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 106 | `fig` | Fig | fruits | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Fig(Anjura/Anjeer) | Anjeer, Anjura | 0 | 0 | 0 | `NOT_READY` |
| 107 | `date` | Date | fruits | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 108 | `custard_apple` | Custard Apple | fruits | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Custard Apple (Sharifa) | Sharifa, Sitaphal, Seethapalam | 0 | 0 | 0 | `NOT_READY` |
| 109 | `passion_fruit` | Passion Fruit | fruits | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 110 | `durian` | Durian | fruits | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 111 | `mangosteen` | Mangosteen | fruits | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 112 | `black_pepper` | Black Pepper | spices_and_condiments | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Black pepper | Kali Mirch, Miriyalu, Kurumulaku | 0 | 0 | 0 | `NOT_READY` |
| 113 | `cardamom` | Cardamom | spices_and_condiments | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Cardamoms | Elaichi, Elakki, Yalakulu | 0 | 0 | 0 | `NOT_READY` |
| 114 | `black_cardamom_badi_elaichi` | Black Cardamom (Badi Elaichi) | spices_and_condiments | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 115 | `clove` | Clove | spices_and_condiments | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Cloves | Laung, Lavangam | 0 | 0 | 0 | `NOT_READY` |
| 116 | `cinnamon` | Cinnamon | spices_and_condiments | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 117 | `nutmeg` | Nutmeg | spices_and_condiments | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Nutmeg | Jaiphal, Jajikaya | 0 | 0 | 0 | `NOT_READY` |
| 118 | `turmeric` | Turmeric | spices_and_condiments | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Turmeric | — | 79 | 22 | 0 | `EXPLORATORY` |
| 119 | `ginger` | Ginger | spices_and_condiments | `NEEDS_REVIEW` | `NEEDS_MAPPING_REVIEW` | medium_review | INR/quintal | Ginger(Green), Ginger(Dry) | — | 1 | 1 | 0 | `NOT_READY` |
| 120 | `coriander` | Coriander | spices_and_condiments | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Corriander seed | — | 9 | 3 | 0 | `NOT_READY` |
| 121 | `cumin` | Cumin | spices_and_condiments | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Cummin Seed(Jeera) | — | 48 | 1 | 0 | `NOT_READY` |
| 122 | `fenugreek` | Fenugreek | spices_and_condiments | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Methi Seeds | — | 3 | 2 | 0 | `NOT_READY` |
| 123 | `fennel` | Fennel | spices_and_condiments | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Soanf | Saunf, Soanf, Sompu | 0 | 0 | 0 | `NOT_READY` |
| 124 | `ajwain_carom_seeds` | Ajwain (Carom Seeds) | spices_and_condiments | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Ajwan | Ajwain, Vamu, Omam | 0 | 0 | 0 | `NOT_READY` |
| 125 | `asafoetida_hing` | Asafoetida (Hing) | spices_and_condiments | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 126 | `star_anise` | Star Anise | spices_and_condiments | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 127 | `saffron` | Saffron | spices_and_condiments | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Saffron | Kesar | 0 | 0 | 0 | `NOT_READY` |
| 128 | `vanilla` | Vanilla | spices_and_condiments | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 129 | `bay_leaf` | Bay Leaf | spices_and_condiments | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Bay leaf (Tejpatta) | Tejpatta, Bagharak | 0 | 0 | 0 | `NOT_READY` |
| 130 | `dill` | Dill | spices_and_condiments | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 131 | `paprika` | Paprika | spices_and_condiments | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 132 | `chili_pepper` | Chili Pepper | spices_and_condiments | `NEEDS_REVIEW` | `NEEDS_MAPPING_REVIEW` | medium_review | INR/quintal | Chillies (Red), Chili Red, Green Chilli, Dry Chillies | — | 2 | 2 | 0 | `NOT_READY` |
| 133 | `tamarind` | Tamarind | spices_and_condiments | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Tamarind Fruit | Imli, Chintapandu, Puli | 0 | 0 | 0 | `NOT_READY` |
| 134 | `cotton` | Cotton | fibre_crops | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Cotton | — | 49 | 1 | 0 | `NOT_READY` |
| 135 | `jute` | Jute | fibre_crops | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Jute | Pat, Paat, San | 0 | 0 | 0 | `NOT_READY` |
| 136 | `mesta` | Mesta | fibre_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 137 | `sunn_hemp` | Sunn Hemp | fibre_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 138 | `sugarcane` | Sugarcane | sugar_and_commercial_crops | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Sugarcane | Ganna, Cheruku, Karumbu | 0 | 0 | 0 | `NOT_READY` |
| 139 | `sugar_beet` | Sugar Beet | sugar_and_commercial_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 140 | `tobacco` | Tobacco | sugar_and_commercial_crops | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Tobacco | Tambaku, Pogaku | 0 | 0 | 0 | `NOT_READY` |
| 141 | `guar_seed` | Guar Seed | sugar_and_commercial_crops | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Guar Seed(Cluster Beans Seed) | — | 25 | 1 | 0 | `NOT_READY` |
| 142 | `tea` | Tea | plantation_and_beverage_crops | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Tea | Chai, Theyaku | 0 | 0 | 0 | `NOT_READY` |
| 143 | `coffee` | Coffee | plantation_and_beverage_crops | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Coffee | — | 0 | 0 | 0 | `NOT_READY` |
| 144 | `cocoa` | Cocoa | plantation_and_beverage_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 145 | `rubber` | Rubber | plantation_and_beverage_crops | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Rubber | — | 0 | 0 | 0 | `NOT_READY` |
| 146 | `coconut` | Coconut | plantation_and_beverage_crops | `NEEDS_REVIEW` | `NEEDS_MAPPING_REVIEW` | medium_review | unknown | Coconut | — | 0 | 0 | 0 | `NOT_READY` |
| 147 | `copra` | Copra | plantation_and_beverage_crops | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Copra | — | 1 | 1 | 0 | `NOT_READY` |
| 148 | `oil_palm` | Oil Palm | plantation_and_beverage_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 149 | `arecanut` | Arecanut | plantation_and_beverage_crops | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Arecanut(Betelnut/Supari) | Supari, Adike, Vakka | 0 | 0 | 0 | `NOT_READY` |
| 150 | `cashew` | Cashew | plantation_and_beverage_crops | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Cashewnuts | Kaju, Jeedipappu | 0 | 0 | 0 | `NOT_READY` |
| 151 | `alfalfa` | Alfalfa | fodder_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 152 | `berseem` | Berseem | fodder_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 153 | `napier_grass` | Napier Grass | fodder_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 154 | `guinea_grass` | Guinea Grass | fodder_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 155 | `sudan_grass` | Sudan Grass | fodder_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 156 | `fodder_maize` | Fodder Maize | fodder_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 157 | `fodder_sorghum` | Fodder Sorghum | fodder_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 158 | `cowpea_fodder` | Cowpea Fodder | fodder_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 159 | `oat_fodder` | Oat Fodder | fodder_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 160 | `stylo` | Stylo | fodder_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 161 | `para_grass` | Para Grass | fodder_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 162 | `rhodes_grass` | Rhodes Grass | fodder_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 163 | `setaria` | Setaria | fodder_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 164 | `fodder_millet` | Fodder Millet | fodder_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 165 | `aloe_vera` | Aloe Vera | medicinal_and_aromatic_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 166 | `ashwagandha` | Ashwagandha | medicinal_and_aromatic_crops | `VERIFIED_CROP` | `NO_SOURCE_DATA_FOUND` | high | INR/quintal | Ashwagandha | — | 0 | 0 | 0 | `NOT_READY` |
| 167 | `tulsi` | Tulsi | medicinal_and_aromatic_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 168 | `neem` | Neem | medicinal_and_aromatic_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 169 | `mint` | Mint | medicinal_and_aromatic_crops | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Mint(Pudina) | Pudina | 0 | 0 | 0 | `NOT_READY` |
| 170 | `lemongrass` | Lemongrass | medicinal_and_aromatic_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 171 | `citronella` | Citronella | medicinal_and_aromatic_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 172 | `palmarosa` | Palmarosa | medicinal_and_aromatic_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 173 | `brahmi` | Brahmi | medicinal_and_aromatic_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 174 | `shatavari` | Shatavari | medicinal_and_aromatic_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 175 | `giloy` | Giloy | medicinal_and_aromatic_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 176 | `sarpagandha` | Sarpagandha | medicinal_and_aromatic_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 177 | `senna` | Senna | medicinal_and_aromatic_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 178 | `isabgol` | Isabgol | medicinal_and_aromatic_crops | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Isabgul(Psyllium) | — | 1 | 1 | 0 | `NOT_READY` |
| 179 | `kalmegh` | Kalmegh | medicinal_and_aromatic_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 180 | `safed_musli` | Safed Musli | medicinal_and_aromatic_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 181 | `stevia` | Stevia | medicinal_and_aromatic_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 182 | `artemisia` | Artemisia | medicinal_and_aromatic_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 183 | `chamomile` | Chamomile | medicinal_and_aromatic_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 184 | `lavender` | Lavender | medicinal_and_aromatic_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 185 | `echinacea` | Echinacea | medicinal_and_aromatic_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 186 | `ginseng` | Ginseng | medicinal_and_aromatic_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 187 | `cassava` | Cassava | regional_and_less_common_crops | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Tapioca | — | 963 | 11 | 70 | `EXPLORATORY` |
| 188 | `yam` | Yam | regional_and_less_common_crops | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Yam (Ratalu) | Ratalu | 0 | 0 | 0 | `NOT_READY` |
| 189 | `elephant_foot_yam` | Elephant Foot Yam (Suran) | regional_and_less_common_crops | `VERIFIED_CROP` | `PARTIALLY_COLLECTED` | high | INR/quintal | Elephant Yam(Suran)/Amorphophallus | — | 1 | 1 | 0 | `NOT_READY` |
| 190 | `taro` | Taro | regional_and_less_common_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 191 | `colocasia_arbi` | Colocasia (Arbi) | regional_and_less_common_crops | `VERIFIED_CROP` | `SOURCE_AVAILABLE` | high | INR/quintal | Colacasia | Arbi, Arvi, Chama Dumpa | 0 | 0 | 0 | `NOT_READY` |
| 192 | `teff` | Teff | regional_and_less_common_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 193 | `quinoa` | Quinoa | regional_and_less_common_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 194 | `amaranth_grain_rajgira` | Amaranth Grain (Rajgira) | regional_and_less_common_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | INR/quintal | — | — | 0 | 0 | 0 | `NOT_READY` |
| 195 | `buckwheat` | Buckwheat | regional_and_less_common_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 196 | `makhana_fox_nut` | Makhana (Fox Nut) | regional_and_less_common_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 197 | `water_chestnut_singhara` | Water Chestnut (Singhara) | regional_and_less_common_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
| 198 | `bamboo_shoot` | Bamboo Shoot | regional_and_less_common_crops | `UNKNOWN` | `NEEDS_MAPPING_REVIEW` | unverified | unknown | — | — | 0 | 0 | 0 | `NOT_READY` |
