# AgroPulse-AI — Phase 3E.11 CI/CD & Clean-Room Verification Report

**Phase:** 3E.11 — Deployment Architecture Evaluation & CI/CD Readiness  
**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Starting Baseline HEAD:** `09832586799571018196538ab50b99cdfc1db72b` (`main`)  
**Mode:** Preparation & Verification ONLY (`DEPLOYMENT_EXECUTED = FALSE`, `PUBLIC_RELEASE_EXECUTED = FALSE`)

---

## 1. Executive Summary

Both clean-room reproducibility checks passed end-to-end without relying on pre-populated developer virtual environments or `node_modules` / `dist` directories:

1. **Clean-Room Python Environment (`agropulse_clean_py_3e11`):** Fresh `Python 3.12.10` venv installed all `60` locked packages from `backend/requirements-lock.txt` using local cached wheels (`pip check` exit `0`), executed all **`99/99` backend unit tests** in `110.570s` (exit `0`), and passed the FastAPI lifespan + `/health` smoke check (`200 OK`).
2. **Clean-Room Frontend Build (`agropulse_clean_fe_3e11`):** Fresh copy of `frontend/` source + `package.json` + `package-lock.json` ran `npm ci` (`327` packages added in `77.09s`, exit `0`), `npm audit --json` (`0` vulnerabilities across all severities), `node --test tests/*.test.mjs` (`17/17` passed in `1672.38ms`, exit `0`), `npx tsc -p tsconfig.json --noEmit --pretty false` (exit `0`), and `VITE_API_URL=https://api.example.invalid npm run build` (`46.95s`, exit `0`) with zero `localhost` references or secrets in `dist/`.
3. **GitHub Actions CI Workflow (`.github/workflows/ci.yml`):** Added a least-privilege (`permissions: contents: read`), dual-job CI workflow (`backend-ci` + `frontend-ci`) running on `push` and `pull_request` to `main`.

---

## 2. Clean-Room Python Lockfile & Dependency Verification

### 2.1 Execution Evidence (`task-4897`)
- **Base Interpreter:** `C:\Program Files\Python312\python.exe` (`Python 3.12.10`, `pip 25.0.1`)
- **Isolated Environment:** Fresh temporary venv `agropulse_clean_py_3e11` (deleted cleanly after verification)
- **Install Command:** `pip install -r C:\AgroPulseAI\AgroPulse-AI\backend\requirements-lock.txt`
- **Package Consistency (`pip check`):** `0` broken dependencies (`exit 0`)
- **Unit Test Suite:** `python -m unittest discover -s tests -v` -> **`Ran 99 tests in 110.570s — OK`** (`CLEAN_PY_UNITTEST_EXIT=0`)
- **App Startup Smoke Check:** `TestClient(main.create_app())` `GET /health` -> **`200`** (`{'status': 'healthy', 'model_loaded': True, 'model_version': '2.0.0', 'training_source': 'synthetic_baseline', 'r2_score': 0.9582}`)

### 2.2 Cross-Platform Portability Finding (`win32_setctime==1.2.0`)
- Inspection of `backend/requirements-lock.txt` (line 61) shows `win32_setctime==1.2.0`, a Windows-only transitive dependency of `loguru`.
- On Windows Python `3.12.10`, `requirements-lock.txt` installs all 60 packages cleanly.
- On Linux runners (`ubuntu-latest`), installing `requirements-lock.txt` verbatim without `; sys_platform == "win32"` fails because `win32_setctime` is Windows-specific.
- **Resolution without silently altering lockfiles:** `.github/workflows/ci.yml` (`backend-ci` on `ubuntu-latest`) installs the cross-platform pinned `backend/requirements.txt` (15 core pinned packages) and runs `pip check`, full `unittest`, and `/health` startup verification, while leaving `backend/requirements-lock.txt` untouched for exact Windows reproducibility. If cross-platform lockfiles are desired later, regenerating with `pip-compile` / `uv` or adding `; sys_platform == "win32"` to `win32_setctime==1.2.0` is straightforward.

---

## 3. Clean-Room Frontend Reproducibility Verification

### 3.1 Execution Evidence (`task-4898`)
- **Runtime Toolchain:** `Node v24.18.0`, `npm 11.16.0` (GitHub CI targets Node `22`)
- **Source Isolation:** Fresh temporary directory `agropulse_clean_fe_3e11` excluding developer `node_modules` and `dist` (deleted cleanly after verification)
- **Deterministic Install:** `npm ci` -> `added 327 packages, audited 328 packages` (`NPM_CI_EXIT=0`, `DURATION_SEC=77.09`)
- **Vulnerability Audit:** `npm audit --json` -> `{'info': 0, 'low': 0, 'moderate': 0, 'high': 0, 'critical': 0, 'total': 0}`
- **Node Unit Tests:** `node --test tests/*.test.mjs` -> **`17/17 passed`**, `0` failed, `0` skipped (`1672.38ms`, `CLEAN_FE_TEST_EXIT=0`)
- **TypeScript Typecheck:** `npx tsc -p tsconfig.json --noEmit --pretty false` -> **`CLEAN_FE_TSC_EXIT=0`**
- **Production Bundle:** `VITE_API_URL=https://api.example.invalid npm run build` -> **`CLEAN_FE_BUILD_EXIT=0`**, `BUILD_SEC=46.95` (`vite v7.3.8`, `built in 42.33s`; largest chunk `index-B-2EraUR.js`: `1,225.64 kB` raw / `380.78 kB` gzip)
- **Bundle Hygiene Verification:**
  - `CLEAN_DIST_LOCALHOST=[]` (zero residual `localhost:8000` fallbacks when `VITE_API_URL` is set)
  - `CLEAN_DIST_SECRETS=[]` (no `.env` secrets or API tokens bundled)

---

## 4. GitHub Actions CI Pipeline (`.github/workflows/ci.yml`)

### 4.1 Design & Least-Privilege Security
- **File Path:** `.github/workflows/ci.yml`
- **Triggers:** `push` and `pull_request` on branch `main`
- **Permissions:** Explicit read-only `permissions: contents: read` (no write permissions, no release/deploy credentials, no auto-deploy tokens)
- **Job 1 — `backend-ci` (`ubuntu-latest`, Python `3.12`):**
  1. `actions/checkout@v4` & `actions/setup-python@v5` (`python-version: '3.12'`)
  2. Creates `.ci_venv`, installs `backend/requirements.txt`, verifies `pip check`
  3. Executes `python -m unittest discover -s tests -v`
  4. Executes isolated FastAPI lifespan `/health` smoke check using `TestClient(main.create_app())`
- **Job 2 — `frontend-ci` (`ubuntu-latest`, Node `22`):**
  1. `actions/checkout@v4` & `actions/setup-node@v4` (`node-version: '22'`, `cache: 'npm'`, `cache-dependency-path: 'frontend/package-lock.json'`)
  2. Runs `npm ci`
  3. Runs `npm audit --audit-level=moderate`
  4. Runs `node --test tests/*.test.mjs`
  5. Runs `npx tsc -p tsconfig.json --noEmit --pretty false`
  6. Builds production assets with `VITE_API_URL=https://api.ci-verification.invalid npm run build`
  7. Scans `dist/` to confirm zero `localhost:8000` URLs or embedded secrets
- **Workflow Syntax Validation:** Parsed cleanly in CI validation (`CI_YML_CHECK=OK` in `task-4927`).

### 4.2 Local Container Note
- Docker CLI `29.6.2` is installed locally, but external PyPI/Docker Hub pulls were not run to construct an offline container image cleanly, so no speculative untested `Dockerfile` was committed. Production templates in `deploy/` support systemd/uvicorn + Nginx or PaaS runtime directly.

---

## 5. Governance & Preparation Boundaries

- `REAL_MARKET_DATA_ONLY = TRUE`
- `SYNTHETIC_PRICE_GENERATION = PROHIBITED`
- `RANDOM_TRAIN_TEST_SPLIT = PROHIBITED`
- `TEMPORAL_LEAKAGE = PROHIBITED`
- `PRODUCTION_MODEL_RETRAINING = NOT_AUTHORIZED`
- `FAOSTAT_LEGAL_APPROVAL = NOT_GRANTED`
- `FAOSTAT_INGESTION_STATUS = BLOCKED_PENDING_CLEARANCE`
- `DEPLOYMENT_EXECUTED = FALSE`
- `PUBLIC_RELEASE_EXECUTED = FALSE`
