# AgroPulse-AI — Phase 3D.3.2.2: Safe Transient FAOSTAT Ingestion & Rights Enforcement Architecture

**Repository:** `C:\AgroPulseAI\AgroPulse-AI`  
**Status:** **DESIGN SPECIFICATION ONLY** — Zero production adapter code implemented, zero FAOSTAT ingestion run, zero SQLite tables created.  
**Normative JSON Policies:**
- [`PHASE_3D_3_2_2_SOURCE_ELIGIBILITY_MATRIX.json`](./PHASE_3D_3_2_2_SOURCE_ELIGIBILITY_MATRIX.json)
- [`PHASE_3D_3_2_2_THIRD_PARTY_RIGHTS_GATING.json`](./PHASE_3D_3_2_2_THIRD_PARTY_RIGHTS_GATING.json)

---

## 0. Reality Check: Existing Implemented State vs. Proposed Future Design

| Layer | Existing Implemented Behavior | Proposed Phase 3D.3.2.2 Future Behavior |
|---|---|---|
| **FAOSTAT Ingestion** | **NONE.** Zero FAOSTAT tables, adapters, cron jobs, or API endpoints exist in `agropulse_market.db` or `backend/`. | Transient dual-gate pipeline checking Dataset + Record rights *before* any persistent write. |
| **`raw_ingestion_payloads`** | Used only by Phase 3D.2 (EC Agri-Food, World Bank Pink Sheet, NASA POWER) storing `raw_payload TEXT` + `payload_sha256`. | Prohibited from storing unfiltered FAOSTAT mixed CSV/ZIP archives containing unverified `Flag = 'X'` rows. |
| **Raw Bulk ZIPs** | Zero FAOSTAT ZIPs stored inside `C:\AgroPulseAI\AgroPulse-AI`; Phase 3D.3.1 inspection ZIPs exist only in untracked external scratch. | Downloaded transiently to isolated ephemeral temp directory; **MUST** be purged and cleanup-verified before task exit. |
| **Legal Permission** | **Unresolved.** `QCL`, `PP`, `RL` are `LICENSE_REVIEW_PENDING` (not assumed internal-approved); commercial/redistribution **`BLOCKED`**. | Ingestion stays disabled unless internal legal/governance sign-off + FAO clarifications (`FAO-Q1`–`FAO-Q5`) unlock specific rights. |

---

## 1. Dual Rights Gate Before Persistence

Every future ingestion path evaluates **two independent, non-overridable gates** BEFORE persisting any data or archive:

1. **Dataset-Level Gate (`9` states):** `TECHNICALLY_VERIFIED`, `LICENSE_REVIEW_PENDING`, `WRITTEN_CLARIFICATION_REQUIRED`, `ELIGIBLE_FOR_APPROVED_INTERNAL_USE`, `ELIGIBLE_FOR_APPROVED_DISPLAY`, `ELIGIBLE_FOR_APPROVED_COMMERCIAL_USE`, `ELIGIBLE_FOR_APPROVED_REDISTRIBUTION`, `BLOCKED`, `MANUAL_REVIEW_REQUIRED`.
   - *Rule:* Public HTTP accessibility never grants approval. `RFN` (`22,699 X`) & `RP` (`7,333 X`) stay at **`MANUAL_REVIEW_REQUIRED`**; `CP` & `TCL` stay **`BLOCKED`**. Even `QCL`/`PP`/`RL` start at **`LICENSE_REVIEW_PENDING`** (not assumed internal-approved) and have **`commercial_gate = BLOCKED`**.
2. **Record-Level Gate (`6` states):** Evaluated per row on `(flag, source_organization, note, dataset_rights, intended_use, retention_auth, redistribution_auth)`: `THIRD_PARTY_RIGHTS_UNVERIFIED`, `RIGHTS_VERIFIED_FOR_INTERNAL_USE`, `RIGHTS_VERIFIED_FOR_DISPLAY`, `RIGHTS_VERIFIED_FOR_REDISTRIBUTION`, `RIGHTS_DENIED`, `MANUAL_REVIEW_REQUIRED`.
   - *Invariant:* `effective_authorization = dataset_gate(use) AND record_gate(use)`. Neither gate may override the other.

---

## 2. Transient Processing Sequence Diagram (`Mermaid`)

```mermaid
sequenceDiagram
    autonumber
    participant Sched as "Orchestrator"
    participant DsGate as "Dataset Rights Gate"
    participant Ephem as "Restricted Ephemeral Workspace"
    participant RecGate as "Record Rights Gate"
    participant DB as "SQLite Isolated Tables (BEGIN IMMEDIATE)"
    participant Audit as "Rights Audit & Compliance Log"

    Sched->>DsGate: Evaluate dataset_code & intended_use
    alt Dataset Gate is BLOCKED / LICENSE_REVIEW_PENDING / MANUAL_REVIEW_REQUIRED
        DsGate-->>Sched: Fail-Closed Abort (0 downloads, watermark unchanged)
    else Dataset Approved for Transient Strip + Internal Storage
        DsGate-->>Sched: Authorized Dataset Policy + Release Spec
        Sched->>Ephem: Download archive into isolated temp_dir
        Sched->>Ephem: Verify HTTPS status, completeness & ZIP integrity
        alt Partial Download or Source Identity Unknown
            Sched->>Ephem: Purge temp_dir immediately
            Sched-->>Audit: Log FAILED run (watermark unchanged)
        else Complete Archive Verified
            loop Stream-Parse Records Without Persisting Full Archive
                Ephem->>RecGate: Inspect flag, note, source_org (no Value in logs)
                alt flag == 'X' or Rights != VERIFIED_FOR_INTERNAL_USE
                    RecGate-->>Audit: Stage non-value metadata ONLY (exclude Value/Price/Qty)
                else flag IN ('A','E','I','B','P') and Authorized
                    RecGate-->>DB: Stage validated record + compute filtered manifest
                end
            end
            DB->>DB: Atomic Transaction: target upsert + revision_log + non-value metadata + watermark
            alt Transaction Fails
                DB-->>Audit: ROLLBACK transaction (watermark unchanged)
            end
        end
        Sched->>Ephem: Delete temp archive & extracted files (try/finally)
        Sched->>Ephem: Verify 0 residual bytes in temp_dir
        alt Cleanup Verification Fails
            Ephem-->>Audit: Raise COMPLIANCE_INCIDENT (CRITICAL)
        end
    end
```

---

## 3. Conceptual Transient Pipeline Pseudocode (Non-Production Design)

```python
# CONCEPTUAL DESIGN ONLY — DO NOT IMPLEMENT IN PHASE 3D.3.2.2

def run_faostat_partition_safe(dataset_code: str, intended_use: str, partition_key: str):
    # 1. Fail closed at Dataset Gate BEFORE any download
    ds_policy = evaluate_dataset_rights_gate(dataset_code, intended_use)
    if not ds_policy.allows_temporary_processing or not ds_policy.allows_persistent_target(intended_use):
        record_blocked_run(dataset_code, partition_key, reason=ds_policy.gate_state)
        return BlockedResult(ds_policy.gate_state)  # Watermark NEVER advances

    ephemeral_dir = create_restricted_ephemeral_workspace(dataset_code, partition_key)
    run_id = start_ingestion_run(dataset_code, partition_key, watermark_lock=True)

    try:
        # 2. Download into restricted ephemeral workspace (not workspace/DB/cloud)
        archive_path = download_with_content_length_check(dataset_code, ephemeral_dir)
        assert is_complete_archive(archive_path) and matches_expected_dataset(archive_path, dataset_code)

        # 3. Verify source identity & duplicate filtered manifest (do NOT blindly trust hash for X retention)
        archive_sha256 = compute_sha256(archive_path)
        if ds_policy.metadata_hash_permitted and is_already_completed_manifest(dataset_code, partition_key, archive_sha256):
            return IdempotentSkipResult(partition_key)

        approved_rows = []
        blocked_audit_metadata = []

        # 4 & 5. Stream-parse transiently without copying raw archive into SQLite
        for row in stream_parse_csv_from_zip(archive_path):
            # Sanitized exception/log handling guarantees row['Value'] is NEVER logged
            rec_gate = evaluate_record_rights_gate(row, ds_policy, intended_use)

            if not rec_gate.authorized_for_storage:
                # NEVER copy numeric Value, price, quantity, raw CSV row, or reversible encoding!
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
                continue

            # 6. Validate missing Flag M/L vs explicit 0.0, country/crop rules
            validated = validate_approved_non_x_row(row, dataset_code)
            if validated.is_accepted:
                approved_rows.append(validated)

        # 7 & 8. Persist atomically ONLY authorized rows + non-value audit metadata
        with sqlite_begin_immediate() as tx:
            manifest_payload = build_filtered_manifest_json(dataset_code, approved_count=len(approved_rows), skipped_x=len(blocked_audit_metadata))
            payload_id = insert_raw_payload_manifest(tx, manifest_payload)  # NEVER unfiltered full CSV!
            apply_revisions_and_upserts(tx, approved_rows, payload_id, run_id)
            insert_non_value_audit_metadata(tx, blocked_audit_metadata)
            record_partition_outcome(tx, run_id, partition_key, status="COMPLETED")
            advance_watermark(tx, dataset_code, partition_key)
            tx.commit()

    except Exception as exc:
        # Fail closed: sanitize exception string, never log Flag='X' Value, never advance watermark
        log_sanitized_failure(run_id, dataset_code, sanitize_error(exc))
        raise
    finally:
        # 9 & 10. Mandatory ephemeral purge + cleanup verification
        purged_ok = force_delete_directory_tree(ephemeral_dir)
        if not purged_ok or directory_exists_or_nonempty(ephemeral_dir):
            emit_compliance_incident(
                severity="CRITICAL",
                run_id=run_id,
                dataset_code=dataset_code,
                incident_type="EPHEMERAL_CLEANUP_FAILURE",
                detail=f"Residual files detected after run in {ephemeral_dir}; watermark advancement frozen."
            )
```

---

## 4. Architectural Safeguards Summary (Items 5–12)

5. **Safe Raw-Payload Retention (`13` Locations):** Full policy in [`PHASE_3D_3_2_2_THIRD_PARTY_RIGHTS_GATING.json`](./PHASE_3D_3_2_2_THIRD_PARTY_RIGHTS_GATING.json). Mixed archives (`QCL`, `PP`, `RL`) are **prohibited** from unfiltered storage across `raw_ingestion_payloads`, SQLite staging, temp dirs, logs, error traces, CLI stdout/stderr, debug dumps, backups, exports, workspaces, CI artifacts, cloud storage, and monitoring tags. All unapproved retention durations are explicitly labeled **`RETENTION_POLICY_PENDING`**.
6. **Atomic Partition Transactions:** Upserts, `faostat_revision_log` writes, non-value `faostat_third_party_rights_audit` rows, `ingestion_partition_outcomes`, and `source_watermarks` share one `BEGIN IMMEDIATE ... COMMIT` transaction. Any error triggers full `ROLLBACK`.
7. **Watermark Protection:** `source_watermarks` may advance ONLY inside a committed, verified non-partial transaction where cleanup also succeeded (`partial` / `failed` / `blocked` / cleanup-incident partitions never advance watermarks).
8. **Idempotency:** Filtered manifest digests + composite unique keys + unchanged-row `(value, unit, flag, note)` skipping ensure repeated imports produce zero duplicate rows or duplicate audit entries.
9. **Cleanup Verification:** Every run verifies zero bytes remain under `ephemeral_dir` inside `finally:` before clearing active incident gates.
10. **Compliance Incident Handling:** Residual files after run, unexpected `Flag = 'X'` value detected in SQLite/logs/backups, or bypassing rights gates emits a `CRITICAL` `COMPLIANCE_INCIDENT`, halts downstream ingestion for that dataset, and flags backups for sanitization.
11. **Audit Metadata Minimization:** Zero numeric `value`, `price`, `quantity`, raw CSV row, or reversible encoding is stored for unresolved `Flag = 'X'` records. A metadata audit row or payload hash **never** authorizes archiving prohibited source data.
12. **License Change Re-Evaluation:** Store `policy_version_hash` / `license_snapshot_date` alongside dataset rights decisions; if FAO terms (`db-terms-of-use/en/`), dataset metadata (`datasets_E.json`), or third-party approvals change, automatically transition affected datasets back to `LICENSE_REVIEW_PENDING` / `MANUAL_REVIEW_REQUIRED` until re-verified.
