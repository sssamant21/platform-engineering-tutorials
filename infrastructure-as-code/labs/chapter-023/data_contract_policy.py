"""Validate fictional module output metadata against the caller's target."""
import json
import sys
from pathlib import Path


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def validate(contract, policy, target="prod", ticket="CHG-DEMO-PROD"):
    if not isinstance(contract, dict) or not isinstance(policy, dict):
        return ["contract and policy must be objects"]
    if (policy.get("allowed_environments") != ["dev", "staging", "prod"]
            or policy.get("allowed_source_types") != ["module-output"]
            or policy.get("source_identity") != "lab-root/v1"
            or policy.get("supported_schema_versions") != [1]
            or type(policy["supported_schema_versions"][0]) is not int
            or policy.get("required_subnet_keys") != ["primary", "secondary"]
            or policy.get("require_prod_backup") is not True
            or policy.get("require_prod_encryption") is not True):
        return ["invalid v1 lab policy"]
    if target not in policy["allowed_environments"] or contract.get("environment") != target:
        return ["environment mismatch"]
    errors = []
    if set(contract) != {"schema_version", "source_type", "environment", "owner",
                         "change_ticket", "source_identity", "subnets", "database"}:
        errors.append("missing or unexpected contract field")
    if type(contract.get("schema_version")) is not int or contract["schema_version"] != 1:
        errors.append("unsupported schema version")
    if (contract.get("source_type") not in policy["allowed_source_types"]
            or contract.get("source_identity") != policy["source_identity"]):
        errors.append("unexpected producer label")
    for field in ("owner", "change_ticket"):
        value = contract.get(field)
        if not isinstance(value, str) or not value.strip():
            errors.append("missing " + field)
    if not isinstance(ticket, str) or not ticket.strip() or contract.get("change_ticket") != ticket:
        errors.append("change ticket mismatch")
    if contract.get("subnets") != {"primary": f"subnet-lab-{target}-a",
                                  "secondary": f"subnet-lab-{target}-b"}:
        errors.append("unexpected subnet pair")
    db = contract.get("database")
    if not isinstance(db, dict) or set(db) != {"name", "backup_enabled", "encrypted"}:
        return errors + ["invalid database fields"]
    if db["name"] != f"database-{target}":
        errors.append("database name mismatch")
    for key in ("backup_enabled", "encrypted"):
        if type(db[key]) is not bool or (target == "prod" and not db[key]):
            errors.append("invalid database " + key)
    return errors


def main(argv):
    if len(argv) != 5:
        print("Usage: python3 data_contract_policy.py <contract.json|-> <policy.json> <expected-env> <expected-ticket>")
        return 2
    try:
        raw = sys.stdin.read() if argv[1] == "-" else Path(argv[1]).read_text(encoding="utf-8")
        contract = json.loads(raw, object_pairs_hook=unique)
        policy = json.loads(Path(argv[2]).read_text(encoding="utf-8"), object_pairs_hook=unique)
    except (OSError, ValueError, RecursionError):
        print("ERROR reading JSON", file=sys.stderr)
        return 2
    errors = validate(contract, policy, argv[3], argv[4])
    for error in errors:
        print("DENY", error)
    if not errors:
        print("PASS lab contract fields only")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
