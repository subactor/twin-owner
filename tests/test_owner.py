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

from twin_owner import __version__, maintenance, owner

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

    def test_history_requires_a_valid_current_case(self):
        history, case = self.x["history"], self.x["case"]
        minimal = {k: case[k] for k in ("id", "kind")}
        self.assertEqual(owner.predict(history, minimal), owner.predict(history, case))
        self.assertEqual(owner.predict([], minimal)["prediction"], "ABSTAIN")
        for change in (
            {"id": 7},
            {"id": "other"},
            {"id": "C123456\n"},
            {"kind": "typo"},
            {"additional_note": False},
            {"duplicate": 0},
            {"evidence": False},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                owner.predict(history, case | change)
        for incomplete in ({}, {"id": case["id"]}, {"kind": "routine"}, None):
            with self.subTest(case=incomplete), self.assertRaises(ValueError):
                owner.predict(history, incomplete)
        with self.assertRaises(ValueError):
            owner.predict([history[0] | {"id": 7}], case)

    def test_synthetic_comparison_validates_the_case_identifier(self):
        pair = self.x["pair"]
        for invalid in ("", 7, None, False):
            rows = {k: row | {"id": invalid} for k, row in pair.items()}
            for sample in (rows, None):
                with (
                    self.subTest(invalid=invalid, pair=sample is not None),
                    self.assertRaises(ValueError),
                ):
                    owner.compare(sample, invalid, self.m)
        custom = {k: row | {"id": "external"} for k, row in pair.items()}
        self.assertEqual(
            owner.compare(custom, "external", self.m)["status"], "SYNTHETIC_PAIR"
        )
        self.assertEqual(
            owner.compare(pair, "external", self.m)["status"], "INELIGIBLE"
        )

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


class CohortEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.m = json.loads((PACKAGE / "owner.wellmanifest.yaml").read_text())

    def _pair(
        self,
        case_id,
        evidence_mode="independent_verified",
        owner_result=None,
        twin_result=None,
        owner_decision="RECOMMEND_REVIEW",
        twin_decision="RECOMMEND_REVIEW",
        owner_flags=(True, True, True),
        twin_flags=(True, True, True),
        owner_id=None,
        twin_id=None,
    ):
        if owner_result is None:
            owner_result = {
                "minutes": 40,
                "risk": 10,
                "cost": 50,
                "quality": 85,
                "rework": 1,
            }
        if twin_result is None:
            twin_result = {
                "minutes": 25,
                "risk": 5,
                "cost": 30,
                "quality": 90,
                "rework": 0,
            }
        return {
            "case_id": case_id,
            "evidence_mode": evidence_mode,
            "owner": {
                "id": owner_id if owner_id is not None else case_id,
                "accepted": owner_flags[0],
                "independent": owner_flags[1],
                "policy_ok": owner_flags[2],
                "decision": owner_decision,
                "result": owner_result,
            },
            "twin": {
                "id": twin_id if twin_id is not None else case_id,
                "accepted": twin_flags[0],
                "independent": twin_flags[1],
                "policy_ok": twin_flags[2],
                "decision": twin_decision,
                "result": twin_result,
            },
        }

    def test_disabled_profiles_stop_both_operations(self):
        demo = json.loads((PACKAGE / "owner-demo.json").read_text())
        rows = [self._pair("C000001", evidence_mode="synthetic")]
        for flag in ({"level": "L0"}, {"stopped": True}, {"revoked": True}):
            manifest = self.m | flag
            with (
                self.subTest(flag=flag, operation="evaluate"),
                self.assertRaises(ValueError),
            ):
                owner.evaluate_cohort(rows, manifest)
            with (
                self.subTest(flag=flag, operation="compare"),
                self.assertRaises(ValueError),
            ):
                owner.compare(demo["pair"], demo["case"]["id"], manifest)

        for level in ("L1", "L2"):
            manifest = self.m | {"level": level}
            self.assertEqual(
                owner.evaluate_cohort(rows, manifest)["status"], "SYNTHETIC_ONLY"
            )
            score = owner.compare(demo["pair"], demo["case"]["id"], manifest)
            self.assertEqual(score["status"], "SYNTHETIC_PAIR")
            self.assertIsNotNone(score["ODT_score"])

    def test_disabled_cohort_cli_never_reads_data(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch

        from twin_owner import __main__ as cli

        with tempfile.TemporaryDirectory() as work:
            profile = Path(work) / "manifest.json"
            data = Path(work) / "cohort.json"
            data.write_text("[]")
            for flag, reason in (
                ({"level": "L0"}, "DISABLED"),
                ({"stopped": True}, "DISABLED"),
                ({"revoked": True}, "DISABLED"),
                ({"stopped": 1}, "INVALID_INPUT"),
            ):
                with self.subTest(flag=flag):
                    profile.write_text(json.dumps(self.m | flag))
                    output = StringIO()
                    with (
                        patch.object(
                            cli, "readsnapshot", wraps=cli.readsnapshot
                        ) as read,
                        redirect_stdout(output),
                    ):
                        code = cli.main(
                            [
                                "evaluate-cohort",
                                "--manifest",
                                str(profile),
                                "--cohort",
                                str(data),
                            ]
                        )
                    read.assert_called_once_with(profile)
                    self.assertEqual(code, 2)
                    result = json.loads(output.getvalue())
                    self.assertEqual(result["status"], "HOLD")
                    self.assertEqual(result["reason"], reason)
                    self.assertEqual(result["production_gate"], "HOLD")
                    for key in (
                        "execution_allowed",
                        "grants_execution_authority",
                        "acceptance_granted",
                        "automatic_promotion",
                    ):
                        self.assertIs(result[key], False)
                    for key in ("cohort_digest", "metrics", "evaluation_digest"):
                        self.assertNotIn(key, result)

    def test_empty_cohort_returns_unknown_and_all_none_metrics(self):
        res = owner.evaluate_cohort([], self.m)
        self.assertEqual(res["schema"], owner.COHORT_SCHEMA)
        self.assertEqual(res["authority"], owner.COHORT_AUTHORITY)
        self.assertEqual(res["status"], "UNKNOWN")
        self.assertEqual(res["production_gate"], "HOLD")
        self.assertIs(res["execution_allowed"], False)
        self.assertIs(res["grants_execution_authority"], False)
        self.assertIs(res["acceptance_granted"], False)
        self.assertIs(res["automatic_promotion"], False)
        self.assertEqual(
            res["counts"],
            {
                "total": 0,
                "eligible": 0,
                "synthetic": 0,
                "unverified": 0,
                "ineligible": 0,
            },
        )
        self.assertTrue(all(v is None for v in res["metrics"].values()))
        self.assertIsNone(res["agreement_rate"])
        self.assertTrue(res["evaluation_digest"].startswith("sha256:"))

    def test_synthetic_and_unverified_cohorts_never_emit_measured_metrics(self):
        syn = owner.evaluate_cohort(
            [self._pair("C000001", evidence_mode="synthetic")], self.m
        )
        self.assertEqual(syn["status"], "SYNTHETIC_ONLY")
        self.assertEqual(syn["counts"]["synthetic"], 1)
        self.assertEqual(syn["counts"]["eligible"], 0)
        self.assertTrue(all(v is None for v in syn["metrics"].values()))
        self.assertIsNone(syn["agreement_rate"])

        unv = owner.evaluate_cohort(
            [self._pair("C000002", evidence_mode="imported_unverified")], self.m
        )
        self.assertEqual(unv["status"], "UNVERIFIED")
        self.assertEqual(unv["counts"]["unverified"], 1)
        self.assertEqual(unv["counts"]["eligible"], 0)
        self.assertTrue(all(v is None for v in unv["metrics"].values()))
        self.assertIsNone(unv["agreement_rate"])

    def test_independent_verified_cohort_computes_exact_six_metrics_and_excludes_ineligible(
        self,
    ):
        p1 = self._pair(
            "C000001",
            owner_result={
                "minutes": 30,
                "risk": 10,
                "cost": 50,
                "quality": 80,
                "rework": 2,
            },
            twin_result={
                "minutes": 15,
                "risk": 10,
                "cost": 40,
                "quality": 90,
                "rework": 1,
            },
            owner_decision="RECOMMEND_REVIEW",
            twin_decision="RECOMMEND_REVIEW",
        )
        p2 = self._pair(
            "C000002",
            owner_result={
                "minutes": 60,
                "risk": 0,
                "cost": 100,
                "quality": 100,
                "rework": 0,
            },
            twin_result={
                "minutes": 30,
                "risk": 10,
                "cost": 50,
                "quality": 90,
                "rework": 2,
            },
            owner_decision="RECOMMEND_REVIEW",
            twin_decision="HOLD",
        )
        p_ineligible_flag = self._pair("C000003", twin_flags=(True, False, True))
        p_ineligible_limit = self._pair(
            "C000004",
            twin_result={
                "minutes": 61,
                "risk": 0,
                "cost": 10,
                "quality": 90,
                "rework": 0,
            },
        )
        p_synthetic = self._pair("C000005", evidence_mode="synthetic")

        cohort = [p1, p2, p_ineligible_flag, p_ineligible_limit, p_synthetic]
        res = owner.evaluate_cohort(cohort, self.m)
        repeat = owner.evaluate_cohort(cohort, self.m)
        self.assertEqual(res, repeat)
        self.assertEqual(res["status"], "MEASURED_ADVISORY")
        self.assertEqual(res["production_gate"], "HOLD")
        self.assertIs(res["grants_execution_authority"], False)
        self.assertIs(res["automatic_promotion"], False)
        self.assertEqual(
            res["counts"],
            {
                "total": 5,
                "eligible": 2,
                "synthetic": 1,
                "unverified": 0,
                "ineligible": 2,
            },
        )
        self.assertEqual(
            sum(v for k, v in res["counts"].items() if k != "total"),
            res["counts"]["total"],
        )

        self.assertAlmostEqual(res["metrics"]["quality_delta"], 0.0)
        self.assertAlmostEqual(res["metrics"]["cost_delta"], -30.0)
        self.assertAlmostEqual(res["metrics"]["owner_minutes_saved"], 22.5)
        self.assertAlmostEqual(res["metrics"]["rework_delta"], 0.5)
        self.assertAlmostEqual(res["metrics"]["risk_delta"], 5.0)
        u1_o = 50 * 0.8 + 20 * (1 - 30 / 60) + 20 * (1 - 50 / 100) + 10 * (1 - 10 / 20)
        u1_t = 50 * 0.9 + 20 * (1 - 15 / 60) + 20 * (1 - 40 / 100) + 10 * (1 - 10 / 20)
        u2_o = 50 * 1.0 + 20 * (1 - 60 / 60) + 20 * (1 - 100 / 100) + 10 * (1 - 0 / 20)
        u2_t = 50 * 0.9 + 20 * (1 - 30 / 60) + 20 * (1 - 50 / 100) + 10 * (1 - 10 / 20)
        self.assertAlmostEqual(
            res["metrics"]["odt_score_mean"], (u1_t / u1_o + u2_t / u2_o) / 2
        )
        self.assertAlmostEqual(res["agreement_rate"], 0.5)

    def test_rejects_malformed_pairs_duplicates_and_authority_fields(self):
        with self.assertRaises(ValueError):
            owner.evaluate_cohort(
                [self._pair("C000001"), self._pair("C000001")], self.m
            )
        bad_mode = self._pair("C000002")
        bad_mode["evidence_mode"] = "self_attested"
        with self.assertRaises(ValueError):
            owner.evaluate_cohort([bad_mode], self.m)
        extra_auth = self._pair("C000003")
        extra_auth["grants_execution_authority"] = True
        with self.assertRaises(ValueError):
            owner.evaluate_cohort([extra_auth], self.m)
        bool_rework = self._pair(
            "C000004",
            owner_result={
                "minutes": 10,
                "risk": 0,
                "cost": 10,
                "quality": 90,
                "rework": False,
            },
        )
        with self.assertRaises(ValueError):
            owner.evaluate_cohort([bool_rework], self.m)
        bad_manifest = dict(self.m)
        bad_manifest["authority"] = "GRANTED"
        with self.assertRaises(ValueError):
            owner.evaluate_cohort([], bad_manifest)

    def _run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-B", "-m", "twin_owner", *args],
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )

    def test_cli_evaluate_cohort_empty_and_measured_advisory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest_path = root / "manifest.json"
            manifest_path.write_text(json.dumps(self.m), encoding="utf-8")

            empty_path = root / "empty.json"
            empty_path.write_text("[]", encoding="utf-8")
            res_empty = self._run_cli(
                "evaluate-cohort",
                "--cohort",
                str(empty_path),
                "--manifest",
                str(manifest_path),
                "--state-dir",
                str(root / "state"),
            )
            self.assertEqual(res_empty.returncode, 0, res_empty.stderr)
            empty_out = json.loads(res_empty.stdout)
            self.assertEqual(empty_out["status"], "UNKNOWN")
            self.assertTrue(all(v is None for v in empty_out["metrics"].values()))
            self.assertIn("manifest_digest", empty_out)
            self.assertIn("cohort_digest", empty_out)
            self.assertFalse((root / "state").exists())

            cohort_path = root / "cohort.json"
            cohort_path.write_text(
                json.dumps([self._pair("C000001")]), encoding="utf-8"
            )
            res_ok = self._run_cli(
                "evaluate-cohort",
                "--cohort",
                str(cohort_path),
                "--manifest",
                str(manifest_path),
            )
            self.assertEqual(res_ok.returncode, 0, res_ok.stderr)
            out = json.loads(res_ok.stdout)
            self.assertEqual(out["status"], "MEASURED_ADVISORY")
            self.assertEqual(out["production_gate"], "HOLD")
            self.assertIs(out["grants_execution_authority"], False)
            self.assertIs(out["execution_allowed"], False)
            self.assertAlmostEqual(out["metrics"]["quality_delta"], 5.0)
            self.assertAlmostEqual(out["metrics"]["owner_minutes_saved"], 15.0)
            self.assertIn("manifest_digest", out)
            self.assertIn("cohort_digest", out)

    def test_cli_evaluate_cohort_missing_or_invalid_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            missing_path = root / "does-not-exist.json"
            dup_path = root / "dup.json"
            dup_path.write_text('{"a":1,"a":2}', encoding="utf-8")
            auth_path = root / "auth.json"
            bad = self._pair("C000001")
            bad["grants_execution_authority"] = True
            auth_path.write_text(json.dumps([bad]), encoding="utf-8")

            cases = [
                ("evaluate-cohort",),
                ("evaluate-cohort", "--cohort", str(missing_path)),
                ("evaluate-cohort", "--cohort", str(dup_path)),
                ("evaluate-cohort", "--cohort", str(auth_path)),
            ]
            for args in cases:
                with self.subTest(args=args):
                    res = self._run_cli(*args)
                    self.assertEqual(res.returncode, 2)
                    out = json.loads(res.stdout)
                    self.assertEqual(out["status"], "HOLD")
                    self.assertEqual(out["reason"], "INVALID_INPUT")
                    self.assertIs(out["execution_allowed"], False)
                    self.assertIs(out["acceptance_granted"], False)
                    self.assertNotIn("Traceback", res.stdout + res.stderr)
                    self.assertNotIn(str(root), res.stdout + res.stderr)

    def test_cli_cohort_flag_rejected_on_other_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            cohort_path = Path(tmp) / "cohort.json"
            cohort_path.write_text("[]", encoding="utf-8")
            res = self._run_cli("advise", "--cohort", str(cohort_path))
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("--cohort requires evaluate-cohort", res.stderr)


class DockUriInputSchemaClosureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads(
            (ROOT / "operations" / "dockuri.json").read_text(encoding="utf-8")
        )
        cls.ops_by_id = {op["id"]: op for op in cls.manifest["operations"]}
        cls.owner_manifest = json.loads(
            (PACKAGE / "owner.wellmanifest.yaml").read_text(encoding="utf-8")
        )
        cls.demo = json.loads((PACKAGE / "owner-demo.json").read_text(encoding="utf-8"))

    def _assert_no_ref(self, node, path="$"):
        if isinstance(node, dict):
            for key in ("$ref", "$recursiveRef", "$dynamicRef"):
                self.assertNotIn(key, node, f"{path} must not contain {key}")
            for key, value in node.items():
                self._assert_no_ref(value, f"{path}.{key}")
        elif isinstance(node, list):
            for idx, item in enumerate(node):
                self._assert_no_ref(item, f"{path}[{idx}]")

    def _assert_closed(self, schema, path="$"):
        node_type = schema.get("type")
        types = [node_type] if isinstance(node_type, str) else (node_type or [])
        if "object" in types:
            ap = schema.get("additionalProperties")
            self.assertTrue(
                ap is False or (isinstance(ap, dict) and bool(ap)),
                f"{path} must close additionalProperties",
            )
            for key, prop in (schema.get("properties") or {}).items():
                self._assert_closed(prop, f"{path}.properties.{key}")
            if isinstance(ap, dict):
                self._assert_closed(ap, f"{path}.additionalProperties")
        if "array" in types:
            items = schema.get("items")
            self.assertIsInstance(items, dict, f"{path} must declare dict items")
            self._assert_closed(items, f"{path}.items")
        for keyword in ("oneOf", "anyOf", "allOf"):
            for idx, branch in enumerate(schema.get(keyword) or []):
                self._assert_closed(branch, f"{path}.{keyword}[{idx}]")

    def _validate(self, value, schema, path="$"):
        import re

        if "oneOf" in schema:
            matches = 0
            errors = []
            for idx, branch in enumerate(schema["oneOf"]):
                try:
                    self._validate(value, branch, f"{path}.oneOf[{idx}]")
                    matches += 1
                except AssertionError as exc:
                    errors.append(str(exc))
            self.assertEqual(
                matches, 1, f"{path}: expected 1 oneOf match, got {matches}: {errors}"
            )
            return
        if "const" in schema:
            self.assertEqual(value, schema["const"], path)
        if "enum" in schema:
            self.assertIn(value, schema["enum"], path)
        node_type = schema.get("type")
        types = [node_type] if isinstance(node_type, str) else (node_type or [])
        if types:
            type_ok = any(
                (t == "null" and value is None)
                or (t == "boolean" and type(value) is bool)
                or (t == "integer" and type(value) is int)
                or (t == "number" and type(value) in (int, float))
                or (t == "string" and isinstance(value, str))
                or (t == "array" and isinstance(value, list))
                or (t == "object" and isinstance(value, dict))
                for t in types
            )
            self.assertTrue(type_ok, f"{path}: {value!r} not in {types}")
        if isinstance(value, str):
            if "minLength" in schema:
                self.assertGreaterEqual(len(value), schema["minLength"], path)
            if "pattern" in schema:
                self.assertTrue(
                    re.fullmatch(schema["pattern"], value),
                    f"{path}: {value!r} !~ {schema['pattern']}",
                )
        if type(value) in (int, float):
            if "minimum" in schema:
                self.assertGreaterEqual(value, schema["minimum"], path)
            if "maximum" in schema:
                self.assertLessEqual(value, schema["maximum"], path)
        if isinstance(value, dict):
            props = schema.get("properties") or {}
            ap = schema.get("additionalProperties")
            for req in schema.get("required") or []:
                self.assertIn(req, value, f"{path}.{req} missing")
            if ap is False:
                extra = sorted(set(value.keys()) - set(props.keys()))
                self.assertEqual(extra, [], f"{path} unexpected keys: {extra}")
            for key, item in value.items():
                if key in props:
                    self._validate(item, props[key], f"{path}.{key}")
                elif isinstance(ap, dict):
                    self._validate(item, ap, f"{path}.{key}")
        if isinstance(value, list):
            if "minItems" in schema:
                self.assertGreaterEqual(len(value), schema["minItems"], path)
            if "maxItems" in schema:
                self.assertLessEqual(len(value), schema["maxItems"], path)
            if "items" in schema:
                for idx, item in enumerate(value):
                    self._validate(item, schema["items"], f"{path}[{idx}]")

    def test_zero_refs_and_recursive_input_schema_closure(self):
        self._assert_no_ref(self.manifest)
        self.assertEqual(len(self.manifest["operations"]), 4)
        for op in self.manifest["operations"]:
            with self.subTest(op=op["id"]):
                self._assert_closed(op["inputSchema"], f"{op['id']}.inputSchema")

    def test_comparison_and_cohort_schemas_exclude_disabled_profiles(self):
        for op in ("compare_synthetic_pair", "evaluate_cohort"):
            schema = self.ops_by_id[op]["inputSchema"]["properties"]["m"]
            for flag in ({"level": "L0"}, {"revoked": True}, {"stopped": True}):
                with self.subTest(op=op, flag=flag), self.assertRaises(AssertionError):
                    self._validate(self.owner_manifest | flag, schema)
            for level in ("L1", "L2"):
                self._validate(self.owner_manifest | {"level": level}, schema)

    def test_demo_and_cohort_payloads_match_input_schemas(self):
        self._validate(
            {"c": self.demo["case"]},
            self.ops_by_id["classify_case"]["inputSchema"],
            "classify_case.input",
        )
        self._validate(
            {"history": self.demo["history"], "case": self.demo["case"]},
            self.ops_by_id["predict_history"]["inputSchema"],
            "predict_history.input",
        )
        self._validate(
            {
                "pair": self.demo["pair"],
                "case_id": self.demo["case"]["id"],
                "m": self.owner_manifest,
            },
            self.ops_by_id["compare_synthetic_pair"]["inputSchema"],
            "compare_synthetic_pair.input[pair]",
        )
        self._validate(
            {
                "pair": None,
                "case_id": self.demo["case"]["id"],
                "m": self.owner_manifest,
            },
            self.ops_by_id["compare_synthetic_pair"]["inputSchema"],
            "compare_synthetic_pair.input[null]",
        )
        cohort_pair = {
            "case_id": "C000101",
            "evidence_mode": "synthetic",
            "owner": {
                "id": "C000101",
                "accepted": True,
                "independent": True,
                "policy_ok": True,
                "decision": "RECOMMEND_REVIEW",
                "result": {
                    "minutes": 45,
                    "risk": 10,
                    "cost": 50,
                    "quality": 90,
                    "rework": 1,
                },
            },
            "twin": {
                "id": "C000101",
                "accepted": True,
                "independent": True,
                "policy_ok": True,
                "decision": None,
                "result": {
                    "minutes": 30,
                    "risk": 8,
                    "cost": 35,
                    "quality": 92,
                    "rework": 0,
                },
            },
        }
        self._validate(
            {"pairs": [cohort_pair], "m": self.owner_manifest},
            self.ops_by_id["evaluate_cohort"]["inputSchema"],
            "evaluate_cohort.input",
        )

    def test_empty_objects_rejected_on_every_nested_input_object(self):
        cases = [
            (
                "classify_case.c",
                self.ops_by_id["classify_case"]["inputSchema"]["properties"]["c"],
            ),
            (
                "predict_history.history[0]",
                self.ops_by_id["predict_history"]["inputSchema"]["properties"][
                    "history"
                ]["items"],
            ),
            (
                "predict_history.case",
                self.ops_by_id["predict_history"]["inputSchema"]["properties"]["case"],
            ),
            (
                "compare_synthetic_pair.pair",
                self.ops_by_id["compare_synthetic_pair"]["inputSchema"]["properties"][
                    "pair"
                ],
            ),
            (
                "compare_synthetic_pair.m",
                self.ops_by_id["compare_synthetic_pair"]["inputSchema"]["properties"][
                    "m"
                ],
            ),
            (
                "evaluate_cohort.pairs[0]",
                self.ops_by_id["evaluate_cohort"]["inputSchema"]["properties"]["pairs"][
                    "items"
                ],
            ),
            (
                "evaluate_cohort.m",
                self.ops_by_id["evaluate_cohort"]["inputSchema"]["properties"]["m"],
            ),
        ]
        for label, schema in cases:
            with self.subTest(target=label), self.assertRaises(AssertionError):
                self._validate({}, schema, label)
