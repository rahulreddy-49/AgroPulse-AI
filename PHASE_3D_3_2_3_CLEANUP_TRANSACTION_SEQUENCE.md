# AgroPulse-AI — Phase 3D.3.2.3: Cleanup-Before-Commit Transaction Sequence & OS Failure Specification

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`

**Status:** **DESIGN SPECIFICATION ONLY (Synchronized with Phases 3D.3.2.4, 3D.3.2.6 & 3D.3.2.7)** — Design requirement ONLY, NOT evidence of production implementation. Zero production adapter code implemented; `IMPLEMENTATION_STATUS = IMPLEMENTATION_UNVERIFIED`; `FAOSTAT_INGESTION_STATUS = BLOCKED`.

---

## 1. Before vs. After Execution Order

| Phase | Phase 3D.3.2.2 Ordering (UNSAFE — Withdrawn) | Phase 3D.3.2.3 / 3D.3.2.4 Ordering (LOCKED SAFE SEQUENCE) |
|---|---|---|
| **DB Commit Timing** | Committed target rows + partition outcome + advanced `source_watermarks` **inside `try:` BEFORE** `finally: cleanup(ephemeral_dir)`. | Holds verified authorized partition records strictly in a bounded ephemeral in-memory batch; **deletes & verifies cleanup of ALL temporary files/archives FIRST (`H`–`I`)**, and **ONLY THEN commits (`J`)** target rows + watermark atomically inside ONE SQLite transaction. |
| **Cleanup Failure Effect** | DB & watermark had *already* committed despite residual restricted files on disk! | Final `DB_BEGIN_IMMEDIATE` transaction **NEVER runs**. Watermark stays unchanged, run stays `INCOMPLETE`/`FAILED`, in-memory references cleared, metadata-only compliance incident recorded via layered fallback, subsequent partitions halt. |

---

## 2. Mandatory 10-Step Safe Sequence (`A` through `J`)

1. **`A` — Dataset Gate Check:** Verify `dataset_level_gate` & `intended_use`. Abort cleanly (`0` downloads) if `BLOCKED`, `LICENSE_REVIEW_PENDING`, `MANUAL_REVIEW_REQUIRED`, or `WRITTEN_CLARIFICATION_REQUIRED`. Check BOTH primary & secondary incident sinks for active `dataset_halt` or `INCIDENT_PERSISTENCE_FAILURE` lock.
2. **`B` — Download Guard:** Download bulk ZIP into an isolated ephemeral directory (`ephemeral_dir`) ONLY when Dataset Gate explicitly authorizes transient processing.
3. **`C` — Isolated Processing:** Enforce HTTP completeness (`Content-Length` / ZIP CRC check) and verify archive identity; never use workspace or project data directories.
4. **`D` — Record-Level Evaluation:** Explicitly bind CSV iterator (`with contextlib.closing(stream_parse_csv_closing_handles(...)) as row_iter:`) so interrupted reads close deterministically; evaluate every record independently (`Flag` does **NOT** auto-authorize `A`/`E`; both `dataset_gate` AND `record_gate` must authorize `intended_use`).
5. **`E` — Bounded Authorized Extraction:** Place **ONLY** dual-authorized records into a bounded in-memory partition list (`approved_batch`), and non-value audit pointers (`blocked_audit_metadata`, ZERO `Value`/`Price`/`Qty`/raw CSV) into a second in-memory list. **Do NOT persist restricted records into any SQLite staging table while waiting for commit.**
6. **`F` — Unfiltered Archive Non-Persistence:** Never copy the full ZIP, CSV bytes, or mixed archive into `raw_ingestion_payloads`, logs, backups, or disk staging.
7. **`G` — Validation Completion:** Run schema/unit/stage/country/crosswalk checks on `approved_batch` cleanly; build the filtered manifest JSON string in memory.
8. **`H` — Explicit Cleanup & Memory Release:** Close bound CSV iterator (`row_iter.close()`), close all ZIP/CSV file handles *before* Windows unlink (`WinError 32` guard), sanitize exception errors, call `traceback.clear_frames(exc.__traceback__)` where safe, clear `approved_batch`/`blocked_audit_metadata` collections (`try/except/finally`), delete all temporary archives, extracted CSVs, intermediate temp files, and `ephemeral_dir` recursively. If any temporary SQLite DB/WAL/journal files were created in an ephemeral helper path, close connection (`PRAGMA wal_checkpoint(TRUNCATE)`) and remove `-wal`/`-shm`/`-journal` files too. Preserve BOTH sanitized original + cleanup failure codes if both occur!
9. **`I` — Cleanup Verification Gate:** Assert cleanly: `not ephemeral_dir.exists()`, `0` leftover `.zip`/`.csv`/`.tmp` artifacts under ephemeral parent scope for `(run_id, partition_key)`, and `cleanup_verified == True`. **If verification returns `False` or raises any OS error:**
   - Do **NOT** begin or commit `DB_BEGIN_IMMEDIATE`;
   - Clear `approved_batch` and `blocked_audit_metadata` and release remaining references;
   - Do **NOT** advance `source_watermarks`;
   - Write a metadata-only incident via layered **Primary SQLite -> Secondary Fallback -> `INCIDENT_PERSISTENCE_FAILURE`** design + halt subsequent partitions + return explicit `COMPLIANCE_FAILURE`.
10. **`J` — Final Atomic Database Commit (ONLY After `CLEANUP_VERIFIED` Passes):** Execute a **single SQLite atomic transaction** on `agropulse_market.db` in this exact locked order (`CLEANUP_VERIFIED -> DB_BEGIN_IMMEDIATE -> APPROVED_DATA_UPSERTS -> REVISION_AND_AUDIT_METADATA -> PARTITION_OUTCOME_UPDATE -> WATERMARK_UPDATE -> DB_COMMIT`):
    - `DB_BEGIN_IMMEDIATE`;
    - `APPROVED_DATA_UPSERTS` + `REVISION_AND_AUDIT_METADATA` (filtered manifest in `raw_ingestion_payloads`, `faostat_revision_log` rows, permissible zero-value `faostat_third_party_rights_audit` rows);
    - `PARTITION_OUTCOME_UPDATE` (`COMPLETED` in `ingestion_partition_outcomes`);
    - `WATERMARK_UPDATE` (advance `source_watermarks` **inside the same SQLite transaction**);
    - `DB_COMMIT` (atomically persists BOTH approved data and watermark together).

> [!IMPORTANT]
> **Ordered Safeguards vs. Database Atomicity:** Cleanup verification (`Step I`) and SQLite `DB_COMMIT` (`Step J`) are **ordered safeguards, NOT one indivisible transaction across filesystem and DB**. Inside `Step J`, all database mutations share ONE SQLite `BEGIN IMMEDIATE ... COMMIT` transaction: never commit records first and advance the watermark separately; rollback leaves BOTH data and watermark unchanged and the partition retryable; cleanup failure prevents `DB_BEGIN_IMMEDIATE` entirely.

---

## 3. Corrected Mermaid Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    participant Orch as "Orchestrator"
    participant Gate as "Dataset & Record Gates"
    participant Ephem as "Ephemeral Temp Dir"
    participant Mem as "Bounded In-Memory Batch"
    participant Inc as "Incident Store (Primary SQLite -> Secondary Fallback)"
    participant DB as "SQLite App DB (BEGIN IMMEDIATE)"

    Orch->>Gate: A. Check Dataset Gate, Halt Lock & Both Incident Sinks
    alt Gate != Approved or Active Halt / INCIDENT_PERSISTENCE_FAILURE Lock
        Gate-->>Orch: Abort (0 downloads, watermark unchanged)
    else Dataset Explicitly Authorized
        Orch->>Ephem: B-C. Download & Verify Complete Archive
        loop D-G. Stream-Parse & Validate Record-by-Record
            Ephem->>Gate: Evaluate Record Rights (never auto-trust Flag A/E)
            alt Authorized for Intended Use
                Gate-->>Mem: Stage authorized row in bounded Mem + filtered manifest
            else Unverified / Flag X / Denied
                Gate-->>Mem: Stage ZERO-VALUE audit metadata pointer only
            end
        end
        Orch->>Ephem: H. Close handles, clear unverified buffers, delete ZIP/CSVs/temp dir/temp WAL
        Orch->>Ephem: I. Verify 0 residual temp/WAL/archive files exist
        alt Cleanup Verification FAILS
            Orch->>Mem: Clear approved_batch & blocked_audit_metadata + drop refs
            Orch->>Inc: Write metadata-only Incident (Primary -> Secondary -> INCIDENT_PERSISTENCE_FAILURE)
            Orch-->>Orch: Halt Next Partitions, Return COMPLIANCE_FAILURE (0 DB_BEGIN_IMMEDIATE, 0 watermark advance)
        else Cleanup Verification SUCCEEDS (CLEANUP_VERIFIED)
            Orch->>DB: J1. DB_BEGIN_IMMEDIATE
            DB->>DB: J2-J5. APPROVED_DATA_UPSERTS -> REVISION_AND_AUDIT_METADATA -> PARTITION_OUTCOME_UPDATE -> WATERMARK_UPDATE
            alt DB Transaction Succeeds
                DB->>DB: J6. DB_COMMIT (data + watermark commit atomically together)
                Orch->>Mem: Release batch references cleanly
            else DB Transaction Fails
                DB-->>DB: ROLLBACK (BOTH data & watermark unchanged; partition retryable)
                Orch->>Mem: Clear approved_batch & blocked_audit_metadata + drop refs
                Orch->>Inc: Write metadata-only DB_TX_FAILURE (Primary -> Secondary Fallback)
            end
        end
    end
```

---

## 4. Platform, Recovery & In-Memory Reference Cleanup Edge Cases (`Cases A–F`)

| Failure / OS Condition | Architectural Mitigation & Fail-Closed Guarantee |
|---|---|
| **Temporary File / CSV / Dir Deletion Failure** | Step `I` returns `False`; `DB_BEGIN_IMMEDIATE` never starts; `finally:` clears `approved_batch` & `blocked_audit_metadata`; layered metadata-only compliance incident recorded; watermark frozen; subsequent partitions halted. |
| **Windows File-Locking (`WinError 32` / Antivirus / Open Handle)** | All `zipfile.ZipFile` / `io.TextIOWrapper` readers must close deterministically in nested `with` blocks *before* `unlink`/`rmtree` (optional bounded retry strictly before `I` fails — never proceed to `DB_BEGIN_IMMEDIATE` if still locked!). |
| **SQLite WAL / Journal Files** | Only approved final DB uses main WAL inside `J`; any ephemeral temp workspace MUST NOT create SQLite files, or if a local check DB is ever used, must `close()` + checkpoint/remove `-wal`/`-shm`/`-journal` inside `H`–`I` *before* `DB_BEGIN_IMMEDIATE`. |
| **Process Termination / Crash Recovery** | If killed mid-run before `DB_COMMIT`, SQLite has **zero committed rows and unmoved watermark**. On next startup, an **Orphan Ephemeral Workspace Sweep** scans ephemeral root for leftover `.zip`/`.csv`/temp dirs AND scans BOTH Primary SQLite & Secondary JSONL fallback (`CORRUPT_FALLBACK_RECORD_DETECTED` if truncated/corrupt, fail closed on unreadable journal — see [`PHASE_3D_3_2_6_INCIDENT_DURABILITY_SPECIFICATION.md`](./PHASE_3D_3_2_6_INCIDENT_DURABILITY_SPECIFICATION.md)), logs `CRASH_RECOVERY_ORPHAN_ARTIFACT`, cleans orphans, and keeps dataset halted until operator recovery! |
| **Disk-Full (`ENOSPC`) / `PermissionError`** | Trigger `ROLLBACK` / skip `DB_BEGIN_IMMEDIATE`; purge partial temp files where writable; if `ephemeral_dir` unlink fails (`PermissionError`), write incident via Primary -> Secondary Fallback (if both fail -> `INCIDENT_PERSISTENCE_FAILURE`) and halt. |
| **Cleanup Succeeds, Final DB Transaction Fails (`Case E`)** | `ROLLBACK` leaves BOTH approved data and watermark unchanged; `finally:` clears `approved_batch` & `blocked_audit_metadata`; zero restricted temp files remain; partition stays safely retryable. |
| **Deterministic In-Memory Reference Cleanup (`Cases A–F`) & Honest Erasure Limits** | Locked 13-stage design requirement sequence (`GENERATOR_CLOSE -> ZIP_CSV_HANDLES_CLOSE -> TEMPORARY_REFERENCES_RELEASE -> EXCEPTION_METADATA_SANITIZE -> TRACEBACK_FRAME_CLEANUP_WHERE_SAFE -> TEMP_DIRECTORY_CLEANUP -> CLEANUP_VERIFIED -> DB_BEGIN_IMMEDIATE -> APPROVED_DATA_UPSERTS -> REVISION_AND_AUDIT_METADATA -> PARTITION_OUTCOME_UPDATE -> WATERMARK_UPDATE -> DB_COMMIT`; see [`PHASE_3D_3_2_6_PYTHON_CLEANUP_SPECIFICATION.md`](./PHASE_3D_3_2_6_PYTHON_CLEANUP_SPECIFICATION.md) & [`PHASE_3D_3_2_7_JSONL_FAILURE_AND_RECOVERY_SPECIFICATION.md`](./PHASE_3D_3_2_7_JSONL_FAILURE_AND_RECOVERY_SPECIFICATION.md)). **Honest limit:** `.close()`, `.clear()`, `del()`, `traceback.clear_frames()`, and `gc.collect()` remove Python references only and **CANNOT cryptographically erase immutable strings/bytes, freed heap pages, OS caches, swap, or SSD flash wear-leveling blocks**. |
