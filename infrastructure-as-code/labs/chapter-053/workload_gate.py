"""Contract checks only. No Kubernetes requests or token validation."""

import sys, json, re
from pathlib import Path

# Pinned teaching inputs. Changes require joint review with the fixtures.
EXPECTED = {
    "allowed_environments": ["dev", "staging", "prod"],
    "allowed_resource_types": ["terraform_data"],
    "db_limit": 300,
    "db_reserve": 60,
    "deny_destructive_actions": True,
    "deny_secret_state": True,
    "deny_unapproved_uninstall": True,
    "max_loss_seconds": 900,
    "max_outage_seconds": 3600,
    "require_approvals": True,
    "require_capacity_review": True,
    "require_chart_pinning": True,
    "require_crd_staging": True,
    "require_csi_review": True,
    "require_gitops_ownership": True,
    "require_pdb": True,
    "require_probes": True,
    "require_restore_test": True,
    "require_rpo_rto": True,
    "require_state_isolation": True,
    "require_stateful_backup": True,
    "require_ticket": True,
    "required_labels": ["environment", "managed-by", "owner"],
    "targets": {
        "dev": ["sample-iac-dev-053", "app-dev"],
        "prod": ["sample-iac-prod-053", "app-prod"],
        "staging": ["sample-iac-staging-053", "app-staging"],
    },
}
DEV = {
    "audit_logs_enabled": True,
    "backup_tested": True,
    "change_approved": True,
    "change_ticket": "CHG-K8S-DEV-053",
    "chart_rbac_reviewed": True,
    "chart_version_pinned": True,
    "cluster_name": "sample-iac-dev-053",
    "crd_staged": True,
    "csi_topology_reviewed": True,
    "dbre_approved": True,
    "dr_runbook_tested": True,
    "environment": "dev",
    "gitops_ownership_defined": True,
    "graceful_shutdown": True,
    "hpa_pool_capacity_reviewed": True,
    "image_digest_pinned": True,
    "immutable_image": True,
    "liveness_probe": True,
    "monitoring_enabled": True,
    "namespace": "app-dev",
    "owner": "platform-sre-dbre",
    "pdb_reviewed": True,
    "provider_pinned": True,
    "pvc_reclaim_reviewed": True,
    "readiness_probe": True,
    "resource_requests": True,
    "restore_tested": True,
    "rollback_tested": True,
    "rpo_rto_measured": True,
    "secrets_excluded_from_state": True,
    "security_approved": True,
    "snapshot_policy_reviewed": True,
    "startup_probe": True,
    "stateful_operator_reviewed": True,
    "unapproved_destroy": False,
    "unapproved_uninstall": False,
}
NAMES = [
    "terraform_data.workload_contract",
    "terraform_data.helm_contract",
    "terraform_data.storage_contract",
    "terraform_data.operations_contract",
]

SAFE = {
    "change_ticket": "CHG-K8S-PROD-053",
    "cluster_name": "sample-iac-prod-053",
    "environment": "prod",
    "helm": {
        "chart": "review-chart",
        "chart_rbac_reviewed": True,
        "chart_version_pinned": True,
        "crd_staged": True,
        "gitops_ownership_defined": True,
        "image_digest_pinned": True,
        "owner": "terraform",
        "privileged": False,
        "provider": "2.17.0",
        "provider_pinned": True,
        "release": "review",
        "secrets_excluded_from_state": True,
        "unapproved_uninstall": False,
        "version": "0.1.0",
    },
    "labels": {
        "environment": "prod",
        "managed-by": "terraform",
        "owner": "platform-sre-dbre",
    },
    "namespace": "app-prod",
    "operations": {
        "audit_logs_enabled": True,
        "change_approved": True,
        "dbre_approved": True,
        "dr_runbook_tested": True,
        "monitoring_enabled": True,
        "rollback_tested": True,
        "security_approved": True,
        "unapproved_destroy": False,
    },
    "owner": "platform-sre-dbre",
    "state_namespace": "iac-prod-sample-iac-prod-053-app-prod",
    "storage": {
        "backup_tested": True,
        "csi_topology_reviewed": True,
        "integrity_passed": True,
        "loss_seconds": 600,
        "outage_seconds": 2700,
        "pv_reclaim": "Retain",
        "pvc_reclaim_reviewed": True,
        "restore_tested": True,
        "rpo_rto_measured": True,
        "snapshot_deletion": "Retain",
        "snapshot_policy_reviewed": True,
        "stateful_operator_reviewed": True,
        "whenDeleted": "Retain",
        "whenScaled": "Retain",
    },
    "workload": {
        "draining": 2,
        "graceful_shutdown": True,
        "hpa_pool_capacity_reviewed": True,
        "image": "registry.example.invalid/team/web@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        "immutable_image": True,
        "liveness_probe": True,
        "max_replicas": 10,
        "max_unavailable": 0,
        "pdb_reviewed": True,
        "pool_size": 8,
        "processes": 2,
        "readiness_probe": True,
        "resource_requests": True,
        "startup_probe": True,
        "surge": 2,
    },
}
FIELDS = {
    "terraform_data.helm_contract": [
        "cluster_name",
        "namespace",
        "owner",
        "change_ticket",
        "provider_pinned",
        "chart_version_pinned",
        "image_digest_pinned",
        "crd_staged",
        "chart_rbac_reviewed",
        "gitops_ownership_defined",
        "secrets_excluded_from_state",
        "unapproved_uninstall",
    ],
    "terraform_data.operations_contract": [
        "cluster_name",
        "namespace",
        "owner",
        "change_ticket",
        "audit_logs_enabled",
        "monitoring_enabled",
        "rollback_tested",
        "dr_runbook_tested",
        "security_approved",
        "dbre_approved",
        "change_approved",
        "unapproved_destroy",
    ],
    "terraform_data.storage_contract": [
        "cluster_name",
        "namespace",
        "owner",
        "change_ticket",
        "stateful_operator_reviewed",
        "pvc_reclaim_reviewed",
        "csi_topology_reviewed",
        "snapshot_policy_reviewed",
        "backup_tested",
        "restore_tested",
        "rpo_rto_measured",
    ],
    "terraform_data.workload_contract": [
        "cluster_name",
        "namespace",
        "owner",
        "change_ticket",
        "immutable_image",
        "readiness_probe",
        "liveness_probe",
        "startup_probe",
        "resource_requests",
        "pdb_reviewed",
        "hpa_pool_capacity_reviewed",
        "graceful_shutdown",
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
        action = "create" if dev else ("update" if "helm" in address else "no-op")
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
        if address != "terraform_data.workload_contract":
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
    w = m.get("workload")
    st = m.get("storage")
    if not isinstance(w, dict) or not isinstance(st, dict):
        return errors + ["missing workload or storage"]
    wk = ("max_replicas", "surge", "draining", "processes", "pool_size")
    sk = ("loss_seconds", "outage_seconds")
    if any(
        type(w.get(k)) is not int or w[k] < (0 if k == "draining" else 1) for k in wk
    ):
        return errors + ["invalid capacity"]
    if any(type(st.get(k)) is not int for k in sk):
        return errors + ["invalid timing"]
    sessions = (
        (w["max_replicas"] + w["surge"] + w["draining"])
        * w["processes"]
        * w["pool_size"]
    )
    if sessions + policy["db_reserve"] > policy["db_limit"]:
        errors.append("session budget exceeded")
    if not 0 <= st["loss_seconds"] <= policy["max_loss_seconds"]:
        errors.append("invalid loss or RPO exceeded")
    if not 0 < st["outage_seconds"] <= policy["max_outage_seconds"]:
        errors.append("invalid outage or RTO exceeded")
    expected = {
        **SAFE,
        "workload": {**SAFE["workload"], **{k: w[k] for k in wk}},
        "storage": {**SAFE["storage"], **{k: st[k] for k in sk}},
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
