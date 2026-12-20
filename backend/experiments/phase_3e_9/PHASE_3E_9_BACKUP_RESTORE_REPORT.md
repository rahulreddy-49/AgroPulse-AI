# Phase 3E.9 — SQLite Database Backup & Restore Rehearsal Report

**Date:** `2026-12-20`  
**Source Database:** `backend/data/agropulse_market.db`  
**Mode:** Non-destructive online SQLite `.backup()` rehearsal in isolated `TemporaryDirectory`  

---

## 1. Rehearsal Procedure

1. Recorded source SHA-256 hash and file size of `backend/data/agropulse_market.db` via read-only inspection.
2. Opened source database in SQLite URI `?mode=ro` and executed `sqlite3.Connection.backup()` to an isolated temporary backup artifact (`backup_agropulse.db`).
3. Measured backup duration and computed backup SHA-256 hash.
4. Copied `backup_agropulse.db` into a separate temporary restore folder (`restored/agropulse_market.db`), measured restore duration, and verified SHA-256 parity between backup and restored files.
5. Executed `PRAGMA integrity_check` and `PRAGMA foreign_key_check` against the restored database.
6. Compared row counts across core agricultural & geographic tables plus deterministic `market_observations` aggregate checksums (`COUNT(*)`, `MIN(id)`, `MAX(id)`, `ROUND(SUM(modal_price), 4)`).
7. Closed all SQLite handles, verified source DB SHA-256 remained 100% unchanged, and cleaned up the temporary directory.

---

## 2. Measured Results

- **Source DB Size:** `174,952,448` bytes (`166.85 MB`)
- **Source DB SHA-256 (Before & After):** `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6`
- **Backup Artifact SHA-256:** `EE9ACBA70C878F115300FF6C4F7CD72FBDCA73E4B10F207E76431464B85610F3`
- **Restored DB SHA-256:** `EE9ACBA70C878F115300FF6C4F7CD72FBDCA73E4B10F207E76431464B85610F3` *(Backup-to-Restore SHA match = `true`)*
- **Backup Duration:** `4,559.82 ms` (`4.56 s`)
- **Restore Copy Duration:** `253.40 ms`
- **Restored `PRAGMA integrity_check`:** `["ok"]`
- **Restored `PRAGMA foreign_key_check`:** `[]`

| Table | Source Rows | Restored Rows | Match |
|---|---:|---:|:---:|
| `market_observations` | 12,427 | 12,427 | `true` |
| `agricultural_markets` | 2,361 | 2,361 | `true` |
| `crop_registry_catalog` | 198 | 198 | `true` |
| `world_countries` | 252 | 252 | `true` |
| `admin_areas` | 243,716 | 243,716 | `true` |
| `boundary_geometries` | 5,714 | 5,714 | `true` |
| `international_commodity_benchmarks` | 5,105 | 5,105 | `true` |
| `weather_daily_observations` | 10,285 | 10,285 | `true` |

- **`market_observations` Deterministic Checksum:** `(12427, 1, 12432, 45267081.53)` on both source and restored (`aggregate_checksum_match = true`).

---

## 3. Recovery Limitations & Hosting Notes

- Automated scheduled off-host backups (object storage / snapshot volume) are NOT yet configured in deployment infrastructure.
- Because `agropulse_market.db` is `166.85 MB` and gitignored (`*.db` in `.gitignore`), container/PaaS deployments MUST provision a persistent volume and execute pre-deploy/scheduled SQLite `.backup()` snapshots rather than relying on Git or ephemeral disks.
