# Ticket 010: Close nested dockuri input schemas fail-closed for twin-owner operations

- **ID**: ticket-010
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-30

## Goal and scope

Close all nested `inputSchema` objects in `operations/dockuri.json` fail-closed
(zero `$ref`, recursive closure without changing `outputSchema` or top-level
`inputSchema.required`) and add `DockUriInputSchemaClosureTests` in
`tests/test_owner.py` covering closure, demo/cohort payload conformance, and
empty `{}` rejection on every nested input object.

Authorization: `SESSION_EXECUTION_AUTHORIZATION` recorded for Atlas r6.83
G14/G22 hardening; independent review/merge remains owned by Local Validator
`402bfeee`.

## Acceptance criteria

- [x] AC-01: Zero `$ref` and all nested objects in `inputSchema` across all 4 operations in `operations/dockuri.json` are closed fail-closed.
- [x] AC-02: Demo/cohort payloads validate against `inputSchema`, empty `{}` fails required-field validation on every nested input object, and existing `tests/test_dockuri_manifest.py` passes unchanged.
- [x] AC-03: `cotutorial repo-registry` reports 4 operations and hygiene checks pass with 0 hits.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 52/100 |
| Complexity | M |
| Estimated effort | 51 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
