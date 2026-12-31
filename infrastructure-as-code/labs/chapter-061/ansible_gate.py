"""Fail-closed Ansible lab declared-evidence gate; not an Ansible playbook parser."""

import json
import sys
from pathlib import Path

REQUIRED_POLICY = (
    "require_ticket",
    "require_local_scope",
    "deny_prod_targets",
    "require_idempotence",
    "require_approval",
    "require_dbre_backup",
    "deny_plaintext_secrets",
)

# This is the fixed teaching baseline. Policy changes require review with the code.
CONTROLS = {
    "inventory": [
        "localhost_only",
        "inventory_reviewed",
        "limit_verified",
        "no_prod_hosts",
        "host_group_ownership",
        "connection_local",
    ],
    "configuration": [
        "modules_fqcn",
        "idempotence_verified",
        "check_mode_reviewed",
        "template_reviewed",
        "variables_validated",
        "handlers_change_only",
    ],
    "security": [
        "least_privilege",
        "become_disabled_lab",
        "secrets_not_plaintext",
        "diff_no_secrets",
        "collections_pinned",
        "change_approved",
    ],
    "operations": [
        "slo_reviewed",
        "dbre_approved",
        "backup_verified",
        "rollback_documented",
        "serial_rollout",
        "unapproved_restart",
    ],
}
BASELINE = dict.fromkeys(REQUIRED_POLICY, True)
BASELINE.update(
    allowed_environments=["lab"],
    allowed_connections=["local"],
    required_labels=["environment", "managed-by", "owner"],
    required_controls=CONTROLS,
    forbidden_controls={"operations": ["unapproved_restart"]},
)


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
        change_ticket="LAB-ANSIBLE-061",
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
            if evidence[name] is not (name != "unapproved_restart"):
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
