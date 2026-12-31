"""Strict synthetic evidence checks. Native artifacts use native.py."""

import hashlib, json, sys
from pathlib import Path

BASELINE = {
    "schema_version": 1,
    "expected": {
        "environment": "lab",
        "workspace": "lab",
        "cloud_account": "offline-sandbox",
        "backend": "local-fixture",
        "tool": "opentofu",
        "commit": "0123456789abcdef0123456789abcdef01234567",
    },
    "required_controls": [
        "signed_source",
        "pinned_toolchain",
        "oidc_scoped",
        "backend_encrypted",
        "backend_versioned",
        "lock_enabled",
        "init_readonly",
        "plan_exitcode_checked",
        "plan_artifact_encrypted",
        "plan_digest_verified",
        "commit_binding_verified",
        "target_binding_verified",
        "policy_approved",
        "change_approved",
        "separation_of_duties",
        "freshness_verified",
        "no_destroy",
        "no_stateful_replace",
        "backup_verified",
        "restore_tested",
        "dbre_approved",
        "canary_healthy",
        "slo_healthy",
        "audit_recorded",
    ],
    "require_exact_controls": True,
}
PROPOSAL = Path(__file__).resolve().parent / "fixtures/proposal.json"


def unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("duplicate key")
        result[k] = v
    return result


def invalid(value):
    raise ValueError("nonstandard constant")


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)


def validate(e, p, proposal=PROPOSAL):
    if not isinstance(e, dict) or not isinstance(p, dict):
        return ["invalid documents"]
    if json.dumps(p, sort_keys=True) != json.dumps(BASELINE, sort_keys=True):
        return ["policy baseline mismatch"]
    expected = BASELINE["expected"]
    required = BASELINE["required_controls"]
    errors = []
    if set(e) != set(expected) | {
        "schema_version",
        "ticket",
        "plan_sha256",
        "controls",
    }:
        errors.append("unexpected evidence fields")
    if type(e.get("schema_version")) is not int or e["schema_version"] != 1:
        errors.append("schema mismatch")
    if e.get("ticket") != "CHG-077-LAB":
        errors.append("wrong lab ticket")
    for k, v in expected.items():
        if e.get(k) != v:
            errors.append("wrong " + k)
    controls = e.get("controls")
    if not isinstance(controls, dict) or set(controls) != set(required):
        errors.append("control set mismatch")
    else:
        errors.extend("unverified " + k for k in required if controls[k] is not True)
    try:
        raw = proposal.read_bytes()
        doc = parse(raw)
    except (OSError, ValueError, RecursionError):
        return errors + ["unreadable proposal"]
    if e.get("plan_sha256") != "sha256:" + hashlib.sha256(raw).hexdigest():
        errors.append("proposal digest mismatch")
    if doc != dict(expected, resource="terraform_data.metadata", actions=["create"]):
        errors.append("unexpected proposal")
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
    print("PASS synthetic evidence and proposal")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
