# Phase 2 — P5.1: Real Redis 7 CI Gate Verification Report

**Task:** Close P5.1's outstanding real Redis 7 integration verification gate in GitHub Actions CI
**Date:** 2027-01-02
**Baseline HEAD Prior to Gate Changes:** `69283df5cf7f2dcb3a2aea2434ee011cc0ce4c75`
**Verified CI Commits:**
- `f7d897a07020a0ea659fa1afe2f273ef059fd58b` (`ci(infra): verify multi-worker rate limiting against Redis 7`) — initial workflow + expanded real-Redis test (failed Step 7 because `_create_temp_market_db` lacked `canonical_crop_id`)
- `edd2fabdd9c0a142c3e0e7605dbaf164b3fbf7ea` (`ci(infra): initialize canonical market schema in Redis 7 CI test`) — **`Redis 7 Multi-Worker Integration Verification` PASSED**

---

## 1. Workflow & Test Changes

| File | Summary of Change |
| :--- | :--- |
| `.github/workflows/ci.yml` | Added dedicated `redis7-integration` job (`Redis 7 Multi-Worker Integration Verification`) running on `ubuntu-latest` with a `redis:7-alpine` service container (`127.0.0.1:6379:6379`, health check `redis-cli ping \| grep -q PONG`), Python 3.12 isolated `.ci_venv`, ephemeral masked `CONFIG SET requirepass` auth setup + `NOAUTH` enforcement check, and explicit `REDIS_INTEGRATION_URL` invocation. Existing `backend-ci` and `frontend-ci` jobs were left untouched. |
| `backend/tests/test_p51_load_and_backup_w4.py` | Upgraded `test_optional_real_redis7_integration_if_configured` to fix invalid `RateLimiter.ping()`/`check()` calls (using real `RateLimiter.ping_store()` and `RedisSlidingWindowStore.check_and_consume()`), assert `redis_version` starts with `7.`, reject invalid passwords, spawn two independent OS `uvicorn` processes backed by real Redis 7 + canonical `MarketRepository` temp DB (no dependency on gitignored `agropulse_market.db`), verify cross-worker `200, 200, 200 -> 429` + `Retry-After`, verify fail-closed `HTTP 503` + `Retry-After: 5`, and verify degraded memory fallback (`X-RateLimit-Mode: degraded-memory-fallback`, `fallback_active=True`, `shared=False`, `backend="memory_fallback"`) + recovery via `/health/ready` clearing `fallback_active=False` against real Redis 7. |

### Redis Image, Auth & Secret Hygiene
- **Service Image:** `redis:7-alpine` (GitHub Actions `services.redis`).
- **Authentication:** Fresh 128-bit random password generated per CI run via `secrets.token_hex(16)`, masked with `::add-mask::` before applying `CONFIG SET requirepass`, followed by masked `REDIS_INTEGRATION_URL` written to `$GITHUB_ENV`. Zero hardcoded secrets committed to repository or workflow YAML.
- **Health Check:** `--health-cmd "redis-cli ping | grep -q PONG" --health-interval 5s --health-timeout 3s --health-retries 10` gates startup before auth configuration runs.
- **Unauthenticated Enforcement:** Step 6 explicitly sends an unauthenticated `PING` after `CONFIG SET requirepass` and asserts `NOAUTH` is returned, followed by authenticated `AUTH` + `PING -> +PONG`.

---

## 2. Actual GitHub Actions CI Evidence

- **Workflow Run URL:** `https://github.com/rahulreddy-49/AgroPulse-AI/actions/runs/53321142349`
- **Commit SHA:** `edd2fabdd9c0a142c3e0e7605dbaf164b3fbf7ea`
- **Job Name / ID:** `Redis 7 Multi-Worker Integration Verification` (`165129986326`)
- **Duration:** `2027-01-02T15:58:47Z` → `2027-01-02T15:59:42Z` (`55s`)
- **Conclusion:** **`success`**

| Step # | GitHub Actions Step | Status / Conclusion |
| :- | :--- | :--- |
| 1 | Set up job | `completed / success` |
| 2 | Initialize containers (`redis:7-alpine` + health check) | `completed / success` |
| 3 | Checkout repository | `completed / success` |
| 4 | Set up Python 3.12 | `completed / success` |
| 5 | Create isolated virtualenv and install pinned dependencies | `completed / success` |
| 6 | Configure ephemeral Redis 7 auth and verify NOAUTH enforcement | `completed / success` |
| 7 | Run real Redis 7 multi-worker integration test suite | `completed / success` |
| 12 | Post Set up Python 3.12 | `completed / success` |
| 13 | Post Checkout repository | `completed / success` |
| 14 | Stop containers | `completed / success` |
| 15 | Complete job | `completed / success` |

### Verified Real-Redis 7 Test Scenarios (Executed in Step 7)
1. **Server Identity & Auth:** Verified `INFO server` reports `redis_version:7.x`, `AUTH` succeeds with valid password, `NOAUTH` enforced pre-auth, and wrong password fails `ping_store()` cleanly (`False`).
2. **Direct Store Atomic Sliding Window:** Verified `RedisSlidingWindowStore.check_and_consume()` enforces `allow, allow, deny` with `store_backend == "redis"`.
3. **Two Independent OS Uvicorn Workers Sharing Real Redis 7:** Verified `/health` reports `backend: "redis"`, `shared: true`, `fallback_active: false`, and interleaved `POST /predict` calls across Worker 1 and Worker 2 enforce shared sliding window `[200, 200, 200, 429]` with `X-RateLimit-Remaining: ["2", "1", "0"]` and `Retry-After` on HTTP 429.
4. **Fail-Closed Outage:** Verified unreachable Redis port with `fail_closed=True` returns `HTTP 503` with `Retry-After: 5`.
5. **Degraded Memory Fallback & Recovery:** Verified `_FaultInjectableRedisProxy` wrapping real `RedisSlidingWindowStore` degrades cleanly under simulated outage (`[200, 200, 429]`, `X-RateLimit-Mode: degraded-memory-fallback`, `fallback_active: true`, `shared: false`, `backend: "memory_fallback"`), and `/health/ready` after outage recovery pings real Redis 7 and restores `fallback_active: false`, `shared: true`, `backend: "redis"`.

### Initial Attempt (`f7d897a`) & Root-Cause Fix (`edd2fab`)
- Run `53314404179` (`job 165108569561`) passed Steps 1–6 (container initialization, Python setup, ephemeral auth & `NOAUTH`) and failed Step 7 (`exit code 1`).
- Note: GitHub requires sign-in to read raw Actions logs (`HTTP 403` via REST API, login gate in web UI). Reproduced locally in 15.5s: `_create_temp_market_db` omitted `canonical_crop_id`, causing `MarketRepository.init_schema()` to raise `sqlite3.OperationalError: no such column: canonical_crop_id` on worker boot.
- Replaced `_create_temp_market_db` with canonical `MarketRepository(db_path=temp_market_db_path)` in `edd2fab`, passing Step 7 cleanly on real `redis:7-alpine` in run `53321142349`.

---

## 3. Local vs. Remote Verification Distinction

| Environment | Exact Result | Notes |
| :--- | :--- | :--- |
| **Local Windows Host (No Docker Engine)** | `test_p51_multiworker_security_w3` + `test_p51_load_and_backup_w4` (`task-2164`): **`5` passed, `0` failed, `1` skipped**; `test_optional_real_redis7_integration_if_configured` against local `_MiniRedis7Stub` (`task-2216`): **`1` passed (`23.834s`)** | Docker Desktop daemon (`dockerDesktopLinuxEngine`) remained offline locally; real Redis 7 was **NOT** run locally. |
| **GitHub Actions `ubuntu-latest` (`run 53321142349`)** | **`Redis 7 Multi-Worker Integration Verification`: `completed / success` (`55s`)** | Executed directly against real **`redis:7-alpine`** service container. |

---

## 4. Pre-Existing Out-of-Scope CI Findings (Untouched)

Per strict scope boundaries, existing `backend-ci` and `frontend-ci` jobs were **not modified**:
- `Frontend Node 22 Verification` (`165129985973` on `edd2fab`, also failing earlier on `69283df` / `5a8b2d5` / `a2ea0be`): Steps 1–8 passed (`npm ci`, `npm audit`, unit tests, `tsc`, `vite build`), **Step 9 (`Verify no localhost fallback or secret references in dist`) failed** (pre-existing).
- `Backend Python 3.12 Verification` (`165129986331` on `edd2fab`): still `in_progress` at `16:00Z` when polled (previously failed at `Run full backend unittest suite` on `69283df` — likely because `backend/data/agropulse_market.db` is gitignored on CI runners, unconfirmed due to GitHub log sign-in requirement).

---

## 5. Remaining Limitations & Protected Assets

- **Live Redis 7 Multi-Worker CI Gate:** **CLOSED (`success` on real `redis:7-alpine` in `53321142349`).**
- **Overall P5.1 / `P4.1-DEF-01` Status:** Deferral register was intentionally **not** modified in this task. External production items remain pending outside local CI scope: global APM/metrics aggregation across workers, managed cloud Redis TLS (`rediss://`) credentials & failover testing, external backup timer scheduling, and resolving the pre-existing `frontend-ci` / `backend-ci` runner issues.
- **Note on Docker Healthcheck & `CONFIG SET requirepass`:** In `services.redis`, `--health-cmd "redis-cli ping | grep -q PONG"` gates container startup before Step 6 enables `requirepass` at runtime (since GitHub Actions `services:` does not expose a container `command:` override).
- **Protected Assets:** All `6 / 6` baseline SHA-256 checksums (`crop_price_v2.joblib`, `metadata_v2.joblib`, `scaler_v2.joblib`, `agropulse_market.db`, `bhuvan_mandis_2026_12.gpkg.zip`, `backend/.env`) verified intact.
