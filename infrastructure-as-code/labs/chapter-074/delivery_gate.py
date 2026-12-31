"""Check synthetic evidence against the fixed chapter contract."""

import hashlib, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASELINE = {
    "allowed_environments": ["lab"],
    "required_labels": ["environment", "managed-by", "owner"],
    "required_controls": {
        "architecture": [
            "stack_identity_verified",
            "backend_verified",
            "provider_target_verified",
            "automation_api_reviewed",
            "operation_lock_reviewed",
        ],
        "security": [
            "oidc_federation_reviewed",
            "least_privilege",
            "signed_source",
            "dependencies_pinned",
            "no_plaintext_secrets",
        ],
        "delivery": [
            "preview_reviewed",
            "policy_reviewed",
            "approval_signed",
            "canary_approved",
            "slo_healthy",
        ],
        "dbre": [
            "backup_verified",
            "restore_rehearsed",
            "dbre_approved",
            "stateful_replacement_denied",
            "quorum_reviewed",
        ],
        "governance": [
            "change_ticket_verified",
            "audit_enabled",
            "cost_reviewed",
            "rollback_documented",
            "concurrency_bounded",
        ],
    },
    "forbidden_controls": {"delivery": ["destructive_action"]},
    "require_ticket": True,
    "deny_prod_targets": True,
    "require_preview": True,
    "require_policy": True,
    "require_approval": True,
    "require_backup": True,
    "require_canary": True,
    "require_slo": True,
}
IDENTITY = {
    "environment": "lab",
    "stack": "dev",
    "project": "iac-ch074-pulumi",
    "backend": "local-file-simulation",
    "provider_target": "offline-local",
    "owner": "platform-sre-dbre",
    "change_ticket": "LAB-PULUMI-074",
    "labels": {
        "environment": "lab",
        "managed-by": "pulumi",
        "owner": "platform-sre-dbre",
    },
}
SOURCES = {
    "Pulumi.yaml": "69f2b9aeecf6a40e97b57b14edc58963a33e5bed6b28812b4e06af4954f4a5fa",
    "__main__.py": "50909d10caea1be8e2c6e213985bdd93f4fcb41d6f45001bfb111eb0acb30496",
    "requirements.txt": "341ee51b9f0e810e3b92e772fb20ec456d6e5247140b715638c33811452682a5",
    "pipeline_sim.py": "5621d82a8e8d65bc7d433c9ba197ff5af2c329fb17a9691d603f557df128b5e2",
    "automation_preview.py": "d6856f46a4b63b3e077637d412a99584cde4e809c2064e8d5edac4acb7b2a4fe",
    "policy/PulumiPolicy.yaml": "a63f991b2e9704f6c9fc9324b4d14c6fc2ab38fbcba39c8dd5a5594fc403d9a7",
    "policy/__main__.py": "015371dca2e8095988a90d4ece2d0c88158cb1c99f5e3d44f4cba2cd22efef8d",
}


def unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("duplicate field")
        result[k] = v
    return result


def invalid(value):
    raise ValueError("nonstandard constant")


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)


def validate(manifest, policy, root=ROOT):
    if not isinstance(manifest, dict) or not isinstance(policy, dict):
        return ["expected objects"]
    if json.dumps(policy, sort_keys=True) != json.dumps(BASELINE, sort_keys=True):
        return ["policy differs from reviewed baseline"]
    for name, digest in SOURCES.items():
        path = root / name
        try:
            if (
                path.resolve() != path.absolute()
                or not path.is_file()
                or hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                != digest
            ):
                return ["source mismatch " + name]
        except (OSError, RuntimeError):
            return ["invalid source " + name]
    issues = []
    controls = BASELINE["required_controls"]
    if set(manifest) != set(IDENTITY) | set(controls):
        issues.append("unexpected or missing fields")
    for k, v in IDENTITY.items():
        if manifest.get(k) != v:
            issues.append("invalid " + k)
    for section, names in controls.items():
        denied = BASELINE["forbidden_controls"].get(section, [])
        values = manifest.get(section)
        if not isinstance(values, dict) or set(values) != set(names + denied):
            issues.append("invalid fields in " + section)
            continue
        for name in names + denied:
            if values[name] is not (name not in denied):
                issues.append("invalid " + section + "." + name)
    return issues


def main(args):
    if len(args) != 2:
        return 2
    try:
        issues = validate(*(parse(Path(p).read_text(encoding="utf-8")) for p in args))
    except (ValueError, OSError, RecursionError):
        print("Invalid evidence input", file=sys.stderr)
        return 2
    if issues:
        print("DENY", ", ".join(issues))
        return 1
    print("PASS synthetic declarations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
