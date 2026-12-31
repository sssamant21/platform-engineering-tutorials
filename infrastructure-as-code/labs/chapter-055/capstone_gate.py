"""Contract checks only. No Kubernetes requests or token validation."""

import sys, json, re
from pathlib import Path

# Pinned teaching inputs. Changes require joint review with the fixtures.
EXPECTED = {
    "allowed_environments": ["dev", "staging", "prod"],
    "allowed_resource_types": ["terraform_data"],
    "db_app_limit": 300,
    "deny_destructive_actions": True,
    "deny_dual_reconciliation": True,
    "deny_secret_state": True,
    "max_loss_seconds": 900,
    "max_outage_seconds": 3600,
    "min_availability_per_mille": 999,
    "min_fast_percent": 95,
    "min_zones": 2,
    "require_approvals": True,
    "require_backup_restore": True,
    "require_chart_pinning": True,
    "require_cni_csi": True,
    "require_crd_staging": True,
    "require_game_day": True,
    "require_gitops_ownership": True,
    "require_least_privilege": True,
    "require_network_isolation": True,
    "require_observability": True,
    "require_psa": True,
    "require_rollout_rollback": True,
    "require_rpo_rto": True,
    "require_state_isolation": True,
    "require_ticket": True,
    "required_labels": ["environment", "managed-by", "owner"],
    "targets": {
        "dev": ["sample-iac-dev-055", "capstone-dev"],
        "prod": ["sample-iac-prod-055", "capstone-prod"],
        "staging": ["sample-iac-staging-055", "capstone-staging"],
    },
}
DEV = {
    "audit_logs_enabled": True,
    "backup_tested": True,
    "capacity_reviewed": True,
    "change_approved": True,
    "change_ticket": "CHG-K8S-DEV-055",
    "chart_provenance_reviewed": True,
    "cluster_context_verified": True,
    "cluster_name": "sample-iac-dev-055",
    "cni_enforced": True,
    "competing_reconciler": False,
    "crd_staged": True,
    "csi_ready": True,
    "dbre_approved": True,
    "dedicated_service_accounts": True,
    "default_deny_network": True,
    "dns_db_egress_scoped": True,
    "environment": "dev",
    "game_day_completed": True,
    "namespace": "capstone-dev",
    "observability_ready": True,
    "owner": "platform-sre-dbre",
    "pdb_reviewed": True,
    "provider_chart_pinned": True,
    "psa_restricted": True,
    "quotas_enforced": True,
    "rbac_least_privilege": True,
    "restore_tested": True,
    "rollback_tested": True,
    "rollout_tested": True,
    "rpo_rto_measured": True,
    "secrets_excluded_from_state": True,
    "security_approved": True,
    "single_gitops_owner": True,
    "state_isolated": True,
    "unapproved_destroy": False,
    "unapproved_pvc_delete": False,
    "wildcard_cluster_admin": False,
}
NAMES = [
    "terraform_data.foundation_contract",
    "terraform_data.operations_contract",
    "terraform_data.security_contract",
    "terraform_data.delivery_contract",
]

SAFE = {
    "change_ticket": "CHG-K8S-PROD-055",
    "cluster_name": "sample-iac-prod-055",
    "delivery": {
        "addon_owner": "terraform",
        "chart_provenance_reviewed": True,
        "chart_version": "1.1.0",
        "competing_reconciler": False,
        "crd_staged": True,
        "pdb_reviewed": True,
        "provider_chart_pinned": True,
        "reconcilers": ["argocd"],
        "replica_owner": "hpa",
        "rollback_tested": True,
        "rollout_tested": True,
        "single_gitops_owner": True,
    },
    "environment": "prod",
    "foundation": {
        "capacity_reviewed": True,
        "cluster_context_verified": True,
        "cni_enforced": True,
        "csi_ready": True,
        "draining": 1,
        "healthy_zones": 3,
        "hpa_max": 12,
        "observability_ready": True,
        "pool": 10,
        "processes": 2,
        "state_isolated": True,
        "surge": 2,
    },
    "labels": {
        "environment": "prod",
        "managed-by": "terraform",
        "owner": "platform-sre-dbre",
    },
    "namespace": "capstone-prod",
    "operations": {
        "audit_logs_enabled": True,
        "backup_tested": True,
        "bad_seconds": 1800,
        "change_approved": True,
        "dbre_approved": True,
        "game_day_completed": True,
        "integrity_passed": True,
        "interrupted_at": 1735725600,
        "latency_samples": 10000,
        "month_days": 30,
        "recovered_through": 1735725000,
        "restore_tested": True,
        "rpo_rto_measured": True,
        "security_approved": True,
        "telemetry_complete": True,
        "unapproved_destroy": False,
        "unapproved_pvc_delete": False,
        "verified_at": 1735728300,
        "wal_continuous": True,
        "within_300ms": 9600,
        "writer_fenced": True,
    },
    "owner": "platform-sre-dbre",
    "security": {
        "dedicated_service_accounts": True,
        "default_deny_network": True,
        "dns_db_egress_scoped": True,
        "psa_restricted": True,
        "quotas_enforced": True,
        "rbac_least_privilege": True,
        "secrets_excluded_from_state": True,
        "wildcard_cluster_admin": False,
    },
    "state_namespace": "iac-prod-sample-iac-prod-055-capstone-prod",
}
FIELDS = {
    "terraform_data.delivery_contract": [
        "cluster_name",
        "namespace",
        "owner",
        "change_ticket",
        "provider_chart_pinned",
        "chart_provenance_reviewed",
        "crd_staged",
        "single_gitops_owner",
        "rollout_tested",
        "pdb_reviewed",
        "rollback_tested",
        "competing_reconciler",
    ],
    "terraform_data.foundation_contract": [
        "cluster_name",
        "namespace",
        "owner",
        "change_ticket",
        "cluster_context_verified",
        "state_isolated",
        "cni_enforced",
        "csi_ready",
        "observability_ready",
        "capacity_reviewed",
    ],
    "terraform_data.operations_contract": [
        "cluster_name",
        "namespace",
        "owner",
        "change_ticket",
        "backup_tested",
        "restore_tested",
        "rpo_rto_measured",
        "game_day_completed",
        "audit_logs_enabled",
        "security_approved",
        "dbre_approved",
        "change_approved",
        "unapproved_destroy",
        "unapproved_pvc_delete",
    ],
    "terraform_data.security_contract": [
        "cluster_name",
        "namespace",
        "owner",
        "change_ticket",
        "dedicated_service_accounts",
        "rbac_least_privilege",
        "psa_restricted",
        "default_deny_network",
        "dns_db_egress_scoped",
        "quotas_enforced",
        "secrets_excluded_from_state",
        "wildcard_cluster_admin",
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
        if address != "terraform_data.foundation_contract":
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
    expected = dict(SAFE)
    numeric = {
        "foundation": (
            "healthy_zones",
            "hpa_max",
            "surge",
            "draining",
            "processes",
            "pool",
        ),
        "operations": (
            "month_days",
            "bad_seconds",
            "latency_samples",
            "within_300ms",
            "recovered_through",
            "interrupted_at",
            "verified_at",
        ),
    }
    for section, keys in numeric.items():
        obj = m.get(section)
        if not isinstance(obj, dict):
            return errors + ["missing " + section]
        for k in keys:
            if type(obj.get(k)) is not int or obj[k] < (
                0 if k in {"surge", "draining", "bad_seconds", "within_300ms"} else 1
            ):
                return errors + ["invalid measurement " + k]
        expected[section] = {**SAFE[section], **{k: obj[k] for k in keys}}
    zones, hpa, surge, draining, processes, pool = [
        m["foundation"][k] for k in numeric["foundation"]
    ]
    days, bad, total, fast, last, start, end = [
        m["operations"][k] for k in numeric["operations"]
    ]
    if zones < policy["min_zones"]:
        errors.append("insufficient healthy zones")
    if (hpa + surge + draining) * processes * pool > policy["db_app_limit"]:
        errors.append("database session budget exceeded")
    if days not in (28, 29, 30, 31) or bad * 1000 > days * 86400 * (
        1000 - policy["min_availability_per_mille"]
    ):
        errors.append("invalid month or availability missed")
    if fast > total or fast * 100 < total * policy["min_fast_percent"]:
        errors.append("invalid counts or latency missed")
    if not 0 <= start - last <= policy["max_loss_seconds"]:
        errors.append("invalid recovery point or RPO missed")
    if not 0 < end - start <= policy["max_outage_seconds"]:
        errors.append("invalid verification time or RTO missed")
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
    if not errors:
        print("PASS", "initial dev plan" if len(argv) == 3 else "synthetic scenario")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
