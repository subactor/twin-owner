import contextlib
import io
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from twin_owner import __main__ as o

ROOT = pathlib.Path(__file__).resolve().parents[1]
GOOD = {
    "id": "example",
    "kind": "routine",
    "criteria": "owner_defined",
    "scope": "confirmed",
    "approval": "current",
    "evidence": "verified",
    "version": "aligned",
    "duplicate": False,
    "compatibility": "exact",
}


def snap(rev="v1", base=None, cases=None):
    return o.canon(
        {
            "revision": rev,
            "previous_digest": base,
            "cases": [GOOD] if cases is None else cases,
        }
    ).encode()


class TestContinuous(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.db = o.connect(self.root / "state.sqlite3")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_restart_dedupe(self):
        first = snap()
        self.assertEqual(o.cycle(self.db, first)["state"], "OBSERVED")
        self.db.close()
        self.db = o.connect(self.root / "state.sqlite3")
        self.assertEqual(o.cycle(self.db, first)["reason"], "UNCHANGED")
        self.assertEqual(o.status(self.db)["event_count"], 1)
        self.assertEqual(
            o.cycle(self.db, snap("v2", o.hashbytes(first)))["state"], "OBSERVED"
        )

    def test_wrong_base_does_not_replace_checkpoint(self):
        first = snap()
        o.cycle(self.db, first)
        self.assertEqual(
            o.cycle(self.db, snap("v2", "wrong"))["reason"], "BASE_MISMATCH"
        )
        self.assertEqual(o.checkpoint(self.db)["revision"], "v1")

    def test_revision_collision(self):
        first = snap()
        o.cycle(self.db, first)
        self.assertEqual(
            o.cycle(self.db, snap("v1", o.hashbytes(first), []))["reason"],
            "REVISION_CONFLICT",
        )

    def test_historical_revision_reuse(self):
        first = snap()
        o.cycle(self.db, first)
        second = snap("v2", o.hashbytes(first))
        o.cycle(self.db, second)
        self.assertEqual(
            o.cycle(self.db, snap("v1", o.hashbytes(second), []))["reason"],
            "REVISION_REUSE",
        )
        self.assertEqual(o.checkpoint(self.db)["revision"], "v2")

    def test_invalids(self):
        for raw in [
            b"{}",
            b'{"revision":"a","revision":"b"}',
            snap(cases=[GOOD, GOOD]),
            b"[",
        ]:
            self.assertEqual(o.cycle(self.db, raw)["state"], "HOLD")
        self.assertIsNone(o.checkpoint(self.db))

    def test_no_snapshot(self):
        self.assertEqual(o.cycle(self.db, None)["state"], "WAITING")

    def test_classification_requires_the_closed_case_shape(self):
        no_id = {k: v for k, v in GOOD.items() if k != "id"}
        self.assertEqual(o.classify(no_id), "RECOMMEND_REVIEW")
        self.assertEqual(o.classify(GOOD | {"kind": "unknown"}), "REVIEW_REQUIRED")
        for change in (
            {"id": ""},
            {"id": 7},
            {"additional_note": False},
            {"kind": "material", "duplicate": 0},
            {"kind": "unknown", "criteria": None},
        ):
            with self.subTest(change=change):
                self.assertEqual(o.classify(GOOD | change), "HOLD")

    def test_snapshot_holds_only_the_malformed_case(self):
        malformed = GOOD | {"id": "second", "additional_note": False}
        raw = snap(cases=[GOOD, malformed])
        self.assertEqual(o.cycle(self.db, raw)["state"], "OBSERVED")
        self.assertEqual(o.cycle(self.db, raw)["state"], "WAITING")
        status = o.status(self.db)
        self.assertEqual(status["event_count"], 1)
        rows = status["last_event"]["result"]
        self.assertEqual([r["advice"] for r in rows], ["RECOMMEND_REVIEW", "HOLD"])
        for row in rows:
            self.assertIs(row["acceptance_granted"], False)
            self.assertIs(row["execution_allowed"], False)

    def test_advisory_only(self):
        o.cycle(
            self.db, snap(cases=[GOOD, GOOD | {"id": "bad", "approval": "expired"}])
        )
        rows = o.status(self.db)["last_event"]["result"]
        self.assertEqual([r["advice"] for r in rows], ["RECOMMEND_REVIEW", "HOLD"])
        self.assertTrue(
            all(
                not r["execution_allowed"] and not r["acceptance_granted"] for r in rows
            )
        )

    def test_symlink(self):
        target = self.root / "real"
        target.write_bytes(snap())
        link = self.root / "link"
        link.symlink_to(target)
        with self.assertRaises(OSError):
            o.readsnapshot(link)

    def test_cli_process_restart(self):
        inbox = self.root / "inbox"
        inbox.mkdir()
        p = inbox / "snapshot.json"
        p.write_bytes(snap())
        base = [sys.executable, "-B", "-m", "twin_owner"]
        args = [
            "--manifest",
            str(ROOT / "twin_owner/owner.wellmanifest.yaml"),
            "--state-dir",
            str(self.root / "cli"),
            "--inbox",
            str(inbox),
            "--interval",
            "1",
        ]
        for expected in ["OBSERVED", "WAITING"]:
            proc = subprocess.Popen(
                base + ["run"] + args, stdout=subprocess.PIPE, text=True
            )
            try:
                import select

                self.assertTrue(
                    select.select([proc.stdout], [], [], 10)[0],
                    "observer did not emit a state",
                )
                line = proc.stdout.readline()
                self.assertEqual(json.loads(line)["state"], expected)
            finally:
                proc.terminate()
                proc.wait(timeout=4)
                proc.stdout.close()
        status = json.loads(subprocess.check_output(base + ["status"] + args))
        self.assertEqual(status["event_count"], 1)

    def test_hold_corrected_in_same_process(self):
        first = snap()
        self.assertEqual(o.cycle(self.db, first)["state"], "OBSERVED")
        bad = snap("v2", "stale")
        self.assertEqual(o.cycle(self.db, bad)["state"], "HOLD")
        self.assertEqual(o.cycle(self.db, bad)["last_observation"], "HOLD")
        good = snap("v2", o.hashbytes(first))
        self.assertEqual(o.cycle(self.db, good)["state"], "OBSERVED")
        self.assertEqual(o.cycle(self.db, first)["checkpoint"]["revision"], "v2")
        self.assertEqual(o.status(self.db)["event_count"], 3)

    def test_bad_unicode_and_overflow_do_not_end_observation(self):
        for broken in (
            b'{"revision":"\\ud800","previous_digest":null,"cases":[]}',
            b'{"revision":"v2","previous_digest":null,"cases":[{"id":"\\udc00"}]}',
            snap().replace(b'"v1"', b"1e500"),
        ):
            self.assertEqual(o.cycle(self.db, broken)["reason"], "INVALID_SNAPSHOT")
        self.assertEqual(o.cycle(self.db, snap())["state"], "OBSERVED")

    def test_profile_pause_resume_and_heartbeat(self):
        profile = self.root / "owner.yaml"
        inbox = self.root / "input"
        inbox.mkdir()
        (inbox / "snapshot.json").write_bytes(snap())
        policy = json.loads((ROOT / "twin_owner/owner.wellmanifest.yaml").read_text())
        args = [
            "once",
            "--manifest",
            str(profile),
            "--state-dir",
            str(self.root),
            "--inbox",
            str(inbox),
        ]
        for body, reason in [
            (None, "INVALID_MANIFEST"),
            ({}, "INVALID_MANIFEST"),
            (policy | {"stopped": True}, "DISABLED"),
            (policy | {"revoked": True}, "DISABLED"),
            (policy | {"level": "L0"}, "DISABLED"),
            (policy, "VALID_SNAPSHOT"),
        ]:
            if body is not None:
                profile.write_text(json.dumps(body))
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(o.main(args), 0)
            self.assertEqual(json.loads(out.getvalue())["reason"], reason)
            heartbeat = json.loads((self.root / "heartbeat.json").read_text())
            self.assertEqual(heartbeat["reason"], reason)
            self.assertFalse(heartbeat["execution_allowed"])
            self.assertEqual(
                o.status(self.db)["event_count"], int(reason == "VALID_SNAPSHOT")
            )

    def test_heartbeat_status_and_exit_code(self):
        path = self.root / "heartbeat.json"
        args = ["status", "--state-dir", str(self.root), "--max-heartbeat-age", "90"]
        for value, reason in [
            (None, "MISSING"),
            ("invalid", "INVALID"),
            ('{"at_unix":true}', "INVALID"),
            ('{"at_unix":1001}', "CLOCK_SKEW"),
            ('{"at_unix":909}', "STALE"),
            ('{"at_unix":910}', "FRESH"),
        ]:
            if value is not None:
                path.write_text(value)
            with (
                mock.patch.object(o.maintenance.time, "time", return_value=1000),
                contextlib.redirect_stdout(io.StringIO()) as out,
            ):
                self.assertEqual(o.main(args), 0 if reason == "FRESH" else 3)
            self.assertEqual(json.loads(out.getvalue())["heartbeat"]["state"], reason)
            self.assertEqual(path.read_text() if path.exists() else None, value)

    def test_no_implicit_service_paths(self):
        args = [
            "--state-dir",
            str(self.root / "new"),
            "--inbox",
            str(self.root / "no-inbox"),
        ]
        for command in (
            ["once"],
            ["run", *args],
            ["backup", "--backup-file", str(self.root / "no-db")],
        ):
            with (
                self.assertRaises(SystemExit) as caught,
                contextlib.redirect_stderr(io.StringIO()),
            ):
                o.main(command)
            self.assertEqual(caught.exception.code, 2)
        for command in (
            ["status", *args],
            ["backup", *args, "--backup-file", str(self.root / "no-db")],
        ):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(o.main(command), 1)
        self.assertFalse((self.root / "new").exists())
        self.assertFalse((self.root / "no-inbox").exists())

    def test_unavailable_source_still_beats(self):
        inbox = self.root / "inbox"
        inbox.mkdir()
        (inbox / "snapshot.json").mkdir()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(
                o.main(["once", "--state-dir", str(self.root), "--inbox", str(inbox)]),
                0,
            )
        heartbeat = json.loads((self.root / "heartbeat.json").read_text())
        self.assertEqual(heartbeat["reason"], "SOURCE_UNAVAILABLE")
        self.assertFalse(heartbeat["execution_allowed"])

    def test_repeated_delivery_from_independent_connections(self):
        import concurrent.futures

        def submit(_):
            with contextlib.closing(o.connect(self.root / "state.sqlite3")) as db:
                return o.cycle(db, snap())["state"]

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            result = list(pool.map(submit, range(8)))
        self.assertEqual(result.count("OBSERVED"), 1)
        self.assertEqual(result.count("WAITING"), 7)
        self.assertEqual(o.status(self.db)["event_count"], 1)


if __name__ == "__main__":
    unittest.main()
