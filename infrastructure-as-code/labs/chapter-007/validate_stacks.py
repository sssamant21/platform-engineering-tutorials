"""Validate fictional IaC stack boundaries. Not a cloud authorization control."""
import json
import re
import sys
from pathlib import Path

REQUIRED = ("id", "cloud", "environment", "owner", "service", "cost_center", "backend_key", "state", "auto_apply", "approvals", "data_bearing")
ENVIRONMENTS = {"dev", "staging", "prod"}
CLOUDS = {"aws", "azure", "gcp"}

def validate(document):
    if not isinstance(document, dict) or not isinstance(document.get("stacks"), list) or not document["stacks"]:
        return ["stacks must be a nonempty list"]
    errors, ids, keys = [], set(), set()
    for index, item in enumerate(document["stacks"]):
        prefix = f"stacks[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{prefix}: must be object")
            continue
        for field in REQUIRED:
            if field not in item:
                errors.append(f"{prefix}: missing {field}")
        for field in ("id", "owner", "service", "cost_center", "backend_key"):
            if not isinstance(item.get(field), str) or not item[field].strip():
                errors.append(f"{prefix}: invalid {field}")
        if not isinstance(item.get("cloud"), str) or item["cloud"] not in CLOUDS:
            errors.append(f"{prefix}: invalid cloud")
        if not isinstance(item.get("environment"), str) or item["environment"] not in ENVIRONMENTS:
            errors.append(f"{prefix}: invalid environment")
        for field, seen in (("id", ids), ("backend_key", keys)):
            value = item.get(field)
            if isinstance(value, str):
                if value in seen:
                    errors.append(f"{prefix}: duplicate {field}")
                seen.add(value)
        cloud, env = item.get("cloud"), item.get("environment")
        stack_id = item.get("id")
        stem = f"{cloud}-{env}-"
        if not isinstance(stack_id, str) or not stack_id.startswith(stem):
            errors.append(f"{prefix}: id must match cloud and environment")
        else:
            slug = stack_id[len(stem):]
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
                errors.append(f"{prefix}: invalid stack slug")
            if item.get("backend_key") != f"iac/{cloud}/{env}/{slug}.tfstate":
                errors.append(f"{prefix}: backend_key must match stack id")
        service = item.get("service")
        if service not in ("database", "rds", "network", "kubernetes"):
            errors.append(f"{prefix}: unknown service classification")
        if not isinstance(item.get("data_bearing"), bool):
            errors.append(f"{prefix}: data_bearing must be boolean")
        if service in ("database", "rds") and item.get("data_bearing") is not True:
            errors.append(f"{prefix}: database must be data-bearing")
        state = item.get("state")
        if not isinstance(state, dict) or any(state.get(k) is not True for k in ("encrypted", "locking", "versioning")):
            errors.append(f"{prefix}: state encryption, locking and versioning required")
        if not isinstance(item.get("auto_apply"), bool):
            errors.append(f"{prefix}: auto_apply must be boolean")
        approvals = item.get("approvals")
        if not isinstance(approvals, list) or any(not isinstance(a, str) or not a.strip() for a in approvals):
            errors.append(f"{prefix}: approvals must be a list of strings")
            approvals = []
        if item.get("environment") == "prod":
            if item.get("auto_apply") is not False:
                errors.append(f"{prefix}: production auto_apply prohibited")
            if "service-owner" not in approvals:
                errors.append(f"{prefix}: production service-owner approval required")
            if item.get("data_bearing") is True and "dbre" not in approvals:
                errors.append(f"{prefix}: DBRE approval required for data-bearing production stack")
    return errors

def unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate inventory field")
    return result


def main(argv):
    if len(argv) != 2:
        print("Usage: python3 validate_stacks.py stacks.json")
        return 1
    try:
        document = json.loads(Path(argv[1]).read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    except (OSError, ValueError, RecursionError):
        print("DENY: invalid or unreadable inventory")
        return 1
    errors = validate(document)
    for error in errors:
        print("DENY:", error)
    if errors:
        return 1
    print("PASS: inventory declarations only. Cloud isolation unverified.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
