import json
import pathlib
import sqlite3
import tempfile
import unittest
from contextlib import closing

from twin_owner import __main__ as o


class Maintenance(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.db = o.connect(self.root / "live.sqlite")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_backup_restore(self):
        o.cycle(self.db, b'{"revision":"r1","previous_digest":null,"cases":[]}')
        b = self.root / "backup.sqlite"
        o.maintenance.backup(self.db, b)
        target = self.root / "restored.sqlite"
        o.maintenance.restore(b, target)
        with closing(o.connect(target)) as db:
            self.assertEqual(o.status(db)["event_count"], 1)
            self.assertEqual(o.checkpoint(db)["revision"], "r1")

    def test_no_overwrite(self):
        b = self.root / "backup.sqlite"
        o.maintenance.backup(self.db, b)
        with self.assertRaises(FileExistsError):
            o.maintenance.backup(self.db, b)
        with self.assertRaises(FileExistsError):
            o.maintenance.restore(b, self.root / "live.sqlite")

    def test_bad_digest(self):
        b = self.root / "backup.sqlite"
        o.maintenance.backup(self.db, b)
        b.write_bytes(b"tamper")
        with self.assertRaises(ValueError):
            o.maintenance.restore(b, self.root / "new.sqlite")

    def test_heartbeat(self):
        p = self.root / "heartbeat.json"
        o.maintenance.atomic_json(p, {"state": "WAITING"})
        self.assertEqual(json.loads(p.read_text())["state"], "WAITING")

    def test_schema(self):
        self.assertEqual(self.db.execute("PRAGMA user_version").fetchone()[0], 1)

    def test_unknown_schema(self):
        f = self.root / "future.sqlite"
        with closing(sqlite3.connect(f)) as c:
            c.execute("PRAGMA user_version=99")
        with self.assertRaises(ValueError):
            o.connect(f)

    def test_no_temporary_sidecars(self):
        source = self.root / "backup.sqlite"
        o.cycle(self.db, b'{"revision":"r1","previous_digest":null,"cases":[]}')
        o.maintenance.backup(self.db, source)
        o.maintenance.restore(source, self.root / "copy.sqlite")
        self.assertFalse(list(self.root.glob(".odt-*")))
        self.assertFalse(list(self.root.glob("backup.sqlite-*")))
        self.assertFalse(list(self.root.glob("copy.sqlite-*")))

    def test_restore_legacy_manifest(self):
        source = self.root / "old.sqlite"
        o.cycle(self.db, b'{"revision":"r1","previous_digest":null,"cases":[]}')
        with closing(sqlite3.connect(source)) as copy:
            self.db.backup(copy)
        manifest = {
            "event_count": 1,
            "schema_version": 1,
            "sha256": o.maintenance.sha(source),
        }
        source.with_suffix(".sqlite.json").write_text(json.dumps(manifest))
        target = self.root / "old-restored.sqlite"
        o.maintenance.restore(source, target)
        with closing(o.connect(target)) as db:
            self.assertEqual(
                o.cycle(db, b'{"revision":"r1","previous_digest":null,"cases":[]}')[
                    "reason"
                ],
                "UNCHANGED",
            )
            self.assertEqual(o.status(db)["event_count"], 1)
        self.assertFalse(list(self.root.glob("old.sqlite-*")))

    def test_bad_manifest_or_checkpoint_never_publishes_restore(self):
        source = self.root / "backup.sqlite"
        destination = self.root / "restored.sqlite"
        o.cycle(self.db, b'{"revision":"r1","previous_digest":null,"cases":[]}')
        o.maintenance.backup(self.db, source)
        path = source.with_suffix(".sqlite.json")
        record = json.loads(path.read_text())
        for change in (
            {"event_count": True},
            {"event_count": 2},
            {"checkpoint": None},
            {"schema_version": 2},
            {"sha256": "bad"},
        ):
            path.write_text(json.dumps(record | change))
            with self.assertRaises(ValueError):
                o.maintenance.restore(source, destination)
            self.assertFalse(destination.exists())
            self.assertFalse(list(self.root.glob(".odt-*")))

    def test_sidecar_and_manifest_collision(self):
        source = self.root / "backup.sqlite"
        destination = self.root / "restored.sqlite"
        o.maintenance.backup(self.db, source)
        for suffix in ("-wal", "-shm", "-journal"):
            sidecar = pathlib.Path(str(destination) + suffix)
            sidecar.write_bytes(b"existing")
            with self.assertRaises(FileExistsError):
                o.maintenance.restore(source, destination)
            self.assertEqual(sidecar.read_bytes(), b"existing")
            self.assertFalse(destination.exists())
            sidecar.unlink()
        orphan = destination.with_suffix(".sqlite.json")
        orphan.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            o.maintenance.backup(self.db, destination)
        self.assertEqual(orphan.read_bytes(), b"existing")
        self.assertFalse(destination.exists())

    def test_cli_no_inbox_required_for_backup(self):
        import contextlib
        import io

        directory = self.root / "test"
        directory.mkdir()
        source = self.root / "backup.sqlite"
        with closing(o.connect(directory / "state.sqlite3")) as db:
            o.cycle(db, b'{"revision":"r1","previous_digest":null,"cases":[]}')
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(
                o.main(
                    [
                        "backup",
                        "--state-dir",
                        str(directory),
                        "--backup-file",
                        str(source),
                    ]
                ),
                0,
            )
        self.assertEqual(json.loads(out.getvalue())["events"], 1)
        self.assertEqual(
            o.maintenance.restore(source, self.root / "restored.sqlite")["events"], 1
        )


if __name__ == "__main__":
    unittest.main()
