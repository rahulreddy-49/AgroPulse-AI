# AgroPulse-AI — Deployment, Zero-Cost Analysis & Staging Guide

**Deployment Status:** **`DEPLOYMENT_EXECUTED = FALSE`** | **`PUBLIC_RELEASE_EXECUTED = FALSE`** | **`PAID_INFRASTRUCTURE_CREATED = FALSE`** | **`DNS_MODIFIED = FALSE`**
**Owner Policy:** **`ZERO_COST_HOSTING_REQUIRED = TRUE`** — *The owner does not want to spend money. Do not provision paid cloud resources or accounts without explicit approval.*

---

## 1. Honest Evaluation of Zero-Cost ($0/Month) Hosting Options

| Component / Option | Cost | SQLite (`167 MB`) Persistence | Sleep / Limits / Caveats | Verdict for Full AgroPulse-AI |
| :--- | :---: | :--- | :--- | :--- |
| **Static Frontend CDN (Cloudflare Pages / Vercel / Netlify Free)** | `$0/mo` | N/A (Static SPA only) | Unlimited/high bandwidth, free HTTPS subdomain (`*.pages.dev` / `*.vercel.app`), SPA fallback supported | **VIABLE for Frontend** (`1.56 MB` `dist/`) |
| **Serverless Functions (Vercel Functions / Netlify Functions / AWS Lambda)** | `$0` Tier | **NO (Ephemeral/Stateless)** | Destroys local SQLite & `-wal` state on every cold start | **DISQUALIFIED for Backend** |
| **Render Free Web Service** | `$0/mo` | **NO (Ephemeral)** | Persistent Disk (`$0.25/GB/mo`) requires paid Starter (`$7/mo`); sleeps after `15 min` idle (`512 MB` RAM) | **DISQUALIFIED without paid disk** |
| **Hugging Face Spaces (Free CPU Basic)** | `$0/mo` | **NO (Ephemeral 50 GB)** | Restarts/sleep wipe SQLite changes unless paid storage or external repo sync added (`huggingface_hub`) | **DEMO ONLY** unless paired with read-only packaged DB snapshot (disables persistence writes!) |
| **PythonAnywhere Free Tier** | `$0/mo` | **YES (`512 MiB` quota)** | Tight `512 MiB` total quota (`code + venv + 167 MB DB`), outbound HTTP whitelist restricts Open-Meteo/AGMARKNET APIs, 3-month manual extension | **TOO TIGHT / RESTRICTED** for external APIs + `venv` + DB (`~400+ MB` alone) |
| **Oracle Cloud Infrastructure (OCI) Always Free VM** | `$0/mo` (Card verification may apply) | **YES (`200 GB` Free Block Volume Pool)** | True Linux VM (AMD Micro `1 GB` or Ampere ARM); risks regional "out of host capacity" or reclamation of ARM VM if CPU/network idle `7` days; requires cloud signup + card verification | **ONLY viable `$0` persistent VM** if card-verified account & capacity succeed |
| **Local / Self-Hosted Linux Machine (Zero-Cloud)** | `$0` Cloud Spend | **YES (Full local disk)** | Suitable for localhost / LAN / college demo / supervisor review | **ONLY guaranteed `$0` zero-restriction full-stack runtime today** |

> **Honest Zero-Cost Conclusion:** **No hassle-free, zero-card public PaaS free tier exists that safely runs AgroPulse-AI's write-capable `167 MB` local SQLite + WAL backend + `228 MB` worker RSS without either paying for persistent disk (`~$7–$14/mo`), hitting serverless/ephemeral wipes, or verifying a card for Oracle Cloud Always Free VMs.** For `$0` public frontend previews, Netlify/Cloudflare Pages can host `frontend/dist` cleanly in Demo Mode (`?mode=demo`), while full-stack zero-cost demonstrations should run locally or on an Always-Free / user-owned Linux host.

---

## 2. Prepared Staging / Production Architecture (`deploy/` Templates)

For future authorized Linux host provisioning (either `$0` Oracle Always-Free VM, `$0` local Linux server, or user-approved paid VPS such as `2 GB` DigitalOcean Droplet `~$12/mo` + `$0.10/GiB/mo` Volume):
- **Single-Worker Process Model:** `--workers 1` (`systemd` unit [agropulse-backend.service.template](file:///c:/AgroPulseAI/AgroPulse-AI/deploy/agropulse-backend.service.template)) keeps RSS around `227.87 MB` (`239.38 MB` peak), eliminates cross-process SQLite write contention, and binds strictly to `127.0.0.1:8000`.
- **Reverse Proxy & HTTPS (`deploy/nginx-spa.conf.template`):** Terminates TLS `1.2/1.3`, enforces HTTP->HTTPS `301`, adds HSTS/CSP/`DENY`/`nosniff`, blocks dotfiles & `.db`/`.env`, serves `frontend/dist` with SPA fallback (`try_files $uri $uri/ /index.html`), and proxies `/api/` + `/health*` to `127.0.0.1:8000`.
- **Strict Environment Separation (`deploy/staging.*.env.template`, `deploy/production.*.env.template`):** `ENV=staging` and `ENV=production` fail closed on missing `ALLOWED_ORIGINS`, weak `<16`-char `ADMIN_API_KEY`/`SECRET_KEY`, missing `MARKET_DB_PATH`, and hide `/docs`, `/redoc`, `/openapi.json` (`404`).

---

## 3. SQLite WAL Migration, Backup/Restore & Monitoring

- **Production DB Untouched (`delete` mode):** Keep `backend/data/agropulse_market.db` untouched in Git/local workspace; run WAL migration ONLY on an isolated host volume copy after taking a `.backup()` snapshot:
  ```bash
  PRAGMA journal_mode = WAL;
  PRAGMA synchronous = NORMAL;
  ```
  (Verified on isolated staging copy: `0` lock errors under `34` concurrent forecast reads + write, `10`-client forecast `p95 = 595.33 ms`, coverage `p95 = 12.54 ms`, restart recovery `3.73 s`.)
- **Never Delete `-wal` / `-shm` on Live DB:** Never raw-`cp` an active SQLite database; always run [backup-sqlite.sh.template](file:///c:/AgroPulseAI/AgroPulse-AI/deploy/backup-sqlite.sh.template) (`flock`, `sqlite3.Connection.backup()`, `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, `gzip`, `.sha256`, `rehearsal_local` vs explicit `offhost_s3_kms`).
- **Health & Monitoring:** Poll `/health/ready` (`200` when DB queryable, `503` if missing) + [healthcheck-agropulse.sh.template](file:///c:/AgroPulseAI/AgroPulse-AI/deploy/healthcheck-agropulse.sh.template) (`<=26h` backup age), rotate logs via [logrotate-agropulse.conf.template](file:///c:/AgroPulseAI/AgroPulse-AI/deploy/logrotate-agropulse.conf.template), and roll back releases safely via [rollback-release.sh.template](file:///c:/AgroPulseAI/AgroPulse-AI/deploy/rollback-release.sh.template).

---

## 4. Future Authorized Staging Prerequisites

No live staging deployment can run until the owner explicitly supplies/authorizes: (1) target `$0` VM / Linux host SSH access (or approved billing), (2) domain DNS & TLS certificates, (3) non-Git host secrets (`ADMIN_API_KEY`, `SECRET_KEY`, `DATA_GOV_API_KEY`, `VITE_API_URL`), and (4) off-host encrypted backup destination.
