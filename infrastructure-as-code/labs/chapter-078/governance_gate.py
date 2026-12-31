"""Strict synthetic review contract. No native API parsing or signature checks."""

import hashlib, json, sys
from pathlib import Path

BUNDLE = Path(__file__).resolve().parent / "fixtures/review.json"
POLICY = {
    "schema_version": 1,
    "allowed_environment": "lab",
    "required_tools": ["pulumi", "cloudformation", "bicep"],
    "targets": {
        "pulumi": "offline-dev-stack",
        "cloudformation": "offline-aws-stack",
        "bicep": "offline-azure-subscription",
    },
    "required_controls": [
        "signed_source",
        "pinned_toolchain",
        "oidc_scoped",
        "least_privilege",
        "preview_reviewed",
        "policy_enforced",
        "approval_signed",
        "preview_digest_verified",
        "commit_binding_verified",
        "target_binding_verified",
        "no_destroy",
        "no_stateful_replacement",
        "state_backup_verified",
        "db_backup_verified",
        "restore_rehearsed",
        "dbre_approved",
        "canary_approved",
        "slo_healthy",
        "audit_enabled",
        "gitops_ownership_reviewed",
    ],
    "require_exact_controls": True,
}
EXPECTED = {
    "commit": "0123456789abcdef0123456789abcdef01234567",
    "ticket": "CHG-078-LAB",
    "environment": "lab",
    "previews": {
        "pulumi": {
            "target": "offline-dev-stack",
            "operation": "create",
            "resource": "demo",
            "unknowns": [],
        },
        "cloudformation": {
            "target": "offline-aws-stack",
            "change_set": "lab-change-01",
            "status": "CREATE_COMPLETE",
            "execution_status": "AVAILABLE",
            "action": "Modify",
            "resource": "AppLogs",
            "replacement": "False",
            "more_pages": False,
        },
        "bicep": {
            "target": "offline-azure-subscription",
            "group": "lab-rg",
            "resource": "lab078-logs",
            "change_type": "Modify",
            "diagnostics": [],
        },
    },
}


def unique(pairs):
    result = {}
    for key, v in pairs:
        if key in result:
            raise ValueError("duplicate field")
        result[key] = v
    return result


def invalid(value):
    raise ValueError("invalid constant")


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)


def same(left, right):
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def validate(e, p, bundle=BUNDLE):
    if not isinstance(e, dict) or not isinstance(p, dict):
        return ["expected objects"]
    if not same(p, POLICY):
        return ["policy baseline mismatch"]
    errors = []
    metadata = dict(
        schema_version=1,
        environment="lab",
        owner="sre-dbre",
        commit=EXPECTED["commit"],
        ticket=EXPECTED["ticket"],
        tools=POLICY["required_tools"],
        targets=POLICY["targets"],
    )
    if set(e) != set(metadata) | {"controls", "preview_digest"}:
        errors.append("unexpected evidence fields")
    for key, want in metadata.items():
        if not same(e.get(key), want):
            errors.append("invalid " + key)
    controls = e.get("controls")
    if not isinstance(controls, dict) or set(controls) != set(
        POLICY["required_controls"]
    ):
        errors.append("control set mismatch")
    else:
        errors.extend("missing " + key for key, v in controls.items() if v is not True)
    try:
        raw = bundle.read_bytes()
        actual = parse(raw)
    except (ValueError, OSError, RecursionError):
        return errors + ["unreadable bundle"]
    if e.get("preview_digest") != "sha256:" + hashlib.sha256(raw).hexdigest():
        errors.append("digest mismatch")
    if not isinstance(actual, dict) or set(actual) != set(EXPECTED):
        return errors + ["invalid bundle fields"]
    for key in ("commit", "ticket", "environment"):
        if actual[key] != metadata[key]:
            errors.append("bundle " + key + " mismatch")
    rows = actual["previews"]
    if not isinstance(rows, dict) or set(rows) != set(POLICY["required_tools"]):
        return errors + ["incomplete tool set"]
    for tool, expected in EXPECTED["previews"].items():
        if not same(rows[tool], expected):
            errors.append("unreviewed " + tool + " preview")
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
    print("PASS synthetic three-tool review")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
