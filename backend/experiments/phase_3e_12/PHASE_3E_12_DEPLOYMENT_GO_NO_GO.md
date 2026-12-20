# AgroPulse-AI — Phase 3E.12 Deployment Readiness Gate (Go / No-Go Evaluation)

**Phase:** 3E.12 — Forecast Service Performance & Production Deployment Gate  
**Baseline Commit:** `62397b9685f70c81810b6b81d686ec4395ad8b05`  
**Final Gate Decision:** **`READY_WITH_LIMITATIONS`**  
**Authorizes Public Deployment?:** **`NO`** (`DEPLOYMENT_EXECUTED = FALSE`, `PUBLIC_RELEASE_EXECUTED = FALSE`)

---

## 1. Explicit Operational Acceptance Thresholds vs. Measured Results

*Thresholds were defined strictly around production interactive UX, SQLite durability, and memory budgets without shifting targets post-measurement.*

| Criterion | A. Measured Result | B. Proposed Acceptance Threshold | C. Status |
| :--- | :--- | :--- | :---: |
| **Warm Coverage Endpoint `p95`** | `31.85 ms` (`N=40`), `118.34 ms` (`20` concurrent, 1w), `213.97 ms` (`20` concurrent, 2w) | `p95 <= 250 ms` | **PASS** |
| **Warm Series Endpoint `p95`** | `44.39 ms` (`limit=50`), `48.42 ms` (`limit=200`), `278.99 ms` (`20` concurrent, 1w) | `p95 <= 500 ms` | **PASS** |
| **Forecast Endpoint `p95` (`1`–`10` clients)** | `75.81 ms` (`1c`), `459.96 ms` (`5c`), `1,126.39 ms` (`10c`, 1w) | `p95 <= 1,500 ms` | **PASS** |
| **Forecast Endpoint `p95` (`20` concurrent)** | **`1,860.71 ms`** (1w) / **`3,191.06 ms`** (2w Win32) | `p95 <= 1,500 ms` | **FAIL / LIMITATION** |
| **Concurrent Request Failure Rate** | **`0.0%`** (`0` errors across `840` 1w + `200` 2w requests) | `< 0.5%` | **PASS** |
| **SQLite Concurrent R/W Lock Errors** | **`0`** errors across both `DELETE` (`90` reads/`10` writes) & `WAL` (`36` reads/`10` writes) | `0` unhandled errors | **PASS** |
| **Cross-Worker Cache Consistency Delay** | Immediate `40/40` updated (`0` stale misses via `.db-wal` fingerprint; `60.0s` worst-case TTL bound) | `<= 60.0 s` bounded window | **PASS** |
| **Restart Recovery Time** | `10.22 s` (1w cold), `8.06 s` (2w restart after shutdown) | `<= 30.0 s` | **PASS** |
| **Online Backup & Restore Integrity** | `WAL` `.backup()` `1,315 ms` (1w) / `3,829 ms` (2w); `integrity_check=['ok']`, `fk=[]`, `0` lost rows | `100%` `ok` + zero lost rows | **PASS** |
| **Frontend Initial Entry Bundle (`/` JS)** | **`9.75 kB`** (`3.69 kB` gzip); max lazy chunk **`390.96 kB`** (`113.71 kB` gzip) | Entry `< 250 kB`; max chunk `< 500 kB` | **PASS** |
| **Live Remote Cloud Host / Off-Host S3 Upload** | Not executed (no cloud infra provisioned in Phase 3E.12) | Live staging soak test | **NOT_TESTED (BLOCKED BY SCOPE)** |

---

## 2. Outstanding Limitations & Required Mitigations Prior to Live Release

1. **Uncached Compute-on-Read Forecast Tail Latency (`20` Concurrent Clients):** `GET /forecast/statistical/{market}/{crop}` runs past-only walk-forward backtests on every request (`1,860.71 ms` p95 at 20 concurrent clients, exceeding `1,500 ms` threshold). Recommended future improvement: fingerprint-keyed bounded caching or precomputed forecast read cache if traffic exceeds `10` concurrent forecast users.
2. **Production DB Journal Mode:** `backend/data/agropulse_market.db` currently uses `journal_mode=delete` (untouched per Phase 3E.12 rules). On actual host provisioning, execute `PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;` once on the host block-volume copy (proven **152x** faster writes and **2.1x** faster concurrent read p95).
3. **Worker Count Sizing:** Deploy **1 Uvicorn worker** (`--workers 1`) on `512 MB` RAM tiers (`~216–234 MB` RSS); enable `--workers 2` ONLY on **Linux `>= 1 GB` RAM** local block-volume hosts (`Win32` `--workers 2` showed higher contention on 20-client forecast requests and doubles RAM).
4. **Live Provider Verification Pending:** Clean-room/local checks cover code, CI, and isolated SQLite concurrency, but remote VPS TLS, DNS, systemd socket behavior, and off-host object-storage `.backup()` cron delivery remain **untested until staging deployment is explicitly authorized**.
5. **Runtime Model Boundary:** Legacy `/predict` continues to serve the synthetic baseline model (`synthetic_baseline`, `R² = 0.9582` on synthetic data — NOT real-world forecast accuracy); only `/forecast/statistical/*` serves real verified AGMARKNET history across the currently eligible series (`12` at `h=1,3`; `11` at `h=7`).

---

## 3. Protected Artifact & Integrity Verification

*(To be re-verified identically post-final edits before commit)*:
- `backend/data/agropulse_market.db`: `12,427` `market_observations`, `PRAGMA integrity_check=[('ok',)]`, unchanged SHA-256 `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6`.
- `backend/models/crop_price_v2.joblib`, `metadata_v2.joblib`, `scaler_v2.joblib`, `backend/.env`: SHA-256 unchanged.
- `FAOSTAT_LEGAL_APPROVAL = NOT_GRANTED`, `FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`.

---

## 4. Final Classification & Authoritative Status Block

**Readiness Verdict:** **`READY_WITH_LIMITATIONS`**

```text
REAL_MARKET_DATA_ONLY = TRUE
SYNTHETIC_PRICE_GENERATION = PROHIBITED
PRODUCTION_MODEL_RETRAINING = NOT_AUTHORIZED
FAOSTAT_LEGAL_APPROVAL = NOT_GRANTED
FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE
DEPLOYMENT_EXECUTED = FALSE
PUBLIC_RELEASE_EXECUTED = FALSE
```
