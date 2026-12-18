# AgroPulse-AI — Phase 3D.3.2.2 / 3D.3.2.3: Safe Transient FAOSTAT Ingestion & Rights Enforcement Architecture

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`

**Status:** **DESIGN SPECIFICATION ONLY (Synchronized with Phases 3D.3.2.4, 3D.3.2.6 & 3D.3.2.7)** — Zero production adapter code implemented, zero FAOSTAT ingestion run, zero SQLite tables created; the sequences below are design requirements ONLY, not evidence of production implementation (`IMPLEMENTATION_STATUS = IMPLEMENTATION_UNVERIFIED`, `FAOSTAT_INGESTION_STATUS = BLOCKED`).
**Normative Companion Policies:**
- [`PHASE_3D_3_2_2_SOURCE_ELIGIBILITY_MATRIX.json`](./PHASE_3D_3_2_2_SOURCE_ELIGIBILITY_MATRIX.json)
- [`PHASE_3D_3_2_2_THIRD_PARTY_RIGHTS_GATING.json`](./PHASE_3D_3_2_2_THIRD_PARTY_RIGHTS_GATING.json)
- [`PHASE_3D_3_2_3_CLEANUP_TRANSACTION_SEQUENCE.md`](./PHASE_3D_3_2_3_CLEANUP_TRANSACTION_SEQUENCE.md)
- [`PHASE_3D_3_2_3_COMPLIANCE_STATE_MATRIX.json`](./PHASE_3D_3_2_3_COMPLIANCE_STATE_MATRIX.json)
- [`PHASE_3D_3_2_4_FINAL_STATE_MATRIX.json`](./PHASE_3D_3_2_4_FINAL_STATE_MATRIX.json)
- [`PHASE_3D_3_2_4_FINAL_CONSISTENCY_CORRECTION_REPORT.md`](./PHASE_3D_3_2_4_FINAL_CONSISTENCY_CORRECTION_REPORT.md)
- [`PHASE_3D_3_2_6_FINAL_STATE_MATRIX.json`](./PHASE_3D_3_2_6_FINAL_STATE_MATRIX.json)
- [`PHASE_3D_3_2_6_METADATA_SCHEMA_SPECIFICATION.json`](./PHASE_3D_3_2_6_METADATA_SCHEMA_SPECIFICATION.json)
- [`PHASE_3D_3_2_6_INCIDENT_DURABILITY_SPECIFICATION.md`](./PHASE_3D_3_2_6_INCIDENT_DURABILITY_SPECIFICATION.md)
- [`PHASE_3D_3_2_6_PYTHON_CLEANUP_SPECIFICATION.md`](./PHASE_3D_3_2_6_PYTHON_CLEANUP_SPECIFICATION.md)
- [`PHASE_3D_3_2_7_JSONL_FAILURE_AND_RECOVERY_SPECIFICATION.md`](./PHASE_3D_3_2_7_JSONL_FAILURE_AND_RECOVERY_SPECIFICATION.md)
- [`PHASE_3D_3_2_7_FINAL_CONSISTENCY_MATRIX.json`](./PHASE_3D_3_2_7_FINAL_CONSISTENCY_MATRIX.json)

---

## 0. Reality Check: Existing Implemented State vs. Proposed Future Design

| Layer | Existing Implemented Behavior | Proposed Future Design (Unimplemented) |
|---|---|---|
| **FAOSTAT Ingestion** | **NONE.** Zero FAOSTAT tables, adapters, cron jobs, or API endpoints exist in `agropulse_market.db` or `backend/`. | Transient dual-gate pipeline checking Dataset + Record rights *before* download and verifying cleanup *before* final commit. |
| **`raw_ingestion_payloads`** | Used only by Phase 3D.2 (EC Agri-Food, World Bank Pink Sheet, NASA POWER) storing `raw_payload TEXT` + `payload_sha256`. | Prohibited from storing unfiltered FAOSTAT mixed CSV/ZIP archives containing unverified `Flag = 'X'` rows. |
| **Raw Bulk ZIPs** | Zero FAOSTAT ZIPs stored inside `C:\AgroPulseAI\AgroPulse-AI`; Phase 3D.3.1 inspection ZIPs exist only in untracked external scratch. | Downloaded transiently to isolated ephemeral temp directory; **MUST** be purged and cleanup-verified **BEFORE** final DB commit or watermark advance. |
| **Legal Permission** | **Unresolved.** `QCL`, `PP`, `RL` are `LICENSE_REVIEW_PENDING` (not assumed internal-approved); commercial/ML/AI/redistribution **`BLOCKED`**. | Ingestion stays **BLOCKED** unless all 7 prerequisites (`QCL`/`PP`/`RL`) + documented approvals unlock specific rights. |

---

## 1. Dual Rights Gate Before Persistence

Every future ingestion path evaluates **two independent, non-overridable gates** BEFORE persisting any data or archive:

1. **Dataset-Level Gate (`9` states):** `TECHNICALLY_VERIFIED`, `LICENSE_REVIEW_PENDING`, `WRITTEN_CLARIFICATION_REQUIRED`, `ELIGIBLE_FOR_APPROVED_INTERNAL_USE`, `ELIGIBLE_FOR_APPROVED_DISPLAY`, `ELIGIBLE_FOR_APPROVED_COMMERCIAL_USE`, `ELIGIBLE_FOR_APPROVED_REDISTRIBUTION`, `BLOCKED`, `MANUAL_REVIEW_REQUIRED`.
   - *Rule:* Public HTTP accessibility never grants approval. `RFN` (`22,699 X`) & `RP` (`7,333 X`) stay at **`MANUAL_REVIEW_REQUIRED`**; `CP` & `TCL` stay **`BLOCKED`**. Even `QCL`/`PP`/`RL` stay at **`LICENSE_REVIEW_PENDING`** and require all 7 prerequisites (`FULL_ARCHIVE_PROHIBITED_FILTERED_PERSISTENCE_ONLY_AFTER_DATASET_AND_RECORD_APPROVAL_AND_RETENTION_POLICY_SIGNOFF`).
2. **Record-Level Gate (`6` states):** Evaluated independently per row on `(flag, source_organization, note, dataset_rights, intended_use, retention_auth, redistribution_auth)`: `THIRD_PARTY_RIGHTS_UNVERIFIED`, `RIGHTS_VERIFIED_FOR_INTERNAL_USE`, `RIGHTS_VERIFIED_FOR_DISPLAY`, `RIGHTS_VERIFIED_FOR_REDISTRIBUTION`, `RIGHTS_DENIED`, `MANUAL_REVIEW_REQUIRED`.
   - *Non-Automatic Flag Rule:* A statistical flag such as **`Flag = 'A'` or `Flag = 'E'` NEVER automatically establishes permission**. Every record requires explicit verified authorization matching the `intended_use`.
   - *Invariant:* `effective_authorization = dataset_gate(use) AND record_gate(use)`. Neither gate may override the other.

---

## 2. Corrected Transient Processing Sequence (`Mermaid` — Cleanup Verification Strictly Precedes Commit)

```mermaid
sequenceDiagram
    autonumber
    participant Sched as "Orchestrator"
    participant DsGate as "Dataset Rights Gate"
    participant Ephem as "Restricted Ephemeral Workspace"
    participant RecGate as "Record Rights Gate"
    participant Batch as "Bounded In-Memory Batch"
    participant Inc as "Incident Store (Autocommit)"
    participant DB as "SQLite Isolated Tables (BEGIN IMMEDIATE)"

    Sched->>DsGate: A. Check dataset_code, intended_use & active halt lock
    alt Dataset Gate != Approved or Active Compliance Halt
        DsGate-->>Sched: Fail-Closed Abort (0 downloads, watermark unchanged)
    else Dataset Explicitly Approved for Intended Use
        DsGate-->>Sched: Authorized Policy + Version Hash
        Sched->>Ephem: B-C. Download archive into isolated temp_dir & verify completeness
        alt Partial Download or Source Identity Unknown
            Sched->>Ephem: Close any open handles & purge temp_dir immediately
            Sched-->>Inc: Log metadata-only FAILED/INCIDENT (Primary -> Secondary Fallback -> INCIDENT_PERSISTENCE_FAILURE)
        else Complete Archive Verified
            loop D-G. Stream-Parse & Validate Record-by-Record (Zero Disk Staging Table)
                Ephem->>RecGate: Inspect flag, source_org, note, dataset & record rights (no auto-trust on Flag A/E)
                alt Not Explicitly Authorized for Intended Use (e.g. Flag X or Unverified A/E)
                    RecGate-->>Batch: Append ZERO-VALUE audit metadata pointer ONLY (drop Value/Price/Qty)
                else Dual-Authorized (Dataset + Record Rights Verified for Intended Use)
                    RecGate-->>Batch: Validate & append to bounded in-memory approved_batch
                end
            end
            Sched->>Ephem: H. Close handles, clear unverified buffers, delete archive/CSVs/temp_dir/WAL temp files
            Sched->>Ephem: I. Verify 0 residual temporary artifacts exist (CLEANUP_VERIFIED)
            alt Cleanup Verification FAILS (Locked/Unlinked/Residual Files)
                Sched->>Batch: Clear approved_batch & blocked_audit_metadata + drop refs
                Sched->>Inc: Write metadata-only Incident (Primary SQLite -> Secondary Fallback -> INCIDENT_PERSISTENCE_FAILURE)
                Sched-->>Sched: Halt subsequent partitions & return COMPLIANCE_FAILURE (0 DB_BEGIN_IMMEDIATE, 0 watermark update)
            else Cleanup Verification SUCCEEDS
                Sched->>DB: J. DB_BEGIN_IMMEDIATE -> APPROVED_DATA_UPSERTS -> REVISION_AND_AUDIT_METADATA -> PARTITION_OUTCOME_UPDATE -> WATERMARK_UPDATE -> DB_COMMIT
                alt Final DB Transaction Succeeds
                    DB-->>DB: DB_COMMIT OK (data + watermark atomic; release Batch refs)
                else Final DB Transaction Fails
                    DB-->>DB: ROLLBACK (BOTH data & watermark unchanged; partition retryable)
                    Sched->>Batch: Release/clear Batch refs in finally
                    Sched->>Inc: Log sanitized DB_TX_FAILURE (Primary -> Secondary Fallback)
                end
            end
        end
    end
```

---

## 3. Corrected Conceptual Transient Pipeline Pseudocode (Non-Production Design)

```python
# CONCEPTUAL DESIGN ONLY — DO NOT IMPLEMENT IN PRODUCTION SOURCE

def run_faostat_partition_safe(dataset_code: str, intended_use: str, partition_key: str):
    # A. Fail closed at Dataset Gate AND dual-sink startup check BEFORE any download
    if has_unresolved_incident_or_corrupt_jsonl_in_primary_or_fallback(dataset_code):
        return BlockedResult("COMPLIANCE_HALT_ACTIVE")

    ds_policy = evaluate_dataset_rights_gate(dataset_code, intended_use)
    if not ds_policy.explicitly_approved_for(intended_use):
        record_blocked_run(dataset_code, partition_key, reason=ds_policy.gate_state)
        return BlockedResult(ds_policy.gate_state)  # Watermark NEVER advances

    ephemeral_dir = None
    run_id = None
    approved_batch = []
    blocked_audit_metadata = []
    manifest_payload = None
    row = None
    validated = None
    sanitized_original_error_code = None

    try:
        ephemeral_dir = create_restricted_ephemeral_workspace(dataset_code, partition_key)
        run_id = start_ingestion_run(dataset_code, partition_key, watermark_lock=True)
        # B-C. Download into restricted ephemeral workspace; abort if partial/unknown
        archive_path = download_with_content_length_check(dataset_code, ephemeral_dir)
        assert is_complete_archive(archive_path) and matches_expected_dataset(archive_path, dataset_code)

        archive_sha256 = compute_sha256(archive_path)
        if ds_policy.metadata_hash_permitted and is_already_completed_manifest(dataset_code, partition_key, archive_sha256):
            close_any_open_handles(ephemeral_dir)
            if not delete_and_verify_ephemeral_dir(ephemeral_dir):
                inc_status = _record_incident_with_fallback(dataset_code, run_id, partition_key, "CLEANUP_FAILURE", ds_policy.policy_version_hash)
                return BlockedResult("INCIDENT_PERSISTENCE_FAILURE" if inc_status == "INCIDENT_PERSISTENCE_FAILURE" else "COMPLIANCE_FAILURE")
            return IdempotentSkipResult(partition_key)

        # D-G. EXPLICITLY bind CSV iterator via contextlib.closing so interrupted loops close FDs deterministically!
        # NEVER persist restricted/unverified records to any SQLite staging table while waiting for commit.
        with contextlib.closing(stream_parse_csv_closing_handles(archive_path)) as row_iter:
            for row in row_iter:
                rec_gate = evaluate_record_rights_gate(row, ds_policy, intended_use)  # Never auto-authorizes Flag A/E!

                if not (ds_policy.explicitly_approved_for(intended_use) and rec_gate.explicitly_authorized_for(intended_use)):
                    # ZERO-VALUE metadata pointer only (exclude Value, Price, Qty, raw CSV row, reversible encodings)
                    blocked_audit_metadata.append(build_non_value_audit_pointer(
                        dataset_code=dataset_code,
                        composite_id=f"{row['Area Code']}|{row['Item Code']}|{row['Element Code']}|{row['Year']}|{row.get('Months Code','NA')}",
                        source_flag=row["Flag"],
                        source_org=extract_documented_org_only(row.get("Note", "")),
                        payload_hash=archive_sha256 if ds_policy.metadata_hash_permitted else "HASH_RETENTION_UNAPPROVED",
                        run_id=run_id,
                        rights_state=rec_gate.rights_state,
                        rationale=rec_gate.rationale,
                    ))
                    row = None
                    continue

                validated = validate_approved_record(row, dataset_code)
                row = None
                if validated.is_accepted:
                    approved_batch.append(validated)
                validated = None

        manifest_payload = build_filtered_manifest_json(
            dataset_code, approved_count=len(approved_batch), restricted_skipped=len(blocked_audit_metadata)
        )

        # H-I. CLOSE HANDLES, DELETE TEMP ARTIFACTS & VERIFY CLEANUP **STRICTLY BEFORE** FINAL DB TRANSACTION!
        close_any_open_handles(ephemeral_dir)
        cleanup_verified = delete_and_verify_ephemeral_dir(ephemeral_dir)
        if not cleanup_verified:
            inc_status = _record_incident_with_fallback(
                dataset_code, run_id, partition_key, "CLEANUP_VERIFICATION_FAILED", ds_policy.policy_version_hash
            )
            return BlockedResult("INCIDENT_PERSISTENCE_FAILURE" if inc_status == "INCIDENT_PERSISTENCE_FAILURE" else "COMPLIANCE_FAILURE")

        # J. SINGLE ATOMIC SQLITE TRANSACTION: APPROVED DATA + METADATA + OUTCOME + WATERMARK COMMIT TOGETHER!
        with sqlite_begin_immediate() as tx:
            payload_id = insert_raw_payload_manifest(tx, manifest_payload)  # Filtered manifest ONLY
            apply_approved_data_upserts(tx, approved_batch, payload_id, run_id)
            insert_revision_and_non_value_audit_metadata(tx, approved_batch, blocked_audit_metadata, payload_id, run_id)
            record_partition_outcome(tx, run_id, partition_key, status="COMPLETED")
            update_watermark_inside_tx(tx, dataset_code, partition_key)
            tx.commit()  # Data and watermark commit atomically here; rollback leaves BOTH unchanged!

        return CompletedResult(partition_key, cleanup_verified=True)

    except Exception as exc:
        # Step 1-6: Release row/validated refs immediately; close open FDs BEFORE Windows unlink; sanitize error; clear inactive traceback frames; NEVER mask dual failures!
        row = None
        validated = None
        sanitized_original_error_code = map_sanitized_error_code(exc)
        log_sanitized_failure(run_id, dataset_code, sanitized_original_error_code)
        if ephemeral_dir is not None:
            close_any_open_handles(ephemeral_dir)
        clear_inactive_traceback_frames(exc.__traceback__)  # Safely handles RuntimeError on running frames
        cleanup_verified = True if ephemeral_dir is None else delete_and_verify_ephemeral_dir(ephemeral_dir)
        if not cleanup_verified:
            inc_status = _record_incident_with_fallback(
                dataset_code, run_id, partition_key,
                error_code=f"{sanitized_original_error_code}|CLEANUP_FAILED",
                policy_hash=ds_policy.policy_version_hash,
            )
            return BlockedResult(inc_status if inc_status == "INCIDENT_PERSISTENCE_FAILURE" else "COMPLIANCE_FAILURE")
        inc_status = _record_incident_with_fallback(
            dataset_code, run_id, partition_key, sanitized_original_error_code, ds_policy.policy_version_hash
        )
        if inc_status == "INCIDENT_PERSISTENCE_FAILURE":
            return BlockedResult("INCIDENT_PERSISTENCE_FAILURE")
        raise
    finally:
        # Step 7: Deterministic in-memory reference cleanup on EVERY exit path.
        # Honest limits: .close()/.clear()/del/traceback.clear_frames() release Python references ONLY; they do NOT erase OS caches/swap/SSD flash!
        if ephemeral_dir is not None:
            close_any_open_handles(ephemeral_dir)
        approved_batch.clear()
        blocked_audit_metadata.clear()
        manifest_payload = None
        row = None
        validated = None
        del approved_batch, blocked_audit_metadata
```

---

## 4. Layered Metadata-Only Compliance Incident Mechanism (`Fix 2`, `Phase 3D.3.2.6` & `Phase 3D.3.2.7` Corrections)

Full schema, partial-write, and failure-recovery specifications live in [`PHASE_3D_3_2_6_METADATA_SCHEMA_SPECIFICATION.json`](./PHASE_3D_3_2_6_METADATA_SCHEMA_SPECIFICATION.json), [`PHASE_3D_3_2_6_INCIDENT_DURABILITY_SPECIFICATION.md`](./PHASE_3D_3_2_6_INCIDENT_DURABILITY_SPECIFICATION.md), and [`PHASE_3D_3_2_7_JSONL_FAILURE_AND_RECOVERY_SPECIFICATION.md`](./PHASE_3D_3_2_7_JSONL_FAILURE_AND_RECOVERY_SPECIFICATION.md). **Conceptual specification only (no production DDL created):**

1. **Primary Sink:** Dedicated `faostat_compliance_incidents` conceptual SQLite store written via an independent autocommit connection (zero shared transaction with main ingestion).
2. **Secondary Fallback Sink:** Independently managed durable metadata-only sink (5-tier failure-domain hierarchy: two files on one disk are **never** independent failure domains; prefer separate physical device or sanitized remote endpoint) using UTF-8 JSONL (`O_WRONLY | O_CREAT | O_APPEND`, bounded cross-process lock wait, `MAX_INCIDENT_RECORD_BYTES = 4096` pre-write validation, explicit partial-write continuation loop vs. zero-byte write fail, `flush() + os.fsync()` + OS dir-sync caveat). Neither `write()`, `O_APPEND`, nor locking independently guarantees atomicity/durability. Torn/corrupt/conflicting JSONL or unavailable journals on startup enforce `CORRUPT_FALLBACK_RECORD_DETECTED` / `INCIDENT_RECONCILIATION_CONFLICT` + `COMPLIANCE_HALT_ACTIVE`.
3. **Canonical 14 Permitted Metadata Fields ONLY (No Additional Fields Permitted):** `incident_id`, `incident_type`, `dataset_code`, `import_run_id`, `partition_identifier`, `timestamp_utc`, `failure_category`, `error_code`, `cleanup_outcome`, `process_state`, `watermark_state`, `policy_version_hash`, `resolution_status`, `operator_acknowledgement_status`.
4. **Separate Deduplication Metadata Structure (`faostat_incident_dedup_state`):** Deduplication counters (`dedup_key = (dataset_code, import_run_id, partition_identifier, incident_type, error_code)`, `first_seen_utc`, `last_seen_utc`, `occurrence_count`) live **strictly outside** the canonical 14-field payload under identical zero-source-value restrictions (`RETENTION_POLICY_PENDING`, conceptual only).
5. **Strictly Prohibited Contents:** Raw CSV rows, prices, production quantities, numeric source values, original ZIP/CSV content, base64/hex encoded source values, encrypted source-value blobs, unredacted exception strings exposing source records, and API credentials/access tokens.
6. **Dual-Sink Failure & Startup-Default Fail-Closed Lock (`INCIDENT_PERSISTENCE_FAILURE`):** If **BOTH** primary and secondary sinks fail, do **NOT** claim an incident or halt marker was durably recorded, return explicit **`INCIDENT_PERSISTENCE_FAILURE`**, keep dataset halted, never resume or advance watermark, and enforce startup-default fail-closed denial whenever previous state cannot be reconciled. Retention stays **`RETENTION_POLICY_PENDING`**.

---

## 5. Additional Architectural Safeguards (`Items 5–8`)

5. **Safe Raw-Payload Retention (`13` Locations):** Mixed archives (`QCL`, `PP`, `RL`) follow `FULL_ARCHIVE_PROHIBITED_FILTERED_PERSISTENCE_ONLY_AFTER_DATASET_AND_RECORD_APPROVAL_AND_RETENTION_POLICY_SIGNOFF`; retention spans remain **`RETENTION_POLICY_PENDING`**.
6. **Transaction & OS Edge-Case Guarantees:** Accounts for Windows `WinError 32` file locks (explicit stream `.close()` before unlink), ephemeral WAL/journal cleanup, crash recovery orphan sweep on startup, disk-full/permission errors, and honest limits of memory erasure (`del`/`clear`/`gc` do not cryptographically erase heap/OS caches/SSD flash blocks — see [`PHASE_3D_3_2_3_CLEANUP_TRANSACTION_SEQUENCE.md`](./PHASE_3D_3_2_3_CLEANUP_TRANSACTION_SEQUENCE.md) and [`PHASE_3D_3_2_6_PYTHON_CLEANUP_SPECIFICATION.md`](./PHASE_3D_3_2_6_PYTHON_CLEANUP_SPECIFICATION.md)).
7. **Locked 13-Stage Cleanup & Atomic Commit Ordering (Design Requirement Only):** `GENERATOR_CLOSE -> ZIP_CSV_HANDLES_CLOSE -> TEMPORARY_REFERENCES_RELEASE -> EXCEPTION_METADATA_SANITIZE -> TRACEBACK_FRAME_CLEANUP_WHERE_SAFE -> TEMP_DIRECTORY_CLEANUP -> CLEANUP_VERIFIED -> DB_BEGIN_IMMEDIATE -> APPROVED_DATA_UPSERTS -> REVISION_AND_AUDIT_METADATA -> PARTITION_OUTCOME_UPDATE -> WATERMARK_UPDATE -> DB_COMMIT` (`WATERMARK_UPDATE` commits atomically with data; rollback leaves BOTH unchanged).
8. **Idempotency & License Re-Evaluation:** Filtered manifest hashes + `policy_version_hash` re-evaluation reset datasets to `LICENSE_REVIEW_PENDING` if terms or permissions change.
