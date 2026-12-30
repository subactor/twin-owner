# Twin Owner offline Python distribution

- **ID**: ticket-001
- **Owner**: subactor
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION
- **Created**: 2026-12-30

## Goal and scope

Deliver the offline Twin Owner observer, synthetic advice, SQLite backup/restore and executable examples as an installable Python package. Keep the existing user service untouched. Retain the source archive, private samples and machine-specific measurements outside the published files. The archive replay and container exercises are separate from the installed tool.

SESSION_EXECUTION_AUTHORIZATION covers the initial governed repository, public subactor/twin-owner on GitHub, a reviewed pull request and a PyPI release using Goal. No service deployment, live queue, personal records or automatic approval is in scope. Publication requires independent validation of the current commit.

## Acceptance criteria

- [x] AC-01: Offline tests verify idempotence, HOLD recovery, stop and revocation, advice boundaries, backup and restore to new files, and zipapp compatibility.
- [x] AC-02: Both Python distribution formats validate and a clean install runs the synthetic example and version command without a checkout.
- [x] AC-03: The local governance check and distribution workflow cover the approved paths. Protected delivery and publication are recorded externally.

## Local evidence

- The governed pytest run passed 44 checks. The module and zipapp both return the same synthetic advice. The separate archive replay belongs to the source experiment suite.
- A clean build produced a wheel and source archive. Strict metadata validation passed. Each artifact passed 17 offline checks in a fresh container, including a real restore of the synthetic 0.5 backup with no duplicate event.
- The repository gate passed and the declared checks agree with the workflow, independent registry and active GitHub ruleset. Remote approval, merge and PyPI upload have separate receipts.
