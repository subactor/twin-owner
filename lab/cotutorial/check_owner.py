"""Bounded CoTutorial checks. Use disposable state and print only aggregate facts."""

import argparse
import hashlib
import os
import tempfile
import time
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from io import StringIO
from pathlib import Path

from twin_owner import __main__ as cli

DISABLED = ({"revoked": True}, {"stopped": True}, {"level": "L0"})


class CheckFailed(Exception):
    """Only fixed, non-sensitive diagnostic codes may be printed."""


def check(ok, code):
    if not ok:
        raise CheckFailed(code)


def invoke(*args, expected=0):
    """Exercise the actual CLI parser, exit code and JSON boundary in this process."""
    out, err = StringIO(), StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(list(map(str, args)))
    if args[0] == "evaluate-cohort" and expected == 2:
        check(code == expected, "DISABLED_COHORT")
    else:
        check(code == expected, "UNEXPECTED_EXIT")
    result = cli.strict_load(out.getvalue() if code != 1 else err.getvalue())
    for name in (
        "execution_allowed",
        "grants_execution_authority",
        "acceptance_granted",
        "automatic_promotion",
        "dispatch",
    ):
        check(result.get(name, False) is False, "UNEXPECTED_AUTHORITY")
    if args[0] in ("advise", "evaluate-cohort"):
        check(
            result["production_gate"] == "HOLD"
            and result["acceptance_granted"] is False
            and result["execution_allowed"] is False,
            "GATE",
        )
    if args[0] == "evaluate-cohort":
        check(
            result["grants_execution_authority"] is False
            and result["automatic_promotion"] is False,
            "COHORT_AUTHORITY",
        )
    return result


def write(path, value):
    path.write_text(cli.canon(value), encoding="utf-8")
    return path


def operations():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        state, inbox = root / "state", root / "inbox"
        inbox.mkdir()
        source = inbox / "snapshot.json"
        step = ("once", "--state-dir", state, "--inbox", inbox)
        status = ("status", "--state-dir", state, "--max-heartbeat-age", "90")
        write(source, {"revision": "one", "previous_digest": None, "cases": []})
        first = invoke(*step)
        check(first["state"] == "OBSERVED", "FIRST_OBSERVATION")
        repeated = invoke(*step)
        check(
            repeated["state"] == "WAITING"
            and repeated["reason"] == "UNCHANGED"
            and repeated["checkpoint"] == first["checkpoint"],
            "DUPLICATE",
        )
        check(invoke(*status)["event_count"] == 1, "DUPLICATE_ROW")

        snapshot = {"revision": "two", "previous_digest": None, "cases": []}
        write(source, snapshot)
        held = invoke(*step)
        check(
            held["state"] == "HOLD" and held["reason"] == "BASE_MISMATCH", "WRONG_BASE"
        )
        check(held["checkpoint"] == first["checkpoint"], "HOLD_ADVANCED")
        write(source, snapshot | {"previous_digest": first["checkpoint"]["digest"]})
        changed = invoke(*step)
        check(changed["state"] == "OBSERVED", "RESUME")
        check(changed["checkpoint"]["revision"] == "two", "WRONG_REVISION")
        check(invoke(*status)["heartbeat"]["state"] == "FRESH", "NO_HEARTBEAT")

        backup = root / "copy.sqlite"
        target = root / "restored" / "state.sqlite3"
        target.parent.mkdir()
        saved = invoke("backup", "--state-dir", state, "--backup-file", backup)
        restore = ("restore", "--backup-file", backup, "--restore-target", target)
        restored = invoke(*restore)
        check(saved["events"] == restored["events"] == 3, "RESTORE_COUNT")
        check(saved["sha256"] == restored["sha256"], "RESTORE_DIGEST")
        digest = hashlib.sha256(target.read_bytes()).digest()
        invoke(*restore, expected=1)
        check(hashlib.sha256(target.read_bytes()).digest() == digest, "OVERWRITE")
        replay = invoke("once", "--state-dir", target.parent, "--inbox", inbox)
        check(
            replay["state"] == "WAITING" and replay["reason"] == "UNCHANGED",
            "RESTORE_REPLAY",
        )
        after = invoke("status", "--state-dir", target.parent)
        check(
            after["event_count"] == 3 and after["checkpoint"] == changed["checkpoint"],
            "RESTORE_CHECKPOINT",
        )

        write(state / "heartbeat.json", {"at_unix": int(time.time()) - 120})
        stale = invoke(*status, expected=3)
        check(stale["heartbeat"]["state"] == "STALE", "NO_STALE_ALARM")
        return {"events": 3, "held": 1, "duplicates": 0, "stale_detected": True}


def malformed_controls(demo, profile):
    """Exercise all three direct decision boundaries without writing to a queue."""
    case = demo["case"]
    check(cli.classify(case | {"additional_note": False}) == "HOLD", "EXTRA_FIELD")
    rows = {k: row | {"id": ""} for k, row in demo["pair"].items()}
    controls = (
        (cli.owner.predict, (demo["history"], case | {"duplicate": 0})),
        (cli.owner.compare, (rows, "", profile)),
    )
    for function, args in controls:
        try:
            function(*args)
        except ValueError:
            continue
        raise CheckFailed("MALFORMED_INPUT_ACCEPTED")
    return 1 + len(controls)


def advice():
    decisions = Counter()
    demo = cli.example(None, "owner-demo.json")
    profile = cli.example(None, "owner.wellmanifest.yaml")
    case = demo["case"]
    samples = (
        (demo, "RECOMMEND_REVIEW"),
        (demo | {"history": []}, "REVIEW_REQUIRED"),
        (demo | {"case": case | {"kind": "material"}}, "REVIEW_REQUIRED"),
        (demo | {"case": case | {"evidence": "missing"}}, "HOLD"),
        (demo | {"case": case | {"duplicate": True}}, "HOLD"),
    )
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for scenario, expected in samples:
            path = write(root / "demo.json", scenario)
            result = invoke("advise", "--scenario", path)
            check(result["source"] == "SYNTHETIC", "UNEXPECTED_SOURCE")
            check(result["advice"] == expected, "DECISION_MISMATCH")
            check(
                result["execution_allowed"] is False and result["dispatch"] is False,
                "ADVICE_GRANTS",
            )
            decisions[result["advice"]] += 1
            if expected != "RECOMMEND_REVIEW":
                check(result["draft"] is None, "UNEXPECTED_DRAFT")
        for flag in DISABLED:
            path = write(root / "profile.json", profile | flag)
            result = invoke("advise", "--manifest", path)
            check(result["reason"] == "DISABLED" and result["advice"] == "HOLD", "STOP")
    return {
        "synthetic_cases": len(samples),
        "malformed_inputs_blocked": malformed_controls(demo, profile),
        "decisions": decisions,
        "disabled_profiles": len(DISABLED),
    }


def cohort():
    profile = cli.example(None, "owner.wellmanifest.yaml")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        data = write(root / "empty.json", [])
        command = ("evaluate-cohort", "--cohort", data)
        result = invoke(*command)
        check(
            result["status"] == "UNKNOWN" and result["counts"]["eligible"] == 0,
            "MISSING_EVIDENCE",
        )
        metrics = result["metrics"]
        check(
            len(metrics) == 6 and all(v is None for v in metrics.values()),
            "UNSUPPORTED_SCORE",
        )
        for flag in DISABLED:
            path = write(root / "profile.json", profile | flag)
            denied = invoke(*command, "--manifest", path, expected=2)
            check(
                denied["status"] == "HOLD" and denied["reason"] == "DISABLED",
                "DISABLED_COHORT",
            )
            check(
                "cohort_digest" not in denied and "metrics" not in denied,
                "DATA_CONSUMED",
            )
    return {
        "eligible": 0,
        "unknown_metrics": len(metrics),
        "disabled_profiles": len(DISABLED),
    }


def timestamp(text):
    return int(datetime.strptime(text, "%Y-%m-%dT%H:%M:%S%z").timestamp())


def resource_summary(m):
    """Validate the observed range and sample count for each reported resource."""
    ranges = m["measured_min_max_bytes"]
    for metric in ("disk_free", "host_available_ram", "process_rss"):
        count = m["metrics_samples"][metric]
        low, high = ranges[metric]["min"], ranges[metric]["max"]
        check(
            type(count) is int
            and 0 < count <= m["sampled_heartbeats"]
            and type(low) is int
            and type(high) is int
            and 0 <= low <= high,
            "RESOURCE_EVIDENCE",
        )
    return {
        "min_free_disk_bytes": ranges["disk_free"]["min"],
        "min_available_ram_bytes": ranges["host_available_ram"]["min"],
        "max_rss_bytes": ranges["process_rss"]["max"],
    }


def review():
    """An optional operator-supplied summary can request review, never authorize it."""
    path = os.environ.get("TWIN_OWNER_MONITOR")
    if path is None:
        return {"observation": "NOT_RUN", "next_action": "COLLECT_EVIDENCE"}
    raw = cli.readsnapshot(Path(path))
    check(raw is not None, "MISSING_MONITOR")
    m = cli.strict_load(raw)
    check(
        isinstance(m, dict) and m["source"] == "systemd_user_isolated_empty_inbox",
        "MONITOR_SOURCE",
    )
    check(
        m["production_gate"] == "HOLD"
        and m["acceptance_granted"] is False
        and m["independent_validation"] == "NOT_RUN"
        and m.get("execution_allowed", False) is False
        and m.get("grants_execution_authority", False) is False
        and m.get("dispatch", False) is False
        and m.get("automatic_promotion", False) is False
        and m["execution_disabled_all"] is True
        and m["empty_inbox_all"] is True,
        "MONITOR_SCOPE",
    )
    for key in (
        "first_observed_at_unix",
        "last_observed_at_unix",
        "covered_seconds",
        "monotonic_elapsed_s",
        "sampled_heartbeats",
        "maximum_gap_s",
        "latest_heartbeat_age_s",
        "service_checks",
        "alerts",
        "stale_alarms",
        "late_intervals",
        "restarts_max",
        "target_seconds",
        "expected_interval_s",
        "alarm_after_s",
        "late_after_s",
    ):
        check(type(m[key]) is int and m[key] >= 0, "INVALID_COUNTER")
    check(
        m["target_seconds"] == 86400
        and m["expected_interval_s"] == 30
        and m["alarm_after_s"] == 90
        and m["late_after_s"] == 45,
        "MONITOR_POLICY",
    )
    start, end = m["first_observed_at_unix"], m["last_observed_at_unix"]
    checked = timestamp(m["checked_utc"])
    now = int(time.time())
    check(
        timestamp(m["started_utc"]) == start
        and timestamp(m["target_utc"]) == start + m["target_seconds"]
        and end - start == m["covered_seconds"]
        and end <= checked <= now
        and m["latest_heartbeat_age_s"] == checked - end,
        "MONITOR_CLOCK",
    )
    check(
        m["same_systemd_invocation"] is True
        and m["service_checks"] > 0
        and m["alerts"]
        == m["stale_alarms"]
        == m["late_intervals"]
        == m["restarts_max"]
        == 0
        and m["current_problems"] == []
        and checked - end <= 90,
        "INVESTIGATE_ALERT",
    )
    beats, gap = m["sampled_heartbeats"], m["maximum_gap_s"]
    check(
        beats > 1 and 0 < gap <= 45 and beats - 1 <= end - start <= gap * (beats - 1),
        "MONITOR_GAPS",
    )
    if m["status"] == "IN_PROGRESS":
        check(now - end <= 90, "STALE_MONITOR")
        action = "CONTINUE_OBSERVATION"
    else:
        check(
            m["status"] == "PASS"
            and min(end - start, m["monotonic_elapsed_s"]) >= 86400,
            "INCOMPLETE_OBSERVATION",
        )
        action = "REQUEST_INDEPENDENT_REVIEW"
    return {
        "observation": m["status"],
        "next_action": action,
        "covered_seconds": end - start,
        "samples": beats,
        "max_gap_s": gap,
        "monitor_sha256": cli.hashbytes(raw),
        **resource_summary(m),
    }


PROBES = {
    "operations": operations,
    "advice": advice,
    "cohort": cohort,
    "review": review,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe", choices=PROBES)
    args = parser.parse_args()
    guard = {
        "execution_allowed": False,
        "acceptance_granted": False,
        "production_gate": "HOLD",
    }
    try:
        result = PROBES[args.probe]()
    except (
        CheckFailed,
        KeyError,
        TypeError,
        ValueError,
        OSError,
        RecursionError,
        OverflowError,
    ) as exc:
        reason = str(exc) if isinstance(exc, CheckFailed) else "INVALID_INPUT"
        print(cli.canon(guard | {"failed": args.probe, "reason": reason}))
        return 1
    print(cli.canon(guard | result | {"verified": args.probe}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
