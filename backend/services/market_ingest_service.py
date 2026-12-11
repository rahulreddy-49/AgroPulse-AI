import asyncio
from datetime import date, datetime, timedelta, timezone
import os
from typing import Any, Awaitable, Callable, Dict, List, Optional, Sequence, Union

import httpx
from loguru import logger

from services.market_repository import MarketRepository
from services.market_validator import normalize_text, parse_market_date, validate_batch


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
        validation = validate_batch(
            raw_records,
            source_dataset_id=resource_id,
            source_name=source_name,
            verification_status="verified_official",
            reference_date=reference_date,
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
        client: Optional[httpx.AsyncClient] = None,
        reference_date: Optional[date] = None,
    ) -> dict:
        """
        Bounded incremental collector for historical AGMARKNET resource (35985678-0d79-46b4-9ed6-6f13308a1d24).
        Supports exact-date querying for narrow windows/sampled dates and sorted sweeps with early cutoff,
        strictly capped at HARD_MAX_HISTORICAL_RECORDS_PER_RUN (500) and bounded pages.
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

        owns_client = client is None
        async_client = client or httpx.AsyncClient(
            timeout=max(self.timeout_seconds, 25.0),
            headers={"User-Agent": "AgroPulseAI-HistoricalIngest/1.0"},
        )
        try:
            if exact_date_queue:
                for target_d in exact_date_queue:
                    if len(raw_records) >= bounded_max or pages_fetched >= bounded_pages or fetch_status != "ok":
                        break
                    date_offset = 0
                    date_collected = 0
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
                        page_limit = min(MAX_PAGE_LIMIT, date_cap - date_collected, bounded_max - len(raw_records))
                        params: Dict[str, Any] = {
                            "api-key": api_key,
                            "format": "json",
                            "offset": date_offset,
                            "limit": page_limit,
                            "filters[Arrival_Date]": target_d.strftime("%d/%m/%Y"),
                        }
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

                        page_records = payload.get("records", [])
                        if not page_records:
                            break
                        raw_records.extend(page_records)
                        date_collected += len(page_records)
                        if len(page_records) < page_limit:
                            break
                        date_offset += len(page_records)
            else:
                offset = 0
                while (
                    len(raw_records) < bounded_max
                    and pages_fetched < bounded_pages
                    and offset < MAX_API_OFFSET
                ):
                    remaining = bounded_max - len(raw_records)
                    page_limit = min(MAX_PAGE_LIMIT, remaining)
                    params = {
                        "api-key": api_key,
                        "format": "json",
                        "offset": offset,
                        "limit": page_limit,
                        "sort[Arrival_Date]": normalized_sort,
                    }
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

                    page_records = payload.get("records", [])
                    if not page_records:
                        break

                    raw_records.extend(page_records)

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
                        break
                    if parsed_to and normalized_sort == "asc" and page_dates and min(page_dates) > parsed_to:
                        break

                    if len(page_records) < page_limit:
                        break
                    offset += len(page_records)
        finally:
            if owns_client:
                await async_client.aclose()

        validation = validate_batch(
            raw_records,
            source_dataset_id=resource_id,
            source_name=source_name,
            verification_status="verified_official",
            reference_date=reference_date,
            date_from=parsed_from,
            date_to=parsed_to,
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
            date_from=from_iso,
            date_to=to_iso,
            error_message=error_msg,
        )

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
            "earliest_arrival_date": accepted_dates[0] if accepted_dates else None,
            "latest_arrival_date": accepted_dates[-1] if accepted_dates else None,
            "rejected_sample_reasons": validation.rejected_reasons[:10],
        }

