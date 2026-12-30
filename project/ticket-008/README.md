# Ticket 008: Add fail-closed evaluate-cohort CLI subcommand for G14/G22

- **ID**: ticket-008
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-30

## Goal and scope

`SESSION_EXECUTION_AUTHORIZATION`: user requested continuing Atlas r6.82 execution using `cotutorial` for decision and operational checks (`G14`/`G22`).

Add a fail-closed `evaluate-cohort` CLI subcommand and `--cohort` option to `twin_owner/__main__.py` calling `owner.evaluate_cohort`, plus 3 pure-stdlib CLI regression tests in `tests/test_owner.py`. Keep `run`, `once`, `status`, `backup`, `restore`, `advise`, `operations/dockuri.json`, `tests/test_dockuri_manifest.py`, `VERSION`, `pyproject.toml`, and `dist/` unchanged. Keep `G14`, `G22`, and `production_gate` honestly `HOLD`.

## Acceptance criteria

- [x] AC-01: `evaluate-cohort --cohort <file> --manifest <file>` emits canonical `twin-owner.cohort-evaluation/v1` JSON with `manifest_digest` and `cohort_digest`, creates no state directory, keeps empty cohorts `UNKNOWN` with all 6 metrics `None`, and computes exact metrics only for `independent_verified` eligible pairs.
- [x] AC-02: Missing `--cohort`, missing file, malformed/duplicate JSON, and authority-claiming inputs exit `2` with fail-closed `status="HOLD"`, `reason="INVALID_INPUT"`, `execution_allowed=False`, `grants_execution_authority=False`, `acceptance_granted=False`, `automatic_promotion=False` without tracebacks or path leakage; `--cohort` is rejected on all other subcommands.
- [x] AC-03: Full pure-stdlib unittest suite passes (`-B -W error::ResourceWarning`), governance check passes (`GOV-PASS 0`), `wellman check` reports `0` errors, and hygiene scan reports `0` host-path/secret hits.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 36/100 |
| Complexity | M |
| Estimated effort | 37 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
