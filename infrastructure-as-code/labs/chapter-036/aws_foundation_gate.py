"""Narrow exercise checks for the synthetic update and first local dev plan."""
import json
import re
import sys
from pathlib import Path

ADDRESSES = {"terraform_data.aws_identity_contract", "terraform_data.region_contract",
             "terraform_data.workload_contract"}
DEV = {"environment": "dev", "owner": "platform-sre", "aws_account_id": "111122223333",
       "primary_region": "us-east-1", "dr_region": "us-west-2", "cost_center": "sandbox",
       "database_replicas": 2, "backup_enabled": True, "encryption_enabled": True,
       "multi_az_enabled": False, "change_ticket": "CHG-DEMO-DEV"}


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def invalid(_):
    raise ValueError("invalid constant")


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique,
                      parse_constant=invalid)


def matches(values, expected):
    return (isinstance(values, list) and len(values) == len(expected)
            and all(isinstance(v, str) for v in values) and set(values) == expected)


def identity_matches(item, address):
    # Only addresses from ADDRESSES reach this function.
    module, _, resource = address.rpartition("terraform_data.")
    name, bracket, suffix = resource.partition("[")
    if item.get("name") != name:
        return False
    if module:
        if item.get("module_address") != module.rstrip("."):
            return False
    elif "module_address" in item:
        return False
    if bracket:
        return item.get("index") == json.loads(suffix[:-1])
    return "index" not in item


def plan_errors(plan, dev=False):
    if not isinstance(plan, dict) or plan.get("format_version") != "1.2":
        return ["unsupported plan"]
    # Terraform 1.7 may omit newer status flags.
    for k, want in (("complete", True), ("applyable", True), ("errored", False)):
        if plan.get(k, want if dev else None) is not want:
            return ["invalid plan status"]
    for k in ("deferred_changes", "resource_drift", "action_invocations"):
        if plan.get(k, []) != []:
            return ["unexpected plan operations"]
    if dev:
        variables = plan.get("variables")
        if not isinstance(variables, dict) or set(variables) != set(DEV):
            return ["unexpected dev inputs"]
        for key, wanted in DEV.items():
            entry = variables[key]
            if (not isinstance(entry, dict) or type(entry.get("value")) is not type(wanted)
                    or entry["value"] != wanted):
                return ["wrong dev input"]
    changes = plan.get("resource_changes")
    if not isinstance(changes, list) or len(changes) != len(ADDRESSES):
        return ["incomplete plan"]
    seen = set()
    for item in changes:
        if (not isinstance(item, dict) or item.get("mode") != "managed"
                or item.get("type") != "terraform_data" or "previous_address" in item
                or "deposed" in item):
            return ["invalid resource"]
        address = item.get("address")
        if not isinstance(address, str) or address not in ADDRESSES or address in seen:
            return ["unknown or repeated address"]
        seen.add(address)
        change = item.get("change")
        if not isinstance(change, dict) or "generated_config" in change:
            return ["unexpected change metadata"]
        if dev:
            after = change.get("after")
            unknown = change.get("after_unknown", {})
            if (not identity_matches(item, address) or not isinstance(after, dict)
                    or after.get("triggers_replace") is not None or not isinstance(unknown, dict)
                    or unknown.get("triggers_replace", False) is not False):
                return ["unexpected dev identity or replacement trigger"]
        action = "create" if dev else ("update" if "workload" in address else "no-op")
        if (not isinstance(change, dict) or change.get("actions") != [action]
                or "importing" in change):
            return ["unexpected action"]
        if dev and (item.get("provider_name") != "terraform.io/builtin/terraform"
                    or change.get("before") is not None):
            return ["unexpected provider or existing object"]
    return []


def validate(m, plan, policy):
    if not isinstance(m, dict) or not isinstance(policy, dict):
        return ["invalid input"]
    flags = ("require_ticket", "require_short_lived_identity", "require_oidc", "require_least_privilege",
             "require_encrypted_versioned_locked_state", "require_state_isolation", "deny_destructive_actions")
    accounts = policy.get("accounts")
    if (any(policy.get(k) is not True for k in flags)
            or not matches(policy.get("allowed_environments"), {"dev", "staging", "prod"})
            or not matches(policy.get("allowed_regions"), {"us-east-1", "us-east-2", "us-west-2"})
            or not matches(policy.get("required_tags"), {"Environment", "ManagedBy", "Owner", "CostCenter"})
            or policy.get("allowed_resource_types") != ["terraform_data"]
            or not isinstance(accounts, dict) or set(accounts) != set(policy["allowed_environments"])
            or not all(isinstance(a, str) and re.fullmatch("[0-9]{12}", a) for a in accounts.values())
            or len(set(accounts.values())) != len(accounts)):
        return ["invalid exercise policy"]
    errors = plan_errors(plan)
    env = m.get("environment")
    if env not in policy["allowed_environments"]:
        return errors + ["invalid environment"]
    account = accounts[env]
    if m.get("aws_account_id") != account or m.get("state_namespace") != f"iac-{env}-{account}":
        errors.append("account or namespace mismatch")
    primary, dr = m.get("primary_region"), m.get("dr_region")
    if (primary not in policy["allowed_regions"] or dr not in policy["allowed_regions"] or primary == dr):
        errors.append("invalid region pair")
    for key in ("owner", "cost_center", "change_ticket"):
        if not isinstance(m.get(key), str) or not m[key].strip():
            errors.append("missing " + key)
    if m.get("tags") != {"Environment":env, "ManagedBy":"terraform",
                         "Owner":m.get("owner"), "CostCenter":m.get("cost_center")}:
        errors.append("tag mismatch")
    for group, keys in (("identity", {"short_lived_credentials", "oidc_federation", "least_privilege_reviewed"}),
                        ("backend", {"encrypted", "versioning", "lockfile", "public_access_blocked"})):
        values = m.get(group)
        allowed = keys | ({"type"} if group == "backend" else set())
        if (not isinstance(values, dict) or set(values) != allowed
                or any(values.get(key) is not True for key in keys)
                or (group == "backend" and values.get("type") != "s3")):
            errors.append("invalid " + group)
    db = m.get("database")
    if not isinstance(db, dict):
        return errors + ["missing database controls"]
    if type(db.get("replicas")) is not int or db["replicas"] < (3 if env == "prod" else 1):
        errors.append("invalid replicas")
    for k in ("backup_enabled", "encryption_enabled", "multi_az_enabled"):
        if type(db.get(k)) is not bool or (env == "prod" and db[k] is not True):
            errors.append("invalid " + k)
    return errors


def main(argv):
    try:
        if len(argv) == 3 and argv[1] == "--initial-dev":
            errors = plan_errors(read(argv[2]), dev=True)
        elif len(argv) == 4:
            errors = validate(*(read(p) for p in argv[1:]))
        else:
            return 2
    except (OSError, ValueError, RecursionError):
        print("Invalid or unreadable input", file=sys.stderr)
        return 2
    for error in errors:
        print("DENY", error)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
