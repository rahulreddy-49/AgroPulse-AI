import asyncio
import hashlib
import hmac
import ipaddress
import json
import math
import os
from pathlib import Path
import random
import sqlite3
import sys
import tempfile
import time
from typing import Any, Dict, Literal, Optional
from urllib.parse import urlsplit
import uuid
from contextlib import asynccontextmanager
from fastapi import Body, Depends, FastAPI, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from loguru import logger
import numpy as np
from pydantic import ValidationError

from schemas.auth import (
    AdminCreateUserRequest,
    AdminUpdateRoleRequest,
    AdminUpdateStatusRequest,
    AuthTokenResponse,
    ChangePasswordRequest,
    LoginRequest,
    PasswordResetRequest,
    PublicUserResponse,
    RegisterRequest,
    WorkspacePreferencesResponse,
    WorkspacePreferencesUpdateRequest,
)
from schemas.prediction import (
    DataClassification,
    FarmingAdvice,
    HistoricalPrice,
    MarketData,
    MarketPriceResponse,
    ModelInfoResponse,
    PredictionInput,
    PredictionOutput,
    SYNTHETIC_MARKET_DISCLAIMER,
    UploadResponse,
    WeatherData,
    WeatherHistoryResponse,
)
from schemas.statistical_forecast import (
    StatisticalCoverageResponse,
    StatisticalMultiHorizonResponse,
    StatisticalSeriesListResponse,
)
from schemas.market_comparison import (
    ComparableCommodityListResponse,
    CrossMandiComparisonResponse,
    MarketTrendsResponse,
)
from schemas.grounded_assistant import GroundedChatRequest, GroundedChatResponse
from services.admin_governance_service import AdminGovernanceService
from services.ai_service import router as ai_router
from services.assistant_context_service import AssistantContextAssembler
from services.grounded_assistant_service import GroundedAssistantOrchestrator
from services.app_db import AppDatabase
from services.db_reliability_service import DatabaseReliabilityService
from services.auth_service import (
    AuthService,
    REFRESH_TOKEN_TTL_SECONDS,
    is_argon2_available,
)
from services.crop_discovery_service import CropDiscoveryService
from services.cross_mandi_service import CrossMandiIntelligenceService
from services.economics_units import UnitConversionError
from services.farm_economics_service import (
    FarmEconomicsScenarioInput,
    FarmEconomicsScenarioStore,
    calculate_farm_economics,
    compare_farm_scenarios,
    evaluate_cross_mandi_illustrative_scenarios,
)
from services.forecast_cache import parse_forecast_cache_settings
from services.observability import runtime_metrics
from services.rbac import Permission, Role, has_permission
from services.crop_registry import crop_registry
from services.external_data_repository import ExternalDataRepository
from services.gemini_service import _local_agronomic_synthesis, gemini_service
from services.geo_and_crop_store import GeoAndCropStore
from services.global_geo_registry import GlobalGeographyRegistry
from services.groq_service import build_local_strategy, groq_service
from services.mandi_registry import mandi_registry
from services.market_ingest_service import (
    DATA_GOV_RESOURCE_DAILY,
    DATA_GOV_RESOURCE_HISTORICAL,
    MarketIngestService,
)
from services.market_price_service import MarketPriceService
from services.ml_service import TRAINING_SOURCE_SYNTHETIC, crop_model, get_crop_baseline
from services.rate_limiter import (
    DEFAULT_MAX_CHAT_BODY_BYTES,
    DEFAULT_MAX_CHAT_MESSAGE_CHARS,
    RateLimiter,
    RateLimitStore,
    make_predict_body_guard,
    make_rate_limit_dependency,
    parse_trusted_proxy_networks,
    read_bounded_json_body,
    validate_redis_url,
)
from services.statistical_forecast_service import SUPPORTED_HORIZONS, StatisticalForecastService
from services.universal_crop_coverage import UniversalCropCoverageService
from services.weather_service import fetch_weather_data, get_farming_advice
from services.workspace_service import (
    DashboardLayoutUpdateRequest,
    DuplicateWorkspaceItemError,
    RecentActivityCreateRequest,
    ReorderIdsRequest,
    SavedCropCreateRequest,
    SavedCropUpdateRequest,
    SavedMarketCreateRequest,
    SavedMarketUpdateRequest,
    WorkspacePersonalizationService,
)
from services.marketplace_prep_service import (
    BuyerOfferCreateRequest,
    DispatchNoteCreateRequest,
    DispatchNoteUpdateRequest,
    LogisticsPlanCreateRequest,
    MarketplacePrepService,
    ProduceLotCreateRequest,
    ProduceLotUpdateRequest,
    WarehousePlanCreateRequest,
)
from services.geospatial_intel_service import (
    EnrichmentActionRequest,
    EnrichmentDryRunRequest,
    MAX_CSV_BYTES as GEO_MAX_CSV_BYTES,
    GeospatialIntelligenceService,
)
from services.market_acquisition_service import (
    BHUVAN_GPKG_URL,
    MarketAcquisitionService,
    PilotRunRequest,
    ReviewAssignmentRequest,
    ReviewConflictError,
    ReviewResolutionRequest,
    ReviewRollbackRequest,
)

market_price_service = MarketPriceService()
market_ingest_service = MarketIngestService(repository=market_price_service.repository)
statistical_forecast_service = StatisticalForecastService(db_path=market_price_service.repository.db_path)
geo_and_crop_store = GeoAndCropStore(db_path=market_price_service.repository.db_path)
universal_crop_coverage_service = UniversalCropCoverageService(repository=market_price_service.repository)
global_geo_registry = GlobalGeographyRegistry(repository=market_price_service.repository, store=geo_and_crop_store)
crop_discovery_service = CropDiscoveryService(store=geo_and_crop_store, repository=market_price_service.repository)
external_data_repository = ExternalDataRepository(db_path=market_price_service.repository.db_path)
cross_mandi_service = CrossMandiIntelligenceService(db_path=market_price_service.repository.db_path)
app_database = AppDatabase()
auth_service = AuthService(app_db=app_database)
assistant_context_assembler = AssistantContextAssembler(
    market_price_service=market_price_service,
    statistical_forecast_service=statistical_forecast_service,
    external_data_repository=external_data_repository,
    crop_registry=crop_registry,
    mandi_registry=mandi_registry,
    weather_fetcher=fetch_weather_data,
)
grounded_assistant_service = GroundedAssistantOrchestrator(
    context_assembler=assistant_context_assembler,
    groq_service=groq_service,
    gemini_service=gemini_service,
)
admin_governance_service = AdminGovernanceService(
    app_db_provider=lambda: auth_service.db,
    market_db_path_provider=lambda: market_price_service.repository.db_path,
    crop_model_provider=lambda: crop_model,
    statistical_forecast_provider=lambda: statistical_forecast_service,
    groq_service_provider=lambda: groq_service,
    gemini_service_provider=lambda: gemini_service,
)
db_reliability_service = DatabaseReliabilityService(
    app_db_provider=lambda: auth_service.db,
    market_db_path_provider=lambda: statistical_forecast_service.db_path,
)

DEFAULT_MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
UPLOAD_CHUNK_BYTES = 64 * 1024  # 64 KB
DEFAULT_DEV_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]
ALLOWED_CSV_CONTENT_TYPES = {
    "",
    "text/csv",
    "application/csv",
    "application/vnd.ms-excel",
    "text/plain",
    "application/octet-stream",
}


def get_allowed_origins() -> list[str]:
    """
    Parse explicit CORS origins from ALLOWED_ORIGINS.
    Never returns wildcard '*'. In production, missing/empty ALLOWED_ORIGINS fails closed ([]).
    """
    env_mode = os.getenv("ENV", "development").strip().lower()
    raw = os.getenv("ALLOWED_ORIGINS", "").strip()

    parsed: list[str] = []
    if raw:
        if raw.startswith("["):
            try:
                loaded = json.loads(raw)
                if isinstance(loaded, list):
                    parsed = [str(item).strip().rstrip("/") for item in loaded if str(item).strip()]
            except json.JSONDecodeError:
                logger.warning("Invalid JSON in ALLOWED_ORIGINS; ignoring value.")
        else:
            parsed = [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]

    filtered = [origin for origin in parsed if origin != "*" and origin.startswith(("http://", "https://"))]
    if any(origin == "*" for origin in parsed):
        logger.warning("Wildcard '*' origin is disallowed in ALLOWED_ORIGINS and has been stripped.")

    if filtered:
        return filtered

    if env_mode in {"production", "prod", "staging"}:
        logger.warning(
            f"ENV={env_mode} with no valid ALLOWED_ORIGINS configured; cross-origin requests are blocked."
        )
        return []

    return list(DEFAULT_DEV_ORIGINS)


def get_max_upload_bytes() -> int:
    raw = os.getenv("MAX_UPLOAD_BYTES", "").strip()
    if raw.isdigit() and int(raw) > 0:
        return int(raw)
    return DEFAULT_MAX_UPLOAD_BYTES


PLACEHOLDER_ADMIN_KEYS = {"change_this_to_a_strong_admin_api_key", "changeme", "default"}
PLACEHOLDER_SECRET_KEYS = {"change_this_to_a_random_secret_key", "changeme", "default"}


ALLOWED_LOG_LEVELS = {"TRACE", "DEBUG", "INFO", "SUCCESS", "WARNING", "ERROR", "CRITICAL"}


def configure_logging() -> str:
    """Configure loguru level when LOG_LEVEL is explicitly set without exposing secrets."""
    raw_level = os.getenv("LOG_LEVEL", "").strip().upper()
    if raw_level in ALLOWED_LOG_LEVELS:
        logger.remove()
        logger.add(sys.stderr, level=raw_level)
        return raw_level
    return "INFO"


def is_production_env() -> bool:
    return os.getenv("ENV", "development").strip().lower() in {"production", "prod"}


def is_strict_env() -> bool:
    return os.getenv("ENV", "development").strip().lower() in {"production", "prod", "staging"}


def probe_market_database(db_path: Optional[Path] = None) -> dict:
    """Verify read-only availability of the configured market SQLite database without mutations."""
    target = Path(db_path) if db_path is not None else Path(statistical_forecast_service.db_path)
    t0 = time.perf_counter()
    try:
        resolved = target.resolve()
        if not resolved.exists() or not resolved.is_file():
            runtime_metrics.record_db_op("market_db", (time.perf_counter() - t0) * 1000.0, ok=False)
            return {"database_ready": False, "database_error": "Database file unavailable."}
        if resolved.stat().st_size == 0:
            runtime_metrics.record_db_op("market_db", (time.perf_counter() - t0) * 1000.0, ok=False)
            return {"database_ready": False, "database_error": "Database file is empty."}
        conn = sqlite3.connect(f"file:{resolved.as_posix()}?mode=ro", uri=True, timeout=2.0)
        try:
            conn.execute("PRAGMA query_only = ON;")
            jm_row = conn.execute("PRAGMA journal_mode;").fetchone()
            conn.execute("SELECT 1 FROM market_observations LIMIT 1;").fetchone()
            journal_mode = str(jm_row[0]).lower() if jm_row else "unknown"
        finally:
            conn.close()
        runtime_metrics.record_db_op("market_db", (time.perf_counter() - t0) * 1000.0, ok=True)
        return {"database_ready": True, "database_error": None, "journal_mode": journal_mode}
    except Exception as exc:
        runtime_metrics.record_db_op("market_db", (time.perf_counter() - t0) * 1000.0, ok=False)
        return {"database_ready": False, "database_error": type(exc).__name__}


def probe_app_database() -> dict:
    """Verify lightweight application SQLite liveness without expensive integrity scans."""
    t0 = time.perf_counter()
    try:
        st = auth_service.db.get_lightweight_status()
        ok = bool(st.get("ready"))
        runtime_metrics.record_db_op("app_db", (time.perf_counter() - t0) * 1000.0, ok=ok)
        return {
            "ready": ok,
            "journal_mode": st.get("journal_mode", "unknown"),
            "schema_version": st.get("schema_version", 0),
            "wal_size_bytes": st.get("wal_size_bytes", 0),
        }
    except Exception as exc:
        runtime_metrics.record_db_op("app_db", (time.perf_counter() - t0) * 1000.0, ok=False)
        return {"ready": False, "error": type(exc).__name__}


def get_production_config_status() -> dict:
    """Validate required staging/production environment variables without revealing secret values."""
    raw_env = os.getenv("ENV", "development").strip().lower()
    strict_mode = raw_env in {"production", "prod", "staging"}
    normalized_env = "staging" if raw_env == "staging" else ("production" if raw_env in {"production", "prod"} else "development")
    missing_or_invalid: list[str] = []
    if strict_mode:
        if strict_mode and os.getenv("DEBUG", "").strip().lower() in {"1", "true", "yes", "on"}:
            missing_or_invalid.append("DEBUG")
        if not get_allowed_origins():
            missing_or_invalid.append("ALLOWED_ORIGINS")
        admin_key = os.getenv("ADMIN_API_KEY", "").strip()
        if not admin_key or admin_key.lower() in PLACEHOLDER_ADMIN_KEYS or len(admin_key) < 16:
            missing_or_invalid.append("ADMIN_API_KEY")
        secret_key = os.getenv("SECRET_KEY", "").strip()
        if not secret_key or secret_key.lower() in PLACEHOLDER_SECRET_KEYS or len(secret_key) < 16:
            missing_or_invalid.append("SECRET_KEY")
        if not is_argon2_available():
            missing_or_invalid.append("ARGON2_CFFI")
        configured_db = (os.getenv("MARKET_DB_PATH") or os.getenv("AGROPULSE_DB_PATH") or "").strip()
        if configured_db:
            db_probe = probe_market_database(Path(configured_db))
            if not db_probe["database_ready"]:
                missing_or_invalid.append("MARKET_DB_PATH")
        configured_app_db = (os.getenv("APP_DB_PATH") or os.getenv("AGROPULSE_APP_DB_PATH") or "").strip()
        if configured_app_db and not Path(configured_app_db).parent.exists():
            missing_or_invalid.append("APP_DB_PATH")
        configured_model_dir = os.getenv("MODEL_STORAGE_PATH", "").strip()
        if configured_model_dir and not Path(configured_model_dir).exists():
            missing_or_invalid.append("MODEL_STORAGE_PATH")
        try:
            parse_forecast_cache_settings()
        except ValueError:
            missing_or_invalid.append("FORECAST_CACHE")
        raw_proxies = os.getenv("TRUSTED_PROXY_CIDRS", "")
        if raw_proxies.strip():
            try:
                parse_trusted_proxy_networks(raw_proxies, strict=True)
            except ValueError:
                missing_or_invalid.append("TRUSTED_PROXY_CIDRS")

        raw_rl_backend = (os.getenv("RATE_LIMIT_BACKEND") or "").strip().lower()
        redis_url = (os.getenv("RATE_LIMIT_REDIS_URL") or os.getenv("REDIS_URL") or "").strip()
        workers_raw = (os.getenv("UVICORN_WORKERS") or os.getenv("WEB_CONCURRENCY") or "1").strip()
        workers_count = int(workers_raw) if workers_raw.isdigit() else 1
        multi_worker = (os.getenv("RATE_LIMIT_MULTI_WORKER") or "").strip().lower() in {"1", "true", "yes", "on"} or workers_count > 1

        if raw_rl_backend and raw_rl_backend not in {"memory", "redis"}:
            missing_or_invalid.append("RATE_LIMIT_BACKEND")
        elif (raw_rl_backend == "redis" or multi_worker) and not redis_url:
            missing_or_invalid.append("RATE_LIMIT_REDIS_URL")
        elif redis_url and (raw_rl_backend in {"", "redis"} or multi_worker):
            try:
                validate_redis_url(redis_url)
            except ValueError:
                missing_or_invalid.append("RATE_LIMIT_REDIS_URL")
    return {
        "env": normalized_env,
        "valid": len(missing_or_invalid) == 0,
        "missing_or_invalid_vars": missing_or_invalid,
        "api_docs_enabled": (not strict_mode) or (os.getenv("ENABLE_API_DOCS", "false").strip().lower() == "true"),
    }


def validate_production_config(strict: bool = False) -> dict:
    """Return config validation status; raise RuntimeError on strict invalid production config."""
    status = get_production_config_status()
    if not status["valid"]:
        msg = (
            "Production startup blocked: missing or unsafe configuration for variables: "
            + ", ".join(status["missing_or_invalid_vars"])
        )
        logger.error(msg)
        if strict:
            raise RuntimeError(msg)
    return status


REFRESH_COOKIE_NAME = "agropulse_refresh"
CSRF_COOKIE_NAME = "agropulse_csrf"


def _set_auth_cookies(response: Response, *, refresh_token: str, csrf_token: str) -> None:
    secure_cookie = is_strict_env()
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=secure_cookie,
        samesite="lax",
        max_age=REFRESH_TOKEN_TTL_SECONDS,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=secure_cookie,
        samesite="lax",
        max_age=REFRESH_TOKEN_TTL_SECONDS,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    secure_cookie = is_strict_env()
    response.delete_cookie(key=REFRESH_COOKIE_NAME, path="/", samesite="lax", secure=secure_cookie)
    response.delete_cookie(key=CSRF_COOKIE_NAME, path="/", samesite="lax", secure=secure_cookie)


def _validate_cookie_request_origin(request: Request) -> None:
    """
    Validate Origin (or fallback Referer) on cookie-authenticated and browser admin requests.
    - Present Origin/Referer must strictly match configured ALLOWED_ORIGINS or direct Host.
    - Rejects 'null', wildcard '*', and untrusted origins with HTTP 403 before touching session state.
    - Never trusts X-Forwarded-Host; honors X-Forwarded-Proto only when direct peer is a configured trusted proxy.
    """
    trusted = {origin.lower().rstrip("/") for origin in get_allowed_origins()}
    host = (request.headers.get("host") or "").strip().lower()
    scheme = (request.url.scheme or "http").strip().lower()
    limiter: RateLimiter | None = getattr(request.app.state, "rate_limiter", None)
    if limiter is not None and limiter.config.trusted_proxy_networks:
        peer_host = request.client.host if request.client else ""
        try:
            peer_ip = ipaddress.ip_address(peer_host) if peer_host else None
        except ValueError:
            peer_ip = None
        if peer_ip is not None and any(peer_ip in net for net in limiter.config.trusted_proxy_networks):
            fwd_proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
            if fwd_proto in {"http", "https"}:
                scheme = fwd_proto
    same_origin = f"{scheme}://{host}" if host else ""
    if same_origin:
        trusted.add(same_origin)

    origin_hdr = (request.headers.get("Origin") or "").strip()
    if origin_hdr:
        norm = origin_hdr.rstrip("/").lower()
        if norm == "null" or norm == "*" or norm not in trusted:
            raise HTTPException(status_code=403, detail="Untrusted request origin.")
        return

    referer_hdr = (request.headers.get("Referer") or "").strip()
    if referer_hdr:
        parts = urlsplit(referer_hdr)
        ref_origin = f"{parts.scheme.lower()}://{parts.netloc.lower()}" if parts.scheme and parts.netloc else ""
        if not ref_origin or ref_origin not in trusted:
            raise HTTPException(status_code=403, detail="Untrusted request referer.")
        return

    if is_strict_env():
        raise HTTPException(
            status_code=403,
            detail="Origin or Referer header is required for cookie-authenticated requests.",
        )


def _extract_bearer_token(request: Request) -> str:
    auth_header = (request.headers.get("Authorization") or "").strip()
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    return ""


def _verify_admin_api_key_or_raise(request: Request, candidate_key: str, *, auth_source: str) -> dict:
    """Validate configured ADMIN_API_KEY and record safe PERMISSION_DENIED audit on mismatch."""
    configured_key = os.getenv("ADMIN_API_KEY", "").strip()
    key_is_valid_cfg = bool(configured_key and configured_key.lower() not in PLACEHOLDER_ADMIN_KEYS)
    if not key_is_valid_cfg:
        logger.warning("Blocked privileged request because ADMIN_API_KEY is missing or placeholder.")
        raise HTTPException(
            status_code=503,
            detail="Model retraining is disabled until ADMIN_API_KEY is configured on the server.",
        )
    if not hmac.compare_digest(candidate_key, configured_key):
        logger.warning("Rejected privileged request with invalid admin API key.")
        corr_id = getattr(request.state, "correlation_id", "")
        auth_service.record_audit_event(
            actor_user_id=None,
            actor_role="ANONYMOUS",
            action="PERMISSION_DENIED",
            resource_type="endpoint",
            resource_id=request.url.path,
            outcome="DENIED",
            metadata={"reason": "invalid_admin_api_key", "auth_source": auth_source},
            correlation_id=corr_id,
        )
        raise HTTPException(status_code=403, detail="Invalid admin API key.")
    actor = {"id": "api_key_admin", "role": Role.PLATFORM_ADMIN.value, "via": "api_key"}
    request.state.auth_actor = actor
    return actor


async def require_admin_api_key(request: Request) -> dict:
    """
    Enforce admin authentication before accessing privileged endpoints.
    Supports either configured `ADMIN_API_KEY` (header/Bearer) OR an authenticated
    `PLATFORM_ADMIN` JWT user (`403` for non-admin authenticated roles).
    Returns the normalized actor dictionary for audit attribution.
    """
    explicit_key = (request.headers.get("X-Admin-API-Key") or "").strip()
    bearer_val = _extract_bearer_token(request)
    corr_id = getattr(request.state, "correlation_id", "")

    if explicit_key:
        return _verify_admin_api_key_or_raise(request, explicit_key, auth_source="x-admin-api-key")

    if bearer_val:
        if bearer_val.count(".") == 2:
            try:
                user = auth_service.get_active_user_from_token(bearer_val)
            except PermissionError as exc:
                raise HTTPException(status_code=401, detail=str(exc))
            except ValueError as exc:
                raise HTTPException(status_code=401, detail=str(exc))
            if not has_permission(user["role"], Permission.ADMIN_ML_UPLOAD):
                auth_service.record_audit_event(
                    actor_user_id=user["id"],
                    actor_role=user["role"],
                    action="PERMISSION_DENIED",
                    resource_type="endpoint",
                    resource_id=request.url.path,
                    outcome="DENIED",
                    metadata={"required": Permission.ADMIN_ML_UPLOAD.value},
                    correlation_id=corr_id,
                )
                raise HTTPException(status_code=403, detail="Insufficient permissions for administrator endpoint.")
            request.state.auth_actor = user
            return user
        return _verify_admin_api_key_or_raise(request, bearer_val, auth_source="bearer_api_key")

    raise HTTPException(
        status_code=401,
        detail="Authentication required: supply X-Admin-API-Key or administrator Bearer token.",
    )


async def get_current_authenticated_user(request: Request) -> dict:
    token = _extract_bearer_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required.")
    try:
        user = auth_service.get_active_user_from_token(token)
        request.state.auth_actor = user
        return user
    except (ValueError, PermissionError) as exc:
        raise HTTPException(status_code=401, detail=str(exc))


def make_permission_dependency(permission: Permission, *, allow_admin_api_key: bool = False):
    async def _guard(request: Request) -> dict:
        corr_id = getattr(request.state, "correlation_id", "")
        if allow_admin_api_key:
            explicit_key = (request.headers.get("X-Admin-API-Key") or "").strip()
            bearer_val = _extract_bearer_token(request)
            if explicit_key or (bearer_val and bearer_val.count(".") != 2):
                source = "x-admin-api-key" if explicit_key else "bearer_api_key"
                return _verify_admin_api_key_or_raise(
                    request,
                    explicit_key or bearer_val,
                    auth_source=source,
                )

        user = await get_current_authenticated_user(request)
        if not has_permission(user["role"], permission):
            auth_service.record_audit_event(
                actor_user_id=user["id"],
                actor_role=user["role"],
                action="PERMISSION_DENIED",
                resource_type="endpoint",
                resource_id=request.url.path,
                outcome="DENIED",
                metadata={"required": permission.value},
                correlation_id=corr_id,
            )
            raise HTTPException(status_code=403, detail=f"Missing required permission: {permission.value}")
        return user

    return _guard


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    logger.info("Initializing AgroPulse-AI Enterprise Services...")
    validate_production_config(strict=is_strict_env())
    crop_model.load_all()
    await gemini_service.startup()
    db_reliability_service.start()
    logger.success(
        f"System Ready: ML Model v{crop_model.version} loaded "
        f"(source={crop_model.get_training_source()}, R2={crop_model.metadata.get('R2')})."
    )
    try:
        yield
    finally:
        logger.info("Shutting down AgroPulse-AI Services...")
        db_reliability_service.shutdown(timeout_seconds=2.0)
        await gemini_service.aclose()
        limiter: RateLimiter | None = getattr(app.state, "rate_limiter", None)
        if limiter is not None:
            await limiter.aclose()


def create_app(rate_limit_store: RateLimitStore | None = None) -> FastAPI:
    cfg_status = get_production_config_status()
    docs_enabled = cfg_status["api_docs_enabled"]
    application = FastAPI(
        title="AgroPulse-AI Enterprise API",
        version="2.0.0",
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
        lifespan=lifespan,
    )
    application.state.rate_limiter = RateLimiter.from_env(strict=False, store=rate_limit_store)

    rate_limit_chat = make_rate_limit_dependency("chat")
    rate_limit_predict = make_rate_limit_dependency("predict")
    rate_limit_advice = make_rate_limit_dependency("advice")
    rate_limit_upload = make_rate_limit_dependency("upload", include_admin_principal=True)
    rate_limit_market_compare = make_rate_limit_dependency("market_compare")
    rate_limit_admin_mutation = make_rate_limit_dependency("admin_mutation", include_admin_principal=True)
    rate_limit_admin_read = make_rate_limit_dependency("admin_read", include_admin_principal=True)
    rate_limit_auth = make_rate_limit_dependency("auth")
    predict_body_guard = make_predict_body_guard()

    def _safe_record_admin_audit(
        *,
        actor: Optional[dict],
        action: str,
        resource_type: str,
        resource_id: str,
        outcome: str,
        metadata: Optional[dict] = None,
        correlation_id: str = "",
    ) -> None:
        try:
            actor_id = actor.get("id") if isinstance(actor, dict) else None
            actor_role = str(actor.get("role") or "PLATFORM_ADMIN") if isinstance(actor, dict) else "PLATFORM_ADMIN"
            auth_service.record_audit_event(
                actor_user_id=actor_id,
                actor_role=actor_role,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                outcome=outcome,
                metadata=metadata or {},
                correlation_id=correlation_id,
            )
        except Exception as audit_exc:
            logger.warning(f"Admin audit log write failed for {action} ({type(audit_exc).__name__}).")

    def _validate_admin_mutation_csrf_and_origin(request: Request) -> None:
        """
        Enforce Origin/Referer & CSRF safeguards on administrative mutations by auth mode:
        - Explicit Bearer / X-Admin-API-Key callers without Origin/Referer and without cookies work cleanly (non-browser API clients).
        - Whenever Origin/Referer is supplied, reject untrusted, null, or wildcard origins (HTTP 403).
        - Cookie-carrying requests lacking explicit Bearer/API-key headers (or providing X-CSRF-Token) must pass trusted Origin + CSRF double-submit verification.
        """
        origin_hdr = (request.headers.get("Origin") or "").strip()
        referer_hdr = (request.headers.get("Referer") or "").strip()
        has_origin = bool(origin_hdr or referer_hdr)
        has_bearer = bool(_extract_bearer_token(request))
        has_api_key = bool((request.headers.get("X-Admin-API-Key") or "").strip())
        has_explicit_auth = has_bearer or has_api_key
        has_cookie = bool(request.cookies.get(CSRF_COOKIE_NAME) or request.cookies.get(REFRESH_COOKIE_NAME))

        if has_origin:
            _validate_cookie_request_origin(request)

        csrf_hdr = (request.headers.get("X-CSRF-Token") or "").strip()
        csrf_cookie = (request.cookies.get(CSRF_COOKIE_NAME) or "").strip()
        if has_cookie and not has_explicit_auth:
            _validate_cookie_request_origin(request)
            if not csrf_hdr or not csrf_cookie or not hmac.compare_digest(csrf_hdr, csrf_cookie):
                raise HTTPException(status_code=403, detail="CSRF token verification failed for admin mutation.")
        elif csrf_hdr and csrf_cookie and not hmac.compare_digest(csrf_hdr, csrf_cookie):
            raise HTTPException(status_code=403, detail="CSRF token verification failed for admin mutation.")

    async def _read_bounded_csv_bytes(
        request: Request,
        file: UploadFile,
        *,
        max_bytes: int,
        bad_ext_detail: str = "Unsupported format — please upload a .csv file.",
    ) -> tuple[str, bytes]:
        filename = os.path.basename(file.filename or "").strip()
        if not filename or not filename.lower().endswith(".csv"):
            raise HTTPException(status_code=400, detail=bad_ext_detail)

        content_type = (file.content_type or "").split(";")[0].strip().lower()
        if content_type not in ALLOWED_CSV_CONTENT_TYPES:
            raise HTTPException(status_code=400, detail="Unsupported content type — expected text/csv.")

        content_length_hdr = (request.headers.get("content-length") or "").strip()
        if content_length_hdr.isdigit() and int(content_length_hdr) > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"Uploaded file exceeds maximum allowed size of {max_bytes} bytes.",
            )

        chunks: list[bytes] = []
        total_bytes = 0
        try:
            while True:
                chunk = await file.read(UPLOAD_CHUNK_BYTES)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Uploaded file exceeds maximum allowed size of {max_bytes} bytes.",
                    )
                if b"\x00" in chunk:
                    raise HTTPException(
                        status_code=422,
                        detail="Invalid binary content detected; expected a valid UTF-8 CSV file.",
                    )
                chunks.append(chunk)
        finally:
            await file.close()

        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="Uploaded CSV file is empty.")

        return filename, b"".join(chunks)

    def verify_admin_mutation_origin(request: Request) -> None:
        _validate_admin_mutation_csrf_and_origin(request)

    @application.middleware("http")
    async def add_process_time_header(request: Request, call_next):
        corr_id = (request.headers.get("X-Request-ID") or "").strip() or uuid.uuid4().hex[:16]
        request.state.correlation_id = corr_id
        start_time = time.perf_counter()
        response = await call_next(request)
        process_time = time.perf_counter() - start_time
        route_obj = request.scope.get("route")
        route_tpl = getattr(route_obj, "path", "/other") if route_obj is not None else "/other"
        runtime_metrics.record_http_request(
            route_template=route_tpl,
            status_code=response.status_code,
            duration_ms=process_time * 1000.0,
        )
        response.headers["X-Process-Time"] = f"{process_time:.4f}"
        response.headers["X-Request-ID"] = corr_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        if request.url.path.startswith(("/auth/", "/admin/")):
            response.headers.setdefault("Cache-Control", "no-store")
            response.headers.setdefault("Pragma", "no-cache")
        if is_strict_env():
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response

    allowed_origins = get_allowed_origins()
    application.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Admin-API-Key", "X-CSRF-Token", "X-Request-ID"],
    )

    application.include_router(ai_router, prefix="/api/ai", tags=["AI Intelligence"])

    @application.post("/auth/register", response_model=PublicUserResponse, status_code=201, dependencies=[Depends(rate_limit_auth)])
    def register_account(payload: RegisterRequest, request: Request):
        """Public self-registration strictly assigning default FARMER role."""
        corr_id = getattr(request.state, "correlation_id", "")
        try:
            user = auth_service.register_farmer(
                email=payload.email,
                password=payload.password,
                display_name=payload.display_name,
                accept_consent=payload.accept_consent,
                correlation_id=corr_id,
            )
            return PublicUserResponse(**user)
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @application.post("/auth/login", response_model=AuthTokenResponse, dependencies=[Depends(rate_limit_auth)])
    def login_account(payload: LoginRequest, request: Request, response: Response):
        """Authenticate credentials and issue short-lived JWT + HttpOnly rotated refresh cookie."""
        corr_id = getattr(request.state, "correlation_id", "")
        ua = request.headers.get("User-Agent", "")
        try:
            session_data = auth_service.authenticate_and_create_session(
                email=payload.email,
                password=payload.password,
                user_agent=ua,
                correlation_id=corr_id,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except PermissionError as exc:
            raise HTTPException(status_code=401, detail=str(exc))

        _set_auth_cookies(
            response,
            refresh_token=session_data["refresh_token"],
            csrf_token=session_data["csrf_token"],
        )
        return AuthTokenResponse(
            access_token=session_data["access_token"],
            token_type="bearer",
            expires_in=session_data["expires_in"],
            csrf_token=session_data["csrf_token"],
            user=PublicUserResponse(**session_data["user"]),
        )

    @application.post("/auth/refresh", response_model=AuthTokenResponse, dependencies=[Depends(rate_limit_auth)])
    def refresh_account_session(request: Request, response: Response):
        """Rotate HttpOnly refresh session token (enforcing Origin + CSRF verification and replay detection)."""
        _validate_cookie_request_origin(request)
        corr_id = getattr(request.state, "correlation_id", "")
        raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME, "").strip()
        csrf_hdr = (request.headers.get("X-CSRF-Token") or "").strip()
        csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME, "").strip()
        if not raw_refresh:
            raise HTTPException(status_code=401, detail="No active refresh session.")
        if not csrf_hdr or not csrf_cookie or not hmac.compare_digest(csrf_hdr, csrf_cookie):
            raise HTTPException(status_code=403, detail="CSRF verification failed.")
        try:
            rotated = auth_service.refresh_session(
                refresh_token=raw_refresh,
                csrf_token=csrf_hdr,
                require_csrf=True,
                user_agent=request.headers.get("User-Agent", ""),
                correlation_id=corr_id,
            )
        except PermissionError as exc:
            _clear_auth_cookies(response)
            raise HTTPException(status_code=401, detail=str(exc))

        _set_auth_cookies(
            response,
            refresh_token=rotated["refresh_token"],
            csrf_token=rotated["csrf_token"],
        )
        return AuthTokenResponse(
            access_token=rotated["access_token"],
            token_type="bearer",
            expires_in=rotated["expires_in"],
            csrf_token=rotated["csrf_token"],
            user=PublicUserResponse(**rotated["user"]),
        )

    @application.post("/auth/logout")
    def logout_account(request: Request, response: Response):
        """Revoke active session family + invalidate active JWTs after verifying Origin & CSRF token."""
        _validate_cookie_request_origin(request)
        corr_id = getattr(request.state, "correlation_id", "")
        raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME, "").strip()
        user_id = None
        bearer_val = _extract_bearer_token(request)
        if bearer_val and bearer_val.count(".") == 2:
            try:
                user_id = auth_service.get_active_user_from_token(bearer_val)["id"]
            except Exception:
                user_id = None

        if raw_refresh:
            csrf_hdr = (request.headers.get("X-CSRF-Token") or "").strip()
            csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME, "").strip()
            if not csrf_hdr or not csrf_cookie or not hmac.compare_digest(csrf_hdr, csrf_cookie):
                raise HTTPException(status_code=403, detail="CSRF verification failed.")
            try:
                auth_service.revoke_session(
                    refresh_token=raw_refresh,
                    csrf_token=csrf_hdr,
                    require_csrf=True,
                    user_id=user_id,
                    correlation_id=corr_id,
                )
            except PermissionError as exc:
                raise HTTPException(status_code=403, detail=str(exc))
        elif user_id:
            auth_service.revoke_session(
                refresh_token=None,
                require_csrf=False,
                user_id=user_id,
                correlation_id=corr_id,
            )

        _clear_auth_cookies(response)
        return {"status": "logged_out"}

    @application.post("/auth/password-reset-request")
    def request_password_reset(_payload: PasswordResetRequest):
        """Explicitly disclose that automated email reset is NOT CONFIGURED without verified SMTP."""
        raise HTTPException(
            status_code=501,
            detail="NOT_CONFIGURED: Email password reset delivery is not configured in this deployment.",
        )

    @application.get("/auth/me", response_model=PublicUserResponse)
    def read_current_user(user: dict = Depends(get_current_authenticated_user)):
        return PublicUserResponse(**user)

    @application.post("/auth/change-password")
    def change_own_password(
        payload: ChangePasswordRequest,
        request: Request,
        response: Response,
        user: dict = Depends(get_current_authenticated_user),
    ):
        corr_id = getattr(request.state, "correlation_id", "")
        try:
            auth_service.change_password(
                user_id=user["id"],
                current_password=payload.current_password,
                new_password=payload.new_password,
                correlation_id=corr_id,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        _clear_auth_cookies(response)
        return {"status": "password_updated"}

    @application.get("/workspace/preferences", response_model=WorkspacePreferencesResponse)
    def read_workspace_preferences(
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_READ)),
    ):
        return WorkspacePreferencesResponse(**auth_service.get_preferences(user["id"]))

    @application.put("/workspace/preferences", response_model=WorkspacePreferencesResponse)
    def update_workspace_preferences(
        payload: WorkspacePreferencesUpdateRequest,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_WRITE)),
    ):
        corr_id = getattr(request.state, "correlation_id", "")
        try:
            updated = auth_service.upsert_preferences(
                user_id=user["id"],
                theme=payload.theme,
                preferred_language=payload.preferred_language,
                default_country_iso2=payload.default_country_iso2,
                default_state=payload.default_state,
                default_district=payload.default_district,
                default_market_id=payload.default_market_id,
                dashboard_layout=payload.dashboard_layout,
                actor_role=user["role"],
                correlation_id=corr_id,
            )
            return WorkspacePreferencesResponse(**updated)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    # =========================================================================
    # P1.4 SAVED USER WORKSPACE & PERSONALIZATION (AUTHENTICATED & OWNED)
    # =========================================================================

    def _get_workspace_service() -> WorkspacePersonalizationService:
        return WorkspacePersonalizationService(
            app_db=auth_service.db,
            market_db_path=statistical_forecast_service.db_path,
        )

    @application.get("/workspace/catalog/markets", dependencies=[Depends(rate_limit_market_compare)])
    def search_canonical_workspace_markets(
        query: str = Query("", max_length=80),
        state: str = Query("", max_length=80),
        limit: int = Query(30, ge=1, le=100),
        _user: dict = Depends(make_permission_dependency(Permission.AUTHENTICATED_READ)),
    ):
        svc = _get_workspace_service()
        return {"markets": svc.search_canonical_markets(query=query, state=state, limit=limit)}

    @application.get("/workspace/overview")
    def read_workspace_overview(
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_READ)),
    ):
        svc = _get_workspace_service()
        prefs = auth_service.get_preferences(user["id"])
        return svc.get_workspace_overview(user["id"], prefs)

    # --- Saved Markets ---
    @application.get("/workspace/markets")
    def list_user_saved_markets(
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_READ)),
    ):
        svc = _get_workspace_service()
        return {"markets": svc.list_saved_markets(user["id"])}

    @application.post("/workspace/markets", status_code=201)
    def add_user_saved_market(
        payload: SavedMarketCreateRequest,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_WRITE)),
    ):
        svc = _get_workspace_service()
        corr_id = getattr(request.state, "correlation_id", "")
        try:
            item = svc.add_saved_market(user["id"], payload)
        except DuplicateWorkspaceItemError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="WORKSPACE_SAVED_MARKET_ADD",
            resource_type="user_saved_market",
            resource_id=item["id"],
            outcome="SUCCESS",
            metadata={"canonical_market_id": item["canonical_market_id"]},
            correlation_id=corr_id,
        )
        return item

    @application.get("/workspace/markets/{record_id}")
    def get_user_saved_market_detail(
        record_id: str,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_READ)),
    ):
        svc = _get_workspace_service()
        corr_id = getattr(request.state, "correlation_id", "")
        owner = svc.get_saved_market_owner(record_id)
        if owner is None:
            raise HTTPException(status_code=404, detail="Saved market not found.")
        if owner != user["id"]:
            auth_service.record_audit_event(
                actor_user_id=user["id"],
                actor_role=user["role"],
                action="WORKSPACE_SAVED_MARKET_READ",
                resource_type="user_saved_market",
                resource_id=record_id,
                outcome="DENIED",
                metadata={"reason": "ownership_mismatch"},
                correlation_id=corr_id,
            )
            raise HTTPException(status_code=403, detail="You do not have access to this saved market.")
        item = svc.get_saved_market_detail(record_id, user["id"])
        if item is None:
            raise HTTPException(status_code=404, detail="Saved market not found.")
        return item

    @application.patch("/workspace/markets/{record_id}")
    def update_user_saved_market(
        record_id: str,
        payload: SavedMarketUpdateRequest,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_WRITE)),
    ):
        svc = _get_workspace_service()
        corr_id = getattr(request.state, "correlation_id", "")
        owner = svc.get_saved_market_owner(record_id)
        if owner is None:
            raise HTTPException(status_code=404, detail="Saved market not found.")
        if owner != user["id"]:
            auth_service.record_audit_event(
                actor_user_id=user["id"],
                actor_role=user["role"],
                action="WORKSPACE_SAVED_MARKET_UPDATE",
                resource_type="user_saved_market",
                resource_id=record_id,
                outcome="DENIED",
                metadata={"reason": "ownership_mismatch"},
                correlation_id=corr_id,
            )
            raise HTTPException(status_code=403, detail="You do not have access to this saved market.")
        try:
            updated = svc.update_saved_market(record_id, user["id"], payload)
        except DuplicateWorkspaceItemError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        if updated is None:
            raise HTTPException(status_code=404, detail="Saved market not found.")
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="WORKSPACE_SAVED_MARKET_UPDATE",
            resource_type="user_saved_market",
            resource_id=record_id,
            outcome="SUCCESS",
            correlation_id=corr_id,
        )
        return updated

    @application.post("/workspace/markets/reorder")
    def reorder_user_saved_markets(
        payload: ReorderIdsRequest,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_WRITE)),
    ):
        svc = _get_workspace_service()
        corr_id = getattr(request.state, "correlation_id", "")
        try:
            items = svc.reorder_saved_markets(user["id"], payload.ordered_ids)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="WORKSPACE_SAVED_MARKETS_REORDER",
            resource_type="user_saved_market",
            resource_id=user["id"],
            outcome="SUCCESS",
            correlation_id=corr_id,
        )
        return {"markets": items}

    @application.delete("/workspace/markets/{record_id}")
    def delete_user_saved_market(
        record_id: str,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_WRITE)),
    ):
        svc = _get_workspace_service()
        corr_id = getattr(request.state, "correlation_id", "")
        owner = svc.get_saved_market_owner(record_id)
        if owner is None:
            raise HTTPException(status_code=404, detail="Saved market not found.")
        if owner != user["id"]:
            auth_service.record_audit_event(
                actor_user_id=user["id"],
                actor_role=user["role"],
                action="WORKSPACE_SAVED_MARKET_DELETE",
                resource_type="user_saved_market",
                resource_id=record_id,
                outcome="DENIED",
                metadata={"reason": "ownership_mismatch"},
                correlation_id=corr_id,
            )
            raise HTTPException(status_code=403, detail="You do not have access to this saved market.")
        svc.delete_saved_market(record_id, user["id"])
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="WORKSPACE_SAVED_MARKET_DELETE",
            resource_type="user_saved_market",
            resource_id=record_id,
            outcome="SUCCESS",
            correlation_id=corr_id,
        )
        return {"status": "deleted", "id": record_id}

    # --- My Crops ---
    @application.get("/workspace/crops")
    def list_user_saved_crops(
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_READ)),
    ):
        svc = _get_workspace_service()
        return {"crops": svc.list_saved_crops(user["id"])}

    @application.post("/workspace/crops", status_code=201)
    def add_user_saved_crop(
        payload: SavedCropCreateRequest,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_WRITE)),
    ):
        svc = _get_workspace_service()
        corr_id = getattr(request.state, "correlation_id", "")
        try:
            item = svc.add_saved_crop(user["id"], payload)
        except DuplicateWorkspaceItemError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="WORKSPACE_SAVED_CROP_ADD",
            resource_type="user_saved_crop",
            resource_id=item["id"],
            outcome="SUCCESS",
            metadata={"canonical_crop_id": item["canonical_crop_id"]},
            correlation_id=corr_id,
        )
        return item

    @application.patch("/workspace/crops/{record_id}")
    def update_user_saved_crop(
        record_id: str,
        payload: SavedCropUpdateRequest,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_WRITE)),
    ):
        svc = _get_workspace_service()
        corr_id = getattr(request.state, "correlation_id", "")
        owner = svc.get_saved_crop_owner(record_id)
        if owner is None:
            raise HTTPException(status_code=404, detail="Saved crop not found.")
        if owner != user["id"]:
            auth_service.record_audit_event(
                actor_user_id=user["id"],
                actor_role=user["role"],
                action="WORKSPACE_SAVED_CROP_UPDATE",
                resource_type="user_saved_crop",
                resource_id=record_id,
                outcome="DENIED",
                metadata={"reason": "ownership_mismatch"},
                correlation_id=corr_id,
            )
            raise HTTPException(status_code=403, detail="You do not have access to this saved crop.")
        try:
            updated = svc.update_saved_crop(record_id, user["id"], payload)
        except DuplicateWorkspaceItemError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        if updated is None:
            raise HTTPException(status_code=404, detail="Saved crop not found.")
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="WORKSPACE_SAVED_CROP_UPDATE",
            resource_type="user_saved_crop",
            resource_id=record_id,
            outcome="SUCCESS",
            correlation_id=corr_id,
        )
        return updated

    @application.post("/workspace/crops/{record_id}/default")
    def set_user_default_crop(
        record_id: str,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_WRITE)),
    ):
        svc = _get_workspace_service()
        corr_id = getattr(request.state, "correlation_id", "")
        owner = svc.get_saved_crop_owner(record_id)
        if owner is None:
            raise HTTPException(status_code=404, detail="Saved crop not found.")
        if owner != user["id"]:
            auth_service.record_audit_event(
                actor_user_id=user["id"],
                actor_role=user["role"],
                action="WORKSPACE_SAVED_CROP_DEFAULT",
                resource_type="user_saved_crop",
                resource_id=record_id,
                outcome="DENIED",
                metadata={"reason": "ownership_mismatch"},
                correlation_id=corr_id,
            )
            raise HTTPException(status_code=403, detail="You do not have access to this saved crop.")
        updated = svc.set_default_crop(record_id, user["id"])
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="WORKSPACE_SAVED_CROP_DEFAULT",
            resource_type="user_saved_crop",
            resource_id=record_id,
            outcome="SUCCESS",
            correlation_id=corr_id,
        )
        return updated

    @application.post("/workspace/crops/reorder")
    def reorder_user_saved_crops(
        payload: ReorderIdsRequest,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_WRITE)),
    ):
        svc = _get_workspace_service()
        corr_id = getattr(request.state, "correlation_id", "")
        try:
            items = svc.reorder_saved_crops(user["id"], payload.ordered_ids)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="WORKSPACE_SAVED_CROPS_REORDER",
            resource_type="user_saved_crop",
            resource_id=user["id"],
            outcome="SUCCESS",
            correlation_id=corr_id,
        )
        return {"crops": items}

    @application.delete("/workspace/crops/{record_id}")
    def delete_user_saved_crop(
        record_id: str,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_WRITE)),
    ):
        svc = _get_workspace_service()
        corr_id = getattr(request.state, "correlation_id", "")
        owner = svc.get_saved_crop_owner(record_id)
        if owner is None:
            raise HTTPException(status_code=404, detail="Saved crop not found.")
        if owner != user["id"]:
            auth_service.record_audit_event(
                actor_user_id=user["id"],
                actor_role=user["role"],
                action="WORKSPACE_SAVED_CROP_DELETE",
                resource_type="user_saved_crop",
                resource_id=record_id,
                outcome="DENIED",
                metadata={"reason": "ownership_mismatch"},
                correlation_id=corr_id,
            )
            raise HTTPException(status_code=403, detail="You do not have access to this saved crop.")
        svc.delete_saved_crop(record_id, user["id"])
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="WORKSPACE_SAVED_CROP_DELETE",
            resource_type="user_saved_crop",
            resource_id=record_id,
            outcome="SUCCESS",
            correlation_id=corr_id,
        )
        return {"status": "deleted", "id": record_id}

    # --- Dashboard Widget Layout ---
    @application.get("/workspace/dashboard-layout")
    def read_user_dashboard_layout(
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_READ)),
    ):
        svc = _get_workspace_service()
        return svc.get_dashboard_layout(user["id"])

    @application.put("/workspace/dashboard-layout")
    def save_user_dashboard_layout(
        payload: DashboardLayoutUpdateRequest,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_WRITE)),
    ):
        svc = _get_workspace_service()
        corr_id = getattr(request.state, "correlation_id", "")
        try:
            saved = svc.save_dashboard_layout(user["id"], payload)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="WORKSPACE_DASHBOARD_LAYOUT_SAVE",
            resource_type="user_dashboard_layout",
            resource_id=user["id"],
            outcome="SUCCESS",
            metadata={"widget_count": len(saved["widgets"])},
            correlation_id=corr_id,
        )
        return saved

    @application.post("/workspace/dashboard-layout/reset")
    def reset_user_dashboard_layout(
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_WRITE)),
    ):
        svc = _get_workspace_service()
        corr_id = getattr(request.state, "correlation_id", "")
        default_layout = svc.reset_dashboard_layout(user["id"])
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="WORKSPACE_DASHBOARD_LAYOUT_RESET",
            resource_type="user_dashboard_layout",
            resource_id=user["id"],
            outcome="SUCCESS",
            correlation_id=corr_id,
        )
        return default_layout

    # --- Recent Activity ---
    @application.get("/workspace/activity")
    def list_user_recent_activity(
        limit: int = Query(25, ge=1, le=50),
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_READ)),
    ):
        svc = _get_workspace_service()
        return {"activity": svc.list_recent_activity(user["id"], limit=limit)}

    @application.post("/workspace/activity", status_code=201)
    def track_user_recent_activity(
        payload: RecentActivityCreateRequest,
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_WRITE)),
    ):
        svc = _get_workspace_service()
        try:
            item = svc.record_activity(user["id"], payload)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        return item

    @application.delete("/workspace/activity")
    def clear_user_recent_activity(
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_WRITE)),
    ):
        svc = _get_workspace_service()
        corr_id = getattr(request.state, "correlation_id", "")
        removed = svc.clear_recent_activity(user["id"])
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="WORKSPACE_ACTIVITY_CLEAR",
            resource_type="user_recent_activity",
            resource_id=user["id"],
            outcome="SUCCESS",
            metadata={"cleared_count": removed},
            correlation_id=corr_id,
        )
        return {"status": "cleared", "cleared_count": removed}

    # =========================================================================
    # P1.5 MARKETPLACE PREPARATION & TRADE WORKFLOWS (NON-FINANCIAL PREP)
    # =========================================================================

    def _get_marketplace_prep_service() -> MarketplacePrepService:
        return MarketplacePrepService(
            app_db=auth_service.db,
            market_db_path=statistical_forecast_service.db_path,
        )

    def _get_geospatial_intel_service() -> GeospatialIntelligenceService:
        return GeospatialIntelligenceService(
            app_db=auth_service.db,
            market_db_path=geo_and_crop_store.db_path,
        )

    def _get_market_acquisition_service() -> MarketAcquisitionService:
        return MarketAcquisitionService(
            app_db=auth_service.db,
            market_db_path=geo_and_crop_store.db_path,
        )

    def _assert_marketplace_owner(
        owner_id: Optional[str],
        *,
        user: dict,
        action: str,
        resource_type: str,
        resource_id: str,
        correlation_id: str,
    ) -> None:
        if owner_id is None:
            raise HTTPException(status_code=404, detail=f"{resource_type} not found.")
        if owner_id != user["id"]:
            auth_service.record_audit_event(
                actor_user_id=user["id"],
                actor_role=user["role"],
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                outcome="DENIED",
                metadata={"reason": "ownership_mismatch"},
                correlation_id=correlation_id,
            )
            raise HTTPException(status_code=403, detail="You do not have access to this marketplace preparation record.")

    @application.get("/marketplace/prep/overview")
    def read_marketplace_prep_overview(
        include_archived: bool = Query(False),
        user: dict = Depends(make_permission_dependency(Permission.MARKET_PREP_WORKFLOW)),
    ):
        svc = _get_marketplace_prep_service()
        return svc.get_prep_overview(user["id"], include_archived=include_archived)

    # --- Produce Lots ---
    @application.get("/marketplace/prep/lots")
    def list_marketplace_lots(
        include_archived: bool = Query(False),
        user: dict = Depends(make_permission_dependency(Permission.MARKET_PREP_WORKFLOW)),
    ):
        svc = _get_marketplace_prep_service()
        return {"lots": svc.list_lots(user["id"], include_archived=include_archived)}

    @application.post("/marketplace/prep/lots", status_code=201)
    def create_marketplace_lot(
        payload: ProduceLotCreateRequest,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.MARKET_PREP_WORKFLOW)),
    ):
        svc = _get_marketplace_prep_service()
        corr_id = getattr(request.state, "correlation_id", "")
        try:
            lot = svc.create_lot(user["id"], payload)
        except (UnitConversionError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="MARKETPLACE_LOT_CREATE",
            resource_type="marketplace_produce_lot",
            resource_id=lot["id"],
            outcome="SUCCESS",
            metadata={"canonical_crop_id": lot["canonical_crop_id"]},
            correlation_id=corr_id,
        )
        return lot

    @application.patch("/marketplace/prep/lots/{lot_id}")
    def update_marketplace_lot(
        lot_id: str,
        payload: ProduceLotUpdateRequest,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.MARKET_PREP_WORKFLOW)),
    ):
        svc = _get_marketplace_prep_service()
        corr_id = getattr(request.state, "correlation_id", "")
        _assert_marketplace_owner(
            svc.get_lot_owner(lot_id),
            user=user,
            action="MARKETPLACE_LOT_UPDATE",
            resource_type="marketplace_produce_lot",
            resource_id=lot_id,
            correlation_id=corr_id,
        )
        try:
            updated = svc.update_lot(lot_id, user["id"], payload)
        except (UnitConversionError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        if updated is None:
            raise HTTPException(status_code=404, detail="Produce lot not found.")
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="MARKETPLACE_LOT_UPDATE",
            resource_type="marketplace_produce_lot",
            resource_id=lot_id,
            outcome="SUCCESS",
            metadata={"status": updated["status"]},
            correlation_id=corr_id,
        )
        return updated

    @application.delete("/marketplace/prep/lots/{lot_id}")
    def delete_marketplace_lot(
        lot_id: str,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.MARKET_PREP_WORKFLOW)),
    ):
        svc = _get_marketplace_prep_service()
        corr_id = getattr(request.state, "correlation_id", "")
        _assert_marketplace_owner(
            svc.get_lot_owner(lot_id),
            user=user,
            action="MARKETPLACE_LOT_DELETE",
            resource_type="marketplace_produce_lot",
            resource_id=lot_id,
            correlation_id=corr_id,
        )
        svc.delete_lot(lot_id, user["id"])
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="MARKETPLACE_LOT_DELETE",
            resource_type="marketplace_produce_lot",
            resource_id=lot_id,
            outcome="SUCCESS",
            correlation_id=corr_id,
        )
        return {"status": "deleted", "id": lot_id}

    # --- Dispatch Preparation ---
    @application.get("/marketplace/prep/dispatches")
    def list_marketplace_dispatches(
        lot_id: Optional[str] = Query(None),
        user: dict = Depends(make_permission_dependency(Permission.MARKET_PREP_WORKFLOW)),
    ):
        svc = _get_marketplace_prep_service()
        return {"dispatches": svc.list_dispatches(user["id"], lot_id=lot_id)}

    @application.post("/marketplace/prep/dispatches", status_code=201)
    def create_marketplace_dispatch(
        payload: DispatchNoteCreateRequest,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.MARKET_PREP_WORKFLOW)),
    ):
        svc = _get_marketplace_prep_service()
        corr_id = getattr(request.state, "correlation_id", "")
        try:
            disp = svc.create_dispatch(user["id"], payload)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except (UnitConversionError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="MARKETPLACE_DISPATCH_CREATE",
            resource_type="marketplace_dispatch_note",
            resource_id=disp["id"],
            outcome="SUCCESS",
            metadata={"lot_id": disp["lot_id"]},
            correlation_id=corr_id,
        )
        return disp

    @application.patch("/marketplace/prep/dispatches/{dispatch_id}")
    def update_marketplace_dispatch(
        dispatch_id: str,
        payload: DispatchNoteUpdateRequest,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.MARKET_PREP_WORKFLOW)),
    ):
        svc = _get_marketplace_prep_service()
        corr_id = getattr(request.state, "correlation_id", "")
        _assert_marketplace_owner(
            svc.get_dispatch_owner(dispatch_id),
            user=user,
            action="MARKETPLACE_DISPATCH_UPDATE",
            resource_type="marketplace_dispatch_note",
            resource_id=dispatch_id,
            correlation_id=corr_id,
        )
        try:
            updated = svc.update_dispatch(dispatch_id, user["id"], payload)
        except (UnitConversionError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        if updated is None:
            raise HTTPException(status_code=404, detail="Dispatch note not found.")
        return updated

    @application.delete("/marketplace/prep/dispatches/{dispatch_id}")
    def delete_marketplace_dispatch(
        dispatch_id: str,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.MARKET_PREP_WORKFLOW)),
    ):
        svc = _get_marketplace_prep_service()
        corr_id = getattr(request.state, "correlation_id", "")
        _assert_marketplace_owner(
            svc.get_dispatch_owner(dispatch_id),
            user=user,
            action="MARKETPLACE_DISPATCH_DELETE",
            resource_type="marketplace_dispatch_note",
            resource_id=dispatch_id,
            correlation_id=corr_id,
        )
        svc.delete_dispatch(dispatch_id, user["id"])
        return {"status": "deleted", "id": dispatch_id}

    # --- Buyer Offers ---
    @application.get("/marketplace/prep/offers")
    def list_marketplace_offers(
        lot_id: Optional[str] = Query(None),
        user: dict = Depends(make_permission_dependency(Permission.MARKET_PREP_WORKFLOW)),
    ):
        svc = _get_marketplace_prep_service()
        return {"offers": svc.list_offers(user["id"], lot_id=lot_id)}

    @application.post("/marketplace/prep/offers", status_code=201)
    def create_marketplace_offer(
        payload: BuyerOfferCreateRequest,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.MARKET_PREP_WORKFLOW)),
    ):
        svc = _get_marketplace_prep_service()
        corr_id = getattr(request.state, "correlation_id", "")
        try:
            offer = svc.create_offer(user["id"], payload)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except (UnitConversionError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="MARKETPLACE_OFFER_CREATE",
            resource_type="marketplace_buyer_offer",
            resource_id=offer["id"],
            outcome="SUCCESS",
            metadata={"lot_id": offer["lot_id"]},
            correlation_id=corr_id,
        )
        return offer

    @application.delete("/marketplace/prep/offers/{offer_id}")
    def delete_marketplace_offer(
        offer_id: str,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.MARKET_PREP_WORKFLOW)),
    ):
        svc = _get_marketplace_prep_service()
        corr_id = getattr(request.state, "correlation_id", "")
        _assert_marketplace_owner(
            svc.get_offer_owner(offer_id),
            user=user,
            action="MARKETPLACE_OFFER_DELETE",
            resource_type="marketplace_buyer_offer",
            resource_id=offer_id,
            correlation_id=corr_id,
        )
        svc.delete_offer(offer_id, user["id"])
        return {"status": "deleted", "id": offer_id}

    # --- Logistics Plans ---
    @application.get("/marketplace/prep/logistics")
    def list_marketplace_logistics(
        lot_id: Optional[str] = Query(None),
        user: dict = Depends(make_permission_dependency(Permission.MARKET_PREP_WORKFLOW)),
    ):
        svc = _get_marketplace_prep_service()
        return {"logistics_plans": svc.list_logistics_plans(user["id"], lot_id=lot_id)}

    @application.post("/marketplace/prep/logistics", status_code=201)
    def create_marketplace_logistics(
        payload: LogisticsPlanCreateRequest,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.MARKET_PREP_WORKFLOW)),
    ):
        svc = _get_marketplace_prep_service()
        corr_id = getattr(request.state, "correlation_id", "")
        try:
            plan = svc.create_logistics_plan(user["id"], payload)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except (UnitConversionError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="MARKETPLACE_LOGISTICS_CREATE",
            resource_type="marketplace_logistics_plan",
            resource_id=plan["id"],
            outcome="SUCCESS",
            metadata={"lot_id": plan["lot_id"]},
            correlation_id=corr_id,
        )
        return plan

    @application.delete("/marketplace/prep/logistics/{plan_id}")
    def delete_marketplace_logistics(
        plan_id: str,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.MARKET_PREP_WORKFLOW)),
    ):
        svc = _get_marketplace_prep_service()
        corr_id = getattr(request.state, "correlation_id", "")
        _assert_marketplace_owner(
            svc.get_logistics_owner(plan_id),
            user=user,
            action="MARKETPLACE_LOGISTICS_DELETE",
            resource_type="marketplace_logistics_plan",
            resource_id=plan_id,
            correlation_id=corr_id,
        )
        svc.delete_logistics_plan(plan_id, user["id"])
        return {"status": "deleted", "id": plan_id}

    # --- Warehouse Plans ---
    @application.get("/marketplace/prep/warehouses")
    def list_marketplace_warehouses(
        lot_id: Optional[str] = Query(None),
        user: dict = Depends(make_permission_dependency(Permission.MARKET_PREP_WORKFLOW)),
    ):
        svc = _get_marketplace_prep_service()
        return {"warehouse_plans": svc.list_warehouse_plans(user["id"], lot_id=lot_id)}

    @application.post("/marketplace/prep/warehouses", status_code=201)
    def create_marketplace_warehouse(
        payload: WarehousePlanCreateRequest,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.MARKET_PREP_WORKFLOW)),
    ):
        svc = _get_marketplace_prep_service()
        corr_id = getattr(request.state, "correlation_id", "")
        try:
            plan = svc.create_warehouse_plan(user["id"], payload)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        except (UnitConversionError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="MARKETPLACE_WAREHOUSE_CREATE",
            resource_type="marketplace_warehouse_plan",
            resource_id=plan["id"],
            outcome="SUCCESS",
            metadata={"lot_id": plan["lot_id"]},
            correlation_id=corr_id,
        )
        return plan

    @application.delete("/marketplace/prep/warehouses/{plan_id}")
    def delete_marketplace_warehouse(
        plan_id: str,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.MARKET_PREP_WORKFLOW)),
    ):
        svc = _get_marketplace_prep_service()
        corr_id = getattr(request.state, "correlation_id", "")
        _assert_marketplace_owner(
            svc.get_warehouse_owner(plan_id),
            user=user,
            action="MARKETPLACE_WAREHOUSE_DELETE",
            resource_type="marketplace_warehouse_plan",
            resource_id=plan_id,
            correlation_id=corr_id,
        )
        svc.delete_warehouse_plan(plan_id, user["id"])
        return {"status": "deleted", "id": plan_id}

    @application.get("/admin/users", dependencies=[Depends(rate_limit_admin_read)])
    def admin_list_users(
        search: str = Query("", max_length=120, description="Optional literal search across email, display_name, id"),
        role: str = Query("", max_length=40, description="Optional exact RBAC role filter"),
        account_status: str = Query("", max_length=32, description="Optional exact account status filter"),
        limit: int = Query(50, ge=1, le=200),
        offset: int = Query(0, ge=0),
        _actor: dict = Depends(make_permission_dependency(Permission.ADMIN_USER_MANAGE, allow_admin_api_key=True)),
    ):
        try:
            return auth_service.list_users(
                limit=limit,
                offset=offset,
                search=search or None,
                role=role or None,
                account_status=account_status or None,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @application.post(
        "/admin/users",
        response_model=PublicUserResponse,
        status_code=201,
        dependencies=[Depends(verify_admin_mutation_origin), Depends(rate_limit_admin_mutation)],
    )
    def admin_create_privileged_user(
        payload: AdminCreateUserRequest,
        request: Request,
        actor: dict = Depends(make_permission_dependency(Permission.ADMIN_USER_MANAGE, allow_admin_api_key=True)),
    ):
        corr_id = getattr(request.state, "correlation_id", "")
        try:
            created = auth_service.create_user_by_admin(
                email=payload.email,
                password=payload.password,
                display_name=payload.display_name,
                role=payload.role,
                actor_id=actor["id"],
                actor_role=actor["role"],
                correlation_id=corr_id,
            )
            return PublicUserResponse(**created)
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @application.patch(
        "/admin/users/{user_id}/role",
        response_model=PublicUserResponse,
        dependencies=[Depends(verify_admin_mutation_origin), Depends(rate_limit_admin_mutation)],
    )
    def admin_update_user_role(
        user_id: str,
        payload: AdminUpdateRoleRequest,
        request: Request,
        actor: dict = Depends(make_permission_dependency(Permission.ADMIN_USER_MANAGE, allow_admin_api_key=True)),
    ):
        corr_id = getattr(request.state, "correlation_id", "")
        try:
            updated = auth_service.update_user_role(
                target_user_id=user_id,
                new_role=payload.role,
                actor_id=actor["id"],
                actor_role=actor["role"],
                correlation_id=corr_id,
            )
            return PublicUserResponse(**updated)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @application.patch(
        "/admin/users/{user_id}/status",
        response_model=PublicUserResponse,
        dependencies=[Depends(verify_admin_mutation_origin), Depends(rate_limit_admin_mutation)],
    )
    def admin_update_user_status(
        user_id: str,
        payload: AdminUpdateStatusRequest,
        request: Request,
        actor: dict = Depends(make_permission_dependency(Permission.ADMIN_USER_MANAGE, allow_admin_api_key=True)),
    ):
        corr_id = getattr(request.state, "correlation_id", "")
        try:
            updated = auth_service.update_user_status(
                target_user_id=user_id,
                new_status=payload.account_status,
                actor_id=actor["id"],
                actor_role=actor["role"],
                correlation_id=corr_id,
            )
            return PublicUserResponse(**updated)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @application.get("/admin/audit-logs", dependencies=[Depends(rate_limit_admin_read)])
    def admin_get_audit_logs(
        action: str = Query("", max_length=100, description="Optional exact action filter"),
        outcome: str = Query("", max_length=24, description="Optional outcome filter (SUCCESS, DENIED, FAILED)"),
        actor_user_id: str = Query("", max_length=100, description="Optional exact actor user ID filter"),
        resource_type: str = Query("", max_length=80, description="Optional exact resource type filter"),
        date_from: str = Query("", alias="from", max_length=64, description="Optional ISO-8601 start date/timestamp"),
        date_to: str = Query("", alias="to", max_length=64, description="Optional ISO-8601 end date/timestamp"),
        limit: int = Query(50, ge=1, le=200),
        offset: int = Query(0, ge=0),
        _actor: dict = Depends(make_permission_dependency(Permission.ADMIN_AUDIT_READ, allow_admin_api_key=True)),
    ):
        try:
            return auth_service.query_audit_logs(
                limit=limit,
                offset=offset,
                action=action or None,
                outcome=outcome or None,
                actor_user_id=actor_user_id or None,
                resource_type=resource_type or None,
                date_from=date_from or None,
                date_to=date_to or None,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @application.get("/admin/db/reliability", dependencies=[Depends(rate_limit_admin_read)])
    def admin_db_reliability_status(
        _actor: dict = Depends(make_permission_dependency(Permission.ADMIN_SECURITY_MANAGE, allow_admin_api_key=True)),
    ):
        return db_reliability_service.get_admin_reliability_payload()

    @application.post("/admin/db/reliability/scan", status_code=202, dependencies=[Depends(rate_limit_admin_mutation)])
    def admin_trigger_db_reliability_scan(
        request: Request,
        actor: dict = Depends(make_permission_dependency(Permission.ADMIN_SECURITY_MANAGE, allow_admin_api_key=True)),
    ):
        corr_id = getattr(request.state, "correlation_id", "")
        result = db_reliability_service.trigger_background_scan(source="manual_admin")
        outcome = "SUCCESS" if result.get("started") else "ALREADY_RUNNING"
        auth_service.record_audit_event(
            actor_user_id=actor.get("id"),
            actor_role=str(actor.get("role", "ADMIN_API_KEY")),
            action="ADMIN_DB_RELIABILITY_SCAN",
            resource_type="database_reliability",
            resource_id="sqlite_integrity_snapshot",
            outcome="SUCCESS" if outcome == "SUCCESS" else "SKIPPED",
            metadata={"started": bool(result.get("started")), "already_running": bool(result.get("already_running"))},
            correlation_id=corr_id,
        )
        return result

    @application.get("/admin/metrics")
    def admin_operational_metrics(
        request: Request,
        _actor: dict = Depends(make_permission_dependency(Permission.ADMIN_SECURITY_MANAGE, allow_admin_api_key=True)),
    ):
        limiter: RateLimiter | None = getattr(request.app.state, "rate_limiter", None)
        rl_status = limiter.get_runtime_status() if limiter is not None else {
            "backend": "unknown",
            "shared": False,
            "fallback_active": False,
        }
        return {
            "metrics": runtime_metrics.snapshot(),
            "caches": {
                "statistical_forecast": statistical_forecast_service.get_cache_stats(),
                "ml_predict": crop_model.predict_cache.get_stats(),
            },
            "rate_limiter": rl_status,
        }

    @application.get("/admin/governance/overview", dependencies=[Depends(rate_limit_admin_read)])
    def admin_governance_overview(
        request: Request,
        _actor: dict = Depends(make_permission_dependency(Permission.ADMIN_SECURITY_MANAGE, allow_admin_api_key=True)),
    ):
        limiter: RateLimiter | None = getattr(request.app.state, "rate_limiter", None)
        return admin_governance_service.get_governance_overview(
            rate_limiter=limiter,
            strict_env=is_strict_env(),
            production_config_status=get_production_config_status(),
            placeholder_admin_keys=PLACEHOLDER_ADMIN_KEYS,
            placeholder_secret_keys=PLACEHOLDER_SECRET_KEYS,
            db_reliability_snapshot=db_reliability_service.get_snapshot(),
        )

    @application.get("/admin/config/operational", dependencies=[Depends(rate_limit_admin_read)])
    def admin_operational_config(
        request: Request,
        _actor: dict = Depends(make_permission_dependency(Permission.ADMIN_SECURITY_MANAGE, allow_admin_api_key=True)),
    ):
        limiter: RateLimiter | None = getattr(request.app.state, "rate_limiter", None)
        return admin_governance_service.get_operational_config_summary(
            rate_limiter=limiter,
            strict_env=is_strict_env(),
            production_config_status=get_production_config_status(),
            placeholder_admin_keys=PLACEHOLDER_ADMIN_KEYS,
            placeholder_secret_keys=PLACEHOLDER_SECRET_KEYS,
        )

    @application.get("/admin/data-dictionary", dependencies=[Depends(rate_limit_admin_read)])
    def admin_data_dictionary(
        _actor: dict = Depends(make_permission_dependency(Permission.ADMIN_INGEST_SOURCE, allow_admin_api_key=True)),
    ):
        return admin_governance_service.get_data_dictionary()

    @application.get("/admin/quality/market-records", dependencies=[Depends(rate_limit_admin_read)])
    def admin_quality_market_records(
        record_type: Literal["quarantined", "rejected"] = Query("quarantined"),
        source_id: str = Query("", max_length=120),
        commodity: str = Query("", max_length=120),
        state: str = Query("", max_length=120),
        limit: int = Query(25, ge=1, le=100),
        offset: int = Query(0, ge=0),
        _actor: dict = Depends(make_permission_dependency(Permission.ADMIN_INGEST_SOURCE, allow_admin_api_key=True)),
    ):
        try:
            return admin_governance_service.list_market_quality_records(
                record_type=record_type,
                source_id=source_id or None,
                commodity=commodity or None,
                state=state or None,
                limit=limit,
                offset=offset,
            )
        except FileNotFoundError:
            raise HTTPException(status_code=503, detail="Verified market observation database is unavailable.")

    @application.get("/")
    def read_root():
        return {
            "status": "online",
            "version": crop_model.version,
            "training_source": crop_model.get_training_source(),
            "app": "AgroPulse AI Enterprise AgriTech Platform",
            "timestamp": time.time(),
        }

    @application.get("/health")
    def health_check(request: Request):
        db_status = probe_market_database(statistical_forecast_service.db_path)
        app_db_status = probe_app_database()
        cfg = get_production_config_status()
        model_loaded = crop_model.model is not None
        db_ready = db_status["database_ready"]
        app_db_ready = bool(app_db_status.get("ready"))
        limiter: RateLimiter | None = getattr(request.app.state, "rate_limiter", None)
        rl_status = limiter.get_runtime_status() if limiter is not None else {
            "backend": "memory",
            "shared": False,
            "scope": "process-local",
            "fallback_active": False,
        }
        rl_backend = str(rl_status["backend"])
        rl_shared = bool(rl_status["shared"])
        overall_status = "healthy" if (db_ready and app_db_ready and model_loaded) else "degraded"
        return {
            "status": overall_status,
            "app_ready": True,
            "database_ready": db_ready,
            "database_error": db_status["database_error"],
            "app_db_ready": app_db_ready,
            "forecast_service_ready": db_ready,
            "model_loaded": model_loaded,
            "model_version": crop_model.version,
            "training_source": crop_model.get_training_source(),
            "r2_score": crop_model.metadata.get("R2", 0.0),
            "config_valid": cfg["valid"],
            "dependencies": {
                "market_db": {
                    "status": "ok" if db_ready else "unavailable",
                    "required": True,
                    "journal_mode": db_status.get("journal_mode", "unknown"),
                },
                "app_db": {
                    "status": "ok" if app_db_ready else "unavailable",
                    "required": True,
                    "journal_mode": app_db_status.get("journal_mode", "unknown"),
                    "schema_version": app_db_status.get("schema_version", 0),
                },
                "ml_model": {
                    "status": "ok" if model_loaded else "unavailable",
                    "required": True,
                    "version": crop_model.version,
                },
                "rate_limiter": {
                    "backend": rl_backend,
                    "shared": rl_shared,
                    "scope": str(rl_status["scope"]),
                    "fallback_active": bool(rl_status.get("fallback_active", False)),
                    "required": bool(is_strict_env() and limiter is not None and limiter.config.multi_worker_expected),
                },
                "forecast_cache": {
                    "statistical": statistical_forecast_service.forecast_cache.get_stats(),
                    "ml_predict": crop_model.predict_cache.get_stats(),
                },
                "external_providers": {
                    "optional": True,
                    "status": "degraded_fallback_supported",
                },
                "db_integrity_snapshot": db_reliability_service.get_snapshot(),
            },
        }

    @application.get("/health/ready")
    async def readiness_check(request: Request):
        db_status = probe_market_database(statistical_forecast_service.db_path)
        app_db_status = probe_app_database()
        cfg = get_production_config_status()
        model_loaded = crop_model.model is not None
        db_ready = db_status["database_ready"]
        app_db_ready = bool(app_db_status.get("ready"))

        limiter: RateLimiter | None = getattr(request.app.state, "rate_limiter", None)
        redis_required = bool(
            limiter is not None
            and (limiter.config.backend == "redis" or (is_strict_env() and limiter.config.multi_worker_expected))
        )
        redis_ready = True
        if redis_required:
            redis_ready = bool(await limiter.ping_store()) if limiter is not None else False

        config_ok = cfg["valid"] if is_strict_env() else True
        ready = db_ready and app_db_ready and redis_ready and config_ok
        payload = {
            "status": "ready" if ready else "unavailable",
            "app_ready": True,
            "database_ready": db_ready,
            "database_error": db_status["database_error"],
            "app_db_ready": app_db_ready,
            "forecast_service_ready": db_ready,
            "model_loaded": model_loaded,
            "model_version": crop_model.version,
            "redis_ready": redis_ready if redis_required else None,
            "config_valid": config_ok,
            "checks": {
                "market_db": "ok" if db_ready else "unavailable",
                "app_db": "ok" if app_db_ready else "unavailable",
                "ml_model": "ok" if model_loaded else "unavailable",
                "rate_limiter_redis": ("ok" if redis_ready else "unavailable") if redis_required else "optional_local",
                "production_config": "ok" if config_ok else "invalid",
            },
        }
        return JSONResponse(status_code=200 if ready else 503, content=payload)

    @application.get("/model-info", response_model=ModelInfoResponse)
    def get_model_info():
        meta = crop_model.metadata or {}
        source = crop_model.get_training_source()
        provenance = crop_model.get_provenance(for_model_info=True)
        configured_key = os.getenv("ADMIN_API_KEY", "").strip()
        upload_auth_ok = bool(configured_key and configured_key.lower() not in PLACEHOLDER_ADMIN_KEYS)
        return ModelInfoResponse(
            version=str(meta.get("version", crop_model.version)),
            mae=float(meta.get("MAE", 0.0)),
            rmse=float(meta.get("RMSE", 0.0)),
            r2=float(meta.get("R2", 0.0)),
            samples=int(meta.get("samples", 1200)),
            last_updated=str(meta.get("last_updated", "")),
            features=crop_model.features,
            training_source=source,
            is_synthetic=bool(provenance["is_synthetic"]),
            data_classification=DataClassification(provenance["data_classification"]),
            provenance_status=str(provenance["provenance_status"]),
            is_verified_real_data=bool(provenance["is_verified_real_data"]),
            source_name=str(provenance["source_name"]),
            as_of_date=provenance["as_of_date"] if isinstance(provenance["as_of_date"], str) else None,
            model_updated_at=(
                str(provenance["model_updated_at"]) if provenance["model_updated_at"] else None
            ),
            disclaimer=str(provenance["disclaimer"]),
            upload_auth_configured=upload_auth_ok,
        )

    @application.post(
        "/predict",
        response_model=PredictionOutput,
        dependencies=[Depends(rate_limit_predict), Depends(predict_body_guard)],
    )
    async def predict_price(input_data: PredictionInput):
        """Predict crop price in INR/quintal using scaled RandomForest v2."""
        t0 = time.perf_counter()
        prev_hits = crop_model.predict_cache.get_stats()["hits"]
        try:
            prediction = crop_model.predict(
                rainfall=input_data.rainfall,
                temperature=input_data.temperature,
                demand=input_data.demand,
                region_id=input_data.region_id,
                crop_name=input_data.crop_name,
            )
            now_hits = crop_model.predict_cache.get_stats()["hits"]
            runtime_metrics.record_forecast_exec(
                "ml_predict",
                (time.perf_counter() - t0) * 1000.0,
                cache_hit=now_hits > prev_hits,
            )
            return PredictionOutput(**prediction, crop_name=input_data.crop_name)
        except Exception as e:
            logger.error(f"Prediction error: {e}")
            raise HTTPException(status_code=500, detail="Intelligence Engine Error")

    @application.get("/weather", response_model=WeatherData)
    async def get_weather(
        location: str = Query("Hyderabad", description="City or district name"),
        lat: Optional[float] = Query(None, ge=-90, le=90, description="Optional verified coordinate latitude"),
        lng: Optional[float] = Query(None, ge=-180, le=180, description="Optional verified coordinate longitude"),
        coordinate_source: Optional[str] = Query(None, description="Coordinate origin metadata (e.g. district_centroid)"),
    ):
        """Fetch 10-minute cached live weather & 7-day forecast intelligence."""
        try:
            data = await fetch_weather_data(
                location,
                lat=lat,
                lng=lng,
                coordinate_source=coordinate_source,
            )
            return WeatherData(**data)
        except Exception as e:
            logger.error(f"Weather fetch failure for {location}: {e}")
            raise HTTPException(status_code=500, detail=f"Weather data unavailable for '{location}'")

    @application.get("/weather/history", response_model=WeatherHistoryResponse)
    async def get_weather_history(
        market_id: str = Query(..., description="Exact canonical_market_id for NASA POWER historical observations"),
        date_from: Optional[str] = Query(None, description="Optional start date YYYY-MM-DD"),
        date_to: Optional[str] = Query(None, description="Optional end date YYYY-MM-DD"),
        limit: int = Query(365, ge=1, le=500),
        offset: int = Query(0, ge=0),
    ):
        """Return pivoted daily NASA POWER agroclimatology history strictly for the exact verified market_id."""
        try:
            result = external_data_repository.query_weather_history_series(
                market_id=market_id,
                date_from=date_from,
                date_to=date_to,
                limit=limit,
                offset=offset,
            )
            return WeatherHistoryResponse(**result)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except Exception as e:
            logger.error(f"Weather history failure for {market_id}: {e}")
            raise HTTPException(status_code=500, detail="Historical weather lookup failed")

    @application.get("/market-price", response_model=MarketPriceResponse)
    async def get_market_price(
        crop: str = Query("Rice", description="Crop name"),
        country: str = Query("India"),
        state: str = Query("Telangana"),
        district: str = Query("Hyderabad"),
        market: str = Query("Bowenpally Market"),
        canonical_market_id: Optional[str] = Query(None, description="Optional exact canonical_market_id filter"),
        variety: Optional[str] = Query(None, description="Optional exact variety filter"),
        grade: Optional[str] = Query(None, description="Optional exact grade filter"),
        date_from: Optional[str] = Query(None, description="Optional start date YYYY-MM-DD"),
        date_to: Optional[str] = Query(None, description="Optional end date YYYY-MM-DD"),
        limit: int = Query(500, ge=1, le=1000),
        offset: int = Query(0, ge=0),
        allow_state_aggregate: bool = Query(True),
        allow_synthetic_fallback: bool = Query(True),
    ):
        """Fetch verified local/historical/estimated market price or explicit synthetic demo fallback."""
        try:
            payload = market_price_service.get_market_price(
                crop=crop,
                country=country,
                state=state,
                district=district,
                market=market,
                canonical_market_id=canonical_market_id,
                variety=variety,
                grade=grade,
                date_from=date_from,
                date_to=date_to,
                limit=limit,
                offset=offset,
                allow_state_aggregate=allow_state_aggregate,
                allow_synthetic_fallback=allow_synthetic_fallback,
            )
            return MarketPriceResponse(**payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as e:
            logger.error(f"Market price resolution failure: {e}")
            raise HTTPException(status_code=500, detail="Market price calculation failed")

    @application.get("/market-data", response_model=MarketData)
    async def get_market_data(crop: str = "Wheat"):
        """Fetch aggregate 12-month market price metrics in INR/quintal."""
        base_price = get_crop_baseline(crop)
        rng = random.Random(crop.lower())
        months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        historical = [
            HistoricalPrice(
                month=m,
                price_inr=round(base_price * (1.0 + 0.08 * float(np.sin(idx / 2)) + rng.uniform(-0.04, 0.04)), 2),
            )
            for idx, m in enumerate(months)
        ]
        prices = [p.price_inr for p in historical]
        return MarketData(
            avg_price_inr=round(float(np.mean(prices)), 2),
            highest_price_inr=round(max(prices), 2),
            lowest_price_inr=round(min(prices), 2),
            volatility_index=round(float(np.std(prices)) / max(float(np.mean(prices)), 1.0), 2),
            demand_score=round(rng.uniform(5.8, 9.2), 2),
            monthly_trend=historical,
            data_classification=DataClassification.SYNTHETIC_DEMO_DATA,
            source_name="AgroPulse Formulaic Market Simulator",
            as_of_date=None,
            is_synthetic=True,
            disclaimer=SYNTHETIC_MARKET_DISCLAIMER,
        )

    @application.get("/sample-csv", response_class=PlainTextResponse)
    def download_sample_csv():
        """Return a ready-to-use CSV template for ML model retraining."""
        lines = ["rainfall,temperature,demand,region_id,price"]
        rng = random.Random(42)
        for _ in range(160):
            rain = round(rng.uniform(300, 2100), 1)
            temp = round(rng.uniform(13, 42), 1)
            dem = round(rng.uniform(1.5, 9.8), 2)
            reg = rng.randint(0, 5)
            price = round(
                max(950.0, 2350 + dem * 235 - 0.0012 * ((rain - 1050) ** 2) - 4.5 * ((temp - 25) ** 2) + reg * 110 + rng.uniform(-50, 50)),
                2,
            )
            lines.append(f"{rain},{temp},{dem},{reg},{price}")
        return PlainTextResponse(
            content="\n".join(lines),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=agropulse_sample_dataset.csv"},
        )

    @application.post(
        "/upload/preview",
        dependencies=[Depends(verify_admin_mutation_origin), Depends(rate_limit_upload)],
    )
    async def preview_upload_dataset(
        request: Request,
        file: UploadFile = File(...),
        actor: dict = Depends(require_admin_api_key),
    ):
        """Authenticated, non-mutating CSV schema & sample preview without model training."""
        corr_id = getattr(request.state, "correlation_id", "")
        max_bytes = get_max_upload_bytes()
        try:
            filename, raw_bytes = await _read_bounded_csv_bytes(request, file, max_bytes=max_bytes)
            preview = await asyncio.to_thread(
                admin_governance_service.preview_ml_csv_bytes,
                raw_bytes,
                filename=filename,
            )
        except HTTPException as exc:
            _safe_record_admin_audit(
                actor=actor,
                action="ADMIN_ML_UPLOAD_PREVIEW",
                resource_type="ml_model",
                resource_id=crop_model.version,
                outcome="FAILED",
                metadata={"status_code": exc.status_code, "reason": str(exc.detail)[:180]},
                correlation_id=corr_id,
            )
            raise
        except ValueError as exc:
            _safe_record_admin_audit(
                actor=actor,
                action="ADMIN_ML_UPLOAD_PREVIEW",
                resource_type="ml_model",
                resource_id=crop_model.version,
                outcome="FAILED",
                metadata={"status_code": 422, "reason": str(exc)[:180]},
                correlation_id=corr_id,
            )
            raise HTTPException(status_code=422, detail=str(exc))

        _safe_record_admin_audit(
            actor=actor,
            action="ADMIN_ML_UPLOAD_PREVIEW",
            resource_type="ml_model",
            resource_id=crop_model.version,
            outcome="SUCCESS",
            metadata={
                "filename": preview["filename"],
                "size_bytes": preview["size_bytes"],
                "sha256": preview["sha256"],
                "total_valid_rows": preview["total_valid_rows"],
            },
            correlation_id=corr_id,
        )
        return preview

    @application.post(
        "/upload",
        response_model=UploadResponse,
        dependencies=[Depends(verify_admin_mutation_origin), Depends(rate_limit_upload)],
    )
    async def upload_dataset(
        request: Request,
        file: UploadFile = File(...),
        expected_csv_sha256: Optional[str] = Query(
            None,
            max_length=64,
            description="Optional previewed CSV SHA-256 confirmation token",
        ),
        actor: dict = Depends(require_admin_api_key),
    ):
        """Authenticated, size-bounded, serialized CSV retraining endpoint with audit logging."""
        corr_id = getattr(request.state, "correlation_id", "")
        previous_version = str(crop_model.version)
        max_bytes = get_max_upload_bytes()
        raw_filename = os.path.basename(file.filename or "").strip()[:120]

        try:
            filename, raw_bytes = await _read_bounded_csv_bytes(request, file, max_bytes=max_bytes)
        except HTTPException as exc:
            _safe_record_admin_audit(
                actor=actor,
                action="ADMIN_ML_UPLOAD",
                resource_type="ml_model",
                resource_id=previous_version,
                outcome="FAILED",
                metadata={"filename": raw_filename, "status_code": exc.status_code, "reason": str(exc.detail)[:180]},
                correlation_id=corr_id,
            )
            raise

        file_sha256 = hashlib.sha256(raw_bytes).hexdigest()
        if expected_csv_sha256 is not None and expected_csv_sha256.strip():
            if not hmac.compare_digest(expected_csv_sha256.strip().lower(), file_sha256):
                _safe_record_admin_audit(
                    actor=actor,
                    action="ADMIN_ML_UPLOAD",
                    resource_type="ml_model",
                    resource_id=previous_version,
                    outcome="FAILED",
                    metadata={
                        "filename": filename[:120],
                        "size_bytes": len(raw_bytes),
                        "status_code": 409,
                        "reason": "preview_sha256_mismatch",
                    },
                    correlation_id=corr_id,
                )
                raise HTTPException(
                    status_code=409,
                    detail="Uploaded CSV does not match expected preview SHA-256 confirmation digest.",
                )

        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as tmp_file:
                tmp_path = tmp_file.name
                tmp_file.write(raw_bytes)
            success, result = await asyncio.to_thread(crop_model.train_on_csv, tmp_path)
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)

        if not success:
            _safe_record_admin_audit(
                actor=actor,
                action="ADMIN_ML_UPLOAD",
                resource_type="ml_model",
                resource_id=previous_version,
                outcome="FAILED",
                metadata={
                    "filename": filename[:120],
                    "size_bytes": len(raw_bytes),
                    "sha256": file_sha256,
                    "status_code": 422,
                    "reason": str(result)[:180],
                },
                correlation_id=corr_id,
            )
            raise HTTPException(status_code=422, detail=result)

        new_version = str(crop_model.version)
        _safe_record_admin_audit(
            actor=actor,
            action="ADMIN_ML_UPLOAD",
            resource_type="ml_model",
            resource_id=new_version,
            outcome="SUCCESS",
            metadata={
                "filename": filename[:120],
                "size_bytes": len(raw_bytes),
                "sha256": file_sha256,
                "previous_version": previous_version,
                "new_version": new_version,
                "training_source": crop_model.get_training_source(),
            },
            correlation_id=corr_id,
        )

        return UploadResponse(
            message=result,
            status="success",
            accuracy_metrics=crop_model.get_numeric_metrics(),
            model_version=new_version,
            training_source=crop_model.get_training_source(),
        )

    @application.get(
        "/advice",
        response_model=FarmingAdvice,
        dependencies=[Depends(rate_limit_advice)],
    )
    async def fetch_agri_advice(
        location: str = Query("Hyderabad", min_length=1, max_length=100, description="Location name"),
        demand_score: Optional[float] = Query(
            None,
            ge=0,
            le=10,
            description="Optional verified buyer demand score (0-10); omit when unavailable",
        ),
        trend: str = Query("Unavailable", max_length=40, description="Observed market price trend or Unavailable"),
        crop: Optional[str] = Query(None, max_length=80, description="Optional active crop filter"),
    ):
        """Fetch contextual weather, market, and bounded AI farming strategy."""
        weather = await fetch_weather_data(location)
        advice = get_farming_advice(weather, demand_score, trend, crop=crop)
        best_crop_fit = advice.get("best_crop")

        async def _safe_groq_advice() -> str:
            try:
                res = await asyncio.wait_for(
                    groq_service.get_farming_advice(weather, demand_score, trend, crop=crop, best_crop=best_crop_fit),
                    timeout=6.0,
                )
                if isinstance(res, str) and res.strip():
                    return res.strip()
            except Exception as exc:
                runtime_metrics.record_external_failure("groq")
                logger.warning(f"Groq advice boundary fallback triggered ({type(exc).__name__}).")
            return build_local_strategy(weather, demand_score, trend, crop=crop, best_crop=best_crop_fit)

        async def _safe_gemini_advice() -> str:
            try:
                res = await asyncio.wait_for(
                    gemini_service.get_farming_advice(weather, demand_score, trend, crop=crop, best_crop=best_crop_fit),
                    timeout=6.0,
                )
                if isinstance(res, str) and res.strip():
                    return res.strip()
            except Exception as exc:
                runtime_metrics.record_external_failure("gemini")
                logger.warning(f"Gemini advice boundary fallback triggered ({type(exc).__name__}).")
            return _local_agronomic_synthesis(weather, demand_score, trend, crop=crop, best_crop=best_crop_fit)

        ai_suggestion, gemini_suggestion = await asyncio.gather(_safe_groq_advice(), _safe_gemini_advice())

        return FarmingAdvice(
            **advice,
            ai_insight=ai_suggestion,
            gemini_insight=gemini_suggestion,
        )

    @application.post(
        "/chat",
        dependencies=[Depends(rate_limit_chat)],
    )
    async def chat_with_ai(request: Request):
        """Interactive agricultural advisor chat endpoint with guaranteed error boundary."""
        limiter: RateLimiter | None = getattr(request.app.state, "rate_limiter", None)
        max_body_bytes = limiter.config.max_chat_body_bytes if limiter is not None else DEFAULT_MAX_CHAT_BODY_BYTES
        max_msg_chars = limiter.config.max_chat_message_chars if limiter is not None else DEFAULT_MAX_CHAT_MESSAGE_CHARS

        body = await read_bounded_json_body(request, max_body_bytes)

        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="Request payload must be a JSON object")

        raw_msg = body.get("message")
        user_message = str(raw_msg or "").strip() if raw_msg is not None else ""
        if not user_message:
            raise HTTPException(status_code=400, detail="Message is required")
        if len(user_message) > max_msg_chars:
            raise HTTPException(
                status_code=400,
                detail=f"Message must not exceed {max_msg_chars} characters.",
            )

        crop_ctx = str(body["crop"]).strip() if body.get("crop") is not None else None
        loc_ctx = str(body["location"]).strip() if body.get("location") is not None else None
        if (crop_ctx and len(crop_ctx) > 120) or (loc_ctx and len(loc_ctx) > 120):
            raise HTTPException(status_code=400, detail="Context fields must not exceed 120 characters.")

        context = {
            "crop": crop_ctx or None,
            "location": loc_ctx or None,
        }

        provider = "rule_based_fallback"
        fallback_used = True
        response_text = ""

        try:
            if hasattr(groq_service, "chat_with_provider"):
                result = await asyncio.wait_for(
                    groq_service.chat_with_provider(user_message, context=context),
                    timeout=11.0,
                )
                if isinstance(result, tuple) and len(result) == 2:
                    response_text, provider = str(result[0] or "").strip(), str(result[1] or "rule_based_fallback")
                else:
                    response_text = str(result or "").strip()
            else:
                response_text = str(
                    await asyncio.wait_for(groq_service.chat(user_message, context=context), timeout=11.0) or ""
                ).strip()
            fallback_used = provider == "rule_based_fallback"
        except asyncio.TimeoutError:
            logger.warning("/chat provider orchestration timed out (11s); degrading to local fallback.")
        except Exception as exc:
            logger.warning(f"/chat provider exception safely caught ({type(exc).__name__}); degrading to local fallback.")

        if not response_text:
            provider = "rule_based_fallback"
            fallback_used = True
            try:
                response_text = str(groq_service._local_chat_reply(user_message, context) or "").strip()
            except Exception as exc:
                logger.error(f"/chat local fallback failed ({type(exc).__name__}).")
                raise HTTPException(
                    status_code=503,
                    detail="Agricultural advisor is temporarily unavailable. Please try again.",
                )

        if not response_text:
            raise HTTPException(
                status_code=503,
                detail="Agricultural advisor is temporarily unavailable. Please try again.",
            )

        return {
            "response": response_text,
            "provider": provider,
            "fallback_used": fallback_used,
        }

    @application.post(
        "/chat/grounded",
        response_model=GroundedChatResponse,
        dependencies=[Depends(rate_limit_chat)],
    )
    async def grounded_chat_with_ai(request: Request):
        """
        Phase 2 Stage 2.7 source-grounded agricultural assistant endpoint.
        Enforces strict opt-in consent scopes (all default False), separates verified data,
        user-entered/derived calculations, AI explanations, and unknown gaps, and isolates
        provider telemetry from agricultural evidence without persistence.
        """
        limiter: RateLimiter | None = getattr(request.app.state, "rate_limiter", None)
        max_body_bytes = limiter.config.max_chat_body_bytes if limiter is not None else DEFAULT_MAX_CHAT_BODY_BYTES
        max_msg_chars = limiter.config.max_chat_message_chars if limiter is not None else DEFAULT_MAX_CHAT_MESSAGE_CHARS

        body = await read_bounded_json_body(request, max_body_bytes)
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="Request payload must be a JSON object")

        raw_question = body.get("question")
        if isinstance(raw_question, str) and len(raw_question.strip()) > max_msg_chars:
            raise HTTPException(
                status_code=400,
                detail=f"Question must not exceed {max_msg_chars} characters.",
            )

        try:
            payload = GroundedChatRequest.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=json.loads(exc.json()))

        try:
            return await grounded_assistant_service.answer(payload)
        except Exception as exc:
            logger.error(f"/chat/grounded orchestration failed cleanly ({type(exc).__name__}).")
            raise HTTPException(
                status_code=503,
                detail="Grounded agricultural advisor is temporarily unavailable. Please try again.",
            )

    @application.get("/registry/summary")
    def get_registry_summary():
        """Inspect canonical crop/mandi taxonomy coverage and curated repository stats."""
        return {
            "crops": crop_registry.get_summary(),
            "mandis": mandi_registry.get_summary(),
            "repository": market_price_service.repository.get_stats(),
        }

    @application.get("/market/coverage")
    def get_market_coverage(
        crop: str = Query("", description="Optional crop filter for availability check"),
        state: str = Query("", description="Optional state filter for availability check"),
        district: str = Query("", description="Optional district filter for availability check"),
        market: str = Query("", description="Optional market filter for availability check"),
        check_date: str = Query("", description="Optional ISO YYYY-MM-DD date for completeness/availability check"),
    ):
        """Read-only curated SQLite historical coverage summary and missing-data diagnostics."""
        return market_price_service.repository.get_coverage_summary(
            crops=crop_registry,
            mandis=mandi_registry,
            crop=crop or None,
            state=state or None,
            district=district or None,
            market=market or None,
            check_date=check_date or None,
        )

    @application.get("/market/recommended-series")
    def get_recommended_market_series(
        crop: str = Query("", description="Optional crop name/ID to fetch top verified AGMARKNET market series"),
        limit: int = Query(8, ge=1, le=25),
    ):
        """Discover verified AGMARKNET crops and their top populated exact market series."""
        return market_price_service.repository.get_recommended_series(
            crops=crop_registry,
            crop=crop.strip() or None,
            limit=limit,
        )

    @application.get("/market/universal-coverage")
    def get_universal_crop_coverage():
        """Universal registry-driven crop coverage matrix covering all registered canonical crops."""
        return universal_crop_coverage_service.build_matrix()

    @application.get(
        "/markets/compare/commodities",
        response_model=ComparableCommodityListResponse,
        dependencies=[Depends(rate_limit_market_compare)],
    )
    def list_comparable_commodities(
        search: str = Query("", max_length=80, description="Optional commodity name or ID search"),
        min_markets: int = Query(2, ge=1, le=50, description="Minimum distinct markets observed"),
        limit: int = Query(60, ge=1, le=200),
    ):
        """List verified commodities observed across multiple AGMARKNET mandis."""
        try:
            return cross_mandi_service.list_comparable_commodities(
                search=search.strip() or None,
                min_markets=min_markets,
                limit=limit,
            )
        except FileNotFoundError:
            raise HTTPException(status_code=503, detail="Verified market observation database is unavailable.")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @application.get(
        "/markets/compare",
        response_model=CrossMandiComparisonResponse,
        dependencies=[Depends(rate_limit_market_compare)],
    )
    def compare_cross_mandi_prices(
        crop: str = Query(..., min_length=1, max_length=120, description="Canonical crop_id or commodity name"),
        variety: Optional[str] = Query(None, max_length=80, description="Optional exact crop variety"),
        grade: Optional[str] = Query(None, max_length=80, description="Optional exact crop grade"),
        state: Optional[str] = Query(None, max_length=80, description="Optional state filter"),
        district: Optional[str] = Query(None, max_length=80, description="Optional district filter"),
        market: Optional[str] = Query(None, max_length=80, description="Optional market substring filter"),
        date_from: Optional[str] = Query(None, max_length=16, description="Optional start date YYYY-MM-DD"),
        date_to: Optional[str] = Query(None, max_length=16, description="Optional end date YYYY-MM-DD"),
        freshness_days: int = Query(30, ge=1, le=1825, description="Observation freshness window in days"),
        max_pair_date_gap_days: int = Query(14, ge=0, le=90, description="Maximum date gap between paired markets"),
        limit_markets: int = Query(40, ge=2, le=100, description="Maximum comparable markets to return"),
        limit_opportunities: int = Query(25, ge=1, le=50, description="Maximum opportunity pairs to return"),
    ):
        """Compare real verified wholesale observations across comparable AGMARKNET mandis."""
        try:
            return cross_mandi_service.compare_markets(
                crop=crop,
                variety=variety,
                grade=grade,
                state=state,
                district=district,
                market=market,
                date_from=date_from,
                date_to=date_to,
                freshness_days=freshness_days,
                max_pair_date_gap_days=max_pair_date_gap_days,
                limit_markets=limit_markets,
                limit_opportunities=limit_opportunities,
            )
        except FileNotFoundError:
            raise HTTPException(status_code=503, detail="Verified market observation database is unavailable.")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @application.get(
        "/markets/compare/trends",
        response_model=MarketTrendsResponse,
        dependencies=[Depends(rate_limit_market_compare)],
    )
    def get_cross_mandi_trends(
        crop: str = Query(..., min_length=1, max_length=120, description="Canonical crop_id or commodity name"),
        variety: Optional[str] = Query(None, max_length=80),
        grade: Optional[str] = Query(None, max_length=80),
        state: Optional[str] = Query(None, max_length=80),
        market_keys: Optional[str] = Query(None, max_length=400, description="Comma-separated market keys"),
        date_from: Optional[str] = Query(None, max_length=16),
        date_to: Optional[str] = Query(None, max_length=16),
        freshness_days: int = Query(90, ge=1, le=1825),
        limit_markets: int = Query(5, ge=1, le=10),
    ):
        """Return historical price trend curves for comparable mandis."""
        keys = [k.strip() for k in market_keys.split(",") if k.strip()] if market_keys else None
        try:
            return cross_mandi_service.get_market_trends(
                crop=crop,
                variety=variety,
                grade=grade,
                state=state,
                market_keys=keys,
                date_from=date_from,
                date_to=date_to,
                freshness_days=freshness_days,
                limit_markets=limit_markets,
            )
        except FileNotFoundError:
            raise HTTPException(status_code=503, detail="Verified market observation database is unavailable.")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @application.get("/geo/hierarchy")
    def get_global_geography_hierarchy():
        """Global sovereign country, flexible administrative level, electoral separation, and market geo snapshot."""
        return global_geo_registry.get_full_geo_snapshot()

    @application.get("/geo/countries")
    def list_geo_countries(
        sovereignty_class: str = Query("", description="Optional sovereignty classification filter"),
        verification_status: str = Query("", description="Optional verification status filter"),
        search: str = Query("", description="Optional country name or ISO code search"),
        limit: int = Query(50, ge=1, le=300),
        offset: int = Query(0, ge=0),
    ):
        """Paginated ISO 3166 country & dependent territory registry."""
        return geo_and_crop_store.query_countries(
            sovereignty_class=sovereignty_class.strip() or None,
            verification_status=verification_status.strip() or None,
            search=search.strip() or None,
            limit=limit,
            offset=offset,
        )

    @application.get("/geo/administrative-units")
    def list_geo_administrative_units(
        country_iso2: str = Query("", description="Optional ISO2 country filter (e.g. IN)"),
        level_order: int = Query(0, ge=0, le=10, description="Optional level depth (1..6)"),
        level_code: str = Query("", description="Optional level code (state_ut, district, subdistrict, block, village, urban_local_body, gram_panchayat, ward)"),
        parent_area_id: str = Query("", description="Optional parent area_id"),
        boundary_available: str = Query("", description="Optional true/false filter for linked validated boundary polygon"),
        search: str = Query("", description="Optional name or LGD code search"),
        limit: int = Query(50, ge=1, le=500),
        offset: int = Query(0, ge=0),
    ):
        """Paginated flexible-depth administrative hierarchy registry."""
        b_avail = None
        if boundary_available.strip().lower() == "true":
            b_avail = True
        elif boundary_available.strip().lower() == "false":
            b_avail = False
        return geo_and_crop_store.query_administrative_units(
            country_iso2=country_iso2.strip() or None,
            level_order=level_order if level_order > 0 else None,
            level_code=level_code.strip() or None,
            parent_area_id=parent_area_id.strip() or None,
            boundary_available=b_avail,
            search=search.strip() or None,
            limit=limit,
            offset=offset,
        )

    @application.get("/geo/boundaries")
    def list_geo_boundaries(
        country_iso2: str = Query("", description="Optional ISO2 country filter (e.g. IN, US)"),
        adm_level: str = Query("", description="Optional ADM0, ADM1, ADM2, ADM3 filter"),
        area_id: str = Query("", description="Optional linked admin_areas.area_id filter"),
        geom_id: str = Query("", description="Optional exact geom_id lookup"),
        search: str = Query("", description="Optional boundary feature_name substring search"),
        bbox: str = Query("", description="Optional bounding box 'min_lng,min_lat,max_lng,max_lat'"),
        valid_only: bool = Query(True, description="Filter to validated geometries only"),
        include_geometry: bool = Query(False, description="Include raw GeoJSON polygon coordinates (omitted by default)"),
        limit: int = Query(50, ge=1, le=300),
        offset: int = Query(0, ge=0),
    ):
        """Paginated validated boundary geometries (large GeoJSON blobs omitted by default)."""
        parsed_bbox = None
        if bbox.strip():
            parts = [p.strip() for p in bbox.split(",")]
            if len(parts) != 4:
                raise HTTPException(status_code=400, detail="bbox must contain 4 comma-separated floats: min_lng,min_lat,max_lng,max_lat")
            try:
                min_lng, min_lat, max_lng, max_lat = (float(p) for p in parts)
            except ValueError:
                raise HTTPException(status_code=400, detail="bbox coordinates must be numeric.")
            if min_lng >= max_lng or min_lat >= max_lat:
                raise HTTPException(status_code=400, detail="bbox requires min_lng < max_lng and min_lat < max_lat.")
            parsed_bbox = (min_lng, min_lat, max_lng, max_lat)

        return geo_and_crop_store.query_boundaries(
            country_iso2=country_iso2.strip() or None,
            adm_level=adm_level.strip() or None,
            area_id=area_id.strip() or None,
            geom_id=geom_id.strip() or None,
            search=search.strip() or None,
            bbox=parsed_bbox,
            valid_only=valid_only,
            include_geometry=include_geometry,
            limit=limit,
            offset=offset,
        )

    @application.get("/geo/admin-levels")
    def get_country_admin_level_summary(
        country_iso2: str = Query(..., min_length=2, max_length=2, description="ISO 3166-1 alpha-2 country code"),
    ):
        """Return actual imported administrative depth levels & schema definitions for a country."""
        return geo_and_crop_store.query_admin_level_summary(country_iso2=country_iso2.strip())

    @application.get("/geo/area-relationships")
    def get_admin_area_relationships(
        area_id: str = Query(..., min_length=1, description="Administrative area_id to inspect cross-hierarchy links"),
    ):
        """Return village->GP and cross-district block/DP relationships for an admin unit."""
        return geo_and_crop_store.query_area_relationships(area_id=area_id.strip())

    @application.get("/geo/coverage-stages")
    def list_geo_country_coverage_stages(
        highest_stage: str = Query("", description="Optional filter by highest achieved stage"),
        country_iso2: str = Query("", description="Optional ISO2 country filter"),
        limit: int = Query(50, ge=1, le=300),
        offset: int = Query(0, ge=0),
    ):
        """Paginated 8-stage country geography coverage matrix across all 252 ISO countries/territories."""
        return geo_and_crop_store.query_coverage_stages(
            highest_stage=highest_stage.strip() or None,
            country_iso2=country_iso2.strip() or None,
            limit=limit,
            offset=offset,
        )

    @application.get("/geo/spatial-links")
    def list_geo_spatial_relationships(
        source_entity_type: str = Query("", description="Optional agricultural_market, admin_area, crop_region"),
        source_entity_id: str = Query("", description="Optional entity ID filter"),
        target_entity_type: str = Query("", description="Optional admin_area, boundary_geometry, agro_climatic_zone, weather_station"),
        relationship_type: str = Query("", description="Optional contained_in_polygon, located_in_admin_area, belongs_to_agro_climatic_zone, etc."),
        geometry_verified: str = Query("", description="Optional true/false filter for polygon-verified spatial relationships"),
        limit: int = Query(50, ge=1, le=500),
        offset: int = Query(0, ge=0),
    ):
        """Paginated spatial relationships linking markets, admin areas, polygons, ACZs, weather anchors, and crops."""
        g_ver = None
        if geometry_verified.strip().lower() == "true":
            g_ver = True
        elif geometry_verified.strip().lower() == "false":
            g_ver = False
        return geo_and_crop_store.query_spatial_relationships(
            source_entity_type=source_entity_type.strip() or None,
            source_entity_id=source_entity_id.strip() or None,
            target_entity_type=target_entity_type.strip() or None,
            relationship_type=relationship_type.strip() or None,
            geometry_verified=g_ver,
            limit=limit,
            offset=offset,
        )

    @application.get("/geo/coverage")
    def get_geo_crop_coverage(
        country_iso2: str = Query("", description="Optional ISO2 country filter"),
        admin_level_1: str = Query("", description="Optional State/Province filter"),
        crop_id: str = Query("", description="Optional canonical crop_id filter"),
        limit: int = Query(50, ge=1, le=500),
        offset: int = Query(0, ge=0),
    ):
        """Unified Country -> Admin Area -> Crop -> Market -> Date coverage matrix."""
        return global_geo_registry.build_unified_geo_crop_coverage(
            country_iso2=country_iso2.strip() or None,
            admin_level_1=admin_level_1.strip() or None,
            crop_id=crop_id.strip() or None,
            limit=limit,
            offset=offset,
        )

    @application.get("/geo/electoral")
    def list_geo_electoral_constituencies(
        country_iso2: str = Query("", description="Optional ISO2 country filter"),
        state_name: str = Query("", description="Optional state/province name filter"),
        constituency_type: str = Query("", description="Optional parliamentary or assembly filter"),
        limit: int = Query(50, ge=1, le=500),
        offset: int = Query(0, ge=0),
    ):
        """Paginated isolated electoral constituencies registry (never merged with administrative districts)."""
        return geo_and_crop_store.query_electoral(
            country_iso2=country_iso2.strip() or None,
            state_name=state_name.strip() or None,
            constituency_type=constituency_type.strip() or None,
            limit=limit,
            offset=offset,
        )

    @application.get("/geo/markets")
    def list_geo_markets(
        country_iso2: str = Query("", description="Optional ISO2 country filter"),
        admin_level_1: str = Query("", description="Optional state/province filter"),
        admin_level_2: str = Query("", description="Optional district/county filter"),
        admin_area_id: str = Query("", description="Optional linked LGD/seed admin_area_id filter"),
        crop_id: str = Query("", description="Optional canonical crop_id observed at market"),
        has_coordinates: str = Query("", description="Optional true/false filter for verified coordinates"),
        verification_status: str = Query("", description="Optional VERIFIED/PARTIALLY_VERIFIED filter"),
        search: str = Query("", description="Optional market, district, or state search"),
        bbox: str = Query("", description="Optional bounding box 'min_lng,min_lat,max_lng,max_lat'"),
        limit: int = Query(50, ge=1, le=500),
        offset: int = Query(0, ge=0),
    ):
        """Paginated agricultural markets & mandis linked safely to administrative districts."""
        has_coords = None
        if has_coordinates.strip().lower() == "true":
            has_coords = True
        elif has_coordinates.strip().lower() == "false":
            has_coords = False
        parsed_bbox = None
        if bbox.strip():
            parts = [p.strip() for p in bbox.split(",")]
            if len(parts) != 4:
                raise HTTPException(status_code=400, detail="bbox must contain 4 comma-separated floats.")
            try:
                min_lng, min_lat, max_lng, max_lat = (float(p) for p in parts)
            except ValueError:
                raise HTTPException(status_code=400, detail="bbox coordinates must be numeric.")
            if min_lng >= max_lng or min_lat >= max_lat:
                raise HTTPException(status_code=400, detail="bbox requires min_lng < max_lng and min_lat < max_lat.")
            parsed_bbox = (min_lng, min_lat, max_lng, max_lat)

        return geo_and_crop_store.query_markets(
            country_iso2=country_iso2.strip() or None,
            admin_level_1=admin_level_1.strip() or None,
            admin_level_2=admin_level_2.strip() or None,
            admin_area_id=admin_area_id.strip() or None,
            crop_id=crop_id.strip() or None,
            has_coordinates=has_coords,
            verification_status=verification_status.strip() or None,
            search=search.strip() or None,
            bbox=parsed_bbox,
            limit=limit,
            offset=offset,
        )

    # -------------------------------------------------------------------------
    # P1.6 Verified Market Geospatial Intelligence & Controlled Enrichment APIs
    # -------------------------------------------------------------------------

    def _parse_bbox_param(bbox: str) -> Optional[tuple[float, float, float, float]]:
        if not bbox.strip():
            return None
        parts = [p.strip() for p in bbox.split(",")]
        if len(parts) != 4:
            raise HTTPException(status_code=400, detail="bbox must contain 4 comma-separated floats.")
        try:
            min_lng, min_lat, max_lng, max_lat = (float(p) for p in parts)
        except ValueError:
            raise HTTPException(status_code=400, detail="bbox coordinates must be numeric.")
        if min_lng >= max_lng or min_lat >= max_lat:
            raise HTTPException(status_code=400, detail="bbox requires min_lng < max_lng and min_lat < max_lat.")
        return (min_lng, min_lat, max_lng, max_lat)

    @application.get("/geo/markets/coverage")
    def read_geo_market_coverage_dashboard():
        """Dynamic coordinate coverage, verification statuses, India/Global split, and quality summary."""
        return _get_geospatial_intel_service().get_coverage_summary()

    @application.get("/geo/markets/verified")
    def read_verified_geo_markets(
        country_iso2: str = Query("", description="Optional ISO2 country filter"),
        admin_level_1: str = Query("", description="Optional state/province filter"),
        admin_level_2: str = Query("", description="Optional district filter"),
        crop_id: str = Query("", description="Optional canonical crop_id filter"),
        coord_status: str = Query("", description="VERIFIED | CANDIDATE | UNVERIFIED | CONFLICTED | UNLOCATED | PIN_ELIGIBLE"),
        verified_only: bool = Query(False, description="When true, returns only VERIFIED market-point pins"),
        include_centroid_references: bool = Query(False, description="Include district centroids as non-verified reference coords"),
        search: str = Query("", description="Search market, district, or state"),
        bbox: str = Query("", description="Optional bounding box 'min_lng,min_lat,max_lng,max_lat'"),
        limit: int = Query(50, ge=1, le=500),
        offset: int = Query(0, ge=0),
    ):
        """Paginated geospatial markets enriched with verification provenance and latest observations."""
        parsed_bbox = _parse_bbox_param(bbox)
        return _get_geospatial_intel_service().query_verified_markets(
            country_iso2=country_iso2.strip() or None,
            admin_level_1=admin_level_1.strip() or None,
            admin_level_2=admin_level_2.strip() or None,
            crop_id=crop_id.strip() or None,
            coord_status=coord_status.strip() or None,
            verified_only=verified_only,
            include_centroid_references=include_centroid_references,
            search=search.strip() or None,
            bbox=parsed_bbox,
            limit=limit,
            offset=offset,
        )

    @application.get("/geo/markets/quality-issues")
    def read_geo_quality_issues(
        issue_type: str = Query("", description="Optional issue category filter"),
        state: str = Query("", description="Optional state filter"),
        search: str = Query("", description="Search market, district, or detail"),
        limit: int = Query(50, ge=1, le=500),
        offset: int = Query(0, ge=0),
    ):
        """Paginated market data quality issues (duplicates, state-only links, unlocated, conflicts)."""
        return _get_geospatial_intel_service().list_quality_issues(
            issue_type=issue_type.strip() or None,
            state=state.strip() or None,
            search=search.strip() or None,
            limit=limit,
            offset=offset,
        )

    @application.get("/geo/markets/compare-distance")
    def compare_geo_market_distance(
        origin_market_id: str = Query(..., min_length=2),
        destination_market_id: str = Query(..., min_length=2),
    ):
        """Calculate straight-line Haversine distance ONLY when both markets have VERIFIED point coordinates."""
        try:
            return _get_geospatial_intel_service().compare_two_markets_distance(
                origin_market_id.strip(),
                destination_market_id.strip(),
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @application.get("/geo/markets/{market_id}/provenance")
    def read_geo_market_provenance(market_id: str):
        """Full market verification provenance, latest price observations, and comparable verified markets."""
        try:
            return _get_geospatial_intel_service().get_market_provenance(market_id)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @application.get("/geo/enrichment/batches", dependencies=[Depends(rate_limit_admin_read)])
    def list_geo_enrichment_batches(
        limit: int = Query(25, ge=1, le=100),
        user: dict = Depends(make_permission_dependency(Permission.ADMIN_INGEST_SOURCE)),
    ):
        _ = user
        return {"batches": _get_geospatial_intel_service().list_batches(limit=limit)}

    @application.get("/geo/enrichment/batches/{batch_id}", dependencies=[Depends(rate_limit_admin_read)])
    def get_geo_enrichment_batch(
        batch_id: str,
        user: dict = Depends(make_permission_dependency(Permission.ADMIN_INGEST_SOURCE)),
    ):
        _ = user
        try:
            return _get_geospatial_intel_service().get_batch(batch_id)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @application.post(
        "/geo/enrichment/dry-run",
        status_code=201,
        dependencies=[Depends(verify_admin_mutation_origin), Depends(rate_limit_admin_mutation)],
    )
    def stage_geo_enrichment_dry_run(
        payload: EnrichmentDryRunRequest,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.ADMIN_INGEST_SOURCE)),
    ):
        corr_id = getattr(request.state, "correlation_id", "")
        svc = _get_geospatial_intel_service()
        try:
            batch = svc.stage_dry_run_batch(actor_user_id=user["id"], req=payload)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="GEO_ENRICHMENT_DRY_RUN",
            resource_type="geo_enrichment_batch",
            resource_id=batch["id"],
            outcome="SUCCESS",
            metadata={"source_name": payload.source_name, "row_count": len(payload.rows)},
            correlation_id=corr_id,
        )
        return batch

    @application.post(
        "/geo/enrichment/dry-run-csv",
        status_code=201,
        dependencies=[Depends(verify_admin_mutation_origin), Depends(rate_limit_admin_mutation)],
    )
    async def stage_geo_enrichment_csv_dry_run(
        request: Request,
        file: UploadFile = File(...),
        source_name: str = Query(..., min_length=2, max_length=160),
        source_reference: str = Query("", max_length=300),
        verification_method: str = Query("ADMIN_CSV_IMPORT", min_length=2, max_length=80),
        notes: str = Query("", max_length=300),
        user: dict = Depends(make_permission_dependency(Permission.ADMIN_INGEST_SOURCE)),
    ):
        _, raw = await _read_bounded_csv_bytes(
            request,
            file,
            max_bytes=GEO_MAX_CSV_BYTES,
            bad_ext_detail="Only .csv files are accepted for coordinate enrichment staging.",
        )
        corr_id = getattr(request.state, "correlation_id", "")
        svc = _get_geospatial_intel_service()
        try:
            rows = svc.parse_csv_enrichment_rows(raw)
            req = EnrichmentDryRunRequest(
                source_name=source_name,
                source_reference=source_reference,
                verification_method=verification_method,
                notes=notes,
                rows=rows,
            )
            batch = svc.stage_dry_run_batch(actor_user_id=user["id"], req=req)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="GEO_ENRICHMENT_CSV_DRY_RUN",
            resource_type="geo_enrichment_batch",
            resource_id=batch["id"],
            outcome="SUCCESS",
            metadata={"source_name": req.source_name, "row_count": len(rows)},
            correlation_id=corr_id,
        )
        return batch

    @application.post(
        "/geo/enrichment/batches/{batch_id}/approve",
        dependencies=[Depends(verify_admin_mutation_origin), Depends(rate_limit_admin_mutation)],
    )
    def approve_geo_enrichment_batch(
        batch_id: str,
        request: Request,
        payload: Optional[EnrichmentActionRequest] = Body(default=None),
        user: dict = Depends(make_permission_dependency(Permission.ADMIN_INGEST_SOURCE)),
    ):
        corr_id = getattr(request.state, "correlation_id", "")
        svc = _get_geospatial_intel_service()
        try:
            result = svc.approve_batch(
                batch_id,
                admin_user_id=user["id"],
                notes=payload.notes if payload else "",
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="GEO_ENRICHMENT_APPROVE",
            resource_type="geo_enrichment_batch",
            resource_id=batch_id,
            outcome="SUCCESS",
            metadata={"counts": result["counts"]},
            correlation_id=corr_id,
        )
        return result

    @application.post(
        "/geo/enrichment/batches/{batch_id}/rollback",
        dependencies=[Depends(verify_admin_mutation_origin), Depends(rate_limit_admin_mutation)],
    )
    def rollback_geo_enrichment_batch(
        batch_id: str,
        request: Request,
        payload: Optional[EnrichmentActionRequest] = Body(default=None),
        user: dict = Depends(make_permission_dependency(Permission.ADMIN_INGEST_SOURCE)),
    ):
        corr_id = getattr(request.state, "correlation_id", "")
        svc = _get_geospatial_intel_service()
        try:
            result = svc.rollback_batch(
                batch_id,
                admin_user_id=user["id"],
                notes=payload.notes if payload else "",
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="GEO_ENRICHMENT_ROLLBACK",
            resource_type="geo_enrichment_batch",
            resource_id=batch_id,
            outcome="SUCCESS",
            metadata={"counts": result["counts"]},
            correlation_id=corr_id,
        )
        return result

    # -------------------------------------------------------------------------
    # P1.7 Trusted Source Acquisition, Identity Review Queue & Analytics APIs
    # -------------------------------------------------------------------------

    @application.get("/geo/sources/catalog")
    def read_geo_source_catalog():
        """Trusted geospatial and agricultural market source assessment catalog."""
        return {"sources": _get_market_acquisition_service().list_sources()}

    @application.get("/geo/markets/analytics")
    def read_geo_market_analytics():
        """Dynamic visualization analytics for verified coverage, states, sources, review & batches."""
        return _get_market_acquisition_service().get_acquisition_analytics()

    @application.get("/geo/reconciliation/review-queue", dependencies=[Depends(rate_limit_admin_read)])
    def list_market_identity_review_queue(
        resolution_status: str = Query(""),
        match_classification: str = Query(""),
        pilot_state: str = Query(""),
        pilot_district: str = Query(""),
        search: str = Query(""),
        rejection_category: str = Query(""),
        assigned_to_user_id: str = Query(""),
        priority_tier: str = Query(""),
        sort_by: str = Query("created_desc"),
        limit: int = Query(50, ge=1, le=200),
        offset: int = Query(0, ge=0),
        user: dict = Depends(make_permission_dependency(Permission.ADMIN_INGEST_SOURCE)),
    ):
        _ = user
        return _get_market_acquisition_service().list_review_queue(
            resolution_status=resolution_status.strip() or None,
            match_classification=match_classification.strip() or None,
            pilot_state=pilot_state.strip() or None,
            pilot_district=pilot_district.strip() or None,
            search=search.strip() or None,
            rejection_category=rejection_category.strip() or None,
            assigned_to_user_id=assigned_to_user_id.strip() or None,
            priority_tier=priority_tier.strip() or None,
            sort_by=sort_by.strip() or "created_desc",
            limit=limit,
            offset=offset,
        )

    @application.get("/geo/reconciliation/review-queue/{review_id}/context", dependencies=[Depends(rate_limit_admin_read)])
    def get_market_identity_review_context(
        review_id: str,
        user: dict = Depends(make_permission_dependency(Permission.ADMIN_INGEST_SOURCE)),
    ):
        _ = user
        try:
            return _get_market_acquisition_service().get_review_item_context(review_id)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @application.post(
        "/geo/reconciliation/review-queue/{review_id}/assign",
        dependencies=[Depends(verify_admin_mutation_origin), Depends(rate_limit_admin_mutation)],
    )
    def assign_market_identity_review_item(
        review_id: str,
        payload: ReviewAssignmentRequest,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.ADMIN_INGEST_SOURCE)),
    ):
        corr_id = getattr(request.state, "correlation_id", "")
        svc = _get_market_acquisition_service()
        try:
            updated = svc.assign_review_item(review_id, admin_user_id=user["id"], req=payload)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ReviewConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="GEO_IDENTITY_REVIEW_ASSIGN",
            resource_type="market_identity_review_queue",
            resource_id=review_id,
            outcome="SUCCESS",
            metadata={"assigned_to_user_id": payload.assigned_to_user_id or "", "priority_tier": payload.priority_tier or ""},
            correlation_id=corr_id,
        )
        return updated

    @application.post(
        "/geo/reconciliation/review-queue/{review_id}/resolve",
        dependencies=[Depends(verify_admin_mutation_origin), Depends(rate_limit_admin_mutation)],
    )
    def resolve_market_identity_review_item(
        review_id: str,
        payload: ReviewResolutionRequest,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.ADMIN_INGEST_SOURCE)),
    ):
        corr_id = getattr(request.state, "correlation_id", "")
        svc = _get_market_acquisition_service()
        try:
            updated = svc.resolve_review_item(review_id, admin_user_id=user["id"], req=payload)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ReviewConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="GEO_IDENTITY_REVIEW_RESOLVE",
            resource_type="market_identity_review_queue",
            resource_id=review_id,
            outcome="SUCCESS",
            metadata={
                "resolution_status": payload.resolution_status,
                "matched_market_id": payload.matched_market_id,
                "applied_batch_id": updated.get("applied_batch_id", ""),
                "operation_id": updated.get("operation_id", ""),
                "resolution_id": updated.get("resolution_id", ""),
            },
            correlation_id=corr_id,
        )
        return updated

    @application.post(
        "/geo/reconciliation/review-queue/{review_id}/rollback",
        dependencies=[Depends(verify_admin_mutation_origin), Depends(rate_limit_admin_mutation)],
    )
    def rollback_market_identity_review_item(
        review_id: str,
        payload: ReviewRollbackRequest,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.ADMIN_INGEST_SOURCE)),
    ):
        corr_id = getattr(request.state, "correlation_id", "")
        svc = _get_market_acquisition_service()
        try:
            updated = svc.rollback_review_item(review_id, admin_user_id=user["id"], req=payload)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ReviewConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="GEO_IDENTITY_REVIEW_ROLLBACK",
            resource_type="market_identity_review_queue",
            resource_id=review_id,
            outcome="SUCCESS",
            metadata={
                "rolled_back_resolution_id": updated.get("rolled_back_resolution_id", ""),
                "rollback_event_id": updated.get("rollback_event_id", ""),
            },
            correlation_id=corr_id,
        )
        return updated

    @application.get("/geo/reconciliation/review-history", dependencies=[Depends(rate_limit_admin_read)])
    def list_market_identity_review_history(
        review_id: str = Query(""),
        actor_user_id: str = Query(""),
        action_type: str = Query(""),
        limit: int = Query(50, ge=1, le=200),
        offset: int = Query(0, ge=0),
        user: dict = Depends(make_permission_dependency(Permission.ADMIN_INGEST_SOURCE)),
    ):
        _ = user
        return _get_market_acquisition_service().list_review_history(
            review_id=review_id.strip() or None,
            actor_user_id=actor_user_id.strip() or None,
            action_type=action_type.strip() or None,
            limit=limit,
            offset=offset,
        )

    @application.get("/geo/acquisition/pilots", dependencies=[Depends(rate_limit_admin_read)])
    def list_geo_acquisition_pilots(
        limit: int = Query(10, ge=1, le=50),
        user: dict = Depends(make_permission_dependency(Permission.ADMIN_INGEST_SOURCE)),
    ):
        _ = user
        return {"pilots": _get_market_acquisition_service().list_pilot_runs(limit=limit)}

    @application.post(
        "/geo/acquisition/pilot-run",
        status_code=201,
        dependencies=[Depends(verify_admin_mutation_origin), Depends(rate_limit_admin_mutation)],
    )
    def run_geo_acquisition_pilot(
        payload: PilotRunRequest,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.ADMIN_INGEST_SOURCE)),
    ):
        corr_id = getattr(request.state, "correlation_id", "")
        svc = _get_market_acquisition_service()
        default_gpkg = Path(__file__).resolve().parent / "data" / "geo" / "bhuvan_mandis_2026_12.gpkg.zip"
        target_path = Path(payload.dataset_path) if payload.dataset_path.strip() else default_gpkg
        try:
            records = svc.load_bhuvan_gpkg_records(target_path)
            summary = svc.run_pilot_reconciliation(
                actor_user_id=user["id"],
                source_id=payload.source_id,
                pilot_states=payload.pilot_states,
                external_records=records,
                source_reference=BHUVAN_GPKG_URL,
                stage_exact_matches=payload.stage_exact_matches,
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="GEO_ACQUISITION_PILOT_RUN",
            resource_type="geo_pilot_run",
            resource_id=summary["pilot_id"],
            outcome="SUCCESS",
            metadata={"totals": summary["totals"], "staged_batch_id": summary["staged_batch_id"]},
            correlation_id=corr_id,
        )
        return summary

    @application.get("/market/observations")
    def list_verified_market_observations(
        crop_id: str = Query("", description="Optional canonical crop_id or commodity filter"),
        canonical_crop_id: Optional[str] = Query(None, description="Optional exact canonical_crop_id filter"),
        state: str = Query("", description="Optional state filter"),
        district: str = Query("", description="Optional district filter"),
        market: str = Query("", description="Optional market name filter"),
        canonical_market_id: str = Query("", description="Optional canonical_market_id filter"),
        variety: Optional[str] = Query(None, description="Optional exact variety filter"),
        grade: Optional[str] = Query(None, description="Optional exact grade filter"),
        date_from: str = Query("", description="Optional start date YYYY-MM-DD"),
        date_to: str = Query("", description="Optional end date YYYY-MM-DD"),
        limit: int = Query(50, ge=1, le=200),
        offset: int = Query(0, ge=0),
    ):
        """Paginated genuine verified AGMARKNET observations with explicit provenance metadata."""
        return market_price_service.repository.query_observations(
            crop_id=crop_id.strip() or None,
            canonical_crop_id=canonical_crop_id.strip() if canonical_crop_id is not None and canonical_crop_id.strip() else None,
            state=state.strip() or None,
            district=district.strip() or None,
            market=market.strip() or None,
            canonical_market_id=canonical_market_id.strip() or None,
            variety=variety,
            grade=grade,
            date_from=date_from.strip() or None,
            date_to=date_to.strip() or None,
            limit=limit,
            offset=offset,
        )

    @application.get("/crops/registry")
    def list_canonical_crops_registry(
        category: str = Query("", description="Optional crop category filter"),
        mapping_status: str = Query("", description="Optional verified, needs_review, or unmapped filter"),
        classification: str = Query("", description="Optional VERIFIED_CROP, NEEDS_REVIEW, or UNKNOWN filter"),
        search: str = Query("", description="Optional name or alias substring search"),
        limit: int = Query(50, ge=1, le=300),
        offset: int = Query(0, ge=0),
    ):
        """Paginated universal canonical crop registry covering all 198+ crops."""
        items = [c.to_dict() for c in crop_registry.get_all_crops()]
        if category.strip():
            cat_l = category.strip().lower()
            items = [i for i in items if i["category"].lower() == cat_l]
        if mapping_status.strip():
            ms_l = mapping_status.strip().lower()
            items = [i for i in items if i["mapping_status"].lower() == ms_l]
        if classification.strip():
            cl_u = classification.strip().upper()
            items = [i for i in items if i["classification"].upper() == cl_u]
        if search.strip():
            q = search.strip().lower()
            items = [
                i
                for i in items
                if q in i["display_name"].lower()
                or q in i["crop_id"].lower()
                or any(q in a.lower() for a in i["aliases"])
                or any(q in a.lower() for a in i["official_agmarknet_names"])
            ]
        return {
            "total": len(items),
            "limit": limit,
            "offset": offset,
            "summary": crop_registry.get_summary(),
            "items": items[offset : offset + limit],
        }

    @application.get("/crops/discovery")
    def get_crop_discovery_queue():
        """Read-only repeatable discovery audit across SQLite source commodities and review queue."""
        return crop_discovery_service.scan_sqlite_commodities(persist=False)

    @application.post(
        "/admin/ingest/data-gov",
        dependencies=[Depends(verify_admin_mutation_origin), Depends(rate_limit_admin_mutation)],
    )
    async def trigger_data_gov_ingest(
        request: Request,
        resource_id: str = Query(DATA_GOV_RESOURCE_DAILY, description="data.gov.in AGMARKNET resource UUID"),
        max_records: int = Query(100, ge=1, le=1000, description="Maximum records to fetch in one bounded run"),
        offset: int = Query(0, ge=0),
        state: str = Query("", description="Optional state filter"),
        commodity: str = Query("", description="Optional commodity filter"),
        actor: dict = Depends(require_admin_api_key),
    ):
        """Admin-triggered bounded synchronization from data.gov.in AGMARKNET API."""
        corr_id = getattr(request.state, "correlation_id", "")
        filters = {}
        if state.strip():
            filters["State"] = state.strip()
        if commodity.strip():
            filters["Commodity"] = commodity.strip()
        try:
            result = await market_ingest_service.sync_data_gov_resource(
                resource_id=resource_id,
                max_records=max_records,
                start_offset=offset,
                filters=filters or None,
            )
        except Exception as exc:
            _safe_record_admin_audit(
                actor=actor,
                action="ADMIN_DATA_GOV_INGEST",
                resource_type="agmarknet_sync",
                resource_id=resource_id,
                outcome="FAILED",
                metadata={"state_filter": state.strip()[:60], "commodity_filter": commodity.strip()[:60], "error": type(exc).__name__},
                correlation_id=corr_id,
            )
            raise

        audit_meta = {
            "ingest_status": result.get("status", "unknown"),
            "state_filter": state.strip()[:60],
            "commodity_filter": commodity.strip()[:60],
            "max_records": max_records,
            "offset": offset,
            "fetched": result.get("fetched", 0),
            "accepted": result.get("accepted", 0),
            "inserted": result.get("inserted", 0),
            "rejected": result.get("rejected", 0),
            "quarantined": result.get("quarantined", 0),
        }
        status_val = result.get("status")
        _safe_record_admin_audit(
            actor=actor,
            action="ADMIN_DATA_GOV_INGEST",
            resource_type="agmarknet_sync",
            resource_id=resource_id,
            outcome="SUCCESS" if status_val == "success" else "FAILED",
            metadata=audit_meta,
            correlation_id=corr_id,
        )
        if status_val == "unavailable":
            raise HTTPException(status_code=503, detail=result["message"])
        if status_val == "auth_failed":
            raise HTTPException(status_code=502, detail=result["message"])
        if status_val == "rate_limited" and result.get("fetched", 0) == 0:
            raise HTTPException(status_code=429, detail=result["message"])
        return result

    @application.post(
        "/admin/ingest/data-gov/historical",
        dependencies=[Depends(verify_admin_mutation_origin), Depends(rate_limit_admin_mutation)],
    )
    async def trigger_data_gov_historical_ingest(
        request: Request,
        resource_id: str = Query(DATA_GOV_RESOURCE_HISTORICAL, description="data.gov.in historical AGMARKNET resource UUID"),
        date_from: str = Query("", description="Start arrival date (YYYY-MM-DD or DD/MM/YYYY)"),
        date_to: str = Query("", description="End arrival date (YYYY-MM-DD or DD/MM/YYYY)"),
        max_records: int = Query(250, ge=1, le=500, description="Bounded historical records cap (<= 500)"),
        per_date_limit: int = Query(0, ge=0, le=500, description="Optional per-day record cap when querying exact dates"),
        max_pages: int = Query(10, ge=1, le=20, description="Maximum API pages to fetch"),
        state: str = Query("", description="Optional State filter"),
        commodity: str = Query("", description="Optional Commodity filter"),
        sort_order: str = Query("desc", description="Arrival_Date sort order ('desc' or 'asc')"),
        deterministic_sort: bool = Query(True, description="Request supported Market/Commodity sorting on exact-date queries"),
        resume: bool = Query(True, description="Resume interrupted partial/failed partitions from saved next_offset"),
        skip_completed_partitions: bool = Query(False, description="Skip partitions already recorded as complete"),
        actor: dict = Depends(require_admin_api_key),
    ):
        """Admin-triggered bounded historical AGMARKNET synchronization from data.gov.in."""
        corr_id = getattr(request.state, "correlation_id", "")
        try:
            result = await market_ingest_service.sync_historical_resource(
                resource_id=resource_id,
                date_from=date_from or None,
                date_to=date_to or None,
                max_records=max_records,
                per_date_limit=per_date_limit or None,
                max_pages=max_pages,
                state=state or None,
                commodity=commodity or None,
                sort_order=sort_order,
                deterministic_sort=deterministic_sort,
                resume=resume,
                skip_completed_partitions=skip_completed_partitions,
            )
        except Exception as exc:
            _safe_record_admin_audit(
                actor=actor,
                action="ADMIN_DATA_GOV_HISTORICAL_INGEST",
                resource_type="agmarknet_historical_sync",
                resource_id=resource_id,
                outcome="FAILED",
                metadata={"date_from": date_from[:16], "date_to": date_to[:16], "error": type(exc).__name__},
                correlation_id=corr_id,
            )
            raise

        status_val = result.get("status")
        _safe_record_admin_audit(
            actor=actor,
            action="ADMIN_DATA_GOV_HISTORICAL_INGEST",
            resource_type="agmarknet_historical_sync",
            resource_id=resource_id,
            outcome="SUCCESS" if status_val == "success" else "FAILED",
            metadata={
                "ingest_status": status_val or "unknown",
                "date_from": date_from[:16],
                "date_to": date_to[:16],
                "state_filter": state.strip()[:60],
                "commodity_filter": commodity.strip()[:60],
                "fetched": result.get("fetched", 0),
                "accepted": result.get("accepted", 0),
                "inserted": result.get("inserted", 0),
                "rejected": result.get("rejected", 0),
                "quarantined": result.get("quarantined", 0),
            },
            correlation_id=corr_id,
        )
        if status_val == "bad_request":
            raise HTTPException(status_code=400, detail=result["message"])
        if status_val == "unavailable":
            raise HTTPException(status_code=503, detail=result["message"])
        if status_val == "auth_failed":
            raise HTTPException(status_code=502, detail=result["message"])
        if status_val == "rate_limited" and result.get("fetched", 0) == 0:
            raise HTTPException(status_code=429, detail=result["message"])
        return result

    @application.get("/external/sources/status")
    async def get_external_sources_status():
        """Read-only status summary for Phase 3D.2 external benchmark and climate sources."""
        return external_data_repository.get_source_ingestion_status()

    @application.get("/external/benchmarks")
    async def list_external_benchmarks(
        source_id: str = Query("", description="Filter by external source ID"),
        crop_id: str = Query("", description="Filter by verified canonical_crop_id"),
        country_code: str = Query("", description="Filter by EU country code or GLOBAL"),
        benchmark_type: str = Query("", description="Filter by benchmark_type"),
        mapping_status: str = Query("", description="Filter by mapping_status"),
        date_from: str = Query("", description="Minimum observation_start_date (YYYY-MM-DD)"),
        date_to: str = Query("", description="Maximum observation_end_date (YYYY-MM-DD)"),
        limit: int = Query(50, ge=1, le=200),
        offset: int = Query(0, ge=0),
    ):
        """Paginated read-only query across isolated international benchmark observations."""
        return external_data_repository.query_international_benchmarks(
            source_id=source_id or None,
            crop_id=crop_id or None,
            country_code=country_code or None,
            benchmark_type=benchmark_type or None,
            mapping_status=mapping_status or None,
            date_from=date_from or None,
            date_to=date_to or None,
            limit=limit,
            offset=offset,
        )

    @application.get("/external/weather/daily")
    async def list_external_daily_weather(
        market_id: str = Query("", description="Filter by canonical agricultural market ID"),
        parameter_name: str = Query("", description="Filter by NASA POWER parameter (e.g. T2M, PRECTOTCORR)"),
        date_from: str = Query("", description="Minimum observation_date (YYYY-MM-DD)"),
        date_to: str = Query("", description="Maximum observation_date (YYYY-MM-DD)"),
        limit: int = Query(50, ge=1, le=200),
        offset: int = Query(0, ge=0),
    ):
        """Paginated read-only query across daily NASA POWER agroclimatology observations."""
        return external_data_repository.query_weather_daily_observations(
            market_id=market_id or None,
            parameter_name=parameter_name or None,
            date_from=date_from or None,
            date_to=date_to or None,
            limit=limit,
            offset=offset,
        )

    @application.get(
        "/external/import-runs",
        dependencies=[
            Depends(make_permission_dependency(Permission.ADMIN_INGEST_SOURCE, allow_admin_api_key=True)),
            Depends(rate_limit_admin_read),
        ],
    )
    async def list_external_import_runs(
        source_id: str = Query("", description="Filter by external source_dataset_id"),
        limit: int = Query(30, ge=1, le=100),
        offset: int = Query(0, ge=0),
    ):
        """Paginated read-only audit log of Phase 3D.2 external ingestion runs."""
        return external_data_repository.list_import_runs(
            source_id=source_id or None,
            limit=limit,
            offset=offset,
        )

    @application.get("/forecast/statistical/series", response_model=StatisticalSeriesListResponse)
    def list_statistical_forecast_series(
        crop_id: Optional[str] = Query(None, description="Optional exact canonical_crop_id filter"),
        market_id: Optional[str] = Query(None, description="Optional exact canonical_market_id filter"),
        variety: Optional[str] = Query(None, description="Optional exact variety filter"),
        grade: Optional[str] = Query(None, description="Optional exact grade filter"),
        eligible_only: bool = Query(False, description="Return only series with >=1 eligible forecast horizon"),
        limit: int = Query(50, ge=1, le=200),
        offset: int = Query(0, ge=0),
    ):
        """List verified historical series and their h=1, 3, 7 statistical forecast eligibility."""
        try:
            return statistical_forecast_service.list_series_eligibility(
                crop_id=crop_id.strip() if crop_id is not None and crop_id.strip() else None,
                market_id=market_id.strip() if market_id is not None and market_id.strip() else None,
                variety=variety.strip() if variety is not None else None,
                grade=grade.strip() if grade is not None else None,
                eligible_only=eligible_only,
                limit=limit,
                offset=offset,
            )
        except FileNotFoundError:
            raise HTTPException(status_code=503, detail="Verified market observation database is unavailable.")

    @application.get("/forecast/statistical/coverage", response_model=StatisticalCoverageResponse)
    def get_statistical_forecast_coverage():
        """Report verified series counts vs horizon-specific statistical forecast availability."""
        try:
            return statistical_forecast_service.get_coverage_summary()
        except FileNotFoundError:
            raise HTTPException(status_code=503, detail="Verified market observation database is unavailable.")

    @application.get("/forecast/statistical/{market_id}/{crop_id}", response_model=StatisticalMultiHorizonResponse)
    def get_statistical_market_crop_forecast(
        market_id: str,
        crop_id: str,
        variety: Optional[str] = Query(None, description="Exact crop variety (required when multiple exist)"),
        grade: Optional[str] = Query(None, description="Exact crop grade (required when multiple exist)"),
        h: Optional[str] = Query(
            None,
            description="Comma-separated observation-step horizons from {1, 3, 7}; defaults to 1,3,7",
        ),
    ):
        """Serve causal statistical baseline forecasts (h=1, 3, 7) from verified AGMARKNET history."""
        if h is not None and h.strip():
            raw_parts = [p.strip() for p in h.split(",") if p.strip()]
            if not raw_parts:
                raise HTTPException(status_code=400, detail="Parameter 'h' must contain valid horizons from {1, 3, 7}.")
            parsed_horizons = []
            for p in raw_parts:
                if not p.isdigit():
                    raise HTTPException(status_code=400, detail=f"Invalid horizon value {p!r}; supported horizons are 1, 3, 7.")
                val = int(p)
                if val not in SUPPORTED_HORIZONS:
                    raise HTTPException(status_code=400, detail=f"Unsupported horizon h={val}; supported horizons are 1, 3, 7.")
                if val not in parsed_horizons:
                    parsed_horizons.append(val)
        else:
            parsed_horizons = list(SUPPORTED_HORIZONS)

        t0 = time.perf_counter()
        prev_hits = statistical_forecast_service.forecast_cache.get_stats()["hits"]
        try:
            res = statistical_forecast_service.get_series_forecasts(
                market_id=market_id.strip(),
                crop_id=crop_id.strip(),
                variety=variety.strip() if variety is not None else None,
                grade=grade.strip() if grade is not None else None,
                horizons=parsed_horizons,
            )
            now_hits = statistical_forecast_service.forecast_cache.get_stats()["hits"]
            runtime_metrics.record_forecast_exec(
                "statistical",
                (time.perf_counter() - t0) * 1000.0,
                cache_hit=now_hits > prev_hits,
            )
            return res
        except FileNotFoundError:
            raise HTTPException(status_code=503, detail="Verified market observation database is unavailable.")
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    # =========================================================================
    # P1.3 REAL FARM ECONOMICS & PROFIT INTELLIGENCE (AUTHENTICATED & OWNED)
    # =========================================================================

    def _get_economics_store() -> FarmEconomicsScenarioStore:
        return FarmEconomicsScenarioStore(app_db=auth_service.db)

    def _assert_scenario_ownership(
        store: FarmEconomicsScenarioStore,
        scenario_id: str,
        user: dict,
        *,
        action: str,
        correlation_id: str,
    ) -> str:
        owner_id = store.get_owner_user_id(scenario_id)
        if owner_id is None:
            raise HTTPException(status_code=404, detail="Farm economics scenario not found.")
        if owner_id != user["id"]:
            auth_service.record_audit_event(
                actor_user_id=user["id"],
                actor_role=user["role"],
                action=action,
                resource_type="farm_economics_scenario",
                resource_id=scenario_id,
                outcome="DENIED",
                metadata={"reason": "ownership_mismatch"},
                correlation_id=correlation_id,
            )
            raise HTTPException(status_code=403, detail="You do not have access to this farm economics scenario.")
        return owner_id

    @application.post("/economics/calculate")
    def calculate_farm_economics_endpoint(
        payload: FarmEconomicsScenarioInput,
        _user: dict = Depends(make_permission_dependency(Permission.AUTHENTICATED_READ)),
    ):
        try:
            return calculate_farm_economics(payload)
        except (UnitConversionError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    @application.post("/economics/compare-scenarios")
    def compare_farm_scenarios_endpoint(
        payload: Dict[str, Any] = Body(...),
        _user: dict = Depends(make_permission_dependency(Permission.AUTHENTICATED_READ)),
    ):
        raw_scenarios = payload.get("scenarios")
        if not isinstance(raw_scenarios, list):
            raise HTTPException(status_code=422, detail="'scenarios' must be a list of scenario objects.")
        try:
            parsed = [FarmEconomicsScenarioInput(**item) for item in raw_scenarios]
            return compare_farm_scenarios(parsed)
        except (UnitConversionError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    @application.post("/economics/cross-mandi-preview")
    def farm_economics_cross_mandi_preview(
        payload: Dict[str, Any] = Body(...),
        _user: dict = Depends(make_permission_dependency(Permission.AUTHENTICATED_READ)),
    ):
        raw_scenario = payload.get("scenario")
        if not isinstance(raw_scenario, dict):
            raise HTTPException(status_code=422, detail="'scenario' object is required.")
        try:
            scenario_obj = FarmEconomicsScenarioInput(**raw_scenario)
            crop = str(payload.get("crop") or scenario_obj.farm_details.crop_id).strip()
            variety = str(payload["variety"]).strip() if payload.get("variety") else None
            grade = str(payload["grade"]).strip() if payload.get("grade") else None
            state = str(payload["state"]).strip() if payload.get("state") else None
            limit_markets = int(payload.get("limit_markets") or 8)
            raw_overrides = payload.get("market_transport_overrides_inr")
            overrides: dict[str, float] = {}
            if isinstance(raw_overrides, dict):
                for k, v in raw_overrides.items():
                    fv = float(v)
                    if fv < 0 or not math.isfinite(fv):
                        raise ValueError("Market transport override must be finite and >= 0.")
                    overrides[str(k)] = round(fv, 2)
            comparison = cross_mandi_service.compare_markets(
                crop=crop,
                variety=variety,
                grade=grade,
                state=state,
                limit_markets=max(2, min(20, limit_markets)),
            )
            return evaluate_cross_mandi_illustrative_scenarios(
                scenario_obj,
                comparison,
                market_transport_overrides_inr=overrides,
            )
        except FileNotFoundError:
            raise HTTPException(status_code=503, detail="Verified market observation database is unavailable.")
        except (UnitConversionError, ValueError, TypeError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    @application.get("/economics/scenarios")
    def list_owned_economics_scenarios(
        limit: int = Query(50, ge=1, le=100),
        offset: int = Query(0, ge=0),
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_READ)),
    ):
        store = _get_economics_store()
        return {"scenarios": store.list_for_user(user["id"], limit=limit, offset=offset)}

    @application.post("/economics/scenarios", status_code=201)
    def create_owned_economics_scenario(
        payload: FarmEconomicsScenarioInput,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_WRITE)),
    ):
        store = _get_economics_store()
        corr_id = getattr(request.state, "correlation_id", "")
        try:
            created = store.create_for_user(user["id"], payload)
        except (UnitConversionError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="ECONOMICS_SCENARIO_CREATE",
            resource_type="farm_economics_scenario",
            resource_id=created["id"],
            outcome="SUCCESS",
            metadata={"crop_id": created["crop_id"]},
            correlation_id=corr_id,
        )
        return created

    @application.get("/economics/scenarios/{scenario_id}")
    def get_owned_economics_scenario(
        scenario_id: str,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_READ)),
    ):
        store = _get_economics_store()
        corr_id = getattr(request.state, "correlation_id", "")
        _assert_scenario_ownership(store, scenario_id, user, action="ECONOMICS_SCENARIO_READ", correlation_id=corr_id)
        item = store.get_owned(scenario_id, user["id"])
        if item is None:
            raise HTTPException(status_code=404, detail="Farm economics scenario not found.")
        return item

    @application.put("/economics/scenarios/{scenario_id}")
    def update_owned_economics_scenario(
        scenario_id: str,
        payload: FarmEconomicsScenarioInput,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_WRITE)),
    ):
        store = _get_economics_store()
        corr_id = getattr(request.state, "correlation_id", "")
        _assert_scenario_ownership(store, scenario_id, user, action="ECONOMICS_SCENARIO_UPDATE", correlation_id=corr_id)
        try:
            updated = store.update_owned(scenario_id, user["id"], payload)
        except (UnitConversionError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        if updated is None:
            raise HTTPException(status_code=404, detail="Farm economics scenario not found.")
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="ECONOMICS_SCENARIO_UPDATE",
            resource_type="farm_economics_scenario",
            resource_id=scenario_id,
            outcome="SUCCESS",
            metadata={"crop_id": updated["crop_id"]},
            correlation_id=corr_id,
        )
        return updated

    @application.post("/economics/scenarios/{scenario_id}/duplicate", status_code=201)
    def duplicate_owned_economics_scenario(
        scenario_id: str,
        request: Request,
        payload: Optional[Dict[str, Any]] = Body(default=None),
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_WRITE)),
    ):
        store = _get_economics_store()
        corr_id = getattr(request.state, "correlation_id", "")
        _assert_scenario_ownership(
            store, scenario_id, user, action="ECONOMICS_SCENARIO_DUPLICATE", correlation_id=corr_id
        )
        new_title = str(payload.get("title")) if isinstance(payload, dict) and payload.get("title") else None
        try:
            dup = store.duplicate_owned(scenario_id, user["id"], new_title=new_title)
        except (UnitConversionError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        if dup is None:
            raise HTTPException(status_code=404, detail="Farm economics scenario not found.")
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="ECONOMICS_SCENARIO_DUPLICATE",
            resource_type="farm_economics_scenario",
            resource_id=dup["id"],
            outcome="SUCCESS",
            metadata={"source_scenario_id": scenario_id},
            correlation_id=corr_id,
        )
        return dup

    @application.delete("/economics/scenarios/{scenario_id}")
    def delete_owned_economics_scenario(
        scenario_id: str,
        request: Request,
        user: dict = Depends(make_permission_dependency(Permission.OWN_PREFERENCES_WRITE)),
    ):
        store = _get_economics_store()
        corr_id = getattr(request.state, "correlation_id", "")
        _assert_scenario_ownership(store, scenario_id, user, action="ECONOMICS_SCENARIO_DELETE", correlation_id=corr_id)
        deleted = store.delete_owned(scenario_id, user["id"])
        if not deleted:
            raise HTTPException(status_code=404, detail="Farm economics scenario not found.")
        auth_service.record_audit_event(
            actor_user_id=user["id"],
            actor_role=user["role"],
            action="ECONOMICS_SCENARIO_DELETE",
            resource_type="farm_economics_scenario",
            resource_id=scenario_id,
            outcome="SUCCESS",
            correlation_id=corr_id,
        )
        return {"status": "deleted", "id": scenario_id}

    return application


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info", proxy_headers=False)
