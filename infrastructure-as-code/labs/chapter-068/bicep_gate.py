"""Reviewed lab sources and synthetic attestations. Run native checks separately."""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASELINE = {
    "allowed_environments": ["lab"],
    "required_labels": ["environment", "managed-by", "owner"],
    "required_controls": {
        "architecture": [
            "arm_scope_reviewed",
            "module_contract_reviewed",
            "dependencies_reviewed",
            "api_versions_reviewed",
            "output_secrets_denied",
        ],
        "deployment": [
            "what_if_reviewed",
            "incremental_mode",
            "target_subscription_verified",
            "resource_group_verified",
            "rollback_documented",
        ],
        "security": [
            "least_privilege",
            "federated_identity",
            "azure_policy_reviewed",
            "tls_enforced",
            "public_blob_denied",
            "secrets_external",
        ],
        "dbre": [
            "backup_verified",
            "restore_rehearsed",
            "dbre_approved",
            "slo_reviewed",
            "quorum_reviewed",
        ],
        "governance": [
            "change_approved",
            "owner_verified",
            "audit_enabled",
            "module_pinned",
            "cost_reviewed",
        ],
    },
    "forbidden_controls": {"deployment": ["destructive_change"]},
    "require_ticket": True,
    "deny_prod_targets": True,
    "require_what_if": True,
    "require_scope_review": True,
    "require_dbre_backup": True,
    "require_approval": True,
}
CONTROLS = {
    section: names + BASELINE["forbidden_controls"].get(section, [])
    for section, names in BASELINE["required_controls"].items()
}


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate field")
    return result


def invalid(value):
    raise ValueError("nonstandard constant")


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)


SOURCES = {
    "main.bicep": "7fcbd570c64df72b897702edd922434b4546123b506c3591cb5db8dd0197a046",
    "modules/storage.bicep": "0987425b722ef02f98c6a47f39210ba986a423f16e1b11f7e808e531d4426be7",
    "parameters/lab.bicepparam": "fa27bee25b28468ab4079158a2f5695f9b275643c05a065c37cde56e49cab7cb",
}


def validate(manifest, policy, root=ROOT):
    for name, digest in SOURCES.items():
        path = root / name
        try:
            if (
                path.resolve() != path.absolute()
                or not path.is_file()
                or hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                != digest
            ):
                return ["unreviewed source " + name]
        except (OSError, RuntimeError):
            return ["invalid path " + name]
    if not isinstance(manifest, dict) or not isinstance(policy, dict):
        return ["documents must be objects"]
    if json.dumps(policy, sort_keys=True) != json.dumps(BASELINE, sort_keys=True):
        return ["policy differs from reviewed lab scope"]
    expected = dict(
        tenant="offline-sandbox",
        subscription="offline-sandbox",
        resource_group="rg-ch068-lab",
        scope="resourceGroup",
        environment="lab",
        owner="platform-sre-dbre",
        change_ticket="LAB-BICEP-068",
        labels={
            "environment": "lab",
            "managed-by": "bicep",
            "owner": "platform-sre-dbre",
        },
    )
    issues = []
    if set(manifest) != set(expected) | set(CONTROLS):
        issues.append("missing or unexpected fields")
    for key, want in expected.items():
        if manifest.get(key) != want:
            issues.append("invalid " + key)
    for section, fields in CONTROLS.items():
        evidence = manifest.get(section)
        if not isinstance(evidence, dict) or set(evidence) != set(fields):
            issues.append("invalid " + section + " fields")
            continue
        for name in fields:
            if evidence[name] is not (
                name not in BASELINE["forbidden_controls"].get(section, [])
            ):
                issues.append("invalid " + section + "." + name)
    return issues


def main(args):
    if len(args) != 2:
        return 2
    try:
        issues = validate(*(parse(Path(p).read_text(encoding="utf-8")) for p in args))
    except (OSError, ValueError, RecursionError):
        print("Invalid input", file=sys.stderr)
        return 2
    if issues:
        print("DENY", ", ".join(issues))
        return 1
    print("PASS synthetic declarations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
