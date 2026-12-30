# Ticket 015: Publish the new SQLite schema and version atomically

- **ID**: ticket-015
- **Owner**: subactor
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION
- **Created**: 2026-12-30

## Goal and scope

SESSION_EXECUTION_AUTHORIZATION covers corrections found while running the requested operational checks. During [#23](https://github.com/subactor/twin-owner/issues/23), two isolated faults left one or both application tables visible at schema version zero. Make the existing schema and version durable together without altering the format or weakening synchronization. Use protected review and retain the original timing failure as a separate observation.

## Acceptance criteria

- [x] AC-01: Reproduce partial writes and prove rollback, version protection, retry and preservation of existing data.
- [x] AC-02: Verify the full test suite, measured CLI start and replay, and repository checks with unchanged time limits.

## Verification

Creation of the second table and recording the version each failed in an isolated control. The original implementation left partial schema objects. Both failures now roll back cleanly. The tests also cover an existing version-zero database and a concurrent writer advancing the version. An isolated SIGKILL just before commit left zero application tables and version zero. Retry and restore produced one event without duplicates. Both measured CLI runs returned within 10 seconds and stopped within 4 seconds. The earlier timeout remains unexplained. All 80 tests passed under strict unittest. Pytest passed 80 tests and 103 subtests. The governance and Ruff checks passed. Local scanner parity remains unverified. Independent approval is separate.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 60/100 |
| Complexity | M |
| Estimated effort | 59 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
