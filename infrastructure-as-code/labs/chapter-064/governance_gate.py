"""Fail-closed Ansible lab declared-evidence gate; not an Ansible playbook parser."""

import json
import sys
from pathlib import Path

BASELINE = {
    "allowed_environments": ["lab"],
    "required_labels": ["environment", "managed-by", "owner"],
    "required_controls": {
        "inventory": [
            "approved_source",
            "host_count_reviewed",
            "tenant_isolated",
            "account_region_scoped",
            "owner_verified",
            "cache_ttl_reviewed",
            "no_prod_targets",
        ],
        "secrets": [
            "vault_policy_reviewed",
            "vault_keys_external",
            "no_plaintext_secrets",
            "no_log_sensitive",
            "diff_secrets_disabled",
            "rotation_tested",
        ],
        "identity": [
            "least_privilege",
            "become_disabled_lab",
            "ssh_host_keys_verified",
            "runner_oidc_scoped",
            "untrusted_pr_denied",
        ],
        "supply_chain": [
            "ansible_pinned",
            "collections_pinned",
            "artifact_provenance_reviewed",
            "callback_plugins_reviewed",
            "execution_environment_reviewed",
        ],
        "governance": [
            "change_approved",
            "security_approved",
            "inventory_snapshot_recorded",
            "audit_enabled",
            "segregation_of_duties",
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
    "require_tenant_isolation": True,
    "require_vault_policy": True,
    "require_provenance": True,
    "require_approval": True,
    "require_dbre_backup": True,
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
        inventory_file="inventory/dynamic_inventory.py",
        environment="lab",
        tenant="sandbox",
        target_hosts=["lab_a", "lab_b"],
        owner="platform-sre-dbre",
        change_ticket="LAB-ANS-064",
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
