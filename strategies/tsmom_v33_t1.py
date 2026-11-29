"""Standalone evaluator for the frozen TSMOM v33 T1 candidate only."""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd

from backtest.cross_asset import CrossAssetResult
from backtest.cross_asset_budget import RiskBudgetConfig, run_risk_budget_backtest
from backtest.engine import performance_metrics
from portfolio.optimizer import PortfolioCosts
from strategies.universe import UNIVERSE, asset_sleeves, factor_loadings

TRAIN = (pd.Timestamp("2008-01-02"), pd.Timestamp("2016-12-30"))
DEVELOPMENT = (pd.Timestamp("2017-01-03"), pd.Timestamp("2020-12-31"))
PROTOCOL = Path("docs/TSMOM_V33_T1_PROTOCOL.md")
HORIZONS = (63, 126, 252)
SKIP = 21
VOL_WINDOW = 60
MA_WINDOW = 200
DEAD_ZONE = 0.25
FACTOR_CAPS = pd.Series(
    {"equity": 0.50, "duration": 0.50, "credit": 0.30, "commodity": 0.50, "usd": 0.40}
)
SLEEVE_CAPS = pd.Series(
    {"equity": 0.60, "rates": 0.60, "credit": 0.40, "metals": 0.40,
     "commodity": 0.60, "usd": 0.30}
)
CONFIG = RiskBudgetConfig(
    rebalance_every=10,
    max_gross=1.0,
    max_name=0.10,
    max_turnover=0.25,
    max_participation=0.001,
    annual_volatility_cap=0.08,
    net_cap=0.60,
)
COSTS = PortfolioCosts(
    commission_bps=0,
    half_spread_bps=1,
    slippage_bps=1,
    impact_coefficient=0.10,
    borrow_annual=0.01,
    calendar_days=7,
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_data(path: Path, end: pd.Timestamp) -> dict[str, pd.DataFrame]:
    raw = pd.read_csv(path, parse_dates=["date"])
    raw = raw.loc[raw.date.le(end) & raw.symbol.isin(UNIVERSE)].copy()
    dates = pd.DatetimeIndex(sorted(raw.loc[raw.symbol.eq("SPY"), "date"].unique()))

    def pivot(field: str) -> pd.DataFrame:
        return raw.pivot(index="date", columns="symbol", values=field).reindex(
            index=dates, columns=UNIVERSE
        )

    close = pivot("adj_close")
    volume = pivot("volume")
    returns = close.pct_change(fill_method=None)
    adv = (pivot("close") * volume).rolling(60, min_periods=60).median().shift(1)
    history = returns.notna().rolling(252, min_periods=1).sum().shift(1)
    eligibility = returns.notna() & close.notna() & volume.gt(0) & adv.gt(0) & history.ge(252)
    return {"close": close, "returns": returns, "adv": adv, "eligibility": eligibility}


def independent_horizon_scores(data: dict[str, pd.DataFrame]) -> dict[int, pd.DataFrame]:
    """Build causal, separately calibrated 63/126/252-session trend sleeves."""
    close, returns, eligibility = data["close"], data["returns"], data["eligibility"]
    log_price = np.log(close)
    daily_vol = returns.rolling(VOL_WINDOW, min_periods=VOL_WINDOW).std().shift(1)
    moving_average = close.rolling(MA_WINDOW, min_periods=MA_WINDOW).mean()
    scores = {}
    for horizon in HORIZONS:
        raw = log_price.shift(SKIP).sub(log_price.shift(horizon)).div(
            daily_vol * np.sqrt(horizon - SKIP)
        ).clip(-3, 3)
        confirmed = (
            (raw.gt(0) & close.gt(moving_average))
            | (raw.lt(0) & close.lt(moving_average))
        )
        signal = raw.where(confirmed, 0.0)
        signal = signal.where(signal.abs().ge(DEAD_ZONE), 0.0).where(eligibility)
        scores[horizon] = signal.div((daily_vol * np.sqrt(252)).where(daily_vol.gt(0)))
    return scores


def forward_labels(returns: pd.DataFrame, horizon: int = 5) -> tuple[pd.DataFrame, pd.DataFrame]:
    gross = pd.DataFrame(1.0, index=returns.index, columns=returns.columns)
    for step in range(1, horizon + 1):
        gross *= 1 + returns.shift(-step)
    end = pd.Series(returns.index, index=returns.index).shift(-horizon)
    label_end = pd.DataFrame({column: end for column in returns.columns})
    return gross - 1, label_end


def calibrate(score: pd.DataFrame, returns: pd.DataFrame) -> dict:
    """Fit one zero-intercept train-only slope for one horizon sleeve."""
    labels, label_end = forward_labels(returns)
    completed = label_end.le(TRAIN[1])
    x = score.loc[TRAIN[0]:TRAIN[1]].where(completed.loc[TRAIN[0]:TRAIN[1]]).to_numpy().ravel()
    y = labels.loc[TRAIN[0]:TRAIN[1]].where(completed.loc[TRAIN[0]:TRAIN[1]]).to_numpy().ravel()
    usable = np.isfinite(x) & np.isfinite(y)
    if usable.sum() < 1000:
        return {"status": "BLOCKED", "reason": "INSUFFICIENT_CALIBRATION", "slope": np.nan}
    slope = float(x[usable] @ y[usable] / (x[usable] @ x[usable] + 1e-6))
    return {
        "status": "ADMITTED" if slope > 0 else "BLOCKED",
        "reason": "OK" if slope > 0 else "NONPOSITIVE_TRAIN_SLOPE",
        "slope": slope,
        "observations": int(usable.sum()),
        "pooled_correlation": float(np.corrcoef(x[usable], y[usable])[0, 1]),
        "directional_accuracy": float((np.sign(x[usable]) == np.sign(y[usable])).mean()),
        "digest": hashlib.sha256(np.c_[x[usable], y[usable]].tobytes()).hexdigest(),
    }


def normalized_loadings() -> pd.DataFrame:
    frame = factor_loadings()
    return frame.div(frame.abs().max().replace(0, 1), axis=1)


def run_candidate(score: pd.DataFrame, data: dict[str, pd.DataFrame]) -> CrossAssetResult:
    return run_risk_budget_backtest(
        score,
        data["returns"],
        data["adv"],
        data["eligibility"] & score.notna(),
        normalized_loadings(),
        FACTOR_CAPS,
        asset_sleeves(),
        SLEEVE_CAPS,
        config=CONFIG,
        costs=COSTS,
    )


def double_transaction_cost(result: CrossAssetResult) -> CrossAssetResult:
    daily = result.daily.copy()
    daily["transaction_cost"] *= 2
    daily["net_return"] = daily.gross_return - daily.transaction_cost - daily.borrow_cost
    return CrossAssetResult(
        daily, result.weights.copy(), result.rebalances.copy(), result.status, result.reason
    )


def segment_metrics(result: CrossAssetResult, start: pd.Timestamp, end: pd.Timestamp) -> dict:
    daily = result.daily.loc[start:end]
    values = performance_metrics(daily.net_return)
    gross = performance_metrics(daily.gross_return)
    years = len(daily) / 252
    values.update(
        gross_sharpe=gross["sharpe"],
        gross_cagr=gross["cagr"],
        annual_turnover=float(daily.turnover.sum() / years),
        annual_transaction_cost=float(daily.transaction_cost.sum() / years),
        annual_borrow_cost=float(daily.borrow_cost.sum() / years),
    )
    return values


def main(source: Path, output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    data = load_data(source, DEVELOPMENT[1])
    scores = independent_horizon_scores(data)
    artifacts = {horizon: calibrate(score, data["returns"]) for horizon, score in scores.items()}
    if any(value["status"] != "ADMITTED" for value in artifacts.values()):
        raise RuntimeError(f"one or more frozen horizon sleeves failed calibration: {artifacts}")
    combined = sum(scores[horizon] * artifacts[horizon]["slope"] for horizon in HORIZONS) / 3
    result = run_candidate(combined, data)
    if result.status != "COMPLETED":
        raise RuntimeError(result.reason)
    stressed = double_transaction_cost(result)
    result.daily.to_csv(output / "T1_independent_horizons_daily.csv")
    result.rebalances.to_csv(output / "T1_independent_horizons_rebalances.csv")
    stressed.daily.to_csv(output / "T1_independent_horizons_2x_cost_daily.csv")
    rows = []
    for experiment, run in (("T1", result), ("T1_2x_transaction_cost", stressed)):
        for period, bounds in (("train", TRAIN), ("development", DEVELOPMENT)):
            rows.append({"experiment": experiment, "period": period,
                         **segment_metrics(run, *bounds)})
    pd.DataFrame(rows).to_csv(output / "evaluation.csv", index=False)
    pd.DataFrame([
        {"horizon": horizon, **artifact} for horizon, artifact in artifacts.items()
    ]).to_csv(output / "train_calibration.csv", index=False)
    decision = {
        "status": "T1_FROZEN_PENDING_PROSPECTIVE_EVIDENCE",
        "orders_allowed": False,
        "independent_oos_claim": False,
        "test_2021_2024_loaded": False,
    }
    (output / "decision.json").write_text(json.dumps(decision, indent=2) + "\n")
    manifest = {
        "protocol_sha256": sha256(PROTOCOL),
        "source_sha256": sha256(source),
        "horizons": HORIZONS,
        "horizon_weights": [1 / 3] * 3,
        "skip_sessions": SKIP,
        "volatility_window": VOL_WINDOW,
        "moving_average_window": MA_WINDOW,
        "dead_zone": DEAD_ZONE,
        "portfolio": asdict(CONFIG),
        "costs": asdict(COSTS),
        "orders_allowed": False,
    }
    (output / "run_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("reports"))
    arguments = parser.parse_args()
    main(arguments.source, arguments.output)
