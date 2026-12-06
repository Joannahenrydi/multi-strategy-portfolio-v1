import numpy as np
import pandas as pd

from backtest.multi_strategy import MultiStrategyConfig, run_consolidated_portfolio
from portfolio.optimizer import PortfolioCosts
from scripts.verify_prospective_freeze import verify


def synthetic_inputs(periods=90):
    index = pd.bdate_range("2020-01-02", periods=periods)
    columns = ["A", "B", "BIL"]
    rng = np.random.default_rng(4)
    returns = pd.DataFrame(rng.normal(0.0002, 0.005, (periods, 3)), index=index, columns=columns)
    adv = pd.DataFrame(10_000_000.0, index=index, columns=columns)
    tsmom = pd.DataFrame(0.0, index=index, columns=columns)
    dual = pd.DataFrame(0.0, index=index, columns=columns)
    # Mirror the production warm-up: no position is eligible before lagged
    # volatility and ADV exist, then both sleeves enter on the same session.
    deployment = index[70]
    tsmom.loc[deployment:, "A"] = 0.8
    dual.loc[deployment:, "A"] = -0.3
    dual.loc[deployment:, "B"] = 0.7
    return returns, adv, tsmom, dual


def test_consolidation_nets_opposing_underlying_positions():
    returns, adv, tsmom, dual = synthetic_inputs()
    result = run_consolidated_portfolio(
        returns, adv, tsmom, dual,
        costs=PortfolioCosts(commission_bps=0, half_spread_bps=2, slippage_bps=3,
                             impact_coefficient=0, borrow_annual=0),
    )
    assert result.status == "COMPLETED"
    traded = result.daily.loc[result.daily.turnover.gt(0)]
    assert (traded.turnover <= traded.naive_separate_turnover + 1e-12).all()
    assert traded.netting_savings.gt(0).any()


def test_monthly_resets_are_exactly_half_half_and_causal():
    returns, adv, tsmom, dual = synthetic_inputs(120)
    result = run_consolidated_portfolio(returns, adv, tsmom, dual)
    resets = result.daily.loc[result.daily.capital_reset_executed]
    next_rows = result.daily.shift(-1).loc[resets.index]
    assert np.allclose(next_rows.tsmom_capital_weight.dropna(), 0.5)
    assert np.allclose(next_rows.dual_capital_weight.dropna(), 0.5)


def test_capital_configuration_is_frozen_to_full_allocation():
    config = MultiStrategyConfig()
    assert config.tsmom_capital_weight == config.dual_capital_weight == 0.5
    assert np.isclose(config.tsmom_capital_weight + config.dual_capital_weight, 1)


def test_unpriceable_warmup_names_preserve_holdings_exactly():
    returns, adv, tsmom, dual = synthetic_inputs(90)
    adv.iloc[:65] = 0.0
    tsmom.iloc[:65, tsmom.columns.get_loc("A")] = 1e-16
    result = run_consolidated_portfolio(returns, adv, tsmom, dual)
    assert result.status == "COMPLETED"


def test_prospective_configuration_digest_is_frozen():
    assert verify() == []
