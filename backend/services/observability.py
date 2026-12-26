"""
Lightweight thread-safe operational metrics registry for AgroPulse-AI (P1.2).

Uses bounded-cardinality route templates and status classes only. Never stores
user IDs, raw query strings, tokens, cookies, API keys, or filesystem paths.
"""

from __future__ import annotations

import threading
from typing import Any, Dict


def _status_class(status_code: int) -> str:
    if 200 <= status_code < 300:
        return "2xx"
    if 300 <= status_code < 400:
        return "3xx"
    if 400 <= status_code < 500:
        return "4xx"
    return "5xx"


class RuntimeMetricsRegistry:
    """Bounded in-memory operational counters and latency accumulators."""

    def __init__(self, max_route_keys: int = 128) -> None:
        self._lock = threading.RLock()
        self._max_route_keys = max(16, int(max_route_keys))
        self._requests_total = 0
        self._errors_4xx = 0
        self._errors_5xx = 0
        self._rate_limit_rejections = 0
        self._route_stats: Dict[str, Dict[str, Any]] = {}
        self._db_stats: Dict[str, Dict[str, Any]] = {}
        self._forecast_stats: Dict[str, Dict[str, Any]] = {}
        self._external_failures: Dict[str, int] = {}

    def record_http_request(self, *, route_template: str, status_code: int, duration_ms: float) -> None:
        norm_route = route_template if route_template.startswith("/") else "/other"
        cls_key = _status_class(status_code)
        dur = max(0.0, float(duration_ms))
        with self._lock:
            self._requests_total += 1
            if 400 <= status_code < 500:
                self._errors_4xx += 1
            elif status_code >= 500:
                self._errors_5xx += 1
            if status_code == 429:
                self._rate_limit_rejections += 1

            bucket_key = norm_route if (norm_route in self._route_stats or len(self._route_stats) < self._max_route_keys) else "/other"
            entry = self._route_stats.setdefault(
                bucket_key,
                {"count": 0, "2xx": 0, "3xx": 0, "4xx": 0, "5xx": 0, "rate_limited": 0, "total_ms": 0.0, "max_ms": 0.0},
            )
            entry["count"] += 1
            entry[cls_key] += 1
            if status_code == 429:
                entry["rate_limited"] += 1
            entry["total_ms"] += dur
            if dur > entry["max_ms"]:
                entry["max_ms"] = dur

    def record_db_op(self, db_name: str, duration_ms: float, *, ok: bool = True) -> None:
        dur = max(0.0, float(duration_ms))
        key = db_name if db_name in {"app_db", "market_db"} else "other_db"
        with self._lock:
            entry = self._db_stats.setdefault(key, {"count": 0, "errors": 0, "total_ms": 0.0, "max_ms": 0.0})
            entry["count"] += 1
            if not ok:
                entry["errors"] += 1
            entry["total_ms"] += dur
            if dur > entry["max_ms"]:
                entry["max_ms"] = dur

    def record_forecast_exec(self, kind: str, duration_ms: float, *, cache_hit: bool) -> None:
        dur = max(0.0, float(duration_ms))
        key = kind if kind in {"statistical", "ml_predict"} else "other"
        with self._lock:
            entry = self._forecast_stats.setdefault(
                key,
                {"count": 0, "cache_hits": 0, "cache_misses": 0, "total_ms": 0.0, "max_ms": 0.0},
            )
            entry["count"] += 1
            if cache_hit:
                entry["cache_hits"] += 1
            else:
                entry["cache_misses"] += 1
            entry["total_ms"] += dur
            if dur > entry["max_ms"]:
                entry["max_ms"] = dur

    def record_external_failure(self, provider: str) -> None:
        key = provider if provider in {"weather", "data_gov", "gemini", "groq"} else "other"
        with self._lock:
            self._external_failures[key] = self._external_failures.get(key, 0) + 1

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            routes_out = {}
            for route, st in self._route_stats.items():
                cnt = max(1, st["count"])
                routes_out[route] = {
                    "count": st["count"],
                    "2xx": st["2xx"],
                    "4xx": st["4xx"],
                    "5xx": st["5xx"],
                    "rate_limited": st["rate_limited"],
                    "avg_ms": round(st["total_ms"] / cnt, 2),
                    "max_ms": round(st["max_ms"], 2),
                }
            db_out = {}
            for name, st in self._db_stats.items():
                cnt = max(1, st["count"])
                db_out[name] = {
                    "count": st["count"],
                    "errors": st["errors"],
                    "avg_ms": round(st["total_ms"] / cnt, 2),
                    "max_ms": round(st["max_ms"], 2),
                }
            fc_out = {}
            for kind, st in self._forecast_stats.items():
                cnt = max(1, st["count"])
                fc_out[kind] = {
                    "count": st["count"],
                    "cache_hits": st["cache_hits"],
                    "cache_misses": st["cache_misses"],
                    "avg_ms": round(st["total_ms"] / cnt, 2),
                    "max_ms": round(st["max_ms"], 2),
                }
            return {
                "http": {
                    "requests_total": self._requests_total,
                    "errors_4xx": self._errors_4xx,
                    "errors_5xx": self._errors_5xx,
                    "rate_limit_rejections": self._rate_limit_rejections,
                    "error_rate": round(
                        (self._errors_4xx + self._errors_5xx) / max(1, self._requests_total),
                        4,
                    ),
                    "routes": routes_out,
                },
                "database": db_out,
                "forecasts": fc_out,
                "external_provider_failures": dict(self._external_failures),
            }


runtime_metrics = RuntimeMetricsRegistry()
