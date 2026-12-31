"""Offline checks for the four-resource Chapter 015 exercise only."""
import json
import re
import sys
from pathlib import Path

RESOURCES = {
    "terraform_data.seed": ("seed", None),
    'terraform_data.service["api"]': ("service", "api"),
    'terraform_data.service["worker"]': ("service", "worker"),
    "terraform_data.audit": ("audit", None),
}
OUTPUTS = {"service_names", "audit_record"}


def validate(plan, policy):
    if not isinstance(plan, dict) or not isinstance(policy, dict):
        return ["plan and policy must be objects"]
    errors = []
    version = plan.get("format_version")
    if not isinstance(version, str) or not re.fullmatch(r"1[.][0-9]+", version):
        errors.append("unsupported plan JSON format")
    if plan.get("errored", False) is not False or plan.get("complete", True) is not True:
        errors.append("errored or incomplete plan")
    if any(plan.get(k) for k in ("deferred_changes", "action_invocations", "resource_drift")):
        errors.append("deferred changes, actions or drift require separate review")
    for field in ("change_ticket", "owner"):
        if not isinstance(policy.get(field), str) or not policy[field].strip():
            errors.append(f"missing {field}")
    kind = policy.get("service_kind")
    if kind not in ("platform", "database", "rds"):
        errors.append("unsupported service_kind")
    env = policy.get("environment")
    if env not in ("dev", "staging", "prod"):
        errors.append("invalid policy environment")
    variables = plan.get("variables")
    target = variables.get("environment") if isinstance(variables, dict) else None
    if not isinstance(target, dict) or target.get("value") != env:
        errors.append("plan environment missing or inconsistent with policy")
    if policy.get("allow_deletes") is not False:
        errors.append("deletes must be explicitly disabled")
    for flag in ("dbre_approved", "production_approved"):
        if type(policy.get(flag)) is not bool:
            errors.append(f"{flag} must be boolean")

    changes = plan.get("resource_changes")
    outputs = plan.get("output_changes")
    if not isinstance(changes, list) or not isinstance(outputs, dict):
        return errors + ["expected resource_changes list and output_changes object"]
    if set(outputs) != OUTPUTS:
        errors.append("unexpected or missing lab outputs")
    seen = set()
    entries = []
    for i, resource in enumerate(changes):
        if not isinstance(resource, dict):
            errors.append(f"resource_changes[{i}] invalid")
            continue
        address = resource.get("address")
        if not isinstance(address, str) or address not in RESOURCES or address in seen:
            errors.append(f"resource_changes[{i}] unexpected or duplicate address")
        else:
            seen.add(address)
            name, key = RESOURCES[address]
            if (resource.get("mode") != "managed" or resource.get("type") != "terraform_data"
                    or resource.get("name") != name or resource.get("index") != key
                    or (key is None and "index" in resource)):
                errors.append(f"resource_changes[{i}] inconsistent identity")
        if any(k in resource for k in ("previous_address", "deposed")):
            errors.append("resource moves and deposed objects need separate review")
        entries.append(resource.get("change"))
    if seen != set(RESOURCES):
        errors.append("missing lab resources")
    entries.extend(outputs.values())
    changed = False
    for i, change in enumerate(entries):
        actions = change.get("actions") if isinstance(change, dict) else None
        if isinstance(change, dict) and change.get("importing") is not None:
            errors.append("imports require separate review")
        if isinstance(actions, list) and "delete" in actions:
            errors.append(f"entry {i}: destructive action prohibited")
        elif actions not in (["no-op"], ["create"], ["update"]):
            errors.append(f"entry {i}: missing or invalid actions")
        elif actions != ["no-op"]:
            changed = True
    if "applyable" in plan and (type(plan["applyable"]) is not bool or
                                (changed and not plan["applyable"])):
        errors.append("invalid applyable flag or changes cannot be applied")
    if env == "prod" and changed:
        if policy.get("production_approved") is not True:
            errors.append("production approval required")
        if kind in ("database", "rds") and policy.get("dbre_approved") is not True:
            errors.append("production database DBRE approval required")
    return errors


def unique_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate field")
    return obj


def load(path):
    if path == "-":
        return json.load(sys.stdin, object_pairs_hook=unique_fields)
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique_fields)


def main(argv):
    if len(argv) != 3:
        print("Usage: python3 capstone_policy.py <plan-json> <policy-json>")
        return 1
    try:
        errors = validate(load(argv[1]), load(argv[2]))
    except (OSError, ValueError, RecursionError):
        print("DENY: invalid or unreadable input")
        return 1
    for error in errors:
        print("DENY:", error)
    if errors:
        return 1
    print("PASS: educational plan checks only. No deployment authorized.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
