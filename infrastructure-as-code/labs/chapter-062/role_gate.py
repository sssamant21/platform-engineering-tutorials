"""Fail-closed Ansible lab declared-evidence gate; not an Ansible playbook parser."""

import json
import sys
from pathlib import Path

BASELINE = {
    "allowed_environments": ["lab"],
    "required_labels": ["environment", "managed-by", "owner"],
    "required_controls": {
        "inventory": [
            "localhost_only",
            "hosts_reviewed",
            "inventory_isolated",
            "limit_verified",
            "owner_defined",
        ],
        "roles": [
            "role_reusable",
            "defaults_defined",
            "tasks_fqcn",
            "templates_reviewed",
            "handlers_change_only",
            "variable_contracts_validated",
            "idempotence_verified",
        ],
        "security": [
            "least_privilege",
            "become_disabled",
            "secrets_external",
            "diff_safe",
            "dependencies_pinned",
            "change_approved",
        ],
        "operations": [
            "check_mode_reviewed",
            "drift_tested",
            "backup_verified",
            "dbre_approved",
            "rollback_documented",
            "slo_reviewed",
        ],
    },
    "forbidden_controls": {
        "operations": ["unapproved_restart"],
        "security": ["plaintext_secrets"],
    },
    "require_ticket": True,
    "deny_prod_targets": True,
    "require_idempotence": True,
    "require_approval": True,
    "require_backup": True,
    "allowed_connections": ["local"],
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


def validate(manifest, policy):
    if not isinstance(manifest, dict) or not isinstance(policy, dict):
        return ["documents must be objects"]
    if json.dumps(policy, sort_keys=True) != json.dumps(BASELINE, sort_keys=True):
        return ["policy differs from reviewed lab scope"]
    expected = dict(
        inventory_file="inventory.ini",
        environment="lab",
        connection="local",
        target_hosts=["localhost"],
        owner="platform-sre-dbre",
        change_ticket="LAB-ANS-062",
        labels={
            "environment": "lab",
            "managed-by": "ansible",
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
