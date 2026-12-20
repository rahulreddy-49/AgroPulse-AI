# AgroPulse-AI — Phase 3E.12 Forecast Service Performance Benchmark

**Phase:** 3E.12 — Forecast Service Performance & Production Deployment Gate  
**Baseline Commit:** `62397b9685f70c81810b6b81d686ec4395ad8b05`  
**Environment:** `Python 3.12.10`, `win32`, `12` logical CPUs, local Uvicorn single-worker (`--workers 1`) over loopback HTTP (`127.0.0.1`) against production `backend/data/agropulse_market.db` read-only (`174,952,448` bytes, `12,427` `market_observations`, `3,120` verified linked observations across `153` series: `12` eligible at `h=1,3` and `11` eligible at `h=7`).  
**Machine-Readable Results:** [phase_3e_12_measurements.json](file:///C:/AgroPulseAI/AgroPulse-AI/backend/experiments/phase_3e_12/phase_3e_12_measurements.json)  
**Reproducible Runner:** [run_phase_3e_12_audits.py](file:///C:/AgroPulseAI/AgroPulse-AI/backend/experiments/phase_3e_12/run_phase_3e_12_audits.py)

> **Scope Caveat:** Local loopback benchmarks measure FastAPI + SQLite + pure-Python walk-forward execution without public WAN TLS/network latency. They do NOT represent external multi-region internet traffic, and no production rows were created or modified.

---

## 1. Cold-Start & First-Request Latency

| Metric / Endpoint | HTTP Status | Measured Latency (ms) | Notes |
| :--- | :---: | :---: | :--- |
| Uvicorn Cold Start to `/health` (`database_ready=true`) | `200` | **`10,217.92`** (`10.22 s`) | Includes FastAPI lifespan, `.joblib` loading, SQLite probe |
| Cold First `GET /forecast/statistical/coverage` | `200` | **`153.80`** | Populates both `("coverage", fp)` and inner `("series", fp, ...)` cache keys |
| First `GET /forecast/statistical/series?limit=50` (post-coverage) | `200` | **`6.27`** | Cache hit served directly from coverage inner pre-warmed key |
| First `GET /forecast/statistical/{market}/{crop}?variety=Dara&grade=FAQ` | `200` | **`36.76`** | Compute-on-read (`376` obs walk-forward validation) |

---

## 2. Cache-Miss vs. Warm-Hit Latency Distribution (`N=10` misses / `N=40` warm repeated)

| Workload | Requests | OK / Fail | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Throughput (req/s) | HTTP Statuses |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `series` distinct uncached filter keys (cache miss) | `10` | `10 / 0` | `30.46` | `80.70` | `92.64` | `95.62` | `28.62` | `200: 10` |
| `coverage` warm repeated (`TTLCache` hit) | `40` | `40 / 0` | `28.59` | `31.85` | `32.07` | `32.08` | `44.75` | `200: 40` |
| `series?limit=50` warm repeated (`TTLCache` hit) | `40` | `40 / 0` | `27.18` | `44.39` | `45.92` | `46.14` | `33.40` | `200: 40` |
| `series?limit=200` warm repeated (`TTLCache` hit) | `40` | `40 / 0` | `31.26` | `48.42` | `140.40` | `198.61` | `26.96` | `200: 40` |
| `forecast` (`Banthara APMC / wheat / Dara / FAQ`, uncached compute-on-read) | `40` | `40 / 0` | `42.53` | `70.63` | `81.08` | `82.57` | `22.62` | `200: 40` |

---

## 3. Concurrent Load Measurements (`1`, `5`, `10`, `20` Concurrent Clients)

### 3.1 `GET /forecast/statistical/coverage`
| Concurrency | Requests | OK / Fail | Error % | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Throughput (req/s) | HTTP Statuses |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `1` client | `30` | `30 / 0` | `0.0%` | `18.97` | `32.46` | `33.16` | `33.19` | `57.00` | `200: 30` |
| `5` clients | `50` | `50 / 0` | `0.0%` | `22.67` | `34.19` | `36.37` | `36.71` | `191.33` | `200: 50` |
| `10` clients | `80` | `80 / 0` | `0.0%` | `41.72` | `65.50` | `75.36` | `76.66` | `221.52` | `200: 80` |
| `20` clients | `100` | `100 / 0` | `0.0%` | `60.62` | `118.34` | `126.26` | `129.50` | `282.64` | `200: 100` |

### 3.2 `GET /forecast/statistical/series?limit=50`
| Concurrency | Requests | OK / Fail | Error % | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Throughput (req/s) | HTTP Statuses |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `1` client | `30` | `30 / 0` | `0.0%` | `29.31` | `38.51` | `43.26` | `44.83` | `37.65` | `200: 30` |
| `5` clients | `50` | `50 / 0` | `0.0%` | `32.87` | `55.76` | `60.89` | `64.10` | `131.45` | `200: 50` |
| `10` clients | `80` | `80 / 0` | `0.0%` | `92.18` | `135.28` | `140.10` | `145.84` | `99.47` | `200: 80` |
| `20` clients | `100` | `100 / 0` | `0.0%` | `219.91` | `278.99` | `333.77` | `336.79` | `84.73` | `200: 100` |

### 3.3 `GET /forecast/statistical/IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc/wheat?variety=Dara&grade=FAQ`
| Concurrency | Requests | OK / Fail | Error % | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Throughput (req/s) | HTTP Statuses |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `1` client | `30` | `30 / 0` | `0.0%` | `55.07` | `75.81` | `80.16` | `81.06` | `18.27` | `200: 30` |
| `5` clients | `50` | `50 / 0` | `0.0%` | `363.18` | `459.96` | `469.39` | `477.49` | `13.49` | `200: 50` |
| `10` clients | `80` | `80 / 0` | `0.0%` | `830.64` | `1,126.39` | `1,156.43` | `1,180.09` | `11.93` | `200: 80` |
| `20` clients | `100` | `100 / 0` | `0.0%` | `1,575.34` | **`1,860.71`** | `1,973.75` | `2,033.34` | `12.97` | `200: 100` |

---

## 4. Key Performance Findings

1. **Zero Failures Under Concurrency:** Across all `840` benchmarked HTTP requests (`0%` failure rate), every endpoint returned HTTP `200` with zero SQLite lock errors or worker crashes.
2. **Catalog Scaling (`coverage` / `series`):** `TTLCache` + `copy.deepcopy` keeps `coverage` (`282.64 rps`, `p95=118.34 ms` at `20` concurrent clients) and `series` (`84.73 rps`, `p95=278.99 ms` at `20` concurrent clients) well within interactive latency bounds.
3. **Forecast CPU Bottleneck at High Concurrency:** Because `GET /forecast/statistical/{market_id}/{crop_id}` executes causal past-only walk-forward validation on every call (`376` points across `h=1, 3, 7`), single-process Python GIL/worker serialization plateaus around **`12–13 rps`**, pushing `20`-concurrent-client `p95` to **`1,860.71 ms`** (`> 1,000 ms`). Caching per-series forecast outputs keyed by DB fingerprint (future optional enhancement) or horizontal workers on Linux (with `>= 1 GB` RAM) directly lowers concurrent forecast tail latency.
