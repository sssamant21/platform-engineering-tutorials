"""Narrow exercise checks for the synthetic update and first local dev plan."""
import json
import sys
from pathlib import Path

EDGES = {"network": [], "database": ["network"], "application": ["database"]}
ADDRESSES = {f"module.{n}.terraform_data.{n}" for n in EDGES} | {"terraform_data.audit"}
REQUIRED = {"code_reviewed", "terraform_tests_passed", "contract_tests_passed", "security_scan_passed"}
DEV = {"environment": "dev", "owner": "platform-sre", "network_cidr": "10.44.0.0/24",
       "database_replicas": 2, "backup_enabled": True, "encryption_enabled": True,
       "change_ticket": "CHG-DEMO-DEV"}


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
        action = "create" if dev else ("update" if "database" in address else "no-op")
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
    flags = ("require_ticket", "require_owner", "require_state_isolation", "deny_destructive_actions")
    if (any(policy.get(k) is not True for k in flags)
            or not matches(policy.get("required_modules"), set(EDGES))
            or not matches(policy.get("required_attestations"), REQUIRED)
            or policy.get("allowed_resource_types") != ["terraform_data"]
            or type(policy.get("supported_schema_version")) is not int
            or policy["supported_schema_version"] != 1
            or not matches(policy.get("allowed_environments"), {"dev", "staging", "prod"})):
        return ["invalid exercise policy"]
    errors = plan_errors(plan)
    env = m.get("environment")
    if env not in policy["allowed_environments"] or m.get("state_namespace") != "iac-" + env:
        errors.append("environment or state mismatch")
    for k in ("change_ticket", "release_owner"):
        if not isinstance(m.get(k), str) or not m[k].strip():
            errors.append("missing " + k)
    evidence = m.get("attestations")
    if not isinstance(evidence, dict) or any(evidence.get(k) is not True for k in REQUIRED):
        errors.append("missing evidence")
    mods = m.get("modules")
    if not isinstance(mods, list) or len(mods) != len(EDGES):
        return errors + ["expected three modules"]
    seen = set()
    for mod in mods:
        name = mod.get("name") if isinstance(mod, dict) else None
        if not isinstance(name, str) or name not in EDGES or name in seen:
            return errors + ["unknown or duplicate module"]
        seen.add(name)
        if (not isinstance(mod.get("owner"), str) or not mod["owner"].strip()
                or type(mod.get("schema_version")) is not int or mod["schema_version"] != 1
                or mod.get("depends_on") != EDGES[name]):
            errors.append("invalid module " + name)
    db = m.get("database")
    if not isinstance(db, dict):
        return errors + ["missing database controls"]
    if type(db.get("replicas")) is not int or db["replicas"] < (3 if env == "prod" else 1):
        errors.append("invalid replicas")
    for k in ("backup_enabled", "encryption_enabled"):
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
