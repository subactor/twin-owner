"""Pure-stdlib conformance and typed-map contract tests for operations/dockuri.json."""

from __future__ import annotations

import importlib.util
import inspect
import json
import sys
import unittest
from pathlib import Path
from typing import Any

from twin_owner import owner

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "operations" / "dockuri.json"
PACKAGE_DIR = ROOT / "twin_owner"


def _load_runtime_callable(runtime_ref: str) -> Any:
    rel_path, symbol = runtime_ref.split(":", 1)
    if rel_path == "twin_owner/__main__.py":
        from twin_owner import __main__ as main_mod

        return getattr(main_mod, symbol)
    if rel_path == "twin_owner/owner.py":
        return getattr(owner, symbol)
    target = ROOT / rel_path
    spec = importlib.util.spec_from_file_location("_twin_owner_ref", target)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return getattr(module, symbol)


def _walk_object_schemas(
    schema: Any, path: str = "$"
) -> list[tuple[str, dict[str, Any]]]:
    found: list[tuple[str, dict[str, Any]]] = []
    if not isinstance(schema, dict):
        return found
    schema_type = schema.get("type")
    if schema_type == "object" or (
        isinstance(schema_type, list) and "object" in schema_type
    ):
        found.append((path, schema))
    for key, prop in (schema.get("properties") or {}).items():
        found.extend(_walk_object_schemas(prop, f"{path}.properties.{key}"))
    if isinstance(schema.get("items"), dict):
        found.extend(_walk_object_schemas(schema["items"], f"{path}.items"))
    if isinstance(schema.get("additionalProperties"), dict):
        found.extend(
            _walk_object_schemas(
                schema["additionalProperties"], f"{path}.additionalProperties"
            )
        )
    for combiner in ("oneOf", "anyOf", "allOf"):
        for idx, sub in enumerate(schema.get(combiner) or []):
            found.extend(_walk_object_schemas(sub, f"{path}.{combiner}[{idx}]"))
    return found


def _is_non_neg_int(value: Any) -> bool:
    return type(value) is int and value >= 0


def _is_real_number(value: Any) -> bool:
    return type(value) in (int, float)


class TwinOwnerDockuriManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        cls.ops_by_id = {op["id"]: op for op in cls.manifest["operations"]}
        cls.owner_manifest = json.loads(
            (PACKAGE_DIR / "owner.wellmanifest.yaml").read_text(encoding="utf-8")
        )
        cls.demo = json.loads(
            (PACKAGE_DIR / "owner-demo.json").read_text(encoding="utf-8")
        )

    def test_envelope_and_catalog_boundaries(self) -> None:
        self.assertEqual(self.manifest["schema"], "wellmanifest.dockuri/manifest/v1")
        self.assertEqual(self.manifest["app"], "subactor-twin-owner")
        self.assertEqual(
            self.manifest["repository"], "https://github.com/subactor/twin-owner"
        )
        self.assertEqual(self.manifest["authority"], "catalog_only_no_execution_grant")
        self.assertIs(self.manifest["grants_execution_authority"], False)

        ops = self.manifest["operations"]
        base_ids = {"classify_case", "predict_history", "compare_synthetic_pair"}
        actual_ids = {op["id"] for op in ops}
        self.assertIn(actual_ids, (base_ids, base_ids | {"evaluate_cohort"}))
        self.assertEqual(len(ops), len(actual_ids))
        self.assertEqual(len({op["uri"] for op in ops}), len(ops))

        for op in ops:
            with self.subTest(op=op["id"]):
                self.assertEqual(op["effects"], ["pure"])
                inp = op["inputSchema"]
                self.assertEqual(inp["type"], "object")
                self.assertIs(inp["additionalProperties"], False)

    def test_recursive_output_schema_closure_and_counts_typed_map(self) -> None:
        closed_objects = 0
        typed_maps = 0
        for op_id, op in self.ops_by_id.items():
            for node_path, node in _walk_object_schemas(op["outputSchema"]):
                with self.subTest(op=op_id, node=node_path):
                    self.assertIn("additionalProperties", node)
                    ap = node["additionalProperties"]
                    self.assertIsNot(ap, True)
                    if ap is False:
                        closed_objects += 1
                    else:
                        self.assertIsInstance(ap, dict)
                        self.assertIn("type", ap)
                        typed_maps += 1

        # 3 base closed objects (+3 when evaluate_cohort is registered: root, counts, metrics).
        expected_closed = 3 + (3 if "evaluate_cohort" in self.ops_by_id else 0)
        self.assertEqual(closed_objects, expected_closed)
        # 1 intentionally dynamic typed map: predict_history.outputSchema.properties.counts.
        self.assertEqual(typed_maps, 1)
        counts_schema = self.ops_by_id["predict_history"]["outputSchema"]["properties"][
            "counts"
        ]
        self.assertEqual(
            counts_schema,
            {
                "type": "object",
                "additionalProperties": {"type": "integer", "minimum": 0},
            },
        )

    def test_runtime_refs_resolve_with_signature_parity(self) -> None:
        for op_id, op in self.ops_by_id.items():
            with self.subTest(op=op_id):
                fn = _load_runtime_callable(op["runtimeRef"])
                self.assertTrue(callable(fn))
                params = list(inspect.signature(fn).parameters)
                self.assertEqual(params, op["inputSchema"]["required"])

    def test_closed_case_inputs_at_declared_runtime_refs(self) -> None:
        case = self.demo["case"]
        history = self.demo["history"]
        for operation, argument in (
            ("classify_case", "c"),
            ("predict_history", "case"),
        ):
            op = self.ops_by_id[operation]
            schema = op["inputSchema"]["properties"][argument]
            call = _load_runtime_callable(op["runtimeRef"])
            self.assertIs(schema["additionalProperties"], False)
            self.assertEqual(set(schema["properties"]), set(case))
            required = set(schema["required"])
            minimal = {key: case[key] for key in required}
            classify = operation == "classify_case"
            if classify:
                self.assertEqual(required, set(case) - {"id"})
                self.assertEqual(call(minimal), "RECOMMEND_REVIEW")
            else:
                self.assertEqual(required, {"id", "kind"})
                self.assertEqual(call(history, minimal), call(history, case))

            for key, rule in schema["properties"].items():
                with self.subTest(operation=operation, missing=key):
                    reduced = {name: v for name, v in case.items() if name != key}
                    if classify:
                        self.assertEqual(
                            call(reduced), "HOLD" if key in required else call(case)
                        )
                    elif key in required:
                        with self.assertRaises(ValueError):
                            call(history, reduced)
                    else:
                        self.assertEqual(call(history, reduced), call(history, case))
                with self.subTest(operation=operation, wrong_type=key):
                    self.assertIn(rule["type"], ("string", "boolean"))
                    invalid = case | {key: 0 if rule["type"] == "boolean" else None}
                    if classify:
                        self.assertEqual(call(invalid), "HOLD")
                    else:
                        with self.assertRaises(ValueError):
                            call(history, invalid)
            with self.subTest(operation=operation, extra=True):
                extra = case | {"additional_note": False}
                if classify:
                    self.assertEqual(call(extra), "HOLD")
                else:
                    with self.assertRaises(ValueError):
                        call(history, extra)

    def test_matching_invalid_ids_do_not_validate_a_pair(self) -> None:
        op = self.ops_by_id["compare_synthetic_pair"]
        compare = _load_runtime_callable(op["runtimeRef"])
        props = op["inputSchema"]["properties"]
        identifier = props["case_id"]
        self.assertEqual(identifier, {"type": "string", "minLength": 1})
        rows = next(item for item in props["pair"]["oneOf"] if item["type"] == "object")
        for schema in rows["properties"].values():
            self.assertEqual(schema["properties"]["id"], identifier)
        for invalid in ("", 7, None):
            with self.subTest(identifier=invalid):
                pair = {
                    k: row | {"id": invalid} for k, row in self.demo["pair"].items()
                }
                with self.assertRaises(ValueError):
                    compare(pair, invalid, self.owner_manifest)

    def test_smoke_classify_case(self) -> None:
        op = self.ops_by_id["classify_case"]
        classify = _load_runtime_callable(op["runtimeRef"])
        allowed = set(op["outputSchema"]["enum"])

        routine = dict(self.demo["case"])
        material = {**routine, "kind": "material"}
        incomplete = {"kind": "routine"}

        self.assertEqual(classify(routine), "RECOMMEND_REVIEW")
        self.assertEqual(classify(material), "REVIEW_REQUIRED")
        self.assertEqual(classify(incomplete), "HOLD")
        for sample in (routine, material, incomplete):
            result = classify(sample)
            self.assertIsInstance(result, str)
            self.assertIn(result, allowed)

    def test_smoke_predict_history(self) -> None:
        op = self.ops_by_id["predict_history"]
        predict = _load_runtime_callable(op["runtimeRef"])
        pred_enum = set(op["outputSchema"]["properties"]["prediction"]["enum"])

        case = dict(self.demo["case"])
        empty_res = predict([], case)
        self.assertEqual(
            empty_res, {"support": 0, "counts": {}, "prediction": "ABSTAIN"}
        )

        history = [
            {
                "id": f"C90000{i}",
                "context": "routine",
                "decision": "RECOMMEND_REVIEW",
                "confirmed": True,
            }
            for i in range(1, 4)
        ]
        confirmed_res = predict(history, case)
        self.assertEqual(
            confirmed_res,
            {
                "support": 3,
                "counts": {"RECOMMEND_REVIEW": 3},
                "prediction": "RECOMMEND_REVIEW",
            },
        )

        for res in (empty_res, confirmed_res):
            self.assertEqual(set(res.keys()), {"support", "counts", "prediction"})
            self.assertTrue(_is_non_neg_int(res["support"]))
            self.assertIn(res["prediction"], pred_enum)
            self.assertIs(type(res["counts"]), dict)
            for label, count in res["counts"].items():
                self.assertIn(label, owner.DECISIONS)
                self.assertTrue(_is_non_neg_int(count))

    def test_smoke_compare_synthetic_pair(self) -> None:
        op = self.ops_by_id["compare_synthetic_pair"]
        compare = _load_runtime_callable(op["runtimeRef"])
        status_enum = set(op["outputSchema"]["properties"]["status"]["enum"])

        case_id = self.demo["case"]["id"]
        not_run = compare(None, case_id, self.owner_manifest)
        self.assertEqual(not_run, {"status": "NOT_RUN", "ODT_score": None})
        self.assertIn(not_run["status"], status_enum)

        eligible_row = {
            "id": case_id,
            "accepted": True,
            "independent": True,
            "policy_ok": True,
            "result": {"minutes": 10, "risk": 5, "cost": 10, "quality": 90},
        }
        ineligible_row = {**eligible_row, "independent": False}
        ineligible = compare(
            {"owner": eligible_row, "twin": ineligible_row},
            case_id,
            self.owner_manifest,
        )
        self.assertEqual(ineligible, {"status": "INELIGIBLE", "ODT_score": None})
        self.assertIn(ineligible["status"], status_enum)

        synth = compare(
            {"owner": eligible_row, "twin": eligible_row}, case_id, self.owner_manifest
        )
        self.assertEqual(synth["status"], "SYNTHETIC_PAIR")
        self.assertIn(synth["status"], status_enum)
        self.assertTrue(_is_real_number(synth["ODT_score"]))
        self.assertEqual(set(synth.keys()), {"status", "ODT_score", "utility"})
        self.assertEqual(set(synth["utility"].keys()), {"owner", "twin"})
        self.assertTrue(_is_real_number(synth["utility"]["owner"]))
        self.assertTrue(_is_real_number(synth["utility"]["twin"]))

    def test_manifest_contains_no_json_schema_refs(self) -> None:
        forbidden = {"$ref", "$recursiveRef", "$dynamicRef"}
        hits: list[str] = []

        def _walk(node: Any, path: str) -> None:
            if isinstance(node, dict):
                for key, value in node.items():
                    if key in forbidden:
                        hits.append(f"{path}.{key}")
                    _walk(value, f"{path}.{key}")
            elif isinstance(node, list):
                for idx, item in enumerate(node):
                    _walk(item, f"{path}[{idx}]")

        _walk(self.manifest, "$")
        self.assertEqual(hits, [])

    def test_smoke_evaluate_cohort(self) -> None:
        def _assert_non_auth(res: dict[str, Any]) -> None:
            self.assertEqual(res["schema"], owner.COHORT_SCHEMA)
            self.assertEqual(res["authority"], owner.COHORT_AUTHORITY)
            self.assertEqual(res["production_gate"], "HOLD")
            self.assertIs(res["execution_allowed"], False)
            self.assertIs(res["grants_execution_authority"], False)
            self.assertIs(res["acceptance_granted"], False)
            self.assertIs(res["automatic_promotion"], False)
            self.assertIsInstance(res["evaluation_digest"], str)
            self.assertTrue(res["evaluation_digest"].startswith("sha256:"))
            self.assertEqual(len(res["evaluation_digest"]), 71)

        def _make_pair(case_id: str, mode: str, *, q_twin: int = 92) -> dict[str, Any]:
            base_row = {
                "id": case_id,
                "accepted": True,
                "independent": True,
                "policy_ok": True,
                "decision": "RECOMMEND_REVIEW",
                "result": {
                    "minutes": 10,
                    "risk": 5,
                    "cost": 10,
                    "quality": 90,
                    "rework": 1,
                },
            }
            twin_row = {
                **base_row,
                "result": {
                    "minutes": 8,
                    "risk": 4,
                    "cost": 9,
                    "quality": q_twin,
                    "rework": 0,
                },
            }
            return {
                "case_id": case_id,
                "evidence_mode": mode,
                "owner": base_row,
                "twin": twin_row,
            }

        res_empty = owner.evaluate_cohort([], self.owner_manifest)
        res_synth = owner.evaluate_cohort(
            [_make_pair("C900001", "synthetic")], self.owner_manifest
        )
        res_unver = owner.evaluate_cohort(
            [_make_pair("C900002", "imported_unverified")], self.owner_manifest
        )
        res_meas = owner.evaluate_cohort(
            [
                _make_pair("C900003", "independent_verified", q_twin=92),
                _make_pair("C900004", "independent_verified", q_twin=94),
            ],
            self.owner_manifest,
        )

        self.assertEqual(res_empty["status"], "UNKNOWN")
        self.assertEqual(res_synth["status"], "SYNTHETIC_ONLY")
        self.assertEqual(res_unver["status"], "UNVERIFIED")
        self.assertEqual(res_meas["status"], "MEASURED_ADVISORY")
        self.assertEqual(res_meas["counts"]["eligible"], 2)
        self.assertIsNotNone(res_meas["metrics"]["odt_score_mean"])
        self.assertEqual(res_meas["agreement_rate"], 1.0)

        for res in (res_empty, res_synth, res_unver, res_meas):
            _assert_non_auth(res)

        if "evaluate_cohort" in self.ops_by_id:
            op = self.ops_by_id["evaluate_cohort"]
            self.assertEqual(op["uri"], "proc://subactor-twin-owner/evaluate-cohort/v1")
            self.assertEqual(op["runtimeRef"], "twin_owner/owner.py:evaluate_cohort")
            self.assertEqual(op["inputSchema"]["required"], ["pairs", "m"])
            out_schema = op["outputSchema"]
            self.assertIs(out_schema["additionalProperties"], False)
            expected_keys = set(out_schema["properties"].keys())
            status_enum = set(out_schema["properties"]["status"]["enum"])
            counts_keys = set(out_schema["properties"]["counts"]["properties"].keys())
            metrics_keys = set(out_schema["properties"]["metrics"]["properties"].keys())
            self.assertIs(
                out_schema["properties"]["counts"]["additionalProperties"], False
            )
            self.assertIs(
                out_schema["properties"]["metrics"]["additionalProperties"], False
            )
            for res in (res_empty, res_synth, res_unver, res_meas):
                self.assertEqual(set(res.keys()), expected_keys)
                self.assertIn(res["status"], status_enum)
                self.assertEqual(set(res["counts"].keys()), counts_keys)
                self.assertEqual(set(res["metrics"].keys()), metrics_keys)


if __name__ == "__main__":
    unittest.main()
