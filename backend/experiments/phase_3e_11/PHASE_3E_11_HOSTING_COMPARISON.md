# Phase 3E.11 — Hosting Architecture Evaluation & Comparison

**Date:** `2026-12-20`  
**Status:** Architecture evaluation ONLY (`DEPLOYMENT_EXECUTED = FALSE`, no provider accounts or paid infrastructure provisioned)

---

## 1. Non-Negotiable Application Requirements

- **Backend:** FastAPI (`uvicorn`), Python `3.12`, persistent SQLite volume for `agropulse_market.db` (`~167 MB` / `174,952,448` bytes), three immutable v2 `.joblib` artifacts, `>= 512 MB` RAM recommended (`216.25 MB` measured single-worker RSS, `234.04 MB` peak), single-writer SQLite consistency, scheduled offline-safe `.backup()` snapshots, controlled CORS, and HTTPS.
- **Frontend:** Vite static React SPA (`1.47 MB` `dist/`), HTTPS, SPA fallback rewrite (`/* -> /index.html`), build-time `VITE_API_URL`, zero private backend secrets in browser assets.
- **Incompatibility Notice:** Ephemeral container filesystems and serverless functions without persistent block storage are **disqualified** because `.db` files are gitignored and SQLite state would be lost on every restart/redeploy.

---

## 2. Architecture Options Evaluated

| Criterion | Option A: Persistent-Disk PaaS (e.g., Render Web Service + Persistent Disk + Static Site) | Option B: Single Cloud VM / VPS (e.g., DigitalOcean Droplet + Block Volume + Nginx/Caddy) | Option C: Managed Container + Attached Storage (e.g., Fly.io Machine + NVMe Volume OR ECS/Azure Container Apps + Persistent Share) |
|---|---|---|---|
| **Verified Storage Capabilities** | Render Persistent Disk attaches to 1 paid instance (`$0.25/GB/mo` documented); restricts horizontal scale to 1 instance; daily snapshots encrypted at rest. | DigitalOcean Volumes (`$0.10/GiB/mo`), Volume Snapshots (`$0.06/GiB/mo`), Droplet compute starting `$4/mo` + automated weekly/daily Droplet backups (`20%–30%`). | Fly.io NVMe volumes (`$0.15/GB/mo`, snapshots `$0.08/GB/mo` with 10 GB free); Note: network SMB/NFS/EFS shares (e.g., EFS/Azure Files) introduce **SQLite file-locking caveats** under WAL. |
| **SQLite + WAL Compatibility** | Native local POSIX block disk (`good` for 1 instance). | Native local block disk / XFS/ext4 (`best` predictable POSIX `flock`/WAL behavior). | Native on Fly local NVMe (`good`); **unsuitable/risky** over network filesystems (NFS/SMB/Azure Files) due to WAL `mmap`/locking semantics. |
| **Backup & Restore Control** | Daily provider disk snapshots; scriptable cron `.backup()` requires paid worker/side-task or SSH/shell access. | Full cron control (`deploy/backup-sqlite.sh.template`), online `.backup()` + `gzip` + off-host S3/object upload + block volume snapshots. | Scheduled snapshots on Fly volumes; custom off-host `.backup()` upload via sidecar/cron container. |
| **Deployment Rollback** | Git deploy rollback via dashboard; persistent disk stays attached (code + DB decoupled). | Blue/green local venv/systemd unit + Git tag checkout (`< 60s` rollback); Nginx SPA swap. | Image tag rollback (`docker`/OCI registry) + volume mount preservation. |
| **Frontend Static + SPA Rewrite** | Integrated Static Site hosting with `/* -> /index.html` rewrite rules. | Co-located Nginx (`deploy/nginx-spa.conf.template`) with automatic TLS via Caddy/Certbot, or separate CDN static host. | Separate CDN static host or Nginx container. |
| **Operational Complexity** | **Low** (no OS patching or TLS cert renewal). | **Medium** (requires OS security patching, UFW firewall, systemd, TLS automation). | **Medium–High** (Docker registry, container volume lifecycle, health probes). |
| **Estimated Baseline Cost** | **~$7.25+/mo** (Starter `$7/mo` 512 MB RAM + `1 GB` disk `$0.25/mo`; larger RAM tier `$25/mo` may be needed if peak RSS grows). | **~$6–$13/mo** (Basic `1 GB` RAM Droplet `~$6/mo` + `10 GB` Volume `$1/mo` + snapshots/backups). | **~$4–$15/mo** (depending on compute RAM `>=512 MB` + NVMe volume + egress). |
| **Assumptions & Unknowns** | Assumed `512 MB` Starter tier accommodates peak `234 MB` RSS + OS overhead safely (`2` workers would exceed `512 MB`, requiring `>= 1 GB` RAM tier!). Daily snapshot exact RPO timing requires provider confirmation. | Assumed operator handles Ubuntu LTS patching, SSH key hardening, and external object-storage bucket setup for off-host backups. | Assumed single-machine pinning (`1` volume = `1` machine); network storage (EFS/Azure Files) explicitly avoided for SQLite. |

---

## 3. Recommended Architecture & Rationale

- **Primary Recommendation for Initial Controlled Deployment:** **Option A (Persistent-Disk Managed PaaS, sized `>= 1 GB` RAM single instance + Separate Static SPA Host)** OR **Option B (Single-Node Cloud VPS `>= 1–2 GB` RAM + Attached Persistent Block Volume + Nginx/TLS)** depending on operational preference:
  - Choose **Option A** if minimizing Linux/TLS maintenance is top priority and single-instance vertical scaling (`>= 1 GB` RAM so `--workers 2` fits safely without OOM!) fits expected initial traffic (`p95 = 697 ms` at 10 concurrent users on 1 worker).
  - Choose **Option B** if full off-host `sqlite3.backup()` + cron control (`deploy/backup-sqlite.sh.template`), predictable local NVMe/block POSIX WAL semantics, and lower RAM cost (`1–2 GB` RAM VM) are preferred.
- **Disqualified Architectures:** Serverless functions (Vercel Functions/AWS Lambda), ephemeral free-tier PaaS instances, and multi-replica autoscaling over independent SQLite copies or network SMB/NFS shares.
- **Migration Threshold to Managed PostgreSQL:** Migrate from SQLite to managed PostgreSQL when concurrent write/ingestion load, multi-region/horizontal read+write scaling, or >`1` compute host is required.
