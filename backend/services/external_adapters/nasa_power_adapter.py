"""NASA POWER Agroclimatology Daily Point API adapter (Phase 3D.2)."""

from __future__ import annotations

import json
import math
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

import httpx

from services.external_data_repository import (
    ExternalDataRepository,
    NASA_DATA_REPRESENTATION,
    NASA_IS_DIRECT_STATION_MEASUREMENT,
    NASA_MEASUREMENT_TYPE,
    NASA_OBSERVATION_METHOD,
)
from .base import fetch_bytes_with_backoff, redact_sensitive_text, utc_now_iso


NASA_POWER_SOURCE_ID = "climate_nasa_power_agroclimatology"
NASA_POWER_SOURCE_NAME = "NASA POWER Agroclimatology Daily Point API"
NASA_POWER_ENDPOINT = "https://power.larc.nasa.gov/api/temporal/daily/point"

APPROVED_NASA_PARAMETERS: Tuple[str, ...] = (
    "T2M",
    "T2M_MAX",
    "T2M_MIN",
    "PRECTOTCORR",
    "ALLSKY_SFC_SW_DWN",
    "RH2M",
    "WS10M",
    "GWETROOT",
)

MAX_DATE_RANGE_DAYS = 31
DEFAULT_AUTO_MARKETS = 5
MAX_AUTO_MARKETS = 10
MAX_EXPLICIT_MARKETS = 25


def _validate_parameter_value(param: str, val: Any, fill_value: float) -> Tuple[bool, Optional[float], Optional[str]]:
    """
    Validate a single NASA POWER daily parameter value against fill sentinel and physical bounds.
    """
    if val is None or isinstance(val, bool):
        return False, None, "missing_value"
    try:
        fval = float(val)
    except (TypeError, ValueError):
        return False, None, f"non_numeric_value:{val!r}"
    if not math.isfinite(fval):
        return False, None, f"non_finite_value:{val!r}"
    if abs(fval - fill_value) < 1e-6 or fval <= -900.0:
        return False, None, f"nasa_fill_sentinel:{fval}"

    if param in ("T2M", "T2M_MAX", "T2M_MIN") and not (-60.0 <= fval <= 65.0):
        return False, None, f"temperature_out_of_physical_bounds:{fval}"
    if param == "PRECTOTCORR" and not (0.0 <= fval <= 2000.0):
        return False, None, f"precipitation_out_of_physical_bounds:{fval}"
    if param == "ALLSKY_SFC_SW_DWN" and not (0.0 <= fval <= 50.0):
        return False, None, f"solar_radiation_out_of_physical_bounds:{fval}"
    if param == "RH2M" and not (0.0 <= fval <= 100.0):
        return False, None, f"relative_humidity_out_of_bounds:{fval}"
    if param == "WS10M" and not (0.0 <= fval <= 150.0):
        return False, None, f"wind_speed_out_of_physical_bounds:{fval}"
    if param == "GWETROOT" and not (0.0 <= fval <= 1.0):
        return False, None, f"root_soil_wetness_out_of_unit_bounds:{fval}"

    return True, fval, None


class NasaPowerClimateAdapter:
    """
    Verified adapter for NASA POWER Agroclimatology Daily Point API.
    Strictly queries ONLY markets with explicit verified lat/lng coordinates
    stored in SQLite. Never invents or guesses coordinates.
    """

    source_id = NASA_POWER_SOURCE_ID
    source_name = NASA_POWER_SOURCE_NAME
    endpoint_url = NASA_POWER_ENDPOINT

    def __init__(
        self,
        repository: Optional[ExternalDataRepository] = None,
        transport: Optional[httpx.BaseTransport] = None,
        timeout_seconds: float = 30.0,
    ) -> None:
        self.repository = repository or ExternalDataRepository()
        self.transport = transport
        self.timeout_seconds = timeout_seconds

    @staticmethod
    def validate_date_window(start_date: str, end_date: str) -> Tuple[str, str, int]:
        try:
            d0 = datetime.strptime(start_date.strip(), "%Y-%m-%d").date()
            d1 = datetime.strptime(end_date.strip(), "%Y-%m-%d").date()
        except ValueError as exc:
            raise ValueError(f"Dates must be YYYY-MM-DD: {exc}") from exc
        if d1 < d0:
            raise ValueError(f"end_date ({end_date}) must be >= start_date ({start_date})")
        span_days = (d1 - d0).days + 1
        if span_days > MAX_DATE_RANGE_DAYS:
            raise ValueError(
                f"Bounded NASA POWER request exceeds {MAX_DATE_RANGE_DAYS} days (requested {span_days})."
            )
        return d0.strftime("%Y%m%d"), d1.strftime("%Y%m%d"), span_days

    @staticmethod
    def validate_market_limits(
        market_ids: Optional[Sequence[str]],
        auto_select_limit: Any,
    ) -> Optional[List[str]]:
        """
        Validate market-selection bounds strictly without silent clamping or truncation.
        Enforces MAX_AUTO_MARKETS (10) and MAX_EXPLICIT_MARKETS (25).
        """
        if not isinstance(auto_select_limit, int) or isinstance(auto_select_limit, bool):
            raise ValueError(
                f"auto_select_limit must be an integer between 1 and {MAX_AUTO_MARKETS} (got {auto_select_limit!r})."
            )
        if auto_select_limit <= 0 or auto_select_limit > MAX_AUTO_MARKETS:
            raise ValueError(
                f"auto_select_limit ({auto_select_limit}) out of allowed range [1..{MAX_AUTO_MARKETS}]; "
                "excessive or non-positive limits are rejected cleanly rather than clamped."
            )

        if market_ids is None:
            return None

        cleaned = [str(m).strip() for m in market_ids if str(m).strip()]
        if not cleaned or len(cleaned) != len(market_ids):
            raise ValueError("market_ids must contain only non-empty market identifiers when provided.")
        if len(cleaned) > MAX_EXPLICIT_MARKETS:
            raise ValueError(
                f"Explicit market_ids count ({len(cleaned)}) exceeds documented maximum {MAX_EXPLICIT_MARKETS}; "
                "requests are rejected cleanly rather than truncated."
            )
        return cleaned

    def ingest_markets(
        self,
        *,
        market_ids: Optional[Sequence[str]] = None,
        auto_select_limit: int = DEFAULT_AUTO_MARKETS,
        country_iso2: Optional[str] = None,
        start_date: str = "2026-11-15",
        end_date: str = "2026-11-28",
        parameters: Sequence[str] = APPROVED_NASA_PARAMETERS,
    ) -> Dict[str, Any]:
        """
        Ingest daily agroclimatology observations for verified-coordinate markets.
        Enforces market-selection bounds, 31-day limit, verified-coordinate gating,
        atomic partition commits, and explicit gridded model provenance.
        """
        validated_market_ids = self.validate_market_limits(market_ids, auto_select_limit)
        start_compact, end_compact, span_days = self.validate_date_window(start_date, end_date)
        requested_params = [p.strip().upper() for p in parameters if p.strip()]
        unsupported = [p for p in requested_params if p not in APPROVED_NASA_PARAMETERS]
        if unsupported:
            raise ValueError(f"Unsupported NASA POWER parameters requested: {unsupported}")

        resolved_targets: List[dict] = []
        blocked_targets: List[dict] = []

        if validated_market_ids is not None:
            for mid in validated_market_ids:
                mkt = self.repository.get_market_with_verified_coords(mid)
                if mkt is None:
                    blocked_targets.append(
                        {
                            "market_id": mid,
                            "reason": "unverified_or_missing_market_coordinates",
                        }
                    )
                else:
                    resolved_targets.append(mkt)
        else:
            resolved_targets = self.repository.get_verified_coordinate_markets(
                country_iso2=country_iso2,
                limit=auto_select_limit,
            )

        run_id = self.repository.start_import_run(
            source_id=self.source_id,
            source_name=self.source_name,
            date_from=start_date,
            date_to=end_date,
            ordering_mode="verified_market_point_bounded",
        )

        total_fetched = 0
        total_accepted = 0
        total_inserted = 0
        total_duplicates = 0
        total_rejected = 0
        succeeded_markets = 0
        market_results: List[Dict[str, Any]] = []
        errors: List[str] = []

        try:
            # Record blocked missing-coordinate markets atomically (zero HTTP calls, no watermark change)
            for b in blocked_targets:
                mid = b["market_id"]
                blk_row = {
                    "source_id": self.source_id,
                    "record_identifier": f"{mid}:{start_date}..{end_date}",
                    "reason": b["reason"],
                    "raw_record": b,
                }
                rec_res = self.repository.record_failed_partition_atomic(
                    run_id=run_id,
                    source_id=self.source_id,
                    partition_key=f"market:{mid}",
                    partition_status="blocked_unverified_coords",
                    error_message=b["reason"],
                    rejected_rows=[blk_row],
                )
                total_rejected += rec_res["rejected_inserted"]
                errors.append(f"{mid}:{b['reason']}")
                market_results.append(
                    {
                        "market_id": mid,
                        "status": "blocked_unverified_coords",
                        "reason": b["reason"],
                        "rejected_inserted": rec_res["rejected_inserted"],
                        "watermark_advanced": False,
                    }
                )

            for mkt in resolved_targets:
                mid = mkt["market_id"]
                partition_key = f"market:{mid}"
                lat = float(mkt["lat"])
                lng = float(mkt["lng"])
                coord_prov = (
                    f"{mkt.get('coordinate_granularity') or 'UNAVAILABLE'}|"
                    f"country={mkt.get('country_iso2') or 'UNAVAILABLE'}|lat={lat:.4f},lng={lng:.4f}"
                )

                params = {
                    "parameters": ",".join(requested_params),
                    "community": "AG",
                    "longitude": f"{lng:.4f}",
                    "latitude": f"{lat:.4f}",
                    "start": start_compact,
                    "end": end_compact,
                    "format": "JSON",
                }
                req_sig = (
                    f"nasa_power:market={mid}:lat={lat:.4f}:lng={lng:.4f}:"
                    f"start={start_compact}:end={end_compact}:params={','.join(requested_params)}"
                )

                fetch_res = fetch_bytes_with_backoff(
                    self.endpoint_url,
                    params=params,
                    headers={"Accept": "application/json"},
                    timeout_seconds=self.timeout_seconds,
                    transport=self.transport,
                )
                fetch_ts = utc_now_iso()
                raw_text = fetch_res.content.decode("utf-8", errors="replace")

                if not fetch_res.ok:
                    safe_err = redact_sensitive_text(fetch_res.error_message)
                    self.repository.record_failed_partition_atomic(
                        run_id=run_id,
                        source_id=self.source_id,
                        partition_key=partition_key,
                        partition_status="failed",
                        error_message=safe_err,
                        raw_payload_meta={
                            "request_signature": req_sig,
                            "payload_sha256": fetch_res.payload_sha256,
                            "http_status": fetch_res.status_code or 0,
                            "content_type": fetch_res.content_type,
                            "raw_payload": redact_sensitive_text(raw_text[:20000]),
                            "validation_result": "http_error",
                        },
                    )
                    errors.append(f"{mid}:{safe_err}")
                    market_results.append(
                        {
                            "market_id": mid,
                            "status": "failed",
                            "http_status": fetch_res.status_code,
                            "error": safe_err,
                            "watermark_advanced": False,
                        }
                    )
                    continue

                try:
                    payload_json = json.loads(raw_text)
                except json.JSONDecodeError as exc:
                    safe_err = redact_sensitive_text(f"JSONDecodeError:{exc}")
                    self.repository.record_failed_partition_atomic(
                        run_id=run_id,
                        source_id=self.source_id,
                        partition_key=partition_key,
                        partition_status="failed",
                        error_message=safe_err,
                        raw_payload_meta={
                            "request_signature": req_sig,
                            "payload_sha256": fetch_res.payload_sha256,
                            "http_status": fetch_res.status_code or 200,
                            "content_type": fetch_res.content_type,
                            "raw_payload": raw_text[:20000],
                            "validation_result": "invalid_json",
                        },
                    )
                    errors.append(f"{mid}:{safe_err}")
                    market_results.append(
                        {
                            "market_id": mid,
                            "status": "failed",
                            "error": safe_err,
                            "watermark_advanced": False,
                        }
                    )
                    continue

                param_dict = (payload_json.get("properties") or {}).get("parameter")
                if not isinstance(param_dict, dict):
                    safe_err = "Missing properties.parameter in response"
                    self.repository.record_failed_partition_atomic(
                        run_id=run_id,
                        source_id=self.source_id,
                        partition_key=partition_key,
                        partition_status="failed",
                        error_message=safe_err,
                        raw_payload_meta={
                            "request_signature": req_sig,
                            "payload_sha256": fetch_res.payload_sha256,
                            "http_status": fetch_res.status_code or 200,
                            "content_type": fetch_res.content_type,
                            "raw_payload": raw_text[:20000],
                            "validation_result": "unexpected_schema",
                        },
                    )
                    errors.append(f"{mid}:{safe_err}")
                    market_results.append(
                        {
                            "market_id": mid,
                            "status": "failed",
                            "error": safe_err,
                            "watermark_advanced": False,
                        }
                    )
                    continue

                header = payload_json.get("header") or {}
                fill_value = float(header.get("fill_value", -999.0))
                param_meta = payload_json.get("parameters") or {}

                valid_records: List[Dict[str, Any]] = []
                rejected_rows: List[Dict[str, Any]] = []
                mkt_fetched = 0
                latest_obs_date: Optional[str] = None

                for p_name in requested_params:
                    series = param_dict.get(p_name)
                    if not isinstance(series, dict):
                        continue
                    unit_str = str((param_meta.get(p_name) or {}).get("units") or "UNKNOWN")
                    for raw_day, raw_val in sorted(series.items()):
                        mkt_fetched += 1
                        try:
                            obs_iso = datetime.strptime(str(raw_day).strip(), "%Y%m%d").strftime("%Y-%m-%d")
                        except ValueError:
                            rejected_rows.append(
                                {
                                    "source_id": self.source_id,
                                    "record_identifier": f"{mid}:{p_name}:{raw_day}",
                                    "reason": f"invalid_date_key:{raw_day!r}",
                                    "raw_record": {"market_id": mid, "parameter": p_name, "day": raw_day, "value": raw_val},
                                }
                            )
                            continue

                        ok_val, clean_val, rej_reason = _validate_parameter_value(p_name, raw_val, fill_value)
                        if not ok_val or clean_val is None:
                            rejected_rows.append(
                                {
                                    "source_id": self.source_id,
                                    "record_identifier": f"{mid}:{p_name}:{obs_iso}",
                                    "reason": rej_reason or "invalid_weather_value",
                                    "raw_record": {"market_id": mid, "parameter": p_name, "date": obs_iso, "value": raw_val},
                                }
                            )
                            continue

                        if latest_obs_date is None or obs_iso > latest_obs_date:
                            latest_obs_date = obs_iso

                        valid_records.append(
                            {
                                "source_id": self.source_id,
                                "market_id": mid,
                                "latitude": lat,
                                "longitude": lng,
                                "observation_date": obs_iso,
                                "parameter_name": p_name,
                                "value": clean_val,
                                "unit": unit_str,
                                "coordinate_provenance": coord_prov,
                                "measurement_type": NASA_MEASUREMENT_TYPE,
                                "data_representation": NASA_DATA_REPRESENTATION,
                                "observation_method": NASA_OBSERVATION_METHOD,
                                "is_direct_station_measurement": NASA_IS_DIRECT_STATION_MEASUREMENT,
                                "payload_sha256": fetch_res.payload_sha256,
                                "fetch_timestamp": fetch_ts,
                                "source_url": self.endpoint_url,
                                "validation_status": "VALIDATED",
                            }
                        )

                try:
                    commit_res = self.repository.commit_weather_partition_atomic(
                        run_id=run_id,
                        source_id=self.source_id,
                        partition_key=partition_key,
                        request_signature=req_sig,
                        payload_sha256=fetch_res.payload_sha256,
                        http_status=fetch_res.status_code or 200,
                        content_type=fetch_res.content_type,
                        raw_payload=raw_text,
                        validation_result="valid_json",
                        valid_records=valid_records,
                        rejected_rows=rejected_rows,
                        fetched_count=mkt_fetched,
                        advance_watermark=bool(latest_obs_date),
                        completed_date=latest_obs_date,
                        watermark_notes=f"span_days={span_days}, lat={lat:.4f}, lng={lng:.4f}",
                        partition_status="completed",
                    )
                except Exception as exc:
                    safe_err = redact_sensitive_text(f"PartitionPersistError:{type(exc).__name__}:{exc}")
                    self.repository.record_failed_partition_atomic(
                        run_id=run_id,
                        source_id=self.source_id,
                        partition_key=partition_key,
                        partition_status="failed",
                        error_message=safe_err,
                    )
                    errors.append(f"{mid}:{safe_err}")
                    market_results.append(
                        {
                            "market_id": mid,
                            "status": "failed",
                            "error": safe_err,
                            "watermark_advanced": False,
                        }
                    )
                    continue

                succeeded_markets += 1
                total_fetched += mkt_fetched
                total_accepted += len(valid_records)
                total_inserted += commit_res["inserted"]
                total_duplicates += commit_res["duplicates"]
                total_rejected += commit_res["rejected_inserted"]

                market_results.append(
                    {
                        "market_id": mid,
                        "market_name": mkt.get("market_name"),
                        "country_iso2": mkt.get("country_iso2"),
                        "lat": lat,
                        "lng": lng,
                        "status": "completed",
                        "fetched": mkt_fetched,
                        "validated": len(valid_records),
                        "inserted": commit_res["inserted"],
                        "duplicates": commit_res["duplicates"],
                        "rejected": commit_res["rejected_inserted"],
                        "rejected_duplicates_skipped": commit_res["rejected_duplicates"],
                        "latest_date": latest_obs_date,
                        "watermark_advanced": commit_res["watermark_advanced"],
                        "payload_sha256": fetch_res.payload_sha256,
                    }
                )

            final_status = (
                "completed"
                if not errors and succeeded_markets > 0
                else ("partial" if succeeded_markets > 0 else "failed")
            )
            outcome_classification = "success" if final_status == "completed" else final_status
            summary = {
                "source_id": self.source_id,
                "run_id": run_id,
                "status": final_status,
                "outcome_classification": outcome_classification,
                "date_from": start_date,
                "date_to": end_date,
                "span_days": span_days,
                "markets_queried": len(resolved_targets),
                "markets_succeeded": succeeded_markets,
                "markets_blocked": len(blocked_targets),
                "fetched": total_fetched,
                "validated": total_accepted,
                "inserted": total_inserted,
                "duplicates": total_duplicates,
                "rejected": total_rejected,
                "provenance": {
                    "measurement_type": NASA_MEASUREMENT_TYPE,
                    "data_representation": NASA_DATA_REPRESENTATION,
                    "observation_method": NASA_OBSERVATION_METHOD,
                    "is_direct_station_measurement": NASA_IS_DIRECT_STATION_MEASUREMENT,
                },
                "markets": market_results,
                "errors": errors,
            }
            self.repository.finish_import_run(
                run_id=run_id,
                status=final_status,
                fetched_count=total_fetched,
                accepted_count=total_accepted,
                inserted_count=total_inserted,
                rejected_count=total_rejected,
                duplicate_count=total_duplicates,
                error_message=redact_sensitive_text("; ".join(errors)) if errors else None,
                summary_meta=summary,
            )
            return summary
        except Exception as exc:
            self.repository.finish_import_run(
                run_id=run_id,
                status="failed",
                fetched_count=total_fetched,
                accepted_count=total_accepted,
                inserted_count=total_inserted,
                rejected_count=total_rejected,
                duplicate_count=total_duplicates,
                error_message=redact_sensitive_text(str(exc)),
            )
            raise
