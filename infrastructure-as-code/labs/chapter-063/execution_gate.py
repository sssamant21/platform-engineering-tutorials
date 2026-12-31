"""Fail-closed Ansible lab declared-evidence gate; not an Ansible playbook parser."""

import json
import sys
from pathlib import Path

BASELINE = {
    "allowed_environments": ["lab"],
    "allowed_connections": ["local"],
    "required_labels": ["environment", "managed-by", "owner"],
    "required_controls": {
        "inventory": [
            "local_only",
            "target_reviewed",
            "limit_verified",
            "ownership_reviewed",
            "no_prod_hosts",
        ],
        "execution": [
            "serial_one",
            "linear_strategy",
            "bounded_forks",
            "canary_first",
            "handlers_change_only",
            "run_once_semantics_reviewed",
        ],
        "errors": [
            "block_rescue_always",
            "failure_not_masked",
            "unreachable_handled",
            "bounded_retries",
            "async_status_reviewed",
            "partial_state_audited",
        ],
        "delegation": [
            "delegate_target_reviewed",
            "delegate_credentials_scoped",
            "delegate_facts_reviewed",
            "controller_actions_safe",
        ],
        "security": [
            "least_privilege",
            "no_plaintext_secrets",
            "diff_safe",
            "ansible_pinned",
            "change_approved",
        ],
        "dbre": [
            "backup_verified",
            "dbre_approved",
            "quorum_reviewed",
            "slo_reviewed",
            "rollback_documented",
        ],
    },
    "forbidden_controls": {"dbre": ["unapproved_restart"]},
    "require_ticket": True,
    "deny_prod_targets": True,
    "require_serial_one": True,
    "require_failure_gate": True,
    "require_dbre_approval": True,
    "deny_plaintext_secrets": True,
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
        target_hosts=["canary_a", "canary_b"],
        owner="platform-sre-dbre",
        change_ticket="LAB-ANS-063",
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
