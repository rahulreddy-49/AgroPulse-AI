# AgroPulse-AI — Phase 3D.3.2.6: Python Generator, File-Handle & Traceback Cleanup Specification

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Status:** **DESIGN SPECIFICATION ONLY (Synchronized with Phase 3D.3.2.7)** — Resolves audit finding `AUD-C1`. **Notice:** The sequence below is a normative design requirement ONLY, NOT evidence of production implementation. Zero production Python code modified; `IMPLEMENTATION_STATUS = IMPLEMENTATION_UNVERIFIED`; `FAOSTAT_INGESTION_STATUS = BLOCKED`.

---

## 1. Mandatory 13-Stage Cleanup & Atomic Commit Sequence (`GENERATOR_CLOSE` -> `DB_COMMIT`)

Normative symbolic sequence enforced strictly before any production implementation may enter `DB_BEGIN_IMMEDIATE`:

```text
GENERATOR_CLOSE
-> ZIP_CSV_HANDLES_CLOSE
-> TEMPORARY_REFERENCES_RELEASE
-> EXCEPTION_METADATA_SANITIZE
-> TRACEBACK_FRAME_CLEANUP_WHERE_SAFE
-> TEMP_DIRECTORY_CLEANUP
-> CLEANUP_VERIFIED
-> DB_BEGIN_IMMEDIATE
-> APPROVED_DATA_UPSERTS
-> REVISION_AND_AUDIT_METADATA
-> PARTITION_OUTCOME_UPDATE
-> WATERMARK_UPDATE
-> DB_COMMIT
```

When processing bounded partitions inside an isolated ephemeral workspace, future implementation MUST enforce this exact order cleanly across all paths:

1. **`GENERATOR_CLOSE` (`contextlib.closing`):** Never iterate an anonymous generator (`for row in gen():`); bind via `with contextlib.closing(stream_parse_csv_closing_handles(archive_path)) as row_iter:` so normal exit, `break`, or exception executes `row_iter.close()` deterministically before leaving scope.
2. **`ZIP_CSV_HANDLES_CLOSE`:** Close all ZIP and CSV file descriptors **strictly before** any Windows `os.unlink()` / `shutil.rmtree()` call (preventing `WinError 32` file-in-use sharing violations).
3. **`TEMPORARY_REFERENCES_RELEASE`:** Set `row = None`, `validated = None`, `manifest_payload = None`, clear `approved_batch.clear()` and `blocked_audit_metadata.clear()`, and `del` collection references in `finally:`.
4. **`EXCEPTION_METADATA_SANITIZE`:** Extract safe `type(exc).__name__` + mapped `error_code` strictly without formatting raw CSV lines, `str(row)` dicts, or API credentials.
5. **`TRACEBACK_FRAME_CLEANUP_WHERE_SAFE`:** Call `traceback.clear_frames(exc.__traceback__)` inside `except` *after* sanitized error mapping (safely catching `RuntimeError` if any frame in the chain is still executing; see §3).
6. **`TEMP_DIRECTORY_CLEANUP`:** Recursively purge `.zip`, `.csv`, `.tmp`, and ephemeral `-wal`/`-journal` files and `ephemeral_dir` after handles are closed.
7. **`CLEANUP_VERIFIED`:** Assert `0` residual temporary artifacts remain (`cleanup_verified == True`).
8. **`DB_BEGIN_IMMEDIATE` -> `APPROVED_DATA_UPSERTS` -> `REVISION_AND_AUDIT_METADATA` -> `PARTITION_OUTCOME_UPDATE` -> `WATERMARK_UPDATE` -> `DB_COMMIT`:** Execute ONLY AFTER `CLEANUP_VERIFIED == True` inside one atomic SQLite transaction (rollback leaves BOTH data and watermark unchanged; `cleanup_verified == False` skips `DB_BEGIN_IMMEDIATE` completely).

> [!IMPORTANT]
> **Dual-Failure Non-Masking Rule:** If a parse/rights/DB exception occurred AND ephemeral cleanup subsequently fails, the handler MUST NOT mask the cleanup failure behind the original exception—and MUST NOT mask the original sanitized failure context! Preserve **BOTH** `sanitized_original_error_code` AND `cleanup_failure_code` in metadata-only incident reporting, and NEVER advance `source_watermarks`.

---

## 2. Behavior Across All Six Execution & Failure Paths

| Path | Generator & File Handles | In-Memory Collections (`approved_batch`, `blocked_audit_metadata`) | Ephemeral Files & DB Commit / Watermark |
|---|---|---|---|
| **A. Normal completion** | Closed cleanly via nested `contextlib.closing` / `with` BEFORE `DB_BEGIN_IMMEDIATE` (Step 8). | Released cleanly in `finally:` *after* `DB_COMMIT` completes. | Verified purged **BEFORE** `DB_BEGIN_IMMEDIATE`; data + watermark commit atomically in one SQLite tx. |
| **B. Parsing exception** | `row_iter.close()` runs on exit from `with contextlib.closing(...)`, releasing ZIP/CSV FDs *before* temp cleanup. | `traceback.clear_frames(exc.__traceback__)` + `finally:` clears `row`, `validated`, `approved_batch`, `blocked_audit_metadata`. | Ephemeral dir purged; `DB_BEGIN_IMMEDIATE` NEVER runs; sanitized error logged (plus cleanup failure if unlink fails). |
| **C. Rights evaluation exception** | Closed cleanly via `contextlib.closing` BEFORE temp unlink. | Cleared identically in `finally:` + traceback frames cleared. | Fail closed: zero DB commit, watermark unmoved, metadata-only incident recorded (Primary -> Secondary Fallback). |
| **D. Cleanup verification failure** | Handles already closed prior to unlink check. | Cleared immediately in `finally:` before returning `COMPLIANCE_FAILURE`. | `DB_BEGIN_IMMEDIATE` **NEVER starts**; watermark unmoved; metadata-only incident + dataset halt active. |
| **E. Final database transaction failure** | Already closed & purged in Steps 1–7 (`GENERATOR_CLOSE` through `CLEANUP_VERIFIED`) cleanly. | `finally:` clears `approved_batch`, `blocked_audit_metadata`, `manifest_payload` after `ROLLBACK`. | SQLite `ROLLBACK` leaves BOTH approved data & watermark unchanged; sanitized DB failure logged; partition retryable. |
| **F. Process interruption & restart recovery** | OS reclaims process FDs on kill; main DB uncommitted (`0` partial rows). | Ephemeral heap lost with process. | Next startup **Orphan Ephemeral Sweep** detects leftover temp archives/dirs, cleans safely, logs `CRASH_RECOVERY_ORPHAN_ARTIFACT` (Primary -> Fallback), halts until operator resolves. |

---

## 3. Honest Limitations of `traceback.clear_frames()` & Python Memory Release

1. `traceback.clear_frames(tb)` clears local-variable references stored in non-running traceback frame objects (`frame.clear()`), raising `RuntimeError` on frames still executing — so it can clear frames from caught sub-calls inside `except:` before re-raising, **not** the active top handler frame while still inside it.
2. Clearing Python references (`row_iter.close()`, `.clear()`, `del`, `traceback.clear_frames()`, `gc.collect()`) drops CPython object references so objects become unreachable for garbage collection; **it does NOT cryptographically zeroize physical RAM, Python allocator arenas, immutable `str`/`bytes` memory, OS filesystem page caches, swapfiles, or SSD flash wear-leveling blocks**.
3. Upstream Dataset-Level blocking (`Step A`) remains the primary defense against ever pulling unauthorized data into process memory.
