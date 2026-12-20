# Portfolio construction | Combining two momentum strategies

**[Validation audit · Consolidated 50/50](validation/README.md)** — Reused validation Sharpe 0.945 (95% block interval 0.110 to 1.966). No independent OOS observation is claimed.

**How much drawdown did a 50/50 allocation avoid relative to dual momentum?**

On reused 2017–2020 data, maximum drawdown was **10.35%** for the consolidated portfolio, **17.28%** for dual momentum and **7.33%** for trend. Raising costs from 5 to 20 bps reduced portfolio Sharpe from **0.945 to 0.885**.

**Decision** — Keep weights frozen. The first formal forward assessment requires at least 252 new sessions.

[Reproduce the study](#reproduce) · [Research portfolio](https://github.com/Joannahenrydi)

![Equity and drawdown on reused development data](reports/multi_strategy_v1/figures/development_equity_and_drawdown.png)

Frozen 50/50 portfolio-construction research combining Defensive TSMOM v33 T1 and Cross-Asset
Dual Momentum v1. The source signals are unchanged. ETF holdings are consolidated before trading
so common and opposing orders are netted and costed once.

## [Did optimization beat a fixed mix?](reports/allocation_study/README.md)

Minimum variance matched a static 90/10 allocation on all 1,007 development days. Risk parity brought the trend share of variance from 24.5% to 52.5%. This diagnostic leaves the frozen prospective baseline unchanged.

## Decision

`V1_BASELINE_COMPLETE_PROSPECTIVE_REQUIRED`

The implementation and accounting checks passed. This is a credible portfolio baseline, not an
independent alpha result and not permission to trade. Every disclosed interval was already used in
research; `orders_allowed=false` and 2021–2024 were not loaded.

## Prospective configuration is now sealed

Historical optimization ended on **2026-12-06**. The unchanged v1 configuration now has a formal,
append-only forward protocol:

- observations begin strictly after the freeze date;
- 63/126 sessions are descriptive checkpoints only;
- the first formal decision requires at least 252 new sessions;
- 5 bps baseline and 10/20 bps cost stresses remain mandatory;
- no weight, universe, signal, risk rule or optimizer can be changed in response to the curve;
- a failed validation is published as a failure rather than repaired on the same data.

The rules are in
[`docs/PROSPECTIVE_VALIDATION_PROTOCOL.md`](docs/PROSPECTIVE_VALIDATION_PROTOCOL.md), with the
canonical configuration in [`config/prospective_v1.json`](config/prospective_v1.json). Run
`python -m scripts.verify_prospective_freeze` before processing any future observation.

## Reused development evidence (2017–2020)

| Strategy | CAGR | Sharpe | Max DD | Calmar |
| --- | ---: | ---: | ---: | ---: |
| TSMOM v33 T1 | 5.31% | 1.076 | -7.33% | 0.724 |
| Dual Momentum v1 | 10.26% | 0.820 | -17.28% | 0.594 |
| **50/50 consolidated, 5 bps** | **7.84%** | **0.945** | **-10.35%** | **0.758** |
| 50/50 consolidated, 20 bps | 7.30% | 0.885 | -10.39% | 0.702 |
| Dual+BIL, ex-post volatility matched | 7.17% | 0.871 | -9.83% | 0.730 |

At the same realized volatility, the consolidated portfolio beat the diagnostic Dual+BIL blend by
0.67 percentage points of CAGR and 0.074 Sharpe, although its maximum drawdown was 0.52 percentage
points deeper. A train-calibrated Dual+BIL scale produced 6.15% CAGR and 0.902 Sharpe in development,
but also ran at lower realized volatility (6.88% versus 8.36%), so it is not a same-risk comparison.

## What v1 actually diversified

- Capital was almost exactly 50/50 on average, but development variance contribution was **24.50%
  TSMOM / 75.51% Dual Momentum**.
- Component expected-shortfall contribution was **25.65% / 74.30%**. Equal capital therefore did
  not produce equal ordinary or tail risk.
- Daily return correlation was **0.693**. On Dual Momentum's worst 5% sessions, TSMOM was negative
  **96.08%** of the time. This is a conditional tail statistic; the unconditional joint-negative
  frequency was **29.39%**.
- Underlying netting saved only **0.17% of naive turnover** in development because opposing ETF
  positions were effectively absent. Portfolio improvement came mainly from risk scaling, not from
  large execution-netting benefits or a new independent alpha source.



![Development risk and tail](reports/multi_strategy_v1/figures/development_risk_and_tail.png)

## Reproduce

```bash
python -m scripts.evaluate_multi_strategy_v1 --source /path/to/etf_daily.csv
python -m scripts.plot_multi_strategy_v1
python -m scripts.verify_prospective_freeze
pytest -q
ruff check backtest portfolio strategies scripts tests
```

The exact protocol is in
[`docs/MULTI_STRATEGY_V1_PROTOCOL.md`](docs/MULTI_STRATEGY_V1_PROTOCOL.md), the full result in
[`reports/multi_strategy_v1/REPORT.md`](reports/multi_strategy_v1/REPORT.md), and the execution
history in [`docs/EXECUTION_LOG.md`](docs/EXECUTION_LOG.md). v2 risk budgeting and v3 tail-risk
budgeting remain separate, unfitted hypotheses.
