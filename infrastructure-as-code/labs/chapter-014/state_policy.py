"""Read-only inventory checks for this lab's show -json state subset."""
import json
import re
import sys
from pathlib import Path


def flatten(module, prefix="", visited=None):
    if not isinstance(module, dict):
        raise ValueError("module must be object")
    if visited is None:
        visited = set()
    if prefix in visited:
        raise ValueError("duplicate module address")
    visited.add(prefix)
    resources = module.get("resources", [])
    children = module.get("child_modules", [])
    if not isinstance(resources, list) or not isinstance(children, list):
        raise ValueError("resources and child_modules must be lists")
    result = [(prefix, resource) for resource in resources]
    for child in children:
        addr = child.get("address") if isinstance(child, dict) else None
        if not isinstance(addr, str) or not re.fullmatch(
                re.escape(prefix) + r"module[.][a-zA-Z_][a-zA-Z0-9_-]*", addr):
            raise ValueError("invalid child module address for this lab")
        result.extend(flatten(child, addr + ".", visited))
    return result


def validate(state, policy):
    if not isinstance(state, dict) or not isinstance(policy, dict):
        return ["state and policy must be objects"]
    version = state.get("format_version")
    if not isinstance(version, str) or not re.fullmatch(r"1[.][0-9]+", version):
        return ["unsupported state JSON format"]
    values = state.get("values")
    if not isinstance(values, dict) or not isinstance(values.get("root_module"), dict):
        return ["missing values.root_module (expected terraform show -json state)"]
    try:
        resources = flatten(values["root_module"])
    except (ValueError, RecursionError):
        return ["invalid or unsupported module structure"]
    errors = []
    expected = policy.get("expected_addresses")
    if not isinstance(expected, list) or not expected or any(
            not isinstance(a, str) or not a.strip() for a in expected):
        return ["expected_addresses must be nonempty strings"]
    if len(set(expected)) != len(expected):
        errors.append("duplicate expected address")
    if policy.get("environment") not in ("dev", "staging", "prod"):
        errors.append("invalid expected environment")
    if policy.get("allow_unexpected") is not False or policy.get("require_owner") is not True:
        errors.append("lab requires exact inventory and owners")
    seen = set()
    for i, (prefix, resource) in enumerate(resources):
        label = f"resource[{i}]"
        if not isinstance(resource, dict) or resource.get("mode") != "managed":
            errors.append(f"{label}: expected managed resource")
            continue
        address = resource.get("address")
        if not isinstance(address, str) or not address.strip():
            errors.append(f"{label}: invalid address")
            continue
        if address in seen:
            errors.append(f"{label}: duplicate address")
        seen.add(address)
        if resource.get("type") != "terraform_data":
            errors.append(f"{label}: unexpected resource type")
        # Compare complete strings for known lab targets only.
        targets = {
            prefix + "terraform_data.seed": ("seed", None),
            prefix + "terraform_data.foundation": ("foundation", None),
            prefix + 'terraform_data.service["api"]': ("service", "api"),
            prefix + 'terraform_data.service["worker"]': ("service", "worker"),
        }
        if address not in targets:
            errors.append(f"{label}: unsupported address or wrong module")
            continue
        name, key = targets[address]
        if (resource.get("name") != name or resource.get("index") != key
                or (key is None and "index" in resource)):
            errors.append(f"{label}: address and instance fields disagree")
        attrs = resource.get("values")
        metadata = attrs.get("input") if isinstance(attrs, dict) else None
        if not isinstance(metadata, dict):
            errors.append(f"{label}: missing input metadata")
            continue
        if key is not None and metadata.get("name") != key:
            errors.append(f"{label}: service name mismatch")
        if metadata.get("environment") != policy.get("environment"):
            errors.append(f"{label}: environment mismatch")
        owner = metadata.get("owner")
        if not isinstance(owner, str) or not owner.strip():
            errors.append(f"{label}: missing owner")
    if set(expected) - seen:
        errors.append("missing expected address")
    if seen - set(expected):
        errors.append("unexpected address")
    return errors


def unique_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON field")
    return obj


def main(argv):
    if len(argv) != 3:
        print("Usage: python3 state_policy.py <show-json-or-> <policy-json>")
        return 1
    try:
        text = sys.stdin.read() if argv[1] == "-" else Path(argv[1]).read_text(encoding="utf-8")
        state = json.loads(text, object_pairs_hook=unique_fields)
        policy = json.loads(Path(argv[2]).read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
        errors = validate(state, policy)
    except (OSError, ValueError, RecursionError):
        print("DENY: unreadable or invalid input")
        return 1
    for error in errors:
        print("DENY:", error)
    if errors:
        return 1
    print("PASS: lab state inventory only")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
