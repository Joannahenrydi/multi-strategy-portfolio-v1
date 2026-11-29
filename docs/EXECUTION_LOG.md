# Execution log

- The first attempted evaluation stopped before producing performance output because an
  unpriceable warm-up name retained a sub-machine-precision target delta. Commit `32981d7`
  preserves those holdings exactly and adds a regression test.
- The next two attempted evaluations completed calculations and CSV serialization, but stopped
  while formatting `REPORT.md` because three report tables still invoked pandas' optional
  `tabulate` formatter. No result file was inspected. All report tables now use the local
  deterministic Markdown formatter; it was frozen before the full evaluation was rerun.

Neither correction changes a signal, period, capital weight, cost parameter or decision rule.
