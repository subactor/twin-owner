"""Offline advisory profile. No identity tokens, dispatch, or policy updates."""

import re
from collections import Counter

FIELDS = {"minutes", "risk", "cost", "quality"}
DECISIONS = ("RECOMMEND_REVIEW", "HOLD", "REVIEW_REQUIRED")


def require(ok):
    if not ok:
        raise ValueError("invalid input")


def exact(obj, fields):
    require(type(obj) is dict and obj.keys() == set(fields))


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


def within(x, limits):
    exact(x, FIELDS)
    require(all(type(v) is int and 0 <= v <= 10**9 for v in x.values()))
    require(max(x["quality"], x["risk"]) <= 100)
    return x["quality"] >= limits["min_quality"] and all(
        x[k] <= limits[k] for k in ("minutes", "cost", "risk")
    )


def compare(pair, case_id, m):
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
    seen = {case["id"]}
    counts = Counter()
    for row in history:
        exact(row, ("id", "context", "decision", "confirmed"))
        require(re.fullmatch("C[0-9]{6}", row["id"]) and row["id"] not in seen)
        seen.add(row["id"])
        require(row["context"] in ("routine", "unknown", "material"))
        require(row["decision"] in DECISIONS and type(row["confirmed"]) is bool)
        if row["confirmed"] and row["context"] == case["kind"]:
            counts[row["decision"]] += 1
    n = sum(counts.values())
    label = next((k for k in counts if n >= 3 and 2 * counts[k] > n), "ABSTAIN")
    return {"support": n, "counts": dict(counts), "prediction": label}


def advise(m, request, classify):
    check_manifest(m)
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
    if m["revoked"] or m["stopped"] or m["level"] == "L0":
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
    exact(
        case,
        [
            "id",
            "criteria",
            "scope",
            "approval",
            "evidence",
            "version",
            "duplicate",
            "compatibility",
            "kind",
        ],
    )
    require(re.fullmatch("C[0-9]{6}", case["id"]))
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
