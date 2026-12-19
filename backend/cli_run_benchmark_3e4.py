"""Deterministic CLI runner for Phase 3E.4 Residual Forecasting & Weather Ablation."""

from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services.residual_benchmark import run_phase_3e4_experiments


def main() -> int:
    db_path = BACKEND_DIR / "data" / "agropulse_market.db"
    exp_dir = BACKEND_DIR / "experiments" / "phase_3e_4"

    res = run_phase_3e4_experiments(
        db_path=db_path,
        exp_dir=exp_dir,
        repo_root=REPO_ROOT,
    )

    out_map = {
        "PHASE_3E_4_RESIDUAL_MODEL_METRICS.json": res["metrics"],
        "PHASE_3E_4_FOLD_PREDICTIONS.json": res["folds"],
        "PHASE_3E_4_WEATHER_ABLATION_REPORT.json": res["weather"],
        "PHASE_3E_4_OUTLIER_SENSITIVITY.json": res["sensitivity"],
        "PHASE_3E_4_LEAKAGE_AND_REPRODUCIBILITY_AUDIT.json": res["leakage_repro"],
    }
    for fname, payload in out_map.items():
        (REPO_ROOT / fname).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    for sid, sdata in res["metrics"]["primary_w0_results"].items():
        print(f"=== {sid} (W0 price-only) ===")
        for form, fdata in sdata.items():
            print(f"  Formulation: {form} (folds={fdata['n_valid_folds']})")
            for mid, mdata in fdata["models"].items():
                ci = mdata["paired_vs_rolling_mean_3"].get("block_bootstrap_ci95_mean_diff", {})
                pct_imp = mdata["paired_vs_rolling_mean_3"].get("pct_folds_improved_vs_rm3")
                print(
                    f"    - {mid}: MAE={mdata['mae']} RMSE={mdata['rmse']} MASE={mdata['mase']} "
                    f"vs_rm3={mdata['mae_improvement_vs_rm3_pct']}% imp_folds={pct_imp}% "
                    f"CI95=[{ci.get('ci_95_low')}, {ci.get('ci_95_high')}] ({mdata['evidence_verdict']})"
                )

    for sid, ab in res["weather"]["ablation_results_rolling_mean_3_residual"].items():
        print(f"=== Weather Ablation {sid} (rolling_mean_3_residual) ===")
        for wkey, wdata in ab.items():
            r10 = wdata["models"]["ridge_a10"]
            rf = wdata["models"]["rf_residual_d3"]
            print(
                f"  {wkey} (folds={wdata['n_valid_folds']}, excl={wdata['weather_missing_excluded_folds_count']}): "
                f"ridge_a10 MAE={r10['mae']} ({r10['mae_improvement_vs_rm3_pct']}% vs rm3), "
                f"rf_d3 MAE={rf['mae']} ({rf['mae_improvement_vs_rm3_pct']}% vs rm3)"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
