# Phase 3E.11 — SQLite Persistent Storage, WAL, Backup & Recovery Plan

**Date:** `2026-12-20`  
**Database:** `agropulse_market.db` (`166.85 MB` / `174,952,448` bytes; `12,427` `market_observations`, `243,716` `admin_areas`)

---

## 1. Persistent Storage & Model Artifact Layout

- **Live SQLite Database:** Resides strictly on an attached persistent block volume (`/var/lib/agropulse/data/agropulse_market.db`). Never stored inside ephemeral container layers or Git.
- **ML Artifacts (`*.joblib`):** Immutable v2 artifacts (`crop_price_v2.joblib`, `scaler_v2.joblib`, `metadata_v2.joblib`) reside on persistent storage or read-only release bundle `/var/lib/agropulse/models`, verified at startup against recorded SHA-256 hashes.
- **Separate Backup Storage:** Backups MUST be written outside the live DB directory first (e.g., `/var/backups/agropulse/`) and replicated **off-host** to durable object storage (or provider volume snapshots) so single-disk loss never destroys backups.

---

## 2. SQLite WAL Semantics & Single-Host Boundary

- **Files:** SQLite WAL mode uses up to 3 sibling files on the **same local POSIX directory**: `agropulse_market.db`, `agropulse_market.db-wal` (write-ahead log), and `agropulse_market.db-shm` (shared-memory index).
- **Safe Online Backups:** Raw `cp` of `.db` alone can corrupt or omit uncheckpointed `-wal` frames! Always use SQLite's consistent online backup API (`sqlite3.Connection.backup()` as implemented in `deploy/backup-sqlite.sh.template`), which captures a transactionally consistent snapshot including `-wal` state without blocking readers.
- **Fingerprint Invalidation:** `StatisticalForecastService._get_db_fingerprint()` hashes stats of **both** `.db` and `.db-wal` `(st_mtime_ns, st_size)` so in-process TTL caches invalidate automatically upon any write.
- **Single-Host Constraint:** Multiple Uvicorn `--workers` on the **same host** can safely read SQLite (`?mode=ro`) concurrently. **Never** run multiple independent application hosts with separate SQLite copies (causes split-brain writes) or over NFS/SMB shares (broken WAL `mmap`/locking). If multi-host horizontal scaling becomes necessary, migrate storage to a managed relational database (PostgreSQL).

---

## 3. Backup Retention, RPO/RTO Targets & Restore Testing

| Policy Parameter | Target / Rule |
|---|---|
| **Online Snapshot Frequency** | Daily automated SQLite `.backup()` (plus mandatory manual `.backup()` immediately before any code deployment or bounded ingestion run) |
| **Off-Host Replication** | Upload compressed `.db.gz` + SHA-256 checksum to external encrypted object storage within 15 minutes of local `.backup()` |
| **Retention Policy** | `7` daily backups + `4` weekly backups + `3` monthly archival snapshots (`30`-day minimum baseline in `deploy/backup-sqlite.sh.template`) |
| **Recovery Point Objective (RPO)** | `<= 24 hours` for scheduled daily snapshots (`<= 0` transaction loss relative to pre-deploy/pre-ingest snapshot when taken before writes) |
| **Recovery Time Objective (RTO)** | `<= 15 minutes` (rehearsal verified local restore + integrity checks in `< 5 seconds` for `166.85 MB`; object-storage download + restart fits cleanly within `15 minutes`) |
| **Restore Verification Cadence** | Automated `PRAGMA integrity_check` & `PRAGMA foreign_key_check` on **every** backup creation; full isolated restore drill **monthly** and prior to major releases |

---

## 4. Operational Recovery Procedure

1. Drain/stop backend processes (`uvicorn`) to halt any writers cleanly and ensure `-wal` / `-shm` handles close.
2. Preserve damaged `agropulse_market.db*` files in `/var/lib/agropulse/forensics/` for root-cause inspection.
3. Fetch latest verified `.db.gz` backup from off-host storage, verify its SHA-256 checksum, and decompress to a temporary staging path.
4. Run `PRAGMA integrity_check` (`["ok"]`), `PRAGMA foreign_key_check` (`[]`), and row-count sanity checks (`market_observations`, `world_countries`, `agricultural_markets`, `crop_registry_catalog`).
5. Atomically move verified DB into `/var/lib/agropulse/data/agropulse_market.db`, remove stale `-wal`/`-shm` files from prior instance if any, start backend, and smoke-test `/health`, `/forecast/statistical/coverage`, and `/market/observations`.
