# AgroPulse-AI — Phase 3D.3.2.7: JSONL Append, Partial-Write & Primary/Secondary Failure Recovery Specification

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Base Commit:** `cb604a97cc9e600128732d6c75cc3da6f4b76f5e` (`main`)  
**Status:** **DESIGN SPECIFICATION ONLY (`IMPLEMENTATION_UNVERIFIED`)** — Zero production JSONL store, incident store, or compliance gates implemented; `LEGAL_APPROVAL_STATUS = NOT_GRANTED`; `FAOSTAT_INGESTION_STATUS = BLOCKED`.

---

## 1. JSONL Record Framing & Pre-Write Validation (Correction A & C)

1. **Strict Single-Record Framing:** Each JSONL line represents **one** canonical incident metadata payload using UTF-8 encoding (`ensure_ascii=False`), compacted to single-line JSON with **one trailing `\n`** (no embedded unescaped `\n` or `\r` inside string values).
2. **Exact 14-Field Allowlist (`additional_fields_permitted_in_canonical_payload = false`):**
   `incident_id`, `incident_type`, `dataset_code`, `import_run_id`, `partition_identifier`, `timestamp_utc`, `failure_category`, `error_code`, `cleanup_outcome`, `process_state`, `watermark_state`, `policy_version_hash`, `resolution_status`, `operator_acknowledgement_status`.
3. **Deduplication Key & Separate Index (`faostat_incident_dedup_state`):**
   - Logical deduplication key: `dedup_key = sha256(dataset_code | import_run_id | partition_identifier | incident_type | error_code)`.
   - `faostat_incident_dedup_state` (`dedup_key`, `first_seen_utc`, `last_seen_utc`, `occurrence_count`, `RETENTION_POLICY_PENDING`) resides strictly in its own separate SQLite table or separate JSONL side-index — **never added as extra keys inside canonical 14-field JSONL records**.
4. **Zero-Source-Value & Credential Ban:** Strictly prohibits raw CSV rows, numeric `Value`/price/quantity fields, original ZIP/CSV bytes, Base64/Hex/reversible encodings, encrypted source blobs, unredacted exception tracebacks containing source records, and API credentials/tokens.
5. **Deterministic Size Bound & Pre-Write Validation:** Enforce `MAX_INCIDENT_RECORD_BYTES = 4096` (UTF-8 serialized byte length including trailing `\n`). Before any write syscall, validate schema keys (`set(payload) == 14 canonical keys`), run the zero-source-value sanitizer, verify `incident_id` uniqueness, compute `dedup_key`, and confirm `0 < len(encoded_bytes) <= 4096`. Exceeding `4096` bytes triggers error-code compaction (`error_code` truncated safely without losing code identity); if still oversized or invalid, fail closed cleanly without writing raw unvalidated text.

---

## 2. Serialized 12-Step Append Protocol & Limitations

> [!IMPORTANT]
> A single `write()` syscall, `O_APPEND` open mode, or OS file lock **does NOT independently guarantee** complete record atomicity or durability across all filesystems, virtualized drivers, network mounts, and storage hardware.

Every secondary JSONL write MUST follow this exact 12-step serialized sequence:

1. **Acquire cross-process exclusive lock** (bounded wait up to `LOCK_TIMEOUT_SECONDS = 10.0`; timeout raises explicit lock failure and NEVER writes unlocked).
2. **Serialize complete sanitized 14-field record** cleanly in memory and validate keys + `<= 4096`-byte bound (`\n`-terminated).
3. **Encode complete payload as UTF-8 bytes** (`frame_bytes`).
4. **Open/create target via `O_WRONLY | O_CREAT | O_APPEND`** and write inside a bounded byte-offset loop (`written_total = 0`, at most `len(frame_bytes) <= 4096` write calls because each valid step advances `n >= 1` byte).
5. **Handle partial writes explicitly:** If a write call writes `0 < n < len(remaining)` bytes, slice `remaining = remaining[n:]` and continue writing ONLY the unwritten suffix while the stream/operation remains valid and `n > 0`.
6. **Continue only while valid:** Re-verify total cumulative bytes written never exceeds `len(frame_bytes)` (`<= 4096` bytes).
7. **Treat zero-byte writes and I/O errors as failures:** If `write()` returns `0` (`short-circuit zero-byte stall`) or raises `OSError` (`ENOSPC`, `EACCES`, `EIO`), abort immediately and treat the record as **not durably persisted** (requiring startup torn-tail scan).
8. **Flush user-space buffers** if any buffered wrapper (`io.BufferedWriter` / `f.flush()`) is used.
9. **Request device synchronization (`os.fsync(fd)`)** on the open file descriptor.
10. **Request parent-directory synchronization** where supported (`os.fsync(dir_fd)` on POSIX; note Windows/NTFS limitation in §4).
11. **Verify return status of write + flush + sync steps** strictly before setting `secondary_persisted = True`.
12. **Release cross-process lock unconditionally in `finally:`** across every normal, partial-write, timeout, and OS-error exit path.

---

## 3. Partial-Write & I/O Error Handling Matrix

| Condition | Exact Required Runtime Behavior | Persistence Outcome Claimed |
|---|---|---|
| **Short write (`0 < n < len(remaining)`)** | Loop writing remaining slice `remaining[n:]` under lock; if completion + `fsync` succeed, count bytes match; if tail interrupts mid-loop, treat journal tail as torn (`INCIDENT_PERSISTENCE_FAILURE` if primary failed). | Claim persisted **only** after 100% bytes + flush + sync succeed |
| **Zero-byte write (`n == 0`)** | Treat immediately as I/O failure (`OSError`), release lock, never retry indefinitely in tight loop; trigger `INCIDENT_PERSISTENCE_FAILURE` when primary failed. | **NEVER** claimed persisted |
| **Disk full (`ENOSPC`)** | Abort append cleanly, release lock, freeze dataset watermark, trigger `INCIDENT_PERSISTENCE_FAILURE` if primary unavailable. | **NEVER** claimed persisted |
| **Permission error (`EACCES` / `EPERM`)** | Fail closed immediately, emit `INCIDENT_PERSISTENCE_FAILURE` if primary unavailable, require operator ACL remediation. | **NEVER** claimed persisted |
| **Lock acquisition timeout** | Never force-unlock or bypass lock; abort append cleanly and trigger `INCIDENT_PERSISTENCE_FAILURE` when primary failed. | **NEVER** claimed persisted |
| **Process kill (`SIGKILL`) mid-append** | Next startup preflight reads final incomplete/non-`\n`-terminated line (`Cases B/C`), emits `CORRUPT_FALLBACK_RECORD_DETECTED` + `COMPLIANCE_HALT_ACTIVE`. | Reconciled fail-closed on restart |
| **`os.fsync()` failure** | Do **NOT** treat Python `.flush()` as durable; fail closed and return `INCIDENT_PERSISTENCE_FAILURE` when primary failed. | **NEVER** claimed persisted |
| **Parent-dir sync failure** | On POSIX: fail closed if `os.fsync(dir_fd)` raises `OSError` (new file creation directory entry un-synced). On Windows NTFS: explicitly log platform caveat (`os.open(dir)` unsupported) and disallow treating un-synced same-volume files as independent guarantees. | Honest OS capability boundary reported |

---

## 4. Durability Milestones vs. OS / Hardware Limitations

Design documents and future audits MUST keep these **four distinct states** strictly separate:

1. **Application Write Completed (`write()`):** Bytes handed from Python to the OS/runtime write path (NOT crash-safe against process crash if buffered or controller-cached).
2. **Buffer Flushed (`f.flush()`):** Python user-space buffer handed to OS kernel page cache (NOT power-loss safe).
3. **OS Synchronization Requested (`os.fsync()` / POSIX `dir_fd` sync):** Kernel instructed to flush modified file pages (and directory entries where OS supports) to device — still bounded by disk write-cache policies, virtualized storage hypervisors, NTFS directory-sync limitations, and controller firmware reordering.
4. **Startup Reconciliation Verified:** Independent startup scan confirmed valid UTF-8, `\n` framing, strict 14-field JSON schema, zero corrupt lines, and consistent state between primary SQLite and secondary JSONL before allowing any dataset activity.

---

## 5. Storage Topology Failure-Domain Classification (Correction B)

Two files on the same disk or volume (`C:\AgroPulseAI\...`) are **NEVER** independent failure domains (shared `ENOSPC`, controller fault, volume unmount, and filesystem corruption).

| Topology Tier | Independent from Primary SQLite `ENOSPC`? | Independent from Volume / Controller Fault? | Classification in Spec |
|---|---|---|---|
| **1. Separate file (same dir)** | No | No | Non-independent local convenience fallback only |
| **2. Separate directory (same volume)** | No (unless per-dir quota) | No | Non-independent same-volume path |
| **3. Separate volume / partition** | Yes (separate FS free blocks) | Partial (shared disk hardware if same physical drive) | Partial storage-quota separation |
| **4. Separate physical device / independent SAN mount** | Yes | Yes (for local controller/drive failures, subject to host OS availability) | **Approved Local Independent Failure Domain** |
| **5. Independent remote sanitized incident endpoint** | Yes | Yes (independent host/power/disk; sends strictly canonical 14-field JSON, zero source values/keys) | **Approved Remote Independent Failure Domain** |

---

## 6. Primary / Secondary Failure & Startup Reconciliation Cases (`A–I`)

| Case | Scenario | Mandatory System Behavior |
|---|---|---|
| **A. Primary success** | Dedicated autocommit SQLite incident store commits cleanly. | Primary persisted; normal dataset halt/resolution rules enforced. |
| **B. Primary fail + Secondary success** | Primary locked/`ENOSPC`/unreadable; secondary appends + syncs cleanly. | Dataset halted immediately (`0` watermark advance); startup reconciles secondary -> primary before unlock. |
| **C. Primary fail + Secondary fail** | Both primary SQLite and secondary JSONL/remote sink fail. | Return explicit **`INCIDENT_PERSISTENCE_FAILURE`**; fail closed; halt dataset; **0** ingestion resume; **0** watermark advance; **0** false persistence claim; require operator investigation + reconciliation + acknowledgement. |
| **D. Secondary partial write** | Secondary `write()` stalls (`0` bytes) or leaves non-`\n`/broken tail on crash. | Never marked persisted; triggers `INCIDENT_PERSISTENCE_FAILURE` online or `CORRUPT_FALLBACK_RECORD_DETECTED` + `COMPLIANCE_HALT_ACTIVE` at startup. |
| **E. Secondary `fsync` failure** | Write succeeds into OS cache, `os.fsync()` fails. | Do NOT report durable success; emit `INCIDENT_PERSISTENCE_FAILURE` if primary unavailable; halt dataset. |
| **F. Restart with unavailable primary** | Primary SQLite DB corrupt/missing/unreadable on startup, secondary readable. | Fail closed into `COMPLIANCE_HALT_ACTIVE`; scan secondary JSONL cleanly; refuse ingestion until primary restored & reconciled. |
| **G. Restart with unavailable secondary** | Secondary JSONL missing permissions (`EACCES`) or unmounted while fallback flag/orphan/uncertain run exists. | Never infer `"zero incidents exist"`; fail closed into **`COMPLIANCE_HALT_ACTIVE`** until secondary availability & logs are verified. |
| **H. Both journals unavailable** | Neither primary SQLite nor secondary JSONL/remote can be read on startup. | Startup defaults to **`COMPLIANCE_HALT_ACTIVE` + `INCIDENT_PERSISTENCE_FAILURE`** with `0` downloads, `0` DB writes, `0` watermark advances. |
| **I. Conflicting incident records on reconciliation** | Primary and secondary contain differing records for same `incident_id` or `dedup_key` (e.g., `RESOLVED` vs `OPEN`, differing `error_code`). | Preserve **both** records without overwriting either; keep dataset halted (`COMPLIANCE_HALT_ACTIVE`); flag **`INCIDENT_RECONCILIATION_CONFLICT`** for operator investigation & explicit sign-off. |

### Startup-Default Fail-Closed Rule When Halt-State Storage Is Unavailable
- If durable halt-state storage itself fails to write (`primary` & `secondary` unavailable), the runtime MUST **NEVER claim a durable halt marker was written**.
- Instead, startup recovery enforces a **default-deny preflight**: **every FAOSTAT dataset remains blocked by default unless startup verification positively confirms** BOTH (i) reachable, readable primary and secondary incident stores with zero `OPEN`/`UNACKNOWLEDGED` incidents, AND (ii) zero orphan ephemeral directories/crash markers (`CRASH_RECOVERY_ORPHAN_ARTIFACT`), AND (iii) explicit `ELIGIBLE_FOR_APPROVED_*` rights clearance. Any uncertain state fails closed (`COMPLIANCE_HALT_ACTIVE`).
- Deduplication reconciliation during startup merges distinct timestamps/counts per `dedup_key` into `faostat_incident_dedup_state` strictly preserving prior valid lines (`Cases B–D` in startup scan: missing trailing `\n`, invalid final JSON, corrupted middle line -> `CORRUPT_FALLBACK_RECORD_DETECTED` + `COMPLIANCE_HALT_ACTIVE`, structural metadata-only quarantine `line_number`, `byte_offset`, `byte_length`, `fragment_sha256` with **zero raw text/values copied**).
