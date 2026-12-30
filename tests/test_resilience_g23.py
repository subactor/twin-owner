"""Pure-stdlib G23 resilience regression tests for Owner Digital Twin.

All tests operate strictly on isolated temporary directories and never touch
live service paths or grant execution/acceptance authority.
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from twin_owner import __main__ as o

ROOT = pathlib.Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "twin_owner" / "owner.wellmanifest.yaml"
GOOD_CASE = {
    "id": "g23-case-1",
    "kind": "routine",
    "criteria": "owner_defined",
    "scope": "confirmed",
    "approval": "current",
    "evidence": "verified",
    "version": "aligned",
    "duplicate": False,
    "compatibility": "exact",
}


def _make_snapshot(revision: str, previous_digest: str | None) -> bytes:
    return o.canon(
        {
            "revision": revision,
            "previous_digest": previous_digest,
            "cases": [GOOD_CASE],
        }
    ).encode("utf-8")


def _write_atomic(path: pathlib.Path, raw: bytes) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(raw)
    tmp.replace(path)


def _run_cli(
    *args: str, timeout: float | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", "-m", "twin_owner", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
    )


def _close_proc(proc: subprocess.Popen[str]) -> None:
    if proc.poll() is None:
        proc.kill()
        proc.wait(timeout=5)
    for stream in (proc.stdout, proc.stderr):
        if stream is not None and not stream.closed:
            stream.close()


def _wait_for_event_count(
    state_dir: pathlib.Path,
    expected: int,
    proc: subprocess.Popen[str],
    timeout: float = 15.0,
    *,
    replay_after: int | None = None,
) -> dict:
    """An event can commit before the corresponding heartbeat is published."""
    replay_seen = False
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            stderr = proc.stderr.read() if proc.stderr is not None else ""
            raise AssertionError(
                f"twin_owner exited early rc={proc.returncode} stderr={stderr}"
            )
        raw = o.readsnapshot(state_dir / "heartbeat.json")
        beat = json.loads(raw) if raw is not None else None
        if beat is None or (
            replay_after is not None
            and (
                beat["at_unix"] <= replay_after
                or beat["state"] != "WAITING"
                or beat["reason"] != "UNCHANGED"
            )
        ):
            time.sleep(min(0.1, max(0.0, deadline - time.monotonic())))
            continue

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        status_proc = _run_cli(
            "status",
            "--state-dir",
            str(state_dir),
            "--max-heartbeat-age",
            "90",
            timeout=remaining,
        )
        if status_proc.returncode == 0:
            payload = json.loads(status_proc.stdout)
            if (
                payload["event_count"] == expected
                and payload["heartbeat"]["state"] == "FRESH"
                and payload["checkpoint"] is not None
                and payload["checkpoint"] == beat["checkpoint"]
                and beat["execution_allowed"] is False
                and time.monotonic() < deadline
            ):
                if replay_after is None or replay_seen:
                    return payload
                # Only the new process can publish another heartbeat in this lab.
                replay_after = beat["at_unix"]
                replay_seen = True
        time.sleep(min(0.1, max(0.0, deadline - time.monotonic())))
    raise AssertionError(
        f"timeout waiting for event_count={expected} and matching heartbeat"
    )


class TwinOwnerResilienceG23Tests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="twin-owner-g23-")
        self.root = pathlib.Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_wait_rejects_missing_or_previous_heartbeat(self) -> None:
        proc = Mock()
        proc.poll.return_value = None
        cp = {"revision": "r1", "digest": "a" * 64}
        payload = {"event_count": 1, "checkpoint": cp, "heartbeat": {"state": "FRESH"}}
        response = subprocess.CompletedProcess([], 0, json.dumps(payload))
        old = {"checkpoint": cp | {"digest": "b" * 64}, "execution_allowed": False}
        new = old | {"checkpoint": cp}
        with (
            patch.object(sys.modules[__name__], "_run_cli", return_value=response),
            patch.object(
                o, "readsnapshot", side_effect=[None, o.canon(old), o.canon(new)]
            ) as read,
            patch.object(time, "sleep"),
        ):
            self.assertEqual(_wait_for_event_count(self.root, 1, proc), payload)
            self.assertEqual(read.call_count, 3)
        with self.assertRaisesRegex(AssertionError, "matching heartbeat"):
            _wait_for_event_count(self.root, 1, proc, timeout=0.01)
        proc.poll.return_value = proc.returncode = 1
        proc.stderr = None
        with self.assertRaisesRegex(AssertionError, "exited early"):
            _wait_for_event_count(self.root, 1, proc)

    def test_restart_requires_two_new_unchanged_heartbeats(self) -> None:
        proc = Mock()
        proc.poll.return_value = None
        cp = {"revision": "r2", "digest": "c" * 64}
        payload = {"event_count": 2, "checkpoint": cp, "heartbeat": {"state": "FRESH"}}
        response = subprocess.CompletedProcess([], 0, json.dumps(payload))
        beat = {
            "state": "WAITING",
            "reason": "UNCHANGED",
            "checkpoint": cp,
            "execution_allowed": False,
        }
        samples = [beat | {"at_unix": t} for t in (10, 11, 12, 12, 13)]
        samples[1]["reason"] = "NO_SNAPSHOT"
        with (
            patch.object(sys.modules[__name__], "_run_cli", return_value=response),
            patch.object(o, "readsnapshot", side_effect=map(o.canon, samples)) as read,
            patch.object(time, "sleep"),
        ):
            self.assertEqual(
                _wait_for_event_count(self.root, 2, proc, replay_after=10), payload
            )
            self.assertEqual(read.call_count, len(samples))

    def test_sigkill_restart_dedupe_sigterm_and_backup_restore(self) -> None:
        state_dir = self.root / "state"
        inbox_dir = self.root / "inbox"
        backup_file = self.root / "backup" / "state.sqlite3"
        restored_dir = self.root / "restored"
        restore_target = restored_dir / "state.sqlite3"
        inbox_dir.mkdir(parents=True)
        restored_dir.mkdir(parents=True)

        r1 = _make_snapshot("r1", None)
        r1_digest = o.hashbytes(r1)
        _write_atomic(inbox_dir / "snapshot.json", r1)

        proc1 = subprocess.Popen(
            [
                sys.executable,
                "-B",
                "-m",
                "twin_owner",
                "run",
                "--state-dir",
                str(state_dir),
                "--inbox",
                str(inbox_dir),
                "--interval",
                "1",
                "--manifest",
                str(MANIFEST),
            ],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            st1 = _wait_for_event_count(state_dir, 1, proc1)
            self.assertEqual(st1["checkpoint"], {"revision": "r1", "digest": r1_digest})

            r2 = _make_snapshot("r2", r1_digest)
            r2_digest = o.hashbytes(r2)
            _write_atomic(inbox_dir / "snapshot.json", r2)
            st2 = _wait_for_event_count(state_dir, 2, proc1)
            self.assertEqual(st2["checkpoint"], {"revision": "r2", "digest": r2_digest})

            os.kill(proc1.pid, signal.SIGKILL)
            kill_rc = proc1.wait(timeout=5)
            self.assertEqual(kill_rc, -signal.SIGKILL)
        finally:
            _close_proc(proc1)

        last_beat = json.loads((state_dir / "heartbeat.json").read_bytes())["at_unix"]
        proc2 = subprocess.Popen(
            [
                sys.executable,
                "-B",
                "-m",
                "twin_owner",
                "run",
                "--state-dir",
                str(state_dir),
                "--inbox",
                str(inbox_dir),
                "--interval",
                "1",
                "--manifest",
                str(MANIFEST),
            ],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            st2_after = _wait_for_event_count(
                state_dir, 2, proc2, replay_after=last_beat
            )
            self.assertEqual(st2_after["checkpoint"], st2["checkpoint"])

            r3 = _make_snapshot("r3", r2_digest)
            _write_atomic(inbox_dir / "snapshot.json", r3)
            st3 = _wait_for_event_count(state_dir, 3, proc2)
            self.assertEqual(
                st3["checkpoint"], {"revision": "r3", "digest": o.hashbytes(r3)}
            )

            proc2.send_signal(signal.SIGTERM)
            term_rc = proc2.wait(timeout=5)
            self.assertEqual(term_rc, 0)
        finally:
            _close_proc(proc2)

        backup_proc = _run_cli(
            "backup", "--state-dir", str(state_dir), "--backup-file", str(backup_file)
        )
        self.assertEqual(backup_proc.returncode, 0, backup_proc.stderr)
        self.assertEqual(json.loads(backup_proc.stdout)["events"], 3)

        restore_proc = _run_cli(
            "restore",
            "--backup-file",
            str(backup_file),
            "--restore-target",
            str(restore_target),
        )
        self.assertEqual(restore_proc.returncode, 0, restore_proc.stderr)
        self.assertEqual(json.loads(restore_proc.stdout)["events"], 3)

        restored_status = _run_cli("status", "--state-dir", str(restored_dir))
        self.assertEqual(restored_status.returncode, 0, restored_status.stderr)
        restored_payload = json.loads(restored_status.stdout)
        self.assertEqual(restored_payload["event_count"], 3)
        self.assertEqual(restored_payload["checkpoint"]["revision"], "r3")

        replay_proc = _run_cli(
            "once", "--state-dir", str(restored_dir), "--inbox", str(inbox_dir)
        )
        self.assertEqual(replay_proc.returncode, 0, replay_proc.stderr)
        replay_payload = json.loads(replay_proc.stdout)
        self.assertEqual(replay_payload["reason"], "UNCHANGED")
        self.assertFalse(replay_payload["acceptance_granted"])
        self.assertFalse(replay_payload["execution_allowed"])

        after_replay = json.loads(
            _run_cli("status", "--state-dir", str(restored_dir)).stdout
        )
        self.assertEqual(after_replay["event_count"], 3)

    def test_future_schema_version_refused_fail_closed(self) -> None:
        state_dir = self.root / "live"
        inbox_dir = self.root / "inbox"
        v2_dir = self.root / "schema-v2"
        inbox_dir.mkdir(parents=True)
        v2_dir.mkdir(parents=True)

        _write_atomic(inbox_dir / "snapshot.json", _make_snapshot("r1", None))
        once_ok = _run_cli(
            "once", "--state-dir", str(state_dir), "--inbox", str(inbox_dir)
        )
        self.assertEqual(once_ok.returncode, 0, once_ok.stderr)

        v2_db = v2_dir / "state.sqlite3"
        shutil.copy2(state_dir / "state.sqlite3", v2_db)
        conn = sqlite3.connect(v2_db)
        try:
            conn.execute("PRAGMA user_version = 2")
            conn.commit()
        finally:
            conn.close()

        sha_before = hashlib.sha256(v2_db.read_bytes()).hexdigest()
        v2_status = _run_cli("status", "--state-dir", str(v2_dir))
        self.assertEqual(v2_status.returncode, 1)
        status_err = json.loads(v2_status.stderr)
        self.assertEqual(status_err["state"], "HOLD")
        self.assertEqual(status_err["reason"], "ValueError")
        self.assertFalse(status_err["acceptance_granted"])
        self.assertFalse(status_err["execution_allowed"])
        self.assertEqual(hashlib.sha256(v2_db.read_bytes()).hexdigest(), sha_before)

        v2_once = _run_cli(
            "once", "--state-dir", str(v2_dir), "--inbox", str(inbox_dir)
        )
        self.assertEqual(v2_once.returncode, 1)
        once_err = json.loads(v2_once.stderr)
        self.assertEqual(once_err["state"], "HOLD")
        self.assertEqual(once_err["reason"], "ValueError")
        self.assertFalse(once_err["acceptance_granted"])
        self.assertFalse(once_err["execution_allowed"])


if __name__ == "__main__":
    unittest.main()
