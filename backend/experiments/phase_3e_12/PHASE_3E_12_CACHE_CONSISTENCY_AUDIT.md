# AgroPulse-AI — Phase 3E.12 Cache Consistency & Two-Worker Rehearsal Audit

**Phase:** 3E.12 — Forecast Service Performance & Production Deployment Gate  
**Baseline Commit:** `62397b9685f70c81810b6b81d686ec4395ad8b05`

---

## 1. Existing Cache Implementation Audit (`StatisticalForecastService`)

- **Mechanism:** `cachetools.TTLCache(maxsize=128, ttl=60.0)` protected by `threading.RLock` (`_cache_lock`) + per-key single-flight lock table (`_inflight_locks`).
- **Fingerprint Keying:** Cache keys include `_get_db_fingerprint()` = `(str(resolved), db.st_mtime_ns, db.st_size, wal.st_mtime_ns, wal.st_size)`.
- **Verified Behaviors (`test_phase3e10_hardening_and_cache.py` & `phase_3e_12_measurements.json`):**
  - Cache hit / cache miss / TTL expiration (`ttl=0.25s`) verified.
  - Explicit `invalidate_cache()` clears entries cleanly.
  - Concurrent misses (`8` threads) coalesce via single-flight lock (`compute_calls == 1`).
  - Database/SQLite errors bypass cache storage, release `_inflight_locks`, and allow immediate recovery on subsequent valid calls.

---

## 2. Live Two-Worker Multi-Process Rehearsal (`uvicorn --workers 2`, Isolated WAL DB)

Executed in [run_phase_3e_12_audits.py](file:///C:/AgroPulseAI/AgroPulse-AI/backend/experiments/phase_3e_12/run_phase_3e_12_audits.py) against an isolated WAL-mode copy of `agropulse_market.db` (`3,120` initial verified linked observations):

| Rehearsal Step | Measured Output |
| :--- | :--- |
| Two-worker Uvicorn startup (`--workers 2`) | **`19,552.36 ms`** (`19.55 s`) until `/health` `200` |
| Warmup across both worker processes (`25` calls) | All responses verified `[3120]` |
| Concurrent `GET /forecast/statistical/coverage` (`20` clients, `100` reqs) | `100 / 100` HTTP `200` (`0%` fail), `p50=153.68 ms`, `p95=213.97 ms`, `124.07 rps` |
| Concurrent `GET /forecast/.../wheat` (`20` clients, `100` reqs) | `100 / 100` HTTP `200` (`0%` fail), `p50=1,490.24 ms`, **`p95=3,191.06 ms`**, `max=3,593.95 ms`, `11.54 rps` |
| Online `sqlite3.Connection.backup()` while `2` workers running | **`3,828.69 ms`** (`OK`, zero worker errors) |
| Post-write cache propagation (`3120 -> 3121` without restart/manual flush) | Immediate `40/40` responses observed **`[3121]`** (`post_write_all_seen_updated=true`, `wall=2,019.10 ms`) |
| DB `PRAGMA integrity_check` after shutdown | `[("ok",)]` |
| Restart recovery time (`--workers 2`) | **`8,055.19 ms`** (`8.06 s`), `/health` = `200`, `coverage` = **`3121`** |

---

## 3. Multi-Worker Consistency Analysis & Two-Worker Deployment Verdict

### 3.1 How Cross-Worker Detection Works (and Its Exact Boundary)
- Worker A and Worker B do **NOT** share memory or IPC invalidation signals; calling `invalidate_cache()` in Worker A does **not** clear Worker B's `TTLCache`.
- Instead, **both workers independently detect SQLite mutations automatically** because `_get_db_fingerprint()` stats **both** `.db` and `.db-wal` `(st_mtime_ns, st_size)` before every catalog lookup. Any SQLite write updates `.db` or `.db-wal` `mtime_ns`/`size`, generating a new cache key tuple immediately (proven `40/40` hits seeing `3121` immediately post-write in our 2-worker rehearsal).
- **Documented Edge-Case Consistency Bound:** On coarse-timestamp filesystems or if an in-place update ever preserves exact file byte size within the same timestamp quantum, worst-case cross-worker stale window is strictly bounded by **`60.0s`** (`cache_ttl_seconds`).

### 3.2 Two-Worker Verdict (`win32` & Initial Launch Sizing)
- **Correctness / Safety under Reads + WAL + Online Backups:** **VERIFIED SAFE** on single persistent local block storage (`0` errors, `integrity=['ok']`, immediate `.db-wal` invalidation).
- **Performance & Memory Caveat Observed:**
  1. Each worker loads its own `CropPriceModel` & `CropRegistry` (`~216–234 MB` RSS per worker -> **`~430–470+ MB` RSS for 2 workers** before OS headroom, exceeding `512 MB` starter PaaS limits).
  2. On Windows Uvicorn `--workers 2`, 20-client uncached `/forecast` `p95` worsened from **`1,860.71 ms` (`1` worker)** to **`3,191.06 ms` (`2` workers)** (`11.54 rps` vs `12.97 rps`) due to local Windows spawn/accept contention under CPU-bound Python requests.
- **Explicit Operational Recommendation:**
  - **Initial Pilot / `512 MB` RAM Tiers:** Run **`--workers 1`** until RAM is `>= 1 GB` and Linux production deployment target is provisioned.
  - **Production Linux Host (`>= 1–2 GB` RAM + Local Block Storage + `WAL`):** `--workers 2` may be enabled safely for multi-worker concurrency provided SQLite writes remain serialized through a single-writer lock/scheduled CLI job and memory headroom exceeds `1 GB`. **No horizontal multi-host SQLite scaling is supported.**
