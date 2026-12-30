# Ticket 002: Add read-only DockURI catalog manifest for Twin Owner operations

- **ID**: ticket-002
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-30
- **Authorization**: `SESSION_EXECUTION_AUTHORIZATION` (user autonomous continuation request)

## Goal and scope

Add a read-only `wellmanifest.dockuri/manifest/v1` catalog manifest at
`operations/dockuri.json` registering three pure advisory Twin Owner functions
(`classify`, `predict`, `compare`) with strictly closed Draft 2020-12 schemas
and zero execution authority so `cotutorial repo-registry` discovers them.

## Acceptance criteria

- [x] AC-01: `operations/dockuri.json` registers `classify_case`, `predict_history`, and `compare_synthetic_pair` as `pure` operations with `grants_execution_authority: false` and strictly closed Draft 2020-12 `inputSchema`/`outputSchema`.
- [x] AC-02: All three `runtimeRef` targets resolve and live smoke invocations validate against `outputSchema` with zero errors.
- [x] AC-03: `cotutorial repo-registry` discovers `repositories: 1, operations: 3` with exact `proc://subactor-twin-owner/...` URIs, and full unittest/governance/wellman checks pass.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
