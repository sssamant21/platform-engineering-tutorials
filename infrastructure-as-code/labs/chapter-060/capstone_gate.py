"""Closed schema for synthetic evidence. Native plans use the local drill."""

import json
import sys
from pathlib import Path

CONTROLS = {
    "migration": "tofu_version_pinned terraform_baseline_recorded provider_versions_pinned module_revisions_pinned schema_compatibility_reviewed migration_rehearsed rollback_documented",
    "state": "backend_keys_unique backend_encrypted backend_lock_verified lineage_serial_recorded state_backup_verified isolated_restore_tested exclusive_writer concurrent_writers",
    "graph": "dag_acyclic dependency_outputs_reviewed prod_mock_outputs_disabled bounded_parallelism partial_failure_runbook gitops_single_writer competing_orchestrators",
    "delivery": "oidc_short_lived native_plan_adapter_reviewed plan_policy_enabled immutable_artifacts environment_approvals untrusted_pr_prod_access",
    "recovery": "dbre_approved security_approved change_approved pitr_verified rpo_rto_measured slo_monitored incident_game_day unapproved_destroy",
}
ADDRESSES = {"terraform_data." + name + "_contract" for name in CONTROLS}
RULES = "require_ticket require_state_isolation require_backend_encryption require_backend_key_uniqueness require_locking require_state_backup require_isolated_restore require_exclusive_writer require_toolchain_pins require_provider_module_pinning require_schema_review require_migration_rehearsal require_acyclic_graph require_dependency_outputs require_bounded_parallelism deny_prod_mock_outputs require_gitops_single_writer require_oidc require_plan_approval require_pitr_rpo_rto require_dbre_security_approval deny_destructive_actions"
POLICY = dict.fromkeys(RULES.split(), True)
POLICY.update(
    allowed_environments=["dev", "staging", "prod"],
    required_labels=["environment", "managed-by", "owner"],
    allowed_resource_types=["terraform_data"],
)


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def invalid(value):
    raise ValueError("invalid constant")


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)


def same(x, y):
    return json.dumps(x, sort_keys=True) == json.dumps(y, sort_keys=True)


def expected(env):
    root = f"iac-capstone-{env}-060"
    owner = "platform-sre-dbre"
    result = dict(
        environment=env,
        root_name=root,
        backend_key=f"iac/{env}/chapter-060.tfstate",
        owner=owner,
        change_ticket=f"CHG-IAC-{env.upper()}-060",
        state_namespace=f"iac-{env}-{root}",
        labels={
            "environment": env,
            "managed-by": "opentofu-terragrunt",
            "owner": owner,
        },
    )
    for name, fields in CONTROLS.items():
        result[name] = {
            key: key
            not in (
                "concurrent_writers",
                "unapproved_destroy",
                "competing_orchestrators",
                "untrusted_pr_prod_access",
            )
            for key in fields.split()
        }
    return result


def validate(manifest, plan, policy):
    errors = []
    if not same(policy, POLICY):
        errors.append("policy differs from lab baseline")
    if (
        not isinstance(manifest, dict)
        or manifest.get("environment") not in POLICY["allowed_environments"]
    ):
        errors.append("invalid environment")
    else:
        baseline = expected(manifest["environment"])
        if set(manifest) != set(baseline):
            errors.append("manifest fields")
        for key, value in baseline.items():
            if not same(manifest.get(key), value):
                errors.append("invalid " + key)
    if (
        not isinstance(plan, dict)
        or set(plan) != {"format_version", "resource_changes"}
        or plan.get("format_version") != "1.2"
    ):
        return errors + ["invalid fixture format"]
    changes = plan["resource_changes"]
    if not isinstance(changes, list) or len(changes) != len(ADDRESSES):
        return errors + ["incomplete inventory"]
    remaining = ADDRESSES.copy()
    for item in changes:
        address = item.get("address") if isinstance(item, dict) else None
        if not isinstance(address, str) or address not in remaining:
            return errors + ["unexpected or duplicate address"]
        remaining.remove(address)
        if item != {
            "address": address,
            "type": "terraform_data",
            "change": {"actions": ["no-op"]},
        }:
            errors.append("expected no-op for " + address)
    return errors


def main(args):
    if len(args) != 3:
        return 2
    try:
        errors = validate(*(parse(Path(p).read_text(encoding="utf-8")) for p in args))
    except (OSError, ValueError, RecursionError):
        print("Invalid input", file=sys.stderr)
        return 2
    print(
        "DENY " + ", ".join(errors)
        if errors
        else "PASS synthetic declarations and inventory"
    )
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
