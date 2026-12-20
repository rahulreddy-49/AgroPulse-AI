# Phase 3E.11 — Operational Monitoring & Readiness Checklist

**Status:** Pre-Deployment Operational Readiness Checklist (`DEPLOYMENT_EXECUTED = FALSE`, `PUBLIC_RELEASE_EXECUTED = FALSE`)

---

## 1. Minimal Operational Monitoring & Alerting Plan (Zero Paid SaaS Required)

| Signal | Existing Application Capability | Infrastructure / Operator Addition Needed | Alert Threshold |
|---|---|---|---|
| **Backend Liveness & Model Readiness** | `GET /health` (`status=healthy`, `model_loaded=true`) | External uptime probe / host health check every `30s` | `>= 3` consecutive non-`200` or `model_loaded != true` |
| **Request Latency** | `X-Process-Time` HTTP response header on every route | Reverse proxy / Nginx structured access logs + log parser | Sustained p95 `> 1,500 ms` across 5 minutes |
| **Catalog Cache Behavior** | `StatisticalForecastService.get_cache_stats()` (hits, misses, invalidations, entries) | Optional internal diagnostic log / cron check | Hit ratio collapse (`< 20%`) without DB writes |
| **API 5xx Error Rate** | FastAPI + Loguru structured error logs | Access log `status>=500` counter / systemd journald watch | `>= 2%` `5xx` responses over 5 minutes |
| **Database Availability & Integrity** | `503` fail-closed on missing DB; `?mode=ro` read safety | Weekly scheduled read-only `PRAGMA integrity_check` + `deploy/backup-sqlite.sh.template` exit alerts | Non-zero exit on backup or integrity check |
| **Memory & Disk Capacity** | Baseline RSS `216.25 MB` (peak `234.04 MB`); DB `166.85 MB` | OS `df -h` / `/proc/meminfo` monitor or host volume alerts | Persistent volume usage `>= 80%` or RAM `>= 85%` |
| **Dependency Vulnerabilities** | `npm audit` (`0` advisories), `pip check` | Scheduled weekly GitHub Actions CI run + Dependabot | Any `high`/`critical` runtime advisory |

---

## 2. Deployment Readiness Gate Checklist

- [x] GitHub Actions CI pipeline created ([`.github/workflows/ci.yml`](../../../.github/workflows/ci.yml)) with separate Backend (`Python 3.12`) & Frontend (`Node 22`) jobs, least-privilege permissions, and zero deploy/secret steps
- [x] Clean-room frontend `npm ci`, `0` audit advisories, `17/17` tests, TypeScript check, and zero-localhost Vite build verified (`task-4898`)
- [x] Clean-room Python 3.12 `requirements-lock.txt` installation & test suite verified (pending final `task-4897` summary verification)
- [x] Platform-neutral templates created in `deploy/` (`backend.env.template`, `frontend.env.template`, `nginx-spa.conf.template`, `backup-sqlite.sh.template`) with placeholders only
- [x] SQLite `.backup()`, restore integrity, and Git rollback references verified
- [ ] Hosting provider formally selected (`Option A` Persistent-Disk PaaS `>= 1 GB RAM` vs `Option B` Cloud VPS + Block Volume)
- [ ] Persistent block volume provisioned and seeded with verified `agropulse_market.db` + `.joblib` artifacts
- [ ] Off-host backup replication bucket configured and initial restore drill signed off on target host
- [ ] Production secrets populated in target host secret store (`ENV=production`, explicit HTTPS `ALLOWED_ORIGINS`, `ADMIN_API_KEY`, `SECRET_KEY`, `DATA_GOV_API_KEY`, and build-time `VITE_API_URL`)
