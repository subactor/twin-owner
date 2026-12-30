# Ticket 017: Check closed advisory inputs through the DockURI runtime references

- **ID**: ticket-017
- **Owner**: subactor
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION
- **Created**: 2026-12-30

## Goal and scope

SESSION_EXECUTION_AUTHORIZATION covers corrections found while running the requested operational and decision checks. [Issue #28](https://github.com/subactor/twin-owner/issues/28) includes a catalog conformance check. [PR #29](https://github.com/subactor/twin-owner/pull/29) corrected the underlying functions in ticket-016. Extend the application-owned contract tests to call each declared entry point with valid and malformed cases. Check formatting of the touched test file.

## Acceptance criteria

- [x] AC-01: Verify the existing catalog against its runtime entry points. Check extra, missing and malformed fields alongside the minimal or complete valid inputs.
- [x] AC-02: Run all contract and repository tests, CoTutorial controls, formatting and governance on the candidate.

## Verification

All ten contract tests passed. The two new tests exercise the declared entry points and add 41 subtests. The 16 pre-existing functions in this test file retain identical syntax trees after formatting. Strict unittest passed 86 tests. Pytest passed 86 tests and 168 subtests. Ruff lint and formatting passed across the package, tests and CoTutorial lab. The repository checks passed. Local scanner parity remains unverified. Technical review is separate from product acceptance.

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
