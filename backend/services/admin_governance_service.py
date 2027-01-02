"""
P4.1 Workstream 1 — Safe Read-Only Admin Governance, Data Dictionary & CSV Preview Service.

Guarantees:
- Reads `agropulse_market.db` strictly with `?mode=ro` and `PRAGMA query_only = ON`.
- Exposes bounded pagination and non-sensitive projections (never returns raw `.env` secrets,
  credential tokens, unredacted password hashes, or uncurated personal fields).
- Validates `/upload/preview` CSV files deterministically without calling `train_on_csv` or
  touching production `.joblib` model artifacts.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile
from typing import Any, Callable, Dict, List, Literal, Optional

from services.app_db import AppDatabase
from services.gemini_service import DEFAULT_GEMINI_MODEL, FALLBACK_GEMINI_MODELS
from services.groq_service import DEFAULT_GROQ_MODEL, FALLBACK_GROQ_MODELS


class AdminGovernanceService:
    """Read-only governance aggregator, schema dictionary, and non-mutating CSV preview helper."""

    def __init__(
        self,
        *,
        app_db_provider: Callable[[], AppDatabase],
        market_db_path_provider: Callable[[], Path],
        crop_model_provider: Callable[[], Any],
        statistical_forecast_provider: Callable[[], Any],
        groq_service_provider: Callable[[], Any],
        gemini_service_provider: Callable[[], Any],
    ) -> None:
        self._get_app_db = app_db_provider
        self._get_market_db_path = market_db_path_provider
        self._get_crop_model = crop_model_provider
        self._get_statistical_forecast_service = statistical_forecast_provider
        self._get_groq_service = groq_service_provider
        self._get_gemini_service = gemini_service_provider

    def _connect_market_ro(self) -> sqlite3.Connection:
        resolved = Path(self._get_market_db_path()).resolve()
        if not resolved.exists() or not resolved.is_file():
            raise FileNotFoundError("Verified market SQLite database is unavailable.")
        conn = sqlite3.connect(f"file:{resolved.as_posix()}?mode=ro", uri=True, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = ON;")
        return conn

    def get_operational_config_summary(
        self,
        *,
        rate_limiter: Any,
        strict_env: bool,
        production_config_status: Dict[str, Any],
        placeholder_admin_keys: set[str],
        placeholder_secret_keys: set[str],
    ) -> Dict[str, Any]:
        """Return safe CONFIGURED / NOT_CONFIGURED / UNAVAILABLE runtime statuses with zero secrets."""
        admin_key = os.getenv("ADMIN_API_KEY", "").strip()
        admin_key_ok = bool(admin_key and admin_key.lower() not in placeholder_admin_keys and len(admin_key) >= 16)

        secret_key = os.getenv("SECRET_KEY", "").strip()
        secret_key_ok = bool(secret_key and secret_key.lower() not in placeholder_secret_keys and len(secret_key) >= 16)

        data_gov_key = os.getenv("DATA_GOV_API_KEY", "").strip()
        data_gov_ok = bool(data_gov_key)

        groq_svc = self._get_groq_service()
        gemini_svc = self._get_gemini_service()

        groq_key = os.getenv("GROQ_API_KEY", "").strip()
        groq_disabled = bool(getattr(groq_svc, "_disabled_due_to_auth", False))
        groq_client_ready = bool(getattr(groq_svc, "client", None) is not None)
        if groq_disabled:
            groq_status = "UNAVAILABLE"
        elif groq_key and groq_client_ready:
            groq_status = "CONFIGURED"
        else:
            groq_status = "NOT_CONFIGURED"

        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        gemini_disabled = bool(getattr(gemini_svc, "_disabled_due_to_auth", False))
        if gemini_disabled:
            gemini_status = "UNAVAILABLE"
        elif gemini_key:
            gemini_status = "CONFIGURED"
        else:
            gemini_status = "NOT_CONFIGURED"

        rl_status = (
            rate_limiter.get_runtime_status()
            if rate_limiter is not None and hasattr(rate_limiter, "get_runtime_status")
            else {
                "backend": rate_limiter.store.backend_name if rate_limiter is not None else "unknown",
                "shared": bool(rate_limiter.store.is_shared) if rate_limiter is not None else False,
                "fallback_active": False,
            }
        )
        rl_backend = str(rl_status.get("backend", "unknown"))
        rl_shared = bool(rl_status.get("shared", False))
        rl_fallback = bool(rl_status.get("fallback_active", False))
        rl_scope = "shared" if rl_shared else "process-local"

        return {
            "env": production_config_status.get("env", "development"),
            "strict_env": bool(strict_env),
            "config_valid": bool(production_config_status.get("valid", False)),
            "api_docs_enabled": bool(production_config_status.get("api_docs_enabled", False)),
            "security_headers_enabled": True,
            "auth_rate_limiting_enabled": True,
            "admin_api_key_status": "CONFIGURED" if admin_key_ok else "NOT_CONFIGURED",
            "jwt_signing_key_status": "CONFIGURED" if secret_key_ok else "NOT_CONFIGURED",
            "data_gov_api_status": "CONFIGURED" if data_gov_ok else "NOT_CONFIGURED",
            "rate_limiter": {
                "backend": rl_backend,
                "shared": rl_shared,
                "fallback_active": rl_fallback,
                "scope": rl_scope,
                "multi_worker_note": (
                    "Degraded fallback active: Redis store unavailable; enforcing process-local memory limits."
                    if rl_fallback
                    else "Shared Redis limiter active."
                    if rl_shared
                    else "Process-local in-memory limiter; multi-worker coordination requires configured Redis (P5.1)."
                ),
            },
            "ai_providers": {
                "groq": {
                    "status": groq_status,
                    "configured_model": (os.getenv("GROQ_MODEL") or DEFAULT_GROQ_MODEL).strip(),
                    "fallback_chain": list(FALLBACK_GROQ_MODELS),
                    "quota_telemetry": "UNAVAILABLE",
                },
                "gemini": {
                    "status": gemini_status,
                    "configured_model": (os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL).strip(),
                    "fallback_chain": list(FALLBACK_GEMINI_MODELS),
                    "quota_telemetry": "UNAVAILABLE",
                },
                "fallback": {
                    "status": "CONFIGURED",
                    "mode": "rule_based_fallback",
                },
            },
            "external_integrations": {
                "background_scheduler": "NOT_CONFIGURED",
                "smtp_password_reset": "NOT_CONFIGURED",
                "faostat": "UNAVAILABLE",
                "enam_live_settlement": "UNAVAILABLE",
                "apm_log_shipping": "NOT_CONFIGURED",
            },
        }

    def get_governance_overview(
        self,
        *,
        rate_limiter: Any,
        strict_env: bool,
        production_config_status: Dict[str, Any],
        placeholder_admin_keys: set[str],
        placeholder_secret_keys: set[str],
        db_reliability_snapshot: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Aggregate bounded non-sensitive operational, quality, geo, and model summaries."""
        with self._get_app_db().connect(write=False) as conn:
            role_rows = conn.execute(
                "SELECT role, account_status, COUNT(*) AS cnt FROM users GROUP BY role, account_status"
            ).fetchall()
            users_total = int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])
            active_users = int(
                conn.execute("SELECT COUNT(*) FROM users WHERE account_status = 'ACTIVE'").fetchone()[0]
            )
            audit_total = int(conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0])
            audit_denied = int(
                conn.execute("SELECT COUNT(*) FROM audit_logs WHERE outcome = 'DENIED'").fetchone()[0]
            )
            audit_failed = int(
                conn.execute("SELECT COUNT(*) FROM audit_logs WHERE outcome = 'FAILED'").fetchone()[0]
            )
            review_rows = conn.execute(
                "SELECT resolution_status, COUNT(*) AS cnt FROM market_identity_review_queue GROUP BY resolution_status"
            ).fetchall()
            batch_rows = conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM geo_enrichment_batches GROUP BY status"
            ).fetchall()

        role_breakdown: Dict[str, int] = {}
        for r in role_rows:
            role_breakdown[str(r["role"])] = role_breakdown.get(str(r["role"]), 0) + int(r["cnt"])

        review_counts = {str(r["resolution_status"]): int(r["cnt"]) for r in review_rows}
        batch_counts = {str(r["status"]): int(r["cnt"]) for r in batch_rows}

        market_summary: Dict[str, Any] = {
            "available": False,
            "journal_mode": "unknown",
            "total_observations": 0,
            "earliest_arrival_date": None,
            "latest_arrival_date": None,
            "quarantined_records": 0,
            "rejected_records": 0,
            "ingestion_runs": 0,
        }
        try:
            m_conn = self._connect_market_ro()
            try:
                jm = m_conn.execute("PRAGMA journal_mode;").fetchone()
                obs_agg = m_conn.execute(
                    "SELECT COUNT(*) AS cnt, MIN(arrival_date) AS min_d, MAX(arrival_date) AS max_d FROM market_observations"
                ).fetchone()
                q_cnt = int(m_conn.execute("SELECT COUNT(*) FROM quarantined_records").fetchone()[0])
                rej_cnt = int(m_conn.execute("SELECT COUNT(*) FROM rejected_records").fetchone()[0])
                run_cnt = int(m_conn.execute("SELECT COUNT(*) FROM ingestion_runs").fetchone()[0])
                market_summary = {
                    "available": True,
                    "journal_mode": str(jm[0]).lower() if jm else "unknown",
                    "total_observations": int(obs_agg["cnt"] or 0),
                    "earliest_arrival_date": obs_agg["min_d"],
                    "latest_arrival_date": obs_agg["max_d"],
                    "quarantined_records": q_cnt,
                    "rejected_records": rej_cnt,
                    "ingestion_runs": run_cnt,
                }
            finally:
                m_conn.close()
        except FileNotFoundError:
            pass

        active_crop_model = self._get_crop_model()
        model_meta = active_crop_model.metadata or {}
        provenance = active_crop_model.get_provenance(for_model_info=True)
        fc_coverage: Dict[str, Any] = {}
        try:
            fc_coverage = self._get_statistical_forecast_service().get_coverage_summary()
        except Exception:
            fc_coverage = {"available": False}

        return {
            "users_summary": {
                "total": users_total,
                "active": active_users,
                "by_role": role_breakdown,
            },
            "audit_summary": {
                "total_events": audit_total,
                "denied_events": audit_denied,
                "failed_events": audit_failed,
            },
            "market_data_summary": market_summary,
            "geospatial_governance": {
                "review_queue_by_status": review_counts,
                "enrichment_batches_by_status": batch_counts,
            },
            "model_summary": {
                "version": str(model_meta.get("version", active_crop_model.version)),
                "r2": float(model_meta.get("R2", 0.0)),
                "mae": float(model_meta.get("MAE", 0.0)),
                "samples": int(model_meta.get("samples", 0)),
                "training_source": active_crop_model.get_training_source(),
                "is_synthetic": bool(provenance.get("is_synthetic")),
                "statistical_forecast_coverage": fc_coverage,
            },
            "service_readiness": self.get_operational_config_summary(
                rate_limiter=rate_limiter,
                strict_env=strict_env,
                production_config_status=production_config_status,
                placeholder_admin_keys=placeholder_admin_keys,
                placeholder_secret_keys=placeholder_secret_keys,
            ),
            "db_reliability_snapshot": db_reliability_snapshot,
        }

    def get_data_dictionary(self) -> Dict[str, Any]:
        """Documented schema, provenance, and strict unit-isolation definitions for Data Lab."""
        return {
            "unit_comparability_policy": {
                "direct_cross_unit_comparison_allowed": False,
                "conversion_required": True,
                "rule": (
                    "Indian mandi observations (INR/quintal), European Commission cereals (EUR/tonne), "
                    "World Bank Pink Sheet (USD/mt and USD/kg), and meteorological readings (°C, mm/day, %, m/s) "
                    "must never be numerically compared or blended without explicit FX, unit, crop, grade, and marketing-stage alignment."
                ),
            },
            "datasets": [
                {
                    "dataset_id": "agmarknet_market_observations",
                    "database": "agropulse_market.db",
                    "table": "market_observations",
                    "source_name": "data.gov.in AGMARKNET",
                    "data_classification": "VERIFIED_OFFICIAL",
                    "unit_standards": ["INR/quintal"],
                    "comparable_across_units": False,
                    "notes": "Arrival tonnage volume is unavailable in AGMARKNET feed; variety and grade isolated per series.",
                    "fields": [
                        {"name": "arrival_date", "type": "TEXT (ISO YYYY-MM-DD)", "unit": "Date", "description": "Mandi arrival observation date"},
                        {"name": "commodity", "type": "TEXT", "unit": "Catalog Token", "description": "Canonical & raw commodity identity"},
                        {"name": "variety", "type": "TEXT", "unit": "Series Dimension", "description": "Exact cultivar/variety (never silently blended)"},
                        {"name": "grade", "type": "TEXT", "unit": "Series Dimension", "description": "Exact quality grade (never silently blended)"},
                        {"name": "min_price", "type": "REAL", "unit": "INR/quintal", "description": "Daily minimum wholesale price"},
                        {"name": "max_price", "type": "REAL", "unit": "INR/quintal", "description": "Daily maximum wholesale price"},
                        {"name": "modal_price", "type": "REAL", "unit": "INR/quintal", "description": "Daily modal wholesale price"},
                    ],
                },
                {
                    "dataset_id": "international_benchmarks_ec_wb",
                    "database": "agropulse_market.db",
                    "table": "international_commodity_benchmarks",
                    "source_name": "EC Agri-Food Cereal & World Bank Pink Sheet",
                    "data_classification": "VERIFIED_EXTERNAL_BENCHMARK",
                    "unit_standards": ["EUR/tonne", "USD/mt", "USD/kg"],
                    "comparable_across_units": False,
                    "notes": "Strictly isolated from INR/quintal spot quotes; preserves benchmark_type and marketing price_stage.",
                    "fields": [
                        {"name": "source_id", "type": "TEXT", "unit": "Identifier", "description": "global_ec_agrifood_cereal_prices | global_worldbank_pink_sheet"},
                        {"name": "price_value", "type": "REAL", "unit": "currency / measurement_unit", "description": "Observed benchmark value"},
                        {"name": "currency", "type": "TEXT", "unit": "EUR | USD", "description": "Native currency (never auto-converted)"},
                        {"name": "measurement_unit", "type": "TEXT", "unit": "tonne | mt | kg", "description": "Exact weight unit"},
                        {"name": "price_stage", "type": "TEXT", "unit": "Marketing Stage", "description": "e.g., FOB, CIF, wholesale"},
                    ],
                },
                {
                    "dataset_id": "nasa_power_agroclimatology",
                    "database": "agropulse_market.db",
                    "table": "weather_daily_observations",
                    "source_name": "NASA POWER Daily Point API (0.5°×0.625° Gridded)",
                    "data_classification": "GRIDDED_CLIMATOLOGY",
                    "unit_standards": ["°C", "mm/day", "%", "m/s", "index (0-1)"],
                    "comparable_across_units": False,
                    "notes": "Gridded reanalysis interpolated at 7 verified market coordinates; is_direct_station_measurement=false.",
                    "fields": [
                        {"name": "T2M", "type": "REAL", "unit": "°C", "description": "Air temperature at 2 meters (mean)"},
                        {"name": "PRECTOTCORR", "type": "REAL", "unit": "mm/day", "description": "Bias-corrected precipitation"},
                        {"name": "RH2M", "type": "REAL", "unit": "%", "description": "Relative humidity at 2 meters"},
                        {"name": "WS10M", "type": "REAL", "unit": "m/s", "description": "Wind speed at 10 meters"},
                        {"name": "GWETROOT", "type": "REAL", "unit": "index (0-1)", "description": "Root zone soil wetness index (gridded)"},
                    ],
                },
                {
                    "dataset_id": "open_meteo_live_weather",
                    "database": "External Live API (In-Memory TTL Cache)",
                    "table": "N/A (ephemeral JSON)",
                    "source_name": "Open-Meteo",
                    "data_classification": "LIVE_EXTERNAL_FORECAST",
                    "unit_standards": ["°C", "%", "km/h", "mm"],
                    "comparable_across_units": False,
                    "notes": "Live 7-day forecast; hourly outlook unavailable; synthetic fallback rejected cleanly.",
                    "fields": [
                        {"name": "temperature", "type": "REAL", "unit": "°C", "description": "Current surface temperature"},
                        {"name": "humidity", "type": "REAL", "unit": "%", "description": "Current relative humidity"},
                        {"name": "wind_speed", "type": "REAL", "unit": "km/h", "description": "10m wind speed (note: km/h vs NASA m/s)"},
                    ],
                },
                {
                    "dataset_id": "legacy_ml_training_csv",
                    "database": "backend/models/*.joblib",
                    "table": "CSV Retraining Input Schema",
                    "source_name": "Synthetic Baseline or Admin-Uploaded CSV",
                    "data_classification": "MODEL_PREDICTION",
                    "unit_standards": ["mm (rainfall 0-5000)", "°C (temp -10..60)", "index (0-10 demand)", "INR (price >0)"],
                    "comparable_across_units": False,
                    "notes": "Legacy /predict RandomForest artifact only; separate from AGMARKNET statistical forecasts.",
                    "fields": [
                        {"name": "rainfall", "type": "FLOAT", "unit": "mm (0-5000)", "description": "Seasonal rainfall feature"},
                        {"name": "temperature", "type": "FLOAT", "unit": "°C (-10..60)", "description": "Temperature feature"},
                        {"name": "demand", "type": "FLOAT", "unit": "index (0-10)", "description": "Demand score feature"},
                        {"name": "region_id", "type": "INTEGER", "unit": "0-100", "description": "Region bucket identifier"},
                        {"name": "price", "type": "FLOAT", "unit": "INR/quintal (>0..1,000,000)", "description": "Training target"},
                    ],
                },
            ],
        }

    def list_market_quality_records(
        self,
        *,
        record_type: Literal["quarantined", "rejected"] = "quarantined",
        source_id: Optional[str] = None,
        commodity: Optional[str] = None,
        state: Optional[str] = None,
        limit: int = 25,
        offset: int = 0,
    ) -> Dict[str, Any]:
        """Read-only paginated access to AGMARKNET quarantined or rejected records."""
        table_name = "quarantined_records" if record_type == "quarantined" else "rejected_records"
        bounded_limit = max(1, min(int(limit), 100))
        bounded_offset = max(0, int(offset))

        clauses: List[str] = []
        params: List[Any] = []
        if source_id and source_id.strip():
            clauses.append("source_dataset_id = ?")
            params.append(source_id.strip())
        if commodity and commodity.strip():
            clauses.append("LOWER(COALESCE(commodity, '')) LIKE ?")
            params.append(f"%{commodity.strip().lower()}%")
        if state and state.strip():
            clauses.append("LOWER(COALESCE(state, '')) LIKE ?")
            params.append(f"%{state.strip().lower()}%")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        conn = self._connect_market_ro()
        try:
            total = int(conn.execute(f"SELECT COUNT(*) FROM {table_name} {where_sql}", params).fetchone()[0])
            rows = conn.execute(
                f"""
                SELECT id, arrival_date, state, district, market, commodity, reason, source_dataset_id, ingested_at,
                       CASE WHEN COALESCE(raw_payload_json, '') != '' THEN 1 ELSE 0 END AS has_raw_payload
                FROM {table_name}
                {where_sql}
                ORDER BY id DESC
                LIMIT ? OFFSET ?
                """,
                [*params, bounded_limit, bounded_offset],
            ).fetchall()
            reason_rows = conn.execute(
                f"SELECT reason, COUNT(*) AS cnt FROM {table_name} {where_sql} GROUP BY reason ORDER BY cnt DESC LIMIT 12",
                params,
            ).fetchall()
            items = [
                {
                    "id": int(r["id"]),
                    "record_status": "QUARANTINED" if record_type == "quarantined" else "REJECTED",
                    "arrival_date": r["arrival_date"],
                    "state": r["state"],
                    "district": r["district"],
                    "market": r["market"],
                    "commodity": r["commodity"],
                    "reason": r["reason"],
                    "source_dataset_id": r["source_dataset_id"],
                    "ingested_at": r["ingested_at"],
                    "has_raw_payload": bool(r["has_raw_payload"]),
                }
                for r in rows
            ]
            reason_summary = [{"reason": str(rr["reason"]), "count": int(rr["cnt"])} for rr in reason_rows]
            return {
                "record_type": record_type,
                "total": total,
                "limit": bounded_limit,
                "offset": bounded_offset,
                "read_only": True,
                "auto_repair_enabled": False,
                "reason_summary": reason_summary,
                "items": items,
            }
        finally:
            conn.close()

    def preview_ml_csv_bytes(self, raw_bytes: bytes, *, filename: str) -> Dict[str, Any]:
        """Validate uploaded CSV deterministically without invoking model training or disk artifact writes."""
        active_crop_model = self._get_crop_model()
        sha256_hex = hashlib.sha256(raw_bytes).hexdigest()
        tmp_path: Optional[str] = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as tmp_file:
                tmp_path = tmp_file.name
                tmp_file.write(raw_bytes)
            df = active_crop_model._validate_and_prepare_dataframe(tmp_path)
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

        with active_crop_model._state_lock:
            curr_ver = str(active_crop_model.version)
        parts = curr_ver.split(".")
        try:
            next_ver = f"{int(parts[0])}.{int(parts[1]) + 1}.{int(parts[2])}"
        except (ValueError, IndexError):
            next_ver = "next"

        sample_rows = [
            {
                "rainfall": round(float(row["rainfall"]), 2),
                "temperature": round(float(row["temperature"]), 2),
                "demand": round(float(row["demand"]), 2),
                "region_id": int(row["region_id"]),
                "price": round(float(row["price"]), 2),
            }
            for _, row in df.head(5).iterrows()
        ]
        value_ranges = {
            col: {
                "min": round(float(df[col].min()), 4),
                "max": round(float(df[col].max()), 4),
            }
            for col in ("rainfall", "temperature", "demand", "region_id", "price")
        }
        return {
            "valid": True,
            "training_executed": False,
            "artifacts_modified": False,
            "filename": filename[:120],
            "size_bytes": len(raw_bytes),
            "sha256": sha256_hex,
            "total_valid_rows": int(len(df)),
            "required_columns": ["rainfall", "temperature", "demand", "region_id", "price"],
            "sample_rows": sample_rows,
            "value_ranges": value_ranges,
            "current_model_version": curr_ver,
            "predicted_next_version": next_ver,
            "confirmation_notice": (
                "Dry-run preview only. Existing .joblib artifacts were not modified. "
                "Pass expected_csv_sha256 matching this sha256 when confirming POST /upload."
            ),
        }
