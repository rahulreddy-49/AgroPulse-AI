# AgroPulse-AI — Phase 3D.3.2.3: Cleanup-Before-Commit Transaction Sequence & OS Failure Specification

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Status:** **DESIGN SPECIFICATION ONLY** — Zero production adapter code implemented; FAOSTAT ingestion remains **BLOCKED**.

---

## 1. Before vs. After Execution Order

| Phase | Phase 3D.3.2.2 Ordering (UNSAFE — Withdrawn) | Phase 3D.3.2.3 Ordering (LOCKED SAFE SEQUENCE) |
|---|---|---|
| **DB Commit Timing** | Committed target rows + partition outcome + advanced `source_watermarks` **inside `try:` BEFORE** `finally: cleanup(ephemeral_dir)`. | Holds verified authorized partition records strictly in a bounded ephemeral in-memory batch; **deletes & verifies cleanup of ALL temporary files/archives FIRST (`H`–`I`)**, and **ONLY THEN commits (`J`)** target rows + watermark. |
| **Cleanup Failure Effect** | DB & watermark had *already* committed despite residual restricted files on disk! | Final DB transaction **NEVER runs**. Watermark stays unchanged, run stays `INCOMPLETE`/`FAILED`, metadata-only compliance incident records, subsequent partitions halt. |

---

## 2. Mandatory 10-Step Safe Sequence (`A` through `J`)

1. **`A` — Dataset Gate Check:** Verify `dataset_level_gate` & `intended_use`. Abort cleanly (`0` downloads) if `BLOCKED`, `LICENSE_REVIEW_PENDING`, `MANUAL_REVIEW_REQUIRED`, or `WRITTEN_CLARIFICATION_REQUIRED`. Also check active `dataset_halt` gate from unresolved `faostat_compliance_incidents`.
2. **`B` — Download Guard:** Download bulk ZIP into an isolated ephemeral directory (`ephemeral_dir`) ONLY when Dataset Gate explicitly authorizes transient processing.
3. **`C` — Isolated Processing:** Enforce HTTP completeness (`Content-Length` / ZIP CRC check) and verify archive identity; never use workspace or project data directories.
4. **`D` — Record-Level Evaluation:** Stream-parse CSV directly inside closed context managers; evaluate every record independently (`Flag` does **NOT** auto-authorize `A`/`E`; both `dataset_gate` AND `record_gate` must authorize `intended_use`).
5. **`E` — Bounded Authorized Extraction:** Place **ONLY** dual-authorized records into a bounded in-memory partition list (`approved_batch`), and non-value audit pointers (`blocked_audit_metadata`, ZERO `Value`/`Price`/`Qty`/raw CSV) into a second in-memory list. **Do NOT persist restricted records into any SQLite staging table while waiting for commit.**
6. **`F` — Unfiltered Archive Non-Persistence:** Never copy the full ZIP, CSV bytes, or mixed archive into `raw_ingestion_payloads`, logs, backups, or disk staging.
7. **`G` — Validation Completion:** Run schema/unit/stage/country/crosswalk checks on `approved_batch` cleanly; build the filtered manifest JSON string in memory.
8. **`H` — Explicit Cleanup & Memory Release:** Close ZIP/CSV file handles explicitly (critical on Windows to release file locks before unlink!), clear/zero mutable unverified buffers (`clear()`, `del`), delete all temporary archives, extracted CSVs, intermediate temp files, and `ephemeral_dir` recursively. If any temporary SQLite DB/WAL/journal files were created in an ephemeral helper path, close connection (`PRAGMA wal_checkpoint(TRUNCATE)`) and remove `-wal`/`-shm`/`-journal` files too.
9. **`I` — Cleanup Verification Gate:** Assert cleanly: `not ephemeral_dir.exists()`, `0` leftover `.zip`/`.csv`/`.tmp` artifacts under ephemeral parent scope for `(run_id, partition_key)`, and `cleanup_verified == True`. **If verification returns `False` or raises any OS error:**
   - Do **NOT** begin or commit Step `J`;
   - Keep `approved_batch` uncommitted (discard in memory);
   - Do **NOT** advance `source_watermarks`;
   - Write a metadata-only incident via standalone autocommit connection + halt subsequent partitions + return explicit `COMPLIANCE_FAILURE`.
10. **`J` — Final Atomic Database Commit (ONLY After Step `I` Passes):** Execute single `BEGIN IMMEDIATE ... COMMIT` transaction on `agropulse_market.db`:
    - Insert filtered manifest metadata into `raw_ingestion_payloads`;
    - Apply approved upserts & `faostat_revision_log` rows;
    - Insert permissible non-value `faostat_third_party_rights_audit` metadata rows;
    - Record `COMPLETED` in `ingestion_partition_outcomes`;
    - Advance `source_watermarks`;
    - `COMMIT`. (Check/truncate WAL cleanly on connection close.)

---

## 3. Corrected Mermaid Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    participant Orch as "Orchestrator"
    participant Gate as "Dataset & Record Gates"
    participant Ephem as "Ephemeral Temp Dir"
    participant Mem as "Bounded In-Memory Batch"
    participant Inc as "Incident Store (Autocommit)"
    participant DB as "SQLite App DB (BEGIN IMMEDIATE)"

    Orch->>Gate: A. Check Dataset Gate & Unresolved Halt Flag
    alt Gate != Approved or Active Halt Incident
        Gate-->>Orch: Abort (0 downloads, watermark unchanged)
    else Dataset Authorized
        Orch->>Ephem: B-C. Download & Verify Complete Archive
        loop D-G. Stream-Parse & Validate Record-by-Record
            Ephem->>Gate: Evaluate Record Rights (never auto-trust Flag A/E)
            alt Authorized for Intended Use
                Gate-->>Mem: Stage authorized row in bounded Mem + filtered manifest
            else Unverified / Flag X / Denied
                Gate-->>Mem: Stage ZERO-VALUE audit metadata pointer only
            end
        end
        Orch->>Ephem: H. Close handles, clear unverified buffers, delete ZIP/CSVs/temp dir
        Orch->>Ephem: I. Verify 0 residual temp/WAL/archive files exist
        alt Cleanup Verification FAILS
            Orch->>Inc: Write metadata-only Compliance Incident & set Dataset Halt
            Orch-->>Orch: Discard Mem, Halt Next Partitions, Return COMPLIANCE_FAILURE (0 DB commit, 0 watermark advance)
        else Cleanup Verification SUCCEEDS
            Orch->>DB: J. BEGIN IMMEDIATE -> upserts + revision_log + non-value audit + partition COMPLETED + watermark
            alt DB Commit Fails
                DB-->>DB: ROLLBACK (watermark unchanged)
                Orch->>Inc: Log sanitized DB_TX_FAILURE metadata incident (no data values)
            else DB Commit Succeeds
                DB-->>Orch: COMMIT OK (close & checkpoint WAL cleanly)
            end
        end
    end
```

---

## 4. Platform, Recovery & Memory-Erasure Edge Cases

| Failure / OS Condition | Architectural Mitigation & Fail-Closed Guarantee |
|---|---|
| **Temporary File / CSV / Dir Deletion Failure** | Step `I` returns `False`; Step `J` transaction never starts; metadata-only compliance incident recorded; watermark frozen; subsequent partitions halted. |
| **Windows File-Locking (`WinError 32` / Antivirus / Open Handle)** | All `zipfile.ZipFile` / `io.TextIOWrapper` readers must close deterministically in nested `with` blocks *before* `unlink`/`rmtree` (optional bounded retry of e.g. 3 short waits strictly before `I` fails — never proceed to `J` if still locked!). |
| **SQLite WAL / Journal Files** | Only approved final DB uses main WAL inside `J`; any ephemeral temp workspace MUST NOT create SQLite files, or if a local check DB is ever used, must `close()` + checkpoint/remove `-wal`/`-shm`/`-journal` inside `H`–`I` *before* Step `J` commits. |
| **Process Termination / Crash Recovery** | If killed mid-run before Step `J`, SQLite has **zero committed rows and unmoved watermark**. On next startup, an **Orphan Ephemeral Workspace Sweep** scans ephemeral root for leftover `.zip`/`.csv`/temp dirs from crashed `RUNNING` runs, logs a `CRASH_RECOVERY_ORPHAN_ARTIFACT` compliance incident, cleans orphans, and holds dataset halted until operator sign-off! |
| **Disk-Full (`ENOSPC`) / `PermissionError`** | Trigger `ROLLBACK` / skip Step `J`; purge partial temp files where writable; if `ephemeral_dir` unlink also fails (`PermissionError`), log `CLEANUP_PERMISSION_FAILURE` incident and halt. |
| **Cleanup Succeeds, Final DB Transaction Fails** | `ROLLBACK` ensures atomicity; watermark stays unmoved; zero restricted temp artifacts remain on disk; partition stays safely retryable. |
| **Sensitive In-Memory Buffer Limitations (Honest Disclosure)** | Python immutable `str`/`bytes` objects, freed heap pages, OS filesystem page caches, swapfiles, and SSD flash wear-leveling blocks **CANNOT be cryptographically or forensically guaranteed erased** via standard Python `del`/`gc.collect()` or `os.unlink()`. Therefore, never rely on "post-hoc wiping" to justify downloading prohibited/blocked datasets in the first place (`A` blocks downloads upstream!), keep ephemeral parsing strictly bounded, and avoid disabling/claiming forensic SSD sanitization that standard runtimes do not provide. |
