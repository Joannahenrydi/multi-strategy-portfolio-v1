"""Underlying-level consolidation of two frozen strategy sleeves."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from portfolio.optimizer import PortfolioCosts, estimate_costs


@dataclass(frozen=True)
class MultiStrategyConfig:
    tsmom_capital_weight: float = 0.50
    dual_capital_weight: float = 0.50
    volatility_window: int = 60
    nav: float = 100_000.0

    def __post_init__(self) -> None:
        weights = np.array([self.tsmom_capital_weight, self.dual_capital_weight])
        if not np.isfinite(weights).all() or (weights < 0).any():
            raise ValueError("capital weights must be finite and nonnegative")
        if not np.isclose(weights.sum(), 1.0):
            raise ValueError("capital weights must sum to one")
        if self.volatility_window < 2 or self.nav <= 0:
            raise ValueError("volatility window and NAV must be positive")


@dataclass(frozen=True)
class MultiStrategyResult:
    daily: pd.DataFrame
    weights: pd.DataFrame
    trades: pd.DataFrame
    status: str
    reason: str


def monthly_decision_sessions(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    values = pd.Series(index=index, data=index)
    return pd.DatetimeIndex(values.groupby(index.to_period("M")).max().to_numpy())


def _validate_inputs(
    returns: pd.DataFrame,
    adv: pd.DataFrame,
    tsmom_weights: pd.DataFrame,
    dual_weights: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    columns = returns.columns
    if not returns.index.is_monotonic_increasing or not returns.index.is_unique:
        raise ValueError("returns require sorted unique sessions")
    aligned = []
    for frame, name in ((adv, "adv"), (tsmom_weights, "tsmom"), (dual_weights, "dual")):
        candidate = frame.reindex(index=returns.index, columns=columns)
        if candidate.shape != returns.shape:
            raise ValueError(f"{name} weights do not align")
        aligned.append(candidate.fillna(0.0))
    return tuple(aligned)


def run_consolidated_portfolio(
    returns: pd.DataFrame,
    adv: pd.DataFrame,
    tsmom_weights: pd.DataFrame,
    dual_weights: pd.DataFrame,
    *,
    config: MultiStrategyConfig | None = None,
    costs: PortfolioCosts | None = None,
) -> MultiStrategyResult:
    """Net sleeve trades at ETF level and charge one consolidated cost ledger.

    Sleeve capital is reset to 50/50 at the close following each month-end decision.
    Between those executions the capital shares drift with gross sleeve returns. Frozen
    source-strategy holdings remain unchanged by the allocator.
    """
    config = config or MultiStrategyConfig()
    costs = costs or PortfolioCosts(
        commission_bps=0,
        half_spread_bps=2.0,
        slippage_bps=3.0,
        impact_coefficient=0.10,
        borrow_annual=0.01,
        calendar_days=1,
    )
    adv, tsmom_weights, dual_weights = _validate_inputs(
        returns, adv, tsmom_weights, dual_weights
    )
    columns = returns.columns
    daily_volatility = returns.rolling(
        config.volatility_window, min_periods=config.volatility_window
    ).std().shift(1)
    decisions = set(monthly_decision_sessions(returns.index))
    capital = pd.Series(
        {"tsmom": config.tsmom_capital_weight, "dual": config.dual_capital_weight}
    )
    active = pd.Series(0.0, index=columns)
    pending_capital_reset = False
    rows: list[dict] = []
    weight_rows: list[pd.Series] = []
    trade_rows: list[dict] = []
    sessions = returns.index
    last_session: pd.Timestamp | None = None

    for offset, session in enumerate(sessions):
        realized = returns.loc[session].fillna(0.0)
        opening = active.copy()
        gross_return = float(opening @ realized)
        denominator = 1 + gross_return
        if not np.isfinite(denominator) or denominator <= 0:
            return MultiStrategyResult(
                pd.DataFrame(rows).set_index("session"),
                pd.DataFrame(weight_rows),
                pd.DataFrame(trade_rows),
                "INVALID",
                "NONPOSITIVE_NAV",
            )
        drifted = opening.mul(1 + realized).div(denominator)

        tsmom_component = capital.tsmom * tsmom_weights.loc[session]
        dual_component = capital.dual * dual_weights.loc[session]
        tsmom_contribution = float(tsmom_component @ realized)
        dual_contribution = float(dual_component @ realized)
        implementation_residual = gross_return - tsmom_contribution - dual_contribution
        tsmom_sleeve_return = float(tsmom_weights.loc[session] @ realized)
        dual_sleeve_return = float(dual_weights.loc[session] @ realized)
        sleeve_nav = pd.Series({
            "tsmom": capital.tsmom * (1 + tsmom_sleeve_return),
            "dual": capital.dual * (1 + dual_sleeve_return),
        })
        if sleeve_nav.sum() <= 0:
            return MultiStrategyResult(
                pd.DataFrame(rows).set_index("session"),
                pd.DataFrame(weight_rows),
                pd.DataFrame(trade_rows),
                "INVALID",
                "NONPOSITIVE_SLEEVE_NAV",
            )
        next_capital = sleeve_nav / sleeve_nav.sum()
        capital_reset_executed = pending_capital_reset
        if capital_reset_executed:
            next_capital[:] = [config.tsmom_capital_weight, config.dual_capital_weight]

        transaction_cost = turnover = naive_turnover = 0.0
        netting_savings = same_sign_overlap = opposing_offset = 0.0
        target = drifted.copy()
        blocked_names = 0
        if offset + 1 < len(sessions):
            next_session = sessions[offset + 1]
            next_tsmom = next_capital.tsmom * tsmom_weights.loc[next_session]
            next_dual = next_capital.dual * dual_weights.loc[next_session]
            desired = next_tsmom + next_dual
            drifted_tsmom = tsmom_component.mul(1 + realized).div(denominator)
            drifted_dual = dual_component.mul(1 + realized).div(denominator)
            naive_turnover = float(
                next_tsmom.sub(drifted_tsmom).abs().sum()
                + next_dual.sub(drifted_dual).abs().sum()
            )
            valid_cost = adv.loc[session].gt(0) & daily_volatility.loc[session].notna()
            requested_trade = desired.sub(drifted).abs().gt(1e-14)
            blocked = requested_trade & ~valid_cost
            target = desired.copy()
            # Preserve holdings exactly wherever a trade cannot be priced.  This
            # also removes sub-machine-precision deltas that estimate_costs
            # correctly refuses to price against zero ADV.
            target.loc[~valid_cost] = drifted.loc[~valid_cost]
            blocked_names = int(blocked.sum())
            turnover = float(target.sub(drifted).abs().sum())
            netting_savings = max(0.0, naive_turnover - turnover)
            same_direction = next_tsmom.mul(next_dual).gt(0)
            opposite_direction = next_tsmom.mul(next_dual).lt(0)
            same_sign_overlap = float(
                pd.concat([next_tsmom.abs(), next_dual.abs()], axis=1)
                .min(axis=1).where(same_direction, 0).sum()
            )
            opposing_offset = float(
                pd.concat([next_tsmom.abs(), next_dual.abs()], axis=1)
                .min(axis=1).where(opposite_direction, 0).sum()
            )
            if turnover > 0:
                estimate = estimate_costs(
                    drifted.to_numpy(),
                    target.to_numpy(),
                    daily_volatility.loc[session].fillna(0).to_numpy(),
                    adv.loc[session].fillna(0).to_numpy(),
                    config.nav,
                    costs,
                )
                transaction_cost = float(estimate["transaction"])

        days = 1 if last_session is None else max(1, (session - last_session).days)
        borrow_cost = (
            float(opening.clip(upper=0).abs().sum())
            * costs.borrow_annual
            * days
            / 365
            * costs.multiplier
        )
        net_return = gross_return - transaction_cost - borrow_cost
        rows.append({
            "session": session,
            "gross_return": gross_return,
            "transaction_cost": transaction_cost,
            "borrow_cost": borrow_cost,
            "net_return": net_return,
            "turnover": turnover,
            "naive_separate_turnover": naive_turnover,
            "netting_savings": netting_savings,
            "tsmom_capital_weight": float(capital.tsmom),
            "dual_capital_weight": float(capital.dual),
            "tsmom_contribution": tsmom_contribution,
            "dual_contribution": dual_contribution,
            "implementation_residual": implementation_residual,
            "same_sign_overlap": same_sign_overlap,
            "opposing_offset": opposing_offset,
            "gross": float(opening.abs().sum()),
            "net": float(opening.sum()),
            "blocked_trade_names": blocked_names,
            "capital_reset_executed": capital_reset_executed,
        })
        weight_rows.append(opening.rename(session))
        if turnover > 0 or capital_reset_executed:
            trade_rows.append({
                "session": session,
                "turnover": turnover,
                "naive_separate_turnover": naive_turnover,
                "netting_savings": netting_savings,
                "transaction_cost": transaction_cost,
                "capital_reset_executed": capital_reset_executed,
                "blocked_trade_names": blocked_names,
            })
        active = target
        capital = next_capital
        pending_capital_reset = session in decisions
        last_session = session

    return MultiStrategyResult(
        pd.DataFrame(rows).set_index("session"),
        pd.DataFrame(weight_rows),
        pd.DataFrame(trade_rows).set_index("session"),
        "COMPLETED",
        "OK",
    )
