"""Check selected v1 plan fields for the Chapter 028 state-only exercises."""
import json
import re
import sys
from pathlib import Path

ADDRESS = re.compile(r"terraform_data[.][a-z][a-z0-9_]*")
FIELDS = {
    "move": {"operation", "from", "to", "owner"},
    "import": {"operation", "to", "owner", "object_id", "ownership_verified"},
    "forget": {"operation", "from", "destroy", "handoff_owner"},
    "refresh": {"operation", "address", "owner"},
}
FLAGS = {"require_backup", "require_lock", "require_prod_ticket", "deny_plan_deletes", "deny_plan_replacements"}


def unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("duplicate JSON key")
        result[k] = v
    return result


def known(mask):
    if isinstance(mask, dict):
        return all(known(value) for value in mask.values())
    if isinstance(mask, list):
        return all(known(value) for value in mask)
    return mask is False


def validate(manifest, plan, policy):
    if not all(isinstance(v, dict) for v in (manifest, plan, policy)):
        return ["expected JSON objects"]
    if (any(policy.get(k) is not True for k in FLAGS)
            or policy.get("allowed_operations") != list(FIELDS)
            or policy.get("allowed_environments") != ["dev", "staging", "prod"]
            or policy.get("allowed_resource_types") != ["terraform_data"]):
        return ["unexpected exercise policy"]
    env = manifest.get("environment")
    ticket = manifest.get("change_ticket")
    if (env not in policy["allowed_environments"] or not isinstance(ticket, str) or not ticket.strip()
            or manifest.get("state_backup_verified") is not True
            or manifest.get("exclusive_lock_verified") is not True):
        return ["missing scope, ticket, backup or lock declaration"]
    ops = manifest.get("operations")
    if not isinstance(ops, list) or not ops:
        return ["missing operations"]
    used, objects, expected = set(), set(), {}
    for op in ops:
        kind = op.get("operation") if isinstance(op, dict) else None
        if not isinstance(kind, str) or kind not in FIELDS or set(op) != FIELDS[kind]:
            return ["invalid operation schema"]
        owner = op.get("handoff_owner" if kind == "forget" else "owner")
        if not isinstance(owner, str) or not owner.strip():
            return ["missing owner"]
        for key in ("from", "to", "address"):
            if key in op:
                addr = op[key]
                if not isinstance(addr, str) or not ADDRESS.fullmatch(addr) or addr in used:
                    return ["invalid or overlapping address"]
                used.add(addr)
        if kind == "import":
            oid = op["object_id"]
            if (not isinstance(oid, str) or not oid.strip() or oid != oid.strip()
                    or oid in objects or op["ownership_verified"] is not True):
                return ["unverified or duplicate import"]
            objects.add(oid)
        if kind == "forget" and op["destroy"] is not False:
            return ["handoff must preserve object"]
        expected[op.get("to", op.get("from", op.get("address")))] = op
    # The dev lab is a pure database rename with two unchanged peers.
    if env == "dev":
        if (len(ops) != 1 or ops[0].get("from") != "terraform_data.database"
                or ops[0].get("to") != "terraform_data.primary_database"):
            return ["unexpected dev exercise"]
        for name in ("network", "application"):
            expected["terraform_data." + name] = {"operation": "unchanged"}
    ver = plan.get("format_version")
    if (not isinstance(ver, str) or not re.fullmatch(r"1[.][0-9]+", ver)
            or plan.get("errored", False) is not False or plan.get("complete", True) is not True
            or plan.get("applyable", True) is not True or plan.get("deferred_changes")
            or plan.get("resource_drift") or plan.get("action_invocations")):
        return ["failed, incomplete, drifted or unsupported plan"]
    variables = plan.get("variables")
    if not isinstance(variables, dict) or variables.get("environment") != {"value": env}:
        return ["wrong plan environment"]
    if env == "dev" and variables.get("owner") != {"value": ops[0]["owner"]}:
        return ["wrong dev owner"]
    rows = plan.get("resource_changes")
    if not isinstance(rows, list) or not rows or len(rows) != len(expected):
        return ["incomplete or unexpected plan scope"]
    for item in rows:
        if not isinstance(item, dict):
            return ["invalid change"]
        addr = item.get("address")
        if (not isinstance(addr, str) or addr not in expected
                or item.get("type") != "terraform_data" or item.get("mode") != "managed"
                or item.get("name") != addr.split(".")[1]
                or item.get("provider_name") != "terraform.io/builtin/terraform"
                or any(k in item for k in ("module_address", "index", "deposed"))):
            return ["unexpected or duplicate resource identity"]
        op = expected.pop(addr)
        kind = op["operation"]
        change = item.get("change")
        if not isinstance(change, dict) or change.get("actions") != (["forget"] if kind == "forget" else ["no-op"]):
            return ["unexpected action for state-only review"]
        mask = change.get("after_unknown", {})
        if (not isinstance(mask, dict) or not known(mask) or "generated_config" in change
                or (kind in ("move", "unchanged", "refresh")
                    and change.get("before") != change.get("after"))):
            return ["unresolved or conflicting state-only change"]
        if kind == "move":
            before, after = change.get("before"), change.get("after")
            if (item.get("previous_address") != op["from"] or not isinstance(before, dict)
                    or not isinstance(after, dict) or not isinstance(before.get("id"), str)
                    or not before["id"].strip() or before["id"] != after.get("id")):
                return ["unverified move or changed object ID"]
            if before["id"] in objects:
                return ["duplicate moved or imported object ID"]
            objects.add(before["id"])
        elif "previous_address" in item:
            return ["undeclared move"]
        if kind == "import":
            if change.get("importing") != {"id": op["object_id"]}:
                return ["import ID mismatch"]
        elif "importing" in change:
            return ["undeclared import"]
    return []


def main(argv):
    if len(argv) != 4:
        return 2
    try:
        def read(path):
            raw = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
            return json.loads(raw, object_pairs_hook=unique)
        errors = validate(*map(read, argv[1:]))
    except (OSError, ValueError, RecursionError):
        print("ERROR reading JSON", file=sys.stderr)
        return 2
    if errors:
        print("DENY", errors[0], file=sys.stderr)
        return 1
    print("PASS declared operations and selected plan fields only")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
