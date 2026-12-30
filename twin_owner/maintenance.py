"""Health probes and schema-1 SQLite backups for the offline observer."""

import hashlib
import json
import os
import pathlib
import shutil
import sqlite3
import tempfile
import time
from contextlib import closing, contextmanager

SCHEMA_VERSION = 1


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sync_directory(path):
    fd = os.open(path, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@contextmanager
def _staged_file(target, prefix):
    """Keep the private staging file on the same filesystem as its new name."""
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(prefix=prefix, dir=target.parent)
    os.close(fd)
    tmp = pathlib.Path(name)
    try:
        yield tmp
    finally:
        tmp.unlink(missing_ok=True)


def atomic_json(path, obj, *, replace=True):
    with _staged_file(path, ".health-") as tmp:
        with tmp.open("w", encoding="utf-8") as stream:
            json.dump(obj, stream, sort_keys=True, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        if replace:
            os.replace(tmp, path)
        else:
            os.link(tmp, path)
        _sync_directory(path.parent)


def health(path):
    free = shutil.disk_usage(path).free
    try:
        mem = next(
            int(line.split()[1]) * 1024
            for line in pathlib.Path("/proc/meminfo").read_text().splitlines()
            if line.startswith("MemAvailable:")
        )
    except (OSError, ValueError, StopIteration, IndexError):
        mem = None
    return {"disk_free_bytes": free, "memory_available_bytes": mem}


def heartbeat_status(path, threshold):
    """A read-only check for an external supervisor, including a missing first beat."""
    try:
        heartbeat = json.loads(path.read_text(encoding="utf-8"))
        stamp = heartbeat["at_unix"]
        if type(stamp) is not int or stamp < 0:
            raise ValueError("invalid heartbeat time")
        age = int(time.time()) - stamp
        state = "CLOCK_SKEW" if age < 0 else "STALE" if age > threshold else "FRESH"
        return {"state": state, "age_seconds": age, "max_age_seconds": threshold}
    except FileNotFoundError:
        state = "MISSING"
    except (KeyError, ValueError, TypeError, OSError, RecursionError):
        state = "INVALID"
    return {"state": state, "age_seconds": None, "max_age_seconds": threshold}


def verify_checkpoint(db):
    last = db.execute(
        "SELECT revision,digest FROM events WHERE status='OBSERVED' ORDER BY seq DESC LIMIT 1"
    ).fetchone()
    cp = db.execute("SELECT revision,digest FROM checkpoint WHERE id=1").fetchone()
    if cp != last:
        raise ValueError("inconsistent checkpoint")
    return dict(zip(("revision", "digest"), cp)) if cp else None


def _verify_database(db):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version != SCHEMA_VERSION:
        raise ValueError("unsupported schema version")
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("database integrity check failed")
    checkpoint = verify_checkpoint(db)
    return {
        "schema_version": version,
        "event_count": db.execute("SELECT COUNT(*) FROM events").fetchone()[0],
        "checkpoint": checkpoint,
    }


def _new_destination(target):
    # Old SQLite journals must never be attached to a restored file.
    for suffix in ("", "-wal", "-shm", "-journal"):
        if os.path.lexists(str(target) + suffix):
            raise FileExistsError("destination or SQLite sidecar already exists")


def backup(db, target, *, progress=None):
    target = pathlib.Path(target)
    manifest = target.with_suffix(target.suffix + ".json")
    _new_destination(target)
    if os.path.lexists(manifest):
        raise FileExistsError("backup manifest already exists")
    with _staged_file(target, ".odt-backup-") as tmp:
        # A Connection context manager commits a transaction but does not close it.
        with closing(sqlite3.connect(tmp)) as out:
            db.backup(out, pages=16, progress=progress)
            # Publish one standalone file even when the live database is in WAL mode.
            if out.execute("PRAGMA journal_mode=DELETE").fetchone()[0] != "delete":
                raise ValueError("cannot make a standalone backup")
            details = _verify_database(out)
        with tmp.open("rb") as stream:
            os.fsync(stream.fileno())
        digest = sha(tmp)
        _new_destination(target)
        os.link(tmp, target)
        # A failed manifest write leaves an explicitly unverified backup. No
        # previous file can be replaced, including in a concurrent backup.
        atomic_json(
            manifest,
            {**details, "sha256": digest, "created_at": int(time.time())},
            replace=False,
        )
    return {"backup": str(target), "sha256": digest, "events": details["event_count"]}


def restore(source, destination):
    source = pathlib.Path(source)
    destination = pathlib.Path(destination)
    _new_destination(destination)
    manifest = source.with_suffix(source.suffix + ".json")
    if (
        source.is_symlink()
        or manifest.is_symlink()
        or not source.is_file()
        or not manifest.is_file()
    ):
        raise ValueError("expected a regular backup and manifest")
    record = json.loads(manifest.read_text(encoding="utf-8"))
    if (
        not isinstance(record, dict)
        or type(record.get("schema_version")) is not int
        or type(record.get("event_count")) is not int
        or record["schema_version"] != SCHEMA_VERSION
    ):
        raise ValueError("invalid backup manifest")
    with _staged_file(destination, ".odt-restore-") as tmp:
        with source.open("rb") as original, tmp.open("wb") as stream:
            shutil.copyfileobj(original, stream)
            stream.flush()
            os.fsync(stream.fileno())
        digest = sha(tmp)
        if digest != record.get("sha256"):
            raise ValueError("backup digest mismatch")
        # Validate exactly the bytes to be installed. The staged file is private,
        # has no live writer, and legacy WAL backups need no companion files.
        uri = tmp.absolute().as_uri() + "?mode=ro&immutable=1"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            details = _verify_database(db)
        for key, value in details.items():
            if key == "checkpoint" and key not in record:
                # Earlier schema-1 manifests did not always include this field.
                continue
            if record.get(key) != value:
                raise ValueError("backup manifest does not match the database")
        _new_destination(destination)
        os.link(tmp, destination)
        _sync_directory(destination.parent)
    return {
        "restored": str(destination),
        "events": details["event_count"],
        "sha256": digest,
    }
