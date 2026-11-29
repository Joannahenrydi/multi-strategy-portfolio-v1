# Multi-Strategy Portfolio v1 Report

## Decision

`V1_BASELINE_COMPLETE_PROSPECTIVE_REQUIRED`

This is a portfolio-construction baseline, not a new alpha claim. Frozen TSMOM v33 T1 and Dual
Momentum v1 are allocated 50/50, reset monthly and consolidated at ETF level before costs.

## Historical results

| strategy | period | cagr | sharpe | max_drawdown | calmar | annual_volatility | annual_turnover |
| --- | --- | --- | --- | --- | --- | --- | --- |
| TSMOM_v33_T1 | historical_train | 2.36% | 1.159 | -5.18% | 0.456 | 2.03% | 0.406 |
| Dual_Momentum_v1 | historical_train | 7.47% | 0.594 | -21.33% | 0.350 | 13.71% | 5.702 |
| multi_50_50_5bps | historical_train | 5.06% | 0.712 | -11.94% | 0.424 | 7.30% | 3.111 |
| multi_50_50_10bps | historical_train | 4.89% | 0.690 | -12.11% | 0.404 | 7.31% | 3.111 |
| multi_50_50_20bps | historical_train | 4.57% | 0.647 | -12.46% | 0.367 | 7.31% | 3.111 |
| Dual_BIL_expost_vol_matched | historical_train | 4.23% | 0.604 | -11.85% | 0.357 | 7.30% | N/A |
| Dual_BIL_train_scaled | historical_train | 4.23% | 0.604 | -11.85% | 0.357 | 7.30% | N/A |
| TSMOM_v33_T1 | reused_development | 5.31% | 1.076 | -7.33% | 0.724 | 4.92% | 0.810 |
| Dual_Momentum_v1 | reused_development | 10.26% | 0.820 | -17.28% | 0.594 | 12.94% | 5.789 |
| multi_50_50_5bps | reused_development | 7.84% | 0.945 | -10.35% | 0.758 | 8.36% | 3.345 |
| multi_50_50_10bps | reused_development | 7.66% | 0.925 | -10.36% | 0.739 | 8.36% | 3.345 |
| multi_50_50_20bps | reused_development | 7.30% | 0.885 | -10.39% | 0.702 | 8.36% | 3.345 |
| Dual_BIL_expost_vol_matched | reused_development | 7.17% | 0.871 | -9.83% | 0.730 | 8.36% | N/A |
| Dual_BIL_train_scaled | reused_development | 6.15% | 0.902 | -7.58% | 0.811 | 6.88% | N/A |

## Development risk and tail attribution

| component | variance_contribution_share | component_es_share |
| --- | --- | --- |
| tsmom | 24.50% | 25.65% |
| dual | 75.51% | 74.30% |
| implementation_residual | -0.00% | -0.00% |
| transaction_cost | -0.00% | 0.03% |
| borrow_cost | -0.00% | 0.01% |

The risk table decomposes actual time-varying sleeve contributions plus costs. Component ES is a
descriptive v1 diagnostic and does not alter portfolio weights.

## Implementation diagnostics

| period | average_tsmom_capital_weight | average_dual_capital_weight | average_same_sign_overlap | average_opposing_offset | netted_turnover | naive_separate_turnover | netting_savings_share | total_transaction_cost | maximum_gross | capital_reset_count | blocked_trade_name_events |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| historical_train | 0.49966775137770086 | 0.5003322486222991 | 0.001841593615904142 | 0.0008996674867293383 | 27.987897333910688 | 27.989346317025827 | 5.176909452469194e-05 | 0.014151129181182501 | 0.9024153539383564 | 108 | 0 |
| reused_development | 0.4993450533927174 | 0.5006549466072826 | 0.03803667000565155 | 2.4843959465022784e-13 | 13.366767488166364 | 13.389861232807789 | 0.0017247187435258866 | 0.006724592468773115 | 0.9831470487757537 | 48 | 0 |

## Interpretation

The volatility-matched Dual+BIL rows test whether the consolidated portfolio adds value beyond
simply reducing Dual Momentum's risk with cash. The exact ex-post volatility match is diagnostic;
the train-scaled benchmark is the only scale applied unchanged to development.

All periods were previously available during research. They are not independent OOS evidence.
The strategy remains frozen with `orders_allowed=false`; v2 risk budgeting and v3 tail budgeting
require separate prospective protocols.
