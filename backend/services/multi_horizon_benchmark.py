"""Phase 3E.5: Multi-market, multi-horizon (h=1, 3, 7) statistical benchmarking harness.

Evaluates purely causal statistical baselines (`naive_last`, `rolling_mean_3`, `rolling_mean_5`,
`rolling_mean_7`) across verified Indian Wheat markets and Nizamabad Turmeric anchors without ML
complexity, pooling, cross-market leakage, or synthetic prices.
"""

from __future__ import annotations

import json
import math
import sqlite3
import statistics
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from services.residual_benchmark import moving_block_bootstrap_paired_diff
from services.walk_forward_benchmark import (
    BenchmarkConfig,
    _compute_metrics,
    compute_file_sha256,
    fetch_series_records,
    open_readonly_sqlite,
    sort_observations_chronologically,
)


HORIZONS: Tuple[int, ...] = (1, 3, 7)

CANDIDATE_WHEAT_MARKET_IDS: List[Dict[str, str]] = [
    {
        "market_id": "IN_AGMARKNET_madhya_pradesh_dhar_badnawar_apmc",
        "market_display": "Badnawar APMC",
        "state": "Madhya Pradesh",
        "district": "Dhar",
        "cohort": "MP_UP_EXPANSION",
    },
    {
        "market_id": "IN_AGMARKNET_uttar_pradesh_lucknow_banthara_apmc",
        "market_display": "Banthara APMC",
        "state": "Uttar Pradesh",
        "district": "Lucknow",
        "cohort": "MP_UP_EXPANSION",
    },
    {
        "market_id": "IN_AGMARKNET_madhya_pradesh_chhatarpur_bijawar_apmc",
        "market_display": "Bijawar APMC",
        "state": "Madhya Pradesh",
        "district": "Chhatarpur",
        "cohort": "MP_UP_EXPANSION",
    },
    {
        "market_id": "IN_AGMARKNET_madhya_pradesh_raisen_begamganj_apmc",
        "market_display": "Begamganj APMC",
        "state": "Madhya Pradesh",
        "district": "Raisen",
        "cohort": "MP_UP_EXPANSION",
    },
    {
        "market_id": "IN_AGMARKNET_punjab_fazilka_abohar_apmc",
        "market_display": "Abohar APMC",
        "state": "Punjab",
        "district": "Fazilka",
        "cohort": "PUNJAB_EXISTING",
    },
    {
        "market_id": "IN_AGMARKNET_punjab_nawanshahr_nawanshahar_apmc",
        "market_display": "Nawanshahar APMC",
        "state": "Punjab",
        "district": "Nawanshahr",
        "cohort": "PUNJAB_EXISTING",
    },
]

TURMERIC_REFERENCE_SPECS: List[Dict[str, Any]] = [
    {
        "series_id": "turmeric_nizamabad_finger_local",
        "cohort": "TELANGANA_TURMERIC_REFERENCE",
        "canonical_crop_id": "turmeric",
        "canonical_market_id": "india_telangana_nizamabad_nizamabad-turmeric-yard",
        "market_display": "Nizamabad APMC",
        "state": "Telangana",
        "district": "Nizamabad",
        "variety": "Finger",
        "grade": "Local",
        "initial_training_window": 60,
    },
    {
        "series_id": "turmeric_nizamabad_bulb_local",
        "cohort": "TELANGANA_TURMERIC_REFERENCE",
        "canonical_crop_id": "turmeric",
        "canonical_market_id": "india_telangana_nizamabad_nizamabad-turmeric-yard",
        "market_display": "Nizamabad APMC",
        "state": "Telangana",
        "district": "Nizamabad",
        "variety": "Bulb",
        "grade": "Local",
        "initial_training_window": 60,
    },
]

STATISTICAL_BASELINES: Tuple[str, ...] = (
    "naive_last",
    "rolling_mean_3",
    "rolling_mean_5",
    "rolling_mean_7",
)


@dataclass(frozen=True)
class MultiHorizonConfig:
    wheat_initial_training_window: int = 30
    turmeric_initial_training_window: int = 60
    max_step_gap_days: int = 14
    min_eval_predictions: int = 20
    seasonal_min_calendar_days: int = 730
    near_zero_price_threshold: float = 1.0
    bootstrap_block_size: int = 7
    bootstrap_samples: int = 2000
    bootstrap_seed: int = 42


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _slug(text: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in text.strip().lower()).strip("_")


def screen_bucket(distinct_dates: int) -> str:
    if distinct_dates < 20:
        return "EXPLORATORY"
    if distinct_dates < 50:
        return "LIMITED"
    if distinct_dates < 100:
        return "MODERATE"
    return "STRONGER_CANDIDATE"


def discover_all_wheat_series(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    """Enumerate every distinct (market_id, variety, grade) Wheat series across the 6 verified markets."""
    specs: List[Dict[str, Any]] = []
    for m_info in CANDIDATE_WHEAT_MARKET_IDS:
        mid = m_info["market_id"]
        groups = conn.execute(
            """
            SELECT COALESCE(variety, '') AS variety, COALESCE(grade, '') AS grade, COUNT(*) AS cnt
            FROM market_observations
            WHERE canonical_crop_id = 'wheat'
              AND canonical_market_id = ?
            GROUP BY COALESCE(variety, ''), COALESCE(grade, '')
            ORDER BY cnt DESC, variety ASC, grade ASC
            """,
            (mid,),
        ).fetchall()
        for g in groups:
            var = str(g["variety"])
            grd = str(g["grade"])
            sid = f"wheat_{_slug(m_info['market_display'])}_{_slug(var)}_{_slug(grd)}"
            specs.append(
                {
                    "series_id": sid,
                    "cohort": m_info["cohort"],
                    "canonical_crop_id": "wheat",
                    "canonical_market_id": mid,
                    "market_display": m_info["market_display"],
                    "state": m_info["state"],
                    "district": m_info["district"],
                    "variety": var,
                    "grade": grd,
                    "initial_training_window": 30,
                }
            )
    return specs


def audit_series_quality_and_horizons(
    rows: Sequence[Dict[str, Any]],
    spec: Dict[str, Any],
    cfg: MultiHorizonConfig = MultiHorizonConfig(),
) -> Dict[str, Any]:
    """Validate single crop-market-variety-grade series & compute h=1, 3, 7 eligibility."""
    rows = sort_observations_chronologically(rows)
    n = len(rows)
    init_w = int(spec.get("initial_training_window", cfg.wheat_initial_training_window))

    if n == 0:
        return {"series_id": spec["series_id"], "observation_count": 0, "eligible_any_horizon": False}

    dates_str = [str(r["arrival_date"]) for r in rows]
    parsed_dates = [date.fromisoformat(d) for d in dates_str]
    distinct_dates = len(set(dates_str))
    dup_dates = sorted({d for d in dates_str if dates_str.count(d) > 1})
    units = sorted({str(r.get("price_unit") or "") for r in rows})
    statuses = sorted({str(r.get("verification_status") or "") for r in rows})
    sources = sorted({str(r.get("source_dataset_id") or "") for r in rows})
    modals = [float(r["modal_price"]) for r in rows]

    invalid_modals = [r["arrival_date"] for r in rows if r.get("modal_price") is None or float(r["modal_price"]) <= 0]
    gaps = [(parsed_dates[i] - parsed_dates[i - 1]).days for i in range(1, n)]
    max_gap = max(gaps) if gaps else 0
    med_gap = round(float(statistics.median(gaps)), 2) if gaps else 0.0
    cal_span = (parsed_dates[-1] - parsed_dates[0]).days if n >= 2 else 0

    # Flag spread or day-over-day price anomalies WITHOUT removing them
    q_flags: List[Dict[str, Any]] = []
    for r in rows:
        min_p, max_p, mod_p = float(r["min_price"]), float(r["max_price"]), float(r["modal_price"])
        if min_p > 0 and (max_p / min_p) > 3.0:
            q_flags.append(
                {
                    "arrival_date": r["arrival_date"],
                    "flag": "wide_intraday_spread_gt_3x",
                    "min_price": min_p,
                    "max_price": max_p,
                    "modal_price": mod_p,
                    "ratio": round(max_p / min_p, 2),
                }
            )
    med_modal = statistics.median(modals)
    for r in rows:
        mod_p = float(r["modal_price"])
        if med_modal > 0 and (mod_p > med_modal * 1.4 or mod_p < med_modal * 0.6):
            q_flags.append(
                {
                    "arrival_date": r["arrival_date"],
                    "flag": "modal_price_extreme_deviation_gt_40pct_from_median",
                    "modal_price": mod_p,
                    "series_median": round(med_modal, 2),
                }
            )

    quality_errors: List[str] = []
    if dup_dates:
        quality_errors.append(f"duplicate_arrival_dates:{len(dup_dates)}")
    if invalid_modals:
        quality_errors.append(f"invalid_modal_price:{len(invalid_modals)}")
    if units != ["INR/quintal"]:
        quality_errors.append(f"inconsistent_units:{units}")
    if n < init_w:
        quality_errors.append(f"insufficient_rows_for_init_window:{n}<{init_w}")

    horizon_elig: Dict[str, Any] = {}
    any_elig = False
    for h in HORIZONS:
        valid_cnt = 0
        excl_cnt = 0
        if not quality_errors and n > init_w + h - 1:
            for origin_idx in range(init_w - 1, n - h):
                step_gaps = [(parsed_dates[origin_idx + s + 1] - parsed_dates[origin_idx + s]).days for s in range(h)]
                if all(1 <= g <= cfg.max_step_gap_days for g in step_gaps):
                    valid_cnt += 1
                else:
                    excl_cnt += 1
        h_ok = (len(quality_errors) == 0) and (valid_cnt >= cfg.min_eval_predictions)
        if h_ok:
            any_elig = True
        horizon_elig[f"h={h}"] = {
            "observation_steps": h,
            "eligible": h_ok,
            "status": "ELIGIBLE" if h_ok else "INSUFFICIENT_DATA",
            "valid_eval_transitions": valid_cnt,
            "excluded_transitions_gap_gt_14d": excl_cnt,
            "reason": (
                "ELIGIBLE"
                if h_ok
                else ("; ".join(quality_errors) if quality_errors else f"valid_eval_transitions={valid_cnt}<{cfg.min_eval_predictions}")
            ),
        }

    seasonal_ok = cal_span >= cfg.seasonal_min_calendar_days
    return {
        "series_id": spec["series_id"],
        "cohort": spec["cohort"],
        "identity": {
            "canonical_crop_id": spec["canonical_crop_id"],
            "canonical_market_id": spec["canonical_market_id"],
            "market_display": spec["market_display"],
            "state": spec["state"],
            "district": spec["district"],
            "variety": spec["variety"],
            "grade": spec["grade"],
        },
        "screening_bucket": screen_bucket(distinct_dates),
        "observation_count": n,
        "distinct_dates": distinct_dates,
        "duplicate_dates_count": len(dup_dates),
        "first_date": dates_str[0],
        "last_date": dates_str[-1],
        "calendar_span_days": cal_span,
        "max_gap_days": max_gap,
        "median_gap_days": med_gap,
        "units": units,
        "verification_statuses": statuses,
        "source_dataset_ids": sources,
        "modal_price_distribution": {
            "min": round(min(modals), 2),
            "median": round(float(med_modal), 2),
            "mean": round(float(statistics.mean(modals)), 2),
            "max": round(max(modals), 2),
            "stdev": round(float(statistics.stdev(modals)), 2) if n >= 2 else 0.0,
        },
        "outlier_flags_count": len(q_flags),
        "outlier_flags": q_flags[:25],
        "quality_errors": quality_errors,
        "initial_training_window": init_w,
        "horizon_eligibility": horizon_elig,
        "seasonal_naive_eligibility": {
            "eligible": seasonal_ok,
            "status": "ELIGIBLE" if seasonal_ok else "NOT_EVALUATED",
            "reason": f"calendar_span={cal_span}d (< {cfg.seasonal_min_calendar_days}d / 2 annual cycles)",
        },
        "eligible_any_horizon": any_elig,
    }


def run_multi_horizon_series_benchmark(
    rows: Sequence[Dict[str, Any]],
    spec: Dict[str, Any],
    cfg: MultiHorizonConfig = MultiHorizonConfig(),
) -> Dict[str, Any]:
    """Evaluate causal statistical baselines across h=1, h=3, h=7 for one isolated series."""
    eligibility = audit_series_quality_and_horizons(rows, spec, cfg)
    if not eligibility["eligible_any_horizon"]:
        return {
            "series_id": spec["series_id"],
            "cohort": spec["cohort"],
            "identity": eligibility["identity"],
            "eligibility": eligibility,
            "horizons": {},
        }

    rows = sort_observations_chronologically(rows)
    n = len(rows)
    init_w = int(spec.get("initial_training_window", cfg.wheat_initial_training_window))
    parsed_dates = [date.fromisoformat(str(r["arrival_date"])) for r in rows]
    modals = [float(r["modal_price"]) for r in rows]

    # Causal in-window 1-step naive scale denominator across valid <=14d training transitions
    init_diffs = [
        abs(modals[k + 1] - modals[k])
        for k in range(init_w - 1)
        if 1 <= (parsed_dates[k + 1] - parsed_dates[k]).days <= cfg.max_step_gap_days
    ]
    mase_denom = float(sum(init_diffs) / len(init_diffs)) if init_diffs else None

    b_cfg = BenchmarkConfig(near_zero_price_threshold=cfg.near_zero_price_threshold)
    horizon_results: Dict[str, Any] = {}

    for h in HORIZONS:
        h_key = f"h={h}"
        if not eligibility["horizon_eligibility"][h_key]["eligible"]:
            horizon_results[h_key] = {
                "horizon_steps": h,
                "status": "INSUFFICIENT_DATA",
                "reason": eligibility["horizon_eligibility"][h_key]["reason"],
                "models": {},
                "folds": [],
                "excluded_folds": [],
            }
            continue

        preds_by_model: Dict[str, List[float]] = {m: [] for m in STATISTICAL_BASELINES}
        actuals: List[float] = []
        naive_preds: List[float] = []
        rm3_preds: List[float] = []
        folds: List[Dict[str, Any]] = []
        excluded: List[Dict[str, Any]] = []
        cal_horizons: List[int] = []

        for origin_idx in range(init_w - 1, n - h):
            target_idx = origin_idx + h
            step_gaps = [(parsed_dates[origin_idx + s + 1] - parsed_dates[origin_idx + s]).days for s in range(h)]
            cal_days = (parsed_dates[target_idx] - parsed_dates[origin_idx]).days
            origin_date = str(rows[origin_idx]["arrival_date"])
            target_date = str(rows[target_idx]["arrival_date"])

            if not all(1 <= g <= cfg.max_step_gap_days for g in step_gaps):
                excluded.append(
                    {
                        "origin_idx": origin_idx,
                        "horizon_steps": h,
                        "forecast_origin_date": origin_date,
                        "target_date": target_date,
                        "calendar_days_between": cal_days,
                        "max_intervening_step_gap_days": max(step_gaps),
                        "exclusion_reason": f"intervening_gap_exceeds_{cfg.max_step_gap_days}_days",
                    }
                )
                continue

            # Strictly causal historical prefix [0..origin_idx]
            obs_modals = modals[: origin_idx + 1]
            actual = modals[target_idx]
            p_naive = obs_modals[-1]
            p_rm3 = float(sum(obs_modals[-3:]) / 3.0)
            p_rm5 = float(sum(obs_modals[-5:]) / 5.0)
            p_rm7 = float(sum(obs_modals[-7:]) / 7.0)

            model_preds = {
                "naive_last": round(p_naive, 4),
                "rolling_mean_3": round(p_rm3, 4),
                "rolling_mean_5": round(p_rm5, 4),
                "rolling_mean_7": round(p_rm7, 4),
            }
            for m, pval in model_preds.items():
                preds_by_model[m].append(pval)
            actuals.append(actual)
            naive_preds.append(p_naive)
            rm3_preds.append(p_rm3)
            cal_horizons.append(cal_days)

            folds.append(
                {
                    "fold_index": len(folds),
                    "series_id": spec["series_id"],
                    "horizon_steps": h,
                    "forecast_origin_date": origin_date,
                    "evaluation_date": target_date,
                    "calendar_days_horizon": cal_days,
                    "max_intervening_gap_days": max(step_gaps),
                    "train_observation_count": origin_idx + 1,
                    "actual_modal_price": round(actual, 4),
                    "predictions": model_preds,
                }
            )

        rm3_errors = [abs(a - p) for a, p in zip(actuals, rm3_preds)]
        naive_errors = [abs(a - p) for a, p in zip(actuals, naive_preds)]
        rm3_mae = sum(rm3_errors) / len(rm3_errors)
        rm3_rmse = math.sqrt(sum((a - p) ** 2 for a, p in zip(actuals, rm3_preds)) / len(actuals))

        models_summary: Dict[str, Any] = {}
        for m in STATISTICAL_BASELINES:
            p_list = preds_by_model[m]
            m_metrics = _compute_metrics(actuals, p_list, naive_preds, mase_denom, b_cfg)
            m_errors = [abs(a - p) for a, p in zip(actuals, p_list)]

            paired_vs_naive = [me - ne for me, ne in zip(m_errors, naive_errors)]
            paired_vs_rm3 = [me - re for me, re in zip(m_errors, rm3_errors)]
            imp_naive_cnt = sum(1 for d in paired_vs_naive if d < -1e-9)
            imp_rm3_cnt = sum(1 for d in paired_vs_rm3 if d < -1e-9)
            boot_vs_naive = moving_block_bootstrap_paired_diff(
                paired_vs_naive,
                block_size=cfg.bootstrap_block_size,
                n_boot=cfg.bootstrap_samples,
                seed=cfg.bootstrap_seed,
            )

            m_imp_rm3 = (rm3_mae - m_metrics["mae"]) / rm3_mae * 100.0 if rm3_mae > 1e-9 else None
            r_imp_rm3 = (rm3_rmse - m_metrics["rmse"]) / rm3_rmse * 100.0 if rm3_rmse > 1e-9 else None

            # Worst 3 folds
            fold_err_list = sorted(
                [
                    {
                        "forecast_origin_date": f["forecast_origin_date"],
                        "evaluation_date": f["evaluation_date"],
                        "calendar_days_horizon": f["calendar_days_horizon"],
                        "actual_modal_price": f["actual_modal_price"],
                        "predicted": f["predictions"][m],
                        "abs_error": round(abs(f["actual_modal_price"] - f["predictions"][m]), 4),
                    }
                    for f in folds
                ],
                key=lambda x: x["abs_error"],
                reverse=True,
            )[:3]

            models_summary[m] = {
                "status": "EVALUATED",
                **m_metrics,
                "mae_improvement_vs_rm3_pct": round(m_imp_rm3, 4) if m_imp_rm3 is not None else None,
                "rmse_improvement_vs_rm3_pct": round(r_imp_rm3, 4) if r_imp_rm3 is not None else None,
                "pct_folds_improved_over_naive": round(imp_naive_cnt / len(folds) * 100.0, 2),
                "pct_folds_improved_over_rm3": round(imp_rm3_cnt / len(folds) * 100.0, 2),
                "median_paired_diff_vs_naive": round(float(statistics.median(paired_vs_naive)), 4),
                "median_paired_diff_vs_rm3": round(float(statistics.median(paired_vs_rm3)), 4),
                "block_bootstrap_ci95_diff_vs_naive": boot_vs_naive,
                "worst_3_folds": fold_err_list,
            }

        models_summary["seasonal_naive"] = {
            "status": eligibility["seasonal_naive_eligibility"]["status"],
            "reason": eligibility["seasonal_naive_eligibility"]["reason"],
        }

        best_model = min(
            STATISTICAL_BASELINES,
            key=lambda m_id: models_summary[m_id]["mae"],
        )

        horizon_results[h_key] = {
            "horizon_steps": h,
            "status": "EVALUATED",
            "n_valid_folds": len(folds),
            "n_excluded_folds": len(excluded),
            "calendar_days_span_summary": {
                "min": min(cal_horizons),
                "median": round(float(statistics.median(cal_horizons)), 2),
                "mean": round(float(statistics.mean(cal_horizons)), 2),
                "max": max(cal_horizons),
            },
            "best_baseline_by_mae": best_model,
            "models": models_summary,
            "folds": folds,
            "excluded_folds": excluded,
        }

    return {
        "series_id": spec["series_id"],
        "cohort": spec["cohort"],
        "identity": eligibility["identity"],
        "eligibility": eligibility,
        "horizons": horizon_results,
    }


def build_cross_market_comparison(series_results: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Compare within-market and cross-market baseline generalization WITHOUT pooling raw prices."""
    wheat_strong = [
        r
        for r in series_results
        if r["cohort"] in ("MP_UP_EXPANSION", "PUNJAB_EXISTING")
        and r["eligibility"]["screening_bucket"] == "STRONGER_CANDIDATE"
        and r["horizons"]
    ]
    wheat_moderate = [
        r
        for r in series_results
        if r["cohort"] in ("MP_UP_EXPANSION", "PUNJAB_EXISTING")
        and r["eligibility"]["screening_bucket"] == "MODERATE"
        and r["horizons"]
    ]
    turmeric_refs = [r for r in series_results if r["cohort"] == "TELANGANA_TURMERIC_REFERENCE" and r["horizons"]]

    def _summarize_group(group: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        by_h: Dict[str, Any] = {}
        for h in HORIZONS:
            hk = f"h={h}"
            rows_h = []
            for s in group:
                hdata = s["horizons"].get(hk, {})
                if hdata.get("status") != "EVALUATED":
                    continue
                ms = hdata["models"]
                best_m = hdata["best_baseline_by_mae"]
                rm3 = ms["rolling_mean_3"]
                nv = ms["naive_last"]
                rows_h.append(
                    {
                        "series_id": s["series_id"],
                        "market": s["identity"]["market_display"],
                        "state": s["identity"]["state"],
                        "variety": s["identity"]["variety"],
                        "grade": s["identity"]["grade"],
                        "n_folds": hdata["n_valid_folds"],
                        "median_calendar_days": hdata["calendar_days_span_summary"]["median"],
                        "best_baseline": best_m,
                        "naive_mae": nv["mae"],
                        "naive_mdape_pct": nv["mdape_pct"],
                        "rm3_mae": rm3["mae"],
                        "rm3_mdape_pct": rm3["mdape_pct"],
                        "rm3_mase": rm3["mase"],
                        "rm3_vs_naive_pct": rm3["mae_improvement_vs_naive_pct"],
                        "rm3_win_pct_vs_naive": rm3["pct_folds_improved_over_naive"],
                        "rm3_ci95_diff_vs_naive": rm3["block_bootstrap_ci95_diff_vs_naive"],
                        "rm5_mae": ms["rolling_mean_5"]["mae"],
                        "rm7_mae": ms["rolling_mean_7"]["mae"],
                    }
                )
            # Unweighted cross-series means (never pooled by sample count)
            if rows_h:
                rm3_beats_naive_count = sum(1 for r in rows_h if r["rm3_vs_naive_pct"] > 0)
                rm3_consistent_ci_count = sum(
                    1
                    for r in rows_h
                    if r["rm3_vs_naive_pct"] > 0 and r["rm3_ci95_diff_vs_naive"].get("includes_zero") is False
                )
                by_h[hk] = {
                    "series_evaluated_count": len(rows_h),
                    "unweighted_mean_naive_mae": round(statistics.mean(r["naive_mae"] for r in rows_h), 2),
                    "unweighted_mean_rm3_mae": round(statistics.mean(r["rm3_mae"] for r in rows_h), 2),
                    "unweighted_mean_naive_mdape_pct": round(statistics.mean(r["naive_mdape_pct"] for r in rows_h), 2),
                    "unweighted_mean_rm3_mdape_pct": round(statistics.mean(r["rm3_mdape_pct"] for r in rows_h), 2),
                    "unweighted_mean_rm3_mase": round(statistics.mean(r["rm3_mase"] for r in rows_h), 4),
                    "series_where_rm3_beats_naive": rm3_beats_naive_count,
                    "series_where_rm3_ci95_excludes_zero": rm3_consistent_ci_count,
                    "series_breakdown": rows_h,
                }
        return by_h

    return {
        "pooling_policy": "ZERO_RAW_PRICE_POOLING_SERIES_AND_MARKETS_EVALUATED_SEPARATELY",
        "wheat_stronger_candidates_summary": _summarize_group(wheat_strong),
        "wheat_moderate_candidates_summary": _summarize_group(wheat_moderate),
        "turmeric_reference_summary": _summarize_group(turmeric_refs),
    }


def run_phase_3e5_benchmarks(
    db_path: Path,
    exp_dir: Path,
    repo_root: Path,
    source_probe_json_path: Optional[Path] = None,
    ingest_results_json_path: Optional[Path] = None,
    cfg: MultiHorizonConfig = MultiHorizonConfig(),
) -> Dict[str, Any]:
    """Run complete Phase 3E.5 read-only multi-horizon benchmark suite and emit all experiment outputs."""
    exp_dir = Path(exp_dir)
    exp_dir.mkdir(parents=True, exist_ok=True)
    run_started = _utc_now_iso()
    db_sha = compute_file_sha256(db_path)

    conn = open_readonly_sqlite(db_path)
    try:
        wheat_specs = discover_all_wheat_series(conn)
        all_specs = wheat_specs + TURMERIC_REFERENCE_SPECS

        series_results: List[Dict[str, Any]] = []
        for sp in all_specs:
            rows = fetch_series_records(conn, sp)
            series_results.append(run_multi_horizon_series_benchmark(rows, sp, cfg))

        # Verify SQLite integrity & uniqueness read-only
        integrity_res = conn.execute("PRAGMA integrity_check").fetchone()[0]
        fk_res = conn.execute("PRAGMA foreign_key_check").fetchall()
        total_obs = conn.execute("SELECT COUNT(*) FROM market_observations").fetchone()[0]
        dup_keys_cnt = conn.execute(
            """
            SELECT COUNT(*) FROM (
                SELECT arrival_date, state, district, market, commodity, variety, grade, COUNT(*) c
                FROM market_observations
                GROUP BY arrival_date, state, district, market, commodity, variety, grade
                HAVING c > 1
            )
            """
        ).fetchone()[0]
        unmapped_remaining = conn.execute("SELECT COUNT(*) FROM unmapped_markets").fetchone()[0]
    finally:
        conn.close()

    if integrity_res != "ok" or fk_res or dup_keys_cnt != 0:
        raise RuntimeError(f"SQLite integrity violation: integrity={integrity_res}, fk={fk_res}, dups={dup_keys_cnt}")

    # Load optional probe & ingest artifacts
    source_cov = json.loads(source_probe_json_path.read_text(encoding="utf-8")) if source_probe_json_path and source_probe_json_path.exists() else {}
    ingest_res = json.loads(ingest_results_json_path.read_text(encoding="utf-8")) if ingest_results_json_path and ingest_results_json_path.exists() else {}

    cross_market = build_cross_market_comparison(series_results)

    config_payload = {
        "phase": "PHASE_3E_5_MULTI_MARKET_MULTI_HORIZON_BENCHMARK",
        "generated_at_utc": run_started,
        "horizons_observation_steps": list(HORIZONS),
        "config": asdict(cfg),
        "statistical_baselines": list(STATISTICAL_BASELINES),
        "complex_ml_excluded": True,
        "weather_feature_policy": "EXPLORATORY_ONLY_EXCLUDED_FROM_PRIMARY_BENCHMARK",
        "evaluated_market_cohorts": CANDIDATE_WHEAT_MARKET_IDS,
    }

    eligibility_payload = {
        "phase": "PHASE_3E_5_MULTI_MARKET_MULTI_HORIZON_BENCHMARK",
        "generated_at_utc": run_started,
        "total_series_audited": len(series_results),
        "eligible_series_count": sum(1 for r in series_results if r["eligibility"]["eligible_any_horizon"]),
        "series_eligibility": [r["eligibility"] for r in series_results],
    }

    metrics_payload = {
        "phase": "PHASE_3E_5_MULTI_MARKET_MULTI_HORIZON_BENCHMARK",
        "generated_at_utc": run_started,
        "data_provenance": {
            "sqlite_sha256": db_sha,
            "total_active_observations": total_obs,
            "real_market_data_only": True,
            "synthetic_price_generation": "PROHIBITED",
        },
        "series_metrics": [
            {
                "series_id": r["series_id"],
                "cohort": r["cohort"],
                "identity": r["identity"],
                "screening_bucket": r["eligibility"]["screening_bucket"],
                "horizons": {
                    hk: {k: v for k, v in hdata.items() if k not in ("folds", "excluded_folds")}
                    for hk, hdata in r["horizons"].items()
                },
            }
            for r in series_results
            if r["horizons"]
        ],
    }

    folds_payload = {
        "phase": "PHASE_3E_5_MULTI_MARKET_MULTI_HORIZON_BENCHMARK",
        "generated_at_utc": run_started,
        "series_folds": [
            {
                "series_id": r["series_id"],
                "cohort": r["cohort"],
                "identity": r["identity"],
                "horizons": {
                    hk: {
                        "n_valid_folds": hdata.get("n_valid_folds", 0),
                        "n_excluded_folds": hdata.get("n_excluded_folds", 0),
                        "folds": hdata.get("folds", []),
                        "excluded_folds": hdata.get("excluded_folds", []),
                    }
                    for hk, hdata in r["horizons"].items()
                },
            }
            for r in series_results
            if r["horizons"]
        ],
    }

    protected_hashes = {
        "backend/data/agropulse_market.db": {"after": db_sha},
    }
    for rel in (
        "backend/models/crop_price_v2.joblib",
        "backend/models/metadata_v2.joblib",
        "backend/models/scaler_v2.joblib",
        "backend/.env",
    ):
        protected_hashes[rel] = {"sha256": compute_file_sha256(repo_root / rel)}

    integrity_payload = {
        "phase": "PHASE_3E_5_MULTI_MARKET_MULTI_HORIZON_BENCHMARK",
        "generated_at_utc": run_started,
        "backup_file": "backend/data/agropulse_market.db.pre_3e5_backup.db",
        "sqlite_integrity_check": integrity_res,
        "sqlite_foreign_key_violations": len(fk_res),
        "duplicate_composite_keys_market_observations": dup_keys_cnt,
        "total_active_observations_after": total_obs,
        "unmapped_markets_remaining": unmapped_remaining,
        "protected_hashes": protected_hashes,
        "acquisition_audit_counts": {
            k: ingest_res.get(k)
            for k in ("obs_before", "obs_after", "quarantined_before", "quarantined_after", "rejected_before", "rejected_after", "idempotency_rerun")
            if k in ingest_res
        },
        "final_status": {
            "REAL_MARKET_DATA_ONLY": True,
            "SYNTHETIC_PRICE_GENERATION": "PROHIBITED",
            "RANDOM_TRAIN_TEST_SPLIT": "PROHIBITED",
            "TEMPORAL_LEAKAGE": "PROHIBITED",
            "PRODUCTION_MODEL_RETRAINING": "NOT_AUTHORIZED",
            "FAOSTAT_LEGAL_APPROVAL": "NOT_GRANTED",
            "FAOSTAT_INGESTION_STATUS": "BLOCKED_PENDING_CLEARANCE",
        },
    }

    linkage_payload = {
        "phase": "PHASE_3E_5_MULTI_MARKET_MULTI_HORIZON_BENCHMARK",
        "generated_at_utc": run_started,
        "policy": "Authoritative exact LGD + AGMARKNET verification only; non-APMC historical market strings kept separate.",
        "pre_ingest_linkage": ingest_res.get("pre_link", {}),
        "post_ingest_linkage": ingest_res.get("post_link", {}),
    }

    coverage_payload = {
        "phase": "PHASE_3E_5_MULTI_MARKET_MULTI_HORIZON_BENCHMARK",
        "generated_at_utc": run_started,
        "official_api_resource": "35985678-0d79-46b4-9ed6-6f13308a1d24",
        "requested_window": "2024-01-01..2026-12-18",
        "source_probe_summary": source_cov,
        "ingest_runs_summary": ingest_res.get("ingest_runs", {}),
        "idempotency_rerun": ingest_res.get("idempotency_rerun", {}),
    }

    # Write isolated experiment directory artifacts
    exp_files = {
        "config.json": config_payload,
        "market_source_coverage.json": coverage_payload,
        "market_linkage_results.json": linkage_payload,
        "series_eligibility.json": eligibility_payload,
        "multi_horizon_fold_predictions.json": folds_payload,
        "multi_horizon_metrics.json": metrics_payload,
        "cross_market_comparison.json": cross_market,
    }
    for fn, pl in exp_files.items():
        (exp_dir / fn).write_text(json.dumps(pl, indent=2) + "\n", encoding="utf-8")

    exp_meta = {
        "phase": "PHASE_3E_5_MULTI_MARKET_MULTI_HORIZON_BENCHMARK",
        "generated_at_utc": run_started,
        "experimental_dir": "backend/experiments/phase_3e_5",
        "artifact_sha256": {fn: compute_file_sha256(exp_dir / fn) for fn in exp_files},
        "data_integrity": integrity_payload,
    }
    (exp_dir / "experiment_metadata.json").write_text(json.dumps(exp_meta, indent=2) + "\n", encoding="utf-8")

    return {
        "coverage": coverage_payload,
        "linkage": linkage_payload,
        "eligibility": eligibility_payload,
        "metrics": metrics_payload,
        "cross_market": cross_market,
        "integrity": integrity_payload,
        "folds": folds_payload,
    }
