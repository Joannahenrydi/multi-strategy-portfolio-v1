# Consolidated 50/50 | Historical validation audit

**Independent OOS unavailable.** Freeze retained. No live deployment. The first window is historical development including calibration. The second is reused validation, also development evidence. No new test was carved out of previously inspected history. The previously inspected 2021–24 window is excluded. Earlier 2007 observations provide warm-up only.

| Evidence | Sessions | Net Sharpe [95%] | Net CAGR | Max DD | Calmar | Vol | Turnover × | Trading / borrow bp |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Development 2008-01-02 to 2016-12-30 | 2267 | 0.712 [0.104, 1.347] | 5.06% | -11.94% | 0.424 | 7.30% | 3.11 | 15.73 / 3.03 |
| Reused validation 2017-01-03 to 2020-12-31 | 1007 | 0.945 [0.110, 1.966] | 7.84% | -10.35% | 0.758 | 8.36% | 3.35 | 16.83 / 3.75 |
| Independent OOS | 0 | — | — | — | — | — | — | — |

![Validation wealth and underwater curve](paths.png)

## What survived scrutiny?

The [engine](../backtest/multi_strategy.py) uses opening exposures for P&L and reads next-session sleeve weights to construct closing orders. This is valid only if those weights encode state available at execution. Missing returns can be zero-filled. Neither condition can be independently cleared from aggregates. The sleeves share the same retrospective ETF snapshot. Monthly reset is delayed one session. Run python -m scripts.verify_prospective_freeze before new observations.

The [allocation grid](../reports/allocation_study/comparison.csv) covers 126/252/504 sessions. The minimum variance rule hit its trend cap at every monthly reset in the 252-day case. Static 90/10 matched all 1,007 days. Its post-hoc equivalence and the shared 2018 loss argue against replacing 50/50. The drawdown sits between the two sleeves. Rank IC is undefined for this allocation alone. [Original prospective gates](../docs/PROSPECTIVE_VALIDATION_PROTOCOL.md) govern.

## Walk-forward and stress tests

[All annual folds](walk_forward.csv) score the frozen return path without resetting holdings. Each expanding prefix estimates next-year volatility only. No signal parameters are refitted. This is ledger-level walk-forward validation, not a fresh raw-data training run. Fold Sharpe ratios in order: 2017 (2.818), 2018 (-0.110), 2019 (1.484), 2020 (1.014). The [source snapshot](https://github.com/Joannahenrydi/multi-strategy-portfolio-v1/tree/c79cebcde5ab5f5a8190802d32f4b89f2a4fa7e0) and [digest manifest](freeze.json) pin the evidence. Public archives cannot exclude upstream restatements or survivor selection.

The [benchmark](https://github.com/Joannahenrydi/multi-strategy-portfolio-v1/blob/c79cebcde5ab5f5a8190802d32f4b89f2a4fa7e0/reports/multi_strategy_v1/strategy_returns_daily.csv) is BIL with CAGR 1.21%. [Regime means](regimes.csv) after negative versus nonnegative prior S&P 500 price returns were 5.01 versus 1.70 bp/day. The bundled [context](context.csv) uses the sign of the previous available close-to-close move from [FRED SP500](https://fred.stlouisfed.org/series/SP500). This descriptive split was never used to place trades.

Gross Sharpe 0.970. [Fixed-trade stresses](stress.csv) give Sharpe 0.905 with 10 additional bp per unit turnover and 0.842 with a hypothetical 100 bp annual gross capital charge. Financing is a hurdle, not observed margin interest. Extra borrow applies to (gross − net)/2. Turnover and costs are annualized sums. Risky fraction scenarios mix with the benchmark daily without additional rebalancing fees. No fill response, capacity model or parameter selection.

## Inference and reproduction

252 sessions per year, sample volatility, zero-rate Sharpe, geometric CAGR, drawdown from initial wealth one and Calmar = CAGR / absolute drawdown. [Circular paired bootstrap](inference.csv) uses 4,000 draws with fixed seeds, 21-session primary blocks and 5/63 sensitivities. Percentile intervals describe standalone Sharpe. The separate two-sided centered test concerns mean net return minus benchmark, p=0.0547, Bonferroni p=0.2189 across T1, Dual, 50/50 and R01. No adjustment for all historical experimentation is possible. [Deflated Sharpe scenarios](selection.csv) assume 10/100/1,000 independent trials, zero null mean and 0.5 annual Sharpe dispersion with skew and Pearson kurtosis correction. Unknown search breadth, serial dependence and shared assets preclude a calibrated DSR. These are exploratory diagnostics.

Run from repository root using Python 3.12.

```bash
python -m pip install -r validation/requirements.txt
python -m unittest discover -s validation
python validation/replay.py
```

[Full metrics](periods.csv) · [Prospective logging and limitations](PAPER.md). Original results and release tags are retained.
