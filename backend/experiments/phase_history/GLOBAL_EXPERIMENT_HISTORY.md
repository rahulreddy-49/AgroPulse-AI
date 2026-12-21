# AgroPulse-AI — Global Experiment & Phase Audit Index

This summary consolidates narrative reports from Phases 1–3E.13 alongside `frontend/experiments/phase_3e_7` & `phase_3e_8`, while machine-readable JSON outputs and scripts remain in `backend/experiments/phase_3e_{3,4,5,6,9,10,12,13}/` and `backend/experiments/compliance/`.

| Phase Group | Scope Consolidated | Canonical Code / Evidence Preserved | Key Outcome |
| :--- | :--- | :--- | :--- |
| **Phases 1 – 2D** | Initial codebase audit, `.env`/`.pyc` cleanup, CORS & upload auth | `backend/tests/test_cors_and_metadata.py`, `test_upload_security.py` | Removed secrets/`.pyc` from tracking; secured `/upload` & CORS |
| **Phases 3A – 3B.4** | ML provenance, data transparency, AGMARKNET vs CEDA audit | `backend/schemas/prediction.py`, `test_data_provenance.py`, `test_market_pipeline.py` | Classified synthetic vs live/historical outputs; ingested 50 initial AGMARKNET rows; excluded CEDA |
| **Phases 3C.1 – 3C.12** | Determinism, quality remediation, `198` crops, `252` countries, `243,716` admin units, `5,714` polygons, `/explorer` UI | `backend/services/{crop_registry,global_geo_registry,geo_import_service}.py`, `backend/data/geo/` | Linked `2,361` markets (`133` with coords); built interactive `/explorer` |
| **Phases 3D.1 – 3D.5** | EC Cereals, World Bank, NASA POWER adapters & FAOSTAT compliance gates | `backend/services/external_adapters/`, `backend/experiments/compliance/`, `test_external_ingestion_3d*.py` | Stored `5,105` benchmark & `10,285` weather rows; locked FAOSTAT at `BLOCKED_PENDING_CLEARANCE` |
| **Phases 3E.1 – 3E.8** | Market densification (`12,427` rows), walk-forward benchmarks, residual weather ablations, `/forecasts` API + UI + pagination QA | `backend/experiments/phase_3e_{3,4,5,6}/`, `cli_run_benchmark_3e*.py`, `test_phase3e*.py` | Delivered causal `h=1,3,7` baselines & complete-history chart QA |
| **Phases 3E.9 – 3E.13** | `TTLCache`, production fail-closed config, bundle split, CI/CD, isolated WAL staging gate | `backend/experiments/phase_3e_{9,10,12,13}/`, `deploy/`, `.github/workflows/ci.yml` | `84.3x` catalog p95 gain, `99.2%` entry bundle reduction, `READY_FOR_AUTHORIZED_STAGING` |

See also: [docs/PROJECT_HISTORY.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/PROJECT_HISTORY.md) and [docs/PROJECT_REPORT.md](file:///c:/AgroPulseAI/AgroPulse-AI/docs/PROJECT_REPORT.md).
