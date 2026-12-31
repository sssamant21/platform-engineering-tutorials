"""Educational JSON input policy; not a Terraform HCL or plan parser."""
import ipaddress
import json
import re
import sys
from pathlib import Path

NAME = re.compile(r"^[a-z][a-z0-9-]*$")

PRIVATE = tuple(ipaddress.ip_network(cidr) for cidr in
                ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)


def validate(data, policy):
    if not isinstance(data, dict) or not isinstance(policy, dict):
        return ["inputs and policy must be objects"]
    minimum = policy.get("min_production_replicas")
    if (set(policy) != {"allowed_environments", "min_production_replicas", "require_private_ipv4"}
            or policy["allowed_environments"] != ["dev", "staging", "prod"]
            or policy["require_private_ipv4"] is not True
            or type(minimum) is not int or not 3 <= minimum <= 12):
        return ["invalid lab policy"]
    errors = []
    if set(data) - {"environment", "service", "owner", "network_cidr", "services", "tags"}:
        errors.append("unexpected input key")
    tags = data.get("tags", {})
    if not isinstance(tags, dict) or not all(isinstance(v, str) for v in tags.values()):
        errors.append("invalid tags")
    env = data.get("environment")
    if env not in policy.get("allowed_environments", []):
        errors.append("invalid environment")
    service = data.get("service")
    if not isinstance(service, str) or not NAME.fullmatch(service):
        errors.append("invalid service name")
    owner = data.get("owner")
    if not isinstance(owner, str) or not owner.strip():
        errors.append("missing owner")
    services = data.get("services")
    if not isinstance(services, dict) or not services:
        return errors + ["services must be a nonempty map"]
    seen = set()
    for key, spec in services.items():
        if not isinstance(key, str) or not NAME.fullmatch(key):
            errors.append(f"invalid service key {key}")
        normalized = key.lower() if isinstance(key, str) else str(key)
        if normalized in seen:
            errors.append(f"duplicate canonical service name {normalized}")
        seen.add(normalized)
        if not isinstance(spec, dict):
            errors.append(f"{key}: invalid service definition")
            continue
        if set(spec) != {"replicas", "enabled", "tier"}:
            errors.append("unexpected or missing service field")
        if not isinstance(spec.get("tier"), str) or not spec["tier"].strip():
            errors.append("invalid tier")
        count = spec.get("replicas")
        if type(count) is not int or count < 1 or count > 12:
            errors.append(f"{key}: invalid replicas")
        if type(spec.get("enabled")) is not bool:
            errors.append(f"{key}: enabled must be boolean")
        if env == "prod" and spec.get("enabled") is True and (type(count) is not int or count < minimum):
            errors.append(f"{key}: production replica minimum not met")
    if not any(isinstance(v, dict) and v.get("enabled") is True for v in services.values()):
        errors.append("enable at least one service")
    try:
        raw = data.get("network_cidr")
        network = ipaddress.IPv4Network(raw, strict=True)
        if str(network) != raw or not any(network.subnet_of(block) for block in PRIVATE):
            errors.append("expected a canonical RFC 1918 network")
    except (ValueError, TypeError):
        errors.append("invalid network CIDR")
    return errors

def main(argv):
    if len(argv) != 3:
        print("Usage: python3 expression_policy.py <inputs-json> <policy-json>")
        return 1
    try:
        data, policy = read(argv[1]), read(argv[2])
        errors = validate(data, policy)
        if isinstance(data, dict) and Path(argv[1]).name != str(data.get("environment")) + ".tfvars.json":
            errors.append("environment must match filename")
    except (OSError, ValueError) as exc:
        print("DENY:", type(exc).__name__)
        return 1
    for error in errors:
        print("DENY:", error)
    if errors:
        return 1
    print("PASS: educational expression policy")
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
