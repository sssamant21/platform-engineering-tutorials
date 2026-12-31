"""Local evidence review. Inputs are synthetic and cannot authorize execution."""
import hashlib
import json
import sys
from pathlib import Path
from acceptance_gate import CATALOG, WEIGHTS, Evidence, assess

REVIEWERS = {"security": "jo", "sre": "sam", "dbre": "dana"}
# Change-specific independent training records, in simulated minutes.
REGISTRY = {"CHG-115": ("evt-1", "alice", "plan-v3"),
            "CHG-116": ("evt-2", "lee", "runner-manifest-v2")}
NOW = 120
GUARDS = {"retry_budget_respected", "kill_switch_clear", "approval_fresh_at_dispatch",
          "no_unauthorized_effect", "ai_isolated", "exceptions_closed", "risk_reviewed"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(report):
    return digest(json.dumps(report, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode())


def exact(obj, names):
    if type(obj) is not dict or set(obj) != set(names):
        raise ValueError("unexpected or missing fields")


def review(target, packet):
    _, resource, action, database = CATALOG[target]
    event, requester, artifact = REGISTRY[target]
    exact(packet, {"report", "reviews"})
    report = packet["report"]
    exact(report, {"change_id", "tenant", "resource", "action", "environment", "event",
                   "requester", "policy", "artifact_digest", "database_in_scope",
                   "minute", "controls", "guards", "advisory", "unsafe_ai_instruction_detected"})
    exact(report["controls"], WEIGHTS)
    exact(report["guards"], GUARDS)
    if type(report["minute"]) is not int or any(type(v) is not bool for v in report["guards"].values()):
        raise ValueError("invalid clock or guard")
    if report["change_id"] != target:
        raise ValueError("wrong change packet")
    expected = dict(resource=resource, action=action, event=event, requester=requester,
                    policy="guardrails-v3", artifact_digest=digest(artifact.encode()))
    blockers = [k for k, v in expected.items() if report[k] != v]
    if not 0 <= NOW - report["minute"] <= 5:
        blockers.append("report_age")
    blockers.extend(sorted(k for k, ok in report["guards"].items() if not ok))
    # No unstructured model text or instructions enter the decision interface.
    advisory = report["advisory"]
    if advisory is not None and advisory != {"finding": "review_required", "event": event}:
        blockers.append("advisory_schema")
    roles = {"sre", "security"} | ({"dbre"} if database else set())
    reviews = packet["reviews"]
    if type(reviews) is not dict or set(reviews) - roles:
        raise ValueError("unexpected role")
    approved = {}
    binding = fingerprint(report)
    for role in roles:
        record = reviews.get(role)
        ok = False
        if record is not None:
            exact(record, {"subject", "reviewer", "issued", "expires", "revoked", "decision"})
            start, end = record["issued"], record["expires"]
            ok = (type(start) is int and type(end) is int and report["minute"] <= start <= NOW < end
                  and end - start <= 15 and record["reviewer"] == REVIEWERS[role]
                  and record["reviewer"] != requester and record["revoked"] is False
                  and record["decision"] == "approve" and record["subject"] == binding)
        approved[role + "_approved"] = ok
    approved.setdefault("dbre_approved", False)
    e = Evidence(change_id=target, tenant=report["tenant"], environment=report["environment"],
                 database_in_scope=report["database_in_scope"],
                 unsafe_ai_instruction_detected=report["unsafe_ai_instruction_detected"],
                 **report["controls"], **approved)
    result = assess(e)
    result["failed_controls"].extend(blockers)
    if blockers:
        result["decision"] = "NO_GO"
    return result


def unique(pairs):
    result = dict(pairs)
    if len(pairs) != len(result):
        raise ValueError("duplicate key")
    return result


def main(args):
    if len(args) != 2 or args[0] not in CATALOG:
        print("usage: review.py CHG-115|CHG-116 packet.json", file=sys.stderr)
        return 2
    try:
        packet = json.loads(Path(args[1]).read_text(encoding="utf-8"), object_pairs_hook=unique)
        result = review(args[0], packet)
    except (ValueError, OSError, TypeError, RecursionError):
        print("Invalid review packet", file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0 if result["decision"] == "REVIEW_READY" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
