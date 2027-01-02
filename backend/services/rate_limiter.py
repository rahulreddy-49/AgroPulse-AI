"""Endpoint-specific sliding-window rate limiting, trusted-proxy client identity, and shared Redis/in-memory stores."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
import hashlib
import hmac
import ipaddress
import math
import os
import secrets
import ssl
import threading
import time
from typing import Protocol
from urllib.parse import unquote, urlparse

from fastapi import HTTPException, Request, Response
from loguru import logger

IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network
IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address

DEFAULT_WINDOW_SECONDS = 60
DEFAULT_CHAT_LIMIT_PER_MIN = 10
DEFAULT_PREDICT_LIMIT_PER_MIN = 30
DEFAULT_ADVICE_LIMIT_PER_MIN = 10
DEFAULT_UPLOAD_LIMIT_PER_MIN = 5
DEFAULT_MARKET_COMPARE_LIMIT_PER_MIN = 60
DEFAULT_ADMIN_MUTATION_LIMIT_PER_MIN = 30
DEFAULT_ADMIN_READ_LIMIT_PER_MIN = 120
DEFAULT_AUTH_LIMIT_PER_MIN = 30
DEFAULT_MAX_CHAT_BODY_BYTES = 16 * 1024
DEFAULT_MAX_PREDICT_BODY_BYTES = 16 * 1024
DEFAULT_MAX_CHAT_MESSAGE_CHARS = 4000
DEFAULT_REDIS_CONNECT_TIMEOUT_SECONDS = 1.5
DEFAULT_REDIS_SOCKET_TIMEOUT_SECONDS = 1.5
DEFAULT_REDIS_MAX_RETRIES = 1
DEFAULT_REDIS_BREAKER_COOLDOWN_SECONDS = 2.0

_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off"}

_REDIS_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local window_ms = tonumber(ARGV[1])
local limit = tonumber(ARGV[2])
local member_prefix = ARGV[3]

local t = redis.call('TIME')
local now_ms = (tonumber(t[1]) * 1000) + math.floor(tonumber(t[2]) / 1000)
local cutoff = now_ms - window_ms

redis.call('ZREMRANGEBYSCORE', key, '-inf', cutoff)
local count = redis.call('ZCARD', key)

if count >= limit then
  local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
  local retry_ms = window_ms
  if #oldest >= 2 then
    retry_ms = math.max(1, (tonumber(oldest[2]) + window_ms) - now_ms)
  end
  return {0, 0, retry_ms, now_ms}
end

local seq_key = key .. ':seq'
local seq = redis.call('INCR', seq_key)
redis.call('PEXPIRE', seq_key, window_ms + 5000)
local member = member_prefix .. ':' .. tostring(now_ms) .. ':' .. tostring(seq)
redis.call('ZADD', key, now_ms, member)
redis.call('PEXPIRE', key, window_ms + 5000)

local remaining = math.max(0, limit - (count + 1))
local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
local reset_ms = window_ms
if #oldest >= 2 then
  reset_ms = math.max(1, (tonumber(oldest[2]) + window_ms) - now_ms)
end
return {1, remaining, reset_ms, now_ms}
""".strip()


class RateLimitStoreUnavailableError(RuntimeError):
    """Raised when a configured shared rate-limit storage backend is unreachable or errors."""


@dataclass(frozen=True)
class EndpointPolicy:
    name: str
    path: str
    limit: int
    window_seconds: int = DEFAULT_WINDOW_SECONDS


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int
    reset_after_seconds: int
    reset_epoch_seconds: int
    window_seconds: int
    store_backend: str

    def to_headers(self) -> dict[str, str]:
        headers = {
            "X-RateLimit-Limit": str(self.limit),
            "X-RateLimit-Remaining": str(self.remaining),
            "X-RateLimit-Reset": str(self.reset_epoch_seconds),
            "RateLimit-Limit": str(self.limit),
            "RateLimit-Remaining": str(self.remaining),
            "RateLimit-Reset": str(self.reset_after_seconds),
            "RateLimit-Policy": f"{self.limit};w={self.window_seconds}",
        }
        if not self.allowed:
            headers["Retry-After"] = str(max(1, self.retry_after_seconds))
        return headers


class RateLimitStore(Protocol):
    backend_name: str
    is_shared: bool

    async def check_and_consume(self, key: str, limit: int, window_seconds: int) -> RateLimitDecision: ...

    def reset(self) -> None: ...

    async def aclose(self) -> None: ...


def _parse_bool(raw: str | None, default: bool) -> bool:
    if raw is None or not raw.strip():
        return default
    val = raw.strip().lower()
    if val in _TRUTHY:
        return True
    if val in _FALSY:
        return False
    return default


def _parse_positive_int(raw: str | None, default: int, *, min_value: int = 1, max_value: int = 100_000_000) -> int:
    if raw is None or not raw.strip():
        return default
    try:
        parsed = int(raw.strip())
    except ValueError:
        return default
    if parsed < min_value:
        return min_value
    if parsed > max_value:
        return max_value
    return parsed


def _parse_ip(raw: str | None) -> IPAddress | None:
    if not raw:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    # Handle bracketed IPv6 or optional port syntax cleanly (e.g. [::1]:1234 or 1.2.3.4:5678)
    if cleaned.startswith("["):
        end_bracket = cleaned.find("]")
        if end_bracket == -1:
            return None
        cleaned = cleaned[1:end_bracket]
    elif cleaned.count(":") == 1 and "." in cleaned:
        host_part, port_part = cleaned.split(":", 1)
        if port_part.isdigit():
            cleaned = host_part
    # Reject zone suffixes or weird whitespace
    if any(ch.isspace() for ch in cleaned):
        return None
    try:
        return ipaddress.ip_address(cleaned)
    except ValueError:
        return None


def _is_ip_in_networks(addr: IPAddress, networks: tuple[IPNetwork, ...]) -> bool:
    return any(addr in net for net in networks)


def parse_trusted_proxy_networks(raw: str | None, *, strict: bool = True) -> tuple[IPNetwork, ...]:
    """
    Parse TRUSTED_PROXY_CIDRS into validated IP networks.
    Rejects malformed syntax and catch-all wildcards (0.0.0.0/0, ::/0, *).
    """
    if raw is None or not raw.strip():
        return ()

    networks: list[IPNetwork] = []
    for token in raw.split(","):
        item = token.strip()
        if not item:
            continue
        if item == "*":
            msg = "Wildcard '*' is disallowed in TRUSTED_PROXY_CIDRS."
            if strict:
                raise ValueError(msg)
            logger.warning(msg)
            return ()
        try:
            net = ipaddress.ip_network(item, strict=False)
        except ValueError as exc:
            msg = f"Invalid CIDR/IP entry in TRUSTED_PROXY_CIDRS: {item!r}"
            if strict:
                raise ValueError(msg) from exc
            logger.warning(msg)
            return ()
        if net.prefixlen == 0:
            msg = "Catch-all 0-prefix network is disallowed in TRUSTED_PROXY_CIDRS."
            if strict:
                raise ValueError(msg)
            logger.warning(msg)
            return ()
        networks.append(net)
    return tuple(networks)


def resolve_client_ip(request: Request, trusted_proxies: tuple[IPNetwork, ...]) -> str:
    """
    Safely resolve the client identifier from ASGI peer and optional trusted proxy headers.
    Forwarding headers (X-Forwarded-For / X-Real-IP) are ignored unless the immediate peer
    matches trusted_proxies. When parsing X-Forwarded-For, traverse right-to-left stripping
    trusted proxy hops and stop at the first untrusted valid IP; malformed hops fall back
    safely to the direct peer address.
    """
    peer_raw = request.client.host if request.client and request.client.host else ""
    peer_ip = _parse_ip(peer_raw)
    direct_identity = str(peer_ip) if peer_ip is not None else (peer_raw.strip() or "unknown")

    if peer_ip is None or not trusted_proxies or not _is_ip_in_networks(peer_ip, trusted_proxies):
        return direct_identity

    # Inspect X-Forwarded-For (may appear multiple times across proxy layers)
    xff_values = request.headers.getlist("x-forwarded-for") if hasattr(request.headers, "getlist") else []
    if not xff_values:
        single_xff = request.headers.get("x-forwarded-for")
        if single_xff:
            xff_values = [single_xff]

    combined_xff = ",".join(v for v in xff_values if v).strip()
    if combined_xff:
        hops = [part.strip() for part in combined_xff.split(",") if part.strip()]
        if not hops:
            return direct_identity
        for hop in reversed(hops):
            hop_ip = _parse_ip(hop)
            if hop_ip is None:
                # Malformed forwarding chain: refuse to trust attacker-injected value
                return direct_identity
            if not _is_ip_in_networks(hop_ip, trusted_proxies):
                return str(hop_ip)
        # Every hop in chain was a trusted proxy; pick the leftmost valid IP
        leftmost_ip = _parse_ip(hops[0])
        return str(leftmost_ip) if leftmost_ip is not None else direct_identity

    x_real_ip = request.headers.get("x-real-ip")
    if x_real_ip:
        real_ip = _parse_ip(x_real_ip)
        if real_ip is not None:
            return str(real_ip)

    return direct_identity


def derive_rate_limit_subject(
    *,
    endpoint_name: str,
    client_ip: str,
    principal_id: str | None = None,
    secret_salt: str | None = None,
) -> str:
    """
    Build a deterministic, non-secret rate-limit storage key without embedding raw API keys
    or raw IP addresses in shared storage keys.
    """
    material = f"{endpoint_name}|{client_ip}|{principal_id or ''}".encode("utf-8")
    salt = (secret_salt or "").strip()
    if salt:
        digest = hmac.new(salt.encode("utf-8"), material, hashlib.sha256).hexdigest()[:32]
    else:
        digest = hashlib.sha256(material).hexdigest()[:32]
    return f"{endpoint_name}:{digest}"


def compute_non_secret_principal_id(raw_credential: str | None, *, secret_salt: str | None = None) -> str | None:
    """Hash a verified credential into an opaque fixed-length principal token (never returns the raw secret)."""
    cleaned = (raw_credential or "").strip()
    if not cleaned:
        return None
    salt = (secret_salt or "agropulse-principal").encode("utf-8")
    return "adm_" + hmac.new(salt, cleaned.encode("utf-8"), hashlib.sha256).hexdigest()[:16]


class InMemorySlidingWindowStore:
    """Thread-safe exact sliding-window store for single-process development & deterministic tests."""

    backend_name = "memory"
    is_shared = False

    def __init__(
        self,
        *,
        clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], float] = time.time,
        max_keys: int = 10_000,
    ) -> None:
        self._clock = clock
        self._wall_clock = wall_clock
        self._max_keys = max(64, int(max_keys))
        self._buckets: dict[str, deque[float]] = {}
        self._bucket_windows: dict[str, int] = {}
        self._lock = threading.Lock()

    def _prune_expired_locked(self, now: float) -> None:
        stale_keys: list[str] = []
        for k, dq in self._buckets.items():
            win = self._bucket_windows.get(k, DEFAULT_WINDOW_SECONDS)
            cutoff = now - win
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if not dq:
                stale_keys.append(k)
        for k in stale_keys:
            self._buckets.pop(k, None)
            self._bucket_windows.pop(k, None)
        # If still over cap after stale eviction, evict oldest buckets safely
        while len(self._buckets) >= self._max_keys:
            oldest_key = next(iter(self._buckets))
            self._buckets.pop(oldest_key, None)
            self._bucket_windows.pop(oldest_key, None)

    async def check_and_consume(self, key: str, limit: int, window_seconds: int) -> RateLimitDecision:
        with self._lock:
            now = float(self._clock())
            now_wall = float(self._wall_clock())
            cutoff = now - window_seconds

            dq = self._buckets.get(key)
            if dq is None:
                if len(self._buckets) >= self._max_keys:
                    self._prune_expired_locked(now)
                dq = deque()
                self._buckets[key] = dq
            self._bucket_windows[key] = window_seconds

            while dq and dq[0] <= cutoff:
                dq.popleft()

            if len(dq) >= limit:
                oldest_ts = dq[0] if dq else now
                retry_after = max(1, int(math.ceil((oldest_ts + window_seconds) - now)))
                return RateLimitDecision(
                    allowed=False,
                    limit=limit,
                    remaining=0,
                    retry_after_seconds=retry_after,
                    reset_after_seconds=retry_after,
                    reset_epoch_seconds=int(math.ceil(now_wall + retry_after)),
                    window_seconds=window_seconds,
                    store_backend=self.backend_name,
                )

            dq.append(now)
            oldest_ts = dq[0]
            reset_after = max(1, int(math.ceil((oldest_ts + window_seconds) - now)))
            remaining = max(0, limit - len(dq))
            return RateLimitDecision(
                allowed=True,
                limit=limit,
                remaining=remaining,
                retry_after_seconds=0,
                reset_after_seconds=reset_after,
                reset_epoch_seconds=int(math.ceil(now_wall + reset_after)),
                window_seconds=window_seconds,
                store_backend=self.backend_name,
            )

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
            self._bucket_windows.clear()

    async def aclose(self) -> None:
        return None


def _encode_resp_command(*parts: str | int) -> bytes:
    chunks = [f"*{len(parts)}\r\n".encode("ascii")]
    for part in parts:
        raw = str(part).encode("utf-8")
        chunks.append(f"${len(raw)}\r\n".encode("ascii"))
        chunks.append(raw)
        chunks.append(b"\r\n")
    return b"".join(chunks)


async def _read_resp_value(reader: asyncio.StreamReader):
    line = await reader.readline()
    if not line:
        raise RateLimitStoreUnavailableError("Redis connection closed unexpectedly.")
    prefix = line[:1]
    payload = line[1:].rstrip(b"\r\n")

    if prefix == b"+":
        return payload.decode("utf-8", errors="replace")
    if prefix == b"-":
        msg = payload.decode("utf-8", errors="replace")
        raise RateLimitStoreUnavailableError(f"Redis error reply: {msg[:120]}")
    if prefix == b":":
        return int(payload)
    if prefix == b"$":
        length = int(payload)
        if length == -1:
            return None
        data = await reader.readexactly(length + 2)
        return data[:-2].decode("utf-8", errors="replace")
    if prefix == b"*":
        count = int(payload)
        if count == -1:
            return None
        return [await _read_resp_value(reader) for _ in range(count)]
    raise RateLimitStoreUnavailableError("Unexpected RESP protocol frame.")


def validate_redis_url(redis_url: str) -> tuple[str, int, str | None, str | None, int, bool]:
    parsed = urlparse((redis_url or "").strip())
    if parsed.scheme not in {"redis", "rediss"}:
        raise ValueError("RATE_LIMIT_REDIS_URL must use redis:// or rediss:// scheme.")
    if not parsed.hostname:
        raise ValueError("RATE_LIMIT_REDIS_URL must specify a hostname.")
    port = parsed.port or 6379
    db = 0
    if parsed.path and parsed.path != "/":
        db_str = parsed.path.lstrip("/")
        if not db_str.isdigit():
            raise ValueError("RATE_LIMIT_REDIS_URL database path must be an integer.")
        db = int(db_str)
    username = unquote(parsed.username) if parsed.username is not None else None
    password = unquote(parsed.password) if parsed.password is not None else None
    return parsed.hostname, port, username, password, db, (parsed.scheme == "rediss")


class RedisSlidingWindowStore:
    """
    Shared atomic Redis sliding-window rate-limit store over RESP2 TCP/TLS.
    Uses an atomic Lua EVAL script so multi-worker / multi-instance counters are strictly atomic.
    """

    backend_name = "redis"
    is_shared = True

    def __init__(
        self,
        redis_url: str,
        *,
        key_prefix: str = "agropulse:rl",
        connect_timeout: float = DEFAULT_REDIS_CONNECT_TIMEOUT_SECONDS,
        socket_timeout: float = DEFAULT_REDIS_SOCKET_TIMEOUT_SECONDS,
        max_retries: int = DEFAULT_REDIS_MAX_RETRIES,
        breaker_cooldown_seconds: float = DEFAULT_REDIS_BREAKER_COOLDOWN_SECONDS,
        wall_clock: Callable[[], float] = time.time,
    ) -> None:
        self._host, self._port, self._username, self._password, self._db, self._use_tls = validate_redis_url(redis_url)
        self._key_prefix = key_prefix.strip(":") or "agropulse:rl"
        self._connect_timeout = max(0.1, float(connect_timeout))
        self._socket_timeout = max(0.1, float(socket_timeout))
        self._max_retries = max(0, min(3, int(max_retries)))
        self._breaker_cooldown_seconds = max(0.0, float(breaker_cooldown_seconds))
        self._wall_clock = wall_clock
        self._instance_nonce = secrets.token_hex(4)
        self._breaker_open_until: float = 0.0

        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._conn_loop: asyncio.AbstractEventLoop | None = None
        self._lock: asyncio.Lock | None = None
        self._lock_loop: asyncio.AbstractEventLoop | None = None

    def _get_lock(self) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        if self._lock is None or self._lock_loop is not loop or self._lock_loop.is_closed():
            self._lock = asyncio.Lock()
            self._lock_loop = loop
        return self._lock

    async def _drop_connection(self) -> None:
        writer = self._writer
        self._reader = None
        self._writer = None
        self._conn_loop = None
        if writer is not None:
            try:
                writer.close()
                await asyncio.wait_for(writer.wait_closed(), timeout=0.5)
            except Exception:
                pass

    async def _send_cmd(self, *parts: str | int):
        assert self._writer is not None and self._reader is not None
        self._writer.write(_encode_resp_command(*parts))
        await asyncio.wait_for(self._writer.drain(), timeout=self._socket_timeout)
        return await asyncio.wait_for(_read_resp_value(self._reader), timeout=self._socket_timeout)

    async def _ensure_connected(self) -> None:
        loop = asyncio.get_running_loop()
        if (
            self._writer is not None
            and not self._writer.is_closing()
            and self._conn_loop is loop
            and not self._conn_loop.is_closed()
        ):
            return

        await self._drop_connection()
        ssl_ctx = ssl.create_default_context() if self._use_tls else None
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self._host, self._port, ssl=ssl_ctx),
                timeout=self._connect_timeout,
            )
            self._reader = reader
            self._writer = writer
            self._conn_loop = loop

            if self._password is not None:
                if self._username:
                    await self._send_cmd("AUTH", self._username, self._password)
                else:
                    await self._send_cmd("AUTH", self._password)
            if self._db != 0:
                await self._send_cmd("SELECT", self._db)
        except Exception as exc:
            await self._drop_connection()
            raise RateLimitStoreUnavailableError(f"Redis connection failed ({type(exc).__name__}).") from exc

    async def ping(self) -> bool:
        """Safe bounded Redis readiness probe; never exposes URLs or credentials."""
        async with self._get_lock():
            try:
                await self._ensure_connected()
                reply = await self._send_cmd("PING")
                self._breaker_open_until = 0.0
                return str(reply).upper() == "PONG"
            except Exception:
                await self._drop_connection()
                return False

    async def check_and_consume(self, key: str, limit: int, window_seconds: int) -> RateLimitDecision:
        full_key = f"{self._key_prefix}:{key}"
        window_ms = max(1000, int(window_seconds) * 1000)

        async with self._get_lock():
            now_wall = self._wall_clock()
            if self._breaker_open_until > now_wall:
                raise RateLimitStoreUnavailableError("Redis circuit breaker open after recent transport failure.")

            attempts = 1 + self._max_retries
            for attempt in range(attempts):
                try:
                    await self._ensure_connected()
                    reply = await self._send_cmd(
                        "EVAL",
                        _REDIS_SLIDING_WINDOW_LUA,
                        1,
                        full_key,
                        window_ms,
                        limit,
                        self._instance_nonce,
                    )
                    if not isinstance(reply, list) or len(reply) < 4:
                        raise RateLimitStoreUnavailableError("Unexpected Redis EVAL return structure.")
                    self._breaker_open_until = 0.0
                    allowed = int(reply[0]) == 1
                    remaining = max(0, int(reply[1]))
                    window_delta_ms = max(1, int(reply[2]))
                    redis_now_ms = int(reply[3])

                    delta_sec = max(1, int(math.ceil(window_delta_ms / 1000.0)))
                    reset_epoch = int(math.ceil((redis_now_ms + window_delta_ms) / 1000.0))
                    return RateLimitDecision(
                        allowed=allowed,
                        limit=limit,
                        remaining=0 if not allowed else remaining,
                        retry_after_seconds=0 if allowed else delta_sec,
                        reset_after_seconds=delta_sec,
                        reset_epoch_seconds=reset_epoch,
                        window_seconds=window_seconds,
                        store_backend=self.backend_name,
                    )
                except RateLimitStoreUnavailableError:
                    await self._drop_connection()
                    if attempt + 1 < attempts:
                        continue
                    self._breaker_open_until = self._wall_clock() + self._breaker_cooldown_seconds
                    raise
                except Exception as exc:
                    await self._drop_connection()
                    if attempt + 1 < attempts:
                        continue
                    self._breaker_open_until = self._wall_clock() + self._breaker_cooldown_seconds
                    raise RateLimitStoreUnavailableError(f"Redis EVAL failed ({type(exc).__name__}).") from exc

        raise RateLimitStoreUnavailableError("Redis rate-limit check exhausted retries.")

    def reset(self) -> None:
        return None

    async def aclose(self) -> None:
        await self._drop_connection()


@dataclass
class RateLimitConfig:
    enabled: bool = True
    window_seconds: int = DEFAULT_WINDOW_SECONDS
    chat_limit: int = DEFAULT_CHAT_LIMIT_PER_MIN
    predict_limit: int = DEFAULT_PREDICT_LIMIT_PER_MIN
    advice_limit: int = DEFAULT_ADVICE_LIMIT_PER_MIN
    upload_limit: int = DEFAULT_UPLOAD_LIMIT_PER_MIN
    market_compare_limit: int = DEFAULT_MARKET_COMPARE_LIMIT_PER_MIN
    admin_mutation_limit: int = DEFAULT_ADMIN_MUTATION_LIMIT_PER_MIN
    admin_read_limit: int = DEFAULT_ADMIN_READ_LIMIT_PER_MIN
    auth_limit: int = DEFAULT_AUTH_LIMIT_PER_MIN
    max_chat_body_bytes: int = DEFAULT_MAX_CHAT_BODY_BYTES
    max_predict_body_bytes: int = DEFAULT_MAX_PREDICT_BODY_BYTES
    max_chat_message_chars: int = DEFAULT_MAX_CHAT_MESSAGE_CHARS
    backend: str = "memory"
    redis_url: str = ""
    redis_connect_timeout_seconds: float = DEFAULT_REDIS_CONNECT_TIMEOUT_SECONDS
    redis_socket_timeout_seconds: float = DEFAULT_REDIS_SOCKET_TIMEOUT_SECONDS
    redis_max_retries: int = DEFAULT_REDIS_MAX_RETRIES
    redis_breaker_cooldown_seconds: float = DEFAULT_REDIS_BREAKER_COOLDOWN_SECONDS
    fail_closed: bool = True
    trusted_proxy_networks: tuple[IPNetwork, ...] = ()
    trusted_proxy_config_valid: bool = True
    trusted_proxy_config_error: str | None = None
    multi_worker_expected: bool = False
    policies: dict[str, EndpointPolicy] = field(init=False)

    def __post_init__(self) -> None:
        self.policies = {
            "chat": EndpointPolicy("chat", "/chat", self.chat_limit, self.window_seconds),
            "predict": EndpointPolicy("predict", "/predict", self.predict_limit, self.window_seconds),
            "advice": EndpointPolicy("advice", "/advice", self.advice_limit, self.window_seconds),
            "upload": EndpointPolicy("upload", "/upload", self.upload_limit, self.window_seconds),
            "market_compare": EndpointPolicy("market_compare", "/markets/compare", self.market_compare_limit, self.window_seconds),
            "admin_mutation": EndpointPolicy("admin_mutation", "/admin/mutations", self.admin_mutation_limit, self.window_seconds),
            "admin_read": EndpointPolicy("admin_read", "/admin/reads", self.admin_read_limit, self.window_seconds),
            "auth": EndpointPolicy("auth", "/auth", self.auth_limit, self.window_seconds),
        }

    @classmethod
    def from_env(cls, *, strict: bool = False) -> RateLimitConfig:
        enabled = _parse_bool(os.getenv("RATE_LIMIT_ENABLED"), True)
        window_seconds = _parse_positive_int(os.getenv("RATE_LIMIT_WINDOW_SECONDS"), DEFAULT_WINDOW_SECONDS, min_value=1, max_value=86_400)
        chat_limit = _parse_positive_int(os.getenv("RATE_LIMIT_CHAT_PER_MINUTE"), DEFAULT_CHAT_LIMIT_PER_MIN)
        predict_limit = _parse_positive_int(os.getenv("RATE_LIMIT_PREDICT_PER_MINUTE"), DEFAULT_PREDICT_LIMIT_PER_MIN)
        advice_limit = _parse_positive_int(os.getenv("RATE_LIMIT_ADVICE_PER_MINUTE"), DEFAULT_ADVICE_LIMIT_PER_MIN)
        upload_limit = _parse_positive_int(os.getenv("RATE_LIMIT_UPLOAD_PER_MINUTE"), DEFAULT_UPLOAD_LIMIT_PER_MIN)
        market_compare_limit = _parse_positive_int(
            os.getenv("RATE_LIMIT_MARKET_COMPARE_PER_MINUTE"),
            DEFAULT_MARKET_COMPARE_LIMIT_PER_MIN,
        )
        admin_mutation_limit = _parse_positive_int(
            os.getenv("RATE_LIMIT_ADMIN_MUTATION_PER_MINUTE"),
            DEFAULT_ADMIN_MUTATION_LIMIT_PER_MIN,
        )
        admin_read_limit = _parse_positive_int(
            os.getenv("RATE_LIMIT_ADMIN_READ_PER_MINUTE"),
            DEFAULT_ADMIN_READ_LIMIT_PER_MIN,
        )
        auth_limit = _parse_positive_int(
            os.getenv("RATE_LIMIT_AUTH_PER_MINUTE"),
            DEFAULT_AUTH_LIMIT_PER_MIN,
        )
        max_chat_body_bytes = _parse_positive_int(os.getenv("MAX_CHAT_BODY_BYTES"), DEFAULT_MAX_CHAT_BODY_BYTES, min_value=512, max_value=1_048_576)
        max_predict_body_bytes = _parse_positive_int(os.getenv("MAX_PREDICT_BODY_BYTES"), DEFAULT_MAX_PREDICT_BODY_BYTES, min_value=512, max_value=1_048_576)
        max_chat_message_chars = _parse_positive_int(os.getenv("MAX_CHAT_MESSAGE_CHARS"), DEFAULT_MAX_CHAT_MESSAGE_CHARS, min_value=64, max_value=32_000)

        workers = _parse_positive_int(
            os.getenv("UVICORN_WORKERS") or os.getenv("WEB_CONCURRENCY"),
            1,
            min_value=1,
            max_value=256,
        )
        multi_worker_flag = _parse_bool(os.getenv("RATE_LIMIT_MULTI_WORKER"), False) or workers > 1

        redis_url = (os.getenv("RATE_LIMIT_REDIS_URL") or os.getenv("REDIS_URL") or "").strip()
        raw_backend = (os.getenv("RATE_LIMIT_BACKEND") or "").strip().lower()
        if raw_backend:
            backend = raw_backend
        elif redis_url:
            backend = "redis"
        else:
            backend = "memory"

        if backend == "redis" and strict and not redis_url:
            raise ValueError("RATE_LIMIT_REDIS_URL is required when RATE_LIMIT_BACKEND=redis.")
        if strict and multi_worker_flag and backend != "redis":
            raise ValueError("Multi-worker deployment requires RATE_LIMIT_BACKEND=redis and RATE_LIMIT_REDIS_URL.")
        if backend not in {"memory", "redis"}:
            raise ValueError(f"Unsupported RATE_LIMIT_BACKEND={backend!r}; expected 'memory' or 'redis'.")
        if backend == "redis" and redis_url:
            validate_redis_url(redis_url)

        fail_closed = _parse_bool(os.getenv("RATE_LIMIT_FAIL_CLOSED"), True)

        raw_proxies = os.getenv("TRUSTED_PROXY_CIDRS", "")
        trusted_valid = True
        trusted_error: str | None = None
        try:
            trusted_networks = parse_trusted_proxy_networks(raw_proxies, strict=True)
        except ValueError as exc:
            if strict:
                raise
            trusted_valid = False
            trusted_error = str(exc)
            trusted_networks = ()
            logger.warning(f"Ignoring invalid TRUSTED_PROXY_CIDRS configuration safely: {exc}")

        redis_connect_timeout = float(os.getenv("RATE_LIMIT_REDIS_CONNECT_TIMEOUT_SECONDS") or DEFAULT_REDIS_CONNECT_TIMEOUT_SECONDS)
        redis_socket_timeout = float(os.getenv("RATE_LIMIT_REDIS_SOCKET_TIMEOUT_SECONDS") or DEFAULT_REDIS_SOCKET_TIMEOUT_SECONDS)
        redis_max_retries = _parse_positive_int(
            os.getenv("RATE_LIMIT_REDIS_MAX_RETRIES"),
            DEFAULT_REDIS_MAX_RETRIES,
            min_value=0,
            max_value=3,
        )
        redis_breaker_cooldown = float(os.getenv("RATE_LIMIT_REDIS_BREAKER_SECONDS") or DEFAULT_REDIS_BREAKER_COOLDOWN_SECONDS)

        return cls(
            enabled=enabled,
            window_seconds=window_seconds,
            chat_limit=chat_limit,
            predict_limit=predict_limit,
            advice_limit=advice_limit,
            upload_limit=upload_limit,
            market_compare_limit=market_compare_limit,
            admin_mutation_limit=admin_mutation_limit,
            admin_read_limit=admin_read_limit,
            auth_limit=auth_limit,
            max_chat_body_bytes=max_chat_body_bytes,
            max_predict_body_bytes=max_predict_body_bytes,
            max_chat_message_chars=max_chat_message_chars,
            backend=backend,
            redis_url=redis_url,
            redis_connect_timeout_seconds=max(0.1, redis_connect_timeout),
            redis_socket_timeout_seconds=max(0.1, redis_socket_timeout),
            redis_max_retries=redis_max_retries,
            redis_breaker_cooldown_seconds=max(0.0, redis_breaker_cooldown),
            fail_closed=fail_closed,
            trusted_proxy_networks=trusted_networks,
            trusted_proxy_config_valid=trusted_valid,
            trusted_proxy_config_error=trusted_error,
            multi_worker_expected=multi_worker_flag,
        )


class _UnconfiguredSharedStore:
    """Fail-closed placeholder store used when redis is required/selected without a valid URL."""

    backend_name = "redis_unconfigured"
    is_shared = True

    def __init__(self, reason: str) -> None:
        self._reason = reason

    async def check_and_consume(self, key: str, limit: int, window_seconds: int) -> RateLimitDecision:
        raise RateLimitStoreUnavailableError(self._reason)

    def reset(self) -> None:
        return None

    async def aclose(self) -> None:
        return None


class RateLimiter:
    """Coordinator enforcing endpoint rate policies, safe fallback, and safe error responses."""

    def __init__(self, config: RateLimitConfig, store: RateLimitStore | None = None) -> None:
        self.config = config
        self._fallback_store = InMemorySlidingWindowStore()
        self._fallback_active: bool = False
        self._fallback_count: int = 0
        if store is not None:
            self.store: RateLimitStore = store
        elif config.backend == "redis":
            if not config.redis_url:
                self.store = _UnconfiguredSharedStore("RATE_LIMIT_REDIS_URL is missing for redis store.")
            else:
                try:
                    self.store = RedisSlidingWindowStore(
                        config.redis_url,
                        connect_timeout=config.redis_connect_timeout_seconds,
                        socket_timeout=config.redis_socket_timeout_seconds,
                        max_retries=config.redis_max_retries,
                        breaker_cooldown_seconds=config.redis_breaker_cooldown_seconds,
                    )
                except ValueError as exc:
                    self.store = _UnconfiguredSharedStore(f"Invalid RATE_LIMIT_REDIS_URL: {exc}")
        else:
            self.store = InMemorySlidingWindowStore()

    @classmethod
    def from_env(cls, *, strict: bool = False, store: RateLimitStore | None = None) -> RateLimiter:
        cfg = RateLimitConfig.from_env(strict=strict)
        return cls(cfg, store=store)

    def get_client_ip(self, request: Request) -> str:
        return resolve_client_ip(request, self.config.trusted_proxy_networks)

    def get_runtime_status(self) -> dict[str, object]:
        """Return safe non-secret rate-limiter topology & fallback status."""
        effective_shared = bool(self.store.is_shared and not self._fallback_active)
        effective_backend = "memory_fallback" if self._fallback_active else self.store.backend_name
        return {
            "backend": effective_backend,
            "configured_backend": self.config.backend,
            "shared": effective_shared,
            "scope": "shared" if effective_shared else "process-local",
            "fallback_active": bool(self._fallback_active),
            "fallback_count": int(self._fallback_count),
            "fail_closed": bool(self.config.fail_closed),
            "multi_worker_expected": bool(self.config.multi_worker_expected),
            "trusted_proxies_count": len(self.config.trusted_proxy_networks),
            "auth_limit_per_minute": int(self.config.auth_limit),
        }

    async def check_request(
        self,
        request: Request,
        endpoint_name: str,
        *,
        response: Response | None = None,
        principal_id: str | None = None,
    ) -> RateLimitDecision | None:
        if not self.config.enabled:
            return None

        policy = self.config.policies.get(endpoint_name)
        if policy is None:
            return None

        client_ip = self.get_client_ip(request)
        key = derive_rate_limit_subject(
            endpoint_name=policy.name,
            client_ip=client_ip,
            principal_id=principal_id,
            secret_salt=os.getenv("SECRET_KEY", "").strip(),
        )

        degraded_fallback = False
        try:
            decision = await self.store.check_and_consume(key, policy.limit, policy.window_seconds)
            self._fallback_active = False
        except (RateLimitStoreUnavailableError, Exception) as exc:
            logger.error(f"Shared rate-limit store unavailable for {policy.path}: {type(exc).__name__}")
            if self.config.fail_closed:
                raise HTTPException(
                    status_code=503,
                    detail="Rate-limit verification temporarily unavailable. Please retry shortly.",
                    headers={"Retry-After": "5"},
                )
            # Explicit degraded fallback mode: continue enforcing per-worker limits via memory store
            # rather than disabling rate limiting completely, and disclose degradation honestly.
            self._fallback_active = True
            self._fallback_count += 1
            degraded_fallback = True
            decision = await self._fallback_store.check_and_consume(key, policy.limit, policy.window_seconds)

        headers = decision.to_headers()
        if degraded_fallback:
            headers["X-RateLimit-Mode"] = "degraded-memory-fallback"
        if response is not None:
            for h_key, h_val in headers.items():
                response.headers[h_key] = h_val

        if not decision.allowed:
            logger.warning(
                f"Rate limit exceeded on {policy.path} (store={decision.store_backend}, fallback={degraded_fallback})."
            )
            raise HTTPException(
                status_code=429,
                detail=f"Rate limit exceeded for {policy.path}. Please retry after {decision.retry_after_seconds} seconds.",
                headers=headers,
            )

        return decision

    async def ping_store(self) -> bool:
        """Verify shared rate-limit backend readiness safely."""
        if hasattr(self.store, "ping"):
            ok = bool(await self.store.ping())
            if ok:
                self._fallback_active = False
            return ok
        return self.config.backend == "memory"

    def reset(self) -> None:
        self._fallback_active = False
        self._fallback_count = 0
        self._fallback_store.reset()
        self.store.reset()

    async def aclose(self) -> None:
        await self._fallback_store.aclose()
        await self.store.aclose()


def extract_admin_credential(request: Request) -> str | None:
    provided_key = (request.headers.get("X-Admin-API-Key") or "").strip()
    if provided_key:
        return provided_key
    auth_header = (request.headers.get("Authorization") or "").strip()
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    return None


def make_rate_limit_dependency(endpoint_name: str, *, include_admin_principal: bool = False):
    async def _rate_limit_guard(request: Request, response: Response) -> None:
        limiter: RateLimiter | None = getattr(request.app.state, "rate_limiter", None)
        if limiter is None:
            return
        principal_id = None
        if include_admin_principal:
            raw_cred = extract_admin_credential(request)
            principal_id = compute_non_secret_principal_id(
                raw_cred,
                secret_salt=os.getenv("SECRET_KEY", "").strip(),
            )
        await limiter.check_request(
            request,
            endpoint_name,
            response=response,
            principal_id=principal_id,
        )

    return _rate_limit_guard


async def enforce_json_body_limit(request: Request, max_bytes: int) -> None:
    """Reject oversized JSON request bodies before decoding or validation."""
    content_length = (request.headers.get("content-length") or "").strip()
    if content_length.isdigit() and int(content_length) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Request payload exceeds maximum allowed size of {max_bytes} bytes.",
        )
    raw_bytes = await request.body()
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Request payload exceeds maximum allowed size of {max_bytes} bytes.",
        )


def make_predict_body_guard():
    async def _predict_body_guard(request: Request) -> None:
        limiter: RateLimiter | None = getattr(request.app.state, "rate_limiter", None)
        max_bytes = limiter.config.max_predict_body_bytes if limiter is not None else DEFAULT_MAX_PREDICT_BODY_BYTES
        await enforce_json_body_limit(request, max_bytes)

    return _predict_body_guard


async def read_bounded_json_body(request: Request, max_bytes: int) -> object:
    """Safely enforce an explicit byte cap before decoding JSON payloads."""
    await enforce_json_body_limit(request, max_bytes)
    raw_bytes = await request.body()

    import json
    try:
        return json.loads(raw_bytes.decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")
