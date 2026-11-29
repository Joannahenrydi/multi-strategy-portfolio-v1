"""Evaluate the frozen 50/50 TSMOM plus Dual Momentum portfolio."""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd

from backtest.engine import performance_metrics
from backtest.multi_strategy import MultiStrategyConfig, run_consolidated_portfolio
from portfolio.optimizer import PortfolioCosts
from strategies import tsmom_v33_t1 as tsmom
from strategies.dual_momentum_v1 import DualMomentumConfig, run_dual_momentum

PROTOCOL = Path("docs/MULTI_STRATEGY_V1_PROTOCOL.md")
TRAIN = (pd.Timestamp("2008-01-02"), pd.Timestamp("2016-12-30"))
DEVELOPMENT = (pd.Timestamp("2017-01-03"), pd.Timestamp("2020-12-31"))
DUAL_UNIVERSE = ["SPY", "QQQ", "EFA", "EEM", "GLD", "DBC", "IEF", "TLT", "VNQ", "BIL"]
SOURCE_COMMITS = {"tsmom_v33_t1": "0523a1a", "dual_momentum_v1": "98d1ff2"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sortino(returns: pd.Series) -> float:
    downside = returns.clip(upper=0)
    downside_deviation = float(np.sqrt(downside.pow(2).mean()) * np.sqrt(252))
    return float(returns.mean() * 252 / downside_deviation) if downside_deviation > 0 else np.nan


def metrics(returns: pd.Series, turnover: pd.Series, bil: pd.Series) -> dict:
    values = performance_metrics(returns)
    bil_values = performance_metrics(bil.reindex(returns.index).fillna(0))
    years = len(returns) / 252
    monthly = (1 + returns).groupby(returns.index.to_period("M")).prod().sub(1)
    yearly = (1 + returns).groupby(returns.index.year).prod().sub(1)
    values.update(
        sortino=sortino(returns),
        calmar=(values["cagr"] / abs(values["max_drawdown"])
                if values["max_drawdown"] < 0 else np.nan),
        excess_cagr=float(values["cagr"] - bil_values["cagr"]),
        annual_turnover=(
            float(turnover.fillna(0).sum() / years) if turnover.notna().any() else np.nan
        ),
        worst_month=float(monthly.min()),
        worst_year=float(yearly.min()),
    )
    return values


def solve_volatility_scale(dual: pd.Series, bil: pd.Series, target_volatility: float) -> float:
    """Solve the ex-post Dual/BIL capital fraction that matches a target volatility."""
    aligned = pd.concat([dual.rename("dual"), bil.rename("bil")], axis=1).dropna()
    excess = aligned.dual - aligned.bil
    a = float(excess.var(ddof=1))
    b = float(2 * aligned.bil.cov(excess))
    c = float(aligned.bil.var(ddof=1) - (target_volatility / np.sqrt(252)) ** 2)
    roots = np.roots([a, b, c]) if a > 0 else np.array([])
    candidates = [float(root.real) for root in roots if abs(root.imag) < 1e-10 and 0 <= root.real <= 1]
    if not candidates:
        endpoint_vols = {
            0.0: aligned.bil.std(ddof=1) * np.sqrt(252),
            1.0: aligned.dual.std(ddof=1) * np.sqrt(252),
        }
        return min(endpoint_vols, key=lambda value: abs(endpoint_vols[value] - target_volatility))
    return min(
        candidates,
        key=lambda value: abs(
            (aligned.bil + value * excess).std(ddof=1) * np.sqrt(252) - target_volatility
        ),
    )


def factor_exposure(strategy: pd.Series, asset_returns: pd.DataFrame) -> dict:
    bil = asset_returns.BIL
    factors = asset_returns[["SPY", "TLT", "DBC", "GLD"]].sub(bil, axis=0)
    joined = pd.concat([strategy.sub(bil).rename("strategy"), factors], axis=1).dropna()
    matrix = np.column_stack([np.ones(len(joined)), joined[factors.columns].to_numpy()])
    coefficients = np.linalg.lstsq(matrix, joined.strategy.to_numpy(), rcond=None)[0]
    fitted = matrix @ coefficients
    residual = joined.strategy.to_numpy() - fitted
    total = float(np.square(joined.strategy.to_numpy() - joined.strategy.mean()).sum())
    return {
        "observations": len(joined),
        "annualized_alpha": float(coefficients[0] * 252),
        "beta_spy": float(coefficients[1]),
        "beta_tlt": float(coefficients[2]),
        "beta_dbc": float(coefficients[3]),
        "beta_gld": float(coefficients[4]),
        "r_squared": float(1 - np.square(residual).sum() / total) if total > 0 else np.nan,
    }


def risk_and_tail_attribution(daily: pd.DataFrame, period: str) -> tuple[list[dict], dict]:
    components = pd.DataFrame({
        "tsmom": daily.tsmom_contribution,
        "dual": daily.dual_contribution,
        "implementation_residual": daily.implementation_residual,
        "transaction_cost": -daily.transaction_cost,
        "borrow_cost": -daily.borrow_cost,
    })
    total = daily.net_return
    variance = float(total.var(ddof=1))
    tail_cutoff = float(total.quantile(0.05))
    tail = total.le(tail_cutoff)
    expected_shortfall = float(total.loc[tail].mean())
    rows = []
    for component in components:
        contribution = float(components[component].cov(total) / variance) if variance > 0 else np.nan
        component_es = float(components.loc[tail, component].mean())
        rows.append({
            "period": period,
            "component": component,
            "variance_contribution_share": contribution,
            "component_expected_shortfall": component_es,
            "component_es_share": (
                component_es / expected_shortfall if expected_shortfall != 0 else np.nan
            ),
        })
    summary = {
        "period": period,
        "var_95": tail_cutoff,
        "expected_shortfall_95": expected_shortfall,
        "variance_contribution_sum": float(sum(row["variance_contribution_share"] for row in rows)),
        "component_es_share_sum": float(sum(row["component_es_share"] for row in rows)),
    }
    return rows, summary


def markdown_table(frame: pd.DataFrame) -> str:
    """Render a small report table without an optional third-party formatter."""
    columns = [str(column) for column in frame.columns]
    rows = [[str(value) for value in row] for row in frame.itertuples(index=False, name=None)]
    header = "| " + " | ".join(columns) + " |"
    separator = "| " + " | ".join("---" for _ in columns) + " |"
    body = ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join([header, separator, *body])


def write_report(
    output: Path,
    comparison: pd.DataFrame,
    risk: pd.DataFrame,
    tail: pd.DataFrame,
    implementation: pd.DataFrame,
    decision: dict,
) -> None:
    display = comparison.loc[:, [
        "strategy", "period", "cagr", "sharpe", "max_drawdown", "calmar",
        "annual_volatility", "annual_turnover",
    ]].copy()
    for column in ("cagr", "max_drawdown", "annual_volatility"):
        display[column] = display[column].map(lambda value: f"{value:.2%}")
    for column in ("sharpe", "calmar", "annual_turnover"):
        display[column] = display[column].map(
            lambda value: "N/A" if pd.isna(value) else f"{value:.3f}"
        )
    development_risk = risk.loc[
        risk.period.eq("reused_development"),
        ["component", "variance_contribution_share", "component_es_share"],
    ].copy()
    for column in ("variance_contribution_share", "component_es_share"):
        development_risk[column] = development_risk[column].map(lambda value: f"{value:.2%}")
    report = f"""# Multi-Strategy Portfolio v1 Report

## Decision

`{decision['status']}`

This is a portfolio-construction baseline, not a new alpha claim. Frozen TSMOM v33 T1 and Dual
Momentum v1 are allocated 50/50, reset monthly and consolidated at ETF level before costs.

## Historical results

{markdown_table(display)}

## Development risk and tail attribution

{markdown_table(development_risk)}

The risk table decomposes actual time-varying sleeve contributions plus costs. Component ES is a
descriptive v1 diagnostic and does not alter portfolio weights.

## Implementation diagnostics

{markdown_table(implementation)}

## Interpretation

The volatility-matched Dual+BIL rows test whether the consolidated portfolio adds value beyond
simply reducing Dual Momentum's risk with cash. The exact ex-post volatility match is diagnostic;
the train-scaled benchmark is the only scale applied unchanged to development.

All periods were previously available during research. They are not independent OOS evidence.
The strategy remains frozen with `orders_allowed=false`; v2 risk budgeting and v3 tail budgeting
require separate prospective protocols.
"""
    (output / "REPORT.md").write_text(report)


def main(source: Path, output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    data = tsmom.load_data(source, DEVELOPMENT[1])

    horizon_scores = tsmom.independent_horizon_scores(data)
    calibrations = {
        horizon: tsmom.calibrate(score, data["returns"])
        for horizon, score in horizon_scores.items()
    }
    if any(value["status"] != "ADMITTED" for value in calibrations.values()):
        raise RuntimeError(f"frozen TSMOM calibration failed: {calibrations}")
    tsmom_score = sum(
        horizon_scores[horizon] * calibrations[horizon]["slope"]
        for horizon in tsmom.HORIZONS
    ) / len(tsmom.HORIZONS)
    tsmom_result = tsmom.run_candidate(tsmom_score, data)
    if tsmom_result.status != "COMPLETED":
        raise RuntimeError(tsmom_result.reason)

    dual_close = data["close"][DUAL_UNIVERSE]
    dual_daily, dual_weights, dual_rebalances, _ = run_dual_momentum(
        dual_close, config=DualMomentumConfig(one_way_cost_bps=5)
    )
    dual_weights = dual_weights.reindex(columns=data["returns"].columns, fill_value=0.0)

    config = MultiStrategyConfig()
    runs = {}
    for base_bps in (5.0, 10.0, 20.0):
        costs = PortfolioCosts(
            commission_bps=0,
            half_spread_bps=base_bps * 0.4,
            slippage_bps=base_bps * 0.6,
            impact_coefficient=0.10,
            borrow_annual=0.01,
            calendar_days=1,
        )
        run = run_consolidated_portfolio(
            data["returns"], data["adv"], tsmom_result.weights, dual_weights,
            config=config, costs=costs,
        )
        if run.status != "COMPLETED":
            raise RuntimeError(run.reason)
        name = f"multi_50_50_{int(base_bps)}bps"
        runs[name] = run
        run.daily.to_csv(output / f"{name}_daily.csv")
        if base_bps == 5:
            run.weights.to_csv(output / "multi_50_50_5bps_weights.csv")
            run.trades.to_csv(output / "multi_50_50_5bps_trades.csv")

    baseline = runs["multi_50_50_5bps"].daily
    bil = data["returns"].BIL.fillna(0)
    comparison_rows = []
    factor_rows = []
    risk_rows = []
    tail_rows = []
    implementation_rows = []
    periods = {"historical_train": TRAIN, "reused_development": DEVELOPMENT}

    train_multi = baseline.loc[TRAIN[0]:TRAIN[1]].net_return
    train_dual = dual_daily.loc[TRAIN[0]:TRAIN[1]].net_return
    train_bil = bil.loc[TRAIN[0]:TRAIN[1]]
    train_scale = solve_volatility_scale(
        train_dual, train_bil, train_multi.std(ddof=1) * np.sqrt(252)
    )

    for period, (start, end) in periods.items():
        component_series = {
            "TSMOM_v33_T1": tsmom_result.daily.loc[start:end].net_return,
            "Dual_Momentum_v1": dual_daily.loc[start:end].net_return,
            **{name: run.daily.loc[start:end].net_return for name, run in runs.items()},
        }
        target_volatility = component_series["multi_50_50_5bps"].std(ddof=1) * np.sqrt(252)
        dual_block = component_series["Dual_Momentum_v1"]
        bil_block = bil.loc[start:end]
        ex_post_scale = solve_volatility_scale(dual_block, bil_block, target_volatility)
        component_series["Dual_BIL_expost_vol_matched"] = (
            ex_post_scale * dual_block + (1 - ex_post_scale) * bil_block
        )
        component_series["Dual_BIL_train_scaled"] = (
            train_scale * dual_block + (1 - train_scale) * bil_block
        )

        for name, series in component_series.items():
            if name.startswith("multi_"):
                turnover = runs[name].daily.loc[start:end].turnover
            elif name == "TSMOM_v33_T1":
                turnover = tsmom_result.daily.loc[start:end].turnover
            elif name == "Dual_Momentum_v1":
                turnover = dual_daily.loc[start:end].turnover
            else:
                turnover = pd.Series(np.nan, index=series.index)
            comparison_rows.append({
                "strategy": name,
                "period": period,
                "dual_capital_scale": (
                    ex_post_scale if name == "Dual_BIL_expost_vol_matched"
                    else train_scale if name == "Dual_BIL_train_scaled" else np.nan
                ),
                **metrics(series, turnover, bil_block),
            })
            factor_rows.append({
                "strategy": name,
                "period": period,
                **factor_exposure(series, data["returns"].loc[start:end]),
            })

        daily = baseline.loc[start:end]
        attribution, tail_summary = risk_and_tail_attribution(daily, period)
        risk_rows.extend(attribution)
        tail_tsmom = tsmom_result.daily.loc[start:end].net_return
        tail_dual = dual_daily.loc[start:end].net_return
        dual_tail = tail_dual.le(tail_dual.quantile(0.05))
        tail_rows.append({
            **tail_summary,
            "tsmom_dual_correlation": float(tail_tsmom.corr(tail_dual)),
            "tsmom_negative_rate": float(tail_tsmom.lt(0).mean()),
            "dual_negative_rate": float(tail_dual.lt(0).mean()),
            "joint_negative_rate": float((tail_tsmom.lt(0) & tail_dual.lt(0)).mean()),
            "tsmom_negative_on_dual_worst_5pct": float(tail_tsmom.loc[dual_tail].lt(0).mean()),
        })
        total_naive = float(daily.naive_separate_turnover.sum())
        implementation_rows.append({
            "period": period,
            "average_tsmom_capital_weight": float(daily.tsmom_capital_weight.mean()),
            "average_dual_capital_weight": float(daily.dual_capital_weight.mean()),
            "average_same_sign_overlap": float(daily.same_sign_overlap.mean()),
            "average_opposing_offset": float(daily.opposing_offset.mean()),
            "netted_turnover": float(daily.turnover.sum()),
            "naive_separate_turnover": total_naive,
            "netting_savings_share": (
                float(daily.netting_savings.sum() / total_naive) if total_naive > 0 else np.nan
            ),
            "total_transaction_cost": float(daily.transaction_cost.sum()),
            "maximum_gross": float(daily.gross.max()),
            "capital_reset_count": int(daily.capital_reset_executed.sum()),
            "blocked_trade_name_events": int(daily.blocked_trade_names.sum()),
        })

    comparison = pd.DataFrame(comparison_rows)
    factor_table = pd.DataFrame(factor_rows)
    risk_table = pd.DataFrame(risk_rows)
    tail_table = pd.DataFrame(tail_rows)
    implementation_table = pd.DataFrame(implementation_rows)
    comparison.to_csv(output / "comparison.csv", index=False)
    factor_table.to_csv(output / "factor_exposures.csv", index=False)
    risk_table.to_csv(output / "risk_contribution_and_ces.csv", index=False)
    tail_table.to_csv(output / "tail_diagnostics.csv", index=False)
    implementation_table.to_csv(output / "implementation_diagnostics.csv", index=False)
    pd.DataFrame({
        "tsmom_v33_t1": tsmom_result.daily.net_return,
        "dual_momentum_v1": dual_daily.net_return,
        "multi_50_50_5bps": runs["multi_50_50_5bps"].daily.net_return,
        "multi_50_50_10bps": runs["multi_50_50_10bps"].daily.net_return,
        "multi_50_50_20bps": runs["multi_50_50_20bps"].daily.net_return,
        "bil": bil,
    }).to_csv(output / "strategy_returns_daily.csv")
    pd.DataFrame([
        {"horizon": horizon, **artifact} for horizon, artifact in calibrations.items()
    ]).to_csv(output / "tsmom_train_calibration.csv", index=False)
    dual_rebalances.to_csv(output / "dual_rebalances.csv")

    baseline_daily = runs["multi_50_50_5bps"].daily
    resets = baseline_daily.loc[baseline_daily.capital_reset_executed]
    reset_next = baseline_daily.shift(-1).loc[resets.index]
    accounting_ok = bool(
        np.allclose(
            baseline_daily.net_return,
            baseline_daily.gross_return
            - baseline_daily.transaction_cost
            - baseline_daily.borrow_cost,
        )
        and baseline_daily.gross.max() <= 1 + 1e-7
        and np.allclose(reset_next.tsmom_capital_weight.dropna(), 0.5)
        and np.allclose(reset_next.dual_capital_weight.dropna(), 0.5)
        and baseline_daily.index.max() <= DEVELOPMENT[1]
    )
    decision = {
        "status": (
            "V1_BASELINE_COMPLETE_PROSPECTIVE_REQUIRED"
            if accounting_ok else "V1_INVALID_ACCOUNTING"
        ),
        "accounting_reconciled": accounting_ok,
        "orders_allowed": False,
        "independent_oos_claim": False,
        "test_2021_2024_loaded": False,
        "source_commits": SOURCE_COMMITS,
    }
    (output / "decision.json").write_text(json.dumps(decision, indent=2) + "\n")
    manifest = {
        "protocol_sha256": sha256(PROTOCOL),
        "source_data_sha256": sha256(source),
        "source_commits": SOURCE_COMMITS,
        "capital_config": asdict(config),
        "unified_cost_stresses_bps": [5, 10, 20],
        "train_fixed_dual_scale": train_scale,
        "orders_allowed": False,
    }
    (output / "run_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    write_report(output, comparison, risk_table, tail_table, implementation_table, decision)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("reports/multi_strategy_v1"))
    arguments = parser.parse_args()
    main(arguments.source, arguments.output)
