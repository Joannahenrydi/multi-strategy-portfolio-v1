# Execution log

- The first attempted evaluation stopped before producing performance output because an
  unpriceable warm-up name retained a sub-machine-precision target delta. Commit `32981d7`
  preserves those holdings exactly and adds a regression test.
- The second attempted evaluation completed the calculations and CSV serialization, but stopped
  while formatting `REPORT.md` because pandas treated `tabulate` as an undeclared runtime option.
  No result file was inspected. The local deterministic Markdown formatter was frozen before the
  full evaluation was rerun from the beginning.

Neither correction changes a signal, period, capital weight, cost parameter or decision rule.
