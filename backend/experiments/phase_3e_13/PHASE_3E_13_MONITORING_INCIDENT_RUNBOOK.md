# AgroPulse-AI — Phase 3E.13 Monitoring & Incident Response Runbook

**Phase:** 3E.13 — Staging Deployment Preparation & Controlled Infrastructure Validation  
**Baseline Commit:** `c0e2a99f76308a419345f9ef651d6575ac97ad8f`

---

## 1. Operational Telemetry & Alert Thresholds

| Signal | Collection Source | Normal Baseline | Alert / Action Threshold |
| :--- | :--- | :--- | :--- |
| **App / DB Readiness** | `GET /health/ready` + [healthcheck-agropulse.sh.template](file:///c:/AgroPulseAI/AgroPulse-AI/deploy/healthcheck-agropulse.sh.template) (`15s`–`60s`) | HTTP `200`, `database_ready=true` | `2` consecutive non-`200` checks (beyond `30s` startup window) |
| **SQLite DB & WAL Growth** | `stat -c %s /var/lib/agropulse/data/agropulse_market.db*` | `.db ~167 MB`; `-wal < 20 MB` | `-wal > 100 MB` (check for long-held unclosed reader) |
| **Persistent Disk Free Space** | `df -h /var/lib/agropulse /var/backups/agropulse` | `< 60%` used | Warn `>= 75%`; Critical `>= 85%` |
| **Worker RSS Memory & CPU** | `systemctl status` / `ps` (`--workers 1`) | `~228 MB` RSS (`~240 MB` peak) | Warn `> 400 MB` RSS or sustained CPU `> 85%` for `5 min` |
| **Systemd Restart Count** | `systemctl show -p NRestarts agropulse-backend` | `0` | Alert on `>= 2` restarts within `15 min` |
| **API Latency & Error Rate** | Nginx access/upstream timing + `X-Process-Time` header | `coverage p95 ~13 ms`, `10c forecast p95 ~595 ms`, `0%` `5xx` | Warn `5xx > 1%` or `forecast p95 > 1,500 ms` sustained |
| **Backup Age & Integrity** | `/var/backups/agropulse/*.db.gz.sha256` + syslog `agropulse-backup` | Age `< 24h`, `integrity_check=[('ok',)]` | Any `BACKUP_FAILED` event OR latest archive age `> 26h` |

---

## 2. Incident Response Procedures

| Incident | Diagnosis | Immediate Recovery Action & Escalation |
| :--- | :--- | :--- |
| **1. Database Corruption** | `/health/ready` fails or `PRAGMA integrity_check` != `[("ok",)]` | **Stop** `agropulse-backend.service`, preserve corrupted files to `/var/lib/agropulse/forensics/`, run exact restore sequence in [PHASE_3E_13_BACKUP_RESTORE_RUNBOOK.md](file:///c:/AgroPulseAI/AgroPulse-AI/backend/experiments/phase_3e_13/PHASE_3E_13_BACKUP_RESTORE_RUNBOOK.md) from last `.sha256`-verified backup, start service, audit root cause before re-enabling ingestion. |
| **2. Disk Full** | Backup fails, SQLite raises `disk I/O` / `database or disk is full` | Prune old rotated logs/temp files (`logrotate`), clean stale `>30d` local backups ONLY after confirming off-host copy exists, expand block volume snapshot capacity. Never delete live `.db`, `-wal`, or `-shm`. |
| **3. Database Locked (`SQLITE_BUSY`)** | Ingestion batch overlaps heavy queries beyond `15s` `busy_timeout` | Verify only `1` backend worker is running (`--workers 1`), ensure batch ingestion CLI runs during low traffic, verify DB is in `WAL` mode (`synchronous=NORMAL`). |
| **4. Backup Failure / Stale Backup** | Syslog `BACKUP_FAILED` or `healthcheck-agropulse.sh` exit `2`/`3` | Check `/var/lock/agropulse-sqlite-backup.lock`, disk space, and S3 IAM permissions (`aws s3 cp`); re-run manual `backup-sqlite.sh` immediately and verify `.sha256` + test restore. |
| **5. Invalid Env Config at Startup** | `systemd` crashes immediately with `Production startup blocked: missing or unsafe configuration` | Inspect `/var/log/agropulse/backend-error.log` (reveals variable names only, e.g., `ALLOWED_ORIGINS`, `ADMIN_API_KEY`, `MARKET_DB_PATH`). Correct `/etc/agropulse/backend.env` and `systemctl restart`. |
| **6. Legacy Model Load Failure** | `/health` shows `"status": "degraded"`, `"model_loaded": false` (`database_ready: true`) | Check `MODEL_STORAGE_PATH` permissions (`ReadOnlyPaths=/var/lib/agropulse/models`) and verify SHA-256 of the three v2 `.joblib` files; note statistical forecasts (`/health/ready`) stay operational while `/predict` is degraded. |
| **7. Repeated App Crashes** | `StartLimitBurst=5` exceeded in `systemd` | `journalctl -u agropulse-backend -n 100`, verify Python venv + `MARKET_DB_PATH`, roll back cleanly with `deploy/rollback-release.sh.template <previous_commit>`. |
| **8. Excessive Forecast Latency** | Upstream `X-Process-Time > 1.5s` under concurrent traffic | Inspect CPU saturation & active concurrency; rate-limit abusive clients at Nginx (`limit_req_zone`); escalate to implement fingerprint-keyed per-series forecast result caching if traffic sustains `> 10` concurrent forecast users. |
