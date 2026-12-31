"""Narrow exercise checks for the synthetic update and first local dev plan."""
import json
import ipaddress
import sys
from pathlib import Path

AZS = ["us-east-1a", "us-east-1b"]
TIERS = {"public": ("public", 0), "app": ("application", 10), "db": ("database", 20)}
SUBNETS = {f"{prefix}_{label}": {"az": AZS[i], "tier": tier, "cidr": f"10.80.{offset+i}.0/24"}
           for prefix, (tier, offset) in TIERS.items() for i, label in enumerate("ab")}
ADDRESSES = {"terraform_data.vpc_contract", "terraform_data.routing_contract",
             "terraform_data.security_contract"} | {f'terraform_data.subnet_contract["{k}"]' for k in SUBNETS}
DEV = {"environment": "dev", "owner": "platform-sre", "change_ticket": "CHG-NET-DEV",
       "vpc_cidr": "10.80.0.0/16", "az_names": AZS, "subnets": SUBNETS,
       "database_public_ingress": False, "flow_logs_enabled": True, "s3_endpoint_enabled": True}


EXPECTED_INPUTS = {
    "terraform_data.routing_contract": {
        "public_default_route": "internet-gateway", "application_default_route": "same-az-nat",
        "database_default_route": "none", "s3_endpoint_enabled": True},
    "terraform_data.security_contract": {
        "database_public_ingress": False, "flow_logs_enabled": True,
        "database_subnets": ["db_a", "db_b"],
        "database_ingress": {"source_group": "application", "protocol": "tcp", "port": 5432}},
}


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def invalid(_):
    raise ValueError("invalid constant")


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique,
                      parse_constant=invalid)


def matches(values, expected):
    return (isinstance(values, list) and len(values) == len(expected)
            and all(isinstance(v, str) for v in values) and set(values) == expected)


def identity_matches(item, address):
    # Only addresses from ADDRESSES reach this function.
    module, _, resource = address.rpartition("terraform_data.")
    name, bracket, suffix = resource.partition("[")
    if item.get("name") != name:
        return False
    if module:
        if item.get("module_address") != module.rstrip("."):
            return False
    elif "module_address" in item:
        return False
    if bracket:
        return item.get("index") == json.loads(suffix[:-1])
    return "index" not in item


def fully_known(mask):
    if isinstance(mask, dict):
        return all(fully_known(x) for x in mask.values())
    if isinstance(mask, list):
        return all(fully_known(x) for x in mask)
    return mask is False


def plan_errors(plan, dev=False):
    if not isinstance(plan, dict) or plan.get("format_version") != "1.2":
        return ["unsupported plan"]
    # Terraform 1.7 may omit newer status flags.
    for k, want in (("complete", True), ("applyable", True), ("errored", False)):
        if plan.get(k, want if dev else None) is not want:
            return ["invalid plan status"]
    for k in ("deferred_changes", "resource_drift", "action_invocations"):
        if plan.get(k, []) != []:
            return ["unexpected plan operations"]
    if dev:
        variables = plan.get("variables")
        if not isinstance(variables, dict) or set(variables) != set(DEV):
            return ["unexpected dev inputs"]
        for key, wanted in DEV.items():
            entry = variables[key]
            if (not isinstance(entry, dict) or type(entry.get("value")) is not type(wanted)
                    or entry["value"] != wanted):
                return ["wrong dev input"]
    changes = plan.get("resource_changes")
    if not isinstance(changes, list) or len(changes) != len(ADDRESSES):
        return ["incomplete plan"]
    seen = set()
    for item in changes:
        if (not isinstance(item, dict) or item.get("mode") != "managed"
                or item.get("type") != "terraform_data" or "previous_address" in item
                or "deposed" in item):
            return ["invalid resource"]
        address = item.get("address")
        if not isinstance(address, str) or address not in ADDRESSES or address in seen:
            return ["unknown or repeated address"]
        seen.add(address)
        change = item.get("change")
        if not isinstance(change, dict) or "generated_config" in change:
            return ["unexpected change metadata"]
        if dev:
            after = change.get("after")
            unknown = change.get("after_unknown", {})
            if (not identity_matches(item, address) or not isinstance(after, dict)
                    or after.get("triggers_replace") is not None or not isinstance(unknown, dict)
                    or unknown.get("triggers_replace", False) is not False):
                return ["unexpected dev identity or replacement trigger"]
            fields = EXPECTED_INPUTS.get(address, {})
            mask = unknown.get("input", {})
            if fields and (not isinstance(mask, dict)
                           or any(not fully_known(mask.get(k, False)) for k in fields)):
                return ["unresolved required input"]
        action = "create" if dev else ("update" if "routing" in address else "no-op")
        if (not isinstance(change, dict) or change.get("actions") != [action]
                or "importing" in change):
            return ["unexpected action"]
        if dev and (item.get("provider_name") != "terraform.io/builtin/terraform"
                    or change.get("before") is not None):
            return ["unexpected provider or existing object"]
        if dev and address in EXPECTED_INPUTS:
            after = change.get("after")
            values = after.get("input") if isinstance(after, dict) else None
            if not isinstance(values, dict):
                return ["missing route or security intent"]
            for key, expected in EXPECTED_INPUTS[address].items():
                if type(values.get(key)) is not type(expected) or values[key] != expected:
                    return ["unsafe route or security intent"]
    return []


def network(value):
    if not isinstance(value, str):
        raise ValueError("expected IPv4 CIDR string")
    net = ipaddress.IPv4Network(value, strict=True)
    if str(net) != value or not 16 <= net.prefixlen <= 28:
        raise ValueError("invalid network prefix")
    return net


def validate(m, plan, policy):
    if not isinstance(m, dict) or not isinstance(policy, dict):
        return ["invalid input"]
    flags = ("require_ticket", "require_state_isolation", "require_two_azs", "require_private_database",
             "require_flow_logs", "require_s3_endpoint", "require_least_privilege",
             "require_same_az_nat", "deny_destructive_actions")
    if (any(policy.get(k) is not True for k in flags)
            or not matches(policy.get("required_tiers"), {"public", "application", "database"})
            or not matches(policy.get("required_tags"), {"Environment", "Owner", "ManagedBy"})
            or not matches(policy.get("allowed_environments"), {"dev", "staging", "prod"})
            or policy.get("allowed_resource_types") != ["terraform_data"]):
        return ["invalid exercise policy"]
    errors = plan_errors(plan)
    env = m.get("environment")
    if env not in policy["allowed_environments"] or m.get("state_namespace") != f"iac-{env}-network":
        errors.append("environment or namespace mismatch")
    for field in ("owner", "change_ticket"):
        if not isinstance(m.get(field), str) or not m[field].strip():
            errors.append("missing " + field)
    if m.get("tags") != {"Environment":env, "Owner":m.get("owner"), "ManagedBy":"terraform"}:
        errors.append("tag mismatch")
    if not matches(m.get("availability_zones"), set(AZS)):
        errors.append("expected both approved zones")
    subs = m.get("subnets")
    if not isinstance(subs, list) or len(subs) != len(SUBNETS):
        return errors + ["expected six subnets"]
    seen, nets = set(), []
    try:
        vpc = network(m.get("vpc_cidr"))
        ranges = {"dev":"10.80.0.0/16", "staging":"10.85.0.0/16", "prod":"10.90.0.0/16"}
        if str(vpc) != ranges.get(env):
            errors.append("wrong VPC allocation")
        for sub in subs:
            name = sub.get("name") if isinstance(sub, dict) else None
            if not isinstance(name, str) or name not in SUBNETS or name in seen:
                return errors + ["unexpected or repeated subnet"]
            seen.add(name)
            if any(sub.get(k) != SUBNETS[name][k] for k in ("tier", "az")):
                errors.append("unexpected tier or zone for " + name)
            net = network(sub.get("cidr"))
            if not net.subnet_of(vpc) or any(net.overlaps(other) for other in nets):
                errors.append("overlap or out-of-range subnet " + name)
            nets.append(net)
    except ValueError:
        errors.append("invalid IPv4 CIDR")
    routes = m.get("routes")
    zonal = {"public_default":"igw", "application_default":"same-az-nat",
             "database_default":"none", "nat_by_az":{az:az for az in AZS}}
    isolated = dict(zonal, application_default="endpoints-only", nat_by_az={})
    if routes not in (zonal, isolated):
        errors.append("unexpected routes or NAT placement")
    security = m.get("security")
    flags = ("flow_logs_enabled", "s3_endpoint_enabled", "least_privilege_reviewed")
    if (not isinstance(security, dict)
            or set(security) != set(flags) | {"database_public_ingress", "database_ingress"}
            or security.get("database_public_ingress") is not False
            or any(security.get(k) is not True for k in flags)
            or security.get("database_ingress") != [{"source_group":"application", "protocol":"tcp", "port":5432}]):
        errors.append("invalid security controls or PostgreSQL rule")
    return errors


def main(argv):
    try:
        if len(argv) == 3 and argv[1] == "--initial-dev":
            errors = plan_errors(read(argv[2]), dev=True)
        elif len(argv) == 4:
            errors = validate(*(read(p) for p in argv[1:]))
        else:
            return 2
    except (OSError, ValueError, RecursionError):
        print("Invalid or unreadable input", file=sys.stderr)
        return 2
    for error in errors:
        print("DENY", error)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
