"""Phase 3E.6 Provenance-Aware Statistical Baseline Forecasting Service.

Reads exclusively verified historical AGMARKNET observations via read-only SQLite access,
maintains strict crop-market-variety-grade isolation, performs causal past-only walk-forward
selection between `naive_last` and `rolling_mean_3`, calibrates non-parametric empirical
out-of-sample error intervals, and never modifies production models, DB, or legacy ML paths.
"""

from __future__ import annotations

import copy
import math
import sqlite3
import statistics
import threading
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from cachetools import TTLCache
import numpy as np

from services.forecast_cache import ForecastResultCache
from services.market_repository import get_market_db_path


SUPPORTED_HORIZONS: Tuple[int, ...] = (1, 3, 7)
SUPPORTED_METHODS: Tuple[str, ...] = ("naive_last", "rolling_mean_3")
STATISTICAL_FORECAST_LOGIC_VERSION = "1.0.0"


@dataclass(frozen=True)
class StatisticalForecastConfig:
    min_observations: int = 50
    initial_training_window: int = 30
    max_step_gap_days: int = 14
    min_validation_origins: int = 20
    inconclusive_rel_margin: float = 0.01  # 1% relative MAE tie/inconclusive band
    tie_abs_eps: float = 1e-6
    min_calibration_errors: int = 30
    calibration_max_window: int = 250
    interval_low_quantile: float = 10.0
    interval_high_quantile: float = 90.0


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _slug_id(*parts: str) -> str:
    return "_".join(
        "".join(ch if ch.isalnum() else "_" for ch in p.strip().lower()).strip("_") or "empty"
        for p in parts
    )


def _infer_currency(price_unit: Optional[str]) -> str:
    if not price_unit:
        return "INR"
    up = price_unit.strip().upper()
    if up.startswith("INR"):
        return "INR"
    if up.startswith("USD"):
        return "USD"
    if up.startswith("EUR"):
        return "EUR"
    return "UNKNOWN"


DEFAULT_CATALOG_CACHE_TTL_SECONDS: float = 60.0
DEFAULT_CATALOG_CACHE_MAXSIZE: int = 128


class StatisticalForecastService:
    """Stateless, read-only causal statistical baseline forecasting service.

    Note: Catalog caches (`series` / `coverage`) are bounded per-worker in-process TTL caches
    keyed on the SQLite file fingerprint (mtime_ns, size) + query filters. In multi-worker
    deployments, each worker maintains an independent cache bounded by `cache_ttl_seconds`.
    """

    def __init__(
        self,
        db_path: Optional[Path] = None,
        config: StatisticalForecastConfig = StatisticalForecastConfig(),
        cache_ttl_seconds: float = DEFAULT_CATALOG_CACHE_TTL_SECONDS,
        cache_maxsize: int = DEFAULT_CATALOG_CACHE_MAXSIZE,
    ) -> None:
        self.db_path = Path(db_path) if db_path else get_market_db_path()
        self.config = config
        self.cache_ttl_seconds = max(0.0, float(cache_ttl_seconds))
        self.cache_maxsize = max(1, int(cache_maxsize))
        self._cache_lock = threading.RLock()
        self._catalog_cache: Optional[TTLCache] = (
            TTLCache(maxsize=self.cache_maxsize, ttl=self.cache_ttl_seconds)
            if self.cache_ttl_seconds > 0
            else None
        )
        self._inflight_locks: Dict[Tuple[Any, ...], threading.Lock] = {}
        self._cache_hits = 0
        self._cache_misses = 0
        self._cache_invalidations = 0
        self.forecast_cache = ForecastResultCache(
            namespace="stat_forecast",
            ttl_seconds=cache_ttl_seconds if cache_ttl_seconds != DEFAULT_CATALOG_CACHE_TTL_SECONDS else None,
            maxsize=cache_maxsize if cache_maxsize != DEFAULT_CATALOG_CACHE_MAXSIZE else None,
        )

    def _get_db_fingerprint(self) -> Tuple[Any, ...]:
        """Return DB + optional WAL stat fingerprint; never caches missing DB errors."""
        resolved = self.db_path.resolve()
        if not resolved.exists():
            raise FileNotFoundError("Market observation database is unavailable.")
        st = resolved.stat()
        wal = Path(f"{resolved}-wal")
        wal_sig = (wal.stat().st_mtime_ns, wal.stat().st_size) if wal.exists() else (0, 0)
        return (str(resolved), st.st_mtime_ns, st.st_size, wal_sig[0], wal_sig[1])

    def invalidate_cache(self) -> None:
        """Explicitly clear bounded in-process catalog and forecast result caches."""
        with self._cache_lock:
            if self._catalog_cache is not None:
                self._catalog_cache.clear()
            self._cache_invalidations += 1
        self.forecast_cache.invalidate()

    def get_cache_stats(self) -> Dict[str, Any]:
        """Return bounded in-process catalog + forecast cache telemetry."""
        with self._cache_lock:
            return {
                "enabled": self._catalog_cache is not None,
                "ttl_seconds": self.cache_ttl_seconds,
                "maxsize": self.cache_maxsize,
                "current_entries": len(self._catalog_cache) if self._catalog_cache is not None else 0,
                "hits": self._cache_hits,
                "misses": self._cache_misses,
                "invalidations": self._cache_invalidations,
                "forecast_results": self.forecast_cache.get_stats(),
            }

    def _cached_catalog_call(self, cache_key: Tuple[Any, ...], compute_fn: Callable[[], Any]) -> Any:
        """Thread-safe TTL cache with single-flight coalescing per key and zero error caching."""
        if self._catalog_cache is None:
            return compute_fn()

        with self._cache_lock:
            cached = self._catalog_cache.get(cache_key)
            if cached is not None:
                self._cache_hits += 1
                return copy.deepcopy(cached)
            key_lock = self._inflight_locks.get(cache_key)
            if key_lock is None:
                key_lock = threading.Lock()
                self._inflight_locks[cache_key] = key_lock

        with key_lock:
            try:
                with self._cache_lock:
                    cached = self._catalog_cache.get(cache_key)
                    if cached is not None:
                        self._cache_hits += 1
                        return copy.deepcopy(cached)

                result = compute_fn()
                with self._cache_lock:
                    if self._catalog_cache is not None:
                        self._catalog_cache[cache_key] = copy.deepcopy(result)
                    self._cache_misses += 1
                return copy.deepcopy(result)
            finally:
                with self._cache_lock:
                    self._inflight_locks.pop(cache_key, None)

    def _open_readonly(self) -> sqlite3.Connection:
        resolved = self.db_path.resolve()
        if not resolved.exists():
            raise FileNotFoundError("Market observation database is unavailable.")
        conn = sqlite3.connect(f"file:{resolved.as_posix()}?mode=ro", uri=True, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 15000;")
        conn.execute("PRAGMA query_only = ON;")
        return conn

    @staticmethod
    def _filter_and_sort_observations(
        raw_rows: Sequence[Dict[str, Any]],
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """Validate dates/prices/units without inventing missing points or zero-filling."""
        valid: List[Dict[str, Any]] = []
        invalid_count = 0
        seen_dates: Dict[str, int] = {}

        for r in raw_rows:
            ds = str(r.get("arrival_date") or "").strip()
            try:
                date.fromisoformat(ds)
            except ValueError:
                invalid_count += 1
                continue

            raw_modal = r.get("modal_price")
            if raw_modal is None:
                invalid_count += 1
                continue
            try:
                modal = float(raw_modal)
            except (TypeError, ValueError):
                invalid_count += 1
                continue
            if not math.isfinite(modal) or modal <= 0.0:
                invalid_count += 1
                continue

            unit = str(r.get("price_unit") or "").strip()
            if not unit:
                invalid_count += 1
                continue

            rec = dict(r)
            rec["modal_price"] = modal
            rec["price_unit"] = unit
            valid.append(rec)
            seen_dates[ds] = seen_dates.get(ds, 0) + 1

        valid.sort(key=lambda x: (str(x["arrival_date"]), int(x.get("id") or 0)))

        units = sorted({r["price_unit"] for r in valid})
        dup_dates = sorted(d for d, c in seen_dates.items() if c > 1)
        meta = {
            "raw_count": len(raw_rows),
            "valid_count": len(valid),
            "invalid_excluded_count": invalid_count,
            "units": units,
            "duplicate_dates": dup_dates,
            "source_dataset_ids": sorted({str(r.get("source_dataset_id") or "") for r in valid if r.get("source_dataset_id")}),
            "source_names": sorted({str(r.get("source_name") or "") for r in valid if r.get("source_name")}),
        }
        return valid, meta

    @staticmethod
    def _build_provenance(meta: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "data_classification": "HISTORICAL_OBSERVATION",
            "provenance_type": "REAL_VERIFIED_AGMARKNET_STATISTICAL_BASELINE",
            "is_synthetic": False,
            "is_production_ml_model": False,
            "quarantined_ml_model_used": False,
            "source_dataset_ids": meta.get("source_dataset_ids", []),
            "source_names": meta.get("source_names", []),
            "verification_status": "verified_official",
            "note": (
                "Forecast derived exclusively from verified historical AGMARKNET market observations "
                "using strictly past-only walk-forward statistical baseline selection."
            ),
        }

    def forecast_from_observations(
        self,
        raw_rows: Sequence[Dict[str, Any]],
        *,
        canonical_crop_id: str,
        market_id: str,
        variety: str,
        grade: str,
        horizon_steps: int,
        crop_name: Optional[str] = None,
        market_name: Optional[str] = None,
        state: Optional[str] = None,
        district: Optional[str] = None,
        generated_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Compute strictly causal statistical forecast for one isolated series & observation horizon."""
        if horizon_steps not in SUPPORTED_HORIZONS:
            raise ValueError(f"Unsupported horizon_steps={horizon_steps}. Must be one of {SUPPORTED_HORIZONS}.")

        cfg = self.config
        ts_now = generated_at or _utc_now_iso()
        valid_rows, meta = self._filter_and_sort_observations(raw_rows)
        provenance = self._build_provenance(meta)

        disp_crop = crop_name or (str(valid_rows[0].get("commodity")) if valid_rows else canonical_crop_id)
        disp_mkt = market_name or (str(valid_rows[0].get("market")) if valid_rows else market_id)
        disp_state = state or (str(valid_rows[0].get("state")) if valid_rows else None)
        disp_dist = district or (str(valid_rows[0].get("district")) if valid_rows else None)

        base_resp: Dict[str, Any] = {
            "status": "INSUFFICIENT_DATA",
            "ineligibility_reason": None,
            "canonical_crop_id": canonical_crop_id,
            "crop_name": disp_crop,
            "market_id": market_id,
            "market_name": disp_mkt,
            "state": disp_state,
            "district": disp_dist,
            "variety": variety,
            "grade": grade,
            "horizon_steps": horizon_steps,
            "horizon_definition": (
                f"{horizon_steps} verified market observation step(s) ahead (h={horizon_steps}), "
                "NOT a fixed calendar-day interval."
            ),
            "forecast_origin_date": None,
            "latest_observation_date": None,
            "latest_observed_modal_price": None,
            "forecast_value": None,
            "currency": "INR",
            "price_unit": meta["units"][0] if len(meta["units"]) == 1 else None,
            "selected_method": None,
            "selection_status": "NOT_SELECTED",
            "validation_origin_count": 0,
            "naive_last_validation_mae": None,
            "rolling_mean_3_validation_mae": None,
            "validation_date_range": None,
            "prediction_interval_status": "UNAVAILABLE_INSUFFICIENT_ERRORS",
            "prediction_interval_lower": None,
            "prediction_interval_upper": None,
            "interval_method": None,
            "interval_error_sample_count": 0,
            "interval_calibration_date_range": None,
            "historical_observation_count": len(valid_rows),
            "maximum_historical_step_gap_days": None,
            "tail_step_gaps_days": [],
            "estimated_target_calendar_days_median": None,
            "calendar_estimate_disclaimer": None,
            "source_provenance": provenance,
            "generated_at": ts_now,
        }

        if meta["raw_count"] == 0:
            base_resp["status"] = "SERIES_NOT_FOUND"
            base_resp["ineligibility_reason"] = "No verified observations exist for the exact series identity."
            return base_resp

        if len(valid_rows) == 0:
            base_resp["status"] = "NO_VALID_OBSERVATIONS"
            base_resp["ineligibility_reason"] = "Source records existed, but zero passed date/price/unit validation."
            return base_resp

        if meta["duplicate_dates"]:
            base_resp["status"] = "INSUFFICIENT_DATA"
            base_resp["ineligibility_reason"] = f"Duplicate arrival_date records detected: {len(meta['duplicate_dates'])}."
            return base_resp

        if len(meta["units"]) != 1:
            base_resp["status"] = "INSUFFICIENT_DATA"
            base_resp["ineligibility_reason"] = f"Ambiguous or mixed price units in series: {meta['units']}."
            return base_resp

        unit = meta["units"][0]
        base_resp["price_unit"] = unit
        base_resp["currency"] = _infer_currency(unit)

        n = len(valid_rows)
        dates = [date.fromisoformat(str(r["arrival_date"])) for r in valid_rows]
        dates_str = [str(r["arrival_date"]) for r in valid_rows]
        modals = [float(r["modal_price"]) for r in valid_rows]
        gaps = [(dates[i] - dates[i - 1]).days for i in range(1, n)]
        max_hist_gap = max(gaps) if gaps else 0

        origin_idx = n - 1
        origin_date = dates_str[origin_idx]
        tail_gaps = gaps[-2:] if len(gaps) >= 2 else gaps

        base_resp["forecast_origin_date"] = origin_date
        base_resp["latest_observation_date"] = origin_date
        base_resp["latest_observed_modal_price"] = round(modals[-1], 4)
        base_resp["maximum_historical_step_gap_days"] = max_hist_gap
        base_resp["tail_step_gaps_days"] = tail_gaps

        if n < cfg.min_observations:
            base_resp["status"] = "INSUFFICIENT_DATA"
            base_resp["ineligibility_reason"] = (
                f"Series has {n} valid observations (< {cfg.min_observations} required minimum)."
            )
            return base_resp

        if n < cfg.initial_training_window + horizon_steps + 1:
            base_resp["status"] = "INSUFFICIENT_HISTORY_FOR_HORIZON"
            base_resp["ineligibility_reason"] = (
                f"Series length {n} cannot support initial window {cfg.initial_training_window} at h={horizon_steps}."
            )
            return base_resp

        # Gap check on trailing forecast origin context [origin-2 .. origin]
        if any(g <= 0 or g > cfg.max_step_gap_days for g in tail_gaps):
            base_resp["status"] = "GAP_EXCLUSION"
            base_resp["ineligibility_reason"] = (
                f"Recent observation sequence at origin {origin_date} contains a gap > {cfg.max_step_gap_days} days "
                f"(tail gaps: {tail_gaps}); refusing to bridge stale data."
            )
            return base_resp

        # Causal past-only walk-forward comparison: k in [init_w - 1 .. origin_idx - h]
        # Every validation target y[k + h] has index <= origin_idx (strictly available at origin t).
        val_origins: List[str] = []
        val_cal_spans: List[int] = []
        naive_abs_errs: List[float] = []
        rm3_abs_errs: List[float] = []
        naive_signed_errs: List[float] = []
        rm3_signed_errs: List[float] = []

        for k in range(cfg.initial_training_window - 1, origin_idx - horizon_steps + 1):
            step_gaps = [(dates[k + s + 1] - dates[k + s]).days for s in range(horizon_steps)]
            if not all(1 <= g <= cfg.max_step_gap_days for g in step_gaps):
                continue

            # Ensure causal rolling_mean_3 window [k-2..k] does not silently span >14d gaps
            k_tail_gaps = [(dates[k] - dates[k - 1]).days, (dates[k - 1] - dates[k - 2]).days]
            if not all(1 <= g <= cfg.max_step_gap_days for g in k_tail_gaps):
                continue

            target_val = modals[k + horizon_steps]
            pred_naive = modals[k]
            pred_rm3 = (modals[k - 2] + modals[k - 1] + modals[k]) / 3.0

            val_origins.append(dates_str[k])
            val_cal_spans.append((dates[k + horizon_steps] - dates[k]).days)
            naive_signed_errs.append(target_val - pred_naive)
            rm3_signed_errs.append(target_val - pred_rm3)
            naive_abs_errs.append(abs(target_val - pred_naive))
            rm3_abs_errs.append(abs(target_val - pred_rm3))

        v_count = len(val_origins)
        base_resp["validation_origin_count"] = v_count

        if v_count > 0:
            nv_mae = float(sum(naive_abs_errs) / v_count)
            rm_mae = float(sum(rm3_abs_errs) / v_count)
            base_resp["naive_last_validation_mae"] = round(nv_mae, 4)
            base_resp["rolling_mean_3_validation_mae"] = round(rm_mae, 4)
            base_resp["validation_date_range"] = {
                "start_date": val_origins[0],
                "end_date": val_origins[-1],
            }
            base_resp["estimated_target_calendar_days_median"] = round(float(statistics.median(val_cal_spans)), 2)
            base_resp["calendar_estimate_disclaimer"] = (
                "Calendar-day duration is an empirical median from past valid transitions and NOT a guaranteed market schedule."
            )

        if v_count < cfg.min_validation_origins:
            base_resp["status"] = "INSUFFICIENT_VALIDATION_EVIDENCE"
            base_resp["selection_status"] = "INSUFFICIENT_VALIDATION_ORIGINS"
            base_resp["ineligibility_reason"] = (
                f"Only {v_count} comparable past-only validation origins available at h={horizon_steps} "
                f"(< {cfg.min_validation_origins} minimum)."
            )
            return base_resp

        # Causal method selection with explicit tie/inconclusive fallback
        mae_diff = abs(nv_mae - rm_mae)
        min_mae = min(nv_mae, rm_mae)
        rel_diff = (mae_diff / min_mae) if min_mae > 1e-9 else 0.0

        if mae_diff <= cfg.tie_abs_eps:
            selected_method = "naive_last"
            selection_status = "CONSERVATIVE_FALLBACK_EXACT_TIE"
        elif rel_diff < cfg.inconclusive_rel_margin:
            selected_method = "naive_last"
            selection_status = "CONSERVATIVE_FALLBACK_INCONCLUSIVE_MARGIN"
        elif rm_mae < nv_mae:
            selected_method = "rolling_mean_3"
            selection_status = "VALIDATED_WINNER"
        else:
            selected_method = "naive_last"
            selection_status = "VALIDATED_WINNER"

        if selected_method == "rolling_mean_3":
            point_forecast = (modals[-3] + modals[-2] + modals[-1]) / 3.0
            signed_errors = rm3_signed_errs
        else:
            point_forecast = modals[-1]
            signed_errors = naive_signed_errs

        # Empirical out-of-sample error calibration (strictly selected method, trailing window)
        calib_errors = signed_errors[-cfg.calibration_max_window :]
        calib_dates = val_origins[-cfg.calibration_max_window :]
        err_count = len(calib_errors)

        base_resp["status"] = "FORECAST_AVAILABLE"
        base_resp["forecast_value"] = round(float(point_forecast), 4)
        base_resp["selected_method"] = selected_method
        base_resp["selection_status"] = selection_status
        base_resp["interval_error_sample_count"] = err_count

        if err_count >= cfg.min_calibration_errors:
            q_low = float(np.percentile(calib_errors, cfg.interval_low_quantile, method="linear"))
            q_high = float(np.percentile(calib_errors, cfg.interval_high_quantile, method="linear"))
            # Preserve exact arithmetic interval without clamping negative lower bounds
            base_resp["prediction_interval_status"] = "AVAILABLE_EMPIRICAL_QUANTILE"
            base_resp["prediction_interval_lower"] = round(float(point_forecast + q_low), 4)
            base_resp["prediction_interval_upper"] = round(float(point_forecast + q_high), 4)
            base_resp["interval_method"] = (
                f"empirical_oos_quantile_p{int(cfg.interval_low_quantile)}_p{int(cfg.interval_high_quantile)}_prediction_interval"
            )
            base_resp["interval_calibration_date_range"] = {
                "start_date": calib_dates[0],
                "end_date": calib_dates[-1],
            }
        else:
            base_resp["prediction_interval_status"] = "UNAVAILABLE_INSUFFICIENT_ERRORS"
            base_resp["prediction_interval_lower"] = None
            base_resp["prediction_interval_upper"] = None
            base_resp["interval_method"] = None
            base_resp["interval_calibration_date_range"] = None

        return base_resp

    def _fetch_series_rows(
        self,
        conn: sqlite3.Connection,
        *,
        market_id: str,
        crop_id: str,
        variety: str,
        grade: str,
    ) -> List[Dict[str, Any]]:
        rows = conn.execute(
            """
            SELECT id, arrival_date, state, district, market, commodity,
                   COALESCE(variety, '') AS variety, COALESCE(grade, '') AS grade,
                   canonical_crop_id, canonical_market_id, modal_price, price_unit,
                   source_dataset_id, source_name, verification_status
            FROM market_observations
            WHERE canonical_market_id = ?
              AND canonical_crop_id = ?
              AND COALESCE(variety, '') = ?
              AND COALESCE(grade, '') = ?
              AND verification_status = 'verified_official'
            ORDER BY arrival_date ASC, id ASC
            """,
            (market_id, crop_id, variety, grade),
        ).fetchall()
        return [dict(r) for r in rows]

    def _list_matching_subseries(
        self,
        conn: sqlite3.Connection,
        *,
        market_id: str,
        crop_id: str,
    ) -> List[Dict[str, Any]]:
        rows = conn.execute(
            """
            SELECT COALESCE(variety, '') AS variety, COALESCE(grade, '') AS grade,
                   COUNT(*) AS observation_count,
                   MIN(arrival_date) AS first_date, MAX(arrival_date) AS last_date
            FROM market_observations
            WHERE canonical_market_id = ?
              AND canonical_crop_id = ?
              AND verification_status = 'verified_official'
            GROUP BY COALESCE(variety, ''), COALESCE(grade, '')
            ORDER BY observation_count DESC, variety ASC, grade ASC
            """,
            (market_id, crop_id),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_series_forecasts(
        self,
        *,
        market_id: str,
        crop_id: str,
        variety: Optional[str] = None,
        grade: Optional[str] = None,
        horizons: Sequence[int] = SUPPORTED_HORIZONS,
    ) -> Dict[str, Any]:
        """Resolve exact series identity cleanly (rejecting ambiguous requests) and forecast requested horizons."""
        for h in horizons:
            if h not in SUPPORTED_HORIZONS:
                raise ValueError(f"Unsupported horizon h={h}; supported horizons are {list(SUPPORTED_HORIZONS)}.")

        db_fp = self._get_db_fingerprint()
        key_parts = {
            "market_id": market_id.strip(),
            "crop_id": crop_id.strip(),
            "variety": variety if variety is not None else None,
            "grade": grade if grade is not None else None,
            "horizons": tuple(horizons),
            "db_watermark": db_fp,
            "logic_version": STATISTICAL_FORECAST_LOGIC_VERSION,
            "config": {
                "min_observations": self.config.min_observations,
                "initial_training_window": self.config.initial_training_window,
                "max_step_gap_days": self.config.max_step_gap_days,
                "min_validation_origins": self.config.min_validation_origins,
                "inconclusive_rel_margin": self.config.inconclusive_rel_margin,
            },
        }
        result, _hit = self.forecast_cache.get_or_compute(
            key_parts,
            lambda: self._compute_series_forecasts_uncached(
                market_id=market_id,
                crop_id=crop_id,
                variety=variety,
                grade=grade,
                horizons=horizons,
            ),
        )
        return result

    def _compute_series_forecasts_uncached(
        self,
        *,
        market_id: str,
        crop_id: str,
        variety: Optional[str] = None,
        grade: Optional[str] = None,
        horizons: Sequence[int] = SUPPORTED_HORIZONS,
    ) -> Dict[str, Any]:
        ts_now = _utc_now_iso()
        conn = self._open_readonly()
        try:
            candidates = self._list_matching_subseries(conn, market_id=market_id, crop_id=crop_id)
            if not candidates:
                raise LookupError(f"SERIES_NOT_FOUND: No verified series for market_id={market_id!r}, crop_id={crop_id!r}.")

            # Exact variety/grade disambiguation
            filtered = candidates
            if variety is not None:
                filtered = [c for c in filtered if c["variety"] == variety]
            if grade is not None:
                filtered = [c for c in filtered if c["grade"] == grade]

            if not filtered:
                raise LookupError(
                    f"SERIES_NOT_FOUND: No verified series matching market_id={market_id!r}, "
                    f"crop_id={crop_id!r}, variety={variety!r}, grade={grade!r}."
                )

            if len(filtered) > 1:
                options = [{"variety": c["variety"], "grade": c["grade"], "observations": c["observation_count"]} for c in filtered]
                raise ValueError(
                    f"AMBIGUOUS_SERIES: Multiple variety/grade series exist for ({market_id}, {crop_id}). "
                    f"Specify explicit variety and grade. Available: {options}"
                )

            exact_var = filtered[0]["variety"]
            exact_grd = filtered[0]["grade"]
            raw_rows = self._fetch_series_rows(
                conn, market_id=market_id, crop_id=crop_id, variety=exact_var, grade=exact_grd
            )
        finally:
            conn.close()

        forecasts: Dict[str, Any] = {}
        first_res: Optional[Dict[str, Any]] = None
        for h in horizons:
            res = self.forecast_from_observations(
                raw_rows,
                canonical_crop_id=crop_id,
                market_id=market_id,
                variety=exact_var,
                grade=exact_grd,
                horizon_steps=h,
                generated_at=ts_now,
            )
            forecasts[f"h={h}"] = res
            if first_res is None:
                first_res = res

        assert first_res is not None
        return {
            "canonical_crop_id": crop_id,
            "crop_name": first_res["crop_name"],
            "market_id": market_id,
            "market_name": first_res["market_name"],
            "variety": exact_var,
            "grade": exact_grd,
            "requested_horizons": list(horizons),
            "forecasts": forecasts,
            "source_provenance": first_res["source_provenance"],
            "generated_at": ts_now,
        }

    def _compute_all_series_eligibility(
        self,
        *,
        crop_id: Optional[str] = None,
        market_id: Optional[str] = None,
        variety: Optional[str] = None,
        grade: Optional[str] = None,
        eligible_only: bool = False,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """Compute full verified linked series list and source provenance without slicing."""
        conn = self._open_readonly()
        try:
            clauses = [
                "canonical_crop_id IS NOT NULL",
                "canonical_market_id IS NOT NULL",
                "verification_status = 'verified_official'",
            ]
            params: List[Any] = []
            if crop_id:
                clauses.append("canonical_crop_id = ?")
                params.append(crop_id)
            if market_id:
                clauses.append("canonical_market_id = ?")
                params.append(market_id)
            if variety is not None and variety != "":
                clauses.append("COALESCE(variety, '') = ?")
                params.append(variety)
            if grade is not None and grade != "":
                clauses.append("COALESCE(grade, '') = ?")
                params.append(grade)

            where_sql = " AND ".join(clauses)
            groups = conn.execute(
                f"""
                SELECT canonical_crop_id, canonical_market_id,
                       MAX(commodity) AS crop_name, MAX(market) AS market_name,
                       MAX(state) AS state, MAX(district) AS district,
                       COALESCE(variety, '') AS variety, COALESCE(grade, '') AS grade,
                       COUNT(*) AS cnt, MIN(arrival_date) AS d0, MAX(arrival_date) AS d1,
                       MAX(price_unit) AS price_unit
                FROM market_observations
                WHERE {where_sql}
                GROUP BY canonical_crop_id, canonical_market_id, COALESCE(variety, ''), COALESCE(grade, '')
                ORDER BY cnt DESC, canonical_crop_id ASC, canonical_market_id ASC, variety ASC, grade ASC
                """,
                params,
            ).fetchall()

            ts_now = _utc_now_iso()
            all_items: List[Dict[str, Any]] = []
            all_sources: set[str] = set()
            for g in groups:
                cid = str(g["canonical_crop_id"])
                mid = str(g["canonical_market_id"])
                var = str(g["variety"])
                grd = str(g["grade"])
                cnt = int(g["cnt"])

                if cnt < self.config.min_observations:
                    if eligible_only:
                        continue
                    all_items.append(
                        {
                            "series_id": _slug_id(cid, mid, var, grd),
                            "canonical_crop_id": cid,
                            "crop_name": str(g["crop_name"]),
                            "market_id": mid,
                            "market_name": str(g["market_name"]),
                            "state": g["state"],
                            "district": g["district"],
                            "variety": var,
                            "grade": grd,
                            "valid_observation_count": cnt,
                            "first_observation_date": g["d0"],
                            "last_observation_date": g["d1"],
                            "price_unit": g["price_unit"],
                            "maximum_historical_step_gap_days": None,
                            "overall_eligible": False,
                            "horizon_statuses": {f"h={h}": "INSUFFICIENT_DATA" for h in SUPPORTED_HORIZONS},
                            "horizon_selected_methods": {f"h={h}": None for h in SUPPORTED_HORIZONS},
                        }
                    )
                    continue

                raw_rows = self._fetch_series_rows(conn, market_id=mid, crop_id=cid, variety=var, grade=grd)
                h_statuses: Dict[str, str] = {}
                h_methods: Dict[str, Optional[str]] = {}
                max_g: Optional[int] = None
                valid_cnt = 0
                d0, d1, p_unit = g["d0"], g["d1"], g["price_unit"]
                for h in SUPPORTED_HORIZONS:
                    f_res = self.forecast_from_observations(
                        raw_rows,
                        canonical_crop_id=cid,
                        market_id=mid,
                        variety=var,
                        grade=grd,
                        horizon_steps=h,
                        generated_at=ts_now,
                    )
                    h_statuses[f"h={h}"] = f_res["status"]
                    h_methods[f"h={h}"] = f_res["selected_method"]
                    max_g = f_res["maximum_historical_step_gap_days"]
                    valid_cnt = f_res["historical_observation_count"]
                    if f_res["price_unit"]:
                        p_unit = f_res["price_unit"]
                    all_sources.update(f_res["source_provenance"]["source_dataset_ids"])

                overall_ok = any(st == "FORECAST_AVAILABLE" for st in h_statuses.values())
                if eligible_only and not overall_ok:
                    continue
                all_items.append(
                    {
                        "series_id": _slug_id(cid, mid, var, grd),
                        "canonical_crop_id": cid,
                        "crop_name": str(g["crop_name"]),
                        "market_id": mid,
                        "market_name": str(g["market_name"]),
                        "state": g["state"],
                        "district": g["district"],
                        "variety": var,
                        "grade": grd,
                        "valid_observation_count": valid_cnt,
                        "first_observation_date": d0,
                        "last_observation_date": d1,
                        "price_unit": p_unit,
                        "maximum_historical_step_gap_days": max_g,
                        "overall_eligible": overall_ok,
                        "horizon_statuses": h_statuses,
                        "horizon_selected_methods": h_methods,
                    }
                )
        finally:
            conn.close()

        provenance = self._build_provenance({"source_dataset_ids": sorted(all_sources), "source_names": []})
        return all_items, provenance

    def list_series_eligibility(
        self,
        *,
        crop_id: Optional[str] = None,
        market_id: Optional[str] = None,
        variety: Optional[str] = None,
        grade: Optional[str] = None,
        eligible_only: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> Dict[str, Any]:
        """List exact verified linked series and their h=1, 3, 7 forecast eligibility statuses."""
        fp = self._get_db_fingerprint()
        cache_key = ("series", fp, crop_id or "", market_id or "", variety or "", grade or "", bool(eligible_only))
        all_items, provenance = self._cached_catalog_call(
            cache_key,
            lambda: self._compute_all_series_eligibility(
                crop_id=crop_id,
                market_id=market_id,
                variety=variety,
                grade=grade,
                eligible_only=eligible_only,
            ),
        )
        return {
            "total": len(all_items),
            "limit": limit,
            "offset": offset,
            "items": all_items[offset : offset + limit],
            "source_provenance": provenance,
        }

    def _compute_coverage_summary(self) -> Dict[str, Any]:
        """Compute verified historical coverage vs horizon-specific forecast availability."""
        ts_now = _utc_now_iso()
        conn = self._open_readonly()
        try:
            agg = conn.execute(
                """
                SELECT COUNT(*) AS obs_cnt,
                       MIN(arrival_date) AS d0, MAX(arrival_date) AS d1
                FROM market_observations
                WHERE canonical_crop_id IS NOT NULL
                  AND canonical_market_id IS NOT NULL
                  AND verification_status = 'verified_official'
                """
            ).fetchone()
            src_rows = conn.execute(
                """
                SELECT DISTINCT source_dataset_id, source_name
                FROM market_observations
                WHERE canonical_crop_id IS NOT NULL
                  AND canonical_market_id IS NOT NULL
                  AND verification_status = 'verified_official'
                ORDER BY source_dataset_id
                """
            ).fetchall()
        finally:
            conn.close()

        listed = self.list_series_eligibility(limit=10000, offset=0)
        items = listed["items"]
        ge_50 = [i for i in items if i["valid_observation_count"] >= self.config.min_observations]
        below_50 = len(items) - len(ge_50)

        h_breakdown: Dict[str, Dict[str, int]] = {f"h={h}": {} for h in SUPPORTED_HORIZONS}
        for item in items:
            for hk, st in item["horizon_statuses"].items():
                h_breakdown[hk][st] = h_breakdown[hk].get(st, 0) + 1

        meta = {
            "source_dataset_ids": [str(r["source_dataset_id"]) for r in src_rows],
            "source_names": [str(r["source_name"]) for r in src_rows],
        }
        return {
            "total_verified_linked_observations": int(agg["obs_cnt"] or 0),
            "total_verified_linked_series": len(items),
            "series_meeting_min_50_observations": len(ge_50),
            "series_below_min_50_observations": below_50,
            "horizon_status_breakdown": h_breakdown,
            "source_dataset_ids": meta["source_dataset_ids"],
            "earliest_observation_date": agg["d0"],
            "latest_observation_date": agg["d1"],
            "forecast_availability_note": (
                "Observed historical coverage does NOT automatically guarantee forecast eligibility; "
                "forecast availability requires >=50 valid observations, no >14-day step gaps at origin, "
                "and >=20 comparable past-only walk-forward validation origins."
            ),
            "source_provenance": self._build_provenance(meta),
            "generated_at": ts_now,
        }

    def get_coverage_summary(self) -> Dict[str, Any]:
        """Summarize observed verified data coverage vs horizon-specific forecast availability."""
        fp = self._get_db_fingerprint()
        cache_key = ("coverage", fp)
        return self._cached_catalog_call(cache_key, self._compute_coverage_summary)
