"""NASA POWER Agroclimatology Daily Point API adapter (Phase 3D.2)."""

from __future__ import annotations

import json
import math
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

import httpx

from services.external_data_repository import ExternalDataRepository
from .base import fetch_bytes_with_backoff, utc_now_iso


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

    def ingest_markets(
        self,
        *,
        market_ids: Optional[Sequence[str]] = None,
        auto_select_limit: int = 5,
        country_iso2: Optional[str] = None,
        start_date: str = "2026-11-15",
        end_date: str = "2026-11-28",
        parameters: Sequence[str] = APPROVED_NASA_PARAMETERS,
    ) -> Dict[str, Any]:
        """
        Ingest daily agroclimatology observations for verified-coordinate markets.
        Any supplied market_id lacking verified SQLite coordinates is rejected loudly
        without making any network call.
        """
        start_compact, end_compact, span_days = self.validate_date_window(start_date, end_date)
        requested_params = [p.strip().upper() for p in parameters if p.strip()]
        unsupported = [p for p in requested_params if p not in APPROVED_NASA_PARAMETERS]
        if unsupported:
            raise ValueError(f"Unsupported NASA POWER parameters requested: {unsupported}")

        resolved_targets: List[dict] = []
        blocked_targets: List[dict] = []

        if market_ids:
            for mid in market_ids:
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
        market_results: List[Dict[str, Any]] = []
        errors: List[str] = []

        try:
            # Record any explicitly blocked markets into external_rejected_records
            if blocked_targets:
                blk_rows = [
                    {
                        "source_id": self.source_id,
                        "record_identifier": f"{b['market_id']}:{start_date}..{end_date}",
                        "reason": b["reason"],
                        "raw_record": b,
                    }
                    for b in blocked_targets
                ]
                total_rejected += self.repository.insert_rejected_batch(blk_rows, import_run_id=run_id)
                for b in blocked_targets:
                    errors.append(f"{b['market_id']}:{b['reason']}")
                    market_results.append(
                        {
                            "market_id": b["market_id"],
                            "status": "blocked_unverified_coords",
                            "reason": b["reason"],
                        }
                    )

            for mkt in resolved_targets:
                mid = mkt["market_id"]
                lat = float(mkt["lat"])
                lng = float(mkt["lng"])
                coord_prov = (
                    f"{mkt.get('coordinate_granularity', 'verified')}|"
                    f"country={mkt.get('country_iso2', 'unknown')}|lat={lat:.4f},lng={lng:.4f}"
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
                    self.repository.record_raw_payload(
                        source_id=self.source_id,
                        request_signature=req_sig,
                        payload_sha256=fetch_res.payload_sha256,
                        http_status=fetch_res.status_code or 0,
                        content_type=fetch_res.content_type,
                        raw_payload=raw_text[:20000],
                        import_run_id=run_id,
                        validation_result="http_error",
                    )
                    errors.append(f"{mid}:{fetch_res.error_message}")
                    market_results.append(
                        {
                            "market_id": mid,
                            "status": "error",
                            "http_status": fetch_res.status_code,
                            "error": fetch_res.error_message,
                        }
                    )
                    continue

                try:
                    payload_json = json.loads(raw_text)
                except json.JSONDecodeError as exc:
                    self.repository.record_raw_payload(
                        source_id=self.source_id,
                        request_signature=req_sig,
                        payload_sha256=fetch_res.payload_sha256,
                        http_status=fetch_res.status_code or 200,
                        content_type=fetch_res.content_type,
                        raw_payload=raw_text[:20000],
                        import_run_id=run_id,
                        validation_result="invalid_json",
                    )
                    errors.append(f"{mid}:JSONDecodeError:{exc}")
                    market_results.append({"market_id": mid, "status": "error", "error": str(exc)})
                    continue

                param_dict = (payload_json.get("properties") or {}).get("parameter")
                if not isinstance(param_dict, dict):
                    self.repository.record_raw_payload(
                        source_id=self.source_id,
                        request_signature=req_sig,
                        payload_sha256=fetch_res.payload_sha256,
                        http_status=fetch_res.status_code or 200,
                        content_type=fetch_res.content_type,
                        raw_payload=raw_text[:20000],
                        import_run_id=run_id,
                        validation_result="unexpected_schema",
                    )
                    errors.append(f"{mid}:Missing properties.parameter in response")
                    market_results.append(
                        {"market_id": mid, "status": "error", "error": "Missing properties.parameter"}
                    )
                    continue

                payload_id = self.repository.record_raw_payload(
                    source_id=self.source_id,
                    request_signature=req_sig,
                    payload_sha256=fetch_res.payload_sha256,
                    http_status=fetch_res.status_code or 200,
                    content_type=fetch_res.content_type,
                    raw_payload=raw_text,
                    import_run_id=run_id,
                    validation_result="valid_json",
                )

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
                                "payload_id": payload_id,
                                "payload_sha256": fetch_res.payload_sha256,
                                "fetch_timestamp": fetch_ts,
                                "source_url": self.endpoint_url,
                                "validation_status": "VALIDATED",
                            }
                        )

                rej_count = self.repository.insert_rejected_batch(rejected_rows, import_run_id=run_id)
                ins_res = self.repository.insert_weather_observations_batch(valid_records)

                if latest_obs_date:
                    self.repository.upsert_watermark(
                        source_id=self.source_id,
                        partition_key=f"market:{mid}",
                        last_completed_date=latest_obs_date,
                        last_run_id=run_id,
                        notes=f"span_days={span_days}, lat={lat:.4f}, lng={lng:.4f}",
                    )

                total_fetched += mkt_fetched
                total_accepted += len(valid_records)
                total_inserted += ins_res["inserted"]
                total_duplicates += ins_res["duplicates"]
                total_rejected += rej_count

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
                        "inserted": ins_res["inserted"],
                        "duplicates": ins_res["duplicates"],
                        "rejected": rej_count,
                        "latest_date": latest_obs_date,
                        "payload_sha256": fetch_res.payload_sha256,
                    }
                )

            final_status = (
                "completed"
                if not errors
                else ("partial" if total_accepted > 0 else "failed")
            )
            summary = {
                "source_id": self.source_id,
                "run_id": run_id,
                "status": final_status,
                "date_from": start_date,
                "date_to": end_date,
                "span_days": span_days,
                "markets_queried": len(resolved_targets),
                "markets_blocked": len(blocked_targets),
                "fetched": total_fetched,
                "validated": total_accepted,
                "inserted": total_inserted,
                "duplicates": total_duplicates,
                "rejected": total_rejected,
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
                error_message="; ".join(errors) if errors else None,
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
                error_message=str(exc),
            )
            raise
