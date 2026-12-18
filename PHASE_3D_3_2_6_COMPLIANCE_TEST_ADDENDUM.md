# AgroPulse-AI — Phase 3D.3.2.6 / 3D.3.2.7: Extended Compliance Test Addendum (`INC-07`–`INC-17` & `MEM-06`–`MEM-10`)

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Execution Status:** **NOT_YET_EXECUTED (`DESIGN SPECIFICATION ONLY`)**  
**Test Data Policy:** All fixtures use **SYNTHETIC dummy values only** (zero live FAOSTAT downloads or real third-party proprietary series).

---

## 1. JSONL Durability, Partial-Write & Reconciliation Recovery Tests (`INC-07`–`INC-17` — `NOT_YET_EXECUTED`)

*(Supplements [`PHASE_3D_3_2_4_COMPLIANCE_TEST_ADDENDUM.md`](./PHASE_3D_3_2_4_COMPLIANCE_TEST_ADDENDUM.md) `INC-01`–`INC-06`, which remain `NOT_YET_EXECUTED`.)*

| Test ID | Scenario | Setup (Synthetic / Mocked) | Expected Behavior & Recovery Guarantee | Status |
|---|---|---|---|---|
| **`INC-07`** | **Truncated / partial JSONL final line recovery** (`Case B` / `Case C`) | Secondary JSONL contains `2` valid `\n`-terminated canonical 14-field lines followed by `1` torn JSON fragment missing trailing `\n` / brace | Startup recovery parses `2` valid lines cleanly, detects incomplete 3rd line -> emits **`CORRUPT_FALLBACK_RECORD_DETECTED`** + **`COMPLIANCE_HALT_ACTIVE`**, quarantines byte-offset/checksum metadata ONLY (`0` source text copied), refuses ingestion & watermark advance | `NOT_YET_EXECUTED` |
| **`INC-08`** | **Corrupted middle JSONL record** (`Case D`) | Secondary JSONL has valid line 1, malformed JSON line 2, valid line 3 | Startup recovery preserves intact lines 1 & 3, never skips line 2 silently, quarantines line-2 structural offset ONLY, enforces **`CORRUPT_FALLBACK_RECORD_DETECTED`** + **`COMPLIANCE_HALT_ACTIVE`** | `NOT_YET_EXECUTED` |
| **`INC-09`** | **Restart with unavailable or unreadable incident journal** (`Case F`) | Secondary JSONL missing permissions (`EACCES`) or unmounted drive while primary SQLite fallback flag or prior crash marker exists | Startup recovery NEVER infers `"no incidents exist"`; fails closed into **`COMPLIANCE_HALT_ACTIVE`** with `0` downloads and `0` watermark advances | `NOT_YET_EXECUTED` |
| **`INC-10`** | **`os.fsync()` or storage synchronization failure** | Mock `OSError` inside `os.fsync(fd)` when primary SQLite incident sink is also unavailable (`locked`) | System does NOT treat `.flush()` alone as durable; dual failure triggers **`INCIDENT_PERSISTENCE_FAILURE`**, halts dataset, freezes watermark, refuses ingestion | `NOT_YET_EXECUTED` |
| **`INC-11`** | **Partial append & short-write continuation vs failure** | Mock `write()` returning partial byte chunks (`0 < n < len(buf)`) then succeeding cleanly vs stalling halfway on `OSError` | Loop appends exact unwritten suffix `remaining[n:]` until complete + `flush()` + `os.fsync()` before reporting persisted; interrupted tail raises persistence failure & startup flags torn tail | `NOT_YET_EXECUTED` |
| **`INC-12`** | **Zero-byte write (`n == 0`) stall rejection** | Mock `write()` returning `0` bytes while primary SQLite sink is unavailable | Zero-byte return treated immediately as `OSError` write failure (no infinite retry loop), releases lock cleanly, emits **`INCIDENT_PERSISTENCE_FAILURE`** | `NOT_YET_EXECUTED` |
| **`INC-13`** | **Parent-directory synchronization failure & Windows caveat** | Mock `OSError` on `os.fsync(dir_fd)` (POSIX mode) AND run Windows capability path (`PermissionError`/`EBADF`) | POSIX dir-sync failure never claims directory durability (`INCIDENT_PERSISTENCE_FAILURE` when primary down); Windows NTFS caveat logged honestly without claiming cross-volume independence for same drive | `NOT_YET_EXECUTED` |
| **`INC-14`** | **Cross-process lock acquisition timeout** | Hold secondary JSONL lock externally beyond `LOCK_TIMEOUT_SECONDS` while primary SQLite is locked | Append aborts safely without unlocked write, emits **`INCIDENT_PERSISTENCE_FAILURE`**, freezes dataset watermark | `NOT_YET_EXECUTED` |
| **`INC-15`** | **Conflicting incident records during startup reconciliation** | Primary SQLite marks `incident_id=INC-X` `RESOLVED` while secondary JSONL has `OPEN` or conflicting `error_code` for same `dedup_key` | Startup reconciliation preserves **both** records without overwriting either, sets **`INCIDENT_RECONCILIATION_CONFLICT`** + **`COMPLIANCE_HALT_ACTIVE`**, refuses ingestion (`0` downloads) | `NOT_YET_EXECUTED` |
| **`INC-16`** | **Failed halt-state persistence & cold startup default fail-closed** | Both primary and secondary incident sinks reject writes during halt attempt; orchestrator restarts cleanly on next invocation with unreadable/ambiguous run state | System NEVER claims halt marker was durably saved; subsequent startup enforces default fail-closed block (`COMPLIANCE_HALT_ACTIVE`), `0` downloads, `0` watermark advance | `NOT_YET_EXECUTED` |
| **`INC-17`** | **Pre-write canonical size (`<= 4096B`) & 14-field schema guard** | Submit synthetic canonical incident containing an unexpected 15th field or `> 4096` UTF-8 bytes | Pre-write validator rejects payload cleanly before any JSONL `write()` syscall; never injects extra dedup keys or truncated raw source text | `NOT_YET_EXECUTED` |

---

## 2. Python Generator, File-Handle & Traceback Cleanup Tests (`MEM-06`–`MEM-10` — `NOT_YET_EXECUTED`)

*(Supplements [`PHASE_3D_3_2_4_COMPLIANCE_TEST_ADDENDUM.md`](./PHASE_3D_3_2_4_COMPLIANCE_TEST_ADDENDUM.md) `MEM-01`–`MEM-05` [repaired to use weak-referenceable sentinel objects inside collections]. Explicit disclaimer: **Passing weak-reference tests proves Python reference release ONLY and does NOT prove physical RAM / OS page-cache / SSD zeroization.**)*

| Test ID | Target Cleanup Mechanism | Setup | Expected Behavior & Assertion Evidence | Status |
|---|---|---|---|---|
| **`MEM-06`** | **Interrupted CSV/ZIP generator explicitly closed** | Spy generator `stream_parse_csv_closing_handles()` wrapped in `contextlib.closing`; raise synthetic rights-gate exception on row `3` of `10` | `GeneratorExit` / `.close()` executes deterministically BEFORE exception handler cleans ephemeral dir; closed flag == `True` prior to `unlink()` | `NOT_YET_EXECUTED` |
| **`MEM-07`** | **ZIP & CSV file handles close before Windows unlink** | Open temp ZIP/CSV via spy file descriptors under strict lock simulator (`WinError 32` if `closed == False` on `unlink`) | All ZIP and CSV FDs report `closed == True` BEFORE `delete_and_verify_ephemeral_dir()` attempts `unlink`/`rmtree` across normal and exception paths | `NOT_YET_EXECUTED` |
| **`MEM-08`** | **Exception traceback frames cleared safely** | Inject exception inside inner row-validation helper holding a weak-referenceable synthetic sentinel `RowWrapper` inside `f_locals`; capture `exc.__traceback__` | `traceback.clear_frames(exc.__traceback__)` releases inner-frame `RowWrapper` reference (`weakref()` == `None` after `gc.collect()`), catching `RuntimeError` if active frame encountered | `NOT_YET_EXECUTED` |
| **`MEM-09`** | **Cleanup failure preserves sanitized failure metadata without masking** | Inject parse failure (`ERROR_PARSE_SYNTH`) inside `try` AND inject `PermissionError` inside `delete_and_verify_ephemeral_dir()` | Returned/recorded metadata preserves BOTH `sanitized_original_error_code = 'ERROR_PARSE_SYNTH'` AND `cleanup_failure_code = 'CLEANUP_PERMISSION_ERROR'` with `0` source values and `0` commits | `NOT_YET_EXECUTED` |
| **`MEM-10`** | **No DB transaction starts before cleanup verification** | Spy trace around `delete_and_verify_ephemeral_dir()` vs `sqlite_begin_immediate()` forced to return `cleanup_verified = False` | `sqlite_begin_immediate` call count == `0`; watermark unchanged; sentinel wrappers cleared cleanly on exit | `NOT_YET_EXECUTED` |
