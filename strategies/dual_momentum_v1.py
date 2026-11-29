"""Causal long-only cross-asset dual momentum with explicit holding drift."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class DualMomentumConfig:
    horizons: tuple[int, ...] = (63, 126, 252)
    top_k: int = 3
    defensive_symbol: str = "BIL"
    one_way_cost_bps: float = 5.0

    def __post_init__(self) -> None:
        if not self.horizons or any(horizon <= 0 for horizon in self.horizons):
            raise ValueError("horizons must be positive")
        if self.top_k <= 0:
            raise ValueError("top_k must be positive")
        if self.one_way_cost_bps < 0:
            raise ValueError("one-way cost must be nonnegative")


def excess_momentum(close: pd.DataFrame, config: DualMomentumConfig) -> pd.DataFrame:
    """Equal-weight total-return momentum relative to the defensive asset."""
    if config.defensive_symbol not in close.columns:
        raise ValueError(f"missing defensive symbol {config.defensive_symbol}")
    components = []
    for horizon in config.horizons:
        total_return = close.div(close.shift(horizon)).sub(1)
        components.append(total_return.sub(total_return[config.defensive_symbol], axis=0))
    score = sum(components) / len(components)
    score[config.defensive_symbol] = 0.0
    return score.replace([np.inf, -np.inf], np.nan)


def monthly_decision_sessions(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Return each calendar month's final observed session."""
    if not isinstance(index, pd.DatetimeIndex) or not index.is_monotonic_increasing:
        raise ValueError("sessions must be a sorted DatetimeIndex")
    values = pd.Series(index=index, data=index)
    return pd.DatetimeIndex(values.groupby(index.to_period("M")).max().to_numpy())


def target_from_score(score: pd.Series, config: DualMomentumConfig) -> pd.Series:
    """Select exact positive top-k risk assets and put unused thirds in BIL."""
    if config.defensive_symbol not in score.index:
        raise ValueError(f"missing defensive symbol {config.defensive_symbol}")
    candidates = [
        (symbol, float(value))
        for symbol, value in score.items()
        if symbol != config.defensive_symbol and np.isfinite(value) and value > 0
    ]
    selected = [symbol for symbol, _ in sorted(candidates, key=lambda item: (-item[1], item[0]))]
    selected = selected[: config.top_k]
    target = pd.Series(0.0, index=score.index)
    allocation = 1.0 / config.top_k
    if selected:
        target.loc[selected] = allocation
    target.loc[config.defensive_symbol] = 1.0 - allocation * len(selected)
    return target


def run_dual_momentum(
    close: pd.DataFrame,
    *,
    config: DualMomentumConfig | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Run monthly decisions with next-session-close execution and drifted holdings."""
    config = config or DualMomentumConfig()
    if close.empty or close.columns.duplicated().any() or not close.index.is_unique:
        raise ValueError("close panel must be nonempty with unique sessions and symbols")
    if not close.index.is_monotonic_increasing:
        raise ValueError("close sessions must be sorted")
    returns = close.pct_change(fill_method=None)
    scores = excess_momentum(close, config)
    decisions = set(monthly_decision_sessions(close.index))
    active = pd.Series(0.0, index=close.columns)
    pending: tuple[pd.Timestamp, pd.Series] | None = None
    daily_rows: list[dict] = []
    weight_rows: list[pd.Series] = []
    rebalance_rows: list[dict] = []
    cost_rate = config.one_way_cost_bps / 10_000

    for session in close.index:
        daily_return = returns.loc[session]
        if (active.gt(0) & daily_return.isna()).any():
            missing = active.index[active.gt(0) & daily_return.isna()].tolist()
            raise ValueError(f"missing held return on {session.date()}: {missing}")
        opening = active.copy()
        gross_return = float((opening * daily_return.fillna(0)).sum())
        denominator = 1.0 + gross_return
        if not np.isfinite(denominator) or denominator <= 0:
            raise ValueError(f"portfolio NAV became nonpositive on {session.date()}")
        drifted = opening.mul(1 + daily_return.fillna(0)).div(denominator)
        turnover = 0.0
        transaction_cost = 0.0
        executed_decision: pd.Timestamp | None = None
        if pending is not None:
            executed_decision, target = pending
            turnover = float(target.sub(drifted).abs().sum())
            transaction_cost = turnover * cost_rate
            active = target.copy()
            selected = target.drop(labels=config.defensive_symbol).loc[lambda value: value.gt(0)]
            rebalance_rows.append({
                "decision_session": executed_decision,
                "execution_session": session,
                "turnover": turnover,
                "transaction_cost": transaction_cost,
                "selected": ",".join(selected.index),
                "selected_count": len(selected),
                "bil_weight": float(target[config.defensive_symbol]),
                "gross_target": float(target.abs().sum()),
                "net_target": float(target.sum()),
            })
            pending = None
        else:
            active = drifted
        net_return = gross_return - transaction_cost
        daily_rows.append({
            "session": session,
            "gross_return": gross_return,
            "transaction_cost": transaction_cost,
            "net_return": net_return,
            "turnover": turnover,
            "gross": float(opening.abs().sum()),
            "net": float(opening.sum()),
            "executed_decision": executed_decision,
        })
        weight_rows.append(opening.rename(session))
        if session in decisions and np.isfinite(close.loc[session, config.defensive_symbol]):
            pending = (session, target_from_score(scores.loc[session], config))

    daily = pd.DataFrame(daily_rows).set_index("session")
    weights = pd.DataFrame(weight_rows)
    rebalances = pd.DataFrame(rebalance_rows)
    if not rebalances.empty:
        rebalances = rebalances.set_index("execution_session")
    return daily, weights, rebalances, scores


def run_static_allocation(
    close: pd.DataFrame,
    target: pd.Series,
    *,
    one_way_cost_bps: float = 5.0,
    monthly_rebalance: bool = False,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run a long-only benchmark with initial or monthly next-close allocation."""
    target = target.reindex(close.columns, fill_value=0.0).astype(float)
    if target.lt(0).any() or target.sum() > 1.0 + 1e-12:
        raise ValueError("static target must be long-only and at most fully invested")
    returns = close.pct_change(fill_method=None)
    valid_start = close.loc[:, target.gt(0)].dropna().index.min()
    decisions = set(monthly_decision_sessions(close.loc[valid_start:].index))
    active = pd.Series(0.0, index=close.columns)
    pending = target.copy() if not monthly_rebalance else None
    deployed = False
    cost_rate = one_way_cost_bps / 10_000
    rows, weights = [], []
    for session in close.index:
        daily_return = returns.loc[session]
        opening = active.copy()
        gross = float((opening * daily_return.fillna(0)).sum())
        denominator = 1 + gross
        drifted = opening.mul(1 + daily_return.fillna(0)).div(denominator)
        turnover = cost = 0.0
        if session >= valid_start and pending is not None:
            turnover = float(target.sub(drifted).abs().sum())
            cost = turnover * cost_rate
            active = target.copy()
            pending = None
            deployed = True
        else:
            active = drifted
        rows.append({"session": session, "gross_return": gross, "transaction_cost": cost,
                     "net_return": gross - cost, "turnover": turnover,
                     "gross": float(opening.abs().sum()), "net": float(opening.sum())})
        weights.append(opening.rename(session))
        if session >= valid_start and ((monthly_rebalance and session in decisions)
                                       or (not monthly_rebalance and not deployed)):
            pending = target.copy()
    return pd.DataFrame(rows).set_index("session"), pd.DataFrame(weights)
