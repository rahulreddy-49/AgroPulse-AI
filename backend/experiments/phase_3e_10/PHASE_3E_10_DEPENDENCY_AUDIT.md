# Phase 3E.10 — Dependency Security & Reproducibility Audit

**Date:** `2026-12-20`

---

## 1. Frontend npm Audit Remediation

| Stage | Critical | High | Moderate | Low | Total Advisories |
|---|---:|---:|---:|---:|---:|
| Pre-3E.10 Baseline | 2 | 12 | 3 | 2 | **19** |
| Group A (Runtime: `axios`, `react-router-dom`) | 2 | 7 | 3 | 2 | **14** |
| Group B (Semver toolchain & lockfile: `vite` -> `7.3.8`, `npm audit fix` without `--force`) | **0** | **0** | **0** | **0** | **0** |

- Audited packages: `328` total packages (`npm audit` exit `0`, `0` vulnerabilities).
- React (`19.2.0`), Vite (`7.3.8`), Tailwind (`4.2.0`), Recharts (`3.7.0`), and TypeScript (`7.0.2`) compatibility preserved without breaking major upgrades.

---

## 2. Backend Python Dependency Reproducibility

- **Runtime Verified:** Python `3.12.10` (`backend/venv`).
- **Consistency Check:** `.\venv\Scripts\python.exe -m pip check` -> `No broken requirements found.`
- **Direct Dependency Pins (`backend/requirements.txt`):**
  - `fastapi==0.136.1`, `uvicorn[standard]==0.46.0`, `pandas==3.0.2`, `numpy==2.4.4`, `scikit-learn==1.8.0`, `joblib==1.5.3`, `python-multipart==0.0.27`, `httpx==0.28.1`, `python-dotenv==1.2.2`, `pydantic==2.13.3`, `pydantic-settings==2.14.0`, `loguru==0.7.3`, `cachetools==7.1.1`, `groq==1.2.0`, `google-generativeai==0.8.6`
- **Full Transitive Lockfile (`backend/requirements-lock.txt`):** `60` lines generated via `pip freeze` from the verified Python `3.12.10` environment. Maintain by regenerating via `.\venv\Scripts\pip.exe freeze` only after approved dependency updates.
- **Reproducibility Caveat:** Clean temporary venv network install testing (`pip install -r requirements.txt` into `$env:TEMP\agropulse_clean_venv_3e10`) failed due to DNS/offline resolution failure on `files.pythonhosted.org` (`NameResolutionError` fetching `cffi-2.1.1`); offline/CI clean-room rebuild must use `requirements-lock.txt` in a networked or mirrored build environment.
