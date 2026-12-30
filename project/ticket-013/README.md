# Ticket 013: Pin the Twin Owner documentation standard for operator guidance

- **ID**: ticket-013
- **Owner**: subactor
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION
- **Created**: 2026-12-30

## Goal and scope

SESSION_EXECUTION_AUTHORIZATION covers the requested summary, CoTutorial guide and corrections found while preparing them. The preflight recorded DOCS_ADOPTION and DOCS_INDEX. This change addresses the governance-owned binding of [issue #21](https://github.com/subactor/twin-owner/issues/21). The integration workstream owns the index and actual documents under [issue #12](https://github.com/subactor/twin-owner/issues/12). No claim of independent CI enforcement.

## Acceptance criteria

- [x] AC-01: Resolve the exact published documentation revision and policy. Confirm that the checker accepts this binding and still reports the missing index separately.
- [x] AC-02: Provide an immutable pointer for contributors, run governance, Wellman and the offline suite, and leave workflows and authority unchanged.

## Verification

Wellman supports the published documentation standard in wellmanifest/docs#33. Compared with the subsequently published #37, the policy, templates and checker are byte-identical. The only difference under the standard directory is a catalog test. The candidate preparation check no longer reports DOCS_ADOPTION. DOCS_INDEX remains pending the integration change. The local offline suite passed 64 tests.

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
| Estimated effort | 47 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
