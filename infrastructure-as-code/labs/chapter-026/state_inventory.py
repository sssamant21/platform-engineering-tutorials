"""Narrow v4 lab reader. Report approved metadata only, never raw state."""
import json
import re
import sys
from pathlib import Path

LINEAGE = re.compile(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}")
VERSION = re.compile(r"1[.](?:[5-9]|[1-9][0-9]{1,5})[.](?:0|[1-9][0-9]{0,5})")
NAMES = ("network", "database", "application")
PROVIDER = 'provider["terraform.io/builtin/terraform"]'


def unique(items):
    obj = {}
    for k, v in items:
        if k in obj:
            raise ValueError("duplicate JSON key")
        obj[k] = v
    return obj


def inspect(state, policy, target="dev", previous=None):
    if not isinstance(state, dict) or not isinstance(policy, dict):
        return {}, ["expected JSON objects"]
    if (policy.get("supported_state_versions") != [4]
            or type(policy["supported_state_versions"][0]) is not int
            or policy.get("min_terraform_version") != "1.5.0"
            or policy.get("allowed_resource_types") != ["terraform_data"]
            or policy.get("allowed_modes") != ["managed"]
            or policy.get("required_resource_names") != list(NAMES)
            or policy.get("allowed_environments") != ["dev", "prod"]
            or policy.get("owners") != {"dev": "platform-sre", "prod": "dbre-team"}
            or type(policy.get("min_serial")) is not int or policy["min_serial"] < 0):
        return {}, ["invalid lab policy"]
    if target not in policy["allowed_environments"]:
        return {}, ["invalid target"]
    serial, lineage = state.get("serial"), state.get("lineage")
    version = state.get("terraform_version")
    if type(state.get("version")) is not int or state["version"] != 4:
        return {}, ["unsupported raw state format"]
    if type(serial) is not int or not policy["min_serial"] <= serial < 2**64:
        return {}, ["invalid serial"]
    if not isinstance(lineage, str) or not LINEAGE.fullmatch(lineage):
        return {}, ["invalid lineage"]
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        return {}, ["unsupported recorded CLI version"]
    if previous is not None:
        if (not isinstance(previous, dict) or previous.get("lineage") != lineage
                or type(previous.get("serial")) is not int
                or not 0 <= previous["serial"] <= serial):
            return {}, ["lineage mismatch or serial regression"]
    resources = state.get("resources")
    if not isinstance(resources, list) or len(resources) != len(NAMES):
        return {}, ["expected three root resources"]
    ids = {}
    for row in resources:
        if (not isinstance(row, dict) or row.get("name") not in NAMES or row["name"] in ids
                or "module" in row or row.get("mode") != "managed"
                or row.get("type") != "terraform_data" or row.get("provider") != PROVIDER):
            return {}, ["unexpected binding or provider"]
        instances = row.get("instances")
        if not isinstance(instances, list) or len(instances) != 1:
            return {}, ["expected one instance per lab record"]
        instance = instances[0]
        if (not isinstance(instance, dict) or type(instance.get("schema_version")) is not int
                or instance["schema_version"] != 0 or "index_key" in instance
                or "deposed" in instance or "status" in instance):
            return {}, ["invalid, indexed, tainted or deposed instance"]
        attrs = instance.get("attributes")
        rid = attrs.get("id") if isinstance(attrs, dict) else None
        if not isinstance(rid, str) or not rid.strip() or rid in ids.values():
            return {}, ["missing or duplicate object ID"]
        ids[row["name"]] = rid
    outputs = state.get("outputs")
    if (not isinstance(outputs, dict) or set(outputs) != {"environment", "resource_contract"}
            or any(not isinstance(o, dict) for o in outputs.values())
            or outputs["environment"].get("value") != target):
        return {}, ["unexpected outputs or environment"]
    records = outputs["resource_contract"].get("value")
    if (not isinstance(records, dict) or set(records) != set(NAMES)
            or any(not isinstance(v, dict) or v.get("environment") != target for v in records.values())):
        return {}, ["invalid record scope"]
    network, db, app = (records[k] for k in NAMES)
    if (network.get("owner") != policy["owners"][target] or app.get("owner") != network["owner"]
            or network.get("subnet") != "subnet-lab-" + target or db.get("subnet") != network["subnet"]
            or app.get("database_id") != ids["database"]):
        return {}, ["owner, subnet or database reference mismatch"]
    if (type(db.get("replicas")) is not int or db["replicas"] < 1
            or type(db.get("backup_enabled")) is not bool or db.get("tier") not in ("standard", "premium")
            or (target == "prod" and (db["replicas"] < 3 or not db["backup_enabled"] or db["tier"] != "premium"))):
        return {}, ["invalid database contract"]
    return {"serial": serial, "lineage": lineage, "terraform_version": version,
            "resource_addresses": sorted("terraform_data." + n for n in NAMES),
            "output_names": sorted(outputs)}, []


def main(argv):
    if len(argv) not in (4, 5):
        print("Usage: python3 state_inventory.py <state-or-> <policy> <dev|prod> [prior-inventory]")
        return 2
    try:
        def read(path):
            return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)
        state = json.load(sys.stdin, object_pairs_hook=unique) if argv[1] == "-" else read(argv[1])
        previous = read(argv[4]) if len(argv) == 5 else None
        if len(argv) == 5 and not isinstance(previous, dict):
            raise ValueError("invalid inventory")
        meta, errors = inspect(state, read(argv[2]), argv[3], previous)
    except (OSError, ValueError, RecursionError):
        print("ERROR reading JSON", file=sys.stderr)
        return 2
    if errors:
        print("DENY", errors[0], file=sys.stderr)
        return 1
    print(json.dumps(meta, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
