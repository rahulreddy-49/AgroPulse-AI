# AgroPulse-AI — Phase 3D.3.2.6: Python Generator, File-Handle & Traceback Cleanup Specification

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Status:** **DESIGN SPECIFICATION ONLY** — Resolves audit finding `AUD-C1`. Zero production Python code modified; `IMPLEMENTATION_STATUS = IMPLEMENTATION_UNVERIFIED`; `FAOSTAT_INGESTION_STATUS = BLOCKED`.

---

## 1. Mandatory Cleanup & Commit Ordering (`Steps 1–9`)

When processing bounded partitions inside an isolated ephemeral workspace, future implementation MUST enforce this exact cleanup order **strictly prior to `DB_BEGIN_IMMEDIATE`**:

1. **Explicitly bind CSV iterator:** Never iterate an anonymous generator (`for row in gen():`); bind via `with contextlib.closing(stream_parse_csv_closing_handles(archive_path)) as row_iter:`.
2. **Deterministically close iterator on normal or interrupted exit:** `contextlib.closing` calls `row_iter.close()` immediately on loop break or exception, executing the generator's `finally:` block before leaving scope.
3. **Close ZIP and CSV file handles deterministically:** Ensure all file descriptors close **before** any Windows `os.unlink()` / `shutil.rmtree()` call (preventing `WinError 32` file-in-use sharing violations).
4. **Release `row` and `validated` record references cleanly:** Set `row = None`, `validated = None` inside loop and `finally:`.
5. **Sanitize exception information BEFORE logging/persisting:** Extract safe `type(exc).__name__` + mapped `error_code` without formatting raw CSV lines or `str(row)` dicts.
6. **Clear traceback frame references safely (`traceback.clear_frames()`):** Call inside `except` *after* building sanitized error code (catching `RuntimeError` if any frame in the traceback chain is still active; see limits in §3).
7. **Clear batch and temporary collections:** In `finally:`, run `approved_batch.clear()`, `blocked_audit_metadata.clear()`, set `manifest_payload = None`, and release local references (`del approved_batch, blocked_audit_metadata`).
8. **Verify temporary-directory cleanup:** Confirm `0` residual `.zip`/`.csv`/`.tmp`/-wal files remain (`cleanup_verified == True`).
9. **ONLY AFTER Step 8 passes:** Allow `DB_BEGIN_IMMEDIATE -> APPROVED_DATA_UPSERTS -> REVISION_AND_AUDIT_METADATA -> PARTITION_OUTCOME_UPDATE -> WATERMARK_UPDATE -> DB_COMMIT`.

> [!IMPORTANT]
> **Dual-Failure Non-Masking Rule:** If a parse/rights/DB exception occurred AND ephemeral cleanup subsequently fails, the handler MUST NOT mask the cleanup failure behind the original exception—and MUST NOT mask the original sanitized failure context! Preserve **BOTH** `sanitized_original_error_code` AND `cleanup_failure_code` in metadata-only incident reporting, and NEVER advance `source_watermarks`.

---

## 2. Behavior Across All Six Execution & Failure Paths

| Path | Generator & File Handles | In-Memory Collections (`approved_batch`, `blocked_audit_metadata`) | Ephemeral Files & DB Commit / Watermark |
|---|---|---|---|
| **A. Normal completion** | Closed cleanly via nested `contextlib.closing` / `with` BEFORE Step 8. | Released cleanly in `finally:` *after* `DB_COMMIT` completes. | Verified purged **BEFORE** `DB_BEGIN_IMMEDIATE`; data + watermark commit atomically in one SQLite tx. |
| **B. Parsing exception** | `row_iter.close()` runs on exit from `with contextlib.closing(...)`, releasing ZIP/CSV FDs *before* temp cleanup. | `traceback.clear_frames(exc.__traceback__)` + `finally:` clears `row`, `validated`, `approved_batch`, `blocked_audit_metadata`. | Ephemeral dir purged; `DB_BEGIN_IMMEDIATE` NEVER runs; sanitized error logged (plus cleanup failure if unlink fails). |
| **C. Rights evaluation exception** | Closed cleanly via `contextlib.closing` BEFORE temp unlink. | Cleared identically in `finally:` + traceback frames cleared. | Fail closed: zero DB commit, watermark unmoved, metadata-only incident recorded (Primary -> Secondary Fallback). |
| **D. Cleanup verification failure** | Handles already closed prior to unlink check. | Cleared immediately in `finally:` before returning `COMPLIANCE_FAILURE`. | `DB_BEGIN_IMMEDIATE` **NEVER starts**; watermark unmoved; metadata-only incident + dataset halt active. |
| **E. Final database transaction failure** | Already closed & purged in Steps 2–8 cleanly. | `finally:` clears `approved_batch`, `blocked_audit_metadata`, `manifest_payload` after `ROLLBACK`. | SQLite `ROLLBACK` leaves BOTH approved data & watermark unchanged; sanitized DB failure logged; partition retryable. |
| **F. Process interruption & restart recovery** | OS reclaims process FDs on kill; main DB uncommitted (`0` partial rows). | Ephemeral heap lost with process. | Next startup **Orphan Ephemeral Sweep** detects leftover temp archives/dirs, cleans safely, logs `CRASH_RECOVERY_ORPHAN_ARTIFACT` (Primary -> Fallback), halts until operator resolves. |

---

## 3. Honest Limitations of `traceback.clear_frames()` & Python Memory Release

1. `traceback.clear_frames(tb)` clears local-variable references stored in non-running traceback frame objects (`frame.clear()`), raising `RuntimeError` on frames still executing — so it can clear frames from caught sub-calls inside `except:` before re-raising, **not** the active top handler frame while still inside it.
2. Clearing Python references (`row_iter.close()`, `.clear()`, `del`, `traceback.clear_frames()`, `gc.collect()`) drops CPython object references so objects become unreachable for garbage collection; **it does NOT cryptographically zeroize physical RAM, Python allocator arenas, immutable `str`/`bytes` memory, OS filesystem page caches, swapfiles, or SSD flash wear-leveling blocks**.
3. Upstream Dataset-Level blocking (`Step A`) remains the primary defense against ever pulling unauthorized data into process memory.
