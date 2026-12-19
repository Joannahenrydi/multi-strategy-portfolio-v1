# Did optimization add anything beyond a fixed mix?

**Minimum variance picked the 90% trend ceiling at all 48 month-end decisions from December 2016 through November 2020.** A fixed 90% trend / 10% dual momentum control produced identical daily net returns across all 1,007 development sessions. The control was added after observing the ceiling. It explains the allocation without providing independent evidence for a new policy.

**Risk parity came closest to balancing realized risk.** It allocated 73.5% of capital to trend on average, bringing trend’s share of variance from 24.5% to 52.5%. The cost was a decline in annualized compound return from 7.84% to 6.23%.

![Variance shares and paired uncertainty intervals](allocation.png)

## Results after ETF-level netting

Reused 2017–2020 data, trailing 252 sessions and a 5 bp one-way spread and slippage charge plus impact and borrow. ES is the average loss on the worst 5% of days. Turnover is annual absolute traded notional divided by NAV.

| Method | CAGR | Volatility | Sharpe | Max drawdown | Daily ES | Turnover |
|---|---:|---:|---:|---:|---:|---:|
| Equal | 7.84% | 8.36% | 0.945 | −10.35% | 1.38% | 3.35× |
| Risk parity | 6.23% | 6.42% | 0.972 | −8.57% | 1.07% | 2.40× |
| Minimum variance | 5.80% | 5.40% | 1.071 | −7.93% | 0.90% | 1.33× |
| Two-sleeve HRP | 5.74% | 5.53% | 1.037 | −7.93% | 0.92% | 1.69× |
| Constrained mean–variance | 8.72% | 9.62% | 0.918 | −12.60% | 1.65% | 3.48× |
| Fixed 90/10 | 5.80% | 5.40% | 1.071 | −7.93% | 0.90% | 1.33× |

The higher compound return of mean–variance came with deeper losses. Its Sharpe at 5 bp moved from 0.752 to 0.918 to 0.622 across 126, 252 and 504 sessions. Minimum variance remained near the cap. Under 20 bp with 252 sessions its Sharpe was 1.035 versus 0.885 for equal weights. These portfolios carry different amounts of risk.

The minimum-variance Sharpe difference of +0.126 versus equal weights has a paired 95% interval of −0.210 to +0.562. All alternative intervals include zero. The bootstrap resamples matched daily net returns in 21-session circular blocks, 5,000 times with seed 1201. It conditions on the realized paths, does not refit policies and does not correct for selection.

## Mechanics and controls

- Estimate sample means and covariances from the two archived standalone net return series through each month-end. Capital resets at the following session close and drifts with gross sleeve returns. Start equal and allow allocation decisions from 2016 to warm up. The analysis uses no data after 2020.
- Clip each long-only target to 10–90%. For two sleeves, equal risk contribution gives inverse volatility and HRP reduces to inverse variance. There is no hierarchy to test with two leaves. Minimum variance minimizes portfolio variance. Mean–variance maximizes daily mean minus 2.5 times daily variance. These settings are retrospective research choices.
- Use the source ETF holdings, net overlapping trades and charge implementation costs once. A $100,000 cost basis, lagged 60-day volatility, square-root impact coefficient 0.10 and 1% annualized short borrow follow v1. The additional 10 and 20 bp scenarios change linear costs on identical trades. Equal-weight daily net returns match all three frozen ledgers within 1e-10.
- Variance shares use each component’s covariance with net return divided by portfolio variance. Tail losses use negative mean contribution on portfolio tail days. Both include costs and implementation residuals. Under equal weights dual momentum contributed 1.03 percentage points of daily tail loss, falling to 0.50 under risk parity.

**Decision.** Keep the independently frozen 50/50 prospective study unchanged. No strategy or order permission changes. This comparison cannot establish out-of-sample superiority.

[54 scenarios](comparison.csv) · [Daily contributions](daily.csv) · [Monthly targets](targets_252.csv) · [Paired intervals](paired_intervals.csv)

## Reproduce

From the repository root use the [original ETF snapshot](https://github.com/Joannahenrydi/defensive-tsmom-v19-locked-test/blob/ec7287e/inputs/etf_daily.csv). The first script verifies its hash and writes intermediate holdings outside the repository. Use a fresh cache directory.

```bash
python -m pip install -e '.[dev]' pyarrow
python -m scripts.verify_prospective_freeze
python -m scripts.allocation_inputs /path/to/etf_daily.csv ../allocation-cache
python -m scripts.allocation_study ../allocation-cache
python -m scripts.plot_allocation_study
python -m pytest -q
```
