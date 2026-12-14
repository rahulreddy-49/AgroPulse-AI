# AgroPulse-AI — Phase 3D.2.1 Transaction Boundaries & Resume Design

**Component Scope:** `ExternalDataRepository`, `EcAgriFoodCerealAdapter`, `WorldBankPinkSheetAdapter`, `NasaPowerClimateAdapter`  

---

## 1. Logical Unit of Atomicity (Per-Partition Transaction)

Global cross-country or cross-market transactions are intentionally **not** used because discarding already validated, independent partitions (e.g., `FR` cereals or `Nagpur` weather) when another independent partition fails (`DE` HTTP 503) destroys valid work and forces needless upstream re-fetches.

Instead, every partition (one EC EU Member State, one World Bank workbook pass, or one verified-coordinate NASA POWER market point) executes inside a single SQLite ACID transaction protected by `ExternalDataRepository._write_lock`:

1. **`commit_benchmark_partition_atomic(...)` / `commit_weather_partition_atomic(...)`:**
   Executes all writes for a partition on **one** `sqlite3.Connection` context:
   1. `raw_ingestion_payloads` — `SELECT` / `INSERT` idempotent by `(source_id, request_signature, payload_sha256)`.
   2. `external_rejected_records` — `INSERT OR IGNORE` idempotent by unique index `idx_ext_rejected_unique(source_id, record_identifier, reason, raw_record_json)`.
   3. Observation batch (`international_commodity_benchmarks` or `weather_daily_observations`) — `INSERT OR IGNORE` by composite observation `UNIQUE` key referencing `payload_id`.
   4. `source_watermarks` — `INSERT ... ON CONFLICT DO UPDATE` executed **only** when `advance_watermark == True` and `completed_date` is known.
   5. `ingestion_partition_outcomes` — upserts `(run_id, partition_key)` telemetry (`status`, counts, `watermark_advanced`, `completed_date`).

   **Rollback Guarantee:** Any `sqlite3` error or exception inside steps 1–5 rolls back the entire SQLite connection transaction automatically, leaving **zero orphaned `raw_ingestion_payloads`**, **zero partial observations**, **zero rejected records**, and **unchanged `source_watermarks`** for that partition. After catching the exception safely, the adapter calls `record_failed_partition_atomic(...)` to record a `'failed'` outcome (with scrubbed error text) without advancing any watermark.

2. **`record_failed_partition_atomic(...)`:**
   Used for blocked missing-coordinate markets, HTTP 4xx/5xx/429 responses, JSON decode failures, unexpected API schemas, or rolled-back partition DB errors. It logs optional non-retryable raw payload evidence and/or blocked-market rejected rows plus an `ingestion_partition_outcomes` row with `watermark_advanced = 0` (`completed_date = NULL`), leaving `source_watermarks` untouched.

---

## 2. Run Outcome Semantics

Each run in `ingestion_runs` + adapter return summary strictly distinguishes:

| Final `status` | `outcome_classification` | Condition |
|---|---|---|
| `completed` | `success` | All requested partitions succeeded (`succeeded_partitions > 0` and `not errors`) |
| `partial` | `partial` | At least one partition succeeded AND at least one partition failed or was blocked |
| `failed` | `failed` | Zero partitions succeeded (`succeeded_partitions == 0`) or fatal top-level failure before partitions completed |

Within EC Agri-Food (`EcAgriFoodCerealAdapter`) and World Bank (`WorldBankPinkSheetAdapter`), if `available_in_response > max_records_per_country` or `max_rows` truncates output:
- Partition status is recorded as `partial_truncated`.
- `advance_watermark` is set to `False` so incomplete bounded slices never falsely mark a full date partition as complete.

---

## 3. Idempotent Retry & Resume Semantics

- **Safe Re-Execution (At-Least-Once Fetch, Idempotent Persistence):**
  - Re-running an entire multi-country or multi-market command after a `partial` or `failed` run does **not** require manual DB cleanup:
    - Previously completed partitions match existing `raw_ingestion_payloads` SHA-256 + request signature (`existing["id"]`), existing `external_rejected_records` (`idx_ext_rejected_unique` -> `INSERT OR IGNORE`), and existing observations (composite `UNIQUE` keys -> `INSERT OR IGNORE`, surfaced accurately as `duplicates` / `rejected_duplicates_skipped`).
    - Previously failed partitions insert newly recovered observations, write partition outcomes, and advance their watermarks once completed cleanly.
- **Not Claimed as Strictly Exactly-Once Delivery:** Upstream HTTP GET calls remain standard at-least-once network fetches upon retry; deduplication guarantees idempotent **storage** in SQLite (`raw_ingestion_payloads`, `international_commodity_benchmarks`, `weather_daily_observations`, `external_rejected_records`) when upstream keys match.

---

## 4. Credential & Sensitive Data Redaction

Before storing `error_message` or failed HTTP text in SQLite (`ingestion_runs`, `ingestion_partition_outcomes`, `raw_ingestion_payloads`) or returning error lists from adapters, `redact_sensitive_text()` (`backend/services/external_adapters/base.py`) replaces `api_key=...`, `key=...`, `token=...`, `access_token=...`, `secret=...`, `password=...`, and `Bearer <token>` values with `[REDACTED]`.

