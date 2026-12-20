# AgroPulse-AI — Phase 3E.13 SQLite Staging WAL Migration Audit & Runbook

**Phase:** 3E.13 — Staging Deployment Preparation & Controlled Infrastructure Validation  
**Baseline Commit:** `c0e2a99f76308a419345f9ef651d6575ac97ad8f`  
**Production DB Status:** **UNMODIFIED** (`3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6`, `journal_mode=delete`)

---

## 1. Isolated Staging WAL Migration Verification ([phase_3e_13_measurements.json](file:///c:/AgroPulseAI/AgroPulse-AI/backend/experiments/phase_3e_13/phase_3e_13_measurements.json))

All steps executed exclusively on an isolated temporary clone created via `sqlite3.Connection.backup()` inside `TemporaryDirectory`:

| Migration / Verification Step | Measured Result |
| :--- | :--- |
| **Source Production DB Pre-Clone SHA-256** | `3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6` |
| **Source Row Counts Verified Pre-Migration** | `market_observations=12,427`, `crop_registry_catalog=198`, `agricultural_markets=2,361`, `admin_areas=243,716`, `world_countries=252` |
| **Source `PRAGMA integrity_check` / `foreign_key_check`** | `[("ok",)]` / `[]` |
| **Online `.backup()` Clone Latency & Clone Hash** | `772.25 ms` (SHA-256 `EE9ACBA70C878F115300FF6C4F7CD72FBDCA73E4B10F207E76431464B85610F3`) |
| **Staging Migration Pragmas Applied** | `PRAGMA journal_mode = WAL;` (`wal`), `PRAGMA synchronous = NORMAL;` (`1`) |
| **WAL & SHM Sidecar Files Observed Under Load** | `wal_exists = true`, `shm_exists = true` |
| **Concurrent Forecast Reads During Active WAL Load** | `34` completed reads, **`0` errors** |
| **Controlled Staging Write in WAL Mode** | `55.06 ms` (`+1` row -> `12,428` expected) |
| **Online `.backup()` Executed With Concurrent Readers** | `912.97 ms` (`.db.gz` = `37,191,721` bytes; SHA-256 verified) |
| **Backup Restore to Second Temp DB & Verify** | `2,507.25 ms`, `integrity_check=[("ok",)]`, `foreign_key_check=[]`, **`12,428` rows** |
| **Application Shutdown Integrity + Restart Recovery** | Shutdown `2.58 ms`, `integrity=[("ok",)]`, cold restart `3.73 s`, linked coverage `3,121` |
| **Source Production DB Post-Rehearsal SHA-256** | **Unchanged** (`3229E35C17EA8D921ECE54992414384B636B049D71085E3B45E2C67E6C5117C6`) |

### Durability Trade-Off Justification (`synchronous = NORMAL` in WAL Mode)
- Under `journal_mode=WAL`, SQLite's `PRAGMA synchronous = NORMAL` (`1`) syncs the WAL at checkpoints and guarantees **database corruption immunity on application crash** (at most losing an uncommitted or recent OS-buffered transaction on abrupt OS power loss — vs `FULL`, which `fsync`s every transaction at higher write latency). Since AgroPulse-AI observations arrive via verified batch ingestion + pre-write/daily backups, `WAL` + `NORMAL` is the standard safe balance. Operators needing power-loss zero-data-loss durability may set `synchronous = FULL`.

---

## 2. Authorized Future WAL Migration & Rollback Runbook

```bash
# 1. Pre-migration verified online backup (MANDATORY; never use raw cp)
SOURCE_DB="/var/lib/agropulse/data/agropulse_market.db"
BACKUP_FILE="/var/backups/agropulse/pre_wal_$(date -u +%Y%m%dT%H%M%SZ).db"
python3 -c "import sqlite3; s=sqlite3.connect('file:${SOURCE_DB}?mode=ro', uri=True); d=sqlite3.connect('${BACKUP_FILE}'); s.backup(d); assert d.execute('PRAGMA integrity_check').fetchall()==[('ok',)]; d.close(); s.close()"
sha256sum "${BACKUP_FILE}" > "${BACKUP_FILE}.sha256"

# 2. Stop backend cleanly before switching journal mode
sudo systemctl stop agropulse-backend.service

# 3. Switch staging/host DB to WAL and verify immediately
python3 -c "import sqlite3; c=sqlite3.connect('${SOURCE_DB}', timeout=15.0); assert c.execute('PRAGMA journal_mode=WAL;').fetchone()[0].lower()=='wal'; c.execute('PRAGMA synchronous=NORMAL;'); assert c.execute('PRAGMA integrity_check;').fetchall()==[('ok',)]; c.close()"

# 4. Restart service and verify /health/ready
sudo systemctl start agropulse-backend.service
curl -fsS http://127.0.0.1:8000/health/ready
```

### Emergency Rollback to `DELETE` Mode or Pre-Migration Snapshot
- **Mode Revert (no data loss):** `systemctl stop agropulse-backend.service`, run `PRAGMA wal_checkpoint(TRUNCATE); PRAGMA journal_mode=DELETE;` on the stopped DB (SQLite cleanly checkpoints and removes `-wal`/`-shm` itself — **never delete live `-wal`/`-shm` files manually**), then restart.
- **Full Snapshot Restore:** Run `deploy/rollback-release.sh.template <git_ref> ${BACKUP_FILE}.gz`.
