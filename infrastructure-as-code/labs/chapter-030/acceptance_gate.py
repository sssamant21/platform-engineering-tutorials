"""Validate a deliberately narrow, synthetic four-resource update exercise."""
import hashlib
import sys
from pathlib import Path

from snapshot_summary import decode, parse

CONTROLS = set(['state_backup_verified', 'exclusive_lock_verified', 'writers_frozen', 'encryption_verified', 'versioning_verified', 'audit_verified', 'restore_tested', 'identity_scoped', 'application_health_verified'])
FIELDS = set(['change_ticket', 'environment', 'source_backend', 'dr_backend', 'lineage', 'serial', 'snapshot_sha256', 'resource_addresses'])
EXPECTED = {"terraform_data." + name for name in ("network", "database", "application", "audit")}


def check_plan(plan):
    if (set(plan) != {"format_version", "complete", "errored", "applyable", "resource_changes"}
            or plan["format_version"] != "1.2" or plan["complete"] is not True
            or plan["errored"] is not False or plan["applyable"] is not True):
        return ["unsupported or incomplete exercise plan"]
    changes = plan["resource_changes"]
    if not isinstance(changes, list) or len(changes) != len(EXPECTED):
        return ["expected four resource changes"]
    seen = set()
    for item in changes:
        if (not isinstance(item, dict) or set(item) != {"address", "mode", "type", "change"}
                or item["mode"] != "managed" or item["type"] != "terraform_data"):
            return ["invalid resource entry"]
        address = item["address"]
        if not isinstance(address, str) or address not in EXPECTED or address in seen:
            return ["unknown or duplicate address"]
        seen.add(address)
        change = item["change"]
        expected = ["update"] if address == "terraform_data.database" else ["no-op"]
        if not isinstance(change, dict) or change != {"actions": expected}:
            return ["unexpected action or change metadata"]
    return []


def check_snapshot(raw, manifest):
    if not isinstance(raw, bytes):
        return ["missing snapshot bytes"]
    try:
        state = parse(raw)
    except (ValueError, RecursionError):
        return ["invalid snapshot"]
    if (hashlib.sha256(raw).hexdigest() != manifest.get("snapshot_sha256")
            or state["lineage"] != manifest.get("snapshot_lineage")
            or type(manifest.get("snapshot_serial")) is not int
            or state["serial"] != manifest["snapshot_serial"]):
        return ["snapshot digest or history mismatch"]
    seen, ids = set(), set()
    for resource in state["resources"]:
        instances = resource.get("instances")
        if (set(resource) != {"mode", "type", "name", "instances"}
                or resource["mode"] != "managed" or resource["type"] != "terraform_data"
                or not isinstance(resource["name"], str) or not isinstance(instances, list)
                or len(instances) != 1 or not isinstance(instances[0], dict)
                or set(instances[0]) != {"attributes"}):
            return ["unsupported snapshot resource"]
        addr = "terraform_data." + resource["name"]
        attrs = instances[0]["attributes"]
        identity = attrs.get("id") if isinstance(attrs, dict) else None
        if (addr in seen or not isinstance(identity, str) or not identity.strip()
                or identity != identity.strip() or identity in ids):
            return ["duplicate address or invalid object identity"]
        seen.add(addr)
        ids.add(identity)
    return [] if seen == EXPECTED else ["snapshot inventory mismatch"]


def validate(m, plan, policy, raw):
    if not all(isinstance(x, dict) for x in (m, plan, policy)):
        return ["expected three JSON objects"]
    for key in ("allowed_environments", "allowed_resource_types", "required_controls"):
        values = policy.get(key)
        if not isinstance(values, list) or not values or not all(isinstance(v, str) for v in values):
            return ["invalid policy list"]
    if (set(policy["required_controls"]) != CONTROLS
            or policy["allowed_resource_types"] != ["terraform_data"]
            or any(policy.get(k) is not True for k in ("require_ticket",
                    "require_distinct_dr_destination", "deny_destructive_actions"))):
        return ["unsafe policy"]
    approved = policy.get("approved")
    if (not isinstance(approved, dict) or set(approved) != FIELDS
            or type(approved["serial"]) is not int or type(m.get("serial")) is not int
            or any(m.get(k) != approved[k] for k in FIELDS)):
        return ["evidence differs from approved baseline"]
    errors = []
    if (m.get("environment") not in policy["allowed_environments"]
            or m.get("environment") not in ("dev", "staging", "prod")):
        errors.append("unexpected environment")
    for field in ("source_backend", "dr_backend", "change_ticket"):
        value = m.get(field)
        if not isinstance(value, str) or not value or value != value.strip():
            errors.append("invalid " + field)
    if m.get("source_backend") == m.get("dr_backend"):
        errors.append("duplicate backend")
    addresses = m.get("resource_addresses")
    if (not isinstance(addresses, list) or len(addresses) != len(EXPECTED)
            or not all(isinstance(a, str) for a in addresses) or set(addresses) != EXPECTED):
        errors.append("invalid inventory")
    if m.get("lineage") != m.get("snapshot_lineage") or m.get("serial") != m.get("snapshot_serial"):
        errors.append("state history mismatch")
    if m.get("controls") != dict.fromkeys(CONTROLS, True) or any(
            m["controls"][k] is not True for k in CONTROLS):
        errors.append("missing or unverified controls")
    for key, limit in (("retention_days", "min_retention_days"),
                       ("rpo_minutes", "max_rpo_minutes"), ("rto_minutes", "max_rto_minutes")):
        value, bound = m.get(key), policy.get(limit)
        if (type(value) is not int or type(bound) is not int or min(value, bound) <= 0
                or (value < bound if limit.startswith("min") else value > bound)):
            errors.append("invalid " + key)
    return errors + check_snapshot(raw, m) + check_plan(plan)


def main(argv):
    if len(argv) != 5:
        print("Usage: acceptance_gate.py MANIFEST PLAN POLICY SNAPSHOT", file=sys.stderr)
        return 2
    try:
        docs = [decode(Path(x).read_bytes()) for x in argv[1:4]]
        errors = validate(*docs, Path(argv[4]).read_bytes())
    except (OSError, ValueError, RecursionError):
        print("Input unavailable or malformed", file=sys.stderr)
        return 2
    for error in errors:
        print("DENY", error)
    if errors:
        return 1
    print("PASS synthetic update exercise only")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
