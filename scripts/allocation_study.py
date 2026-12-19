"""Separate two-sleeve allocation diagnostics on reused historical data only."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from backtest.multi_strategy import monthly_decision_sessions
from portfolio.optimizer import PortfolioCosts, estimate_costs
from scripts.evaluate_multi_strategy_v1 import DEVELOPMENT
from scripts.verify_prospective_freeze import verify

OUT = Path("reports/allocation_study")
BASE = Path("reports/multi_strategy_v1")
METHODS = ["Equal", "Risk parity", "Minimum variance", "HRP", "Mean variance"]


def targets(sample):
    a, b = sample.var().values
    c = sample.cov().iloc[0, 1]
    d = a + b - 2 * c
    if min(a, b, d) <= 1e-15 or not np.isfinite([a, b, c]).all():
        return np.full(5, 0.5)
    premium = sample.iloc[:, 0].mean() - sample.iloc[:, 1].mean()
    return np.clip(
        [
            0.5,
            np.sqrt(b) / (np.sqrt(a) + np.sqrt(b)),
            (b - c) / d,
            b / (a + b),
            (b - c + premium / 5) / d,
        ],
        0.1,
        0.9,
    )


def decisions(panel, lookback):
    rows = {}
    for day in monthly_decision_sessions(panel.index):
        sample = panel.loc[:day].tail(lookback)
        if len(sample) == lookback and day.year >= 2016:
            rows[day] = targets(sample)
    return pd.DataFrame.from_dict(rows, orient="index", columns=METHODS)


def simulate(bundle, schedule):
    r, adv, trend, dual = bundle
    vol = r.rolling(60).std().shift(1).to_numpy()
    liquidity = adv.fillna(0).to_numpy()
    a, b = trend.to_numpy(), dual.to_numpy()
    costs = PortfolioCosts(
        commission_bps=0,
        half_spread_bps=2,
        slippage_bps=3,
        impact_coefficient=0.1,
        borrow_annual=0.01,
        calendar_days=1,
    )
    rows = []
    w = 0.5
    held = np.zeros(r.shape[1])
    for i, (day, ret) in enumerate(zip(r.index, r.to_numpy())):
        if np.any((abs(held) > 1e-10) & ~np.isfinite(ret)):
            raise ValueError("Missing held return")
        ret = np.nan_to_num(ret)
        gross = held @ ret
        x, y = w * (a[i] @ ret), (1 - w) * (b[i] @ ret)
        drift = held * (1 + ret) / (1 + gross)
        nxt = w * (1 + a[i] @ ret) / (1 + x + y)
        if i and r.index[i - 1] in schedule:
            nxt = schedule[r.index[i - 1]]
        desired = nxt * a[i + 1] + (1 - nxt) * b[i + 1] if i + 1 < len(r) else drift
        valid = (liquidity[i] > 0) & np.isfinite(vol[i])
        target = np.where(valid, desired, drift)
        turnover = abs(target - drift).sum()
        tx = estimate_costs(drift, target, np.nan_to_num(vol[i]), liquidity[i], 100000, costs)[
            "transaction"
        ]
        days = (day - r.index[i - 1]).days if i else 1
        borrow = np.maximum(-held, 0).sum() * 0.01 * days / 365
        rows.append((w, x, y, gross - x - y, turnover, tx, borrow, gross - tx - borrow))
        held, w = target, nxt
    return pd.DataFrame(
        rows,
        index=r.index,
        columns=[
            "trend_weight",
            "trend",
            "dual",
            "residual",
            "turnover",
            "transaction",
            "borrow",
            "net",
        ],
    ).loc[slice(*DEVELOPMENT)]


def summarize(frame, bps):
    cost = frame.transaction + frame.borrow + frame.turnover * (bps - 5) / 10000
    parts = frame[["trend", "dual", "residual"]].assign(cost=-cost)
    y = frame.net - frame.turnover * (bps - 5) / 10000
    np.testing.assert_allclose(parts.sum(axis=1), y, atol=1e-12)
    nav = (1 + y).cumprod()
    risk = parts.apply(lambda s: s.cov(y) / y.var())
    tail = y <= y.quantile(0.05)
    es = -parts.loc[tail].mean()
    np.testing.assert_allclose(risk.sum(), 1)
    return dict(
        cagr=nav.iloc[-1] ** (252 / len(nav)) - 1,
        vol=y.std() * np.sqrt(252),
        sharpe=y.mean() / y.std() * np.sqrt(252),
        drawdown=(nav / nav.cummax().clip(lower=1) - 1).min(),
        turnover=frame.turnover.mean() * 252,
        annual_cost=cost.mean() * 252,
        trend_weight=frame.trend_weight.mean(),
        es95=es.sum(),
        **risk.add_prefix("risk_").to_dict(),
        **es.add_prefix("es_").to_dict(),
    )


def main(cache):
    if verify():
        raise ValueError("Freeze failed")
    panel = pd.read_csv(BASE / "strategy_returns_daily.csv", index_col=0, parse_dates=True).iloc[
        :, :2
    ]
    r, *rest = [
        pd.read_parquet(cache / f"{name}.parquet") for name in ("returns", "adv", "trend", "dual")
    ]
    if not r.index.equals(panel.index) or r.index.max() != DEVELOPMENT[1]:
        raise ValueError("Invalid history")
    bundle = [r] + [x.reindex_like(r).fillna(0) for x in rest]
    OUT.mkdir(exist_ok=True, parents=True)
    rows, paths = [], []
    for window in (252, 126, 504):
        schedule = decisions(panel, window)
        schedule["Static 90/10"] = 0.9
        schedule.to_csv(OUT / f"targets_{window}.csv", index_label="decision")
        for method in schedule:
            frame = simulate(bundle, schedule[method].to_dict())
            if window == 252:
                paths.append(frame.assign(method=method))
            for bps in (5, 10, 20):
                if method == "Equal":
                    ref = pd.read_csv(
                        BASE / f"multi_50_50_{bps}bps_daily.csv", index_col=0, parse_dates=True
                    )
                    error = (
                        (
                            frame.net
                            - frame.turnover * (bps - 5) / 10000
                            - ref.net_return.loc[frame.index]
                        )
                        .abs()
                        .max()
                    )
                    print(bps, error)
                    if error > 1e-7:
                        raise ValueError("Baseline mismatch")
                rows.append(dict(window=window, method=method, bps=bps, **summarize(frame, bps)))
    wide = pd.concat(paths).reset_index(drop=True)
    net = np.column_stack([f.net for f in paths])
    rng = np.random.default_rng(1201)
    draws = []
    for _ in range(50):
        starts = rng.integers(len(net), size=(100, -(-len(net) // 21), 1))
        ids = ((starts + np.arange(21)) % len(net)).reshape(100, -1)[:, : len(net)]
        sample = net[ids]
        draws.append(sample.mean(axis=1) * np.sqrt(252) / sample.std(axis=1, ddof=1))
    sharpes = np.vstack(draws)
    deltas = sharpes - sharpes[:, :1]
    ci = pd.DataFrame(
        np.quantile(deltas, [0.025, 0.975], axis=0).T,
        index=wide.method.unique(),
        columns=["lower", "upper"],
    )
    ci.to_csv(OUT / "paired_intervals.csv", index_label="method")
    pd.concat(paths).to_csv(OUT / "daily.csv", index_label="session")
    pd.DataFrame(rows).to_csv(OUT / "comparison.csv", index=False)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
