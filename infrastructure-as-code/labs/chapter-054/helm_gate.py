"""Contract checks only. No Kubernetes requests or token validation."""

import sys, json, re
from pathlib import Path

# Pinned teaching inputs. Changes require joint review with the fixtures.
EXPECTED = {
    "allowed_environments": ["dev", "staging", "prod"],
    "allowed_resource_types": ["terraform_data"],
    "deny_destructive_actions": True,
    "deny_dual_reconciliation": True,
    "deny_secret_state": True,
    "deny_unapproved_uninstall": True,
    "require_approvals": True,
    "require_backup": True,
    "require_chart_pinning": True,
    "require_crd_staging": True,
    "require_gitops_ownership": True,
    "require_hook_review": True,
    "require_render_review": True,
    "require_repository_provenance": True,
    "require_rollback_test": True,
    "require_rollout_validation": True,
    "require_state_isolation": True,
    "require_ticket": True,
    "required_labels": ["environment", "managed-by", "owner"],
    "targets": {
        "dev": ["sample-iac-dev-054", "platform-dev"],
        "prod": ["sample-iac-prod-054", "platform-prod"],
        "staging": ["sample-iac-staging-054", "platform-staging"],
    },
}
DEV = {
    "audit_logs_enabled": True,
    "backup_tested": True,
    "change_approved": True,
    "change_ticket": "CHG-HELM-DEV-054",
    "chart_hooks_reviewed": True,
    "chart_rbac_reviewed": True,
    "chart_render_reviewed": True,
    "chart_version_pinned": True,
    "cluster_name": "sample-iac-dev-054",
    "competing_reconciler": False,
    "crd_staged": True,
    "dbre_approved": True,
    "drift_reviewed": True,
    "environment": "dev",
    "handoff_documented": True,
    "image_digest_pinned": True,
    "monitoring_enabled": True,
    "namespace": "platform-dev",
    "owner": "platform-sre-dbre",
    "owner_registry": True,
    "pdb_reviewed": True,
    "policy_gate_enabled": True,
    "provider_pinned": True,
    "repository_verified": True,
    "rollback_tested": True,
    "rollout_health_checked": True,
    "rpo_rto_measured": True,
    "secrets_excluded_from_state": True,
    "security_approved": True,
    "single_reconciler": True,
    "unapproved_crd_delete": False,
    "unapproved_destroy": False,
    "unapproved_uninstall": False,
}
NAMES = [
    "terraform_data.supply_contract",
    "terraform_data.gitops_contract",
    "terraform_data.release_contract",
    "terraform_data.operations_contract",
]

SAFE = {
    "change_ticket": "CHG-HELM-PROD-054",
    "cluster_name": "sample-iac-prod-054",
    "environment": "prod",
    "gitops": {
        "argo_sync": False,
        "competing_reconciler": False,
        "drift_reviewed": True,
        "flux_active": False,
        "handoff_documented": True,
        "owner_registry": True,
        "policy_gate_enabled": True,
        "reconcilers": ["terraform"],
        "single_reconciler": True,
    },
    "labels": {
        "environment": "prod",
        "managed-by": "terraform",
        "owner": "platform-sre-dbre",
    },
    "namespace": "platform-prod",
    "operations": {
        "audit_logs_enabled": True,
        "backup_tested": True,
        "change_approved": True,
        "dbre_approved": True,
        "monitoring_enabled": True,
        "restore_verified": True,
        "rpo_rto_measured": True,
        "security_approved": True,
        "unapproved_destroy": False,
    },
    "owner": "platform-sre-dbre",
    "release": {
        "crd_staged": True,
        "delete_pvc": False,
        "name": "platform-review",
        "pdb_reviewed": True,
        "privileged": False,
        "rollback_tested": True,
        "rollout_health_checked": True,
        "secrets_excluded_from_state": True,
        "unapproved_crd_delete": False,
        "unapproved_uninstall": False,
        "values": {"owner": "terraform"},
    },
    "state_namespace": "iac-prod-sample-iac-prod-054-platform-prod",
    "supply": {
        "chart": "platform-marker",
        "chart_hooks_reviewed": True,
        "chart_rbac_reviewed": True,
        "chart_render_reviewed": True,
        "chart_version": "1.1.0",
        "chart_version_pinned": True,
        "cluster_roles": [],
        "crds": [],
        "hooks": [],
        "image_digest_pinned": True,
        "provider_pinned": True,
        "provider_version": "2.17.0",
        "repository_verified": True,
    },
}
FIELDS = {
    "terraform_data.gitops_contract": [
        "cluster_name",
        "namespace",
        "owner",
        "change_ticket",
        "owner_registry",
        "single_reconciler",
        "drift_reviewed",
        "handoff_documented",
        "policy_gate_enabled",
        "competing_reconciler",
    ],
    "terraform_data.operations_contract": [
        "cluster_name",
        "namespace",
        "owner",
        "change_ticket",
        "audit_logs_enabled",
        "monitoring_enabled",
        "backup_tested",
        "rpo_rto_measured",
        "security_approved",
        "dbre_approved",
        "change_approved",
        "unapproved_destroy",
    ],
    "terraform_data.release_contract": [
        "cluster_name",
        "namespace",
        "owner",
        "change_ticket",
        "crd_staged",
        "rollout_health_checked",
        "rollback_tested",
        "pdb_reviewed",
        "secrets_excluded_from_state",
        "unapproved_uninstall",
        "unapproved_crd_delete",
    ],
    "terraform_data.supply_contract": [
        "cluster_name",
        "namespace",
        "owner",
        "change_ticket",
        "provider_pinned",
        "chart_version_pinned",
        "repository_verified",
        "image_digest_pinned",
        "chart_render_reviewed",
        "chart_rbac_reviewed",
        "chart_hooks_reviewed",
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
        action = "create" if dev else ("update" if "gitops" in address else "no-op")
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
        if address != "terraform_data.supply_contract":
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


def render_ok(version, data):
    if version not in ("1.0.0", "1.1.0"):
        return False
    # Exact Helm 3.18.6 output for this one-object exercise.
    expected = """---
# Source: platform-marker/templates/marker.yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: platform-review-marker
  namespace: "platform-sandbox"
data:
  owner: "terraform"
  version: "VERSION"
"""
    return data == expected.replace("VERSION", version).encode()


def main(argv):
    try:
        if len(argv) == 4 and argv[1] == "--render":
            errors = (
                []
                if render_ok(argv[2], Path(argv[3]).read_bytes())
                else ["unexpected rendered content"]
            )
        elif len(argv) == 3 and argv[1] == "--initial-dev":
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
