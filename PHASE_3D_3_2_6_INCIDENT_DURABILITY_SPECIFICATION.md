# AgroPulse-AI — Phase 3D.3.2.6: Secondary Incident Store Durability & Partial JSONL Recovery Specification

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Status:** **DESIGN SPECIFICATION ONLY** — Resolves audit findings `AUD-A2` and `AUD-A3`. Zero incident store implemented; zero production files edited; `IMPLEMENTATION_STATUS = IMPLEMENTATION_UNVERIFIED`; `FAOSTAT_INGESTION_STATUS = BLOCKED`.

---

## 1. Secondary JSONL Append & Durability Protocol (`AUD-A2`)

### A. Append Protocol
- **Encoding & Framing:** Strict UTF-8 JSONL containing **exactly one** serialized canonical 14-field JSON object per `\n`-terminated line (compact single-line serialization, no embedded raw newlines inside JSON strings).
- **Concurrency Control:** Every append acquires an exclusive cross-process advisory file lock (`msvcrt.locking` / OS lock or serialized single-writer queue) before writing.
- **Append-Only Open Semantics:** Open/create using `O_WRONLY | O_CREAT | O_APPEND` (never truncate or `w` overwrite); prior incident history must never be silently overwritten.
- **Write Completeness Verification:** Verify written byte count equals serialized UTF-8 byte length including `\n`; reject/fail cleanly on short write or `OSError`.

### B. Durability Protocol
1. Acquire exclusive writer lock.
2. Open/create fallback JSONL file via `O_WRONLY | O_CREAT | O_APPEND`.
3. Write one complete `\n`-terminated UTF-8 canonical 14-field JSON record (plus optionally separate `faostat_incident_dedup_state` entry if configured).
4. Flush Python user-space buffer (`f.flush()`).
5. Invoke `os.fsync(f.fileno())` on the file descriptor.
6. Synchronize the parent directory entry where supported by the operating system (`os.fsync(dir_fd)` on POSIX).
7. Verify error-free return from write, flush, and sync steps before reporting fallback persistence succeeded.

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
