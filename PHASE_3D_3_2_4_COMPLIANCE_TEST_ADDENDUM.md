# AgroPulse-AI — Phase 3D.3.2.4: Compliance Verification Test Addendum

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Execution Status:** **NOT YET EXECUTED (`DESIGN SPECIFICATION ONLY`)**  
**Test Data Policy:** All fixtures described below use **SYNTHETIC dummy values only** (zero live FAOSTAT downloads or real third-party proprietary series).

---

## 1. Locked Atomic Ordering Verification (`COMP-11I` Synchronized Rule — `NOT YET EXECUTED`)

- **Monotonic Event Assertion:** Spy execution trace MUST verify:
  `CLEANUP_VERIFIED < DB_BEGIN_IMMEDIATE < APPROVED_DATA_UPSERTS < WATERMARK_UPDATE < DB_COMMIT`
- **Additional Required Transaction Checks (`COMP-11I` + `COMP-11H`):**
  1. Approved data and watermark commit atomically inside ONE SQLite `BEGIN IMMEDIATE ... COMMIT` transaction.
  2. Simulated rollback after `APPROVED_DATA_UPSERTS` leaves BOTH approved target tables AND `source_watermarks` completely unchanged (`watermark_before == watermark_after`) and partition state retryable.
  3. Zero `UPDATE source_watermarks` statements may execute outside an active `DB_BEGIN_IMMEDIATE` ingestion transaction.

---

## 2. Incident Durability & Fallback Tests (`INC-01`–`INC-06` — `NOT YET EXECUTED`)

| Test ID | Scenario | Setup (Synthetic / Mocked) | Expected Behavior & Fail-Closed Guarantee | Status |
|---|---|---|---|---|
| **`INC-01`** | Primary SQLite incident sink unavailable, secondary fallback succeeds | Mock `OperationalError: database is locked` on primary `faostat_compliance_incidents`; isolated fallback JSONL sink writable | Primary failure caught cleanly; exact 14-field metadata incident written & flushed to secondary fallback; dataset halted; `0` watermark advance; `0` source values written | `NOT_YET_EXECUTED` |
| **`INC-02`** | Primary AND secondary sinks BOTH unavailable | Mock lock/`ENOSPC` on both primary SQLite sink AND secondary JSONL fallback | System does **NOT** claim incident recorded; keeps dataset halted; does **NOT** resume or advance watermark; returns explicit **`INCIDENT_PERSISTENCE_FAILURE`** requiring operator investigation | `NOT_YET_EXECUTED` |
| **`INC-03`** | Duplicate incident events for same `(dataset_code, run, partition, type, error)` | Emit identical cleanup-failure metadata twice on retry | Deterministic dedup key preserves history via `first_seen_utc`, updates `last_seen_utc`, increments `occurrence_count = 2` without silent loss | `NOT_YET_EXECUTED` |
| **`INC-04`** | Process restart while incident remains unresolved | Persist `OPEN` incident in primary or secondary sink; restart ingestion orchestrator | Startup preflight checks BOTH sinks, detects unresolved incident / `INCIDENT_PERSISTENCE_FAILURE` lock, aborts ingestion with `COMPLIANCE_HALT_ACTIVE` (`0` downloads) | `NOT_YET_EXECUTED` |
| **`INC-05`** | Operator recovery after successful persistence & fallback reconciliation | Unresolved fallback incident exists alongside recovered primary SQLite sink | Operator reconciles fallback entry into primary cleanly (zero lost incident history), cleans artifacts, sets `operator_acknowledgement_status` & `RESOLVED`, unlocking next run | `NOT_YET_EXECUTED` |
| **`INC-06`** | Sanitization of incident metadata across both sinks | Force exception whose raw traceback contains synthetic secret token/CSV price `'98765.4321'` & API token | Both primary & fallback records enforce strict 14-field allowlist; raw CSV, prices, quantities, archives, Base64/Hex, unredacted tracebacks, and API keys are completely absent | `NOT_YET_EXECUTED` |

---

## 3. Deterministic In-Memory Reference Cleanup Tests (`MEM-01`–`MEM-05` — `NOT YET EXECUTED`)

*Note: Tests assert that program collection/handle references are cleared and released cleanly via `try/except/finally`, while respecting honest limitations (Python `del`/`.clear()`/`gc` do not claim cryptographic erasure of OS page caches or SSD flash).*

| Test ID | Controlled Exit / Failure Path | Setup | Expected Cleanup & State Outcome | Status |
|---|---|---|---|---|
| **`MEM-01`** | Parsing exception after several accepted records | Synthetic mixed CSV with `5` valid rows followed by malformed CSV row at line `6` | Handles closed cleanly; `approved_batch` (`len == 0` / cleared) and `blocked_audit_metadata` cleared; ephemeral dir purged; `0` DB commits or watermark advances | `NOT_YET_EXECUTED` |
| **`MEM-02`** | Record-rights evaluator exception after several accepted records | Mock exception inside `evaluate_record_rights_gate()` on row `4` | Fails closed in `except`/`finally`; handles closed; `approved_batch` & `blocked_audit_metadata` cleared; ephemeral dir purged; `0` watermark advances | `NOT_YET_EXECUTED` |
| **`MEM-03`** | Cleanup verification failure with populated collections | `10` authorized rows in `approved_batch` + `4` metadata rows in `blocked_audit_metadata`; mock `unlink` `PermissionError` | `approved_batch` & `blocked_audit_metadata` cleared in cleanup failure / `finally`; `DB_BEGIN_IMMEDIATE` NEVER runs; subsequent partitions halted; metadata incident recorded | `NOT_YET_EXECUTED` |
| **`MEM-04`** | Final DB transaction failure after successful cleanup | Cleanup passes (`CLEANUP_VERIFIED == True`); inject SQLite constraint error inside Step `J` | Transaction rolls back (`BOTH` data & watermark unchanged); `finally:` clears `approved_batch` & `blocked_audit_metadata` & drops local refs; partition stays retryable | `NOT_YET_EXECUTED` |
| **`MEM-05`** | Reference cleanup verification on all controlled exits | Run weakref / spy wrapper check across normal exit, idempotent skip exit, blocked gate exit, and exception exits | Zero lingering live list references to `approved_batch`, `blocked_audit_metadata`, `row`, or open zip/CSV descriptors after function exit | `NOT_YET_EXECUTED` |

---

## 4. Expanded Multi-Representation `COMP-02` Content Scanning Tests (`COMP-02A`–`COMP-02H` — `NOT YET EXECUTED`)

**Honest Defense-in-Depth Limitations:**
1. *No content scanner can prove the absence of every conceivable transformed, obfuscated, or encrypted representation.*
2. *Strict prevention via allowlisted filtered manifest writes and absolute prohibition of raw archive persistence remains the primary control.*
3. *Scanning serves strictly as defense-in-depth verification — NEVER as legal authorization to handle restricted archives.*

| Sub-Test ID | Representation Inspected (Synthetic Dummy Fixture Only) | Expected Result & Rejection Behavior | Status |
|---|---|---|---|
| **`COMP-02A`** | Plain-text JSON / CSV prohibited payload (`Flag='X'` or dummy synthetic numeric value `'SYNTH_99901'`) | Scanner detects CSV/plain-text prohibited pattern -> payload write rejected (`BLOCKED`), `0` rows persisted. | `NOT_YET_EXECUTED` |
| **`COMP-02B`** | ZIP archive signature (`PK\x03\x04`) & ZIP-compressed synthetic mixed CSV | Magic-byte + ZIP decompression probe detects compressed prohibited CSV inside `raw_payload`/temp artifact -> rejected. | `NOT_YET_EXECUTED` |
| **`COMP-02C`** | GZIP-compressed (`\x1f\x8b`) synthetic mixed CSV payload | Magic-byte + GZIP decompression probe flags prohibited compressed payload -> fail-closed rejection. | `NOT_YET_EXECUTED` |
| **`COMP-02D`** | Base64-encoded synthetic prohibited CSV / value (`base64('X,SYNTH_99901')`) | Bounded Base64 decode scanner identifies encoded prohibited markers/values -> payload write rejected. | `NOT_YET_EXECUTED` |
| **`COMP-02E`** | Hex-encoded synthetic prohibited CSV / value (`'582c53594e54485f3939393031'`) | Bounded Hex decode scanner identifies prohibited serialized sequence -> payload write rejected. | `NOT_YET_EXECUTED` |
| **`COMP-02F`** | Nested serialized JSON string / simulated debug error traceback containing prohibited row | Recursive JSON walker + traceback scanner inspects nested keys/strings and rejects serialized prohibited values. | `NOT_YET_EXECUTED` |
| **`COMP-02G`** | Clean allowlisted JSON filtered manifest (`{"dataset_code":"QCL","approved_count":15,"restricted_skipped":4,"schema_version":"v1"}`) | Scanner passes cleanly; manifest metadata persists cleanly (`0` prohibited representations). | `NOT_YET_EXECUTED` |
| **`COMP-02H`** | Malformed / corrupt binary or scanner exception | Scanner fails closed on decode/internal error (`SCANNER_ERROR_FAIL_CLOSED`), refusing persistence & advancing zero watermarks. | `NOT_YET_EXECUTED` |
