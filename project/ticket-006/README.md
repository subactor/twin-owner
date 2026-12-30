# Ticket 006: Prepare DockURI manifest tests for evaluate_cohort and zero-ref guard

- **ID**: ticket-006
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-30

## Goal and scope

Update `tests/test_dockuri_manifest.py` so that:
- It accepts the current 3 base operations (`classify_case`, `predict_history`, `compare_synthetic_pair`) and the forthcoming 4th `evaluate_cohort` operation without breaking CI across the `application`/`integration` workstream split.
- It enforces recursive `outputSchema` closure (`expected_closed = 3 + (3 if "evaluate_cohort" in ops_by_id else 0)` and `typed_maps == 1`).
- It rejects any `$ref`, `$recursiveRef`, or `$dynamicRef` anywhere in `operations/dockuri.json`.
- It smoke-tests `owner.evaluate_cohort` across `UNKNOWN`, `SYNTHETIC_ONLY`, `UNVERIFIED`, and `MEASURED_ADVISORY`, and checks `inputSchema`/`outputSchema` closure when `evaluate_cohort` is registered.

## Acceptance criteria

- [ ] AC-01: `python3 -B -W error::ResourceWarning -m unittest discover -s tests -v` passes with both 3-op and 4-op manifests.
- [ ] AC-02: `ruff check tests/test_dockuri_manifest.py` and `./project/governance-check.sh` pass with zero errors.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
