# Prospective evidence intake

No orders or scheduled data feeds. Historical outputs cannot seed performance. This is a local evidence log for externally generated, frozen paper targets. The original protocol and rejection gates take precedence. R01 remains rejected, so synthetic controls only. For the consolidated portfolio, keep the original 2026-12-06 eligibility boundary, append-only corrections and formal gates in the existing prospective directory. Reconcile any gaps from that boundary explicitly. Never claim complete coverage if records are missing.

Before collecting anything, pin this release, input vendor and vintage, eligibility rules, corporate actions, calendar, timestamps, fee schedule, benchmark and fill policy in an independently timestamped registration. Supply an exchange session calendar and verify consecutive sessions externally. Begin only after registration and publication. No retrospective fills. Archive each target digest independently before execution. Never place orders. Retain provider timestamps and original quotes privately. Reconcile positions and cash independently. Treat a missed cutoff, stale quote, missing position return, unmatched digest or cost discrepancy as an incident. Retain the session, log a correction separately and suspend inference.

Run from repository root with a private folder outside Git. Pass one JSON object per invocation to:

    python validation/paper.py /absolute/private/log /absolute/private/event.json

* start: kind=start, first_session (future ISO date).
* signal: kind=signal, session, data_cutoff, execution (UTC ISO timestamps with offset), target_sha256 (hash of target, vintage and frozen release). Use prior available data and the next eligible close. Log an unchanged target on no-trade days.
* settle: kind=settle, session, next_session, gross_return, tc, borrow, funding, net_return, stress_net, turnover and gross. Use daily NAV fractions, unsigned charges, absolute traded notional and gross exposure. Stress uses 20 bp one-way execution with applicable impact, financing and borrow. Archive the actual fill ledger separately.

The collector supplies UTC receipt time, configuration fingerprint and previous-event digest. Example transitions and rejection cases are in test_validation.py. Local timestamps and a hash chain alone cannot prove real-time generation. The next session supplied by the operator is checked for continuity, not against an exchange calendar. The collector cannot verify vendor data or prove actual fills.

Review all sessions at 63 and 126 for operational quality only. At 252 verified sessions publish the complete record, including losses, benchmarks, stress returns and uncertainty. No interim optimization or automatic promotion. For multi-strategy follow the original formal decision rules exactly. For the other studies this is a reporting checkpoint only. Any changed rule starts a separate, newly registered track.
