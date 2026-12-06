# Multi-Strategy v1 — Prospective Validation Freeze

Frozen on 2026-12-06 (Asia/Hong_Kong), after the historical v1 report and before any observation
eligible for this prospective record. The first eligible observation is the first market session
strictly after the freeze date. Earlier data can provide warm-up state but cannot enter prospective
performance statistics.

This protocol operationalizes one rule: historical research has ended. The configuration is no
longer an object for optimization.

## Configuration that cannot change

- TSMOM v33 T1 source commit `0523a1a`.
- Dual Momentum v1 source commit `98d1ff2`.
- 50%/50% initial capital and calendar-month-end reset with next-session-close execution.
- Source universes, signals, calibration, risk limits and internal rebalance schedules.
- ETF-level order consolidation and net cost ledger.
- No portfolio leverage, volatility target, drawdown overlay or risk-budget optimizer.
- Baseline 5 bps one-way execution cost, mandatory 10/20 bps stresses, square-root impact and the
  1% annual short-borrow proxy.

The canonical machine-readable specification is `config/prospective_v1.json`. Critical source and
protocol hashes are stored in `config/prospective_freeze_manifest.json` and checked by
`python -m scripts.verify_prospective_freeze`.

## Observation and checkpoint discipline

- Prospective observations are append-only. Corrections must preserve the original row and add a
  reasoned correction record; silent backfilling is prohibited.
- The 63- and 126-session checkpoints are descriptive only. They cannot promote, reject or modify
  the strategy.
- The first formal decision occurs after at least 252 eligible sessions.
- Intermediate drawdowns, attractive curves or disappointing results cannot trigger a parameter
  change, universe substitution, early stop or new optimizer.
- Historical 2008–2020 results remain reused development evidence. No historical period can be
  relabeled as prospective or pristine OOS.

## Prespecified formal decision

After at least 252 eligible sessions, label the unchanged strategy
`PROSPECTIVE_VALIDATION_SURVIVED` only if all of the following are true:

1. baseline 5 bps cumulative net return is strictly positive;
2. baseline annualized Sharpe is strictly positive;
3. cumulative net return remains strictly positive at 20 bps one-way cost;
4. daily accounting reconciles and the maximum gross exposure does not exceed `1.0000001`;
5. the frozen configuration digest still verifies.

Otherwise record `PROSPECTIVE_VALIDATION_FAILED_KEEP_FROZEN`. Failure does not authorize tuning
v1. Any later hypothesis must receive a new version, a new protocol and a new forward record.

Passing this research gate does not authorize live orders. `orders_allowed=false` remains fixed;
paper/live promotion requires a separate operational, compliance and brokerage review.

## Permitted maintenance

Documentation, tests and bug fixes are allowed only when they do not change a signal, position,
return, cost, date eligibility or decision. Every such change must be documented before the next
prospective observation is processed. A result-changing correction invalidates the current
prospective run and requires a new version; it cannot be silently absorbed into v1.
