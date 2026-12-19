"""Deterministic CLI runner for Phase 3E.3 Walk-Forward Forecasting Benchmark Harness."""

from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services.walk_forward_benchmark import compute_file_sha256, run_phase_3e3_benchmark


def main() -> int:
    db_path = BACKEND_DIR / "data" / "agropulse_market.db"
    exp_dir = BACKEND_DIR / "experiments" / "phase_3e_3"

    results = run_phase_3e3_benchmark(
        db_path=db_path,
        exp_dir=exp_dir,
        repo_root=REPO_ROOT,
    )

    deliverables_map = {
        "PHASE_3E_3_SERIES_ELIGIBILITY.json": results["eligibility"],
        "PHASE_3E_3_BENCHMARK_METRICS.json": results["metrics"],
        "PHASE_3E_3_FOLD_PREDICTIONS.json": results["folds"],
        "PHASE_3E_3_LEAKAGE_AUDIT.json": results["leakage_audit"],
    }
    for fname, payload in deliverables_map.items():
        (REPO_ROOT / fname).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    repro_payload = {
        **results["reproducibility"],
        "root_deliverable_sha256": {
            fname: compute_file_sha256(REPO_ROOT / fname) for fname in deliverables_map
        },
        "final_status": {
            "REAL_WORLD_OBSERVATIONS_ONLY": True,
            "RANDOM_TRAIN_TEST_SPLIT": "PROHIBITED",
            "TEMPORAL_LEAKAGE": "PROHIBITED",
            "SYNTHETIC_PRODUCTION_DATA": "PROHIBITED",
            "PRODUCTION_MODEL_MODIFIED": False,
            "PRODUCTION_DATABASE_MODIFIED": False,
            "FAOSTAT_LEGAL_APPROVAL": "NOT_GRANTED",
            "FAOSTAT_INGESTION_STATUS": "BLOCKED_PENDING_CLEARANCE",
        },
    }
    (REPO_ROOT / "PHASE_3E_3_EXPERIMENT_REPRODUCIBILITY.json").write_text(
        json.dumps(repro_payload, indent=2) + "\n", encoding="utf-8"
    )

    for sm in results["metrics"]["series_metrics"]:
        sid = sm["series_id"]
        ew = sm["evaluation_window"]
        best = sm["best_evaluated_model_by_mae"]
        print(f"[{sid}] folds={ew['valid_folds']} excl={ew['excluded_folds_count']} best={best} ({sm['conclusion']})")
        for mname, mdata in sm["models"].items():
            if mdata.get("status") == "EVALUATED":
                print(
                    f"  - {mname}: MAE={mdata['mae']} RMSE={mdata['rmse']} MASE={mdata['mase']} "
                    f"MAPE={mdata['mape_pct']}% MdAPE={mdata['mdape_pct']}% imp_vs_naive={mdata['mae_improvement_vs_naive_pct']}%"
                )
            else:
                print(f"  - {mname}: {mdata.get('status')} ({mdata.get('reason')})")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
