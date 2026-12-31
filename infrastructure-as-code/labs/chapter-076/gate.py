"""Offline declared-evidence gate with no cloud API or real approval verification."""

import hashlib
import json
import re
import sys
from pathlib import Path

STAGES = (
    "lint",
    "unit",
    "security",
    "plan",
    "approval",
    "backup",
    "canary",
    "slo",
    "audit_ready",
    "promote",
    "audit",
)
REQUIRED = (
    "source_signed",
    "runner_pinned",
    "oidc_scoped",
    "least_privilege",
    "plan_fresh",
    "policy_passed",
    "state_locked",
    "backup_verified",
    "restore_tested",
    "dbre_approved",
    "slo_healthy",
    "audit_recorded",
    "no_destructive_changes",
)
TARGETS = {
    "environment": "lab",
    "stack": "dev",
    "cloud_account": "offline-sandbox",
    "backend": "local-fixture",
}

PLAN = Path(__file__).resolve().parent / "fixtures/plan.json"


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate field")
        result[key] = value
    return result


def invalid(value):
    raise ValueError("nonstandard constant")


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)


def validate(e, p, plan=PLAN):
    if not isinstance(e, dict) or not isinstance(p, dict):
        return ["expected objects"]
    if p != {
        "required_controls": list(REQUIRED),
        "stages": list(STAGES),
        "targets": TARGETS,
    }:
        return ["policy baseline mismatch"]
    errors = []
    if set(e) != set(TARGETS) | {
        "owner",
        "change_ticket",
        "commit_sha",
        "plan_digest",
        "controls",
        "stages",
    }:
        errors.append("unexpected or missing fields")
    if any(e.get(k) != v for k, v in TARGETS.items()):
        errors.append("wrong target")
    if e.get("owner") != "sre-dbre" or e.get("change_ticket") != "CHG-076-TEST":
        errors.append("wrong lab owner or ticket")
    controls = e.get("controls")
    if not isinstance(controls, dict) or set(controls) != set(REQUIRED):
        errors.append("control set mismatch")
    else:
        errors.extend("failed " + k for k in REQUIRED if controls[k] is not True)
    if e.get("stages") != list(STAGES):
        errors.append("stage mismatch")
    commit = e.get("commit_sha")
    if not isinstance(commit, str) or not re.fullmatch("[a-f0-9]{40}", commit):
        errors.append("invalid lab revision")
    try:
        raw = plan.read_bytes()
        proposal = parse(raw)
    except (OSError, ValueError, RecursionError):
        return errors + ["unreadable proposal"]
    if e.get("plan_digest") != "sha256:" + hashlib.sha256(raw).hexdigest():
        errors.append("plan digest mismatch")
    if proposal != {
        "target": TARGETS,
        "commit_sha": commit,
        "changes": [{"resource": "lab/network", "action": "update"}],
    }:
        errors.append("unapproved lab proposal")
    return errors


def main(args):
    if len(args) != 2:
        return 2
    try:
        errors = validate(*(parse(Path(x).read_bytes()) for x in args))
    except (OSError, ValueError, RecursionError):
        print("Invalid input", file=sys.stderr)
        return 2
    if errors:
        print("DENY", ", ".join(errors))
        return 1
    print("PASS synthetic evidence and plan")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
