# Ticket 012: Honor disabled profiles before comparing pairs and evaluating cohorts

- **ID**: ticket-012
- **Owner**: subactor
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION
- **Created**: 2026-12-30

## Goal and scope

SESSION_EXECUTION_AUTHORIZATION covers corrections found while running the requested operational and decision checks. [Issue #19](https://github.com/subactor/twin-owner/issues/19) records the synthetic reproduction against e5cbfb63fa4e49427cf1bdffbc37e17077cac43b. Honor stop, revocation and L0 before cohort input or comparison. Preserve explicit non-execution, existing metrics and invalid-input handling. Deliver only the bounded source correction, contracts and regression tests via protected review.

## Acceptance criteria

- [x] AC-01: All disabled profiles reject direct comparison and evaluation and their schema inputs. CLI reports HOLD and DISABLED without reading the data file.
- [x] AC-02: Test L1 and L2 parity, invalid manifests, unrelated observation behavior and no execution grants.
- [x] AC-03: Run local checks, record limitations, and preserve independent protected delivery without changing the user service or publishing a package.

## Verification

The original code failed 15 subcases across the new regression tests. The corrected candidate passed 67 unittest cases under strict resource warnings and 67 pytest cases including 46 subtests. The managed governance check and targeted Ruff check passed. Local Wellman scanner parity remains unverified. Independent approval and delivery are separate receipts.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 60/100 |
| Complexity | L |
| Estimated effort | 61 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
