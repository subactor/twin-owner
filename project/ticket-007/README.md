# Ticket 007: Register G14/G22 evaluate_cohort as closed DockURI operation

- **ID**: ticket-007
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-30

## Goal and scope

Append `evaluate_cohort` (`proc://subactor-twin-owner/evaluate-cohort/v1`, `twin_owner/owner.py:evaluate_cohort`) as the 4th pure, recursively closed, zero-`$ref` operation in `operations/dockuri.json` (`integration` workstream), completing the follow-up to `ticket-006` (#6).

## Acceptance criteria

- [ ] AC-01: `python3 -B -W error::ResourceWarning -m unittest discover -s tests -v` passes with 4 ops, 6 closed objects, 1 typed map, and zero `$ref`.
- [ ] AC-02: CoTutorial 0.13.0 `_discover_dockuri_manifest_v1_operations` discovers 4/4 operations including `proc://subactor-twin-owner/evaluate-cohort/v1`.
- [ ] AC-03: `./project/governance-check.sh` passes with 0 errors.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
