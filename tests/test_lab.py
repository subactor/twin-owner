"""Regression checks for the optional, local CoTutorial procedure."""

import json
import os
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from lab.cotutorial import check_owner as lab


def utc(seconds):
    return datetime.fromtimestamp(seconds, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def sample(now, seconds=3600):
    start = now - seconds
    return {
        "source": "systemd_user_isolated_empty_inbox",
        "started_utc": utc(start),
        "target_utc": utc(start + 86400),
        "target_seconds": 86400,
        "expected_interval_s": 30,
        "alarm_after_s": 90,
        "late_after_s": 45,
        "status": "IN_PROGRESS",
        "sampled_heartbeats": seconds // 30 + 1,
        "first_observed_at_unix": start,
        "last_observed_at_unix": now,
        "covered_seconds": seconds,
        "maximum_gap_s": 30,
        "late_intervals": 0,
        "stale_alarms": 0,
        "alerts": 0,
        "current_problems": [],
        "service_checks": seconds // 30,
        "metrics_samples": {
            "disk_free": seconds // 30 + 1,
            "process_rss": seconds // 30,
            "host_available_ram": seconds // 30 + 1,
        },
        "measured_min_max_bytes": {
            "disk_free": {"min": 1000000000, "max": 2000000000},
            "process_rss": {"min": 16000000, "max": 20000000},
            "host_available_ram": {"min": 4000000000, "max": 5000000000},
        },
        "same_systemd_invocation": True,
        "restarts_max": 0,
        "empty_inbox_all": True,
        "execution_disabled_all": True,
        "production_gate": "HOLD",
        "acceptance_granted": False,
        "independent_validation": "NOT_RUN",
        "checked_utc": utc(now),
        "monotonic_elapsed_s": seconds,
        "latest_heartbeat_age_s": 0,
    }


class Procedure(unittest.TestCase):
    def run_probe(self, name, path=None, expected=0):
        output = StringIO()
        with (
            patch.dict(os.environ),
            patch("sys.argv", ["check_owner", name]),
            redirect_stdout(output),
        ):
            os.environ.pop("TWIN_OWNER_MONITOR", None)
            if path is not None:
                os.environ["TWIN_OWNER_MONITOR"] = str(path)
            self.assertEqual(lab.main(), expected, output.getvalue())
        result = json.loads(output.getvalue())
        self.assertIs(result["execution_allowed"], False)
        self.assertIs(result["acceptance_granted"], False)
        self.assertEqual(result["production_gate"], "HOLD")
        self.assertEqual(result["failed" if expected else "verified"], name)
        return result

    def test_graph_uses_only_declared_local_checks(self):
        plan = Path(lab.__file__).with_name("owner-ops.json")
        tutorial = json.loads(plan.read_text())
        self.assertEqual(tutorial["schema"], "cotutorial.tutorial/v1")
        self.assertEqual(tutorial["generator"], "repository")
        dependencies = {
            "operations": [],
            "advice": [],
            "cohort": ["advice"],
            "review": ["operations", "cohort"],
        }
        self.assertEqual(len(tutorial["steps"]), len(dependencies))
        self.assertEqual(
            {s["id"]: s["depends_on"] for s in tutorial["steps"]}, dependencies
        )
        for step in tutorial["steps"]:
            name = step["id"]
            self.assertEqual((step["actor"], step["kind"]), ("machine", "read"))
            self.assertEqual(
                step["actions"] + step["bang_commands"] + step["bang_links"], []
            )
            self.assertEqual(
                step["probe"],
                {
                    "type": "shell",
                    "command": "wellman run --root . -- python -B -m lab.cotutorial.check_owner "
                    + name,
                    "expect": {"exit": 0, "stdout_contains": f'"verified":"{name}"'},
                },
            )

    def test_disposable_observer(self):
        with tempfile.TemporaryDirectory() as root, patch("tempfile.tempdir", root):
            result = self.run_probe("operations")
            self.assertEqual(
                (result["events"], result["held"], result["duplicates"]), (3, 1, 0)
            )
            self.assertIs(result["stale_detected"], True)
            self.assertEqual(list(Path(root).iterdir()), [])

    def test_synthetic_decision_boundaries(self):
        result = self.run_probe("advice")
        self.assertEqual(
            result["decisions"],
            {"RECOMMEND_REVIEW": 1, "HOLD": 2, "REVIEW_REQUIRED": 2},
        )
        self.assertEqual(result["disabled_profiles"], 3)
        self.assertEqual(result["malformed_inputs_blocked"], 3)
        empty = self.run_probe("cohort")
        self.assertEqual((empty["eligible"], empty["unknown_metrics"]), (0, 6))

    def test_no_file_means_no_observation(self):
        result = self.run_probe("review")
        self.assertEqual(result["observation"], "NOT_RUN")
        self.assertEqual(result["next_action"], "COLLECT_EVIDENCE")

    def test_progress_and_completed_windows_still_require_review(self):
        now = int(time.time())
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "monitor.json"
            lab.write(path, sample(now))
            original = path.read_bytes()
            progress = self.run_probe("review", path)
            self.assertEqual(progress["next_action"], "CONTINUE_OBSERVATION")
            self.assertEqual(progress["min_free_disk_bytes"], 1000000000)
            self.assertEqual(progress["max_rss_bytes"], 20000000)
            self.assertEqual(progress["monitor_sha256"], lab.cli.hashbytes(original))
            self.assertEqual(path.read_bytes(), original)
            lab.write(path, sample(now, 86400) | {"status": "PASS"})
            complete = self.run_probe("review", path)
            self.assertEqual(complete["next_action"], "REQUEST_INDEPENDENT_REVIEW")

    def test_bad_evidence_cannot_be_a_successful_review(self):
        now = int(time.time())
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "monitor.json"
            baseline = sample(now)
            for changed in (
                {"status": "PASS"},
                {"status": "FAIL"},
                {"status": "INCOMPLETE"},
                {"first_observed_at_unix": now},
                {"sampled_heartbeats": 1},
                {"maximum_gap_s": 46},
                {"maximum_gap_s": True},
                {"service_checks": True},
                {"stale_alarms": 1},
                {"alerts": False},
                {"restarts_max": 1},
                {"same_systemd_invocation": False},
                {"current_problems": ["untrusted-value"]},
                {"service_checks": 0},
                {"acceptance_granted": True},
                {"execution_allowed": True},
                {"dispatch": True},
                {"grants_execution_authority": True},
                {"automatic_promotion": True},
                {"execution_disabled_all": False},
                {"production_gate": "PASS"},
                {"independent_validation": "PASS"},
                {"empty_inbox_all": False},
                {"target_seconds": 1},
                {"target_seconds": 86400.0},
                {"checked_utc": utc(now + 600)},
                {"target_utc": utc(now)},
                {"latest_heartbeat_age_s": 17},
                sample(now - 200),
                sample(now, 86400) | {"status": "PASS", "monotonic_elapsed_s": 86399},
            ):
                with self.subTest(fields=sorted(changed)):
                    lab.write(path, baseline | changed)
                    result = self.run_probe("review", path, 1)
                    self.assertNotIn("untrusted-value", json.dumps(result))
                    self.assertNotIn("next_action", result)

    def test_incomplete_or_impossible_resource_evidence_blocks_review(self):
        baseline = sample(int(time.time()), 86400) | {"status": "PASS"}
        counts = baseline["metrics_samples"]
        ranges = baseline["measured_min_max_bytes"]
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "monitor.json"
            for name in counts:
                for changed in (
                    {"metrics_samples": {}},
                    {"metrics_samples": counts | {name: 0}},
                    {"metrics_samples": counts | {name: True}},
                    {"metrics_samples": counts | {name: 90000}},
                    {"measured_min_max_bytes": ranges | {name: {"min": 5, "max": 4}}},
                    {"measured_min_max_bytes": ranges | {name: {"min": -1, "max": 4}}},
                    {
                        "measured_min_max_bytes": ranges
                        | {name: {"min": True, "max": 4}}
                    },
                ):
                    with self.subTest(metric=name, fields=sorted(changed)):
                        lab.write(path, baseline | changed)
                        result = self.run_probe("review", path, 1)
                        self.assertNotIn("next_action", result)

    def test_missing_invalid_or_duplicate_input_is_not_logged(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "private-name"
            for value in (None, b"{", b'{"a":1,"a":2}', b'{"source":"private-data"}'):
                with self.subTest(value=value):
                    if value is not None:
                        path.write_bytes(value)
                    result = self.run_probe("review", path, 1)
                    self.assertNotIn("private", json.dumps(result))
