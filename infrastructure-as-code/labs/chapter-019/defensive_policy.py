"""Fail-closed educational JSON policy; not a Terraform HCL/plan parser."""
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
    errors = []
    env = data.get("environment")
    allowed = policy.get("allowed_environments")
    minimum = policy.get("min_production_replicas")
    if type(minimum) is not int:
        return ["invalid minimum"]
    if (set(policy) != {"allowed_environments", "require_private_ipv4", "min_production_replicas"}
            or allowed != ["dev", "staging", "prod"] or not 3 <= minimum <= 12
            or policy["require_private_ipv4"] is not True):
        return ["invalid lab policy"]
    fields = {"environment", "service", "owner", "change_ticket", "replicas", "display_name",
              "backup_enabled", "encryption_enabled", "deletion_protection", "database", "network_cidr"}
    if set(data) - fields:
        errors.append("unexpected input key")
    if data.get("display_name") is not None and not isinstance(data["display_name"], str):
        errors.append("invalid display name")
    db = data.get("database")
    if db is None:
        db = {}
    if not isinstance(db, dict) or set(db) - {"replicas", "engine", "backup_enabled"}:
        return ["invalid database object"]
    engine = db.get("engine")
    if engine is not None and (not isinstance(engine, str) or not engine.strip()):
        errors.append("invalid database engine")
    n = db.get("replicas")
    if n is not None and (type(n) is not int or not 1 <= n <= 12):
        errors.append("invalid database replicas")
    backup = db.get("backup_enabled")
    if backup is not None and type(backup) is not bool:
        errors.append("invalid database backup flag")
    if env == "prod":
        if backup is not True:
            errors.append("explicit production database backup required")
        if type(n) is not int or n < minimum:
            errors.append("explicit production database replica minimum required")
    if env not in allowed:
        errors.append("invalid environment")
    name = data.get("service")
    if not isinstance(name, str) or not NAME.fullmatch(name):
        errors.append("invalid service")
    for key in ("owner", "change_ticket"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            errors.append(f"missing {key}")
    count = data.get("replicas")
    if type(count) is not int or count < 1 or count > 12:
        errors.append("invalid replicas")
    for key in ("backup_enabled", "encryption_enabled", "deletion_protection"):
        if type(data.get(key)) is not bool:
            errors.append(f"invalid {key}: must be boolean")
    if env == "prod":
        if type(count) is not int or count < minimum:
            errors.append("production replica minimum not met")
        for key in ("backup_enabled", "encryption_enabled", "deletion_protection"):
            if data.get(key) is not True:
                errors.append(f"production requires {key}")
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
        print("Usage: python3 defensive_policy.py <inputs-json> <policy-json>")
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
    print("PASS: educational defensive policy")
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
