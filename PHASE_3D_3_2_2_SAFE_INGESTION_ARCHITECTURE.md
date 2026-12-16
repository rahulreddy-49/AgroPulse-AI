# AgroPulse-AI — Phase 3D.3.2.2 / 3D.3.2.3: Safe Transient FAOSTAT Ingestion & Rights Enforcement Architecture

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Status:** **DESIGN SPECIFICATION ONLY** — Zero production adapter code implemented, zero FAOSTAT ingestion run, zero SQLite tables created.  
**Normative Companion Policies:**
- [`PHASE_3D_3_2_2_SOURCE_ELIGIBILITY_MATRIX.json`](./PHASE_3D_3_2_2_SOURCE_ELIGIBILITY_MATRIX.json)
- [`PHASE_3D_3_2_2_THIRD_PARTY_RIGHTS_GATING.json`](./PHASE_3D_3_2_2_THIRD_PARTY_RIGHTS_GATING.json)
- [`PHASE_3D_3_2_3_CLEANUP_TRANSACTION_SEQUENCE.md`](./PHASE_3D_3_2_3_CLEANUP_TRANSACTION_SEQUENCE.md)
- [`PHASE_3D_3_2_3_COMPLIANCE_STATE_MATRIX.json`](./PHASE_3D_3_2_3_COMPLIANCE_STATE_MATRIX.json)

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
            Sched->>Ephem: Purge temp_dir immediately
            Sched-->>Inc: Log metadata-only FAILED/INCIDENT (watermark unchanged)
        else Complete Archive Verified
            loop D-G. Stream-Parse & Validate Record-by-Record (Zero Disk Staging Table)
                Ephem->>RecGate: Inspect flag, source_org, note, dataset & record rights (no auto-trust on Flag A/E)
                alt Not Explicitly Authorized for Intended Use (e.g. Flag X or Unverified A/E)
                    RecGate-->>Batch: Append ZERO-VALUE audit metadata pointer ONLY (drop Value/Price/Qty)
                else Dual-Authorized (Dataset + Record Rights Verified for Intended Use)
                    RecGate-->>Batch: Validate & append to bounded in-memory approved_batch
                end
            end
            Sched->>Ephem: H. Close ZIP/CSV handles, clear unverified buffers, delete archive/CSVs/temp_dir/WAL temp files
            Sched->>Ephem: I. Verify 0 residual temporary artifacts exist
            alt Cleanup Verification FAILS (Locked/Unlinked/Residual Files)
                Sched->>Inc: Write metadata-only Compliance Incident (autocommit), halt subsequent partitions
                Sched-->>Sched: Discard in-memory batch & return COMPLIANCE_FAILURE (0 DB commit, 0 watermark advance)
            else Cleanup Verification SUCCEEDS
                Sched->>DB: J. BEGIN IMMEDIATE -> manifest + approved upserts + revision_log + non-value audit + partition COMPLETED + advance watermark
                alt Final DB Transaction Fails
                    DB-->>DB: ROLLBACK (watermark unchanged)
                    Sched->>Inc: Log sanitized metadata-only DB failure incident
                else Final DB Transaction Succeeds
                    DB-->>Sched: COMMIT OK (cleanly close & checkpoint WAL)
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
    # A. Fail closed at Dataset Gate AND compliance-halt check BEFORE any download
    if has_unresolved_compliance_halt(dataset_code):
        return BlockedResult("COMPLIANCE_HALT_ACTIVE")

    ds_policy = evaluate_dataset_rights_gate(dataset_code, intended_use)
    if not ds_policy.explicitly_approved_for(intended_use):
        record_blocked_run(dataset_code, partition_key, reason=ds_policy.gate_state)
        return BlockedResult(ds_policy.gate_state)  # Watermark NEVER advances

    ephemeral_dir = create_restricted_ephemeral_workspace(dataset_code, partition_key)
    run_id = start_ingestion_run(dataset_code, partition_key, watermark_lock=True)

    approved_batch = []
    blocked_audit_metadata = []
    manifest_payload = None
    cleanup_verified = False

    try:
        # B-C. Download into restricted ephemeral workspace; abort if partial/unknown
        archive_path = download_with_content_length_check(dataset_code, ephemeral_dir)
        assert is_complete_archive(archive_path) and matches_expected_dataset(archive_path, dataset_code)

        archive_sha256 = compute_sha256(archive_path)
        if ds_policy.metadata_hash_permitted and is_already_completed_manifest(dataset_code, partition_key, archive_sha256):
            cleanup_verified = delete_and_verify_ephemeral_dir(ephemeral_dir)
            if not cleanup_verified:
                return _handle_cleanup_failure(dataset_code, run_id, partition_key, ds_policy.policy_version_hash)
            return IdempotentSkipResult(partition_key)

        # D-G. Stream-parse inside strict closed context managers (releases Windows locks before unlink!)
        # NEVER persist restricted/unverified records to any SQLite staging table while waiting for commit.
        for row in stream_parse_csv_closing_handles(archive_path):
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
                clear_transient_row_references(row)
                continue

            validated = validate_approved_record(row, dataset_code)
            clear_transient_row_references(row)
            if validated.is_accepted:
                approved_batch.append(validated)

        manifest_payload = build_filtered_manifest_json(
            dataset_code, approved_count=len(approved_batch), restricted_skipped=len(blocked_audit_metadata)
        )

    except Exception as exc:
        cleanup_verified = delete_and_verify_ephemeral_dir(ephemeral_dir)
        log_sanitized_failure(run_id, dataset_code, sanitize_error(exc))  # Never exposes source values
        if not cleanup_verified:
            _handle_cleanup_failure(dataset_code, run_id, partition_key, ds_policy.policy_version_hash)
        raise

    # H-I. DELETE TEMP ARTIFACTS & VERIFY CLEANUP **STRICTLY BEFORE** FINAL DB COMMIT!
    cleanup_verified = delete_and_verify_ephemeral_dir(ephemeral_dir)
    if not cleanup_verified:
        approved_batch.clear()  # Discard uncommitted approved records
        blocked_audit_metadata.clear()
        return _handle_cleanup_failure(dataset_code, run_id, partition_key, ds_policy.policy_version_hash)

    # J. FINAL ATOMIC DB COMMIT & WATERMARK ADVANCE ONLY AFTER CLEANUP VERIFICATION PASSED
    with sqlite_begin_immediate() as tx:
        payload_id = insert_raw_payload_manifest(tx, manifest_payload)  # Filtered manifest ONLY
        apply_revisions_and_upserts(tx, approved_batch, payload_id, run_id)
        insert_non_value_audit_metadata(tx, blocked_audit_metadata)
        record_partition_outcome(tx, run_id, partition_key, status="COMPLETED")
        advance_watermark(tx, dataset_code, partition_key)
        tx.commit()

    return CompletedResult(partition_key, cleanup_verified=True)
```

---

## 4. Safe Metadata-Only Compliance Incident Mechanism (`Fix 3`)

Full schema/policy details live in [`PHASE_3D_3_2_2_THIRD_PARTY_RIGHTS_GATING.json`](./PHASE_3D_3_2_2_THIRD_PARTY_RIGHTS_GATING.json) (`compliance_incident_metadata_policy`) and [`PHASE_3D_3_2_3_CLEANUP_TRANSACTION_SEQUENCE.md`](./PHASE_3D_3_2_3_CLEANUP_TRANSACTION_SEQUENCE.md). **Conceptual specification only (no production DDL created):**

1. **Where Incidents Are Stored:** Conceptual append-only `faostat_compliance_incidents` store written on a **standalone autocommit SQLite connection** (never sharing the roll-back-prone main ingestion transaction) + structured sanitized observability sink.
2. **14 Permitted Metadata Fields ONLY:** `incident_id`, `incident_type`, `dataset_code`, `import_run_id`, `partition_identifier` (non-sensitive composite code only), `timestamp_utc`, `failure_category`, `error_code`, `cleanup_outcome`, `process_state`, `watermark_state`, `policy_version_hash`, `resolution_status` (`OPEN` / `INVESTIGATING` / `RESOLVED`), `operator_acknowledgement_status`.
3. **Strictly Prohibited Contents:** Raw CSV lines, numeric source values, prices, production quantities, restricted third-party records, original archive bytes, base64/hex encodings, encrypted value blobs, and raw exception strings containing source row data.
4. **Alerts, Halt & Operator Resolution:** Emitting any `CRITICAL` incident (`CLEANUP_VERIFICATION_FAILED`, `CRASH_RECOVERY_ORPHAN_ARTIFACT`, `RIGHTS_GATE_BYPASS_ATTEMPT`) automatically sets an unresolved halt lock on `dataset_code` (`has_unresolved_compliance_halt == True`), freezing watermark advancement and blocking all subsequent partitions until an operator inspects disk/state, resolves orphaned files, records acknowledgement, and clears the lock. Retention stays **`RETENTION_POLICY_PENDING`**.

---

## 5. Additional Architectural Safeguards (Items 5–12)

5. **Safe Raw-Payload Retention (`13` Locations):** Mixed archives (`QCL`, `PP`, `RL`) follow `FULL_ARCHIVE_PROHIBITED_FILTERED_PERSISTENCE_ONLY_AFTER_DATASET_AND_RECORD_APPROVAL_AND_RETENTION_POLICY_SIGNOFF`; retention spans remain **`RETENTION_POLICY_PENDING`**.
6. **Transaction & OS Edge-Case Guarantees:** Accounts for Windows `WinError 32` file locks (explicit stream `.close()` before unlink), ephemeral WAL/journal cleanup, crash recovery orphan sweep on startup, disk-full/permission errors, and honest limits of memory erasure (`del`/`gc.collect()`/`unlink` do not cryptographically wipe OS page caches or SSD flash wear-leveling blocks — see [`PHASE_3D_3_2_3_CLEANUP_TRANSACTION_SEQUENCE.md`](./PHASE_3D_3_2_3_CLEANUP_TRANSACTION_SEQUENCE.md)).
7. **Watermark Protection:** `source_watermarks` can advance ONLY inside Step `J` *after* Step `I` confirms cleanup succeeded.
8. **Idempotency & License Re-Evaluation:** Filtered manifest hashes + `policy_version_hash` re-evaluation reset datasets to `LICENSE_REVIEW_PENDING` if terms or permissions change.
