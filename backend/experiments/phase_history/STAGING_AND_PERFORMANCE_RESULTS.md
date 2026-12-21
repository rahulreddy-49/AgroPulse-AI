# AgroPulse-AI — Hardening, CI/CD, Performance & Staging Validation Summary (Phases 3E.9 – 3E.13)

Consolidates Markdown reports from `phase_3e_9`, `phase_3e_10`, `phase_3e_11`, `phase_3e_12`, and `phase_3e_13`. Machine-readable measurements & Python runners remain in `phase_3e_9/`, `phase_3e_10/`, `phase_3e_12/`, and `phase_3e_13/`.

## 1. Optimization & Hardening Gains
- **Bounded Catalog Cache (`Phase 3E.10`):** `/forecast/statistical/coverage` p95 improved **84.3x** (`462.63 ms -> 5.49 ms`); `/forecast/statistical/series?limit=200` improved **27.2x** (`415.54 ms -> 15.25 ms`); `10`-client mixed load p95 dropped `12,071.06 ms -> 697.09 ms`.
- **Frontend Bundle Optimization (`Phase 3E.12`):** Route lazy-loading (`Dashboard`, `GlobalExplorerPage`, `StatisticalForecastPage`), dashboard component lazy-loading, and Vite `manualChunks` reduced landing entry JS **`99.2%`** (`1,225.64 kB -> 9.75 kB`, `3.69 kB` gzip) and max single chunk **`68.1%`** (`390.96 kB`, `vendor-charts`, `113.71 kB` gzip) with zero `>500 kB` chunk warnings.
- **Security & Readiness (`Phases 3E.10–3E.13`):** Fixed `0` npm vulnerabilities (`19 -> 0`), fail-closed `VITE_API_URL`, `ENV=staging|production` parity (`ALLOWED_ORIGINS`, `ADMIN_API_KEY`, `SECRET_KEY`, `MARKET_DB_PATH`, hidden `/docs`), `MODEL_STORAGE_PATH` loading, read-only SQLite `query_only=ON` & `busy_timeout=15000`, and `/health` + `/health/ready` separation.

## 2. Isolated Concurrency & Staging Benchmarks (`phase_3e_12_measurements.json`, `phase_3e_13_measurements.json`)
- **SQLite `DELETE` vs. `WAL` (`Phase 3E.12` isolated copies):** `WAL` (`synchronous=NORMAL`) passed `36` concurrent reads & `10` writes with `0` errors (`write_p50` `4.06 ms` vs `619.85 ms` in `DELETE`; `read_p95` `818.94 ms` vs `1,734.45 ms`) and online `.backup()` restore (`integrity=[('ok',)]`, `fk=[]`). Two-worker rehearsal propagated `3120 -> 3121` across workers immediately via `.db`/`.db-wal` fingerprint, though **single-worker (`--workers 1`, `227.87 MB` RSS)** is mandated for pilot stability.
- **Isolated `ENV=staging` Single-Worker WAL Run (`Phase 3E.13`):** Cold startup `3.72 s`, warm `coverage p95 = 12.54 ms`, warm `series p95 = 32.41 ms`, `10`-client forecast `p95 = 595.33 ms` (`<= 1,500 ms` target), `185/185` HTTP `200`, `0` lock errors, online `.backup()` under readers `912.97 ms`, restore verification `2.51 s`, restart recovery `3.73 s`.
- **Gate Verdict:** **`READY_FOR_AUTHORIZED_STAGING`** (`DEPLOYMENT_EXECUTED = FALSE`, `ZERO_COST_HOSTING_REQUIRED = TRUE`).
