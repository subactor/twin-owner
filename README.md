# Twin Owner

Twin Owner is an offline Python CLI for inspecting a local snapshot, keeping a SQLite checkpoint across restarts and testing an owner recommendation against synthetic history. It runs on Linux with Python 3.11 or later and uses only the standard library at runtime.

**Advisory only.** A recommendation asks a person to review a case. The program grants no authority, never dispatches a task, never updates a queue and never accepts a result. The production gate stays at `HOLD`. The examples contain invented data. There is no model download, external API or background service installation.

## Try it in an empty directory

Install the distribution in a virtual environment. From a source checkout, use `python -m pip install .` instead of the package name.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install twin-owner
twin-owner --version
python -m twin_owner advise
```

The packaged example compares two fictional outcomes. The expected utility values are 65 and 75. Their ratio describes that example only. Real owner time saved, missed blockers and independent acceptance are unmeasured.

## Verify persistence

Run these commands in a new private lab directory. Use a local filesystem with SQLite WAL and hard link support.

```sh
umask 077
mkdir -p lab/inbox lab/state
printf '%s\n' '{"revision":"demo-1","previous_digest":null,"cases":[]}' > lab/inbox/snapshot.json
twin-owner once --state-dir lab/state --inbox lab/inbox
twin-owner once --state-dir lab/state --inbox lab/inbox
twin-owner status --state-dir lab/state --max-heartbeat-age 90
```

The first invocation returns `OBSERVED`. The second returns `WAITING` with `UNCHANGED`. Status should show one event, the same checkpoint and a fresh heartbeat. A separate process can resume the same state.

The observer compares exact snapshot bytes with the SHA-256 digest recorded in SQLite. Every new revision must supply the last accepted snapshot digest in `previous_digest`, including when the preceding observation was on hold. Changing whitespace changes the digest. A stale base or reused revision is held for inspection. Replace the input atomically with a corrected snapshot to continue. Keep one observer per state directory.

Only regular files up to 1 MiB are read. The snapshot contains a revision, a previous digest and up to 1,000 cases with distinct string IDs. Use only locally authorized, anonymized data. The event journal and status output can contain case IDs.

## Run, pause and stop

Use the packaged demo to prepare an editable profile. The profile uses JSON syntax, a subset of YAML. The observer reads it every cycle.

```sh
python -c 'from importlib.resources import files; print(files("twin_owner").joinpath("owner.wellmanifest.yaml").read_text())' > lab/profile.json
twin-owner run --state-dir lab/state --inbox lab/inbox --manifest lab/profile.json --interval 30
```

Set `stopped` or `revoked` to `true`, or select level `L0`, to pause intake while the heartbeat continues. A missing or malformed explicit profile also pauses intake. Press Ctrl+C or send SIGTERM to stop the process. The one-shot command accepts an optional `--manifest`. Supplying the flag applies the same controls.

`status --state-dir lab/state --max-heartbeat-age 90` returns exit code 3 when the heartbeat is missing, invalid, in the future or older than 90 seconds. A supervisor must run this check. There is no built-in alert delivery. Check the heartbeat reason as well as freshness. `LOW_DISK`, `SOURCE_UNAVAILABLE` and `DISABLED` can all have fresh heartbeats. The default free-space threshold is 16 MiB. The memory reading is available host RAM from Linux, separate from observer RSS.

## Back up and verify recovery

```sh
twin-owner backup --state-dir lab/state --backup-file lab/backup.sqlite
mkdir -p lab/restored
twin-owner restore --backup-file lab/backup.sqlite --restore-target lab/restored/state.sqlite3
twin-owner status --state-dir lab/restored
```

Keep the backup together with its adjacent `.json` manifest. Every destination must be new. Restore checks the bytes, SQLite integrity, schema version, event count and checkpoint before publishing the copy. A matching digest checks consistency. It cannot authenticate the source. Store backups in a trusted, access-controlled directory.

For an upgrade rehearsal, keep the old executable available and start the candidate against the restored copy with a separate inbox. Check that the same snapshot returns `UNCHANGED`. To roll back, stop the candidate and resume the old executable with its original state or a fresh compatible restore. Never overwrite the database of a running observer.

## Scope of advice

`advise` reads only a synthetic scenario. Use `--manifest FILE --scenario FILE` to pass explicit examples. It checks scope, knowledge and budgets before consulting confirmed history. A majority requires at least three eligible examples. An uncertain or conflicting prediction defers to review. A level `L2` draft is only a human-readable preview. History cannot promote a held case. Outcome labels are used after fixing the recommendation.

The observation journal records the deterministic snapshot assessment. It does not infer a live owner profile or train on the inbox. The profile identifier `digitaltwin-run/owner@0.6-draft` is retained for compatibility.

## Check the source

Run the offline suite with `python -B -m unittest discover -s tests -v`. The governed Git checkout also integrates the repository gate with pytest. Build a wheel and source archive with `python -m build` after installing the build frontend.

To make a standalone zipapp from a clean Git checkout, stage only the package in a fresh directory.

```sh
mkdir -p build/zipapp
cp -R twin_owner build/zipapp/
python -m zipapp build/zipapp -m twin_owner.__main__:main -o owner-twin.pyz
python owner-twin.pyz advise
```

## Documentation for operators and contributors

The [documentation manifest](.governance/docs.json) identifies the policy for this
repository. Before preparing an operating procedure or a qualification report,
check the [pinned Wellmanifest standard](https://github.com/wellmanifest/docs/blob/3c44d73f5c8c80d4db7c46777b9fc82439343d3f/docs/standard/POLICY.md)
against an independently trusted checkout. Keep raw observations, state and
backups private. A document check covers placement and structure. Approval and
permission to operate require separate evidence.
