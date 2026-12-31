"""Exercise-specific checks on declared releases and a synthetic update plan."""
import json
import re
import sys
from pathlib import Path

EDGES = {"network": [], "database": ["network"], "application": ["database"]}
ADDRESSES = {f"module.{n}.terraform_data.{n}" for n in EDGES} | {"terraform_data.audit"}
def strings(values):
    return (isinstance(values, list) and bool(values)
            and all(isinstance(v, str) and v.strip() == v and v for v in values)
            and len(values) == len(set(values)))


ATTESTATIONS = {"provenance_verified", "security_reviewed", "contract_tests_passed",
                "integration_tests_passed"}
VERSION = re.compile(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}")
GIT = re.compile(
    r"git::https://([a-z0-9.-]+)/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+\.git"
    r"(?://[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*)?\?ref=[a-fA-F0-9]{40}"
)
REGISTRY = re.compile(r"[a-z0-9_-]+/[a-z0-9_-]+/[a-z0-9]+")


def source_valid(source, policy):
    """Deliberately narrow source forms supported by this exercise."""
    if not isinstance(source, str):
        return False
    match = GIT.fullmatch(source)
    if match:
        return match[1] in policy["allowed_git_hosts"]
    host = "registry.terraform.io"
    if source.count("/") == 3:
        host, source = source.split("/", 1)
    return host in policy["allowed_registry_hosts"] and bool(REGISTRY.fullmatch(source))


def policy_ok(p):
    for key in ("require_ticket", "require_release_owner", "require_pinned_sources",
                "require_approved_major", "require_state_isolation", "deny_destructive_actions"):
        if p.get(key) is not True:
            return False
    for key in ("allowed_environments", "allowed_git_hosts", "allowed_registry_hosts",
                "required_attestations", "required_modules"):
        if not strings(p.get(key)):
            return False
    if (set(p["required_attestations"]) != ATTESTATIONS
            or set(p["required_modules"]) != set(EDGES)
            or p.get("allowed_resource_types") != ["terraform_data"]
            or not set(p["allowed_environments"]) <= {"dev", "staging", "prod"}):
        return False
    targets = p.get("targets")
    if not isinstance(targets, dict) or set(targets) != set(p["allowed_environments"]):
        return False
    if not all(isinstance(t, dict) for t in targets.values()):
        return False
    for key in ("identity", "state_namespace"):
        if not strings([t.get(key) for t in targets.values()]):
            return False
    catalog = p.get("catalog")
    if not isinstance(catalog, dict) or set(catalog) != set(EDGES):
        return False
    for record in catalog.values():
        if not isinstance(record, dict) or type(record.get("major")) is not int:
            return False
        releases = record.get("releases")
        if not strings([record.get("owner")]) or not isinstance(releases, dict) or not releases:
            return False
        for version, source in releases.items():
            if (not isinstance(version, str) or not VERSION.fullmatch(version)
                    or version.split(".")[0] != str(record["major"]) or not source_valid(source, p)):
                return False
    return True


def plan_errors(plan):
    if (set(plan) != {"format_version", "complete", "errored", "applyable", "resource_changes"}
            or plan["format_version"] != "1.2" or plan["complete"] is not True
            or plan["errored"] is not False or plan["applyable"] is not True):
        return ["unsupported or incomplete exercise plan"]
    changes = plan["resource_changes"]
    if not isinstance(changes, list) or len(changes) != len(ADDRESSES):
        return ["incomplete inventory"]
    seen = set()
    for item in changes:
        if (not isinstance(item, dict) or set(item) != {"address", "mode", "type", "change"}
                or item["type"] != "terraform_data" or item["mode"] != "managed"):
            return ["invalid resource"]
        addr = item["address"]
        if not isinstance(addr, str) or addr not in ADDRESSES or addr in seen:
            return ["duplicate or unexpected address"]
        seen.add(addr)
        action = "update" if addr == "module.database.terraform_data.database" else "no-op"
        if item["change"] != {"actions": [action]}:
            return ["unexpected action or change metadata"]
    return []


def validate(manifest, plan, policy):
    if not all(isinstance(x, dict) for x in (manifest, plan, policy)) or not policy_ok(policy):
        return ["malformed input or unsafe policy"]
    errors = plan_errors(plan)
    env = manifest.get("environment")
    if env not in policy["allowed_environments"]:
        errors.append("invalid environment")
    else:
        target = policy["targets"][env]
        for key in ("identity", "state_namespace"):
            if manifest.get(key) != target[key]:
                errors.append("unexpected " + key)
    for key in ATTESTATIONS:
        if manifest.get(key) is not True:
            errors.append("missing " + key)
    if not strings([manifest.get("release_owner")]):
        errors.append("missing release owner")
    ticket = manifest.get("change_ticket")
    if not isinstance(ticket, str) or not ticket.strip():
        errors.append("missing ticket")
    modules = manifest.get("modules")
    if not isinstance(modules, list) or len(modules) != len(EDGES):
        return errors + ["expected three child modules"]
    seen = set()
    for module in modules:
        name = module.get("name") if isinstance(module, dict) else None
        if not isinstance(name, str) or name not in EDGES or name in seen:
            return errors + ["invalid or duplicate module"]
        seen.add(name)
        approved = policy["catalog"][name]
        version = module.get("version")
        if (not isinstance(version, str) or version not in approved["releases"]
                or module.get("source") != approved["releases"][version]):
            errors.append("unapproved release or source for " + name)
        if type(module.get("approved_major")) is not int or module["approved_major"] != approved["major"]:
            errors.append("major mismatch for " + name)
        if module.get("owner") != approved["owner"]:
            errors.append("unexpected owner for " + name)
        if module.get("depends_on") != EDGES[name]:
            errors.append("unexpected dependencies for " + name)
    db = manifest.get("database")
    if not isinstance(db, dict):
        return errors + ["missing database controls"]
    minimum = 3 if env == "prod" else 1
    if type(db.get("replicas")) is not int or db["replicas"] < minimum:
        errors.append("invalid replica count")
    for flag in ("backup_enabled", "encryption_enabled"):
        if type(db.get(flag)) is not bool or (env == "prod" and db[flag] is not True):
            errors.append("invalid " + flag)
    return errors


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


def invalid(_):
    raise ValueError("invalid number")


def main(argv):
    if len(argv) != 4:
        print("Usage: release_gate.py MANIFEST PLAN POLICY", file=sys.stderr)
        return 2
    try:
        docs = [json.loads(Path(p).read_text(encoding="utf-8"), object_pairs_hook=unique,
                           parse_constant=invalid) for p in argv[1:]]
        errors = validate(*docs)
    except (OSError, ValueError, RecursionError):
        print("Malformed or unavailable input", file=sys.stderr)
        return 2
    for error in errors:
        print("DENY", error)
    if errors:
        return 1
    print("PASS declared releases and simulated database update")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
