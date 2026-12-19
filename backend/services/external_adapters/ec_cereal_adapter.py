"""European Commission Agri-Food Cereal Prices API adapter (Phase 3D.2)."""

from __future__ import annotations

import json
import math
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

import httpx

from services.external_data_repository import ExternalDataRepository
from .base import compute_sha256, fetch_bytes_with_backoff, redact_sensitive_text, utc_now_iso


EC_CEREAL_SOURCE_ID = "global_ec_agrifood_cereal_prices"
EC_CEREAL_SOURCE_NAME = "European Commission Agri-Food Data Portal — Cereal Prices"
EC_CEREAL_ENDPOINT = "https://api.tech.ec.europa.eu/agrifood/api/cereal/prices"

# Explicitly verified cereal mappings matching existing canonical_crop_id entries.
# Ambiguous or distinct botanical species (e.g. Durum wheat -> Triticum durum) are
# intentionally NOT merged into Bread wheat (Triticum aestivum) until registered separately.
VERIFIED_EC_PRODUCT_MAPPING: Dict[str, Tuple[str, str]] = {
    "breadmaking common wheat": ("wheat", "EXACT_VERIFIED_MAPPING"),
    "milling wheat": ("wheat", "EXACT_VERIFIED_MAPPING"),
    "feed wheat": ("wheat", "EXACT_VERIFIED_MAPPING"),
    "common wheat": ("wheat", "EXACT_VERIFIED_MAPPING"),
    "soft wheat": ("wheat", "EXACT_VERIFIED_MAPPING"),
    "wheat": ("wheat", "EXACT_VERIFIED_MAPPING"),
    "feed barley": ("barley", "EXACT_VERIFIED_MAPPING"),
    "malting barley": ("barley", "EXACT_VERIFIED_MAPPING"),
    "barley": ("barley", "EXACT_VERIFIED_MAPPING"),
    "feed maize": ("maize", "EXACT_VERIFIED_MAPPING"),
    "maize": ("maize", "EXACT_VERIFIED_MAPPING"),
    "rye": ("rye", "EXACT_VERIFIED_MAPPING"),
    "oats": ("oats", "EXACT_VERIFIED_MAPPING"),
}

EXPLICIT_UNMAPPED_REASONS: Dict[str, str] = {
    "durum wheat": "DURUM_WHEAT_NOT_REGISTERED_AS_SEPARATE_CANONICAL_CROP",
}


def parse_ec_european_price(raw_price: Any) -> Optional[float]:
    """
    Parse European Commission price values formatted as e.g. '€211,15', '€1.234,56',
    '1 234,56 €', or float literals into a positive float. Returns None if invalid/missing.
    """
    if raw_price is None or isinstance(raw_price, bool):
        return None
    if isinstance(raw_price, (int, float)):
        val = float(raw_price)
        return val if math.isfinite(val) and val > 0 else None

    text = str(raw_price).strip()
    if not text:
        return None

    # Remove currency symbols, non-breaking spaces, regular spaces
    cleaned = (
        text.replace("€", "")
        .replace("EUR", "")
        .replace("eur", "")
        .replace("\xa0", "")
        .replace(" ", "")
        .strip()
    )
    if not cleaned:
        return None

    # Reject non-numeric sentinel strings like 'N/A', '-', '..'
    if not re.match(r"^[+-]?[0-9][0-9.,]*$", cleaned):
        return None

    if "," in cleaned and "." in cleaned:
        # European format: thousands separator '.' before decimal ',' (e.g. 1.234,56)
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        # Comma used as decimal separator when followed by 1-4 digits at end
        if re.match(r"^[+-]?\d+,\d{1,4}$", cleaned):
            cleaned = cleaned.replace(",", ".")
        elif cleaned.count(",") == 1:
            cleaned = cleaned.replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")

    try:
        val = float(cleaned)
    except ValueError:
        return None
    if not math.isfinite(val) or val <= 0:
        return None
    return val


def parse_ec_date_to_iso(raw_date: Any) -> Optional[str]:
    """Convert EC 'DD/MM/YYYY' or ISO 'YYYY-MM-DD' date strings to 'YYYY-MM-DD'."""
    if not raw_date:
        return None
    text = str(raw_date).strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def _to_ec_query_date(date_str: str) -> str:
    """Convert 'YYYY-MM-DD' or 'DD/MM/YYYY' into EC API's expected 'DD/MM/YYYY' format."""
    iso = parse_ec_date_to_iso(date_str)
    if not iso:
        raise ValueError(f"Invalid date string for EC Agri-Food query: {date_str!r}")
    return datetime.strptime(iso, "%Y-%m-%d").strftime("%d/%m/%Y")


def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_") or "unknown"


class EcAgriFoodCerealAdapter:
    """
    Verified adapter for European Commission Agri-Food Cereal Prices API.
    Stores prices strictly in EUR/tonne and preserves stageName without mixing
    with Indian AGMARKNET INR/quintal observations.
    """

    source_id = EC_CEREAL_SOURCE_ID
    source_name = EC_CEREAL_SOURCE_NAME
    endpoint_url = EC_CEREAL_ENDPOINT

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
    def map_product(product_name: str) -> Tuple[Optional[str], str, Optional[str]]:
        """Map an EC cereal productName to canonical_crop_id using explicit verified rules."""
        norm = re.sub(r"\s+", " ", (product_name or "").strip().lower())
        if norm in VERIFIED_EC_PRODUCT_MAPPING:
            crop_id, status = VERIFIED_EC_PRODUCT_MAPPING[norm]
            return crop_id, status, None
        reason = EXPLICIT_UNMAPPED_REASONS.get(norm, "UNVERIFIED_EXTERNAL_PRODUCT_NAME")
        return None, "UNMAPPED_SOURCE_PRODUCT", reason

    @staticmethod
    def normalize_measurement_unit(raw_unit: Any) -> str:
        unit_str = str(raw_unit or "").strip().upper()
        if unit_str in {"TONNES", "TONNE", "T", "MT"} or not unit_str:
            return "EUR/tonne"
        return f"EUR/{unit_str.lower()}"

    def ingest(
        self,
        *,
        member_state_codes: Sequence[str] = ("FR", "DE", "ES", "IT", "PL"),
        begin_date: str = "2026-01-01",
        end_date: str = "2026-12-31",
        products: Optional[Sequence[str]] = None,
        max_records_per_country: int = 500,
    ) -> Dict[str, Any]:
        """
        Execute a bounded ingestion across requested EU Member States.
        Stores raw JSON per country partition, validates every observation,
        preserves stageName & EUR/tonne, and logs unmapped vs rejected counts.
        """
        if not member_state_codes:
            raise ValueError("member_state_codes must contain at least one EU country code.")
        if isinstance(max_records_per_country, bool) or not isinstance(max_records_per_country, int) or max_records_per_country <= 0:
            raise ValueError(
                f"max_records_per_country must be a positive integer (got {max_records_per_country!r})."
            )

        ec_begin = _to_ec_query_date(begin_date)
        ec_end = _to_ec_query_date(end_date)
        iso_begin = parse_ec_date_to_iso(begin_date)
        iso_end = parse_ec_date_to_iso(end_date)

        run_id = self.repository.start_import_run(
            source_id=self.source_id,
            source_name=self.source_name,
            date_from=iso_begin,
            date_to=iso_end,
            ordering_mode="member_state_partition_bounded",
        )

        total_fetched = 0
        total_accepted = 0
        total_inserted = 0
        total_duplicates = 0
        total_rejected = 0
        total_rejected_duplicates = 0
        total_unmapped = 0
        succeeded_countries = 0
        any_truncated = False
        country_results: List[Dict[str, Any]] = []
        failed_countries: List[str] = []

        try:
            for code in member_state_codes:
                code_clean = code.strip().upper()
                partition_key = f"member_state:{code_clean}"
                params: Dict[str, Any] = {
                    "memberStateCodes": code_clean,
                    "beginDate": ec_begin,
                    "endDate": ec_end,
                }
                if products:
                    params["products"] = ",".join(products)

                req_sig = f"ec_cereal:state={code_clean}:begin={ec_begin}:end={ec_end}:prod={','.join(products or [])}"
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
                    failed_countries.append(f"{code_clean}:{safe_err}")
                    country_results.append(
                        {
                            "country_code": code_clean,
                            "status": "failed",
                            "http_status": fetch_res.status_code,
                            "error": safe_err,
                            "watermark_advanced": False,
                        }
                    )
                    continue

                try:
                    parsed_json = json.loads(raw_text)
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
                    failed_countries.append(f"{code_clean}:{safe_err}")
                    country_results.append(
                        {
                            "country_code": code_clean,
                            "status": "failed",
                            "error": safe_err,
                            "watermark_advanced": False,
                        }
                    )
                    continue

                if not isinstance(parsed_json, list):
                    safe_err = "Expected JSON list"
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
                    failed_countries.append(f"{code_clean}:{safe_err}")
                    country_results.append(
                        {
                            "country_code": code_clean,
                            "status": "failed",
                            "error": safe_err,
                            "watermark_advanced": False,
                        }
                    )
                    continue

                available_in_response = len(parsed_json)
                bounded_rows = parsed_json[: int(max_records_per_country)]
                is_truncated = available_in_response > len(bounded_rows)

                valid_records: List[Dict[str, Any]] = []
                rejected_rows: List[Dict[str, Any]] = []
                country_unmapped = 0
                latest_date_seen: Optional[str] = None

                for idx, item in enumerate(bounded_rows):
                    if not isinstance(item, dict):
                        rejected_rows.append(
                            {
                                "source_id": self.source_id,
                                "record_identifier": f"{code_clean}:row_{idx}",
                                "reason": "malformed_record_not_dict",
                                "raw_record": {"value": item},
                            }
                        )
                        continue

                    product_raw = str(item.get("productName") or "").strip()
                    price_val = parse_ec_european_price(item.get("price"))
                    start_iso = parse_ec_date_to_iso(item.get("beginDate"))
                    end_iso = parse_ec_date_to_iso(item.get("endDate"))
                    ref_iso = parse_ec_date_to_iso(item.get("referencePeriod"))
                    obs_start = start_iso or ref_iso or end_iso
                    obs_end = end_iso or ref_iso or start_iso

                    if not product_raw:
                        rejected_rows.append(
                            {
                                "source_id": self.source_id,
                                "record_identifier": f"{code_clean}:row_{idx}",
                                "reason": "missing_product_name",
                                "raw_record": item,
                            }
                        )
                        continue

                    if price_val is None:
                        rejected_rows.append(
                            {
                                "source_id": self.source_id,
                                "record_identifier": f"{code_clean}:{product_raw}:{idx}",
                                "reason": f"invalid_or_missing_price:{item.get('price')!r}",
                                "raw_record": item,
                            }
                        )
                        continue

                    if not obs_start or not obs_end:
                        rejected_rows.append(
                            {
                                "source_id": self.source_id,
                                "record_identifier": f"{code_clean}:{product_raw}:{idx}",
                                "reason": "missing_or_invalid_reporting_date",
                                "raw_record": item,
                            }
                        )
                        continue

                    canonical_crop_id, mapping_status, unmapped_reason = self.map_product(product_raw)
                    if mapping_status != "EXACT_VERIFIED_MAPPING":
                        country_unmapped += 1

                    market_name = str(item.get("marketName") or "").strip()
                    stage_name = str(item.get("stageName") or "").strip()
                    week_num = item.get("weekNumber")
                    ref_period = (
                        f"W{int(week_num):02d}_{obs_end[:4]}"
                        if isinstance(week_num, (int, float)) or (isinstance(week_num, str) and week_num.isdigit())
                        else str(item.get("referencePeriod") or obs_end)
                    )

                    if latest_date_seen is None or obs_end > latest_date_seen:
                        latest_date_seen = obs_end

                    valid_records.append(
                        {
                            "source_id": self.source_id,
                            "series_code": f"ec_{_slugify(product_raw)}",
                            "original_product_name": product_raw,
                            "canonical_crop_id": canonical_crop_id,
                            "mapping_status": mapping_status,
                            "unmapped_reason": unmapped_reason,
                            "country_code": str(item.get("memberStateCode") or code_clean).strip().upper(),
                            "market_name": market_name,
                            "observation_start_date": obs_start,
                            "observation_end_date": obs_end,
                            "reference_period": ref_period,
                            "price_value": price_val,
                            "currency": "EUR",
                            "measurement_unit": self.normalize_measurement_unit(item.get("unit")),
                            "price_stage": stage_name,
                            "benchmark_type": "EU_WEEKLY_CEREAL_WHOLESALE",
                            "data_classification": "HISTORICAL_OBSERVATION",
                            "payload_sha256": fetch_res.payload_sha256,
                            "fetch_timestamp": fetch_ts,
                            "source_url": self.endpoint_url,
                            "validation_status": "VALIDATED",
                        }
                    )

                partition_status = "partial_truncated" if is_truncated else "completed"
                try:
                    commit_res = self.repository.commit_benchmark_partition_atomic(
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
                        available_count=available_in_response,
                        fetched_count=len(bounded_rows),
                        advance_watermark=bool(latest_date_seen and not is_truncated),
                        completed_date=latest_date_seen,
                        watermark_notes=f"available={available_in_response}, bounded={len(bounded_rows)}, truncated={is_truncated}",
                        partition_status=partition_status,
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
                    failed_countries.append(f"{code_clean}:{safe_err}")
                    country_results.append(
                        {
                            "country_code": code_clean,
                            "status": "failed",
                            "error": safe_err,
                            "watermark_advanced": False,
                        }
                    )
                    continue

                succeeded_countries += 1
                any_truncated = any_truncated or is_truncated
                total_fetched += len(bounded_rows)
                total_accepted += len(valid_records)
                total_inserted += commit_res["inserted"]
                total_duplicates += commit_res["duplicates"]
                total_rejected += commit_res["rejected_inserted"]
                total_rejected_duplicates += commit_res["rejected_duplicates"]
                total_unmapped += country_unmapped

                country_results.append(
                    {
                        "country_code": code_clean,
                        "status": partition_status,
                        "is_truncated": is_truncated,
                        "available_in_response": available_in_response,
                        "fetched": len(bounded_rows),
                        "validated": len(valid_records),
                        "inserted": commit_res["inserted"],
                        "duplicates": commit_res["duplicates"],
                        "rejected": commit_res["rejected_inserted"],
                        "rejected_duplicates_skipped": commit_res["rejected_duplicates"],
                        "unmapped": country_unmapped,
                        "latest_date": latest_date_seen,
                        "watermark_advanced": commit_res["watermark_advanced"],
                        "payload_sha256": fetch_res.payload_sha256,
                    }
                )

            final_status = (
                "completed"
                if not failed_countries and not any_truncated and succeeded_countries > 0
                else ("partial" if succeeded_countries > 0 else "failed")
            )
            outcome_classification = "success" if final_status == "completed" else final_status
            summary = {
                "source_id": self.source_id,
                "run_id": run_id,
                "status": final_status,
                "outcome_classification": outcome_classification,
                "countries_succeeded": succeeded_countries,
                "countries_failed": len(failed_countries),
                "fetched": total_fetched,
                "validated": total_accepted,
                "inserted": total_inserted,
                "duplicates": total_duplicates,
                "rejected": total_rejected,
                "rejected_duplicates_skipped": total_rejected_duplicates,
                "unmapped_observations": total_unmapped,
                "countries": country_results,
                "errors": failed_countries,
            }
            self.repository.finish_import_run(
                run_id=run_id,
                status=final_status,
                fetched_count=total_fetched,
                accepted_count=total_accepted,
                inserted_count=total_inserted,
                rejected_count=total_rejected,
                duplicate_count=total_duplicates,
                error_message=redact_sensitive_text("; ".join(failed_countries)) if failed_countries else None,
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

