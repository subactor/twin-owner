# Ticket 011: Verify Twin Owner operations and advice with CoTutorial

- **ID**: ticket-011
- **Owner**: subactor
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION
- **Created**: 2026-12-30

## Goal and scope

SESSION_EXECUTION_AUTHORIZATION covers the requested summary, remaining tickets, operational and decision checks with CoTutorial, and correction of observed errors. This work implements [issue #12](https://github.com/subactor/twin-owner/issues/12). The ticket covers local checks, tests, documentation and protected delivery. Runtime defects require their own scoped fix. No package upload, service replacement, queue mutation or owner acknowledgement.

## Acceptance criteria

- [x] AC-01: Demonstrate one write per distinct snapshot, recovery from HOLD, a non-overwriting restore and stale heartbeat detection using disposable state.
- [x] AC-02: Compare fixed advisory cases and unknown evidence without promoting synthetic outcomes or enabling execution.
- [x] AC-03: Run CoTutorial, verify the receipt and test failure propagation without a manual confirmation.
- [x] AC-04: Provide the repeatable procedure, a bounded release summary and links to the remaining owner tasks. Check governance and source quality.

## Verification

CoTutorial 0.13.0 completed all four checks with a sanitized in-progress summary after #20. The same plan previously stopped at the disabled cohort. Without shell permission it ran zero commands. A simulated alert blocked review and an absent summary requested evidence. Verified unsigned receipts establish integrity only. After the G23 correction in #25, strict unittest passed 77 tests and pytest passed 77 tests plus 101 subtests. Both documentation plans and completion checks passed against the pinned standard adopted in #22. Ruff and the repository gate passed. Local scanner parity remains unverified. No service restart, production action or package upload.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 64/100 |
| Complexity | L |
| Estimated effort | 67 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
