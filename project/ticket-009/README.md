# Ticket 009: Bump twin-owner version to 0.6.1 for wheel parity

- **ID**: ticket-009
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-30

## Goal and scope

Bump `twin-owner` from `0.6.0` to `0.6.1` across `VERSION`, `pyproject.toml`, and `twin_owner/__init__.py` so a fresh local `dist/twin_owner-0.6.1-py3-none-any.whl` can be built alongside the preserved `0.6.0` artifact, restoring `wellmanifest/python` (`PYTHON-DIST-001` / `PYTHON-DIST-003`) parity after `evaluate_cohort` (#5) and its CLI subcommand (#8) merged.

- No runtime code or dependency changes.
- No PyPI upload and no overwrite of `dist/twin_owner-0.6.0-*`.

## Acceptance criteria

- [ ] AC-01: `unittest discover -s tests -q`, `ruff check twin_owner/__init__.py`, `./project/governance-check.sh`, and `wellman check` pass with 0 errors.
- [ ] AC-02: After merge, building `dist/twin_owner-0.6.1-py3-none-any.whl` and running `twine check --strict` makes `wellman fleet check` and `wellman cotutorial run fleet-check` pass (`valid: true, errors: 0`).

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
