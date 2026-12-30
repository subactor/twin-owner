import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import zipapp
import zipfile
from pathlib import Path

from twin_owner import __version__, maintenance

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "twin_owner"


class OwnerCli(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.m = json.loads((PACKAGE / "owner.wellmanifest.yaml").read_text())
        self.x = json.loads((PACKAGE / "owner-demo.json").read_text())

    def call(self, cmd="advise", bad=False):
        profile, scene = self.root / "owner.yaml", self.root / "case.json"
        profile.write_text(json.dumps(self.m))
        scene.write_text(json.dumps(self.x))
        p = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "twin_owner",
                cmd,
                "--state-dir",
                self.root / "state",
                "--inbox",
                self.root / "input",
                "--manifest",
                profile,
                "--scenario",
                scene,
            ],
            check=False,
            capture_output=True,
            timeout=15,
        )
        self.assertEqual(p.returncode, 2 if bad else 0, p.stderr)
        out = json.loads(p.stdout)
        if cmd == "advise":
            self.assertIs(out["execution_allowed"], False)
            self.assertIs(out["dispatch"], False)
            self.assertFalse((self.root / "state").exists())
            if bad:
                self.assertEqual(out["advice"], "HOLD")
        return out

    def test_pyz_matches_source(self):
        stage = self.root / "src"
        shutil.copytree(
            PACKAGE, stage / "twin_owner", ignore=shutil.ignore_patterns("__pycache__")
        )
        target = self.root / "owner-twin.pyz"
        zipapp.create_archive(stage, target, main="twin_owner.__main__:main")
        with zipfile.ZipFile(target) as z:
            for src in PACKAGE.glob("*.py"):
                self.assertEqual(z.read("twin_owner/" + src.name), src.read_bytes())
        cmd = [sys.executable, "-I", target]
        actual = json.loads(
            subprocess.check_output([*cmd, "advise"], cwd=self.root, timeout=10)
        )
        self.assertEqual(actual, self.call())
        self.assertEqual(
            subprocess.check_output(
                [*cmd, "--version"], cwd=self.root, text=True, timeout=10
            ).strip(),
            f"twin-owner {__version__}",
        )
        self.assertEqual((ROOT / "VERSION").read_text().strip(), __version__)

    def test_demo_score(self):
        r = self.call()
        self.assertEqual(r["comparison"]["utility"], {"owner": 65, "twin": 75})
        self.assertAlmostEqual(r["comparison"]["ODT_score"], 75 / 65)
        self.assertTrue(r["draft"]["requires_human_review"])
        self.assertFalse(r["automatic_promotion"])

    def test_l1(self):
        self.m["level"] = "L1"
        self.assertIsNone(self.call()["draft"])

    def test_stop(self):
        for key in ["revoked", "stopped"]:
            self.m[key] = True
            self.assertEqual(self.call()["reason"], "DISABLED")
            self.m[key] = False
        self.m["level"] = "L0"
        self.assertEqual(self.call()["reason"], "DISABLED")

    def test_observer_stop(self):
        self.m["stopped"] = True
        self.assertEqual(self.call("once")["reason"], "DISABLED")
        self.m["authority"] = "OWNER"
        self.assertEqual(self.call("once")["reason"], "INVALID_MANIFEST")

    def test_authority(self):
        self.m["authority"] = "OWNER"
        self.call(bad=True)

    def test_scope(self):
        for k in ("uri", "goal", "knowledge"):
            saved = self.x[k]
            self.x[k] = "other"
            self.assertEqual(self.call()["advice"], "HOLD")
            self.x[k] = saved

    def test_budget(self):
        self.x["estimate"]["cost"] = 101
        self.assertEqual(self.call()["reason"], "OUTSIDE_LIMITS")

    def test_invalid_weights(self):
        self.m["weights"]["cost"] = 0
        self.call(bad=True)

    def test_invalid_number(self):
        self.x["estimate"]["cost"] = True
        self.call(bad=True)

    def test_no_escalation(self):
        self.x["case"]["approval"] = "expired"
        r = self.call()
        self.assertEqual(r["advice"], "HOLD")
        self.assertIsNone(r["draft"])

    def test_leakage(self):
        self.x["history"][0]["id"] = self.x["case"]["id"]
        self.call(bad=True)

    def test_abstain(self):
        self.x["history"][0]["confirmed"] = False
        r = self.call()
        self.assertEqual(r["prediction"], "ABSTAIN")
        self.assertIsNone(r["draft"])

    def test_reject_outcomes(self):
        row = self.x["pair"]["twin"]
        for k in ["accepted", "independent", "policy_ok", "id"]:
            value = row[k]
            row[k] = False
            self.assertIsNone(self.call()["comparison"]["ODT_score"])
            row[k] = value
        row["result"]["risk"] = 21
        self.assertIsNone(self.call()["comparison"]["ODT_score"])

    def test_learning_no_override(self):
        before = self.call()
        self.x["pair"]["twin"]["result"] = {
            "quality": 80,
            "minutes": 60,
            "cost": 100,
            "risk": 20,
        }
        after = self.call()
        self.assertEqual(after["learning"], "REVIEW_UNDERPERFORMANCE")
        self.assertEqual(after["advice"], before["advice"])
        self.assertFalse(after["automatic_promotion"])

    def test_invalid_checkpoint(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""CREATE TABLE checkpoint(id,revision,digest);
            CREATE TABLE events(seq,revision,digest,status);
            INSERT INTO events VALUES(1,'r1','a','OBSERVED');
            INSERT INTO checkpoint VALUES(1,'r1','b');""")
        with self.assertRaises(ValueError):
            maintenance.backup(db, self.root / "broken.sqlite")
        self.assertFalse((self.root / "broken.sqlite").exists())

    def test_explicit_missing_scenario_never_uses_example(self):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "twin_owner",
                "advise",
                "--scenario",
                self.root / "missing",
            ],
            check=False,
            capture_output=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 2)
        data = json.loads(result.stdout)
        self.assertEqual(data["advice"], "HOLD")
        self.assertFalse(data["dispatch"])
        self.assertFalse(data["acceptance_granted"])
