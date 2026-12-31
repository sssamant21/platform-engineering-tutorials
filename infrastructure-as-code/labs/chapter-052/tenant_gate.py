"""Contract checks only. No Kubernetes requests or token validation."""

import sys, json, re
from pathlib import Path

# Pinned teaching inputs. Changes require joint review with the fixtures.
EXPECTED = {
    "allowed_environments": ["dev", "staging", "prod"],
    "allowed_resource_types": ["terraform_data"],
    "deny_broad_egress": True,
    "deny_cluster_admin": True,
    "deny_default_sa": True,
    "deny_destructive_actions": True,
    "require_approvals": True,
    "require_audit": True,
    "require_db_review": True,
    "require_default_deny": True,
    "require_dns_egress": True,
    "require_namespace_governance": True,
    "require_psa": True,
    "require_quota": True,
    "require_rbac": True,
    "require_state_isolation": True,
    "require_ticket": True,
    "required_labels": ["environment", "managed-by", "owner"],
    "targets": {
        "dev": ["sample-iac-dev-052", "payments-dev"],
        "prod": ["sample-iac-prod-052", "payments-prod"],
        "staging": ["sample-iac-staging-052", "payments-staging"],
    },
}
DEV = {
    "audit_logs_enabled": True,
    "backup_reviewed": True,
    "broad_egress": False,
    "change_approved": True,
    "change_ticket": "CHG-K8S-DEV-052",
    "cluster_name": "sample-iac-dev-052",
    "cni_enforcement_tested": True,
    "database_egress_scoped": True,
    "dbre_approved": True,
    "dedicated_service_accounts": True,
    "default_deny_egress": True,
    "default_deny_ingress": True,
    "default_service_account_used": False,
    "dns_egress_explicit": True,
    "effective_permissions_tested": True,
    "environment": "dev",
    "limitrange_enabled": True,
    "monitoring_enabled": True,
    "namespace": "payments-dev",
    "namespace_deletion_protected": True,
    "namespace_owner_verified": True,
    "owner": "platform-sre",
    "psa_restricted": True,
    "quota_enabled": True,
    "rbac_least_privilege": True,
    "rbac_scoped_rolebindings": True,
    "security_approved": True,
    "tenant_cost_labels": True,
    "token_automount_disabled": True,
    "unapproved_destroy": False,
    "wildcard_cluster_admin": False,
}
NAMES = [
    "terraform_data.namespace_contract",
    "terraform_data.operations_contract",
    "terraform_data.rbac_contract",
    "terraform_data.network_contract",
]

SAFE = {
    "change_ticket": "CHG-K8S-PROD-052",
    "cluster_name": "sample-iac-prod-052",
    "environment": "prod",
    "labels": {
        "environment": "prod",
        "managed-by": "terraform",
        "owner": "platform-sre",
    },
    "namespace": "payments-prod",
    "namespace_controls": {
        "cpu_budget_m": 2000,
        "limitrange_enabled": True,
        "memory_budget_mi": 4096,
        "namespace_deletion_protected": True,
        "namespace_owner_verified": True,
        "peak_pods": 8,
        "pod_budget": 10,
        "psa_restricted": True,
        "quota_enabled": True,
        "request_cpu_m": 250,
        "request_memory_mi": 256,
    },
    "network": {
        "broad_egress": False,
        "client_label": "payments-client",
        "cni_enforcement_tested": True,
        "database_egress_scoped": True,
        "db_cidr": "10.42.8.10/32",
        "db_port": 5432,
        "db_protocol": "TCP",
        "default_deny_egress": True,
        "default_deny_ingress": True,
        "dns_egress_explicit": True,
        "dns_label": "kube-dns",
        "dns_namespace": "kube-system",
        "dns_ports": ["UDP/53", "TCP/53"],
    },
    "operations": {
        "audit_logs_enabled": True,
        "backup_reviewed": True,
        "change_approved": True,
        "dbre_approved": True,
        "monitoring_enabled": True,
        "security_approved": True,
        "tenant_cost_labels": True,
        "unapproved_destroy": False,
    },
    "owner": "platform-sre",
    "rbac": {
        "api_groups": ["apps"],
        "dedicated_service_accounts": True,
        "default_service_account_used": False,
        "effective_permissions_tested": True,
        "rbac_least_privilege": True,
        "rbac_scoped_rolebindings": True,
        "resources": ["deployments"],
        "role": "app-reader",
        "subject": "app-observer",
        "subject_namespace": "payments-prod",
        "token_automount_disabled": True,
        "verbs": ["get", "list", "watch"],
        "wildcard_cluster_admin": False,
    },
    "state_namespace": "iac-prod-sample-iac-prod-052-payments-prod",
}
FIELDS = {
    "terraform_data.namespace_contract": [
        "cluster_name",
        "namespace",
        "owner",
        "change_ticket",
        "namespace_owner_verified",
        "quota_enabled",
        "limitrange_enabled",
        "psa_restricted",
        "namespace_deletion_protected",
    ],
    "terraform_data.network_contract": [
        "cluster_name",
        "namespace",
        "owner",
        "change_ticket",
        "default_deny_ingress",
        "default_deny_egress",
        "dns_egress_explicit",
        "database_egress_scoped",
        "cni_enforcement_tested",
        "broad_egress",
    ],
    "terraform_data.operations_contract": [
        "cluster_name",
        "namespace",
        "owner",
        "change_ticket",
        "audit_logs_enabled",
        "monitoring_enabled",
        "tenant_cost_labels",
        "backup_reviewed",
        "dbre_approved",
        "security_approved",
        "change_approved",
        "unapproved_destroy",
    ],
    "terraform_data.rbac_contract": [
        "cluster_name",
        "namespace",
        "owner",
        "change_ticket",
        "dedicated_service_accounts",
        "rbac_least_privilege",
        "rbac_scoped_rolebindings",
        "effective_permissions_tested",
        "token_automount_disabled",
        "wildcard_cluster_admin",
        "default_service_account_used",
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
        if address != "terraform_data.namespace_contract":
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
    controls = m.get("namespace_controls")
    if not isinstance(controls, dict):
        return errors + ["missing namespace controls"]
    fields = ("peak_pods", "request_cpu_m", "request_memory_mi")
    if any(type(controls.get(k)) is not int or controls[k] <= 0 for k in fields):
        return errors + ["invalid capacity"]
    peak, cpu, memory = [controls[k] for k in fields]
    limits = SAFE["namespace_controls"]
    if (
        peak > limits["pod_budget"]
        or peak * cpu > limits["cpu_budget_m"]
        or peak * memory > limits["memory_budget_mi"]
    ):
        errors.append("quota exceeded")
    expected = {
        **SAFE,
        "namespace_controls": {**limits, **{k: controls[k] for k in fields}},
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
