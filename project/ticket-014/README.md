# Ticket 014: Wait for matching heartbeat and verified replay in G23

- **ID**: ticket-014
- **Owner**: subactor
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION
- **Created**: 2026-12-30

## Goal and scope

SESSION_EXECUTION_AUTHORIZATION covers corrections found while running the requested operational checks. In [#24](https://github.com/subactor/twin-owner/issues/24) the status command saw the first committed event before the heartbeat file existed. Correct the test to observe both facts and require proof of replay by the restarted child. Keep all original time limits, product behavior and CI settings. Use protected review for delivery.

## Acceptance criteria

- [x] AC-01: Verify matching heartbeat, restart replay and bounded failure using deterministic controls and a real isolated observer.
- [x] AC-02: Validate the full suite, repository governance and file scope with no runtime changes.

## Verification

A read between commit and file publication reproduced a missing heartbeat. The old helper also accepted a committed row without the file. The new helper rejects that control, waits for a matching checkpoint and requires two later WAITING/UNCHANGED beats from the new observer. All four G23 cases passed. The full strict unittest suite passed 69 tests and pytest passed 69 tests plus 46 subtests. The governance and Ruff checks passed. Local scanner parity remains unverified. Independent approval is separate.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 48/100 |
| Complexity | M |
| Estimated effort | 44 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
