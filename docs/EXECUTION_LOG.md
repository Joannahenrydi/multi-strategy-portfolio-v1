# Execution log

- The first attempted evaluation stopped before producing performance output because an
  unpriceable warm-up name retained a sub-machine-precision target delta. Commit `32981d7`
  preserves those holdings exactly and adds a regression test.
- The next two attempted evaluations completed calculations and CSV serialization, but stopped
  while formatting `REPORT.md` because three report tables still invoked pandas' optional
  `tabulate` formatter. No result file was inspected. All report tables now use the local
  deterministic Markdown formatter; it was frozen before the full evaluation was rerun.

Neither correction changes a signal, period, capital weight, cost parameter or decision rule.

## 2026-12-06 prospective freeze

The published v1 result commit `4cc2240` was not re-evaluated or optimized. A machine-readable
configuration, file-digest guard, append-only checkpoint ledger and 252-session prospective
decision rule were added. This maintenance changes research governance only; it does not alter a
historical position or result.
