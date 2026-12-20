# AgroPulse-AI — Phase 3E.13 Backup & Restore Architecture Runbook

**Phase:** 3E.13 — Staging Deployment Preparation & Controlled Infrastructure Validation  
**Baseline Commit:** `c0e2a99f76308a419345f9ef651d6575ac97ad8f`  
**Backup Status in Phase 3E.13:** **LOCAL REHEARSAL ONLY** (`REMOTE_BACKUP_MODE=rehearsal_local`; **zero unapproved remote uploads performed**)

---

## 1. End-to-End Backup Architecture ([backup-sqlite.sh.template](file:///c:/AgroPulseAI/AgroPulse-AI/deploy/backup-sqlite.sh.template))

| Control Layer | Implementation | Verified Behavior |
| :--- | :--- | :--- |
| **Online Snapshot API** | Python `sqlite3.Connection.backup()` over `?mode=ro`, `timeout=15.0`, `PRAGMA busy_timeout = 15000` | Captures consistent snapshot including uncheckpointed `-wal` pages without blocking concurrent readers (`912.97 ms` under `8` concurrent readers) |
| **Single-Run Mutual Exclusion** | `flock -n 9` on `/var/lock/agropulse-sqlite-backup.lock` | Prevents overlapping cron backup runs |
| **Pre-Compression Validation** | Executes `PRAGMA integrity_check` (`[('ok',)]`), `PRAGMA foreign_key_check` (`[]`), `COUNT(*) > 0` before gzip | Guarantees corrupt backups fail immediately before retention rotation |
| **Naming, Compression & Checksum** | `agropulse_market_YYYYMMDDTHHMMSSZ.db.gz` + `.sha256` (`sha256sum`) | `37,191,721` bytes compressed (`78.7%` size reduction from `174.95 MB`!) + SHA-256 verified before restore |
| **Retention Policy** | Local `30` days (`RETENTION_DAYS=30`); off-host bucket lifecycle: `7` daily + `4` weekly + `3` monthly archival snapshots | Prevents disk exhaustion on `/var/backups/agropulse` |
| **Off-Host Destination** | `REMOTE_BACKUP_MODE=rehearsal_local` (default) vs `offhost_s3_kms` (AWS S3 / Backblaze B2 / DO Spaces with `--sse aws:kms` using IAM write-only + read-for-verify credentials) | Explicitly refuses remote transfer until `REMOTE_BUCKET_URI` & authorized credentials exist |
| **Failure Alerting** | Bash `ERR` trap logs `BACKUP_FAILED` to syslog (`logger`) + invokes `ALERT_HOOK_CMD` | Caught by external monitoring + `/deploy/healthcheck-agropulse.sh.template` stale-age check (`>26h`) |

---

## 2. Reproducible Backup & Restore Targets (RPO / RTO)

- **Recovery Point Objective (RPO):** `<= 24 hours` for automated daily snapshots (or `<= 0` pre-change loss when manual online backup precedes ingestion/migration).
- **Recovery Time Objective (RTO):** `<= 15 minutes` including host artifact fetch + decompress + integrity check + service restart (local rehearsal restore + verification completed in **`2.51 seconds`**).
- **Restore Rehearsal Cadence:** Automated integrity check on every backup; isolated full restore drill **monthly** and prior to any schema/dependency upgrade.

---

## 3. Exact Restore Verification Procedure (Zero-Guesswork)

```bash
# 1. Verify compressed archive checksum
sha256sum -c /var/backups/agropulse/agropulse_market_<STAMP>.db.gz.sha256

# 2. Decompress to isolated verification path (do NOT overwrite live DB yet)
gzip -dc /var/backups/agropulse/agropulse_market_<STAMP>.db.gz > /tmp/verify_restore.db
python3 - <<'PY'
import sqlite3
c = sqlite3.connect("/tmp/verify_restore.db")
assert c.execute("PRAGMA integrity_check;").fetchall() == [("ok",)]
assert c.execute("PRAGMA foreign_key_check;").fetchall() == []
print("RESTORE_ROWS=", c.execute("SELECT COUNT(*) FROM market_observations;").fetchone()[0])
c.close()
PY

# 3. Stop service, archive forensic copy, swap verified DB cleanly (clearing old -wal/-shm ONLY while service is stopped), start
sudo systemctl stop agropulse-backend.service
sudo cp -a /var/lib/agropulse/data/agropulse_market.db* /var/lib/agropulse/forensics/ || true
sudo rm -f /var/lib/agropulse/data/agropulse_market.db-wal /var/lib/agropulse/data/agropulse_market.db-shm
sudo mv /tmp/verify_restore.db /var/lib/agropulse/data/agropulse_market.db
sudo chown agropulse:agropulse /var/lib/agropulse/data/agropulse_market.db
sudo systemctl start agropulse-backend.service
curl -fsS http://127.0.0.1:8000/health/ready
```
