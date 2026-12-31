"""Closed schema for synthetic evidence. Native plans use the local drill."""

import json
import sys
from pathlib import Path

CONTROLS = {
    "composition": "terragrunt_version_pinned tofu_version_pinned include_paths_reviewed parent_local_scope_reviewed environment_inputs_explicit module_source_pinned effective_config_reviewed",
    "state": "backend_keys_unique backend_encrypted backend_lock_verified state_backup_verified restore_tested account_region_isolated concurrent_writers",
    "dependency": "graph_acyclic dependency_outputs_reviewed mock_outputs_disabled_prod bounded_parallelism partial_failure_runbook promotions_approved competing_orchestrators",
    "operations": "oidc_short_lived policy_gate_enabled drift_reviewed slo_monitored dbre_approved security_approved change_approved unapproved_destroy",
}
ADDRESSES = {"terraform_data." + name + "_contract" for name in CONTROLS}
RULES = "require_ticket require_state_isolation require_backend_encryption require_backend_key_uniqueness require_locking require_state_backup require_restore_test require_exclusive_writer require_toolchain_pins require_module_pinning require_include_review require_acyclic_graph require_dependency_outputs require_bounded_parallelism deny_prod_mock_outputs require_dbre_security_approval deny_destructive_actions"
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
    root = f"iac-terragrunt-{env}-058"
    owner = "platform-sre-dbre"
    result = dict(
        environment=env,
        root_name=root,
        backend_key=f"iac/{env}/chapter-058.tfstate",
        owner=owner,
        change_ticket=f"CHG-TG-{env.upper()}-058",
        state_namespace=f"iac-{env}-{root}",
        labels={"environment": env, "managed-by": "terragrunt", "owner": owner},
    )
    for name, fields in CONTROLS.items():
        result[name] = {
            key: key
            not in (
                "concurrent_writers",
                "unapproved_destroy",
                "competing_orchestrators",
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
