"""Fail-closed Ansible lab declared-evidence gate; not an Ansible playbook parser."""

import json
import sys
from pathlib import Path

BASELINE = {
    "allowed_environments": ["lab"],
    "required_labels": ["environment", "managed-by", "owner"],
    "required_controls": {
        "architecture": [
            "roles_reusable",
            "inventory_isolated",
            "ownership_defined",
            "gitops_single_writer",
            "config_contracts_reviewed",
        ],
        "security": [
            "least_privilege",
            "vault_policy_reviewed",
            "secrets_external",
            "no_log_sensitive",
            "supply_chain_pinned",
            "change_approved",
        ],
        "execution": [
            "serial_one",
            "canary_first",
            "bounded_forks",
            "failure_not_masked",
            "idempotence_verified",
            "drift_tested",
        ],
        "operations": [
            "slo_reviewed",
            "dbre_approved",
            "backup_verified",
            "restore_rehearsed",
            "rollback_documented",
            "audit_enabled",
        ],
        "recovery": [
            "rpo_rto_defined",
            "checksum_verified",
            "isolation_verified",
            "game_day_reviewed",
            "incident_commander_defined",
        ],
    },
    "forbidden_controls": {"operations": ["unapproved_restart"]},
    "require_ticket": True,
    "deny_prod_targets": True,
    "require_backup": True,
    "require_restore": True,
    "require_dbre_approval": True,
    "require_security_review": True,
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
        inventory="inventory/hosts.ini",
        environment="lab",
        target_hosts=["canary_a", "canary_b"],
        owner="platform-sre-dbre",
        change_ticket="LAB-ANS-065",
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
