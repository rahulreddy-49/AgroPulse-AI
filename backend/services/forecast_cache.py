"""
Deterministic, bounded forecast-result cache for AgroPulse-AI (P1.2).

Key properties:
- Deterministic SHA-256 cache keys over canonical crop, features, horizon, geographic
  context, model version/artifact fingerprint, and data observation watermark.
- Configurable TTL and maxsize via environment or constructor.
- Explicit invalidation (both in-memory clear and epoch bump for optional Redis keys).
- Strict namespace isolation (`agropulse:fcache:*` vs rate-limiter `agropulse:rl:*`).
- Never caches failed predictions or user/authentication responses.
"""

from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import os
import threading
import time
from typing import Any, Callable, Dict, Optional

from cachetools import TTLCache


DEFAULT_FORECAST_CACHE_TTL_SECONDS = 120.0
DEFAULT_FORECAST_CACHE_MAXSIZE = 256


def parse_forecast_cache_settings() -> tuple[float, int]:
    raw_ttl = (os.getenv("FORECAST_CACHE_TTL_SECONDS") or "").strip()
    raw_max = (os.getenv("FORECAST_CACHE_MAXSIZE") or "").strip()
    ttl = DEFAULT_FORECAST_CACHE_TTL_SECONDS
    maxsize = DEFAULT_FORECAST_CACHE_MAXSIZE
    if raw_ttl:
        try:
            ttl = max(0.0, min(86_400.0, float(raw_ttl)))
        except ValueError:
            raise ValueError("FORECAST_CACHE_TTL_SECONDS must be a non-negative number.")
    if raw_max:
        try:
            maxsize = max(1, min(10_000, int(raw_max)))
        except ValueError:
            raise ValueError("FORECAST_CACHE_MAXSIZE must be a positive integer.")
    return ttl, maxsize


def build_deterministic_cache_key(namespace: str, key_parts: Dict[str, Any], *, epoch: int = 0) -> str:
    """Build a collision-resistant deterministic SHA-256 key from structured inputs."""
    canonical = json.dumps(
        {"ns": namespace, "epoch": epoch, "parts": key_parts},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return f"agropulse:fcache:{namespace}:{digest}"


class ForecastResultCache:
    """Thread-safe bounded forecast result cache with optional isolated Redis backing."""

    def __init__(
        self,
        *,
        namespace: str,
        ttl_seconds: Optional[float] = None,
        maxsize: Optional[int] = None,
        redis_client: Any = None,
    ) -> None:
        env_ttl, env_max = parse_forecast_cache_settings()
        self.namespace = namespace.strip(":") or "forecast"
        self.ttl_seconds = env_ttl if ttl_seconds is None else max(0.0, float(ttl_seconds))
        self.maxsize = env_max if maxsize is None else max(1, int(maxsize))
        self._redis = redis_client
        self._lock = threading.RLock()
        self._cache: Optional[TTLCache] = (
            TTLCache(maxsize=self.maxsize, ttl=self.ttl_seconds)
            if self.ttl_seconds > 0
            else None
        )
        self._epoch = 0
        self._hits = 0
        self._misses = 0
        self._invalidations = 0
        self._backend_errors = 0

    @property
    def backend_name(self) -> str:
        return "redis+memory" if self._redis is not None else "memory"

    def build_key(self, key_parts: Dict[str, Any]) -> str:
        with self._lock:
            epoch = self._epoch
        return build_deterministic_cache_key(self.namespace, key_parts, epoch=epoch)

    def get(self, key_parts: Dict[str, Any]) -> Optional[Any]:
        if self._cache is None:
            return None
        key = self.build_key(key_parts)
        with self._lock:
            cached = self._cache.get(key)
            if cached is not None:
                self._hits += 1
                return copy.deepcopy(cached)

        if self._redis is not None:
            try:
                raw = self._redis.get(key)
                if raw:
                    decoded = json.loads(raw)
                    with self._lock:
                        if self._cache is not None:
                            self._cache[key] = copy.deepcopy(decoded)
                        self._hits += 1
                    return copy.deepcopy(decoded)
            except Exception:
                with self._lock:
                    self._backend_errors += 1

        with self._lock:
            self._misses += 1
        return None

    def set(self, key_parts: Dict[str, Any], value: Any) -> None:
        if self._cache is None or value is None:
            return
        key = self.build_key(key_parts)
        with self._lock:
            self._cache[key] = copy.deepcopy(value)
        if self._redis is not None:
            try:
                self._redis.set(key, json.dumps(value, separators=(",", ":")), ttl=int(max(1, self.ttl_seconds)))
            except Exception:
                with self._lock:
                    self._backend_errors += 1

    def get_or_compute(self, key_parts: Dict[str, Any], compute_fn: Callable[[], Any]) -> tuple[Any, bool]:
        """Return `(result, cache_hit)`. Exceptions from `compute_fn` are never cached."""
        if self._cache is None:
            return compute_fn(), False
        cached = self.get(key_parts)
        if cached is not None:
            return cached, True
        result = compute_fn()
        self.set(key_parts, result)
        return result, False

    def invalidate(self) -> None:
        with self._lock:
            if self._cache is not None:
                self._cache.clear()
            self._epoch += 1
            self._invalidations += 1

    def record_backend_error(self) -> None:
        with self._lock:
            self._backend_errors += 1

    def get_stats(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "namespace": self.namespace,
                "enabled": self._cache is not None,
                "backend": self.backend_name,
                "ttl_seconds": self.ttl_seconds,
                "maxsize": self.maxsize,
                "current_entries": len(self._cache) if self._cache is not None else 0,
                "hits": self._hits,
                "misses": self._misses,
                "invalidations": self._invalidations,
                "backend_errors": self._backend_errors,
                "epoch": self._epoch,
            }
