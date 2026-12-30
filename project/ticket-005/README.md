# Ticket 005: Add fail-closed G14/G22 cohort 6-metric retrospective evaluator

- **ID**: ticket-005
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-30

## Goal and scope

`SESSION_EXECUTION_AUTHORIZATION`: user requested continuing Atlas r6.82 execution using `cotutorial` for decision and operational checks (`G14`/`G22`).

Add a fail-closed, pure-stdlib `evaluate_cohort(pairs, m)` helper in `twin_owner/owner.py` to compute the 6 retrospective G14/G22 metrics (`quality_delta`, `cost_delta`, `owner_minutes_saved`, `rework_delta`, `risk_delta`, `odt_score_mean`) plus `agreement_rate` ONLY from `independent_verified`, in-limit, accepted pairs. Keep `check_manifest`, `within`, `compare`, `predict`, `advise`, `operations/dockuri.json`, `twin_owner/__main__.py`, `VERSION`, and `dist/` unchanged. Keep `G14`, `G22`, and `production_gate` honestly `HOLD`.

## Acceptance criteria

- [x] AC-01: Empty, `synthetic`, `imported_unverified`, and ineligible cohorts never emit measured metrics (all 6 metrics and `agreement_rate` stay `None`) and preserve `production_gate="HOLD"`, `execution_allowed=False`, `grants_execution_authority=False`, `acceptance_granted=False`, and `automatic_promotion=False`.
- [x] AC-02: Mixed `independent_verified` cohorts enforce exact partition accounting (`eligible + synthetic + unverified + ineligible == total`), compute exact 6 deltas, `odt_score_mean`, `agreement_rate`, and deterministic `evaluation_digest`, and reject malformed pairs, duplicates, booleans-as-ints, and extra authority fields fail-closed.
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
