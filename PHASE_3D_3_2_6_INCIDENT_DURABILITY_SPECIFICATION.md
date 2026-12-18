# AgroPulse-AI — Phase 3D.3.2.6: Secondary Incident Store Durability & Partial JSONL Recovery Specification

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Status:** **DESIGN SPECIFICATION ONLY (Synchronized with Phase 3D.3.2.7)** — Resolves audit findings `AUD-A2` and `AUD-A3`, tightened by [`PHASE_3D_3_2_7_JSONL_FAILURE_AND_RECOVERY_SPECIFICATION.md`](./PHASE_3D_3_2_7_JSONL_FAILURE_AND_RECOVERY_SPECIFICATION.md). Zero incident store implemented; zero production files edited; `IMPLEMENTATION_STATUS = IMPLEMENTATION_UNVERIFIED`; `FAOSTAT_INGESTION_STATUS = BLOCKED`.

---

## 1. Secondary JSONL Append & Durability Protocol (`AUD-A2`, Synchronized with Phase 3D.3.2.7)

### A. Append Protocol & Pre-Write Validation
- **Encoding & Framing:** Strict UTF-8 JSONL containing **exactly one** serialized canonical 14-field JSON object per `\n`-terminated line (compact single-line serialization, zero embedded raw newlines inside JSON strings). Conceptual `faostat_incident_dedup_state` lives strictly in its own separate SQLite table or separate JSONL dedup side-index (never merged into canonical 14-field lines).
- **Deterministic Record Bound & Validation:** Enforce `MAX_INCIDENT_RECORD_BYTES = 4096` (UTF-8 serialized bytes including `\n`), exact 14-field key validation, zero-source-value/credential sanitization, unique `incident_id`, and `dedup_key` computation strictly prior to persistence.
- **Concurrency Control:** Every append acquires an exclusive cross-process advisory file lock (`msvcrt.locking` / OS lock or serialized single-writer queue, bounded timeout `LOCK_TIMEOUT_SECONDS = 10.0`) before writing and releases it across all exit paths.
- **Append-Only Open Semantics:** Open/create using `O_WRONLY | O_CREAT | O_APPEND` (never truncate or `w` overwrite); prior incident history must never be silently overwritten.
- **Partial-Write Loop & Failure Rules:** A single `write()`, `O_APPEND`, or file lock **does NOT independently guarantee** complete record atomicity or durability across every filesystem/hardware stack. Short writes (`0 < n < len(remaining)`) advance by exact unwritten slice while the stream remains valid; **zero-byte writes (`n == 0`) and `OSError` failures abort immediately** as persistence failures (`NEVER` claimed durable).

### B. 12-Step Serialized Durability Protocol
1. Acquire exclusive cross-process lock (timeout -> fail cleanly without unlocked write).
2. Serialize and validate the complete sanitized 14-field JSON record (`<= 4096` UTF-8 bytes, `\n`-terminated).
3. Encode complete `\n`-terminated frame as UTF-8 bytes.
4. Open/create fallback JSONL file via `O_WRONLY | O_CREAT | O_APPEND`.
5. Execute partial-write-safe write loop over the UTF-8 byte buffer (`remaining = remaining[n:]` only while valid and `n > 0`).
6. Abort immediately on zero-byte write (`n == 0`) or I/O error (`ENOSPC`, `EACCES`, `EIO`).
7. Flush Python user-space buffer (`f.flush()`) when buffered I/O is used.
8. Invoke `os.fsync(f.fileno())` on the file descriptor.
9. Synchronize the parent directory entry where supported by the operating system (`os.fsync(dir_fd)` on POSIX).
10. Verify error-free return from write, flush, and sync milestones before reporting `secondary_persisted = True` (never claim durability on `.write()` or `.flush()` alone).
11. Release cross-process lock unconditionally in `finally:`.
12. Note the 4 distinct verification levels: application `write()`, buffer `.flush()`, OS sync request (`os.fsync()`/dir-sync), and startup reconciliation.

> [!NOTE]
> **Hardware, Filesystem & Windows Limitations:** Calling `fsync()` substantially lowers crash loss risk but **does NOT establish an absolute guarantee** against volatile disk-controller write caches, driver firmware reordering, power loss mid-sector write, or filesystem corruption. Specifically on **Windows (NTFS/SMB)**: (1) Python `os.open()` on a directory for parent-directory `fsync` is unsupported (`PermissionError` / `EBADF`), and (2) storing primary SQLite and a fallback JSONL file on the **same drive letter (`C:`)** does NOT provide independent failure domains during disk-full (`ENOSPC`) or controller faults.

### C. Storage Independence
- **Primary Sink:** Conceptual `faostat_compliance_incidents` SQLite store using an independent autocommit connection (zero shared transaction with main ingestion).
- **Preferred Secondary Arrangement:**
  1. Separate physical storage volume / independent mount point where available; **OR**
  2. Independently managed remote sanitized metadata incident/alert endpoint accepting ONLY the canonical 14-field payload (NEVER transmitting source values, raw CSVs, or API credentials).

### D. Failure Behavior
- If primary persistence fails: attempt secondary persistence and verify the actual secondary write result.
- If **BOTH** primary and secondary persistence fail -> return **`INCIDENT_PERSISTENCE_FAILURE`**:
  - Halt the dataset;
  - Do **NOT** resume ingestion;
  - Do **NOT** advance `source_watermarks`;
  - Do **NOT** claim that an incident was durably recorded;
  - Require explicit operator investigation and reconciliation before unlocking.

---

## 2. Startup Partial / Corrupted JSONL Recovery (`AUD-A3`)

On startup preflight, before any download or ingestion partition executes, scan BOTH primary SQLite and secondary JSONL fallback under lock:

| Case | Startup Condition Observed | Required System Action | Target States |
|---|---|---|---|
| **A** | **Valid newline-terminated JSONL record** | Parse JSON cleanly, verify schema against 14-field allowlist, and reconcile into recovery state (halting if `resolution_status != 'RESOLVED'`). | Normal / `COMPLIANCE_HALT_ACTIVE` if unresolved |
| **B** | **Final record missing trailing `\n`** | Treat as interrupted partial write; fail closed immediately; never assume the file is clean. | `CORRUPT_FALLBACK_RECORD_DETECTED` + `COMPLIANCE_HALT_ACTIVE` |
| **C** | **Invalid JSON syntax in final record** | Detect trailing corruption (`JSONDecodeError`); fail closed; preserve all prior valid lines untouched. | `CORRUPT_FALLBACK_RECORD_DETECTED` + `COMPLIANCE_HALT_ACTIVE` |
| **D** | **Corruption in a middle record** | Preserve ALL prior and subsequent valid newline-terminated lines; do **NOT** silently skip or drop corrupt lines; halt affected dataset. | `CORRUPT_FALLBACK_RECORD_DETECTED` + `COMPLIANCE_HALT_ACTIVE` |
| **E** | **Empty file (`0` bytes)** | Accept as empty incident journal **ONLY** if independent startup state confirms no active crashed `RUNNING` runs or orphan temp dirs exist; otherwise halt (`COMPLIANCE_HALT_ACTIVE`). | Verified empty vs. `COMPLIANCE_HALT_ACTIVE` |
| **F** | **File unavailable, deleted unexpectedly, or unreadable** | Never infer `"zero incidents exist"`; fail closed immediately until operator reconciles storage access. | `COMPLIANCE_HALT_ACTIVE` |

### Safe Quarantine of Incomplete Fragments (Zero Sensitive Data Rule)
- If a torn or malformed JSONL line is detected (`Cases B, C, D`), move/quarantine ONLY structural diagnostics (`line_number`, `byte_offset`, `byte_length`, `fragment_sha256`, `recovery_status = 'CORRUPT_FALLBACK_RECORD_DETECTED'`, `detected_at_utc`) — **NEVER copy raw fragment text or potentially sensitive payload content into application logs, SQLite quarantine records, or alerts**.
