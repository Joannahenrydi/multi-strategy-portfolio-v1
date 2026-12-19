import numpy as np
import pandas as pd

from scripts.allocation_study import BASE, OUT, decisions, targets


def test_two_sleeve_identities():
    x = pd.DataFrame({"a": [1.0, -1, 0, 0], "b": [0.0, 0, 2, -2]})
    np.testing.assert_allclose(targets(x), [0.5, 2 / 3, 0.8, 0.8, 0.8])
    np.testing.assert_allclose(targets(x * 0), [0.5] * 5)


def test_no_future_data_in_targets():
    x = pd.read_csv(BASE / "strategy_returns_daily.csv", index_col=0, parse_dates=True).iloc[:, :2]
    before = decisions(x, 252)
    x.loc["2019":] *= -5
    pd.testing.assert_frame_equal(before.loc[:"2018"], decisions(x, 252).loc[:"2018"])
    assert before.ge(0.1).all().all() and before.le(0.9).all().all()


def test_all_frozen_ledgers():
    daily = pd.read_csv(OUT / "daily.csv", index_col=0)
    equal = daily[daily.method == "Equal"]
    for bps in (5, 10, 20):
        ref = pd.read_csv(BASE / f"multi_50_50_{bps}bps_daily.csv", index_col=0)
        net = equal.net - equal.turnover * (bps - 5) / 10000
        np.testing.assert_allclose(net, ref.net_return.loc[net.index], atol=1e-10, rtol=0)
    np.testing.assert_allclose(
        daily.net,
        daily.trend + daily.dual + daily.residual - daily.transaction - daily.borrow,
        atol=1e-12,
    )


def test_risk_and_tail_add_up():
    data = pd.read_csv(OUT / "comparison.csv")
    assert len(data) == 54
    np.testing.assert_allclose(data.filter(regex="^risk_").sum(axis=1), 1)
    np.testing.assert_allclose(data.filter(regex="^es_").sum(axis=1), data.es95)


def test_boundary_control():
    daily = pd.read_csv(OUT / "daily.csv").pivot(index="session", columns="method", values="net")
    np.testing.assert_allclose(daily["Minimum variance"], daily["Static 90/10"], atol=1e-12, rtol=0)
