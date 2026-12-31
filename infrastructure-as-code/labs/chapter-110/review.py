"""Synthetic release review. No credentials, live attestations or cloud actions."""
import hashlib
import json
import sys
from pathlib import Path
from platform_acceptance import WEIGHTS, PlatformAcceptance, assess

# In production load these independently of any request or plan submitter.
CATALOG = {
    "orders": ("aws", True, "orders-v3"),
    "billing": ("azure", False, "billing-v5"),
    "search": ("gcp", False, "search-v2"),
}
REVIEWERS = {"security": "alex", "sre": "blair", "dbre": "casey"}
NOW = 1200  # simulated minutes since the start of this exercise


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def keys(obj, expected):
    if type(obj) is not dict or set(obj) != set(expected):
        raise ValueError("missing or unexpected fields")


def review(target, packet):
    cloud, database, plan = CATALOG[target]
    keys(packet, ("report", "approvals"))
    report = packet["report"]
    keys(report, ("target", "cloud", "environment", "plan", "database", "minute",
                  "checks", "requester", "budget_available", "telemetry_complete"))
    checks = report["checks"]
    keys(checks, WEIGHTS)
    for name in ("database", "budget_available", "telemetry_complete"):
        if type(report[name]) is not bool:
            raise ValueError(name)
    minute = report["minute"]
    if type(minute) is not int:
        raise ValueError("minute")
    reasons = []
    if (report["target"], report["cloud"], report["environment"], report["database"],
        report["plan"], report["requester"]) != (
            target, cloud, "stage", database, digest(plan), target + "-ci"):
        reasons.append("scope_or_plan")
    if not 0 <= NOW - minute <= 5:
        reasons.append("report_age")
    for name in ("budget_available", "telemetry_complete"):
        if not report[name]:
            reasons.append(name)
    for name in ("incident_rehearsed", "golden_path_versioned"):
        if not checks[name]:
            reasons.append(name)
    approvals = packet["approvals"]
    roles = ["security", "sre"] + (["dbre"] if database else [])
    if type(approvals) is not dict or set(approvals) - set(REVIEWERS):
        raise ValueError("invalid approval set")
    if set(approvals) - set(roles):
        reasons.append("unexpected_approval_role")
    signed = {}
    fingerprint = digest(report)
    for role in roles:
        record = approvals.get(role)
        signed[role + "_signed"] = record == {
            "reviewer": REVIEWERS[role], "report": fingerprint, "decision": "approve"
        }
    signed.setdefault("dbre_signed", False)
    result = assess(PlatformAcceptance(platform=target, database_in_scope=database,
                                       **checks, **signed))
    result["scorecard_decision"] = result["decision"]
    result["release_blockers"] = reasons
    if reasons:
        result["decision"] = "NO_GO"
    return result


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def main(args):
    if len(args) != 2 or args[0] not in CATALOG:
        print("usage: review.py orders|billing|search packet.json", file=sys.stderr)
        return 2
    try:
        packet = json.loads(Path(args[1]).read_text(encoding="utf-8"), object_pairs_hook=unique)
        result = review(args[0], packet)
    except (OSError, ValueError, TypeError, RecursionError):
        print("Invalid evidence", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0 if result["decision"] == "REVIEW_READY" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
