"""Contract checks only. No Kubernetes requests or token validation."""

import sys, json, re
from pathlib import Path

# Pinned teaching inputs. Changes require joint review with the fixtures.
EXPECTED = {
    "allowed_environments": ["dev", "staging", "prod"],
    "allowed_resource_types": ["terraform_data"],
    "deny_cluster_admin": True,
    "deny_destructive_actions": True,
    "deny_secret_state": True,
    "require_approvals": True,
    "require_backup": True,
    "require_cluster_context": True,
    "require_default_deny": True,
    "require_monitoring": True,
    "require_pdb": True,
    "require_pod_security": True,
    "require_rbac": True,
    "require_scoped_identity": True,
    "require_state_isolation": True,
    "require_ticket": True,
    "required_labels": ["environment", "managed-by", "owner"],
    "targets": {
        "dev": ["sample-iac-dev-051", "app-dev"],
        "prod": ["sample-iac-prod-051", "app-prod"],
        "staging": ["sample-iac-staging-051", "app-staging"],
    },
}
DEV = {
    "api_healthy": True,
    "audit_logs_enabled": True,
    "change_approved": True,
    "change_ticket": "CHG-K8S-DEV-051",
    "cluster_name": "sample-iac-dev-051",
    "context_verified": True,
    "db_connection_pool_reviewed": True,
    "dbre_approved": True,
    "default_service_account_used": False,
    "dns_egress_reviewed": True,
    "dr_runbook_tested": True,
    "environment": "dev",
    "image_digest_pinned": True,
    "monitoring_enabled": True,
    "namespace": "app-dev",
    "namespace_isolated": True,
    "network_default_deny": True,
    "owner": "platform-sre",
    "pdb_reviewed": True,
    "pod_security_enforced": True,
    "provider_pinned": True,
    "quota_enabled": True,
    "rbac_least_privilege": True,
    "readiness_probe": True,
    "resource_requests": True,
    "secret_payload_in_state": False,
    "security_approved": True,
    "short_lived_identity": True,
    "state_isolated": True,
    "stateful_backup_tested": True,
    "unapproved_destroy": False,
    "wildcard_cluster_admin": False,
}
NAMES = [
    "terraform_data.cluster_contract",
    "terraform_data.operations_contract",
    "terraform_data.tenant_contract",
    "terraform_data.workload_contract",
]

SAFE = {
    "change_ticket": "CHG-K8S-PROD-051",
    "cluster": {
        "api_healthy": True,
        "context": "sample-iac-prod-051",
        "context_verified": True,
        "provider_pinned": True,
        "server": "https://prod.example.invalid",
        "short_lived_identity": True,
        "state_isolated": True,
        "tls_verified": True,
    },
    "cluster_name": "sample-iac-prod-051",
    "environment": "prod",
    "labels": {
        "environment": "prod",
        "managed-by": "terraform",
        "owner": "platform-sre",
    },
    "namespace": "app-prod",
    "operations": {
        "audit_logs_enabled": True,
        "change_approved": True,
        "dbre_approved": True,
        "dr_runbook_tested": True,
        "monitoring_enabled": True,
        "security_approved": True,
        "unapproved_destroy": False,
    },
    "owner": "platform-sre",
    "state_namespace": "iac-prod-sample-iac-prod-051-app-prod",
    "tenant": {
        "cluster_binding_create_allowed": False,
        "default_service_account_used": False,
        "dns_egress_reviewed": True,
        "namespace_isolated": True,
        "network_default_deny": True,
        "pod_security_enforced": True,
        "quota_enabled": True,
        "rbac_least_privilege": True,
        "secret_list_allowed": False,
        "wildcard_cluster_admin": False,
    },
    "workload": {
        "db_connection_pool_reviewed": True,
        "image_digest_pinned": True,
        "pdb_reviewed": True,
        "readiness_probe": True,
        "resource_requests": True,
        "secret_payload_in_state": False,
        "stateful_backup_tested": True,
    },
}
FIELDS = {
    "terraform_data.cluster_contract": [
        "cluster_name",
        "namespace",
        "owner",
        "change_ticket",
        "context_verified",
        "api_healthy",
        "provider_pinned",
        "state_isolated",
        "short_lived_identity",
    ],
    "terraform_data.operations_contract": [
        "cluster_name",
        "namespace",
        "owner",
        "change_ticket",
        "monitoring_enabled",
        "audit_logs_enabled",
        "dr_runbook_tested",
        "security_approved",
        "dbre_approved",
        "change_approved",
        "unapproved_destroy",
    ],
    "terraform_data.tenant_contract": [
        "cluster_name",
        "namespace",
        "owner",
        "change_ticket",
        "namespace_isolated",
        "rbac_least_privilege",
        "network_default_deny",
        "dns_egress_reviewed",
        "quota_enabled",
        "pod_security_enforced",
        "wildcard_cluster_admin",
        "default_service_account_used",
    ],
    "terraform_data.workload_contract": [
        "cluster_name",
        "namespace",
        "owner",
        "change_ticket",
        "image_digest_pinned",
        "readiness_probe",
        "pdb_reviewed",
        "resource_requests",
        "db_connection_pool_reviewed",
        "stateful_backup_tested",
        "secret_payload_in_state",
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
    if dev:
        checks = plan.get("checks")
        if (
            plan.get("terraform_version") != "1.12.2"
            or not isinstance(checks, list)
            or len(checks) != 5
        ):
            return ["missing checks or wrong Terraform version"]
        for check in checks:
            if not isinstance(check, dict) or check.get("status") != "pass":
                return ["unresolved contract check"]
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
        if not isinstance(address, str) or address not in NAMES or address in seen:
            return ["unexpected or repeated address"]
        seen.add(address)
        c = item.get("change")
        action = "create" if dev else ("update" if "operations" in address else "no-op")
        if not isinstance(c, dict) or c.get("actions") != [action] or "importing" in c:
            return ["unexpected action"]
        if dev and (
            item.get("provider_name") != "terraform.io/builtin/terraform"
            or item.get("name") != address.split(".", 1)[1]
            or {"index", "module_address"}.intersection(item)
            or "generated_config" in c
            or "before" not in c
            or c["before"] is not None
        ):
            return ["unexpected provider or existing object"]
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
        unknown = {"labels": {}}
        if address != "terraform_data.cluster_contract":
            unknown["dependency"] = True
        if not same(
            c.get("after_unknown"), {"id": True, "output": True, "input": unknown}
        ):
            return ["unexpected unknown fields"]
        after = c.get("after")
        if not isinstance(after, dict) or not same(
            after, {"input": expected, "triggers_replace": None}
        ):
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
    if not isinstance(m, dict):
        return errors + ["invalid manifest"]
    expected = SAFE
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
