# AgroPulse-AI — Backup, Retention, Encryption & Isolated Restore Runbook

**Document ID:** `P5.1-RUNBOOK-01`
**Applies To:** `agropulse_app.db` (Identity/RBAC/Audit/Preferences/Governance), `agropulse_market.db` (AGMARKNET/External/Geospatial Observations), ML Artifacts (`crop_price_v2.joblib`, `metadata_v2.joblib`, `scaler_v2.joblib`), and Redis AOF state.

---

## 1. Backup Scope, Frequency & Recovery Objectives

| Component | Path (Prod Template) | Method | Frequency | Local Retention | Off-Host Encrypted Retention | RPO / RTO Target |
|---|---|---|---|---|---|---|
| **`agropulse_app.db`** | `/var/lib/agropulse/data/agropulse_app.db` | Online `sqlite3.Connection.backup()` + gzip + `.sha256` | Every **6 hours** (and pre-upgrade) | 30 days (`/var/backups/agropulse/`) | 90 days (`SSE-KMS` / GPG encrypted) | **RPO <= 6h / RTO <= 15m** |
| **`agropulse_market.db`** | `/var/lib/agropulse/data/agropulse_market.db` | Online read-only `sqlite3.Connection.backup()` + gzip + `.sha256` | **Daily** + pre/post ingestion batch | 30 days | 365 days (`SSE-KMS` / GPG encrypted) | **RPO <= 24h / RTO <= 30m** |
| **ML Model Bundle** | `/var/lib/agropulse/models/*.joblib` | Immutable artifact SHA-256 manifest | On verified retraining / release | Immutable release archive | 365 days | **RPO = 0 / RTO <= 10m** |
| **Redis Rate-Limiter** | `agropulse_redis_data` (`/data`) | Redis AOF (`--appendonly yes`) | Continuous AOF | Host Docker/system volume | Ephemeral window (`60s` sliding TTL) | Ephemeral (`<= 60s` self-healing) |

**Strict Safety Rule:** NEVER use raw `cp` or `rsync` directly on an active WAL SQLite database (`agropulse_app.db` or `agropulse_market.db`). Always use `sqlite3.Connection.backup()` (as implemented in `backend/services/backup_restore_service.py` and `deploy/backup-sqlite.sh.template`), which respects active readers/WAL snapshots without copying torn pages.

---

## 2. Encryption & Secrets Handling

- **At Rest (Host Block Volume):** `/var/lib/agropulse/` and `/var/backups/agropulse/` must reside on LUKS / cloud-KMS-encrypted storage.
- **Off-Host Transfer & Object Store:** When `REMOTE_BACKUP_MODE=offhost_s3_kms`, `deploy/backup-sqlite.sh.template` uploads `.db.gz` + `.sha256` using server-side KMS (`--sse aws:kms`). For generic SFTP/NAS targets, wrap `.db.gz` with GPG asymmetric key encryption prior to upload; private decryption keys must remain outside the application host.
- **Zero Secret Leakage:** Backups of `.db` databases never include `.env` secrets (`ADMIN_API_KEY`, `SECRET_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY`, `DATA_GOV_API_KEY`), which are managed strictly via `/etc/agropulse/backend.env` or host secret manager.

---

## 3. Automated Backup & Isolated Restore Rehearsal Procedure

**Rule:** Never run restore drills directly against the active live database file. Always restore first into an isolated staging directory (`restore_verified_backup_isolated`) and verify checksums + SQLite integrity before cutover.

### 3.1 Programmatic Backup & Isolated Restore Verification (`backend/services/backup_restore_service.py`)
```bash
# Example rehearsal against an isolated temporary directory (zero live DB mutation):
python -c "
from pathlib import Path
import tempfile
from services.backup_restore_service import create_verified_compressed_backup, restore_verified_backup_isolated

with tempfile.TemporaryDirectory() as td:
    bdir = Path(td) / 'backups'
    rdir = Path(td) / 'restored'
    bk = create_verified_compressed_backup(Path('data/agropulse_app.db'), bdir, db_label='app')
    rs = restore_verified_backup_isolated(Path(bk['archive_path']), rdir, target_filename='app_restored.db', expected_table='users')
    print('BACKUP:', bk)
    print('RESTORE:', rs)
"
```

### 3.2 Production Cutover & Rollback (`deploy/rollback-release.sh.template`)
1. Drain load balancer / Nginx upstream and stop `agropulse-backend.service` (`systemctl stop agropulse-backend.service`).
2. Verify archive SHA-256 manifest (`sha256sum -c <archive>.db.gz.sha256`) and restore into `<LIVE_DB>.restore.tmp`.
3. Validate `PRAGMA integrity_check` (`ok`), `PRAGMA foreign_key_check` (`0` issues), and non-zero expected table counts on `<LIVE_DB>.restore.tmp`.
4. Remove stale `-wal` / `-shm` sidecar files **only while all backend worker processes are stopped**, atomically move `<LIVE_DB>.restore.tmp` -> `<LIVE_DB>`.
5. Start `agropulse-backend.service`, wait for `/health/ready` (`HTTP 200`, `status=ready`), and trigger `POST /admin/db/reliability/scan` to confirm a fresh `HEALTHY` integrity snapshot.

---

## 4. Verification Cadence & Failure Escalation

- Rehearse isolated restore verification in staging or CI prior to every schema release and at least monthly.
- Any `BACKUP_FAILED`, SHA-256 mismatch, `PRAGMA integrity_check != ok`, or `foreign_key_check > 0` blocks release cutover immediately and requires operator triage before restarting production traffic.
