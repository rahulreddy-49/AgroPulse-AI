# Phase 2 — Backend Python 3.12 CI Stabilization Report

**Date:** 2027-01-02
**Baseline Prior to Fix:** `3cb20cd0747c13c61959c2a66376035b937e1d41`
**Fix Commit:** `fbeb3983b7218d9789105d1e8a09e0fd5e614a65` (`test(ci): isolate backend integration tests from local data`)
**Outcome:** **ALL 3 / 3 GitHub Actions CI Jobs PASSED (`completed / success`)**

---

## 1. Live GitHub Actions Workflow Verification (`fbeb398`)

- **Workflow Run URL:** `https://github.com/rahulreddy-49/AgroPulse-AI/actions/runs/53332912899`
- **Overall Conclusion:** **`completed / success`**

| Job Name | Job ID | Status / Conclusion | Duration |
| :--- | :--- | :---: | :---: |
| **`Frontend Node 22 Verification`** | `165167394127` | **`completed / success`** | `28s` (`17:35:32Z` → `17:36:00Z`) |
| **`Backend Python 3.12 Verification`** | `165167394380` | **`completed / success`** | `1m43s` (`17:35:31Z` → `17:37:14Z`) |
| **`Redis 7 Multi-Worker Integration Verification`** | `165167394485` | **`completed / success`** | `50s` (`17:35:31Z` → `17:36:21Z`) |

---

## 2. Deterministic CI Fixture Architecture (`Option A`)

Added `backend/tests/ci_market_fixture.py` (compact, deterministic, explicitly synthetic — **NOT** a fake 12,427-row production dump):
- **`has_curated_market_db(db_path, min_observations=1000)`:** Checks that `market_observations` contains `>= 1,000` rows so an empty auto-created DB is never mistaken for the real local curated DB.
- **`seed_ci_market_db(db_path)`:** Uses canonical `MarketRepository(db_path)` schema + `PRAGMA journal_mode = DELETE;` and inserts minimal fixture records:
  - **`13` `agricultural_markets` rows:** `11` India (Nizamabad Turmeric Yard, Warangal Enumamula, Bhopal Karond, Zaheerabad, Tanduru, Vaghai, Babra/Babra APMC ambiguous twin pair, Dhari, Yeshwanthpur state-only admin link, Tinsukia Market), `1` US (Fresno Produce Market), `1` FR (Rungis International Market).
  - **`4` `market_observations` rows:** `3` Turmeric `Finger`/`Local` rows (`Nizamabad APMC` & `Nizamabad`, `INR/quintal`) + `1` Wheat `Dara`/`FAQ` row (`Bhopal`, `INR/quintal`).
  - **`3` `weather_daily_observations` rows:** NASA POWER gridded `T2M` / `PRECTOTCORR` rows anchored to Bhopal Karond (`is_direct_station_measurement = 0`).
  - **`1` `boundary_geometries` ADM0 polygon:** Minimal India bounding box (`[68, 6, 98, 38]`) so out-of-country coordinates (e.g., London) trigger `CONFLICT_HOLD`.
- **`.github/workflows/ci.yml` (`backend-ci`):** Seeds `${RUNNER_TEMP}/agropulse_ci_market.db` via `python -m tests.ci_market_fixture` and sets `MARKET_DB_PATH` in `$GITHUB_ENV` before running `python -m unittest discover -s tests -v`.

---

## 3. All 20 Previously Failing Tests Resolved (Zero Blanket Skips)

| Test Module | Previous CI Failure Cause | Resolution (Curated Assertions Preserved Locally) |
| :--- | :--- | :--- |
| `test_milestone3_data_accuracy.py` | Expected `>= 2327` IN / `14` US / `4` FR markets | Checks curated counts locally; checks exact fixture counts (`11` IN / `1` US / `1` FR, `fr_all == fr_coords`) in CI |
| `test_p12_reliability_cache_observability.py` | Hardcoded `agropulse_market.db` path & `12427` rows | Uses `get_market_db_path()`; checks `12427` locally, `>= 3` in CI |
| `test_p14_workspace_personalization.py` (×2) | Missing `Wheat Dara/FAQ` obs & `12427` count check | Fixture provides `Wheat Dara/FAQ`; uses `get_market_db_path()` (`12427` locally, `>= 3` in CI) |
| `test_p15_marketplace_prep.py` (×2) | Missing Nizamabad market & `12427` count check | Fixture provides Nizamabad; checks `12427` locally, `>= 3` in CI |
| `test_p16_geospatial_intel.py` (×2) | Missing `m4`/`m5`, ADM0 bbox & `2361/133/2228` counts | Fixture includes `m4`/`m5` + India ADM0 bbox; checks exact curated counts locally, `13/5/8` in CI |
| `test_p17_market_acquisition.py` (×2) | Expected exact `24` Bhuvan 1:1 matches / `25` post-merge | Checks `24/25` locally, exact fixture counts (`4/5`) in CI |
| `test_p18_expanded_coverage.py` | Expected exact `92`/`174`/`297` Cohort A/B counts | Preserves full Cohort A/B assertions locally; exercises full stage -> approve -> idempotency -> rollback flow in CI |
| `test_p19_identity_resolution.py` (×4) | Required `>= 4` Gujarat `AMBIGUOUS_TWIN` items & stale version post-rollback | Preserves full 6-outcome assertions locally; tests RBAC, duplicate link, wrong-candidate rejection (`Dhari`), optimistic-lock refetch, and rollback on CI fixture |
| `test_p41_admin_governance.py` | `groq_service.client` was `None` when `.env` absent | Added `patch.object(app_main.groq_service, "client", object())` in `setUp()` (zero real credentials required) |
| `test_p51_load_and_backup_w4.py` | Hardcoded `12427` row count on empty auto-created DB | Uses `get_market_db_path()`; verifies `12427` locally, `>= 3` row parity in CI |
| `test_stage27_grounded_assistant.py` (×3) | Missing Nizamabad Turmeric obs & Bhopal NASA POWER anchor | Fixture supplies exact Nizamabad obs & Bhopal NASA POWER gridded anchor; all 3 tests pass unchanged |

---

## 4. Local vs. Remote Verification

- **Clean Tracked-Only CI Snapshot (no `.env`, no curated DB):** `test_p17` `3/3`, `test_p19` `4/4`, `test_stage27` `16/16`, `test_p14` `2/2`, `test_p16` `3/3`, `test_p18` `1/1`, `test_milestone3` `3/3` — all green.
- **Local Curated-DB Regression (`task-2493`):** **`50` tests ran in `186.071s` → `49` passed, `0` failed, `1` skipped** (`test_optional_real_redis7_integration_if_configured`, already verified in GitHub Actions `redis7-integration`). Full `12,427` row backup/restore parity and all `P1.6`–`P1.9` historical exact counts verified intact.
- **GitHub Actions Remote (`53332912899` on `fbeb398`):** **ALL 3 / 3 jobs `completed / success`** (`Frontend Node 22`, `Backend Python 3.12`, `Redis 7 Multi-Worker`).

---

## 5. Protected Assets Integrity (`6 / 6` Exact Match)

- `backend/models/crop_price_v2.joblib`: `29799BD0AE5B9CECF431EFA7552B2E48EB96BD79F0002A7EDCBE23735060C82D` — **INTACT**
- `backend/models/metadata_v2.joblib`: `42760668E5E35055A1BECDB27234972011C56EC723CB0C107C601EACEE5059A1` — **INTACT**
- `backend/models/scaler_v2.joblib`: `E99A64F9E1B9E63376FCC1590BC2A2B4E6D211CD5CF320BCA7BECF2945E4B1BD` — **INTACT**
- `backend/data/agropulse_market.db`: `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6` — **INTACT**
- `backend/data/geo/bhuvan_mandis_2026_12.gpkg.zip`: `6ED5E7B458CB27685E91EC274801FAF6043C43A61D1EF496F5DCB44D8F7256A0` — **INTACT**
- `backend/.env`: `463214709B115BF6E311783CF19D4FA9333497BE9DA4763BE5A9BA9DB5109ED3` — **INTACT**
