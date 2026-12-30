"""Owner Digital Twin continuous local advisory observer. No network or execution."""

import argparse
import hashlib
import json
import os
import pathlib
import signal
import sqlite3
import stat
import sys
import time
from contextlib import closing
from importlib.resources import files

from . import __version__, maintenance, owner

MAX_BYTES = 1_048_576
MAX_CASES = 1000
_CREATE_TABLES = (
    "CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,digest TEXT UNIQUE NOT NULL,revision TEXT,status TEXT NOT NULL,reason TEXT NOT NULL,result TEXT NOT NULL,at INTEGER NOT NULL);",
    "CREATE TABLE IF NOT EXISTS checkpoint(id INTEGER PRIMARY KEY CHECK(id=1),revision TEXT NOT NULL,digest TEXT NOT NULL);",
)
SCHEMA = "\n".join(_CREATE_TABLES)


def strict_pairs(pairs):
    ans = {}
    for k, v in pairs:
        if k in ans:
            raise ValueError("duplicate key")
        ans[k] = v
    return ans


def strict_load(raw):
    return json.loads(
        raw,
        object_pairs_hook=strict_pairs,
        parse_constant=lambda x: (_ for _ in ()).throw(ValueError("nonfinite")),
    )


def canon(x):
    return json.dumps(
        x, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )


def hashbytes(b):
    return hashlib.sha256(b).hexdigest()


def _supported_schema_version(db):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version not in (0, maintenance.SCHEMA_VERSION):
        raise ValueError("unsupported schema version")
    return version


def connect(path):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(path, timeout=10, isolation_level=None)
    try:
        version = _supported_schema_version(db)
        if db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
            raise ValueError("SQLite WAL mode unavailable")
        db.execute("PRAGMA synchronous=FULL")
        if version == 0:
            # A different initializer may have completed while we acquired the lock.
            db.execute("BEGIN IMMEDIATE")
            version = _supported_schema_version(db)
        # executescript would commit an open transaction before running the DDL.
        for statement in _CREATE_TABLES:
            db.execute(statement)
        if version == 0:
            db.execute(f"PRAGMA user_version={maintenance.SCHEMA_VERSION}")
        db.commit()
        return db
    except BaseException:
        db.close()
        raise


def checkpoint(db):
    r = db.execute("SELECT revision,digest FROM checkpoint WHERE id=1").fetchone()
    return dict(zip(("revision", "digest"), r)) if r else None


def readsnapshot(path):
    try:
        # A regular file, no symlink, size limit; nonblocking open prevents FIFO races.
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode):
            raise ValueError("not a regular file")
        data = f.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("oversized snapshot")
        return data


def classify(c):
    if not isinstance(c, dict):
        return "HOLD"
    flags = (
        "criteria",
        "scope",
        "approval",
        "evidence",
        "version",
        "duplicate",
        "compatibility",
        "kind",
    )
    if not all(k in c for k in flags):
        return "HOLD"
    if c["kind"] not in ("routine", "material", "unknown"):
        return "HOLD"
    if c["kind"] != "routine":
        return "REVIEW_REQUIRED"
    if (
        c["criteria"] != "owner_defined"
        or c["scope"] != "confirmed"
        or c["approval"] != "current"
        or c["evidence"] != "verified"
        or c["version"] != "aligned"
        or c["duplicate"] is not False
        or c["compatibility"] not in ("exact", "mapped_verified")
    ):
        return "HOLD"
    return "RECOMMEND_REVIEW"


def assess(raw, prev):
    try:
        s = strict_load(raw)
        # Reject unpaired Unicode surrogates and non-finite numeric values before writing.
        canon(s).encode("utf-8")
        if not isinstance(s, dict) or set(s) != {
            "revision",
            "previous_digest",
            "cases",
        }:
            raise ValueError("invalid envelope")
        rev = s["revision"]
        prevd = s["previous_digest"]
        cases = s["cases"]
        if (
            not isinstance(rev, str)
            or not 1 <= len(rev) <= 100
            or not isinstance(cases, list)
            or len(cases) > MAX_CASES
        ):
            raise ValueError("invalid shape")
        if not all(
            isinstance(c, dict)
            and isinstance(c.get("id"), str)
            and 1 <= len(c["id"]) <= 100
            for c in cases
        ):
            raise ValueError("invalid case ID")
        if len({c["id"] for c in cases}) != len(cases):
            raise ValueError("duplicate cases")
        if prev and rev == prev["revision"]:
            return rev, "HOLD", "REVISION_CONFLICT", []
        if prevd != (prev["digest"] if prev else None):
            return rev, "HOLD", "BASE_MISMATCH", []
        rows = [
            {
                "id": c["id"],
                "advice": classify(c),
                "execution_allowed": False,
                "acceptance_granted": False,
            }
            for c in cases
        ]
        return rev, "OBSERVED", "VALID_SNAPSHOT", rows
    except (ValueError, TypeError, KeyError, UnicodeDecodeError, RecursionError):
        return None, "HOLD", "INVALID_SNAPSHOT", []


def cycle(db, raw):
    if raw is None:
        return {
            "state": "WAITING",
            "reason": "NO_SNAPSHOT",
            "checkpoint": checkpoint(db),
        }
    d = hashbytes(raw)
    db.execute("BEGIN IMMEDIATE")
    try:
        seen = db.execute(
            "SELECT status,reason FROM events WHERE digest=?", (d,)
        ).fetchone()
        if seen:
            cp = checkpoint(db)
            db.commit()
            return {
                "state": "WAITING",
                "reason": "UNCHANGED",
                "last_observation": seen[0],
                "last_reason": seen[1],
                "checkpoint": cp,
            }
        rev, status, reason, rows = assess(raw, checkpoint(db))
        if (
            status == "OBSERVED"
            and db.execute(
                "SELECT 1 FROM events WHERE revision=? AND status='OBSERVED' LIMIT 1",
                (rev,),
            ).fetchone()
        ):
            status, reason, rows = "HOLD", "REVISION_REUSE", []
        db.execute(
            "INSERT INTO events(digest,revision,status,reason,result,at) VALUES (?,?,?,?,?,?)",
            (d, rev, status, reason, canon(rows), int(time.time())),
        )
        if status == "OBSERVED":
            db.execute(
                "INSERT INTO checkpoint VALUES (1,?,?) ON CONFLICT(id) DO UPDATE SET revision=excluded.revision,digest=excluded.digest",
                (rev, d),
            )
        cp = checkpoint(db)
        db.commit()
        return {
            "state": status,
            "reason": reason,
            "checkpoint": cp,
            "recommendations": len(rows),
            "authority": "NONE",
            "execution_allowed": False,
        }
    except BaseException:
        db.rollback()
        raise


def status(db):
    r = db.execute(
        "SELECT seq,digest,revision,status,reason,result,at FROM events ORDER BY seq DESC LIMIT 1"
    ).fetchone()
    last = (
        dict(zip(("seq", "digest", "revision", "status", "reason", "result", "at"), r))
        if r
        else None
    )
    if last:
        last["result"] = json.loads(last["result"])
    return {
        "version": __version__,
        "schema_version": maintenance.SCHEMA_VERSION,
        "checkpoint": checkpoint(db),
        "event_count": db.execute("SELECT count(*) FROM events").fetchone()[0],
        "last_event": last,
        "production_gate": "HOLD",
        "execution_allowed": False,
    }


def pause_reason(path):
    if path is None:
        return None
    try:
        m = strict_load(readsnapshot(path))
        return "DISABLED" if owner.profile_disabled(m) else None
    except (ValueError, TypeError, OSError, RecursionError):
        return "INVALID_MANIFEST"


def example(path, name):
    """Load an explicit path or a packaged synthetic example, never a cwd fallback."""
    raw = (
        readsnapshot(path)
        if path is not None
        else files("twin_owner").joinpath(name).read_bytes()
    )
    if raw is None:
        raise ValueError("input file missing")
    return strict_load(raw)


def advice(args):
    try:
        manifest = example(args.manifest, "owner.wellmanifest.yaml")
        disabled = owner.profile_disabled(manifest)
        request = None if disabled else example(args.scenario, "owner-demo.json")
        result = owner.advise(manifest, request, classify)
        result["manifest_digest"] = hashbytes(canon(manifest).encode())
        print(canon(result))
        return 0
    except (ValueError, TypeError, AttributeError, OSError, RecursionError):
        print(
            canon(
                {
                    "advice": "HOLD",
                    "reason": "INVALID_INPUT",
                    "authority": "NONE",
                    "production_gate": "HOLD",
                    "acceptance_granted": False,
                    "execution_allowed": False,
                    "dispatch": False,
                }
            )
        )
        return 2


def cohort_hold(reason):
    print(
        canon(
            {
                "schema": owner.COHORT_SCHEMA,
                "authority": owner.COHORT_AUTHORITY,
                "status": "HOLD",
                "reason": reason,
                "production_gate": "HOLD",
                "execution_allowed": False,
                "grants_execution_authority": False,
                "acceptance_granted": False,
                "automatic_promotion": False,
            }
        )
    )
    return 2


def evaluate_cohort_cli(args):
    try:
        manifest = example(args.manifest, "owner.wellmanifest.yaml")
        if owner.profile_disabled(manifest):
            return cohort_hold("DISABLED")
        if args.cohort is None:
            raise ValueError("cohort file required")
        raw = readsnapshot(args.cohort)
        if raw is None:
            raise ValueError("cohort file missing")
        pairs = strict_load(raw)
        result = owner.evaluate_cohort(pairs, manifest)
        result["manifest_digest"] = hashbytes(canon(manifest).encode())
        result["cohort_digest"] = hashbytes(raw)
        print(canon(result))
        return 0
    except (ValueError, TypeError, AttributeError, OSError, RecursionError):
        return cohort_hold("INVALID_INPUT")


def observe(db, args):
    health = maintenance.health(args.state_dir)
    pause = pause_reason(args.manifest)
    if pause:
        result = {"state": "WAITING", "reason": pause}
    elif health["disk_free_bytes"] < args.min_free_mib * 1024 * 1024:
        result = {"state": "WAITING", "reason": "LOW_DISK"}
    else:
        try:
            result = cycle(db, readsnapshot(args.inbox / "snapshot.json"))
        except (OSError, ValueError):
            result = {"state": "WAITING", "reason": "SOURCE_UNAVAILABLE"}
    result.update(
        checkpoint=checkpoint(db),
        authority="NONE",
        execution_allowed=False,
        acceptance_granted=False,
    )
    maintenance.atomic_json(
        args.state_dir / "heartbeat.json",
        {
            "at_unix": int(time.time()),
            "state": result["state"],
            "reason": result["reason"],
            "health": health,
            "checkpoint": result["checkpoint"],
            "execution_allowed": False,
            "version": __version__,
        },
    )
    return result


def run_observer(db, args):
    if args.command == "once":
        print(canon(observe(db, args)))
        return 0
    stopped = False

    def stop(*_):
        nonlocal stopped
        stopped = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    previous = None
    while not stopped:
        result = observe(db, args)
        if result != previous:
            print(canon(result), flush=True)
        previous = result
        until = time.monotonic() + args.interval
        while not stopped and time.monotonic() < until:
            time.sleep(min(0.25, max(0, until - time.monotonic())))
    return 0


def inspect_state(args, path):
    with closing(
        sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("BEGIN")
        if (
            db.execute("PRAGMA user_version").fetchone()[0]
            != maintenance.SCHEMA_VERSION
        ):
            raise ValueError("unsupported schema version")
        if args.command == "backup":
            print(canon(maintenance.backup(db, args.backup_file)))
            return 0
        result = status(db)
    if args.max_heartbeat_age is not None:
        result["heartbeat"] = maintenance.heartbeat_status(
            args.state_dir / "heartbeat.json", args.max_heartbeat_age
        )
    print(canon(result))
    return (
        0
        if args.max_heartbeat_age is None or result["heartbeat"]["state"] == "FRESH"
        else 3
    )


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="twin-owner", description=__doc__, allow_abbrev=False
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    parser.add_argument(
        "command",
        choices=(
            "run",
            "once",
            "status",
            "backup",
            "restore",
            "advise",
            "evaluate-cohort",
        ),
    )
    parser.add_argument(
        "--state-dir",
        type=pathlib.Path,
        help="private directory containing state.sqlite3 and heartbeat.json",
    )
    parser.add_argument(
        "--inbox", type=pathlib.Path, help="directory containing a local snapshot.json"
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=30,
        help="seconds between run cycles (default 30)",
    )
    parser.add_argument(
        "--backup-file",
        type=pathlib.Path,
        help="a new backup or an existing restore source",
    )
    parser.add_argument(
        "--restore-target",
        type=pathlib.Path,
        help="new SQLite file, never the active database",
    )
    parser.add_argument("--min-free-mib", type=int, default=16)
    parser.add_argument(
        "--manifest",
        type=pathlib.Path,
        help="owner profile in JSON syntax, required for run",
    )
    parser.add_argument(
        "--scenario", type=pathlib.Path, help="synthetic advisory scenario for advise"
    )
    parser.add_argument(
        "--cohort",
        type=pathlib.Path,
        help="JSON list of owner/twin cohort pairs for evaluate-cohort",
    )
    parser.add_argument(
        "--max-heartbeat-age",
        type=int,
        help="status exits 3 unless heartbeat is fresh within this many seconds",
    )
    args = parser.parse_args(argv)
    if args.max_heartbeat_age is not None and (
        args.command != "status" or args.max_heartbeat_age < 1
    ):
        parser.error(
            "--max-heartbeat-age requires status and a positive number of seconds"
        )
    if args.cohort is not None and args.command != "evaluate-cohort":
        parser.error("--cohort requires evaluate-cohort")
    if args.command == "advise":
        return advice(args)
    if args.command == "evaluate-cohort":
        return evaluate_cohort_cli(args)
    if args.command in ("backup", "restore") and args.backup_file is None:
        parser.error("--backup-file required")
    if args.command == "restore" and args.restore_target is None:
        parser.error("--restore-target required")
    if args.command != "restore" and args.state_dir is None:
        parser.error("--state-dir required")
    if args.command in ("once", "run") and args.inbox is None:
        parser.error("--inbox required")
    if args.command == "run" and args.manifest is None:
        parser.error("run requires --manifest for explicit pause and revocation")
    if not 1 <= args.min_free_mib <= 1048576:
        parser.error("min-free-mib out of range")
    if not 1 <= args.interval <= 3600:
        parser.error("interval must be 1..3600 seconds")
    try:
        if args.command == "restore":
            print(canon(maintenance.restore(args.backup_file, args.restore_target)))
            return 0
        path = args.state_dir / "state.sqlite3"
        if args.command in ("status", "backup"):
            return inspect_state(args, path)
        with closing(connect(path)) as db:
            return run_observer(db, args)
    except (OSError, ValueError, sqlite3.Error) as exc:
        # Keep file paths, snapshots and manifest contents out of service logs.
        print(
            canon(
                {
                    "state": "HOLD",
                    "reason": type(exc).__name__,
                    "execution_allowed": False,
                    "acceptance_granted": False,
                }
            ),
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
