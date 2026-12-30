---
{
  "schema": "wellmanifest.docs/document/v1",
  "id": "owner-cotutorial",
  "kind": "information",
  "version": 1,
  "title": "Operating the Twin Owner checks with CoTutorial",
  "status": "implemented",
  "owner": "subactor/twin-owner",
  "scope": "repository",
  "created": "2026-12-30",
  "updated": "2026-12-30",
  "review_after": "2027-01-31",
  "source_revision": "de6396f0e1f150ca0fe1c8045b612a66decb9f63",
  "affected_repositories": [
    "subactor/twin-owner"
  ],
  "evidence": [
    "https://github.com/subactor/twin-owner/issues/12",
    "https://github.com/subactor/twin-owner/pull/20",
    "https://github.com/subactor/twin-owner/pull/22"
  ]
}
---

# Operating the Twin Owner checks with CoTutorial

<!-- docs:section purpose -->
## Purpose

Use this procedure to check recovery, advisory decisions and the evidence available for manual review. A completed run leaves production on `HOLD`. It grants neither execution nor acceptance.

<!-- docs:section scope -->
## Scope

Run from the root of a reviewed Twin Owner source checkout with its own `.venv`, an approved Wellman runtime supporting `run` and CoTutorial on `PATH`. The tested CoTutorial version was 0.13.0. The optional lab belongs to this repository. The published 0.6.0 package predates the cohort command.

Review the [four probes](../../lab/cotutorial/owner-ops.json) and their [implementation](../../lab/cotutorial/check_owner.py) before enabling shell probes. They use the actual CLI, temporary SQLite state, bundled examples and an optional read-only summary. Keep live inboxes, databases, credentials and raw owner records out of the lab.

<!-- docs:section evidence -->
## Evidence

[Regression tests](../../tests/test_lab.py) cover the dependency graph, the observer, fixed decision cases and invalid summaries. [PR #20](https://github.com/subactor/twin-owner/pull/20) fixes evaluation under stopped, revoked and L0 profiles. See the [qualification report](../analysis/owner-qualification.md) for the comparison before and after the fix.

<!-- docs:section content -->
## Run the checks

First check the source and local environment.

```sh
wellman run --help
cotutorial --version
wellman run --root . -- python -B -W error::ResourceWarning -m unittest discover -s tests -v
```

By default, leave `TWIN_OWNER_MONITOR` unset. To read a real observation, set it to the path of a sanitized, regular JSON file supplied by the operator. Run in a shell without production credentials. The procedure does not start a service or request model access.

```sh
mkdir -p .subactor/cache
run_dir=$(mktemp -d .subactor/cache/owner-review.XXXXXXXX) || exit 1
rc=0
cotutorial run lab/cotutorial/owner-ops.json \
  --executor standard --allow-shell-probes --command-timeout 180 \
  --receipt-out "$run_dir/receipt.json" --json > "$run_dir/result.json" || rc=$?
cotutorial receipt verify "$run_dir/receipt.json" --json || exit 1
cat "$run_dir/result.json"
test "$rc" -eq 0
```

Keep both JSON files. Read the exit code, overall status and every step outcome. The result carries the probe output and its digest. Receipt verification alone can succeed on a blocked run. An unsigned receipt provides integrity evidence only.

| Step | Evidence to inspect |
| --- | --- |
| `operations` | One first observation, an unchanged repeat, a held revision and recovery. Backup and restore preserve three rows including the held input. The probe checks refusal to overwrite and a stale heartbeat alarm. |
| `advice` | Five fixed synthetic cases yield one review recommendation, two holds and two referrals. Three disabled profiles hold. |
| `cohort` | An empty cohort has zero eligible pairs and six unknown metrics. Stopped, revoked and L0 profiles refuse evaluation. |
| `review` | This step requires both `operations` and `cohort`. It returns a suggested next action or fails with a bounded diagnostic. |

### Optional monitor summary

Use the format in the [test fixture](../../tests/test_lab.py). The source must be `systemd_user_isolated_empty_inbox` with disabled execution, an empty inbox, one service invocation, no restarts, alarms or late intervals, and no independent verdict. Supply UTC timestamps, integer heartbeat counts, elapsed wall and monotonic time, plus sample counts and minimum and maximum bytes for free disk, available RAM and process RSS. The expected interval is 30 s, the gap bound 45 s and the stale threshold 90 s.

| Observation | Operator action |
| --- | --- |
| No summary supplied | `COLLECT_EVIDENCE` with observation `NOT_RUN`. |
| Fresh, incomplete window | `CONTINUE_OBSERVATION`. Keep the same service running. |
| Completed PASS with at least 86,400 s on both clocks | `REQUEST_INDEPENDENT_REVIEW`. Preserve the source summary and matching digest. |
| Missing file at an explicit path, inconsistent clocks or counters, stale progress, alert, permission claim or failed prerequisite | Stop the review. Check the original evidence and resolve the failing step. |

<!-- docs:section limitations -->
## Limitations

This is a local regression procedure. Known examples cannot estimate real decision quality or time saved. The optional summary is checked for consistency. Its provenance still requires independent verification. A service heartbeat establishes only the observed interval. Process recovery does not establish host reboot recovery.

<!-- docs:section next_actions -->
## Next actions

If `cohort` reports `DISABLED_COHORT`, check the source revision against [#20](https://github.com/subactor/twin-owner/pull/20). If the last step reports `INVESTIGATE_ALERT`, inspect heartbeat age, service restarts and resource history before continuing. Never mark a dependent step complete by hand. For a missed process deadline, retain timings under [#23](https://github.com/subactor/twin-owner/issues/23). Track final observation and real paired evidence under [#11](https://github.com/subactor/twin-owner/issues/11).
