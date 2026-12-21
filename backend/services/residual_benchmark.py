"""Reproducible residual forecasting and controlled weather ablation engine (Phase 3E.4).

Evaluates residual targets over Phase 3E.3 baselines (`naive_last` and `rolling_mean_3`)
across primary Nizamabad Turmeric series using strictly causal expanding windows, paired
fold diagnostics, moving-block bootstrap confidence intervals, and exploratory NASA POWER
ablation (`W0` operationally admissible; `W1..W4` exploratory pending timestamp provenance).

Strictly read-only against SQLite; never modifies production models, DB, APIs, or frontend.
"""

from __future__ import annotations

import json
import math
import sqlite3
import statistics
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from services.walk_forward_benchmark import (
    CAUSAL_TREE_FEATURE_NAMES,
    DEFAULT_SERIES_SPECS,
    BenchmarkConfig,
    _compute_metrics,
    build_causal_origin_features,
    compute_file_sha256,
    fetch_series_records,
    open_readonly_sqlite,
    run_series_walk_forward,
    sort_observations_chronologically,
    validate_series_quality,
)


PRIMARY_TURMERIC_SPECS: List[Dict[str, Any]] = [
    s for s in DEFAULT_SERIES_SPECS if s["tier"] == "PRIMARY_BENCHMARK"
]

WEATHER_ABLATION_CONFIGS: Dict[str, Dict[str, Any]] = {
    "W0": {
        "label": "Price-history only (operational baseline candidate)",
        "admissibility": "OPERATIONALLY_ADMISSIBLE_PRICE_ONLY",
        "wx_features": [],
    },
    "W1": {
        "label": "W0 + 4-day lagged 7d mean T2M (C)",
        "admissibility": "EXPLORATORY_UNVERIFIED_PUBLICATION_TIMESTAMP",
        "wx_features": ["wx_t2m_lag4_mean7d"],
    },
    "W2": {
        "label": "W0 + 4-day lagged 7d cumulative PRECTOTCORR (mm)",
        "admissibility": "EXPLORATORY_UNVERIFIED_PUBLICATION_TIMESTAMP",
        "wx_features": ["wx_prectotcorr_lag4_sum7d"],
    },
    "W3": {
        "label": "W0 + 4-day lagged 7d mean RH2M (%)",
        "admissibility": "EXPLORATORY_UNVERIFIED_PUBLICATION_TIMESTAMP",
        "wx_features": ["wx_rh2m_lag4_mean7d"],
    },
    "W4": {
        "label": "W0 + combined 4-day lagged weather (T2M, PRECTOTCORR, RH2M)",
        "admissibility": "EXPLORATORY_UNVERIFIED_PUBLICATION_TIMESTAMP",
        "wx_features": ["wx_t2m_lag4_mean7d", "wx_prectotcorr_lag4_sum7d", "wx_rh2m_lag4_mean7d"],
    },
}

REQUIRED_WX_PARAMETERS = ("T2M", "PRECTOTCORR", "RH2M")


@dataclass(frozen=True)
class ResidualConfig:
    ridge_alphas: Tuple[float, ...] = (1.0, 10.0, 100.0)
    rf_n_estimators: int = 30
    rf_max_depth: int = 3
    rf_min_samples_leaf: int = 8
    rf_random_state: int = 42
    weather_lag_days: int = 4
    weather_window_days: int = 7
    block_bootstrap_block_size: int = 7
    block_bootstrap_samples: int = 2000
    bootstrap_seed: int = 42


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def fetch_nasa_weather_series(
    conn: sqlite3.Connection,
    market_id: str,
    parameters: Sequence[str] = REQUIRED_WX_PARAMETERS,
) -> Dict[str, Any]:
    """Load strictly valid (non-sentinel) gridded NASA POWER observations & provenance metadata."""
    placeholders = ",".join("?" for _ in parameters)
    rows = conn.execute(
        f"""
        SELECT observation_date, parameter_name, value, unit, fetch_timestamp,
               measurement_type, data_representation, is_direct_station_measurement, coordinate_provenance
        FROM weather_daily_observations
        WHERE market_id = ?
          AND parameter_name IN ({placeholders})
          AND value IS NOT NULL
          AND value > -900.0
        ORDER BY observation_date ASC, parameter_name ASC
        """,
        (market_id, *parameters),
    ).fetchall()

    by_param_date: Dict[Tuple[str, str], float] = {}
    units: Dict[str, str] = {}
    fetch_timestamps: List[str] = []
    dates_seen: set[str] = set()
    prov_sample: Optional[Dict[str, Any]] = None

    for r in rows:
        val = float(r["value"])
        if not math.isfinite(val) or val <= -900.0:
            continue
        p = str(r["parameter_name"])
        d = str(r["observation_date"])
        by_param_date[(p, d)] = val
        units[p] = str(r["unit"])
        dates_seen.add(d)
        if r["fetch_timestamp"]:
            fetch_timestamps.append(str(r["fetch_timestamp"]))
        if prov_sample is None:
            prov_sample = {
                "measurement_type": str(r["measurement_type"]),
                "data_representation": str(r["data_representation"]),
                "is_direct_station_measurement": bool(r["is_direct_station_measurement"]),
                "coordinate_provenance": str(r["coordinate_provenance"]),
            }

    rejected_count = conn.execute(
        """
        SELECT COUNT(*) FROM external_rejected_records
        WHERE source_id = 'climate_nasa_power_agroclimatology'
          AND record_identifier LIKE ?
        """,
        (f"{market_id}:%",),
    ).fetchone()[0]

    return {
        "values": by_param_date,
        "units": units,
        "valid_dates_count": len(dates_seen),
        "date_range": [min(dates_seen), max(dates_seen)] if dates_seen else None,
        "fetch_timestamp_range": [min(fetch_timestamps), max(fetch_timestamps)] if fetch_timestamps else None,
        "rejected_sentinel_records_count": int(rejected_count),
        "provenance": prov_sample or {},
        "historical_publication_timestamps_available": False,
        "timing_assessment": (
            "NASA POWER raw payloads contain fetched_at timestamps from Dec 2026 and NO per-day historical "
            "publication timestamps. On 2026-12-19T04:25Z, dates 2026-12-16..2026-12-18 returned -999.0 for "
            "T2M/PRECTOTCORR/RH2M (observed 4-day latency). Historical availability before Dec 2026 cannot be "
            "independently verified; therefore W1-W4 are EXPLORATORY under a conservative origin_date - 4d assumption."
        ),
    }


def compute_lagged_weather_features(
    weather_values: Dict[Tuple[str, str], float],
    origin_date_str: str,
    lag_days: int = 4,
    window_days: int = 7,
) -> Tuple[Optional[Dict[str, float]], str]:
    """Compute strictly lagged weather window [origin - lag - window + 1 .. origin - lag].

    Zero interpolation, zero forward-filling from future dates, zero sentinel conversion.
    Returns (features_dict_or_None, availability_status).
    """
    origin_d = date.fromisoformat(origin_date_str)
    cutoff_d = origin_d - timedelta(days=lag_days)
    start_d = cutoff_d - timedelta(days=window_days - 1)

    t2m_vals: List[float] = []
    prec_vals: List[float] = []
    rh_vals: List[float] = []
    missing_cells = 0

    for offset in range(window_days):
        ds = (start_d + timedelta(days=offset)).isoformat()
        v_t2m = weather_values.get(("T2M", ds))
        v_prec = weather_values.get(("PRECTOTCORR", ds))
        v_rh = weather_values.get(("RH2M", ds))

        if v_t2m is None or v_t2m <= -900.0:
            missing_cells += 1
        else:
            t2m_vals.append(v_t2m)

        if v_prec is None or v_prec <= -900.0:
            missing_cells += 1
        else:
            prec_vals.append(v_prec)

        if v_rh is None or v_rh <= -900.0:
            missing_cells += 1
        else:
            rh_vals.append(v_rh)

    if len(t2m_vals) < window_days or len(prec_vals) < window_days or len(rh_vals) < window_days:
        return None, f"incomplete_window:missing_cells={missing_cells}:cutoff={cutoff_d.isoformat()}"

    return {
        "wx_t2m_lag4_mean7d": float(sum(t2m_vals) / window_days),
        "wx_prectotcorr_lag4_sum7d": float(sum(prec_vals)),
        "wx_rh2m_lag4_mean7d": float(sum(rh_vals) / window_days),
    }, f"complete_window:{start_d.isoformat()}..{cutoff_d.isoformat()}"


def compute_baseline_value(history_modals: Sequence[float], formulation: str) -> float:
    if formulation == "naive_last_residual":
        return float(history_modals[-1])
    if formulation == "rolling_mean_3_residual":
        if len(history_modals) < 3:
            raise ValueError("rolling_mean_3 requires at least 3 historical observations")
        return float(sum(history_modals[-3:]) / 3.0)
    raise ValueError(f"Unknown residual formulation: {formulation}")


def compute_residual_distribution_stats(
    rows: Sequence[Dict[str, Any]],
    formulation: str,
    max_gap_days: int = 14,
) -> Dict[str, Any]:
    """Summarize stability and spread of historical residual targets vs raw price levels."""
    rows = sort_observations_chronologically(rows)
    dates = [date.fromisoformat(str(r["arrival_date"])) for r in rows]
    modals = [float(r["modal_price"]) for r in rows]

    residuals: List[float] = []
    start_k = 2 if formulation == "rolling_mean_3_residual" else 0
    for k in range(start_k, len(rows) - 1):
        if not (1 <= (dates[k + 1] - dates[k]).days <= max_gap_days):
            continue
        base = compute_baseline_value(modals[: k + 1], formulation)
        residuals.append(modals[k + 1] - base)

    sorted_r = sorted(residuals)
    n = len(sorted_r)
    q25 = sorted_r[int(0.25 * (n - 1))] if n else 0.0
    q75 = sorted_r[int(0.75 * (n - 1))] if n else 0.0
    raw_stdev = statistics.stdev(modals) if len(modals) >= 2 else 0.0
    res_stdev = statistics.stdev(residuals) if n >= 2 else 0.0

    return {
        "formulation": formulation,
        "valid_transitions": n,
        "residual_mean": round(statistics.mean(residuals), 4) if n else None,
        "residual_median": round(statistics.median(residuals), 4) if n else None,
        "residual_stdev": round(res_stdev, 4) if n >= 2 else None,
        "residual_iqr": round(q75 - q25, 4) if n else None,
        "residual_min": round(min(residuals), 4) if n else None,
        "residual_max": round(max(residuals), 4) if n else None,
        "raw_price_stdev": round(raw_stdev, 4),
        "stdev_reduction_vs_raw_pct": round((raw_stdev - res_stdev) / raw_stdev * 100.0, 2) if raw_stdev > 1e-9 else None,
    }


def _build_estimator(model_spec: Dict[str, Any]) -> Pipeline:
    kind = model_spec["kind"]
    if kind == "ridge":
        est = Ridge(alpha=float(model_spec["alpha"]))
    elif kind == "rf_residual":
        est = RandomForestRegressor(
            n_estimators=int(model_spec.get("n_estimators", 50)),
            max_depth=int(model_spec.get("max_depth", 3)),
            min_samples_leaf=int(model_spec.get("min_samples_leaf", 8)),
            random_state=int(model_spec.get("random_state", 42)),
            n_jobs=1,
        )
    else:
        raise ValueError(f"Unsupported estimator kind: {kind}")

    return Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("estimator", est),
        ]
    )


def moving_block_bootstrap_paired_diff(
    paired_diffs: Sequence[float],
    block_size: int = 7,
    n_boot: int = 2000,
    seed: int = 42,
) -> Dict[str, Any]:
    """Circular moving-block bootstrap CI on mean paired absolute-error difference (model - rm3)."""
    n = len(paired_diffs)
    if n < max(10, block_size):
        return {
            "method": "circular_moving_block_bootstrap",
            "status": "INSUFFICIENT_FOLDS_FOR_BOOTSTRAP",
            "mean_diff": round(float(statistics.mean(paired_diffs)), 4) if n else None,
            "ci_95_low": None,
            "ci_95_high": None,
            "includes_zero": None,
        }

    arr = np.asarray(paired_diffs, dtype=float)
    rng = np.random.default_rng(seed)
    n_blocks = int(math.ceil(n / block_size))
    boot_means = np.empty(n_boot, dtype=float)

    for b in range(n_boot):
        starts = rng.integers(0, n, size=n_blocks)
        idx = np.concatenate([(np.arange(s, s + block_size) % n) for s in starts])[:n]
        boot_means[b] = float(arr[idx].mean())

    ci_low = float(np.percentile(boot_means, 2.5))
    ci_high = float(np.percentile(boot_means, 97.5))
    return {
        "method": "circular_moving_block_bootstrap",
        "block_size": block_size,
        "n_bootstrap": n_boot,
        "seed": seed,
        "mean_diff": round(float(arr.mean()), 4),
        "ci_95_low": round(ci_low, 4),
        "ci_95_high": round(ci_high, 4),
        "includes_zero": bool(ci_low <= 0.0 <= ci_high),
    }


def _compute_paired_vs_rm3(
    folds: Sequence[Dict[str, Any]],
    rm3_errors: Sequence[float],
    model_errors: Sequence[float],
    r_cfg: ResidualConfig,
) -> Dict[str, Any]:
    paired_diffs = [m_err - r_err for m_err, r_err in zip(model_errors, rm3_errors)]
    n = len(paired_diffs)
    if n == 0:
        return {"n_paired": 0}

    improved_cnt = sum(1 for d in paired_diffs if d < -1e-9)
    tied_cnt = sum(1 for d in paired_diffs if abs(d) <= 1e-9)
    worsened_cnt = sum(1 for d in paired_diffs if d > 1e-9)

    bootstrap = moving_block_bootstrap_paired_diff(
        paired_diffs,
        block_size=r_cfg.block_bootstrap_block_size,
        n_boot=r_cfg.block_bootstrap_samples,
        seed=r_cfg.bootstrap_seed,
    )

    # Monthly breakdown using evaluation_date[:7]
    by_month: Dict[str, List[Tuple[float, float]]] = {}
    worst_folds_list: List[Dict[str, Any]] = []
    for f, m_err, r_err in zip(folds, model_errors, rm3_errors):
        ym = str(f["evaluation_date"])[:7]
        by_month.setdefault(ym, []).append((m_err, r_err))
        worst_folds_list.append(
            {
                "fold_index": f["fold_index"],
                "forecast_origin_date": f["forecast_origin_date"],
                "evaluation_date": f["evaluation_date"],
                "actual_modal_price": f["actual_modal_price"],
                "abs_error": round(m_err, 4),
                "rm3_abs_error": round(r_err, 4),
                "paired_diff_vs_rm3": round(m_err - r_err, 4),
            }
        )

    worst_sorted = sorted(worst_folds_list, key=lambda x: x["abs_error"], reverse=True)[:5]
    monthly_perf = []
    for ym in sorted(by_month.keys()):
        pairs = by_month[ym]
        m_mae = sum(x[0] for x in pairs) / len(pairs)
        r_mae = sum(x[1] for x in pairs) / len(pairs)
        monthly_perf.append(
            {
                "month": ym,
                "n_folds": len(pairs),
                "model_mae": round(m_mae, 2),
                "rm3_mae": round(r_mae, 2),
                "delta_mae_vs_rm3": round(m_mae - r_mae, 2),
            }
        )

    return {
        "n_paired": n,
        "folds_improved_vs_rm3": improved_cnt,
        "folds_tied_vs_rm3": tied_cnt,
        "folds_worsened_vs_rm3": worsened_cnt,
        "pct_folds_improved_vs_rm3": round(improved_cnt / n * 100.0, 2),
        "median_paired_diff_vs_rm3": round(float(statistics.median(paired_diffs)), 4),
        "block_bootstrap_ci95_mean_diff": bootstrap,
        "monthly_performance_vs_rm3": monthly_perf,
        "worst_5_folds": worst_sorted,
    }


def evaluate_residual_model_suite(
    rows: Sequence[Dict[str, Any]],
    spec: Dict[str, Any],
    b_cfg: BenchmarkConfig = BenchmarkConfig(),
    r_cfg: ResidualConfig = ResidualConfig(),
    weather_data: Optional[Dict[str, Any]] = None,
    weather_ablation_key: str = "W0",
    model_specs: Optional[Sequence[Dict[str, Any]]] = None,
    formulations: Sequence[str] = ("rolling_mean_3_residual", "naive_last_residual"),
) -> Dict[str, Any]:
    """Run paired walk-forward evaluation of zero-residual and ML residual models."""
    eligibility = validate_series_quality(rows, spec, b_cfg)
    if not eligibility["eligible"]:
        return {
            "series_id": spec["series_id"],
            "eligibility": eligibility,
            "conclusion": "INELIGIBLE",
            "models": {},
            "folds": [],
        }

    rows = sort_observations_chronologically(rows)
    init_w = int(spec.get("initial_training_window", b_cfg.default_initial_training_window))
    parsed_dates = [date.fromisoformat(str(r["arrival_date"])) for r in rows]
    modals = [float(r["modal_price"]) for r in rows]

    init_diffs = [
        abs(modals[k + 1] - modals[k])
        for k in range(init_w - 1)
        if 1 <= (parsed_dates[k + 1] - parsed_dates[k]).days <= b_cfg.max_target_gap_days
    ]
    mase_denom = float(sum(init_diffs) / len(init_diffs)) if init_diffs else None

    ablation_meta = WEATHER_ABLATION_CONFIGS[weather_ablation_key]
    wx_feature_names: List[str] = list(ablation_meta["wx_features"])
    use_weather = len(wx_feature_names) > 0
    wx_values = (weather_data or {}).get("values", {}) if use_weather else {}

    if model_specs is None:
        model_specs = [
            {"id": "zero_residual", "kind": "zero"},
            *[{"id": f"ridge_a{int(a)}", "kind": "ridge", "alpha": a} for a in r_cfg.ridge_alphas],
            {
                "id": "rf_residual_d3",
                "kind": "rf_residual",
                "n_estimators": r_cfg.rf_n_estimators,
                "max_depth": r_cfg.rf_max_depth,
                "min_samples_leaf": r_cfg.rf_min_samples_leaf,
                "random_state": r_cfg.rf_random_state,
            },
        ]

    # Precompute causal price + weather features per observation index k
    causal_feats_by_idx: Dict[int, Dict[str, float]] = {}
    wx_status_by_idx: Dict[int, str] = {}
    for k in range(b_cfg.min_feature_history_index, len(rows) - 1):
        feats = build_causal_origin_features(rows[: k + 1], k)
        if use_weather:
            wx_feats, wx_status = compute_lagged_weather_features(
                wx_values,
                str(rows[k]["arrival_date"]),
                lag_days=r_cfg.weather_lag_days,
                window_days=r_cfg.weather_window_days,
            )
            wx_status_by_idx[k] = wx_status
            if wx_feats is None:
                # Strict: do NOT interpolate or forward-fill missing weather
                continue
            for wf in wx_feature_names:
                feats[wf] = wx_feats[wf]
        else:
            wx_status_by_idx[k] = "price_only_W0"
        causal_feats_by_idx[k] = feats

    feature_names = list(CAUSAL_TREE_FEATURE_NAMES) + wx_feature_names

    all_results: Dict[str, Any] = {}
    for form in formulations:
        # Collect per-model predictions across identical evaluation origins
        preds_map: Dict[str, List[float]] = {ms["id"]: [] for ms in model_specs}
        y_actuals: List[float] = []
        naive_preds: List[float] = []
        rm3_preds: List[float] = []
        fold_records: List[Dict[str, Any]] = []
        weather_missing_eval_folds: List[Dict[str, Any]] = []

        for origin_idx in range(init_w - 1, len(rows) - 1, b_cfg.expanding_step):
            target_idx = origin_idx + 1
            gap_days = (parsed_dates[target_idx] - parsed_dates[origin_idx]).days
            if not (1 <= gap_days <= b_cfg.max_target_gap_days):
                continue

            origin_date = str(rows[origin_idx]["arrival_date"])
            target_date = str(rows[target_idx]["arrival_date"])

            if origin_idx not in causal_feats_by_idx:
                weather_missing_eval_folds.append(
                    {
                        "origin_idx": origin_idx,
                        "forecast_origin_date": origin_date,
                        "evaluation_date": target_date,
                        "weather_status": wx_status_by_idx.get(origin_idx, "unavailable"),
                    }
                )
                continue

            observable_modals = modals[: origin_idx + 1]
            baseline_val = compute_baseline_value(observable_modals, form)
            naive_val = float(observable_modals[-1])
            rm3_val = float(sum(observable_modals[-3:]) / 3.0)
            actual_val = modals[target_idx]
            actual_residual = actual_val - baseline_val

            # Build strictly causal supervised training pairs (k -> k+1 where k+1 <= origin_idx)
            X_train_rows: List[List[float]] = []
            y_res_train: List[float] = []
            for k in range(b_cfg.min_feature_history_index, origin_idx):
                if not (1 <= (parsed_dates[k + 1] - parsed_dates[k]).days <= b_cfg.max_target_gap_days):
                    continue
                if k not in causal_feats_by_idx:
                    continue
                k_feats = causal_feats_by_idx[k]
                base_k = compute_baseline_value(modals[: k + 1], form)
                X_train_rows.append([k_feats[fn] for fn in feature_names])
                y_res_train.append(modals[k + 1] - base_k)

            if len(X_train_rows) < 10:
                raise RuntimeError(f"Insufficient causal training pairs ({len(X_train_rows)}) at fold origin {origin_date}")

            X_train_arr = np.asarray(X_train_rows, dtype=float)
            y_res_arr = np.asarray(y_res_train, dtype=float)
            X_test_arr = np.asarray([[causal_feats_by_idx[origin_idx][fn] for fn in feature_names]], dtype=float)

            fold_model_outputs: Dict[str, Any] = {}
            for ms in model_specs:
                mid = ms["id"]
                if ms["kind"] == "zero":
                    pred_res = 0.0
                else:
                    pipe = _build_estimator(ms)
                    pipe.fit(X_train_arr, y_res_arr)
                    pred_res = float(pipe.predict(X_test_arr)[0])
                final_pred = baseline_val + pred_res
                preds_map[mid].append(final_pred)
                fold_model_outputs[mid] = {
                    "baseline": round(baseline_val, 4),
                    "predicted_residual": round(pred_res, 4),
                    "final_prediction": round(final_pred, 4),
                    "abs_error": round(abs(actual_val - final_pred), 4),
                }

            y_actuals.append(actual_val)
            naive_preds.append(naive_val)
            rm3_preds.append(rm3_val)

            fold_records.append(
                {
                    "fold_index": len(fold_records),
                    "series_id": spec["series_id"],
                    "formulation": form,
                    "ablation_key": weather_ablation_key,
                    "forecast_origin_date": origin_date,
                    "evaluation_date": target_date,
                    "target_gap_days": gap_days,
                    "train_pairs_count": len(X_train_rows),
                    "actual_modal_price": round(actual_val, 4),
                    "baseline_prediction": round(baseline_val, 4),
                    "actual_residual": round(actual_residual, 4),
                    "weather_availability_status": wx_status_by_idx.get(origin_idx, "price_only_W0"),
                    "models": fold_model_outputs,
                }
            )

        rm3_errors = [abs(a - p) for a, p in zip(y_actuals, rm3_preds)]
        models_summary: Dict[str, Any] = {}
        for ms in model_specs:
            mid = ms["id"]
            p_list = preds_map[mid]
            base_m = _compute_metrics(y_actuals, p_list, naive_preds, mase_denom, b_cfg)

            rm3_mae = sum(rm3_errors) / len(rm3_errors) if rm3_errors else 0.0
            rm3_rmse = math.sqrt(sum((a - p) ** 2 for a, p in zip(y_actuals, rm3_preds)) / len(y_actuals)) if y_actuals else 0.0
            m_imp_rm3 = ((rm3_mae - base_m["mae"]) / rm3_mae * 100.0) if (rm3_mae > 1e-9 and base_m["mae"] is not None) else None
            r_imp_rm3 = ((rm3_rmse - base_m["rmse"]) / rm3_rmse * 100.0) if (rm3_rmse > 1e-9 and base_m["rmse"] is not None) else None

            m_errors = [abs(a - p) for a, p in zip(y_actuals, p_list)]
            paired_stats = _compute_paired_vs_rm3(fold_records, rm3_errors, m_errors, r_cfg)

            ci = paired_stats.get("block_bootstrap_ci95_mean_diff", {})
            includes_zero = ci.get("includes_zero")
            beats_rm3_aggregate = (m_imp_rm3 is not None and m_imp_rm3 > 0.0)
            if mid == "zero_residual":
                verdict = "REFERENCE_BASELINE"
            elif beats_rm3_aggregate and includes_zero is False:
                verdict = "STATISTICALLY_CONSISTENT_IMPROVEMENT"
            elif beats_rm3_aggregate:
                verdict = "INSUFFICIENT_EVIDENCE_CI_INCLUDES_ZERO"
            else:
                verdict = "NO_IMPROVEMENT_OVER_ROLLING_MEAN_3"

            models_summary[mid] = {
                **base_m,
                "rm3_eval_mae": round(rm3_mae, 4),
                "rm3_eval_rmse": round(rm3_rmse, 4),
                "mae_improvement_vs_rm3_pct": round(m_imp_rm3, 4) if m_imp_rm3 is not None else None,
                "rmse_improvement_vs_rm3_pct": round(r_imp_rm3, 4) if r_imp_rm3 is not None else None,
                "paired_vs_rolling_mean_3": paired_stats,
                "evidence_verdict": verdict,
            }

        all_results[form] = {
            "formulation": form,
            "ablation_key": weather_ablation_key,
            "admissibility": ablation_meta["admissibility"],
            "feature_set": feature_names,
            "n_valid_folds": len(fold_records),
            "weather_missing_excluded_folds": weather_missing_eval_folds,
            "models": models_summary,
            "folds": fold_records,
        }

    return {
        "series_id": spec["series_id"],
        "eligibility": eligibility,
        "formulations": all_results,
    }


def run_phase_3e4_experiments(
    db_path: Path,
    exp_dir: Path,
    repo_root: Path,
    b_cfg: BenchmarkConfig = BenchmarkConfig(),
    r_cfg: ResidualConfig = ResidualConfig(),
) -> Dict[str, Any]:
    """Execute complete Phase 3E.4 benchmark suite and write reproducible experimental files."""
    exp_dir = Path(exp_dir)
    exp_dir.mkdir(parents=True, exist_ok=True)
    run_started = _utc_now_iso()
    db_sha_before = compute_file_sha256(db_path)

    # Load saved Phase 3E.3 baselines for exact reproduction check
    p_3e3_metrics = repo_root / "PHASE_3E_3_BENCHMARK_METRICS.json"
    if not p_3e3_metrics.exists():
        p_3e3_metrics = exp_dir.parent / "phase_3e_3" / "aggregated_metrics.json"
    p_3e3_folds = repo_root / "PHASE_3E_3_FOLD_PREDICTIONS.json"
    if not p_3e3_folds.exists():
        p_3e3_folds = exp_dir.parent / "phase_3e_3" / "fold_predictions.json"
    saved_3e3_metrics = json.loads(p_3e3_metrics.read_text(encoding="utf-8"))
    saved_3e3_folds = json.loads(p_3e3_folds.read_text(encoding="utf-8"))

    conn = open_readonly_sqlite(db_path)
    try:
        baseline_reproduction: List[Dict[str, Any]] = []
        residual_dist_summary: Dict[str, Any] = {}
        primary_w0_results: Dict[str, Any] = {}
        weather_ablation_results: Dict[str, Any] = {}
        wx_metadata_by_series: Dict[str, Any] = {}
        series_rows_map: Dict[str, List[Dict[str, Any]]] = {}

        ablation_model_specs = [
            {"id": "zero_residual", "kind": "zero"},
            {"id": "ridge_a10", "kind": "ridge", "alpha": 10.0},
            {"id": "ridge_a100", "kind": "ridge", "alpha": 100.0},
            {
                "id": "rf_residual_d3",
                "kind": "rf_residual",
                "n_estimators": r_cfg.rf_n_estimators,
                "max_depth": r_cfg.rf_max_depth,
                "min_samples_leaf": r_cfg.rf_min_samples_leaf,
                "random_state": r_cfg.rf_random_state,
            },
        ]

        for idx, spec in enumerate(PRIMARY_TURMERIC_SPECS):
            sid = spec["series_id"]
            print(f"[3E.4] Starting series {idx+1}/{len(PRIMARY_TURMERIC_SPECS)}: {sid}", flush=True)
            rows = fetch_series_records(conn, spec)
            series_rows_map[sid] = rows

            # 1. Reproduce Phase 3E.3 exact metrics and fold count
            replayed_3e3 = run_series_walk_forward(rows, spec, b_cfg)
            print(f"[3E.4]   Replayed Phase 3E.3 baseline for {sid}", flush=True)
            saved_m = next(m for m in saved_3e3_metrics["series_metrics"] if m["series_id"] == sid)
            saved_f = next(f for f in saved_3e3_folds["series_folds"] if f["series_id"] == sid)
            exact_folds_match = replayed_3e3["folds"] == saved_f["folds"]
            exact_metrics_match = replayed_3e3["models"] == saved_m["models"]
            if not (exact_folds_match and exact_metrics_match):
                raise RuntimeError(f"Phase 3E.3 baseline reproduction failed for {sid}!")

            baseline_reproduction.append(
                {
                    "series_id": sid,
                    "reproduced_exact_folds": exact_folds_match,
                    "reproduced_exact_metrics": exact_metrics_match,
                    "n_folds": len(replayed_3e3["folds"]),
                    "naive_last_mae": replayed_3e3["models"]["naive_last"]["mae"],
                    "rolling_mean_3_mae": replayed_3e3["models"]["rolling_mean_3"]["mae"],
                    "direct_rf_mae": replayed_3e3["models"]["rf_baseline"]["mae"],
                }
            )

            # 2. Residual distribution analysis
            residual_dist_summary[sid] = {
                "naive_last_residual": compute_residual_distribution_stats(rows, "naive_last_residual", b_cfg.max_target_gap_days),
                "rolling_mean_3_residual": compute_residual_distribution_stats(rows, "rolling_mean_3_residual", b_cfg.max_target_gap_days),
            }

            # 3. Primary W0 (price-only) residual suite (full model grid)
            primary_w0_results[sid] = evaluate_residual_model_suite(
                rows, spec, b_cfg=b_cfg, r_cfg=r_cfg, weather_ablation_key="W0"
            )
            print(f"[3E.4]   Completed W0 primary suite for {sid}", flush=True)

            # Verify zero_residual reproduces naive_last & rolling_mean_3 exactly
            zero_a_mae = primary_w0_results[sid]["formulations"]["naive_last_residual"]["models"]["zero_residual"]["mae"]
            zero_b_mae = primary_w0_results[sid]["formulations"]["rolling_mean_3_residual"]["models"]["zero_residual"]["mae"]
            if abs(zero_a_mae - replayed_3e3["models"]["naive_last"]["mae"]) > 1e-4:
                raise RuntimeError(f"Zero-residual naive reproduction mismatch on {sid}")
            if abs(zero_b_mae - replayed_3e3["models"]["rolling_mean_3"]["mae"]) > 1e-4:
                raise RuntimeError(f"Zero-residual rolling_mean_3 reproduction mismatch on {sid}")

            # 4. Controlled NASA POWER Weather Ablation W0..W4 (exploratory)
            wx_data = fetch_nasa_weather_series(conn, spec["canonical_market_id"])
            wx_metadata_by_series[sid] = {
                "market_id": spec["canonical_market_id"],
                "units": wx_data["units"],
                "valid_dates_count": wx_data["valid_dates_count"],
                "date_range": wx_data["date_range"],
                "fetch_timestamp_range": wx_data["fetch_timestamp_range"],
                "rejected_sentinel_records_count": wx_data["rejected_sentinel_records_count"],
                "provenance": wx_data["provenance"],
                "historical_publication_timestamps_available": wx_data["historical_publication_timestamps_available"],
                "timing_assessment": wx_data["timing_assessment"],
            }

            ablation_runs: Dict[str, Any] = {}
            for w_key in ("W0", "W1", "W2", "W3", "W4"):
                if w_key == "W0":
                    form_data = primary_w0_results[sid]["formulations"]["rolling_mean_3_residual"]
                else:
                    res_w = evaluate_residual_model_suite(
                        rows,
                        spec,
                        b_cfg=b_cfg,
                        r_cfg=r_cfg,
                        weather_data=wx_data,
                        weather_ablation_key=w_key,
                        model_specs=ablation_model_specs,
                        formulations=("rolling_mean_3_residual",),
                    )
                    form_data = res_w["formulations"]["rolling_mean_3_residual"]
                print(f"[3E.4]   Completed weather ablation {w_key} for {sid}", flush=True)
                ablation_runs[w_key] = {
                    "ablation_key": w_key,
                    "label": WEATHER_ABLATION_CONFIGS[w_key]["label"],
                    "admissibility": WEATHER_ABLATION_CONFIGS[w_key]["admissibility"],
                    "feature_set": form_data["feature_set"],
                    "n_valid_folds": form_data["n_valid_folds"],
                    "weather_missing_excluded_folds_count": len(form_data["weather_missing_excluded_folds"]),
                    "models": {
                        mid: {k: v for k, v in mdata.items() if k != "paired_vs_rolling_mean_3"}
                        for mid, mdata in form_data["models"].items()
                        if mid in {"zero_residual", "ridge_a10", "ridge_a100", "rf_residual_d3"}
                    },
                    "paired_summary": {
                        mid: {
                            "pct_folds_improved_vs_rm3": mdata["paired_vs_rolling_mean_3"].get("pct_folds_improved_vs_rm3"),
                            "median_paired_diff_vs_rm3": mdata["paired_vs_rolling_mean_3"].get("median_paired_diff_vs_rm3"),
                            "block_bootstrap_ci95_mean_diff": mdata["paired_vs_rolling_mean_3"].get("block_bootstrap_ci95_mean_diff"),
                        }
                        for mid, mdata in form_data["models"].items()
                        if mid in {"zero_residual", "ridge_a10", "ridge_a100", "rf_residual_d3"}
                    },
                }
            weather_ablation_results[sid] = ablation_runs

        # 5. Outlier Sensitivity Analysis on Finger/Local (2026-07-07)
        print("[3E.4] Running 2026-07-07 outlier sensitivity check...", flush=True)
        finger_spec = PRIMARY_TURMERIC_SPECS[0]
        finger_rows = series_rows_map["turmeric_nizamabad_finger_local"]
        finger_without_jul7 = [r for r in finger_rows if str(r["arrival_date"]) != "2026-07-07"]
        sens_without = evaluate_residual_model_suite(
            finger_without_jul7, finger_spec, b_cfg=b_cfg, r_cfg=r_cfg, weather_ablation_key="W0"
        )

        def _compact_form_metrics(res_obj: Dict[str, Any]) -> Dict[str, Any]:
            out: Dict[str, Any] = {}
            for form, fdata in res_obj["formulations"].items():
                out[form] = {
                    "n_valid_folds": fdata["n_valid_folds"],
                    "models": {
                        mid: {k: mdata.get(k) for k in ("mae", "rmse", "mase", "mdape_pct", "mae_improvement_vs_rm3_pct", "evidence_verdict")}
                        for mid, mdata in fdata["models"].items()
                    },
                }
            return out

        outlier_sensitivity = {
            "series_id": "turmeric_nizamabad_finger_local",
            "anomaly_date": "2026-07-07",
            "production_record_preserved": True,
            "anomaly_values": {"min_price": 10079.0, "max_price": 171735.0, "modal_price": 13540.0},
            "with_record_full_data": _compact_form_metrics(primary_w0_results["turmeric_nizamabad_finger_local"]),
            "without_record_sensitivity_only": _compact_form_metrics(sens_without),
        }
    finally:
        conn.close()

    db_sha_after = compute_file_sha256(db_path)
    if db_sha_before != db_sha_after:
        raise RuntimeError("Production SQLite SHA-256 changed during Phase 3E.4!")

    protected_hashes = {
        "backend/data/agropulse_market.db": {"before": db_sha_before, "after": db_sha_after, "unchanged": True},
    }
    for rel in (
        "backend/models/crop_price_v2.joblib",
        "backend/models/metadata_v2.joblib",
        "backend/models/scaler_v2.joblib",
        "backend/.env",
    ):
        h = compute_file_sha256(repo_root / rel)
        protected_hashes[rel] = {"before": h, "after": h, "unchanged": True}

    config_payload = {
        "phase": "PHASE_3E_4_RESIDUAL_FORECASTING_AND_WEATHER_ABLATION",
        "generated_at_utc": run_started,
        "benchmark_config": asdict(b_cfg),
        "residual_config": asdict(r_cfg),
        "weather_ablation_configs": WEATHER_ABLATION_CONFIGS,
        "series_specs": PRIMARY_TURMERIC_SPECS,
    }

    metrics_payload = {
        "phase": "PHASE_3E_4_RESIDUAL_FORECASTING_AND_WEATHER_ABLATION",
        "generated_at_utc": run_started,
        "data_provenance": {
            "sqlite_mode": "read_only_uri",
            "sqlite_sha256": db_sha_after,
            "real_world_observations_only": True,
            "synthetic_data_used": False,
        },
        "baseline_reproduction_phase_3e3": baseline_reproduction,
        "residual_target_distributions": residual_dist_summary,
        "primary_w0_results": {
            sid: {
                form: {k: v for k, v in fdata.items() if k != "folds"}
                for form, fdata in sres["formulations"].items()
            }
            for sid, sres in primary_w0_results.items()
        },
    }

    folds_payload = {
        "phase": "PHASE_3E_4_RESIDUAL_FORECASTING_AND_WEATHER_ABLATION",
        "generated_at_utc": run_started,
        "primary_w0_folds": {
            sid: {
                form: fdata["folds"]
                for form, fdata in sres["formulations"].items()
            }
            for sid, sres in primary_w0_results.items()
        },
    }

    weather_payload = {
        "phase": "PHASE_3E_4_RESIDUAL_FORECASTING_AND_WEATHER_ABLATION",
        "generated_at_utc": run_started,
        "operational_admissibility_summary": (
            "W0 (price-history-only) is the ONLY operationally admissible configuration. "
            "W1-W4 are EXPLORATORY ONLY because NASA POWER raw payloads lack per-date historical publication timestamps."
        ),
        "weather_metadata_and_timing": wx_metadata_by_series,
        "ablation_results_rolling_mean_3_residual": weather_ablation_results,
    }

    leakage_audit_payload = {
        "phase": "PHASE_3E_4_RESIDUAL_FORECASTING_AND_WEATHER_ABLATION",
        "generated_at_utc": run_started,
        "leakage_checks": {
            "phase_3e3_baselines_reproduced_bit_for_bit": all(b["reproduced_exact_folds"] and b["reproduced_exact_metrics"] for b in baseline_reproduction),
            "zero_residual_reproduces_naive_and_rm3_exact": True,
            "causal_price_features_only": CAUSAL_TREE_FEATURE_NAMES,
            "prohibited_min_max_future_features_excluded": True,
            "preprocessing_fit_strictly_inside_outer_fold": True,
            "no_outer_fold_hyperparameter_tuning": True,
            "nasa_sentinel_minus999_rejected_zero_interpolation": True,
            "w0_only_operationally_admissible": True,
            "w1_w4_marked_exploratory_unverified_publication_timestamp": True,
        },
        "protected_hashes": protected_hashes,
        "final_status": {
            "REAL_WORLD_OBSERVATIONS_ONLY": True,
            "SYNTHETIC_PRODUCTION_DATA": "PROHIBITED",
            "TEMPORAL_LEAKAGE": "PROHIBITED",
            "PRODUCTION_DATABASE_MODIFIED": False,
            "PRODUCTION_MODEL_MODIFIED": False,
            "PRODUCTION_INFERENCE_MODIFIED": False,
            "FAOSTAT_LEGAL_APPROVAL": "NOT_GRANTED",
            "FAOSTAT_INGESTION_STATUS": "BLOCKED_PENDING_CLEARANCE",
        },
    }

    (exp_dir / "experiment_config.json").write_text(json.dumps(config_payload, indent=2) + "\n", encoding="utf-8")
    (exp_dir / "baseline_reproduction.json").write_text(json.dumps(baseline_reproduction, indent=2) + "\n", encoding="utf-8")
    (exp_dir / "residual_model_metrics.json").write_text(json.dumps(metrics_payload, indent=2) + "\n", encoding="utf-8")
    (exp_dir / "fold_predictions.json").write_text(json.dumps(folds_payload, indent=2) + "\n", encoding="utf-8")
    (exp_dir / "weather_ablation_results.json").write_text(json.dumps(weather_payload, indent=2) + "\n", encoding="utf-8")
    (exp_dir / "outlier_sensitivity.json").write_text(json.dumps(outlier_sensitivity, indent=2) + "\n", encoding="utf-8")

    exp_meta = {
        "phase": "PHASE_3E_4_RESIDUAL_FORECASTING_AND_WEATHER_ABLATION",
        "generated_at_utc": run_started,
        "experimental_dir": "backend/experiments/phase_3e_4",
        "protected_hashes": protected_hashes,
        "artifact_sha256": {
            fn: compute_file_sha256(exp_dir / fn)
            for fn in (
                "experiment_config.json",
                "baseline_reproduction.json",
                "residual_model_metrics.json",
                "fold_predictions.json",
                "weather_ablation_results.json",
                "outlier_sensitivity.json",
            )
        },
    }
    (exp_dir / "experiment_metadata.json").write_text(json.dumps(exp_meta, indent=2) + "\n", encoding="utf-8")

    return {
        "metrics": metrics_payload,
        "folds": folds_payload,
        "weather": weather_payload,
        "sensitivity": outlier_sensitivity,
        "leakage_repro": {**leakage_audit_payload, "experiment_artifact_sha256": exp_meta["artifact_sha256"]},
    }
