# AgroPulse-AI — Phase 3D.3.2.6: Extended Compliance Test Addendum (`INC-07`–`INC-10` & `MEM-06`–`MEM-10`)

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Execution Status:** **NOT_YET_EXECUTED (`DESIGN SPECIFICATION ONLY`)**  
**Test Data Policy:** All fixtures use **SYNTHETIC dummy values only** (zero live FAOSTAT downloads or real third-party proprietary series).

---

## 1. JSONL Durability & Partial-Write Recovery Tests (`INC-07`–`INC-10` — `NOT_YET_EXECUTED`)

*(Supplements [`PHASE_3D_3_2_4_COMPLIANCE_TEST_ADDENDUM.md`](./PHASE_3D_3_2_4_COMPLIANCE_TEST_ADDENDUM.md) `INC-01`–`INC-06`, which remain `NOT_YET_EXECUTED`.)*

| Test ID | Scenario | Setup (Synthetic / Mocked) | Expected Behavior & Recovery Guarantee | Status |
|---|---|---|---|---|
| **`INC-07`** | **Truncated / partial JSONL final line recovery** (`Case B` / `Case C`) | Secondary JSONL contains `2` valid `\n`-terminated canonical 14-field lines followed by `1` torn JSON fragment missing trailing `\n` / brace | Startup recovery parses `2` valid lines cleanly, detects incomplete 3rd line -> emits **`CORRUPT_FALLBACK_RECORD_DETECTED`** + **`COMPLIANCE_HALT_ACTIVE`**, quarantines byte-offset/checksum metadata ONLY (`0` source text copied), refuses ingestion & watermark advance | `NOT_YET_EXECUTED` |
| **`INC-08`** | **Corrupted middle JSONL record** (`Case D`) | Secondary JSONL has valid line 1, malformed JSON line 2, valid line 3 | Startup recovery preserves intact lines 1 & 3, never skips line 2 silently, quarantines line-2 structural offset ONLY, enforces **`CORRUPT_FALLBACK_RECORD_DETECTED`** + **`COMPLIANCE_HALT_ACTIVE`** | `NOT_YET_EXECUTED` |
| **`INC-09`** | **Restart with unavailable or unreadable incident journal** (`Case F`) | Secondary JSONL missing permissions (`EACCES`) or unmounted drive while primary SQLite fallback flag or prior crash marker exists | Startup recovery NEVER infers `"no incidents exist"`; fails closed into **`COMPLIANCE_HALT_ACTIVE`** with `0` downloads and `0` watermark advances | `NOT_YET_EXECUTED` |
| **`INC-10`** | **`os.fsync()` or storage synchronization failure** | Mock `OSError` inside `os.fsync(fd)` when primary SQLite incident sink is also unavailable (`locked`) | System does NOT treat `.flush()` alone as durable; dual failure triggers **`INCIDENT_PERSISTENCE_FAILURE`**, halts dataset, freezes watermark, refuses ingestion | `NOT_YET_EXECUTED` |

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
