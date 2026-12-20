# AgroPulse-AI — Phase 3E.12 SQLite WAL & Concurrency Safety Audit

**Phase:** 3E.12 — Forecast Service Performance & Production Deployment Gate  
**Baseline Commit:** `62397b9685f70c81810b6b81d686ec4395ad8b05`  
**Production Database:** `backend/data/agropulse_market.db` (`174,952,448` bytes / `166.85 MiB`, `12,427` `market_observations`, unchanged SHA-256)

---

## 1. Inspected SQLite Configuration & Hardening Applied

### 1.1 Current Production Database Pragmas (Read-Only Inspection)
- `PRAGMA journal_mode`: **`delete`** *(Preserved intentionally untouched in Phase 3E.12 — altering the live file's journal mode would modify the protected database file hash.)*
- `PRAGMA synchronous`: `2` (`FULL`)
- `PRAGMA busy_timeout` (default new conn): `5000` (`5.0s`)
- `PRAGMA page_size`: `4096`
- `market_observations` Indexes: `sqlite_autoindex_market_observations_1`, `idx_obs_crop_date`, `idx_obs_geo_crop_date`, `idx_obs_market_id_crop`, `idx_obs_arrival_date`

### 1.2 Targeted Concurrency & Read-Only Safety Hardening Applied
1. **`StatisticalForecastService._open_readonly()` (`backend/services/statistical_forecast_service.py`):**
   - Updated to open `sqlite3.connect(f"file:{resolved.as_posix()}?mode=ro", uri=True, timeout=15.0)` and explicitly execute `PRAGMA busy_timeout = 15000;` + `PRAGMA query_only = ON;`.
   - Verified via unit tests (`test_readonly_forecast_connection_enforces_query_only_and_busy_timeout`) that forecast endpoints cannot execute mutating SQL and cleanly tolerate transient writer locks up to `15s`.
2. **`MarketRepository._connect()` (`backend/services/market_repository.py`):**
   - Added explicit `PRAGMA busy_timeout = 15000;` matching Python `timeout=15.0` and `PRAGMA foreign_keys = ON;`.

---

## 2. Isolated `DELETE` vs. `WAL` Concurrency, Backup & Lock Comparison

All write, lock, and backup stress tests ran against **isolated `TemporaryDirectory` copies** of `agropulse_market.db` (`12` concurrent reader threads calling `get_series_forecasts` + `1` writer thread executing `10` sequential verified `INSERT` transactions + concurrent online `sqlite3.Connection.backup()` + full restore verification).

| Metric / Verification | Isolated `DELETE` Mode (Current DB Default) | Isolated `WAL` Mode (`synchronous=NORMAL`, Recommended Target) |
| :--- | :---: | :---: |
| Actual `PRAGMA journal_mode` | `delete` | `wal` |
| Concurrent Forecast Reads Completed / Errors | `90 / 0` (`0` errors) | `36 / 0` (`0` errors) |
| Concurrent Read `p50` / `p95` / `Max` | `1,050.00 ms` / `1,734.45 ms` / `2,203.58 ms` | **`631.77 ms` / `818.94 ms` / `836.75 ms`** (`2.1x` faster p95) |
| Controlled Sequential Writes Completed / Errors | `10 / 0` (`0` errors) | `10 / 0` (`0` errors) |
| Controlled Write `p50` / `Max` | `619.85 ms` / `1,109.71 ms` | **`4.06 ms` / `95.19 ms`** (`152x` faster median write!) |
| Online `sqlite3.Connection.backup()` During Active R/W | `887.36 ms` (`OK`) | `1,315.03 ms` (`OK`) |
| Restore & Integrity Check Latency | `2,320.29 ms` | `1,953.45 ms` |
| Restored Backup `PRAGMA integrity_check` | `[("ok",)]` | `[("ok",)]` |
| Restored Backup `PRAGMA foreign_key_check` | `[]` | `[]` |
| Live DB Final Row Count (`expected = 12,437`) | `12,437` (`0` lost, `0` duplicates) | `12,437` (`0` lost, `0` duplicates) |
| Simulated `BEGIN EXCLUSIVE` w/ `busy_timeout=0` | `database is locked` (fail closed) | Deferred cleanly (`None` for RO snapshot in WAL!) |
| Simulated Lock Recovery w/ `busy_timeout=15000` | Recovered cleanly (`190.64 ms`, `12,437` rows) | Recovered cleanly (`2.42 ms`, `12,437` rows) |

---

## 3. Conclusions & Production DB Operational Guidance

1. **Both `DELETE` and `WAL` passed zero-error integrity, foreign-key, and backup checks** once `timeout=15.0` and `PRAGMA busy_timeout = 15000` are active on both readers and writers.
2. **Switch Isolated Staging/Production Copies to `WAL` (`synchronous=NORMAL`) Upon Deployment:** Keeping the production host SQLite file in `WAL` mode improves concurrent write median latency by **152x** (`619.85 ms -> 4.06 ms`) and cuts concurrent read tail latency in half (`1,734.45 ms -> 818.94 ms`) while preserving non-blocking snapshot reads during online `.backup()`.
3. **Hard Boundaries Preserved:** Local POSIX block volume only (never NFS/SMB), single writer process only, no raw file-copy (`cp`) backups without `.backup()`, and zero horizontal SQLite replication claims.
