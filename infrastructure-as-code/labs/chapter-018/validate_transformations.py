"""Validate a simplified JSON input contract; NOT an HCL parser."""
import json
import re
import sys
from pathlib import Path

NAME = re.compile(r"^[a-z][a-z0-9-]*$")

def validate(data, policy):
    if not isinstance(data, dict) or not isinstance(policy, dict):
        return ["inputs and policy must be objects"]
    limit = policy.get("max_workloads")
    minimum = policy.get("min_production_replicas")
    if (set(policy) != {"allowed_environments", "allowed_zones", "min_production_replicas", "max_workloads"}
            or policy["allowed_environments"] != ["dev", "staging", "prod"]
            or policy["allowed_zones"] != ["a", "b", "c"]
            or type(limit) is not int or not 1 <= limit <= 30
            or type(minimum) is not int or not 3 <= minimum <= 12):
        return ["invalid lab policy"]
    errors = []
    if set(data) - {"environment", "owner", "zones", "services", "tags"}:
        errors.append("unexpected field")
    tags = data.get("tags", {})
    if not isinstance(tags, dict) or not all(isinstance(v, str) for v in tags.values()):
        errors.append("invalid tags")
    env = data.get("environment")
    if env not in policy.get("allowed_environments", []):
        errors.append("invalid environment")
    owner = data.get("owner")
    if not isinstance(owner, str) or not owner.strip():
        errors.append("missing owner")
    zones = data.get("zones")
    if not isinstance(zones, list) or not zones:
        return errors + ["zones must be a nonempty list"]
    if any(not isinstance(z, str) or z not in policy.get("allowed_zones", []) for z in zones):
        errors.append("invalid zone")
    if len(set(str(z) for z in zones)) != len(zones):
        errors.append("duplicate zones")
    services = data.get("services")
    if not isinstance(services, dict) or not services:
        return errors + ["services must be a nonempty map"]
    if len(services) > 10:
        errors.append("at most ten services")
    seen = set()
    active = 0
    for name, spec in services.items():
        if not isinstance(name, str) or not NAME.fullmatch(name):
            errors.append(f"invalid service name {name}")
        canonical = str(name).lower()
        if canonical in seen:
            errors.append(f"duplicate canonical key {canonical}")
        seen.add(canonical)
        if not isinstance(spec, dict):
            errors.append(f"{name}: invalid specification")
            continue
        if set(spec) != {"enabled", "replicas", "tier"}:
            errors.append("unexpected or missing service field")
        replicas = spec.get("replicas")
        if type(replicas) is not int or not 1 <= replicas <= 12:
            errors.append(f"{name}: invalid replicas")
        if type(spec.get("enabled")) is not bool:
            errors.append(f"{name}: enabled must be boolean")
        if not isinstance(spec.get("tier"), str) or not spec["tier"].strip():
            errors.append(f"{name}: missing tier")
        if spec.get("enabled") is True:
            active += 1
            if env == "prod" and (type(replicas) is not int or replicas < policy.get("min_production_replicas", 3)):
                errors.append(f"{name}: production replica minimum not met")
    if active == 0:
        errors.append("no enabled services")
    if active * len(zones) > policy.get("max_workloads", 30):
        errors.append("workload matrix exceeds policy cap")
    return errors

def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def expected(data):
    """Reconstruct the input records for this lab from validated inputs."""
    rows, tiers = {}, {}
    tags = dict(data.get("tags", {"managed_by": "terraform"}),
                environment=data["environment"], owner=data["owner"])
    for name, svc in sorted(data["services"].items()):
        if svc["enabled"]:
            tiers.setdefault(svc["tier"], []).append(name)
            for zone in sorted(data["zones"]):
                key = f"{name}@{zone}"
                rows[key] = dict(key=key, name=name, zone=zone, tier=svc["tier"],
                                 replicas=svc["replicas"], environment=data["environment"], tags=tags)
    audit = dict(environment=data["environment"], owner=data["owner"],
                 addresses=sorted(rows), tiers=tiers)
    return rows, audit


def fully_known(mask):
    """Terraform encodes known leaves as false or omits them."""
    if isinstance(mask, dict):
        return all(fully_known(v) for v in mask.values())
    if isinstance(mask, list):
        return all(fully_known(v) for v in mask)
    return mask is False


def check_plan(data, plan):
    """Accept only the first, create-only plan from an empty local lab."""
    if (not isinstance(plan, dict) or not isinstance(plan.get("format_version"), str)
            or not re.fullmatch(r"1[.][0-9]+", plan["format_version"])
            or plan.get("errored", False) is not False or plan.get("complete", True) is not True
            or plan.get("applyable", True) is not True or plan.get("deferred_changes")
            or plan.get("resource_drift") or not isinstance(plan.get("resource_changes"), list)):
        return ["invalid or incomplete initial plan"]
    rows, audit = expected(data)
    pending = {f'terraform_data.workload["{k}"]': ("workload", k, row) for k, row in rows.items()}
    pending["terraform_data.audit"] = ("audit", None, audit)
    for item in plan["resource_changes"]:
        if not isinstance(item, dict) or not isinstance(item.get("address"), str):
            return ["malformed change"]
        target = pending.pop(item["address"], None)
        if target is None:
            return ["unexpected or duplicate address"]
        name, index, record = target
        change = item.get("change")
        if (item.get("mode") != "managed" or item.get("type") != "terraform_data"
                or item.get("name") != name or item.get("index") != index or "module_address" in item
                or item.get("provider_name") != "terraform.io/builtin/terraform"
                or "previous_address" in item or "deposed" in item or not isinstance(change, dict)
                or change.get("actions") != ["create"] or change.get("before") is not None
                or "importing" in change or "generated_config" in change or not isinstance(change.get("after"), dict)
                or json.dumps(change["after"].get("input"), sort_keys=True) != json.dumps(record, sort_keys=True)):
            return ["unexpected action, identity or input"]
        # Computed id/output may be unknown. The input must be reviewable.
        mask = change.get("after_unknown", {})
        if (not isinstance(mask, dict) or not fully_known(mask.get("input", False))
                or not fully_known(mask.get("triggers_replace", False))
                or change["after"].get("triggers_replace") is not None):
            return ["unknown input or unreviewed replacement trigger"]
    return ["missing records"] if pending else []


def main(argv):
    if len(argv) != 3 and not (len(argv) == 4 and argv[3] == "--initial-plan"):
        print("Usage: python3 validate_transformations.py <env.tfvars.json> <policy-json> [--initial-plan]")
        return 1
    try:
        data, policy = (json.loads(Path(p).read_text(encoding="utf-8"), object_pairs_hook=unique)
                        for p in argv[1:3])
        errors = validate(data, policy)
        if not errors and Path(argv[1]).name != data["environment"] + ".tfvars.json":
            errors.append("environment must match filename")
        if not errors and len(argv) == 4:
            errors = check_plan(data, json.load(sys.stdin, object_pairs_hook=unique))
    except (OSError, ValueError, RecursionError) as exc:
        print("DENY", type(exc).__name__)
        return 1
    for error in errors:
        print("DENY", error)
    if errors:
        return 1
    print("PASS", "initial plan and inputs" if len(argv) == 4 else "inputs only")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
