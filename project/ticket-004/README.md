# Ticket 004: Add pure-stdlib G23 SIGKILL crash, backup/restore, and schema refusal resilience tests

- **ID**: ticket-004
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-30
- **Authorization**: SESSION_EXECUTION_AUTHORIZATION (autonomous continuation request to codify verified `G23` crash/resume/backup-restore/schema-version refusal checks as pure-stdlib regression tests without modifying product code, live services, or bypassing protected review/merge boundaries).

## Goal and scope

Add `tests/test_resilience_g23.py` using only the Python standard library and isolated `tempfile.TemporaryDirectory` instances (never touching live system paths or the active `v0.5` service).

## Acceptance criteria

- [x] AC-01: Real `twin_owner run` process survives `SIGKILL (-9)` after `r2`, resumes with `r2` still in `inbox` without losing or duplicating events, advances to `r3`, exits `0` on `SIGTERM`, and replays `UNCHANGED` after `backup`/`restore` (`acceptance_granted=False`, `execution_allowed=False`).
- [x] AC-02: Future `PRAGMA user_version = 2` is refused fail-closed (`rc == 1`, `HOLD`/`ValueError`) by both `status` (leaving DB file bytes identical via `?mode=ro`) and `once` (`acceptance_granted=False`, `execution_allowed=False`).
- [ ] AC-03: Full `unittest` suite (`-B -W error::ResourceWarning`), governance check, `wellman check`, hygiene scan, and protected Validator merge pass.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
