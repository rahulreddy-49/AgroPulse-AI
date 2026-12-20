# AgroPulse-AI — Phase 3E.13 Hosting Architecture Finalization

**Phase:** 3E.13 — Staging Deployment Preparation & Controlled Infrastructure Validation  
**Baseline Commit:** `c0e2a99f76308a419345f9ef651d6575ac97ad8f`  
**Status:** Preparation & Architecture Decision ONLY (`PAID_INFRASTRUCTURE_CREATED = FALSE`, `DEPLOYMENT_EXECUTED = FALSE`)

---

## 1. Non-Negotiable Architecture Constraints

- **Database Engine:** Local SQLite (`agropulse_market.db`, `166.85 MiB` / `174,952,448` bytes) using `WAL` + `-wal` + `-shm` sibling files on the **same local POSIX block filesystem**. Network filesystems (`NFS`, `SMB`, `EFS`, `Azure Files`) are **disqualified** because SQLite WAL shared-memory locking/mmap is unreliable across network mounts.
- **Process Model (Initial Staging & Production Pilot):** **Single-host, single Uvicorn worker (`--workers 1`)**, Python `3.12`, Linux OS, local POSIX block disk, bound to `127.0.0.1:8000` behind Nginx TLS reverse proxy. Measured RSS = **`227.87 MB`** (`239.38 MB` peak), fitting cleanly inside `1 GB` RAM with OS + backup headroom (or tightly inside `512 MB` PaaS tiers without running multiple workers).
- **Horizontal Scaling:** Explicitly prohibited for SQLite (`0` multi-host replication claims).

---

## 2. Official Verified Hosting Comparison (`2026` Verified Rates)

| Architecture Criterion | Option A (Recommended): Single-Worker Linux VPS + Block Volume (e.g., DigitalOcean Droplet + Volumes + Nginx) | Option B (Viable Managed-PaaS): Persistent-Disk PaaS + Static CDN (e.g., Render Starter/Standard + Persistent Disk) | Option C (Container Alternative): Fly.io Shared-CPU Machine + NVMe Volume |
| :--- | :--- | :--- | :--- |
| **Verified Official Base Compute** | DigitalOcean Basic `1 GiB / 1 vCPU` `$6.00/mo` (`$0.00893/hr`) or `2 GiB / 1 vCPU` **`$12.00/mo`** | Render Starter `512 MB / 0.5 CPU` `$7.00/mo` or Standard `2 GB / 1 CPU` `$25.00/mo` (disk requires paid plan) | Fly.io `shared-cpu-1x` `512 MB`: `~$3.69/mo`, `1 GB`: **`~$6.70/mo`** |
| **Verified Official Block Storage** | Volumes **`$0.10/GiB/mo`** (`10 GiB = $1.00/mo`); Snapshots `$0.06/GiB/mo` | Persistent Disk **`$0.25/GB/mo`** (`10 GB = $2.50/mo`; restricted to `1` instance) | Fly Volumes **`$0.15/GB/mo`**; Snapshots `$0.08/GB/mo` (first `10 GB` free) |
| **Minimum Viable Staging Est.** | **`~$7–$13/mo`** (`1–2 GB` RAM VM + `10 GiB` Volume) | **`~$9.50/mo`** (`512 MB` Starter + `10 GB` Disk) or **`$27.50/mo`** (`2 GB` Standard) | **`~$8.20/mo`** (`1 GB` RAM + `10 GB` Volume) |
| **Local POSIX WAL Semantics** | Full control (`ext4`/`xfs` block disk, `systemd`, direct local `-wal`/`-shm`) | Native local POSIX block disk attached to single paid instance | Native local NVMe volume pinned `1` machine = `1` volume |
| **Cron `.backup()` + Off-Host Upload** | Full native cron + `flock` + `sqlite3.Connection.backup()` + `.sha256` + S3/KMS CLI ([backup-sqlite.sh.template](file:///c:/AgroPulseAI/AgroPulse-AI/deploy/backup-sqlite.sh.template)) | No root cron inside web dyno; requires Render Cron Job or paid worker sharing same disk? *(Caveat: Render Disk attaches to ONLY one service!)* | Requires in-container cron/supercronic + custom upload script |
| **Nginx HTTPS + SPA Serving** | Single Nginx instance serves `frontend/dist` + TLS (`Let's Encrypt`) + reverse-proxies `/api/` -> `127.0.0.1:8000` cleanly | Split hosting required (Render Static Site + Web Service, separate CORS domains) | Separate static CDN recommended or sidecar Nginx inside container |
| **Zero-Downtime Rollback** | Git tag checkout + `systemd` restart + instant SQLite backup restore ([rollback-release.sh.template](file:///c:/AgroPulseAI/AgroPulse-AI/deploy/rollback-release.sh.template)) | Dashboard commit rollback; Persistent Disk stays attached | Image tag redeploy; Volume stays attached |
| **Operational Burden** | **Medium** (OS apt security upgrades, `ufw`, Certbot TLS) | **Low** (no OS/TLS admin, higher RAM cost & restricted disk sharing for backups!) | **Medium–High** (Docker image lifecycle, single-machine pinning) |

---

## 3. Final Hosting Recommendation

**Recommended Target Architecture:** **Option A — Single-Worker Linux VPS (`2 GB` RAM Ubuntu LTS VM `~$12/mo` + `10–20 GiB` Attached Block Volume `$1–$2/mo`) + Nginx TLS Reverse Proxy + Local `systemd` Uvicorn (`--workers 1`).**

### Rationale & Trade-Offs
1. **Solves Managed-PaaS Single-Attach Disk Limit:** On managed PaaS (e.g., Render), a persistent disk can attach to only `1` service, making external off-host cron `sqlite3.Connection.backup()` awkward without running backup cron *inside* the web container. On a VPS with attached block storage, `deploy/backup-sqlite.sh.template` runs safely via `systemd` timer / cron against the mounted block path, verifies `integrity_check` + `sha256sum`, and uploads encrypted snapshots off-host cleanly.
2. **Memory & Cost Efficiency:** Measured single-worker RSS is `227.87 MB` (`239.38 MB` peak). A `$6/mo` (`1 GB` RAM) or `$12/mo` (`2 GB` RAM) VPS costs less than half of Render's `2 GB` tier (`$25/mo`) while giving ample headroom for online gzip backups and Nginx static delivery without OOM risk.
3. **Why Not Two Workers Yet:** Phase 3E.12 showed `--workers 2` nearly doubles RSS (`~450+ MB`) and increased 20-client contention on Windows without proving Linux multi-worker gains on real staging hardware. Initial staging starts strictly at **`--workers 1`**, `Linux`, `WAL`, `HTTPS`, `no horizontal scaling`.
