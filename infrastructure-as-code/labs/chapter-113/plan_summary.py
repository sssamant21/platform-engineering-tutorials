"""Restricted plan exercise. Print only counts. Never infer policy compliance."""
import json
import sys

ACTIONS = {("no-op",), ("read",), ("create",), ("update",), ("delete",),
           ("delete", "create"), ("create", "delete")}


def summarize(plan):
    if type(plan) is not dict or plan.get("format_version", "") not in {"1.0", "1.1", "1.2"}:
        raise ValueError("unsupported exercise format")
    if (plan.get("errored", False) is not False or plan.get("complete", True) is not True
            or plan.get("deferred_changes", []) != [] or "planned_values" not in plan
            or type(plan["planned_values"]) is not dict):
        raise ValueError("unusable plan")
    counts = {"observed": 0, "proposed": 0, "destructive": 0, "replacements": 0}
    for field in ("resource_drift", "resource_changes"):
        items = plan.get(field, [])
        if type(items) is not list:
            raise ValueError("expected list")
        for item in items:
            if type(item) is not dict or type(item.get("change")) is not dict:
                raise ValueError("invalid record")
            change = item["change"]
            actions = change.get("actions")
            if (type(actions) is not list or any(type(a) is not str for a in actions)
                    or tuple(actions) not in ACTIONS or "importing" in change
                    or "previous_address" in item):
                raise ValueError("manual review required")
            if actions == ["no-op"]:
                continue
            if field == "resource_drift":
                counts["observed"] += 1
            else:
                counts["proposed"] += 1
                counts["destructive"] += int("delete" in actions)
                counts["replacements"] += int("delete" in actions and "create" in actions)
    return counts


def unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("duplicate key")
    return obj


def reject_constant(value):
    raise ValueError("non-standard JSON number")


if __name__ == "__main__":
    try:
        print(json.dumps(summarize(json.load(sys.stdin, object_pairs_hook=unique, parse_constant=reject_constant)), sort_keys=True))
    except (ValueError, TypeError, RecursionError):
        sys.exit("Unsupported input. Stop and inspect the protected plan.")
