# Phase 3E.9 — Operational Pre-Deployment, Post-Deployment & Rollback Checklist

**Status:** Rehearsal / Readiness Verification Only (Deployment Executed = `FALSE`)

---

## PRE-DEPLOYMENT
- [x] SQLite `.backup()` & isolated restore rehearsal verified (`PRAGMA integrity_check = ok`, 100% row/checksum parity)
- [ ] Target host persistent volume provisioned for `backend/data/agropulse_market.db` (`166.85 MB`) & `backend/models/*.joblib`
- [ ] Hosting manifests (`Dockerfile` / PaaS start commands / SPA rewrite `/* -> /index.html`) configured & tested
- [ ] Secret manager configured with `ENV=production`, explicit `ALLOWED_ORIGINS`, `ADMIN_API_KEY`, and `DATA_GOV_API_KEY`
- [ ] Frontend production build executed with explicit HTTPS `VITE_API_URL` (no `localhost:8000` fallback)
- [x] Backend `/health` endpoint and `X-Process-Time` middleware verified
- [x] Frontend `vite build`, TypeScript checks, and unit tests (`16/16`) verified

## POST-DEPLOYMENT (TO EXECUTE ONLY UPON AUTHORIZED DEPLOY)
- [ ] Verify `GET /health` returns HTTP `200` (`status=healthy`, `model_loaded=true`)
- [ ] Verify browser hard-refresh on `/`, `/dashboard`, `/explorer`, and `/forecasts` returns HTTP `200` (SPA fallback)
- [ ] Verify `GET /forecast/statistical/coverage` and `GET /forecast/statistical/series` return expected verified counts
- [ ] Verify `GET /forecast/statistical/IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc/wheat?variety=Dara&grade=FAQ` returns `FORECAST_AVAILABLE`
- [ ] Verify `GET /market/observations` paginated exact retrieval returns `has_more` cleanly
- [ ] Verify invalid requests (`?h=2`, missing series) return structured `400`/`404` without stack traces or path disclosure
- [ ] Inspect backend & proxy logs for unexpected `5xx`, SQLite errors, or CORS rejections

## ROLLBACK (IF POST-DEPLOYMENT CHECKS FAIL)
- [ ] Drain/stop incoming write or user traffic at load balancer / proxy
- [ ] Revert backend and frontend artifacts to known-good commit `343d8c792c14b5ce5c2bfc6190f7f292000476f7`
- [ ] Verify `.joblib` and `agropulse_market.db` hashes; restore verified pre-deploy SQLite backup if needed
- [ ] Re-verify `/health`, `/forecast/statistical/coverage`, `/market/observations`, and `/forecasts`
- [ ] Log incident timeline, redacted diagnostics, and remediation owners
