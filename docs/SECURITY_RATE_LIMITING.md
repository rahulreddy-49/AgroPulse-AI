# AgroPulse-AI Rate-Limiting & Request-Abuse Protection Policy (Milestone 6.3)

## 1. Endpoint-Specific Rate Limits

| Endpoint | Env Override Variable | Default Limit | Window | Auth / Key Scope |
|---|---|---|---|---|
| `POST /chat` | `RATE_LIMIT_CHAT_PER_MINUTE` | 10 requests / minute | `RATE_LIMIT_WINDOW_SECONDS` (60s) | Resolved client IP (hashed) |
| `POST /predict` | `RATE_LIMIT_PREDICT_PER_MINUTE` | 30 requests / minute | `RATE_LIMIT_WINDOW_SECONDS` (60s) | Resolved client IP (hashed) |
| `GET /advice` | `RATE_LIMIT_ADVICE_PER_MINUTE` | 10 requests / minute | `RATE_LIMIT_WINDOW_SECONDS` (60s) | Resolved client IP (hashed) |
| `POST /upload` | `RATE_LIMIT_UPLOAD_PER_MINUTE` | 5 requests / minute | `RATE_LIMIT_WINDOW_SECONDS` (60s) | Authenticated client IP + hashed admin principal |

Health, readiness, metadata, market read, geo read, and statistical forecast read endpoints (`/health`, `/health/ready`, `/model-info`, `/market/*`, `/geo/*`, `/forecast/*`) are not rate-limited by these guards so monitoring probes and map exploration remain responsive.

## 2. Algorithm & HTTP Headers

- **Algorithm**: Exact sliding-window counter (`ZREMRANGEBYSCORE` + `ZCARD` + `ZADD` inside an atomic Lua `EVAL` script for Redis, or lock-guarded timestamp `deque` for single-process `memory`).
- **Headers returned on allowed and rejected requests**:
  - `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`
  - `RateLimit-Limit`, `RateLimit-Remaining`, `RateLimit-Reset`, `RateLimit-Policy`
  - `Retry-After` (seconds `>= 1`) on `HTTP 429` (and `5` on `HTTP 503` store outage).
- **429 Response Body**: Structured FastAPI JSON (`detail`, no raw API keys, raw user IPs, or Redis host/password leakage).

## 3. Shared Storage vs Single-Worker Production

- **Local development (`ENV=development`)**: Defaults to `RATE_LIMIT_BACKEND=memory` (no Redis required).
- **Single-worker VM (`--workers 1`)**: Uses `InMemorySlidingWindowStore` when `RATE_LIMIT_BACKEND=memory`. Process-local memory does **not** enforce global limits across multiple worker processes.
- **Multi-worker / multi-instance production (`UVICORN_WORKERS > 1`, `WEB_CONCURRENCY > 1`, `RATE_LIMIT_MULTI_WORKER=true`, or `RATE_LIMIT_BACKEND=redis`)**:
  - Strictly requires `RATE_LIMIT_BACKEND=redis` and valid `RATE_LIMIT_REDIS_URL` (`redis://...` or `rediss://...`).
  - Startup config validation fails closed if Redis configuration is missing or malformed.
  - **No silent downgrade** from Redis to per-process memory: if Redis is unreachable or errors, protected endpoints fail closed with `HTTP 503` (`Retry-After: 5`) when `RATE_LIMIT_FAIL_CLOSED=true` (default).

## 4. Trusted Proxy & Spoofing Resistance

- Arbitrary `X-Forwarded-For` and `X-Real-IP` headers are **ignored** unless `TRUSTED_PROXY_CIDRS` explicitly includes the immediate ASGI TCP peer (`127.0.0.1/32,::1/128` for local Nginx).
- Run Uvicorn with `--no-proxy-headers` (and `proxy_headers=False` in `backend/main.py`) so Uvicorn does not rewrite `scope["client"]` ahead of FastAPI's validated `TRUSTED_PROXY_CIDRS` parser.
- When the immediate peer is trusted, `X-Forwarded-For` is traversed right-to-left skipping trusted proxy hops and selecting the first untrusted valid IP; malformed hops or invalid proxy CIDRs fall back safely (never allowing spoofed unlimited buckets).
- Wildcard `*` and zero-prefix catch-all CIDRs (`0.0.0.0/0`, `::/0`) are rejected.

## 5. Additional Abuse Protections

- `/chat`: Pre-decode body limit (`MAX_CHAT_BODY_BYTES`, default `16384` -> `HTTP 413`), message character cap (`MAX_CHAT_MESSAGE_CHARS`, default `4000` -> `HTTP 400`), and context string cap (`120` chars -> `HTTP 400`) enforced before LLM orchestration.
- `/predict`: Pre-decode body cap (`MAX_PREDICT_BODY_BYTES`, default `16384` -> `HTTP 413`) + strict `PredictionInput` field bounds (`crop_name`, `rainfall`, `temperature`, `demand`, `region_id`).
- `/advice`: Query string length caps (`location <= 100`, `crop <= 80`, `trend <= 40`).
- `/upload`: `require_admin_api_key` (`hmac.compare_digest`) + `rate_limit_upload` execute before file streaming, temp-file allocation, or retraining; 5 MB `MAX_UPLOAD_BYTES`, CSV/MIME/null-byte checks remain intact.
