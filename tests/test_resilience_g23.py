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


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", "-m", "twin_owner", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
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
) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            stderr = proc.stderr.read() if proc.stderr is not None else ""
            raise AssertionError(
                f"twin_owner exited early rc={proc.returncode} stderr={stderr}"
            )
        status_proc = _run_cli("status", "--state-dir", str(state_dir))
        if status_proc.returncode == 0:
            payload = json.loads(status_proc.stdout)
            if payload.get("event_count") == expected:
                return payload
        time.sleep(0.1)
    raise AssertionError(f"timeout waiting for event_count={expected}")


class TwinOwnerResilienceG23Tests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="twin-owner-g23-")
        self.root = pathlib.Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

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
            self.assertEqual(st1["checkpoint"]["revision"], "r1")
            self.assertTrue((state_dir / "heartbeat.json").is_file())

            r2 = _make_snapshot("r2", r1_digest)
            r2_digest = o.hashbytes(r2)
            _write_atomic(inbox_dir / "snapshot.json", r2)
            st2 = _wait_for_event_count(state_dir, 2, proc1)
            self.assertEqual(st2["checkpoint"]["revision"], "r2")

            os.kill(proc1.pid, signal.SIGKILL)
            kill_rc = proc1.wait(timeout=5)
            self.assertEqual(kill_rc, -signal.SIGKILL)
        finally:
            _close_proc(proc1)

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
            # Let at least two observer cycles run with r2 still in inbox.
            time.sleep(2.2)
            st2_after_raw = _run_cli("status", "--state-dir", str(state_dir))
            self.assertEqual(st2_after_raw.returncode, 0, st2_after_raw.stderr)
            st2_after = json.loads(st2_after_raw.stdout)
            self.assertEqual(st2_after["event_count"], 2)
            self.assertEqual(st2_after["checkpoint"]["revision"], "r2")

            r3 = _make_snapshot("r3", r2_digest)
            _write_atomic(inbox_dir / "snapshot.json", r3)
            st3 = _wait_for_event_count(state_dir, 3, proc2)
            self.assertEqual(st3["checkpoint"]["revision"], "r3")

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
        once_ok = _run_cli("once", "--state-dir", str(state_dir), "--inbox", str(inbox_dir))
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

        v2_once = _run_cli("once", "--state-dir", str(v2_dir), "--inbox", str(inbox_dir))
        self.assertEqual(v2_once.returncode, 1)
        once_err = json.loads(v2_once.stderr)
        self.assertEqual(once_err["state"], "HOLD")
        self.assertEqual(once_err["reason"], "ValueError")
        self.assertFalse(once_err["acceptance_granted"])
        self.assertFalse(once_err["execution_allowed"])


if __name__ == "__main__":
    unittest.main()
