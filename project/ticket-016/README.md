# Ticket 016: Validate advisory inputs against the closed case contracts

- **ID**: ticket-016
- **Owner**: subactor
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION
- **Created**: 2026-12-30

## Goal and scope

SESSION_EXECUTION_AUTHORIZATION covers corrections found while running the requested operational and decision checks. [Issue #28](https://github.com/subactor/twin-owner/issues/28) records ten malformed controls and three valid examples. Apply the declared case shape to classification, history and comparison. Include negative controls in the CoTutorial decision probe. The separate application test workstream owns the catalog tests.

## Acceptance criteria

- [x] AC-01: Verify valid and malformed cases in classification, observation, history and synthetic comparison. Preserve profile stop checks.
- [x] AC-02: Run the CoTutorial decision controls and verify both full test suites, touched file formatting and repository checks.

## Verification

The original code retained all three valid results and missed ten malformed controls. After the correction all 13 outcomes match. Five targeted tests passed after reproducing the failures. The observer retains the valid advice next to a held case and replays one event. The advisory lab now requires all three direct negative controls. Strict unittest passed 84 tests. Pytest passed 84 tests and 127 subtests. The repository checks, Ruff lint and formatting for these six files passed. Formatting in the separate catalog test file remains for the application workstream. Local scanner parity remains unverified.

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
