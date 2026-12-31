"""Contract checks only. No Google Cloud requests or token validation."""

import sys, json, re
from pathlib import Path

# Pinned teaching inputs. Changes require joint review with the fixtures.
EXPECTED = {
    "allowed_environments": ["dev", "staging", "prod"],
    "allowed_regions": ["us-central1", "us-east1", "us-east4", "us-west1"],
    "allowed_resource_types": ["terraform_data"],
    "deny_destructive_actions": True,
    "deny_public_db": True,
    "deny_secret_payload": True,
    "deny_static_keys": True,
    "max_loss_seconds": 900,
    "max_outage_seconds": 3600,
    "projects": {
        "dev": ["sample-iac-dev-050", "111111111111"],
        "prod": ["sample-iac-prod-050", "222222222222"],
        "staging": ["sample-iac-staging-050", "333333333333"],
    },
    "require_approvals": True,
    "require_dr_test": True,
    "require_ha": True,
    "require_kms_recovery": True,
    "require_pitr": True,
    "require_private_db": True,
    "require_restore_test": True,
    "require_rpo_rto_evidence": True,
    "require_state_isolation": True,
    "require_storage_protection": True,
    "require_ticket": True,
    "required_labels": ["environment", "managed-by", "owner"],
}
DEV = {
    "audit_logs_enabled": True,
    "change_approved": True,
    "change_ticket": "CHG-GCP-DATA-DEV",
    "db_backup_enabled": True,
    "db_connection_pool_reviewed": True,
    "db_ha": True,
    "db_pitr": True,
    "db_private_connectivity": True,
    "db_public_ingress": False,
    "db_replication_reviewed": True,
    "db_restore_tested": True,
    "dbre_approved": True,
    "dr_runbook_tested": True,
    "environment": "dev",
    "kms_enabled": True,
    "kms_recovery_tested": True,
    "kms_service_agent_reviewed": True,
    "loss_seconds": 600,
    "monitoring_enabled": True,
    "outage_seconds": 2700,
    "owner": "platform-dbre",
    "private_dns_reviewed": True,
    "project_id": "sample-iac-dev-050",
    "project_number": "111111111111",
    "region": "us-central1",
    "rpo_rto_measured": True,
    "secret_payload_in_state": False,
    "security_approved": True,
    "static_keys": False,
    "storage_encrypted": True,
    "storage_lifecycle_reviewed": True,
    "storage_public_access_prevention": True,
    "storage_recovery_tested": True,
    "storage_retention_reviewed": True,
    "storage_uniform_access": True,
    "storage_versioning": True,
    "workload_identity": True,
}
NAMES = [
    "terraform_data.database_contract",
    "terraform_data.operations_contract",
    "terraform_data.storage_contract",
    "terraform_data.security_contract",
]

SAFE = {
    "change_ticket": "CHG-GCP-DATA-PROD",
    "database": {
        "db_backup_enabled": True,
        "db_connection_pool_reviewed": True,
        "db_ha": True,
        "db_pitr": True,
        "db_private_connectivity": True,
        "db_public_ingress": False,
        "db_replication_reviewed": True,
        "db_restore_tested": True,
    },
    "drill": {
        "application_passed": True,
        "integrity_passed": True,
        "interrupted_at": 1735725600,
        "recovered_through": 1735725000,
        "service_verified_at": 1735728300,
        "writer_fenced": True,
    },
    "environment": "prod",
    "labels": {
        "environment": "prod",
        "managed-by": "terraform",
        "owner": "platform-dbre",
    },
    "operations": {
        "audit_logs_enabled": True,
        "change_approved": True,
        "dbre_approved": True,
        "dr_runbook_tested": True,
        "monitoring_enabled": True,
        "rpo_rto_measured": True,
        "security_approved": True,
    },
    "owner": "platform-dbre",
    "project_id": "sample-iac-prod-050",
    "project_number": "222222222222",
    "region": "us-east4",
    "security": {
        "kms_enabled": True,
        "kms_recovery_tested": True,
        "kms_service_agent_reviewed": True,
        "private_dns_reviewed": True,
        "secret_payload_in_state": False,
        "static_keys": False,
        "workload_identity": True,
    },
    "state_namespace": "iac-prod-sample-iac-prod-050-data",
    "storage": {
        "storage_encrypted": True,
        "storage_lifecycle_reviewed": True,
        "storage_public_access_prevention": True,
        "storage_recovery_tested": True,
        "storage_retention_reviewed": True,
        "storage_uniform_access": True,
        "storage_versioning": True,
    },
}
FIELDS = {
    "terraform_data.database_contract": [
        "project_id",
        "project_number",
        "region",
        "owner",
        "change_ticket",
        "db_ha",
        "db_pitr",
        "db_backup_enabled",
        "db_restore_tested",
        "db_private_connectivity",
        "db_public_ingress",
        "db_connection_pool_reviewed",
        "db_replication_reviewed",
    ],
    "terraform_data.operations_contract": [
        "project_id",
        "project_number",
        "region",
        "owner",
        "change_ticket",
        "loss_seconds",
        "outage_seconds",
        "monitoring_enabled",
        "audit_logs_enabled",
        "dr_runbook_tested",
        "rpo_rto_measured",
        "dbre_approved",
        "security_approved",
        "change_approved",
    ],
    "terraform_data.security_contract": [
        "project_id",
        "project_number",
        "region",
        "owner",
        "change_ticket",
        "kms_enabled",
        "kms_recovery_tested",
        "kms_service_agent_reviewed",
        "workload_identity",
        "static_keys",
        "secret_payload_in_state",
        "private_dns_reviewed",
    ],
    "terraform_data.storage_contract": [
        "project_id",
        "project_number",
        "region",
        "owner",
        "change_ticket",
        "storage_public_access_prevention",
        "storage_uniform_access",
        "storage_versioning",
        "storage_retention_reviewed",
        "storage_lifecycle_reviewed",
        "storage_encrypted",
        "storage_recovery_tested",
    ],
}


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate key")
    return dict(pairs)


def invalid(value):
    raise ValueError("invalid JSON constant")


def read(path):
    return json.loads(
        Path(path).read_text(encoding="utf-8"),
        object_pairs_hook=unique,
        parse_constant=invalid,
    )


def same(a, b):
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


# Only the dependency field can be unknown in each first-create input.
DEPENDENCY = {'terraform_data.database_contract': None,
 'terraform_data.operations_contract': 'dependency',
 'terraform_data.security_contract': 'dependency',
 'terraform_data.storage_contract': 'dependency'}


def known(mask):
    if isinstance(mask, dict):
        return all(known(value) for value in mask.values())
    if isinstance(mask, list):
        return all(known(value) for value in mask)
    return mask is False


def create_metadata_ok(item, address, change):
    after = change.get("after")
    unknown = change.get("after_unknown")
    if (item.get("name") != address.split(".")[1]
            or "index" in item or "module_address" in item
            or not isinstance(after, dict) or after.get("triggers_replace") is not None
            or not isinstance(unknown, dict) or unknown.get("triggers_replace", False) is not False):
        return False
    mask = unknown.get("input", {})
    dependency = DEPENDENCY[address]
    if not isinstance(mask, dict) or (dependency and mask.get(dependency) is not True):
        return False
    return all(known(v) for k, v in mask.items() if k != dependency)


def plan_errors(plan, dev=False):
    if not isinstance(plan, dict) or plan.get("format_version") != "1.2":
        return ["unsupported plan"]
    for key, want in (("complete", True), ("errored", False), ("applyable", True)):
        if plan.get(key) is not want:
            return ["invalid plan status"]
    for key in ("resource_drift", "deferred_changes", "action_invocations"):
        if plan.get(key, []) != []:
            return ["unexpected operations"]
    if dev and not same(
        plan.get("variables"), {k: {"value": v} for k, v in DEV.items()}
    ):
        return ["unexpected dev inputs"]
    changes = plan.get("resource_changes")
    if not isinstance(changes, list) or len(changes) != len(NAMES):
        return ["incomplete plan"]
    seen = set()
    for item in changes:
        if (
            not isinstance(item, dict)
            or item.get("mode") != "managed"
            or item.get("type") != "terraform_data"
            or "previous_address" in item
            or "deposed" in item
        ):
            return ["unexpected resource"]
        address = item.get("address")
        if address not in NAMES or address in seen:
            return ["unexpected or repeated address"]
        seen.add(address)
        c = item.get("change")
        action = "create" if dev else ("update" if "operations" in address else "no-op")
        if not isinstance(c, dict) or c.get("actions") != [action] or "importing" in c or "generated_config" in c:
            return ["unexpected action"]
        if dev and (
            item.get("provider_name") != "terraform.io/builtin/terraform"
            or c.get("before") is not None
        ):
            return ["unexpected provider or existing object"]
        if dev and not create_metadata_ok(item, address, c):
            return ["unexpected identity, dependency mask or replacement trigger"]
        if not dev:
            if set(c) != {"actions"} or set(item) != {
                "type",
                "mode",
                "address",
                "change",
            }:
                return ["unexpected fixture fields"]
            continue
        expected = {key: DEV[key] for key in FIELDS[address]}
        expected["labels"] = {
            "environment": "dev",
            "managed-by": "terraform",
            "owner": DEV["owner"],
        }
        after = c.get("after")
        if not isinstance(after, dict) or not same(after.get("input"), expected):
            return ["unexpected planned inputs"]
    return []


def validate(m, plan, policy):
    if not same(policy, EXPECTED):
        return ["policy changed"]
    errors = plan_errors(plan)
    if not isinstance(plan, dict) or set(plan) != {
        "format_version",
        "complete",
        "applyable",
        "errored",
        "resource_changes",
    }:
        errors.append("unexpected fixture layout")
    if not isinstance(m, dict) or not isinstance(m.get("drill"), dict):
        return errors + ["missing drill"]
    keys = ("recovered_through", "interrupted_at", "service_verified_at")
    drill = m["drill"]
    times = [drill.get(k) for k in keys]
    if any(type(x) is not int or x <= 0 for x in times):
        return errors + ["invalid UTC epoch seconds"]
    last, start, end = times
    if not 0 <= start - last <= policy["max_loss_seconds"]:
        errors.append("invalid recovery point or RPO missed")
    if not 0 < end - start <= policy["max_outage_seconds"]:
        errors.append("invalid service verification time or RTO missed")
    expected = {**SAFE, "drill": {**SAFE["drill"], **dict(zip(keys, times))}}
    for key, value in expected.items():
        if not same(m.get(key), value):
            errors.append("unexpected " + key + " declaration")
    if set(m) != set(expected):
        errors.append("unexpected manifest fields")
    return errors


def main(argv):
    try:
        if len(argv) == 3 and argv[1] == "--initial-dev":
            errors = plan_errors(read(argv[2]), True)
        elif len(argv) == 4:
            errors = validate(*(read(p) for p in argv[1:]))
        else:
            return 2
    except (OSError, ValueError, RecursionError):
        print("Unreadable or invalid input", file=sys.stderr)
        return 2
    for e in errors:
        print("DENY", e)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
