"""Educational JSON input + Terraform plan JSON gate. No external approvals checked."""
import json
import re
import sys
from pathlib import Path

NAME = re.compile(r"^[a-z][a-z0-9-]*$")


def validate(inputs, plan, policy):
    if not all(isinstance(v, dict) for v in (inputs, plan, policy)):
        return ["inputs, plan and policy must be objects"]
    return check_inputs(inputs, policy) or check_plan(inputs, plan)


def check_inputs(inputs, policy):
    errors = []
    allowed = policy.get("allowed_environments")
    zones_allowed = policy.get("allowed_zones")
    minimum = policy.get("min_production_replicas")
    maximum = policy.get("max_workloads")
    if (set(policy) != {"allowed_environments", "allowed_zones", "min_production_replicas", "max_workloads", "deny_deletes"}
            or allowed != ["dev", "staging", "prod"] or zones_allowed != ["a", "b", "c"]
            or type(minimum) is not int or not 3 <= minimum <= 12
            or type(maximum) is not int or not 1 <= maximum <= 30):
        return ["invalid capstone policy"]
    if policy.get("deny_deletes") is not True:
        errors.append("deny_deletes must be true")
    if errors:
        return errors
    if set(inputs) != {"environment", "owner", "change_ticket", "services", "zones", "tags", "database"}:
        errors.append("unexpected or missing input")
    tags = inputs.get("tags")
    if not isinstance(tags, dict) or any(not isinstance(v, str) for v in tags.values()):
        errors.append("invalid tags")
    env = inputs.get("environment")
    if env not in allowed:
        errors.append("invalid environment")
    for field in ("owner", "change_ticket"):
        if not isinstance(inputs.get(field), str) or not inputs[field].strip():
            errors.append(f"missing {field}")
    zones = inputs.get("zones")
    if not isinstance(zones, list) or not zones:
        errors.append("zones must be a nonempty list")
        zones = []
    if any(not isinstance(z, str) or z not in zones_allowed for z in zones):
        errors.append("invalid zone")
    if len(zones) != len(set(str(z) for z in zones)):
        errors.append("duplicate zones")
    services = inputs.get("services")
    if not isinstance(services, dict) or not services:
        errors.append("services must be a nonempty map")
        services = {}
    if len(services) > 10:
        errors.append("at most ten services")
    active = 0
    for name, spec in services.items():
        if not isinstance(name, str) or not NAME.fullmatch(name):
            errors.append(f"invalid service name {name}")
        if not isinstance(spec, dict):
            errors.append(f"{name}: invalid specification")
            continue
        if set(spec) != {"replicas", "enabled", "tier"}:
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
            if env == "prod" and (type(replicas) is not int or replicas < minimum):
                errors.append(f"{name}: production replica minimum not met")
    if active == 0:
        errors.append("no enabled services")
    if active * len(zones) > maximum:
        errors.append("workload matrix exceeds cap")
    database = inputs.get("database")
    if not isinstance(database, dict):
        errors.append("database must be an object")
        database = {}
    if set(database) != {"replicas", "backup_enabled", "encrypted", "deletion_protection"}:
        errors.append("unexpected or missing database field")
    db_replicas = database.get("replicas")
    if type(db_replicas) is not int or not 0 <= db_replicas <= 12:
        errors.append("invalid database replicas")
    for field in ("backup_enabled", "encrypted", "deletion_protection"):
        if type(database.get(field)) is not bool:
            errors.append(f"invalid database {field}")
    if env == "prod":
        if type(db_replicas) is not int or db_replicas < minimum:
            errors.append("production database replica minimum not met")
        for field in ("backup_enabled", "encrypted", "deletion_protection"):
            if database.get(field) is not True:
                errors.append(f"production database requires {field}")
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
    rows = {}
    tags = dict(data.get("tags", {"managed_by": "terraform"}),
                environment=data["environment"], owner=data["owner"])
    for name, svc in sorted(data["services"].items()):
        if svc["enabled"]:
            for zone in sorted(data["zones"]):
                key = f"{name}@{zone}"
                rows[key] = dict(key=key, name=name, zone=zone, tier=svc["tier"],
                                 replicas=svc["replicas"], environment=data["environment"], tags=tags)
    audit = dict(environment=data["environment"], owner=data["owner"],
                 workload_keys=sorted(rows), change_ticket=data["change_ticket"], database=data["database"])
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
    variables = plan.get("variables")
    if (not isinstance(variables, dict) or set(variables) != set(data)
            or any(not isinstance(v, dict) or "value" not in v for v in variables.values())
            or json.dumps({k: v["value"] for k, v in variables.items()}, sort_keys=True)
            != json.dumps(data, sort_keys=True)):
        return ["plan variables differ from reviewed inputs"]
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
    if len(argv) != 4:
        print("Usage: python3 capstone_policy.py <inputs-json> <plan-json-or-> <policy-json>")
        return 1
    try:
        def read(path):
            text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
            return json.loads(text, object_pairs_hook=unique)
        inputs, plan, policy = map(read, argv[1:])
        if isinstance(inputs, dict) and Path(argv[1]).name != str(inputs.get("environment")) + ".tfvars.json":
            print("DENY: environment must match filename")
            return 1
        errors = validate(inputs, plan, policy)
    except (OSError, ValueError, RecursionError) as exc:
        print("DENY:", type(exc).__name__)
        return 1
    for error in errors:
        print("DENY:", error)
    if errors:
        return 1
    print("PASS: educational IaC Part 04 capstone policy")
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
