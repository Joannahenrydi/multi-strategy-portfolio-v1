"""Recreate only historical sleeve holdings, never the prospective configuration."""

import json
import sys
from pathlib import Path

from scripts.evaluate_multi_strategy_v1 import (
    DEVELOPMENT,
    DUAL_UNIVERSE,
    DualMomentumConfig,
    run_dual_momentum,
    sha256,
    tsmom,
)
from scripts.verify_prospective_freeze import verify


def build(source):
    manifest = json.loads(Path("reports/multi_strategy_v1/run_manifest.json").read_text())
    if verify() or sha256(source) != manifest["source_data_sha256"]:
        raise ValueError("Frozen engine or input mismatch")
    data = tsmom.load_data(source, DEVELOPMENT[1])

    horizon_scores = tsmom.independent_horizon_scores(data)
    calibrations = {
        horizon: tsmom.calibrate(score, data["returns"])
        for horizon, score in horizon_scores.items()
    }
    if any(value["status"] != "ADMITTED" for value in calibrations.values()):
        raise RuntimeError(f"frozen TSMOM calibration failed: {calibrations}")
    tsmom_score = sum(
        horizon_scores[horizon] * calibrations[horizon]["slope"] for horizon in tsmom.HORIZONS
    ) / len(tsmom.HORIZONS)
    tsmom_result = tsmom.run_candidate(tsmom_score, data)
    if tsmom_result.status != "COMPLETED":
        raise RuntimeError(tsmom_result.reason)

    dual_close = data["close"][DUAL_UNIVERSE]
    _dual_daily, dual_weights, _dual_rebalances, _ = run_dual_momentum(
        dual_close, config=DualMomentumConfig(one_way_cost_bps=5)
    )
    dual_weights = dual_weights.reindex(columns=data["returns"].columns, fill_value=0.0)
    return data, tsmom_result.weights, dual_weights


if __name__ == "__main__":
    data, a, b = build(Path(sys.argv[1]))
    root = Path(sys.argv[2])
    root.mkdir(parents=True, exist_ok=True)
    for key, frame in {
        "returns": data["returns"],
        "adv": data["adv"],
        "trend": a,
        "dual": b,
    }.items():
        frame.to_parquet(root / f"{key}.parquet")
