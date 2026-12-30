# Ticket 003: Add pure-stdlib DockURI manifest and typed-map contract tests

- **ID**: ticket-003
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-30

## Goal and scope

Add pure-stdlib conformance and typed-map contract tests in
`tests/test_dockuri_manifest.py` for `operations/dockuri.json` (`G14`):

- Verify the catalog envelope (`wellmanifest.dockuri/manifest/v1`,
  `grants_execution_authority=false`, 3 pure operations, closed `inputSchema`
  roots).
- Recursively verify `outputSchema` closure across all 3 operations, including
  the explicit typed non-negative-integer map contract on
  `predict_history.outputSchema.properties.counts` (no unclosed object or
  untyped `additionalProperties`).
- Verify `runtimeRef` resolution and signature parity against
  `inputSchema["required"]`.
- Smoke-invoke `classify`, `predict`, and `compare` and verify outputs conform
  to their declared schemas and `owner.DECISIONS`.

Do not modify `operations/dockuri.json`, `twin_owner/**`, `pyproject.toml`, or
the running `v0.5` service.

`SESSION_EXECUTION_AUTHORIZATION`: authorized by the user's explicit
continuation request (`kontynuuj`). Publication proceeds only through the
declared promoted Local Validator (`autonomous-validator-proof`).

## Acceptance criteria

- [x] AC-01: `tests/test_dockuri_manifest.py` uses pure stdlib and verifies envelope, recursive `outputSchema` closure, and the `predict_history.counts` typed-map contract.
- [x] AC-02: `runtimeRef` callables resolve with matching signatures and live smoke outputs conform to the declared schemas.
- [x] AC-03: Full `unittest -B -W error::ResourceWarning`, `./project/governance-check.sh`, `wellman check`, and GitHub Actions pass.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
