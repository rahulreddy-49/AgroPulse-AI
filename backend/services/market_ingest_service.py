import asyncio
from datetime import date, datetime, timedelta, timezone
import json
import os
from typing import Any, Awaitable, Callable, Dict, List, Optional, Sequence, Union

import httpx
from loguru import logger

from services.crop_registry import crop_registry
from services.market_repository import MarketRepository
from services.market_validator import MIN_REFERENCE_SAMPLES, normalize_text, parse_market_date, validate_batch


DATA_GOV_RESOURCE_DAILY = "9ef84268-d588-465a-a308-a864a43d0070"
DATA_GOV_RESOURCE_HISTORICAL = "35985678-0d79-46b4-9ed6-6f13308a1d24"
DATA_GOV_API_BASE = "https://api.data.gov.in/resource"
DEFAULT_MAX_RECORDS_PER_RUN = 100
HARD_MAX_RECORDS_PER_RUN = 1000
HARD_MAX_HISTORICAL_RECORDS_PER_RUN = 500
DEFAULT_MAX_HISTORICAL_PAGES = 10
HARD_MAX_HISTORICAL_PAGES = 20
MAX_PAGE_LIMIT = 100
MAX_EXACT_DATE_SPAN_DAYS = 30
MAX_API_OFFSET = 10000


def get_data_gov_api_key() -> str:
    """Read DATA_GOV_API_KEY solely from environment configuration; never uses demo keys."""
    return (os.getenv("DATA_GOV_API_KEY") or "").strip()


def _parse_optional_date(value: Optional[Union[date, str]], field_name: str) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    raw = str(value).strip()
    if not raw:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Invalid {field_name} '{raw}' (expected YYYY-MM-DD or DD/MM/YYYY)")


def build_partition_key(
    resource_id: str,
    *,
    date_str: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    state: str = "",
    commodity: str = "",
    sort_order: str = "asc",
) -> str:
    st_norm = normalize_text(state)
    cm_norm = normalize_text(commodity)
    if date_str:
        return f"{resource_id}|date={date_str}|state={st_norm}|commodity={cm_norm}"
    return f"{resource_id}|range={date_from or ''}..{date_to or ''}|state={st_norm}|commodity={cm_norm}|sort={sort_order}"


class MarketIngestService:
    """Asynchronous, rate-limit-aware, bounded data.gov.in AGMARKNET ingestion client."""

    def __init__(
        self,
        repository: Optional[MarketRepository] = None,
        *,
        timeout_seconds: float = 15.0,
        max_retries: int = 2,
        base_backoff_seconds: float = 0.5,
        sleep_fn: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        self.repository = repository or MarketRepository()
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.base_backoff_seconds = base_backoff_seconds
        self._sleep = sleep_fn

    async def _fetch_page_with_retry(
        self,
        client: httpx.AsyncClient,
        url: str,
        params: Dict[str, Any],
    ) -> tuple[str, Optional[dict], Optional[str]]:
        """
        Execute a bounded GET page request.
        Never retries 400/401/403/429; uses exponential backoff only for transient 5xx/timeouts.
        Returns (status, json_payload, safe_error_message).
        """
        attempt = 0
        while True:
            try:
                resp = await client.get(url, params=params)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt < self.max_retries:
                    delay = self.base_backoff_seconds * (2**attempt)
                    attempt += 1
                    await self._sleep(delay)
                    continue
                return ("transient_error", None, f"Network error contacting data.gov.in: {type(exc).__name__}")

            code = resp.status_code
            if code == 400:
                return ("bad_request", None, "data.gov.in rejected request parameters (HTTP 400).")
            if code in (401, 403):
                return ("auth_failed", None, f"data.gov.in authentication failed (HTTP {code}).")
            if code == 429:
                # Never repeatedly retry rate-limited responses
                return ("rate_limited", None, "data.gov.in rate limit exceeded (HTTP 429); aborting fetch.")
            if code in (408, 500, 502, 503, 504):
                if attempt < self.max_retries:
                    delay = self.base_backoff_seconds * (2**attempt)
                    attempt += 1
                    await self._sleep(delay)
                    continue
                return ("upstream_error", None, f"data.gov.in upstream error (HTTP {code}).")
            if code != 200:
                return ("http_error", None, f"Unexpected HTTP {code} from data.gov.in.")

            try:
                payload = resp.json()
            except ValueError:
                return ("malformed_response", None, "Malformed non-JSON response received from data.gov.in.")

            if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
                return (
                    "malformed_response",
                    None,
                    "Malformed API schema: JSON object with list 'records' field expected.",
                )

            return ("ok", payload, None)

    async def sync_data_gov_resource(
        self,
        *,
        resource_id: str = DATA_GOV_RESOURCE_DAILY,
        max_records: int = DEFAULT_MAX_RECORDS_PER_RUN,
        start_offset: int = 0,
        filters: Optional[Dict[str, str]] = None,
        client: Optional[httpx.AsyncClient] = None,
        reference_date: Optional[date] = None,
    ) -> dict:
        """
        Manually triggered, bounded synchronization against data.gov.in AGMARKNET API.
        Fails safely when DATA_GOV_API_KEY is missing or on auth/rate-limit/malformed responses.
        """
        started_at = datetime.now(timezone.utc).isoformat()
        source_name = f"data.gov.in AGMARKNET ({resource_id})"
        bounded_max = max(1, min(int(max_records), HARD_MAX_RECORDS_PER_RUN))
        offset = max(0, int(start_offset))

        api_key = get_data_gov_api_key()
        if not api_key:
            msg = "DATA_GOV_API_KEY is not configured; authenticated data.gov.in sync cannot run."
            logger.warning(msg)
            self.repository.record_ingestion_run(
                source_dataset_id=resource_id,
                source_name=source_name,
                started_at=started_at,
                status="unavailable",
                error_message=msg,
            )
            return {
                "status": "unavailable",
                "resource_id": resource_id,
                "message": msg,
                "fetched": 0,
                "accepted": 0,
                "inserted": 0,
                "updated": 0,
                "rejected": 0,
                "duplicates": 0,
                "quarantined": 0,
            }

        url = f"{DATA_GOV_API_BASE}/{resource_id}"
        raw_records = []
        fetch_status = "ok"
        error_msg: Optional[str] = None

        owns_client = client is None
        async_client = client or httpx.AsyncClient(
            timeout=self.timeout_seconds,
            headers={"User-Agent": "AgroPulseAI-Ingest/1.0"},
        )
        try:
            while len(raw_records) < bounded_max:
                remaining = bounded_max - len(raw_records)
                page_limit = min(MAX_PAGE_LIMIT, remaining)
                params: Dict[str, Any] = {
                    "api-key": api_key,
                    "format": "json",
                    "offset": offset,
                    "limit": page_limit,
                }
                if filters:
                    for fk, fv in filters.items():
                        if str(fv).strip():
                            params[f"filters[{fk}]"] = str(fv).strip()

                page_status, payload, page_err = await self._fetch_page_with_retry(
                    async_client, url, params
                )
                if page_status != "ok" or payload is None:
                    fetch_status = page_status
                    error_msg = page_err
                    break

                page_records = payload.get("records", [])
                if not page_records:
                    break

                raw_records.extend(page_records)
                if len(page_records) < page_limit:
                    break
                offset += len(page_records)
        finally:
            if owns_client:
                await async_client.aclose()

        # Validate & persist whatever valid records were retrieved even if a later page hit rate limit
        commodity_medians = self.repository.get_commodity_price_baselines(
            crops=crop_registry,
            min_samples=MIN_REFERENCE_SAMPLES,
        )
        validation = validate_batch(
            raw_records,
            source_dataset_id=resource_id,
            source_name=source_name,
            verification_status="verified_official",
            reference_date=reference_date,
            commodity_medians=commodity_medians,
            min_reference_samples=MIN_REFERENCE_SAMPLES,
        )
        db_counts = self.repository.upsert_observations(
            validation.accepted,
            quarantined=validation.quarantined,
            unmapped_mandis=validation.unmapped_mandis,
            rejected=validation.rejected,
        )

        total_duplicates = validation.duplicate_in_batch_count + db_counts["duplicates"]
        final_status = "success" if fetch_status == "ok" else fetch_status
        self.repository.record_ingestion_run(
            source_dataset_id=resource_id,
            source_name=source_name,
            started_at=started_at,
            status=final_status,
            fetched_count=len(raw_records),
            accepted_count=validation.accepted_count,
            inserted_count=db_counts["inserted"],
            updated_count=db_counts["updated"],
            rejected_count=validation.rejected_count,
            duplicate_count=total_duplicates,
            quarantined_count=validation.quarantined_count,
            error_message=error_msg,
        )

        return {
            "status": final_status,
            "resource_id": resource_id,
            "message": error_msg or "Synchronization completed.",
            "fetched": len(raw_records),
            "accepted": validation.accepted_count,
            "inserted": db_counts["inserted"],
            "updated": db_counts["updated"],
            "rejected": validation.rejected_count,
            "duplicates": total_duplicates,
            "quarantined": validation.quarantined_count,
            "warnings_count": validation.warning_count,
            "warnings_sample": validation.warnings[:10],
        }

    async def sync_historical_resource(
        self,
        *,
        resource_id: str = DATA_GOV_RESOURCE_HISTORICAL,
        date_from: Optional[Union[date, str]] = None,
        date_to: Optional[Union[date, str]] = None,
        target_dates: Optional[Sequence[Union[date, str]]] = None,
        max_records: int = 250,
        per_date_limit: Optional[int] = None,
        max_pages: int = DEFAULT_MAX_HISTORICAL_PAGES,
        state: Optional[str] = None,
        commodity: Optional[str] = None,
        sort_order: str = "desc",
        deterministic_sort: bool = True,
        resume: bool = True,
        skip_completed_partitions: bool = False,
        inter_request_delay_seconds: float = 0.0,
        client: Optional[httpx.AsyncClient] = None,
        reference_date: Optional[date] = None,
    ) -> dict:
        """
        Bounded incremental collector for historical AGMARKNET resource (35985678-0d79-46b4-9ed6-6f13308a1d24).
        Uses supported API sorting (ORDER: Market, Commodity; plus Arrival_Date), persists partition
        state in collection_partitions for resume safety, tracks api_total per partition explicitly
        (complete / partial / failed + subdivision recommendations), and stays bounded (<= 500 records).
        """
        started_at = datetime.now(timezone.utc).isoformat()
        source_name = f"data.gov.in AGMARKNET Historical ({resource_id})"
        bounded_max = max(1, min(int(max_records), HARD_MAX_HISTORICAL_RECORDS_PER_RUN))
        bounded_pages = max(1, min(int(max_pages), HARD_MAX_HISTORICAL_PAGES))
        normalized_sort = sort_order.strip().lower() if sort_order else "desc"

        def _fail_early(status: str, message: str, d_from: Optional[str] = None, d_to: Optional[str] = None) -> dict:
            self.repository.record_ingestion_run(
                source_dataset_id=resource_id,
                source_name=source_name,
                started_at=started_at,
                status=status,
                date_from=d_from,
                date_to=d_to,
                window_complete=False,
                date_completeness_json="[]",
                ordering_mode="none",
                error_message=message,
            )
            return {
                "status": status,
                "resource_id": resource_id,
                "source_name": source_name,
                "message": message,
                "started_at": started_at,
                "date_from": d_from,
                "date_to": d_to,
                "fetched": 0,
                "accepted": 0,
                "inserted": 0,
                "updated": 0,
                "rejected": 0,
                "duplicates": 0,
                "quarantined": 0,
                "out_of_range_skipped": 0,
                "pages_fetched": 0,
                "window_complete": False,
                "incomplete_dates_count": 0,
                "failed_dates_count": 0,
                "skipped_completed_partitions": 0,
                "resumed_from_offset": 0,
                "subdivision_recommended": False,
                "ordering_mode": "none",
                "date_windows": [],
                "earliest_arrival_date": None,
                "latest_arrival_date": None,
                "rejected_sample_reasons": [],
            }

        if normalized_sort not in {"asc", "desc"}:
            return _fail_early("bad_request", f"Invalid sort_order '{sort_order}' (expected 'asc' or 'desc').")

        try:
            parsed_from = _parse_optional_date(date_from, "date_from")
            parsed_to = _parse_optional_date(date_to, "date_to")
            parsed_targets: Optional[List[date]] = None
            if target_dates:
                parsed_targets = [
                    d
                    for d in (
                        _parse_optional_date(item, "target_dates") for item in target_dates
                    )
                    if d is not None
                ]
        except ValueError as exc:
            return _fail_early("bad_request", str(exc))

        if parsed_from and parsed_to and parsed_from > parsed_to:
            return _fail_early(
                "bad_request",
                f"Invalid date range: date_from ({parsed_from.isoformat()}) > date_to ({parsed_to.isoformat()}).",
                parsed_from.isoformat(),
                parsed_to.isoformat(),
            )

        from_iso = parsed_from.isoformat() if parsed_from else (
            min(parsed_targets).isoformat() if parsed_targets else None
        )
        to_iso = parsed_to.isoformat() if parsed_to else (
            max(parsed_targets).isoformat() if parsed_targets else None
        )

        api_key = get_data_gov_api_key()
        if not api_key:
            msg = "DATA_GOV_API_KEY is not configured; authenticated historical data.gov.in sync cannot run."
            logger.warning(msg)
            return _fail_early("unavailable", msg, from_iso, to_iso)

        url = f"{DATA_GOV_API_BASE}/{resource_id}"
        base_filters: Dict[str, str] = {}
        if state and normalize_text(state):
            base_filters["State"] = normalize_text(state)
        if commodity and normalize_text(commodity):
            base_filters["Commodity"] = normalize_text(commodity)

        # Build date queue when explicit target_dates OR a narrow [date_from..date_to] window is supplied
        exact_date_queue: Optional[List[date]] = None
        if parsed_targets:
            unique_dates = sorted(set(parsed_targets), reverse=(normalized_sort == "desc"))
            exact_date_queue = unique_dates
        elif parsed_from and parsed_to and ((parsed_to - parsed_from).days + 1) <= MAX_EXACT_DATE_SPAN_DAYS:
            span = (parsed_to - parsed_from).days + 1
            exact_date_queue = [parsed_from + timedelta(days=i) for i in range(span)]
            if normalized_sort == "desc":
                exact_date_queue.reverse()

        raw_records: List[dict] = []
        fetch_status = "ok"
        error_msg: Optional[str] = None
        pages_fetched = 0
        date_windows: List[dict] = []
        pending_partition_updates: List[dict] = []
        skipped_completed_partitions = 0
        resumed_from_offset = 0
        subdivision_recommended = False
        ordering_mode = (
            ("sorted_market_commodity" if deterministic_sort else "exact_date_unsorted")
            if exact_date_queue
            else f"sorted_arrival_date_{normalized_sort}"
        )

        owns_client = client is None
        async_client = client or httpx.AsyncClient(
            timeout=max(self.timeout_seconds, 25.0),
            headers={"User-Agent": "AgroPulseAI-HistoricalIngest/1.0"},
        )
        try:
            if exact_date_queue:
                state_f = base_filters.get("State", "")
                comm_f = base_filters.get("Commodity", "")
                for target_d in exact_date_queue:
                    iso_d = target_d.isoformat()
                    pkey = build_partition_key(
                        resource_id,
                        date_str=iso_d,
                        state=state_f,
                        commodity=comm_f,
                    )
                    existing_part = self.repository.get_partition(pkey)
                    if (
                        skip_completed_partitions
                        and existing_part
                        and existing_part.get("status") == "complete"
                    ):
                        skipped_completed_partitions += 1
                        date_windows.append(
                            {
                                "partition_key": pkey,
                                "date": iso_d,
                                "state_filter": state_f,
                                "commodity_filter": comm_f,
                                "fetched": existing_part.get("fetched_count", 0),
                                "api_total": existing_part.get("api_total"),
                                "status": "complete",
                                "skipped": True,
                                "reason": "Previously completed partition skipped cleanly.",
                            }
                        )
                        continue

                    if len(raw_records) >= bounded_max or pages_fetched >= bounded_pages or fetch_status != "ok":
                        w_status = "failed" if fetch_status != "ok" else "partial"
                        reason = (
                            f"Aborted prior to fetch due to {fetch_status}"
                            if fetch_status != "ok"
                            else "Skipped because run max_records or max_pages cap was reached"
                        )
                        date_windows.append(
                            {
                                "partition_key": pkey,
                                "date": iso_d,
                                "state_filter": state_f,
                                "commodity_filter": comm_f,
                                "fetched": 0,
                                "api_total": None,
                                "status": w_status,
                                "reason": reason,
                            }
                        )
                        pending_partition_updates.append(
                            {
                                "partition_key": pkey,
                                "source_dataset_id": resource_id,
                                "date_from": iso_d,
                                "date_to": iso_d,
                                "state_filter": state_f,
                                "commodity_filter": comm_f,
                                "sort_order": "asc" if deterministic_sort else "none",
                                "api_total": existing_part.get("api_total") if existing_part else None,
                                "fetched_count": existing_part.get("fetched_count", 0) if existing_part else 0,
                                "next_offset": existing_part.get("next_offset", 0) if existing_part else 0,
                                "status": w_status,
                                "subdivision_suggested": False,
                                "error_message": reason,
                            }
                        )
                        continue

                    date_offset = 0
                    prior_fetched = 0
                    api_total_int: Optional[int] = None
                    if (
                        resume
                        and existing_part
                        and existing_part.get("status") in {"partial", "failed"}
                        and 0 < int(existing_part.get("next_offset") or 0) < MAX_API_OFFSET
                    ):
                        date_offset = int(existing_part["next_offset"])
                        prior_fetched = int(existing_part.get("fetched_count") or 0)
                        if existing_part.get("api_total") is not None:
                            api_total_int = int(existing_part["api_total"])
                        resumed_from_offset = max(resumed_from_offset, date_offset)

                    date_collected = 0
                    exhausted_date = False
                    date_page_error = False
                    date_cap = (
                        min(int(per_date_limit), bounded_max - len(raw_records))
                        if per_date_limit and per_date_limit > 0
                        else bounded_max - len(raw_records)
                    )
                    while (
                        date_collected < date_cap
                        and len(raw_records) < bounded_max
                        and pages_fetched < bounded_pages
                        and date_offset < MAX_API_OFFSET
                    ):
                        if pages_fetched > 0 and inter_request_delay_seconds > 0:
                            await self._sleep(inter_request_delay_seconds)
                        page_limit = min(MAX_PAGE_LIMIT, date_cap - date_collected, bounded_max - len(raw_records))
                        params: Dict[str, Any] = {
                            "api-key": api_key,
                            "format": "json",
                            "offset": date_offset,
                            "limit": page_limit,
                            "filters[Arrival_Date]": target_d.strftime("%d/%m/%Y"),
                        }
                        if deterministic_sort:
                            params["sort[Market]"] = "asc"
                            params["sort[Commodity]"] = "asc"
                        for fk, fv in base_filters.items():
                            params[f"filters[{fk}]"] = fv

                        pages_fetched += 1
                        page_status, payload, page_err = await self._fetch_page_with_retry(
                            async_client, url, params
                        )
                        if page_status != "ok" or payload is None:
                            fetch_status = page_status
                            error_msg = page_err
                            date_page_error = True
                            break

                        if isinstance(payload.get("total"), int):
                            api_total_int = int(payload["total"])

                        page_records = payload.get("records", [])
                        if not page_records:
                            exhausted_date = True
                            break
                        raw_records.extend(page_records)
                        date_collected += len(page_records)
                        date_offset += len(page_records)
                        if len(page_records) < page_limit or (
                            api_total_int is not None and (prior_fetched + date_collected) >= api_total_int
                        ):
                            exhausted_date = True
                            break

                    cumulative_fetched = prior_fetched + date_collected
                    needs_subdiv = bool(
                        api_total_int is not None
                        and (api_total_int > HARD_MAX_HISTORICAL_RECORDS_PER_RUN or api_total_int > MAX_API_OFFSET)
                    )
                    if needs_subdiv:
                        subdivision_recommended = True

                    is_complete = (
                        not date_page_error
                        and fetch_status == "ok"
                        and exhausted_date
                        and (api_total_int is None or cumulative_fetched >= api_total_int)
                    )
                    if is_complete:
                        w_status = "complete"
                        w_reason = "Full partition fetched."
                    elif date_page_error and cumulative_fetched == 0:
                        w_status = "failed"
                        w_reason = error_msg or f"Fetch failed with {fetch_status}."
                    else:
                        w_status = "partial"
                        if date_page_error and error_msg:
                            w_reason = f"Interrupted after {cumulative_fetched} rows: {error_msg}"
                        elif api_total_int is not None:
                            w_reason = (
                                f"Fetched {cumulative_fetched} of {api_total_int} available records"
                                + (" (subdivide by State/Commodity)." if needs_subdiv else " (bounded cap).")
                            )
                        else:
                            w_reason = f"Fetched {cumulative_fetched} records before reaching page/record limit."

                    date_windows.append(
                        {
                            "partition_key": pkey,
                            "date": iso_d,
                            "state_filter": state_f,
                            "commodity_filter": comm_f,
                            "fetched": date_collected,
                            "cumulative_fetched": cumulative_fetched,
                            "api_total": api_total_int if api_total_int is not None else (date_collected if is_complete else None),
                            "next_offset": date_offset,
                            "status": w_status,
                            "subdivision_suggested": needs_subdiv,
                            "reason": w_reason,
                        }
                    )
                    pending_partition_updates.append(
                        {
                            "partition_key": pkey,
                            "source_dataset_id": resource_id,
                            "date_from": iso_d,
                            "date_to": iso_d,
                            "state_filter": state_f,
                            "commodity_filter": comm_f,
                            "sort_order": "asc" if deterministic_sort else "none",
                            "api_total": api_total_int if api_total_int is not None else (date_collected if is_complete else None),
                            "fetched_count": cumulative_fetched,
                            "next_offset": date_offset,
                            "status": w_status,
                            "subdivision_suggested": needs_subdiv,
                            "error_message": None if w_status == "complete" else w_reason,
                        }
                    )
            else:
                state_f = base_filters.get("State", "")
                comm_f = base_filters.get("Commodity", "")
                pkey = build_partition_key(
                    resource_id,
                    date_from=from_iso,
                    date_to=to_iso,
                    state=state_f,
                    commodity=comm_f,
                    sort_order=normalized_sort,
                )
                existing_part = self.repository.get_partition(pkey)
                if (
                    skip_completed_partitions
                    and existing_part
                    and existing_part.get("status") == "complete"
                ):
                    skipped_completed_partitions += 1
                    date_windows.append(
                        {
                            "partition_key": pkey,
                            "date_from": from_iso,
                            "date_to": to_iso,
                            "state_filter": state_f,
                            "commodity_filter": comm_f,
                            "fetched": existing_part.get("fetched_count", 0),
                            "api_total": existing_part.get("api_total"),
                            "status": "complete",
                            "skipped": True,
                            "reason": "Previously completed partition skipped cleanly.",
                        }
                    )
                else:
                    offset = 0
                    prior_fetched = 0
                    api_total_int = None
                    if (
                        resume
                        and existing_part
                        and existing_part.get("status") in {"partial", "failed"}
                        and 0 < int(existing_part.get("next_offset") or 0) < MAX_API_OFFSET
                    ):
                        offset = int(existing_part["next_offset"])
                        prior_fetched = int(existing_part.get("fetched_count") or 0)
                        if existing_part.get("api_total") is not None:
                            api_total_int = int(existing_part["api_total"])
                        resumed_from_offset = max(resumed_from_offset, offset)

                    exhausted_sweep = False
                    while (
                        len(raw_records) < bounded_max
                        and pages_fetched < bounded_pages
                        and offset < MAX_API_OFFSET
                    ):
                        if pages_fetched > 0 and inter_request_delay_seconds > 0:
                            await self._sleep(inter_request_delay_seconds)
                        remaining = bounded_max - len(raw_records)
                        page_limit = min(MAX_PAGE_LIMIT, remaining)
                        params = {
                            "api-key": api_key,
                            "format": "json",
                            "offset": offset,
                            "limit": page_limit,
                            "sort[Arrival_Date]": normalized_sort,
                        }
                        if deterministic_sort:
                            params["sort[Market]"] = "asc"
                        for fk, fv in base_filters.items():
                            params[f"filters[{fk}]"] = fv

                        pages_fetched += 1
                        page_status, payload, page_err = await self._fetch_page_with_retry(
                            async_client, url, params
                        )
                        if page_status != "ok" or payload is None:
                            fetch_status = page_status
                            error_msg = page_err
                            break

                        if isinstance(payload.get("total"), int):
                            api_total_int = int(payload["total"])

                        page_records = payload.get("records", [])
                        if not page_records:
                            exhausted_sweep = True
                            break

                        raw_records.extend(page_records)
                        offset += len(page_records)

                        # Early-stop sorted pagination once all valid dates on a page pass [date_from, date_to]
                        page_dates: List[date] = []
                        for rec in page_records:
                            if not isinstance(rec, dict):
                                continue
                            raw_dt = rec.get("Arrival_Date") or rec.get("arrival_date") or rec.get("date")
                            try:
                                page_dates.append(parse_market_date(raw_dt, reference_date=reference_date))
                            except ValueError:
                                continue

                        if parsed_from and normalized_sort == "desc" and page_dates and max(page_dates) < parsed_from:
                            exhausted_sweep = True
                            break
                        if parsed_to and normalized_sort == "asc" and page_dates and min(page_dates) > parsed_to:
                            exhausted_sweep = True
                            break

                        if len(page_records) < page_limit or (
                            api_total_int is not None and (prior_fetched + len(raw_records)) >= api_total_int
                        ):
                            exhausted_sweep = True
                            break

                    cumulative_fetched = prior_fetched + len(raw_records)
                    needs_subdiv = bool(
                        api_total_int is not None
                        and (api_total_int > HARD_MAX_HISTORICAL_RECORDS_PER_RUN or api_total_int > MAX_API_OFFSET)
                    )
                    if needs_subdiv:
                        subdivision_recommended = True
                    sweep_complete = fetch_status == "ok" and exhausted_sweep
                    if sweep_complete:
                        w_status = "complete"
                        w_reason = "Sorted date sweep reached boundary cleanly."
                    elif fetch_status != "ok" and cumulative_fetched == 0:
                        w_status = "failed"
                        w_reason = error_msg or f"Sorted sweep failed ({fetch_status})."
                    else:
                        w_status = "partial"
                        w_reason = (
                            error_msg
                            or f"Sorted sweep stopped after {cumulative_fetched} cumulative records across {pages_fetched} page(s)."
                        )

                    date_windows.append(
                        {
                            "partition_key": pkey,
                            "date_from": from_iso,
                            "date_to": to_iso,
                            "state_filter": state_f,
                            "commodity_filter": comm_f,
                            "fetched": len(raw_records),
                            "cumulative_fetched": cumulative_fetched,
                            "api_total": api_total_int,
                            "next_offset": offset,
                            "status": w_status,
                            "subdivision_suggested": needs_subdiv,
                            "reason": w_reason,
                        }
                    )
                    pending_partition_updates.append(
                        {
                            "partition_key": pkey,
                            "source_dataset_id": resource_id,
                            "date_from": from_iso,
                            "date_to": to_iso,
                            "state_filter": state_f,
                            "commodity_filter": comm_f,
                            "sort_order": normalized_sort,
                            "api_total": api_total_int,
                            "fetched_count": cumulative_fetched,
                            "next_offset": offset,
                            "status": w_status,
                            "subdivision_suggested": needs_subdiv,
                            "error_message": None if w_status == "complete" else w_reason,
                        }
                    )
        finally:
            if owns_client:
                await async_client.aclose()

        commodity_medians = self.repository.get_commodity_price_baselines(
            crops=crop_registry,
            min_samples=MIN_REFERENCE_SAMPLES,
        )
        validation = validate_batch(
            raw_records,
            source_dataset_id=resource_id,
            source_name=source_name,
            verification_status="verified_official",
            reference_date=reference_date,
            date_from=parsed_from,
            date_to=parsed_to,
            commodity_medians=commodity_medians,
            min_reference_samples=MIN_REFERENCE_SAMPLES,
        )
        db_counts = self.repository.upsert_observations(
            validation.accepted,
            quarantined=validation.quarantined,
            unmapped_mandis=validation.unmapped_mandis,
            rejected=validation.rejected,
        )

        total_duplicates = validation.duplicate_in_batch_count + db_counts["duplicates"]
        final_status = "success" if fetch_status == "ok" else fetch_status
        accepted_dates = sorted(r.arrival_date for r in validation.accepted)
        failed_count = sum(1 for w in date_windows if w.get("status") == "failed")
        incomplete_count = sum(1 for w in date_windows if w.get("status") != "complete")
        window_complete = bool(date_windows) and incomplete_count == 0

        run_id = self.repository.record_ingestion_run(
            source_dataset_id=resource_id,
            source_name=source_name,
            started_at=started_at,
            status=final_status,
            fetched_count=len(raw_records),
            accepted_count=validation.accepted_count,
            inserted_count=db_counts["inserted"],
            updated_count=db_counts["updated"],
            rejected_count=validation.rejected_count,
            duplicate_count=total_duplicates,
            quarantined_count=validation.quarantined_count,
            date_from=from_iso,
            date_to=to_iso,
            window_complete=window_complete,
            date_completeness_json=json.dumps(date_windows),
            ordering_mode=ordering_mode,
            error_message=error_msg,
        )
        for p_upd in pending_partition_updates:
            self.repository.upsert_partition(**p_upd, last_run_id=run_id)

        return {
            "status": final_status,
            "resource_id": resource_id,
            "source_name": source_name,
            "message": error_msg or "Historical synchronization completed.",
            "started_at": started_at,
            "date_from": from_iso,
            "date_to": to_iso,
            "fetched": len(raw_records),
            "accepted": validation.accepted_count,
            "inserted": db_counts["inserted"],
            "updated": db_counts["updated"],
            "rejected": validation.rejected_count,
            "duplicates": total_duplicates,
            "quarantined": validation.quarantined_count,
            "out_of_range_skipped": validation.out_of_range_count,
            "pages_fetched": pages_fetched,
            "window_complete": window_complete,
            "incomplete_dates_count": incomplete_count,
            "failed_dates_count": failed_count,
            "skipped_completed_partitions": skipped_completed_partitions,
            "resumed_from_offset": resumed_from_offset,
            "subdivision_recommended": subdivision_recommended,
            "ordering_mode": ordering_mode,
            "date_windows": date_windows,
            "earliest_arrival_date": accepted_dates[0] if accepted_dates else None,
            "latest_arrival_date": accepted_dates[-1] if accepted_dates else None,
            "rejected_sample_reasons": validation.rejected_reasons[:10],
            "warnings_count": validation.warning_count,
            "warnings_sample": validation.warnings[:10],
        }

