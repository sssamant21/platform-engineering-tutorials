"""Reviewed lab sources and synthetic attestations. Run native checks separately."""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PLAN = {
    "actionOnUnmanage": "detachAll",
    "denySettingsMode": "denyDelete",
    "maxConcurrency": 1,
    "targets": [
        {
            "stage": "canary",
            "subscription": "offline-sandbox",
            "group": "rg-ch069-lab",
            "location": "eastus",
            "storage": "ch069labstorage001",
            "parameters": "lab",
        },
        {
            "stage": "wave",
            "subscription": "offline-wave",
            "group": "rg-ch069-wave",
            "location": "westus2",
            "storage": "ch069wavestorage002",
            "parameters": "wave",
        },
    ],
}
BASELINE = {
    "allowed_environments": ["lab"],
    "required_labels": ["environment", "managed-by", "owner"],
    "required_controls": {
        "architecture": [
            "subscription_scope_reviewed",
            "module_contract_reviewed",
            "existing_resource_group",
            "dependencies_reviewed",
            "module_pinned",
            "secret_outputs_denied",
        ],
        "deployment": [
            "what_if_reviewed",
            "canary_approved",
            "target_matrix_signed",
            "bounded_concurrency",
            "rollback_documented",
        ],
        "security": [
            "least_privilege",
            "federated_identity",
            "policy_reviewed",
            "deny_settings_reviewed",
            "module_provenance_verified",
            "secrets_external",
        ],
        "dbre": [
            "backup_verified",
            "restore_rehearsed",
            "dbre_approved",
            "slo_reviewed",
            "rpo_rto_reviewed",
        ],
        "governance": [
            "change_approved",
            "owner_verified",
            "activity_log_enabled",
            "cost_reviewed",
            "drift_reviewed",
        ],
    },
    "forbidden_controls": {"deployment": ["delete_all"]},
    "require_ticket": True,
    "deny_prod_targets": True,
    "require_what_if": True,
    "require_target_review": True,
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
    "main.bicep": "ce29acf6a99a6871b4f5bf2959e5b64078f6c1de076ccc7fc02a6e8d1cd74394",
    "modules/private-storage.bicep": "3b8853ab03b6404088846f6b86d10d5f24fa951dffb9f18b13d658fbb88531b5",
    "parameters/lab.bicepparam": "66472236aefbf7cf2670a3dd65d11fcbbd643c1db832bb06b9710c64d2e4cd3e",
    "parameters/wave.bicepparam": "6152f6e0bfb7b967a793d4e73d071ff42c60745d238ae315d4bfbc80b35558f2",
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
        resource_group="rg-ch069-lab",
        scope="subscription",
        plan=PLAN,
        environment="lab",
        owner="platform-sre-dbre",
        change_ticket="LAB-BICEP-069",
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
        if json.dumps(manifest.get(key), sort_keys=True) != json.dumps(
            want, sort_keys=True
        ):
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
