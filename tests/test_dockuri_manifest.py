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


def _walk_object_schemas(schema: Any, path: str = "$") -> list[tuple[str, dict[str, Any]]]:
    found: list[tuple[str, dict[str, Any]]] = []
    if not isinstance(schema, dict):
        return found
    schema_type = schema.get("type")
    if schema_type == "object" or (isinstance(schema_type, list) and "object" in schema_type):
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
        cls.demo = json.loads((PACKAGE_DIR / "owner-demo.json").read_text(encoding="utf-8"))

    def test_envelope_and_catalog_boundaries(self) -> None:
        self.assertEqual(self.manifest["schema"], "wellmanifest.dockuri/manifest/v1")
        self.assertEqual(self.manifest["app"], "subactor-twin-owner")
        self.assertEqual(
            self.manifest["repository"], "https://github.com/subactor/twin-owner"
        )
        self.assertEqual(self.manifest["authority"], "catalog_only_no_execution_grant")
        self.assertIs(self.manifest["grants_execution_authority"], False)

        ops = self.manifest["operations"]
        expected_ids = {"classify_case", "predict_history", "compare_synthetic_pair"}
        self.assertEqual(len(ops), 3)
        self.assertEqual({op["id"] for op in ops}, expected_ids)
        self.assertEqual(len({op["uri"] for op in ops}), 3)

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

        # 3 closed objects: predict_history root, compare_synthetic_pair root, utility.
        self.assertEqual(closed_objects, 3)
        # 1 intentionally dynamic typed map: predict_history.outputSchema.properties.counts.
        self.assertEqual(typed_maps, 1)
        counts_schema = self.ops_by_id["predict_history"]["outputSchema"]["properties"]["counts"]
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
        self.assertEqual(empty_res, {"support": 0, "counts": {}, "prediction": "ABSTAIN"})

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
            {"owner": eligible_row, "twin": ineligible_row}, case_id, self.owner_manifest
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


if __name__ == "__main__":
    unittest.main()
