"""Contract checks only. No Google Cloud requests or token validation."""

import sys, json, re
from pathlib import Path

# Pinned teaching inputs. Changes require joint review with the fixtures.
EXPECTED = {
    "allowed_environments": ["dev", "staging", "prod"],
    "allowed_regions": ["us-central1", "us-east1", "us-east4", "us-west1"],
    "allowed_resource_types": ["terraform_data"],
    "deny_destructive_actions": True,
    "deny_public_vm": True,
    "deny_secret_payload_in_state": True,
    "deny_static_keys": True,
    "projects": {
        "dev": ["sample-iac-dev-049", "111111111111"],
        "prod": ["sample-iac-prod-049", "222222222222"],
        "staging": ["sample-iac-staging-049", "333333333333"],
    },
    "require_db_review": True,
    "require_dbre_approval": True,
    "require_gke_network_policy": True,
    "require_immutable_images": True,
    "require_monitoring": True,
    "require_pdb_and_autoscaling": True,
    "require_private_gke": True,
    "require_regional_mig": True,
    "require_shielded_vm": True,
    "require_state_isolation": True,
    "require_ticket": True,
    "require_tls_and_health_checks": True,
    "require_workload_identity": True,
    "required_labels": ["environment", "managed-by", "owner"],
}
DEV = {
    "app_health_checks": True,
    "app_image_digest_pinned": True,
    "app_ingress_tls": True,
    "app_secret_payload_in_state": False,
    "audit_logs_enabled": True,
    "change_ticket": "CHG-GCP-COMPUTE-DEV",
    "db_connection_pooling_reviewed": True,
    "db_private_connectivity_reviewed": True,
    "dbre_approved": True,
    "environment": "dev",
    "gke_autoscaling_reviewed": True,
    "gke_network_policy": True,
    "gke_pdb_reviewed": True,
    "gke_private_endpoint_reviewed": True,
    "gke_private_nodes": True,
    "gke_release_channel_reviewed": True,
    "gke_workload_identity": True,
    "mig_autohealing": True,
    "mig_autoscaling": True,
    "mig_regional": True,
    "monitoring_enabled": True,
    "owner": "platform-sre",
    "project_id": "sample-iac-dev-049",
    "project_number": "111111111111",
    "region": "us-central1",
    "rollback_tested": True,
    "security_approved": True,
    "static_service_account_keys": False,
    "vm_os_login": True,
    "vm_public_ip": False,
    "vm_shielded": True,
}
NAMES = [
    "terraform_data.compute_contract",
    "terraform_data.operations_contract",
    "terraform_data.application_contract",
    "terraform_data.gke_contract",
]

SAFE = {
    "application": {
        "db_connection_pooling_reviewed": True,
        "db_limit": 650,
        "db_private_connectivity_reviewed": True,
        "health_checks": True,
        "image_digest_pinned": True,
        "image_provenance_reviewed": True,
        "ingress_tls": True,
        "max_pods": 20,
        "max_vms": 6,
        "other_sessions": 40,
        "pool_per_process": 8,
        "processes_per_replica": 2,
        "reserve_sessions": 60,
        "secret_payload_in_state": False,
        "surge_pods": 5,
        "surge_vms": 3,
    },
    "change_ticket": "CHG-GCP-COMPUTE-PROD",
    "compute": {
        "mig_autohealing": True,
        "mig_autoscaling": True,
        "mig_regional": True,
        "quota_reviewed": True,
        "vm_os_login": True,
        "vm_public_ip": False,
        "vm_shielded": True,
    },
    "environment": "prod",
    "gke": {
        "autoscaling_reviewed": True,
        "external_ip_endpoint": False,
        "network_policy": True,
        "network_rules_tested": True,
        "pdb_reviewed": True,
        "private_endpoint_reviewed": True,
        "private_nodes": True,
        "release_channel_reviewed": True,
        "secondary_ranges_reviewed": True,
        "static_service_account_keys": False,
        "workload_identity": True,
    },
    "labels": {
        "environment": "prod",
        "managed-by": "terraform",
        "owner": "production-platform-sre",
    },
    "operations": {
        "audit_logs_enabled": True,
        "change_approved": True,
        "dbre_approved": True,
        "monitoring_enabled": True,
        "rollback_tested": True,
        "security_approved": True,
    },
    "owner": "production-platform-sre",
    "project_id": "sample-iac-prod-049",
    "project_number": "222222222222",
    "region": "us-east4",
    "state_namespace": "iac-prod-sample-iac-prod-049-compute",
}
FIELDS = {
    "terraform_data.application_contract": [
        "app_ingress_tls",
        "app_health_checks",
        "app_image_digest_pinned",
        "app_secret_payload_in_state",
        "db_private_connectivity_reviewed",
        "db_connection_pooling_reviewed",
    ],
    "terraform_data.compute_contract": [
        "project_id",
        "project_number",
        "region",
        "mig_regional",
        "mig_autohealing",
        "mig_autoscaling",
        "vm_shielded",
        "vm_public_ip",
        "vm_os_login",
    ],
    "terraform_data.gke_contract": [
        "gke_private_nodes",
        "gke_private_endpoint_reviewed",
        "gke_workload_identity",
        "gke_network_policy",
        "gke_release_channel_reviewed",
        "gke_pdb_reviewed",
        "gke_autoscaling_reviewed",
        "static_service_account_keys",
    ],
    "terraform_data.operations_contract": [
        "monitoring_enabled",
        "audit_logs_enabled",
        "rollback_tested",
        "dbre_approved",
        "security_approved",
        "change_ticket",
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
DEPENDENCY = {'terraform_data.application_contract': 'gke_id',
 'terraform_data.compute_contract': None,
 'terraform_data.gke_contract': 'compute_id',
 'terraform_data.operations_contract': 'application_id'}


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
        if address == "terraform_data.compute_contract":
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
    if not isinstance(m, dict) or not isinstance(m.get("application"), dict):
        return errors + ["invalid manifest"]
    fields = (
        "max_pods",
        "surge_pods",
        "max_vms",
        "surge_vms",
        "pool_per_process",
        "processes_per_replica",
        "other_sessions",
        "reserve_sessions",
        "db_limit",
    )
    app = m["application"]
    if any(
        type(app.get(k)) is not int
        or app[k] < (0 if k in {"surge_pods", "surge_vms", "other_sessions"} else 1)
        for k in fields
    ):
        return errors + ["invalid capacity input"]
    replicas = sum(app[k] for k in fields[:4])
    demand = (
        replicas * app["pool_per_process"] * app["processes_per_replica"]
        + app["other_sessions"]
        + app["reserve_sessions"]
    )
    if demand > app["db_limit"]:
        errors.append("database session budget exceeded")
    expected = {
        **SAFE,
        "application": {**SAFE["application"], **{k: app[k] for k in fields}},
    }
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
