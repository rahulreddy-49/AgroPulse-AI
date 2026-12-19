"""World Bank Commodity Price Data ('The Pink Sheet') XLSX adapter (Phase 3D.2)."""

from __future__ import annotations

import calendar
import io
import json
import math
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import httpx

from services.external_data_repository import ExternalDataRepository
from .base import compute_sha256, fetch_bytes_with_backoff, redact_sensitive_text, utc_now_iso


WB_PINK_SHEET_SOURCE_ID = "global_worldbank_pink_sheet"
WB_PINK_SHEET_SOURCE_NAME = "World Bank Commodity Price Data (The Pink Sheet)"
WB_PINK_SHEET_DEFAULT_URL = (
    "https://thedocs.worldbank.org/en/doc/"
    "74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/"
    "CMO-Historical-Data-Monthly.xlsx"
)

# Verified raw agricultural crop series mapped cleanly to canonical crop IDs
# registered in crop_registry.py (keys use whitespace-collapsed lowercase series names).
VERIFIED_WB_PRIMARY_CROP_MAP: Dict[str, str] = {
    "wheat, us srw": "wheat",
    "wheat, us hrw": "wheat",
    "rice, thai 5%": "rice",
    "rice, thai 25%": "rice",
    "rice, thai a.1": "rice",
    "rice, viet namese 5%": "rice",
    "maize": "maize",
    "barley": "barley",
    "sorghum": "sorghum",
    "soybeans": "soybean",
    "groundnuts": "groundnut",
    "cotton, a index": "cotton",
    "coffee, arabica": "coffee",
    "coffee, robusta": "coffee",
    "tea, avg 3 auctions": "tea",
    "tea, colombo": "tea",
    "tea, kolkata": "tea",
    "tea, mombasa": "tea",
    "cocoa": "cocoa",
    "banana, europe": "banana",
    "banana, us": "banana",
    "orange": "orange",
    "rubber, tsr20 **": "rubber",
    "rubber, rss3": "rubber",
    # Verified in Pink Sheet Description row 78: "Tobacco (any origin), unmanufactured"
    "tobacco, us import u.v.": "tobacco",
}

# Processed agricultural commodities / sugar derivatives stored cleanly as
# UNMAPPED_SOURCE_PRODUCT with canonical_crop_id=None (never merged into raw oilseeds/cane).
WB_PROCESSED_OR_DERIVATIVE_SERIES: Dict[str, str] = {
    "soybean oil": "PROCESSED_COMMODITY_DERIVATIVE",
    "soybean meal": "PROCESSED_COMMODITY_DERIVATIVE",
    "rapeseed oil": "PROCESSED_COMMODITY_DERIVATIVE",
    "sunflower oil": "PROCESSED_COMMODITY_DERIVATIVE",
    "palm oil": "PROCESSED_COMMODITY_DERIVATIVE",
    "palm kernel oil": "PROCESSED_COMMODITY_DERIVATIVE",
    "coconut oil": "PROCESSED_COMMODITY_DERIVATIVE",
    "groundnut oil **": "PROCESSED_COMMODITY_DERIVATIVE",
    "sugar, eu": "PROCESSED_SUGAR_BENCHMARK_NOT_RAW_CANE",
    "sugar, us": "PROCESSED_SUGAR_BENCHMARK_NOT_RAW_CANE",
    "sugar, world": "PROCESSED_SUGAR_BENCHMARK_NOT_RAW_CANE",
}

MISSING_SENTINELS = {"", "…", "..", "...", "-", "n/a", "n.a.", "na", "null", "none"}

_NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_NS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _col_letters_to_index(col: str) -> int:
    idx = 0
    for ch in col.upper():
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx


def _normalize_header_key(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip().lower())


def _normalize_wb_unit(raw_unit: str) -> str:
    txt = (raw_unit or "").strip().strip("()")
    mapping = {
        "$/mt": "USD/mt",
        "$/kg": "USD/kg",
        "$/bbl": "USD/bbl",
        "$/mmbtu": "USD/mmbtu",
        "$/cu mt": "USD/cumt",
        "$/troy oz": "USD/troy_oz",
    }
    return mapping.get(txt.lower(), txt or "UNKNOWN")


def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (value or "").strip().lower()).strip("_") or "series"


def _parse_wb_period(raw_period: str) -> Optional[Tuple[str, str, str]]:
    """
    Parse World Bank period literal e.g. '1960M01' into
    (reference_period='1960-01', start_date='1960-01-01', end_date='1960-01-31').
    Returns None if format does not match YYYYMon.
    """
    m = re.match(r"^(\d{4})M(\d{2})$", (raw_period or "").strip().upper())
    if not m:
        return None
    year = int(m.group(1))
    month = int(m.group(2))
    if not (1 <= month <= 12):
        return None
    last_day = calendar.monthrange(year, month)[1]
    ref_ym = f"{year:04d}-{month:02d}"
    return ref_ym, f"{year:04d}-{month:02d}-01", f"{year:04d}-{month:02d}-{last_day:02d}"


def parse_pink_sheet_xlsx_bytes(xlsx_bytes: bytes, *, sheet_name: str = "Monthly Prices") -> Dict[str, Any]:
    """
    Parse the World Bank Pink Sheet .xlsx workbook strictly using Python stdlib
    (zipfile + ElementTree), preserving exact header strings, units, and missing cells.
    """
    with zipfile.ZipFile(io.BytesIO(xlsx_bytes), "r") as zf:
        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
        rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rel_targets: Dict[str, str] = {}
        for rel in rels_root:
            rid = rel.attrib.get("Id")
            target = rel.attrib.get("Target", "")
            if rid:
                rel_targets[rid] = target

        sheets: Dict[str, str] = {}
        for elem in wb_root.findall(f".//{{{_NS_MAIN}}}sheet"):
            sname = elem.attrib.get("name", "")
            rid = elem.attrib.get(f"{{{_NS_REL}}}id", "")
            target = rel_targets.get(rid, "").lstrip("/")
            if target and not target.startswith("xl/"):
                target = f"xl/{target}"
            sheets[sname] = target

        if sheet_name not in sheets:
            raise ValueError(f"Worksheet {sheet_name!r} not found in workbook. Available: {list(sheets.keys())}")

        shared_strings: List[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss_root.findall(f".//{{{_NS_MAIN}}}si"):
                shared_strings.append("".join(si.itertext()))

        sheet_root = ET.fromstring(zf.read(sheets[sheet_name]))

    rows: Dict[int, Dict[int, str]] = {}
    for cell in sheet_root.findall(f".//{{{_NS_MAIN}}}c"):
        ref = cell.attrib.get("r", "")
        m = re.match(r"^([A-Z]+)(\d+)$", ref)
        if not m:
            continue
        col_idx = _col_letters_to_index(m.group(1))
        row_idx = int(m.group(2))
        ctype = cell.attrib.get("t", "")

        if ctype == "inlineStr":
            is_el = cell.find(f"{{{_NS_MAIN}}}is")
            val = "".join(is_el.itertext()) if is_el is not None else ""
        else:
            v_el = cell.find(f"{{{_NS_MAIN}}}v")
            if v_el is None or v_el.text is None:
                val = ""
            elif ctype == "s":
                ss_i = int(v_el.text)
                val = shared_strings[ss_i] if 0 <= ss_i < len(shared_strings) else ""
            else:
                val = v_el.text

        rows.setdefault(row_idx, {})[col_idx] = val

    header_row = rows.get(5, {})
    unit_row = rows.get(6, {})
    columns: List[Dict[str, Any]] = []
    for col_idx in sorted(k for k in header_row.keys() if k >= 2):
        raw_name = header_row.get(col_idx, "")
        if not raw_name.strip():
            continue
        raw_unit = unit_row.get(col_idx, "")
        columns.append(
            {
                "col_idx": col_idx,
                "original_name": raw_name,
                "norm_key": _normalize_header_key(raw_name),
                "raw_unit": raw_unit,
                "normalized_unit": _normalize_wb_unit(raw_unit),
            }
        )

    data_rows: List[Dict[str, Any]] = []
    for r_idx in sorted(r for r in rows.keys() if r >= 7):
        row_cells = rows[r_idx]
        period_raw = row_cells.get(1, "").strip()
        if not period_raw:
            continue
        parsed_period = _parse_wb_period(period_raw)
        data_rows.append(
            {
                "row_idx": r_idx,
                "period_raw": period_raw,
                "parsed_period": parsed_period,
                "cells": row_cells,
            }
        )

    return {
        "available_sheets": list(sheets.keys()),
        "target_sheet": sheet_name,
        "columns": columns,
        "data_rows": data_rows,
    }


class WorldBankPinkSheetAdapter:
    """
    Verified adapter for World Bank Pink Sheet Monthly Commodity Prices (.xlsx).
    Separates verified primary crop series, processed agricultural derivatives
    (stored with canonical_crop_id=None), and non-agricultural series (skipped).
    Never converts USD/mt or USD/kg to INR/quintal and never injects missing cells as 0.
    """

    source_id = WB_PINK_SHEET_SOURCE_ID
    source_name = WB_PINK_SHEET_SOURCE_NAME
    default_url = WB_PINK_SHEET_DEFAULT_URL

    def __init__(
        self,
        repository: Optional[ExternalDataRepository] = None,
        transport: Optional[httpx.BaseTransport] = None,
        timeout_seconds: float = 45.0,
    ) -> None:
        self.repository = repository or ExternalDataRepository()
        self.transport = transport
        self.timeout_seconds = timeout_seconds

    @staticmethod
    def classify_series(norm_key: str) -> Tuple[str, Optional[str], Optional[str]]:
        """
        Return (category, canonical_crop_id, unmapped_reason):
        - ('primary_crop', crop_id, None)
        - ('processed_derivative', None, reason)
        - ('non_crop_skipped', None, 'NON_AGRICULTURAL_OR_NON_CROP_SERIES')
        """
        if norm_key in VERIFIED_WB_PRIMARY_CROP_MAP:
            return "primary_crop", VERIFIED_WB_PRIMARY_CROP_MAP[norm_key], None
        if norm_key in WB_PROCESSED_OR_DERIVATIVE_SERIES:
            return "processed_derivative", None, WB_PROCESSED_OR_DERIVATIVE_SERIES[norm_key]
        return "non_crop_skipped", None, "NON_AGRICULTURAL_OR_NON_CROP_SERIES"

    def ingest(
        self,
        *,
        url: Optional[str] = None,
        local_xlsx_path: Optional[str] = None,
        date_from: Optional[str] = "2020-01",
        date_to: Optional[str] = None,
        include_processed_derivatives: bool = True,
        max_rows: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Ingest World Bank Pink Sheet agricultural series for a bounded YYYY-MM range.
        """
        if max_rows is not None and (isinstance(max_rows, bool) or not isinstance(max_rows, int) or max_rows <= 0):
            raise ValueError(f"max_rows must be a positive integer when provided (got {max_rows!r}).")

        source_url = url or self.default_url
        run_id = self.repository.start_import_run(
            source_id=self.source_id,
            source_name=self.source_name,
            date_from=date_from,
            date_to=date_to,
            ordering_mode="monthly_chronological_bounded",
        )

        try:
            if local_xlsx_path:
                xlsx_bytes = Path(local_xlsx_path).read_bytes()
                http_status = 200
                content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                payload_sha256 = compute_sha256(xlsx_bytes)
                req_sig = f"wb_pink_sheet:local:{Path(local_xlsx_path).name}:from={date_from}:to={date_to}"
            else:
                fetch_res = fetch_bytes_with_backoff(
                    source_url,
                    timeout_seconds=self.timeout_seconds,
                    transport=self.transport,
                )
                if not fetch_res.ok:
                    safe_err = redact_sensitive_text(fetch_res.error_message)
                    self.repository.record_failed_partition_atomic(
                        run_id=run_id,
                        source_id=self.source_id,
                        partition_key="monthly_prices_global",
                        partition_status="failed",
                        error_message=safe_err,
                        raw_payload_meta={
                            "request_signature": f"wb_pink_sheet:url:from={date_from}:to={date_to}",
                            "payload_sha256": fetch_res.payload_sha256,
                            "http_status": fetch_res.status_code or 0,
                            "content_type": fetch_res.content_type,
                            "raw_payload": safe_err,
                            "validation_result": "http_error",
                        },
                    )
                    self.repository.finish_import_run(
                        run_id=run_id,
                        status="failed",
                        error_message=safe_err,
                    )
                    return {
                        "source_id": self.source_id,
                        "run_id": run_id,
                        "status": "failed",
                        "outcome_classification": "failed",
                        "http_status": fetch_res.status_code,
                        "error": safe_err,
                    }
                xlsx_bytes = fetch_res.content
                http_status = fetch_res.status_code or 200
                content_type = fetch_res.content_type
                payload_sha256 = fetch_res.payload_sha256
                req_sig = f"wb_pink_sheet:url:from={date_from}:to={date_to}"

            fetch_ts = utc_now_iso()
            parsed = parse_pink_sheet_xlsx_bytes(xlsx_bytes)

            manifest_payload = json.dumps(
                {
                    "source_url": source_url,
                    "local_xlsx_path": local_xlsx_path,
                    "workbook_byte_length": len(xlsx_bytes),
                    "workbook_sha256": payload_sha256,
                    "available_sheets": parsed["available_sheets"],
                    "target_sheet": parsed["target_sheet"],
                    "total_columns_in_sheet": len(parsed["columns"]),
                    "total_data_rows_in_sheet": len(parsed["data_rows"]),
                    "filter_date_from": date_from,
                    "filter_date_to": date_to,
                },
                ensure_ascii=False,
            )

            # Classify series columns
            active_cols: List[Dict[str, Any]] = []
            primary_col_names: List[str] = []
            processed_col_names: List[str] = []
            skipped_non_crop_names: List[str] = []

            for col in parsed["columns"]:
                cat, crop_id, unmapped_reason = self.classify_series(col["norm_key"])
                if cat == "non_crop_skipped":
                    skipped_non_crop_names.append(col["original_name"])
                    continue
                if cat == "processed_derivative" and not include_processed_derivatives:
                    skipped_non_crop_names.append(col["original_name"])
                    continue

                if cat == "primary_crop":
                    primary_col_names.append(col["original_name"])
                else:
                    processed_col_names.append(col["original_name"])

                active_cols.append(
                    {
                        **col,
                        "category": cat,
                        "canonical_crop_id": crop_id,
                        "mapping_status": "EXACT_VERIFIED_MAPPING" if crop_id else "UNMAPPED_SOURCE_PRODUCT",
                        "unmapped_reason": unmapped_reason,
                    }
                )

            valid_records: List[Dict[str, Any]] = []
            rejected_rows: List[Dict[str, Any]] = []
            missing_cells_skipped = 0
            months_outside_window = 0
            months_matched = 0
            earliest_period: Optional[str] = None
            latest_period: Optional[str] = None
            workbook_earliest_period: Optional[str] = None
            workbook_latest_period: Optional[str] = None
            unmapped_obs_count = 0
            is_truncated = False

            for row in parsed["data_rows"]:
                parsed_period = row["parsed_period"]
                if not parsed_period:
                    rejected_rows.append(
                        {
                            "source_id": self.source_id,
                            "record_identifier": f"row_{row['row_idx']}:{row['period_raw']}",
                            "reason": f"invalid_period_format:{row['period_raw']!r}",
                            "raw_record": {"row_idx": row["row_idx"], "period_raw": row["period_raw"]},
                        }
                    )
                    continue

                ref_ym, start_iso, end_iso = parsed_period
                if workbook_earliest_period is None or ref_ym < workbook_earliest_period:
                    workbook_earliest_period = ref_ym
                if workbook_latest_period is None or ref_ym > workbook_latest_period:
                    workbook_latest_period = ref_ym

                if date_from and ref_ym < date_from:
                    months_outside_window += 1
                    continue
                if date_to and ref_ym > date_to:
                    months_outside_window += 1
                    continue

                row_matched_any = False
                row_cells = row["cells"]
                for col in active_cols:
                    raw_val = row_cells.get(col["col_idx"], "").strip()
                    if raw_val.lower() in MISSING_SENTINELS:
                        missing_cells_skipped += 1
                        continue
                    if max_rows is not None and len(valid_records) >= max_rows:
                        is_truncated = True
                        break
                    try:
                        price_val = float(raw_val)
                    except ValueError:
                        rejected_rows.append(
                            {
                                "source_id": self.source_id,
                                "record_identifier": f"{ref_ym}:{col['original_name']}",
                                "reason": f"non_numeric_price:{raw_val!r}",
                                "raw_record": {"period": ref_ym, "series": col["original_name"], "value": raw_val},
                            }
                        )
                        continue
                    if not math.isfinite(price_val) or price_val <= 0:
                        rejected_rows.append(
                            {
                                "source_id": self.source_id,
                                "record_identifier": f"{ref_ym}:{col['original_name']}",
                                "reason": f"non_positive_or_non_finite_price:{raw_val!r}",
                                "raw_record": {"period": ref_ym, "series": col["original_name"], "value": raw_val},
                            }
                        )
                        continue

                    if col["mapping_status"] != "EXACT_VERIFIED_MAPPING":
                        unmapped_obs_count += 1

                    row_matched_any = True
                    if earliest_period is None or ref_ym < earliest_period:
                        earliest_period = ref_ym
                    if latest_period is None or ref_ym > latest_period:
                        latest_period = ref_ym

                    valid_records.append(
                        {
                            "source_id": self.source_id,
                            "series_code": f"wb_{_slugify(col['original_name'])}",
                            "original_product_name": col["original_name"],
                            "canonical_crop_id": col["canonical_crop_id"],
                            "mapping_status": col["mapping_status"],
                            "unmapped_reason": col["unmapped_reason"],
                            "country_code": "GLOBAL",
                            "market_name": "World Bank Pink Sheet Global Reference",
                            "observation_start_date": start_iso,
                            "observation_end_date": end_iso,
                            "reference_period": ref_ym,
                            "price_value": price_val,
                            "currency": "USD",
                            "measurement_unit": col["normalized_unit"],
                            "price_stage": "INTERNATIONAL_BENCHMARK",
                            "benchmark_type": "GLOBAL_MONTHLY_BENCHMARK",
                            "data_classification": "HISTORICAL_OBSERVATION",
                            "payload_sha256": payload_sha256,
                            "fetch_timestamp": fetch_ts,
                            "source_url": redact_sensitive_text(source_url),
                            "validation_status": "VALIDATED",
                        }
                    )
                if row_matched_any:
                    months_matched += 1
                if is_truncated:
                    break

            partition_status = "partial_truncated" if is_truncated else "completed"
            final_status = "partial" if is_truncated else "completed"
            outcome_classification = "partial" if is_truncated else "success"
            fetched_cells = len(valid_records) + missing_cells_skipped + len(rejected_rows)

            commit_res = self.repository.commit_benchmark_partition_atomic(
                run_id=run_id,
                source_id=self.source_id,
                partition_key="monthly_prices_global",
                request_signature=req_sig,
                payload_sha256=payload_sha256,
                http_status=http_status,
                content_type=content_type,
                raw_payload=manifest_payload,
                validation_result="valid_xlsx",
                valid_records=valid_records,
                rejected_rows=rejected_rows,
                available_count=fetched_cells,
                fetched_count=fetched_cells,
                advance_watermark=bool(latest_period and not is_truncated),
                completed_date=latest_period,
                watermark_notes=f"workbook_span={workbook_earliest_period}..{workbook_latest_period}; ingested_span={earliest_period}..{latest_period}; truncated={is_truncated}",
                partition_status=partition_status,
            )

            summary = {
                "source_id": self.source_id,
                "run_id": run_id,
                "status": final_status,
                "outcome_classification": outcome_classification,
                "is_truncated": is_truncated,
                "max_rows": max_rows,
                "workbook_sha256": payload_sha256,
                "workbook_period_span": f"{workbook_earliest_period}..{workbook_latest_period}",
                "ingested_period_span": f"{earliest_period}..{latest_period}" if earliest_period else None,
                "months_matched": months_matched,
                "months_outside_window": months_outside_window,
                "primary_crop_series_count": len(primary_col_names),
                "processed_derivative_series_count": len(processed_col_names),
                "non_crop_series_skipped_count": len(skipped_non_crop_names),
                "fetched_cells": fetched_cells,
                "missing_cells_skipped": missing_cells_skipped,
                "validated": len(valid_records),
                "inserted": commit_res["inserted"],
                "duplicates": commit_res["duplicates"],
                "rejected": commit_res["rejected_inserted"],
                "rejected_duplicates_skipped": commit_res["rejected_duplicates"],
                "watermark_advanced": commit_res["watermark_advanced"],
                "unmapped_observations": unmapped_obs_count,
            }
            self.repository.finish_import_run(
                run_id=run_id,
                status=final_status,
                fetched_count=fetched_cells,
                accepted_count=len(valid_records),
                inserted_count=commit_res["inserted"],
                rejected_count=commit_res["rejected_inserted"],
                duplicate_count=commit_res["duplicates"],
                summary_meta=summary,
            )
            return summary
        except Exception as exc:
            safe_err = redact_sensitive_text(str(exc))
            self.repository.record_failed_partition_atomic(
                run_id=run_id,
                source_id=self.source_id,
                partition_key="monthly_prices_global",
                partition_status="failed",
                error_message=safe_err,
            )
            self.repository.finish_import_run(
                run_id=run_id,
                status="failed",
                error_message=safe_err,
            )
            raise

