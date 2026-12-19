"""Deterministic CLI runner for Phase 3E.5 Multi-Market Multi-Horizon Statistical Benchmarks."""

from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services.multi_horizon_benchmark import run_phase_3e5_benchmarks


def main() -> int:
    db_path = BACKEND_DIR / "data" / "agropulse_market.db"
    exp_dir = BACKEND_DIR / "experiments" / "phase_3e_5"
    probe_path = REPO_ROOT / "scratch_3e5_probe.json"
    ingest_path = REPO_ROOT / "scratch_3e5_ingest_results.json"

    res = run_phase_3e5_benchmarks(
        db_path=db_path,
        exp_dir=exp_dir,
        repo_root=REPO_ROOT,
        source_probe_json_path=probe_path,
        ingest_results_json_path=ingest_path,
    )

    out_map = {
        "PHASE_3E_5_MARKET_SOURCE_COVERAGE.json": res["coverage"],
        "PHASE_3E_5_MARKET_LINKAGE_AUDIT.json": res["linkage"],
        "PHASE_3E_5_SERIES_ELIGIBILITY.json": res["eligibility"],
        "PHASE_3E_5_MULTI_HORIZON_METRICS.json": res["metrics"],
        "PHASE_3E_5_CROSS_MARKET_COMPARISON.json": res["cross_market"],
        "PHASE_3E_5_DATA_INTEGRITY_REPORT.json": res["integrity"],
    }
    for fname, payload in out_map.items():
        (REPO_ROOT / fname).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    cm = res["cross_market"]
    for label, grp in (
        ("WHEAT STRONGER CANDIDATES", cm["wheat_stronger_candidates_summary"]),
        ("WHEAT MODERATE CANDIDATES", cm["wheat_moderate_candidates_summary"]),
        ("TURMERIC REFERENCE", cm["turmeric_reference_summary"]),
    ):
        print(f"=== {label} ===")
        for hk, hdata in grp.items():
            print(
                f"  [{hk}] n_series={hdata['series_evaluated_count']} "
                f"mean_naive_MAE={hdata['unweighted_mean_naive_mae']} ({hdata['unweighted_mean_naive_mdape_pct']}%) | "
                f"mean_rm3_MAE={hdata['unweighted_mean_rm3_mae']} ({hdata['unweighted_mean_rm3_mdape_pct']}%, MASE={hdata['unweighted_mean_rm3_mase']}) | "
                f"rm3_beats_naive={hdata['series_where_rm3_beats_naive']}/{hdata['series_evaluated_count']} "
                f"(CI95_excl0={hdata['series_where_rm3_ci95_excludes_zero']})"
            )
            for row in hdata["series_breakdown"]:
                ci = row["rm3_ci95_diff_vs_naive"]
                print(
                    f"    - {row['market']:16s} | {row['variety']:13s} | {row['grade']:7s} | "
                    f"folds={row['n_folds']:3d} medCal={row['median_calendar_days']:4.1f}d | "
                    f"best={row['best_baseline']:14s} | naive={row['naive_mae']:6.2f} rm3={row['rm3_mae']:6.2f} "
                    f"({row['rm3_vs_naive_pct']:+.2f}%, win={row['rm3_win_pct_vs_naive']:.1f}%, "
                    f"CI=[{ci.get('ci_95_low')},{ci.get('ci_95_high')}]) rm5={row['rm5_mae']:6.2f} rm7={row['rm7_mae']:6.2f}"
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
