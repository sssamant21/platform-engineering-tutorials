"""Exercise-specific checks on declared interfaces and a synthetic update plan."""
import json
import re
import sys
from pathlib import Path

EDGES = {"network": [], "database": ["network"], "application": ["database"]}
ADDRESSES = {f"module.{n}.terraform_data.{n}" for n in EDGES} | {"terraform_data.audit"}
GIT = re.compile(r"git::https://[A-Za-z0-9.-]+/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.git\?ref=[a-fA-F0-9]{40}")
REGISTRY = re.compile(r"[a-z0-9_-]+/[a-z0-9_-]+/[a-z0-9_-]+")
VERSION = re.compile(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}")


def source_ok(module):
    src = module.get("source")
    if not isinstance(src, str):
        return False
    if src == "./modules/" + module["name"] or GIT.fullmatch(src):
        return "version" not in module
    version = module.get("version")
    return bool(REGISTRY.fullmatch(src) and isinstance(version, str) and VERSION.fullmatch(version))


def strings(values):
    return (isinstance(values, list) and bool(values)
            and all(isinstance(v, str) and v.strip() == v and v for v in values)
            and len(values) == len(set(values)))


def policy_ok(p):
    for key in ("require_ticket", "require_owner", "require_pinned_remote_modules",
                "deny_destructive_actions"):
        if p.get(key) is not True:
            return False
    contracts = p.get("required_contracts")
    return (strings(p.get("allowed_environments"))
            and set(p["allowed_environments"]) <= {"dev", "staging", "prod"}
            and p.get("allowed_resource_types") == ["terraform_data"]
            and strings(p.get("required_modules")) and set(p["required_modules"]) == set(EDGES)
            and isinstance(contracts, dict) and set(contracts) == set(EDGES)
            and all(isinstance(c, dict) and strings(c.get("inputs")) and strings(c.get("outputs"))
                    for c in contracts.values()))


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
        if not source_ok(module):
            errors.append("invalid source for " + name)
        owner = module.get("owner")
        if not isinstance(owner, str) or not owner.strip():
            errors.append("missing owner for " + name)
        if module.get("depends_on") != EDGES[name]:
            errors.append("unexpected dependencies for " + name)
        for key in ("inputs", "outputs"):
            values = module.get(key)
            expected = policy["required_contracts"][name][key]
            if not strings(values) or set(values) != set(expected):
                errors.append("changed " + key + " for " + name)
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
        print("Usage: module_policy.py MANIFEST PLAN POLICY", file=sys.stderr)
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
    print("PASS declared interfaces and simulated database update")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
