import asyncio
from datetime import date, datetime, timezone
import os
from typing import Any, Awaitable, Callable, Dict, Optional

import httpx
from loguru import logger

from services.market_repository import MarketRepository
from services.market_validator import validate_batch


DATA_GOV_RESOURCE_DAILY = "9ef84268-d588-465a-a308-a864a43d0070"
DATA_GOV_RESOURCE_HISTORICAL = "35985678-0d79-46b4-9ed6-6f13308a1d24"
DATA_GOV_API_BASE = "https://api.data.gov.in/resource"
DEFAULT_MAX_RECORDS_PER_RUN = 100
HARD_MAX_RECORDS_PER_RUN = 1000
MAX_PAGE_LIMIT = 100


def get_data_gov_api_key() -> str:
    """Read DATA_GOV_API_KEY solely from environment configuration; never uses demo keys."""
    return (os.getenv("DATA_GOV_API_KEY") or "").strip()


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

