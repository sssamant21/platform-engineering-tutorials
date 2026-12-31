"""Review actions for the two unindexed managed records in Chapter 024."""
import json
import re
import sys
from pathlib import Path

TARGETS = {"terraform_data.service", "terraform_data.audit"}
REPLACEMENTS = (["delete", "create"], ["create", "delete"])


def unique(items):
    obj = {}
    for key, value in items:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj


def validate(plan, policy, initial=False):
    if not isinstance(plan, dict) or not isinstance(policy, dict):
        return ["plan and policy must be objects"]
    if (set(policy) != {"allowed_resource_types", "deny_deletes", "deny_replacements", "allow_updates"}
            or policy["allowed_resource_types"] != ["terraform_data"]
            or policy["deny_deletes"] is not True or policy["deny_replacements"] is not True
            or type(policy["allow_updates"]) is not bool):
        return ["invalid lifecycle policy"]
    version = plan.get("format_version")
    if (not isinstance(version, str) or not re.fullmatch(r"1[.][0-9]+", version)
            or plan.get("errored", False) is not False or plan.get("complete", True) is not True
            or type(plan.get("applyable", True)) is not bool or plan.get("deferred_changes")
            or plan.get("resource_drift") or plan.get("action_invocations")):
        return ["unsupported, failed, deferred or incomplete plan"]
    rows = plan.get("resource_changes")
    if not isinstance(rows, list) or len(rows) != len(TARGETS):
        return ["expected exactly two resource changes"]
    actions = {}
    for row in rows:
        if not isinstance(row, dict):
            return ["invalid item"]
        address = row.get("address")
        if (not isinstance(address, str) or address not in TARGETS or address in actions
                or row.get("name") != address.split(".")[1] or row.get("mode") != "managed"
                or row.get("type") != "terraform_data"
                or row.get("provider_name") != "terraform.io/builtin/terraform"
                or any(k in row for k in ("index", "module_address", "deposed", "previous_address"))):
            return ["unexpected or duplicate identity"]
        change = row.get("change")
        if (not isinstance(change, dict) or "importing" in change or "generated_config" in change
                or (change.get("actions") == ["create"] and change.get("before") is not None)):
            return ["invalid change or import"]
        actions[address] = change.get("actions")
    if plan.get("applyable") is False and any(a != ["no-op"] for a in actions.values()):
        return ["plan cannot be applied"]
    errors = []
    for address, action in actions.items():
        if action in REPLACEMENTS:
            errors.append(address + " replacement denied")
        elif action == ["delete"]:
            errors.append(address + " deletion denied")
        elif action not in (["create"], ["update"], ["no-op"]):
            errors.append(address + " unexpected actions")
        elif initial and action != ["create"]:
            errors.append(address + " initial plan requires creation")
        elif action == ["update"] and not policy["allow_updates"]:
            errors.append(address + " update denied")
    return errors


def main(argv):
    if len(argv) not in (3, 4) or (len(argv) == 4 and argv[3] != "--initial"):
        print("Usage: python3 lifecycle_policy.py <plan-json-or-> <policy-json> [--initial]")
        return 2
    try:
        raw = sys.stdin.read() if argv[1] == "-" else Path(argv[1]).read_text(encoding="utf-8")
        plan = json.loads(raw, object_pairs_hook=unique)
        policy = json.loads(Path(argv[2]).read_text(encoding="utf-8"), object_pairs_hook=unique)
    except (OSError, ValueError, RecursionError):
        print("ERROR reading JSON", file=sys.stderr)
        return 2
    errors = validate(plan, policy, initial=len(argv) == 4)
    if errors:
        for error in errors:
            print("DENY", error)
        if errors == ["terraform_data.service replacement denied"]:
            rows = {r["address"]: r["change"]["actions"] for r in plan["resource_changes"]}
            if rows == {"terraform_data.service": ["create", "delete"], "terraform_data.audit": ["update"]}:
                return 3
        return 1
    print("PASS lab resource actions only")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
