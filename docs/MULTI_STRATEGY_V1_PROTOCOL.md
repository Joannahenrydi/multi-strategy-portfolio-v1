# Multi-Strategy Portfolio v1 — Frozen Protocol

Frozen before historical evaluation. This experiment tests portfolio construction, not a new alpha
signal. It combines exactly two already frozen sources:

- Defensive TSMOM v33 T1, public source commit `0523a1a`.
- Cross-Asset Dual Momentum v1, public source commit `98d1ff2`.

Neither source signal, calibration, universe, selection rule, internal rebalance schedule or risk
constraint may be changed. v1 does not search capital weights.

## Fixed capital and execution rule

- Initial capital: 50% TSMOM and 50% Dual Momentum.
- Capital weights drift with gross sleeve returns.
- At each calendar month end, decide to restore 50/50; execute at the following session close.
- Consolidate both sleeves' next-session ETF targets before trading. Opposing trades and common
  holdings are netted at ETF level; costs are charged once on the resulting portfolio trade.
- No portfolio-level leverage, volatility target, drawdown overlay or risk-budget optimizer.
- Unused exposure inside a source sleeve remains governed by that frozen sleeve.

The unified baseline cost model is 5 bps one-way before square-root impact, plus a 1% annual proxy
on consolidated short exposure. Otherwise identical 10 and 20 bp cost stresses are mandatory.
Adjusted prices include distributions. ADV and volatility used for costs are lagged.

## Prespecified diagnostics

Report train (2008–2016) and reused development (2017–2020) only. Every interval is historical
development evidence, not a new OOS test.

Required comparisons:

1. Frozen TSMOM and Dual Momentum sleeves.
2. Formal consolidated 50/50 portfolio.
3. Dual Momentum plus BIL scaled to the consolidated portfolio's realized volatility. This is an
   ex-post diagnostic, not a tradable candidate.
4. A train-volatility-calibrated Dual+BIL benchmark applied unchanged to development.

Required attribution includes actual capital weights, variance contribution, common-holding
overlap, opposing-position offsets, netting savings, joint losses, 95% expected shortfall and
descriptive component ES. Component ES is diagnostic only and cannot trigger a v1 rule change.

## Decision discipline

v1 has no optimization-based acceptance gate. Completion requires accounting reconciliation,
nonnegative capital weights, exactly 50/50 capital resets, a maximum consolidated gross exposure
of 100% plus numerical tolerance and no use of 2021–2024. The output status is either
`V1_BASELINE_COMPLETE_PROSPECTIVE_REQUIRED` or `V1_INVALID_ACCOUNTING`.

Results cannot authorize paper/live orders. `orders_allowed=false`. Risk-budgeting, marginal-risk
optimization and tail-risk budgeting belong to separately frozen v2/v3 hypotheses.
