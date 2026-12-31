"""Closed schema for synthetic evidence. Native plans use the local drill."""

import json
import sys
from pathlib import Path

CONTROLS = {
    "compatibility": "tofu_version_pinned terraform_version_inventoried provider_versions_pinned module_sources_reviewed state_format_reviewed backend_compatibility_reviewed plan_parity_reviewed",
    "state": "state_backup_verified restore_tested exclusive_writer lock_owner_verified lineage_serial_recorded backend_encrypted rollback_documented concurrent_writers",
    "delivery": "oidc_short_lived ci_executor_pinned policy_gate_enabled drift_reviewed secret_state_prohibited environment_isolated destructive_actions_blocked",
    "operations": "dbre_approved security_approved change_approved slo_baseline_recorded incident_drill_completed monitoring_enabled unapproved_destroy",
}
ADDRESSES = {"terraform_data." + name + "_contract" for name in CONTROLS}
RULES = """require_ticket require_state_isolation require_toolchain_pins
require_provider_compatibility require_backend_compatibility require_state_backup
require_restore_test require_exclusive_writer require_state_lock require_rollback
require_oidc require_ci_policy deny_secret_state require_plan_parity
require_dbre_security_approval deny_destructive_actions"""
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
    root = f"iac-opentofu-{env}-056"
    owner = "platform-sre-dbre"
    result = dict(
        environment=env,
        root_name=root,
        backend_key=f"iac/{env}/chapter-056.tfstate",
        owner=owner,
        change_ticket=f"CHG-TOFU-{env.upper()}-056",
        state_namespace=f"iac-{env}-{root}",
        labels={"environment": env, "managed-by": "opentofu", "owner": owner},
    )
    for name, fields in CONTROLS.items():
        result[name] = {
            key: key not in ("concurrent_writers", "unapproved_destroy")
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
