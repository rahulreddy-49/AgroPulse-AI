"""Shared HTTP transport, SHA256 provenance, and helper utilities for external adapters."""

from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import httpx


NON_RETRYABLE_STATUS_CODES = {400, 401, 403, 404, 422, 429}


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format without microseconds."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def compute_sha256(data: bytes) -> str:
    """Return lowercase hexadecimal SHA-256 digest of raw payload bytes."""
    return hashlib.sha256(data).hexdigest()


_SECRET_QUERY_RE = re.compile(
    r"((?:^|[?&\s])(?:api[-_]?key|key|token|access_token|secret|password)\s*=\s*)([^\s&;,'\"]+)",
    re.IGNORECASE,
)
_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)


def redact_sensitive_text(text: Optional[str]) -> str:
    """Scrub accidental API keys, tokens, or Bearer credentials from logged error text."""
    if not text:
        return ""
    scrubbed = _SECRET_QUERY_RE.sub(r"\1[REDACTED]", str(text))
    scrubbed = _BEARER_RE.sub(r"\1[REDACTED]", scrubbed)
    return scrubbed


@dataclass(frozen=True)
class HttpFetchResult:
    """Captured result from a bounded HTTP request."""

    ok: bool
    status_code: Optional[int]
    content_type: str
    content: bytes
    payload_sha256: str
    error_message: Optional[str] = None
    attempts: int = 1


def fetch_bytes_with_backoff(
    url: str,
    *,
    params: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout_seconds: float = 30.0,
    max_retries: int = 2,
    backoff_base_seconds: float = 0.75,
    transport: Optional[httpx.BaseTransport] = None,
) -> HttpFetchResult:
    """
    Execute a synchronous HTTP GET request with safe provenance capture.

    - Never retries 400/401/403/404/422/429 responses.
    - Retries only transient 5xx responses and transport/timeout exceptions up to max_retries.
    - Never exposes credentials because all 3D.2 sources are public/unauthenticated.
    """
    attempts = 0
    last_error: Optional[str] = None
    last_status: Optional[int] = None
    default_headers = {"Accept": "*/*", "User-Agent": "AgroPulseAI-DataPipeline/3D.2"}
    if headers:
        default_headers.update(headers)

    client_kwargs: Dict[str, Any] = {
        "timeout": httpx.Timeout(timeout_seconds),
        "follow_redirects": True,
    }
    if transport is not None:
        client_kwargs["transport"] = transport

    with httpx.Client(**client_kwargs) as client:
        for attempt in range(max_retries + 1):
            attempts = attempt + 1
            try:
                response = client.get(url, params=params, headers=default_headers)
                last_status = response.status_code
                raw_bytes = response.content or b""
                content_type = response.headers.get("content-type", "")
                digest = compute_sha256(raw_bytes)

                if 200 <= response.status_code < 300:
                    return HttpFetchResult(
                        ok=True,
                        status_code=response.status_code,
                        content_type=content_type,
                        content=raw_bytes,
                        payload_sha256=digest,
                        attempts=attempts,
                    )

                if response.status_code in NON_RETRYABLE_STATUS_CODES:
                    return HttpFetchResult(
                        ok=False,
                        status_code=response.status_code,
                        content_type=content_type,
                        content=raw_bytes,
                        payload_sha256=digest,
                        error_message=redact_sensitive_text(
                            f"HTTP {response.status_code} (non-retryable): {response.text[:300]}"
                        ),
                        attempts=attempts,
                    )

                # Retry only on 5xx transient responses
                if 500 <= response.status_code < 600 and attempt < max_retries:
                    last_error = redact_sensitive_text(
                        f"HTTP {response.status_code}: {response.text[:300]}"
                    )
                    time.sleep(backoff_base_seconds * (2**attempt))
                    continue

                return HttpFetchResult(
                    ok=False,
                    status_code=response.status_code,
                    content_type=content_type,
                    content=raw_bytes,
                    payload_sha256=digest,
                    error_message=redact_sensitive_text(
                        f"HTTP {response.status_code}: {response.text[:300]}"
                    ),
                    attempts=attempts,
                )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = redact_sensitive_text(f"{type(exc).__name__}: {exc}")
                if attempt < max_retries:
                    time.sleep(backoff_base_seconds * (2**attempt))
                    continue
                return HttpFetchResult(
                    ok=False,
                    status_code=last_status,
                    content_type="",
                    content=b"",
                    payload_sha256=compute_sha256(b""),
                    error_message=last_error,
                    attempts=attempts,
                )

    return HttpFetchResult(
        ok=False,
        status_code=last_status,
        content_type="",
        content=b"",
        payload_sha256=compute_sha256(b""),
        error_message=last_error or "Unknown HTTP failure",
        attempts=attempts,
    )

