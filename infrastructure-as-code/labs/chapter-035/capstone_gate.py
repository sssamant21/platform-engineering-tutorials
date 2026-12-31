"""Narrow exercise checks for the synthetic update and first local dev plan."""
import json
import re
import sys
from pathlib import Path

EDGES = {"network": [], "database": ["network"], "application": ["database"]}
ADDRESSES = {f"module.{n}.terraform_data.{n}" for n in EDGES} | {"terraform_data.audit"}
REQUIRED = set(['provenance_verified', 'code_reviewed', 'native_tests_passed', 'integration_tests_passed', 'security_scan_passed'])
DEV = {"environment": "dev", "owner": "platform-sre", "network_cidr": "10.45.0.0/24",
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


VERSION = re.compile(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}")
GIT = re.compile(r"git::https://([a-z0-9.-]+)/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+\.git"
                 r"(?://[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*)?\?ref=[a-fA-F0-9]{40}")
REGISTRY = re.compile(r"[a-z0-9_-]+/[a-z0-9_-]+/[a-z0-9]+")


def source_valid(source, policy):
    if not isinstance(source, str):
        return False
    match = GIT.fullmatch(source)
    if match:
        return match[1] in policy["allowed_git_hosts"]
    host = "registry.terraform.io"
    if source.count("/") == 3:
        host, source = source.split("/", 1)
    return host in policy["allowed_registry_hosts"] and bool(REGISTRY.fullmatch(source))


def catalog_ok(policy):
    catalog, targets = policy.get("catalog"), policy.get("targets")
    if not isinstance(catalog, dict) or set(catalog) != set(EDGES):
        return False
    if not isinstance(targets, dict) or set(targets) != {"dev", "staging", "prod"}:
        return False
    for key in ("state_namespace", "identity"):
        values = [v.get(key) if isinstance(v, dict) else None for v in targets.values()]
        if not all(isinstance(v, str) and v and v.strip() == v for v in values) or len(set(values)) != 3:
            return False
    for entry in catalog.values():
        if not isinstance(entry, dict) or set(entry) != {"owner", "version", "approved_major", "source"}:
            return False
        version = entry["version"]
        if (not isinstance(version, str) or not VERSION.fullmatch(version)
                or type(entry["approved_major"]) is not int
                or version.split(".")[0] != str(entry["approved_major"])
                or not isinstance(entry["owner"], str) or not entry["owner"].strip()
                or not source_valid(entry["source"], policy)):
            return False
    return True


def validate(m, plan, policy):
    if not isinstance(m, dict) or not isinstance(policy, dict):
        return ["invalid input"]
    flags = ("require_ticket", "require_release_owner", "require_pinned_sources", "require_approved_major", "require_state_isolation", "deny_destructive_actions")
    if (any(policy.get(k) is not True for k in flags)
            or not matches(policy.get("allowed_git_hosts"), {"github.com"})
            or not matches(policy.get("allowed_registry_hosts"), {"registry.terraform.io", "app.terraform.io"})
            or not catalog_ok(policy)
            or not matches(policy.get("required_modules"), set(EDGES))
            or not matches(policy.get("required_attestations"), REQUIRED)
            or policy.get("allowed_resource_types") != ["terraform_data"]
            or type(policy.get("supported_schema_version")) is not int
            or policy["supported_schema_version"] != 1
            or not matches(policy.get("allowed_environments"), {"dev", "staging", "prod"})):
        return ["invalid exercise policy"]
    errors = plan_errors(plan)
    env = m.get("environment")
    if env not in policy["allowed_environments"] or any(
            m.get(k) != policy["targets"][env][k] for k in ("state_namespace", "identity")):
        errors.append("environment or state mismatch")
    for k in ("change_ticket", "release_owner"):
        if not isinstance(m.get(k), str) or not m[k].strip():
            errors.append("missing " + k)
    if any(m.get(k) is not True for k in REQUIRED):
        errors.append("missing attestation")
    if env == "prod" and any(m.get(k) is not True for k in
                             ("backup_verified", "restore_drill_verified", "dbre_approved")):
        errors.append("missing production recovery or approval declarations")
    mods = m.get("modules")
    if not isinstance(mods, list) or len(mods) != len(EDGES):
        return errors + ["expected three modules"]
    seen = set()
    for mod in mods:
        name = mod.get("name") if isinstance(mod, dict) else None
        if not isinstance(name, str) or name not in EDGES or name in seen:
            return errors + ["unknown or duplicate module"]
        seen.add(name)
        if type(mod.get("approved_major")) is not int or any(
                mod.get(k) != value for k, value in policy["catalog"][name].items()):
            errors.append("release differs from approved catalog for " + name)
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
