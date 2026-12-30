"""Offline advisory profile. No identity tokens, dispatch, or policy updates."""

import hashlib
import json
import re
from collections import Counter

FIELDS = {"minutes", "risk", "cost", "quality"}
CASE_TEXT_FIELDS = frozenset(
    {"criteria", "scope", "approval", "evidence", "version", "compatibility"}
)
CASE_FIELDS = CASE_TEXT_FIELDS | {"duplicate", "kind"}
DECISIONS = ("RECOMMEND_REVIEW", "HOLD", "REVIEW_REQUIRED")
COHORT_SCHEMA = "twin-owner.cohort-evaluation/v1"
COHORT_AUTHORITY = "observation_only_no_execution_grant"
EVIDENCE_MODES = ("synthetic", "imported_unverified", "independent_verified")
COHORT_RESULT_FIELDS = {"minutes", "risk", "cost", "quality", "rework"}


def require(ok):
    if not ok:
        raise ValueError("invalid input")


def exact(obj, fields):
    require(type(obj) is dict and obj.keys() == set(fields))


def valid_case_fields(case):
    """Both case shapes are closed. Classification and prediction require different fields."""
    return (
        isinstance(case, dict)
        and case.keys() <= CASE_FIELDS | {"id"}
        and case.get("kind") in ("routine", "material", "unknown")
        and all(isinstance(case[key], str) for key in CASE_TEXT_FIELDS & case.keys())
        and ("duplicate" not in case or type(case["duplicate"]) is bool)
        and ("id" not in case or (isinstance(case["id"], str) and bool(case["id"])))
    )


def valid_prediction_id(value):
    return isinstance(value, str) and re.fullmatch("C[0-9]{6}", value) is not None


def token(s):
    require(isinstance(s, str) and re.fullmatch("[a-z][a-z0-9-]{0,47}", s))


def check_manifest(m):
    exact(
        m,
        [
            "spec",
            "identity",
            "capability",
            "level",
            "revoked",
            "stopped",
            "authority",
            "knowledge",
            "goal",
            "limits",
            "weights",
        ],
    )
    require(m["spec"] == "digitaltwin-run/owner@0.6-draft" and m["authority"] == "NONE")
    require(m["level"] in ("L0", "L1", "L2"))
    require(all(type(m[k]) is bool for k in ("revoked", "stopped")))
    require(type(m["knowledge"]) is list and 0 < len(m["knowledge"]) <= 100)
    for name in [m["identity"], m["capability"], m["goal"], *m["knowledge"]]:
        token(name)
    limits = m["limits"]
    exact(limits, ("minutes", "risk", "cost", "min_quality"))
    require(all(type(v) is int and 0 < v <= 10**9 for v in limits.values()))
    require(max(limits["risk"], limits["min_quality"]) <= 100)
    exact(m["weights"], FIELDS)
    require(all(type(v) is int and v > 0 for v in m["weights"].values()))
    require(sum(m["weights"].values()) == 100)


def profile_disabled(m):
    """Validate the profile before allowing any operation to consume its inputs."""
    check_manifest(m)
    return m["revoked"] or m["stopped"] or m["level"] == "L0"


def within(x, limits):
    exact(x, FIELDS)
    require(all(type(v) is int and 0 <= v <= 10**9 for v in x.values()))
    require(max(x["quality"], x["risk"]) <= 100)
    return x["quality"] >= limits["min_quality"] and all(
        x[k] <= limits[k] for k in ("minutes", "cost", "risk")
    )


def compare(pair, case_id, m):
    require(not profile_disabled(m))
    require(isinstance(case_id, str) and bool(case_id))
    if pair is None:
        return {"status": "NOT_RUN", "ODT_score": None}
    exact(pair, ("owner", "twin"))
    values = {}
    for actor in ("owner", "twin"):
        row = pair[actor]
        exact(row, ("id", "accepted", "independent", "policy_ok", "result"))
        x = row["result"]
        if (
            row["id"] != case_id
            or not within(x, m["limits"])
            or not all(row[k] is True for k in ("accepted", "independent", "policy_ok"))
        ):
            return {"status": "INELIGIBLE", "ODT_score": None}
        w = m["weights"]
        values[actor] = w["quality"] * x["quality"] / 100 + sum(
            w[k] * (1 - x[k] / m["limits"][k]) for k in ("minutes", "cost", "risk")
        )
    return {
        "status": "SYNTHETIC_PAIR",
        "utility": values,
        "ODT_score": values["twin"] / values["owner"] if values["owner"] > 0 else None,
    }


def predict(history, case):
    require(type(history) is list and len(history) <= 1000)
    require(valid_case_fields(case) and valid_prediction_id(case.get("id")))
    seen = {case["id"]}
    counts = Counter()
    for row in history:
        exact(row, ("id", "context", "decision", "confirmed"))
        require(valid_prediction_id(row["id"]) and row["id"] not in seen)
        seen.add(row["id"])
        require(row["context"] in ("routine", "unknown", "material"))
        require(row["decision"] in DECISIONS and type(row["confirmed"]) is bool)
        if row["confirmed"] and row["context"] == case["kind"]:
            counts[row["decision"]] += 1
    n = sum(counts.values())
    label = next((k for k in counts if n >= 3 and 2 * counts[k] > n), "ABSTAIN")
    return {"support": n, "counts": dict(counts), "prediction": label}


def advise(m, request, classify):
    out = {
        "source": "SYNTHETIC",
        "authority": "NONE",
        "production_gate": "HOLD",
        "execution_allowed": False,
        "acceptance_granted": False,
        "dispatch": False,
        "draft": None,
        "advice": "HOLD",
        "comparison": {"status": "NOT_RUN", "ODT_score": None},
    }
    if profile_disabled(m):
        return out | {"reason": "DISABLED"}
    exact(
        request,
        ["source", "uri", "knowledge", "goal", "case", "estimate", "history", "pair"],
    )
    require(request["source"] == "SYNTHETIC")
    uri = f"owner://{m['identity']}/{m['capability']}"
    if (
        request["uri"] != uri
        or request["knowledge"] not in m["knowledge"]
        or request["goal"] != m["goal"]
    ):
        return out | {"reason": "SCOPE_OR_KNOWLEDGE"}
    case = request["case"]
    exact(case, CASE_FIELDS | {"id"})
    require(valid_prediction_id(case["id"]))
    if not within(request["estimate"], m["limits"]):
        return out | {"reason": "OUTSIDE_LIMITS"}
    baseline = classify(case)
    out.update(predict(request["history"], case))
    out.update(baseline=baseline, reason="BASELINE", advice=baseline)
    if baseline == "RECOMMEND_REVIEW":
        if out["prediction"] != baseline:
            out.update(advice="REVIEW_REQUIRED", reason="UNCERTAIN_OR_CONFLICT")
        elif m["level"] == "L2":
            out["draft"] = {
                "uri": uri,
                "case": case["id"],
                "goal": m["goal"],
                "target": "Planfile",
                "requires_human_review": True,
                "scope": "SYNTHETIC_PREVIEW_ONLY",
            }
    # Outcome labels are consulted only after fixing the recommendation.
    out["comparison"] = compare(request["pair"], case["id"], m)
    comparison = out["comparison"]
    if comparison["status"] == "INELIGIBLE":
        out["learning"] = "CHECK_EVIDENCE_OR_LIMITS"
    elif comparison["ODT_score"] is None:
        out["learning"] = "WAIT_FOR_PAIRED_OUTCOMES"
    elif comparison["ODT_score"] <= 1:
        out["learning"] = "REVIEW_UNDERPERFORMANCE"
    else:
        out["learning"] = "REPLICATE_ON_HOLDOUT"
    out["automatic_promotion"] = False
    return out


def _check_cohort_result(x, limits):
    exact(x, COHORT_RESULT_FIELDS)
    require(all(type(v) is int and 0 <= v <= 10**9 for v in x.values()))
    require(max(x["quality"], x["risk"]) <= 100)
    return x["quality"] >= limits["min_quality"] and all(
        x[k] <= limits[k] for k in ("minutes", "cost", "risk")
    )


def _utility(x, m):
    w = m["weights"]
    return w["quality"] * x["quality"] / 100 + sum(
        w[k] * (1 - x[k] / m["limits"][k]) for k in ("minutes", "cost", "risk")
    )


def evaluate_cohort(pairs, m):
    """Evaluate a retrospective cohort across the six G14/G22 metrics fail-closed.

    Only ``independent_verified`` pairs where both owner and twin rows match
    ``case_id``, stay within manifest limits, and carry ``accepted=True``,
    ``independent=True``, and ``policy_ok=True`` contribute to measured metrics.
    """
    require(not profile_disabled(m))
    require(type(pairs) is list and len(pairs) <= 1000)

    seen = set()
    eligible_pairs = []
    synthetic_count = 0
    unverified_count = 0
    ineligible_count = 0

    for item in pairs:
        exact(item, ("case_id", "evidence_mode", "owner", "twin"))
        case_id = item["case_id"]
        require(
            isinstance(case_id, str)
            and re.fullmatch("C[0-9]{6}", case_id)
            and case_id not in seen
        )
        seen.add(case_id)
        mode = item["evidence_mode"]
        require(mode in EVIDENCE_MODES)

        in_limits = {}
        for actor in ("owner", "twin"):
            row = item[actor]
            exact(
                row,
                ("id", "accepted", "independent", "policy_ok", "decision", "result"),
            )
            require(isinstance(row["id"], str) and bool(row["id"]))
            require(
                all(
                    type(row[k]) is bool
                    for k in ("accepted", "independent", "policy_ok")
                )
            )
            require(row["decision"] is None or row["decision"] in DECISIONS)
            in_limits[actor] = _check_cohort_result(row["result"], m["limits"])

        if mode == "synthetic":
            synthetic_count += 1
        elif mode == "imported_unverified":
            unverified_count += 1
        else:
            owner_row = item["owner"]
            twin_row = item["twin"]
            ok_owner = (
                owner_row["id"] == case_id
                and in_limits["owner"]
                and owner_row["accepted"] is True
                and owner_row["independent"] is True
                and owner_row["policy_ok"] is True
            )
            ok_twin = (
                twin_row["id"] == case_id
                and in_limits["twin"]
                and twin_row["accepted"] is True
                and twin_row["independent"] is True
                and twin_row["policy_ok"] is True
            )
            if ok_owner and ok_twin:
                eligible_pairs.append((owner_row, twin_row))
            else:
                ineligible_count += 1

    total = len(pairs)
    eligible = len(eligible_pairs)

    if eligible > 0:
        status = "MEASURED_ADVISORY"
        o_res = [o["result"] for o, _ in eligible_pairs]
        t_res = [t["result"] for _, t in eligible_pairs]
        odt_values = []
        decision_pairs = []
        for o_row, t_row in eligible_pairs:
            u_owner = _utility(o_row["result"], m)
            u_twin = _utility(t_row["result"], m)
            if u_owner > 0:
                odt_values.append(u_twin / u_owner)
            if o_row["decision"] is not None and t_row["decision"] is not None:
                decision_pairs.append(o_row["decision"] == t_row["decision"])
        metrics = {
            "quality_delta": sum(
                t["quality"] - o["quality"] for o, t in zip(o_res, t_res)
            )
            / eligible,
            "cost_delta": sum(t["cost"] - o["cost"] for o, t in zip(o_res, t_res))
            / eligible,
            "owner_minutes_saved": sum(
                o["minutes"] - t["minutes"] for o, t in zip(o_res, t_res)
            )
            / eligible,
            "rework_delta": sum(t["rework"] - o["rework"] for o, t in zip(o_res, t_res))
            / eligible,
            "risk_delta": sum(t["risk"] - o["risk"] for o, t in zip(o_res, t_res))
            / eligible,
            "odt_score_mean": (sum(odt_values) / len(odt_values))
            if odt_values
            else None,
        }
        agreement_rate = (
            (sum(decision_pairs) / len(decision_pairs)) if decision_pairs else None
        )
    else:
        if total == 0:
            status = "UNKNOWN"
        elif synthetic_count == total:
            status = "SYNTHETIC_ONLY"
        elif unverified_count > 0 and ineligible_count == 0:
            status = "UNVERIFIED"
        else:
            status = "UNKNOWN"
        metrics = {
            "quality_delta": None,
            "cost_delta": None,
            "owner_minutes_saved": None,
            "rework_delta": None,
            "risk_delta": None,
            "odt_score_mean": None,
        }
        agreement_rate = None

    body = {
        "schema": COHORT_SCHEMA,
        "authority": COHORT_AUTHORITY,
        "production_gate": "HOLD",
        "execution_allowed": False,
        "grants_execution_authority": False,
        "acceptance_granted": False,
        "automatic_promotion": False,
        "status": status,
        "counts": {
            "total": total,
            "eligible": eligible,
            "synthetic": synthetic_count,
            "unverified": unverified_count,
            "ineligible": ineligible_count,
        },
        "metrics": metrics,
        "agreement_rate": agreement_rate,
    }
    digest = hashlib.sha256(
        json.dumps(
            body,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()
    return {**body, "evaluation_digest": f"sha256:{digest}"}
