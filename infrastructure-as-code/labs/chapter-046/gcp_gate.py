"""Contract checks only. No Google Cloud requests or token validation."""

import sys, json, re
from pathlib import Path

# Pinned teaching inputs. Changes require joint review with the fixtures.
EXPECTED = {
    "allowed_environments": ["dev", "staging", "prod"],
    "allowed_regions": ["us-central1", "us-east1", "us-east4", "us-west1"],
    "allowed_resource_types": ["terraform_data"],
    "deny_destructive_actions": True,
    "deny_static_keys": True,
    "pool_project_number": "444444444444",
    "projects": {
        "dev": ["sample-iac-dev-046", "111111111111"],
        "prod": ["sample-iac-prod-046", "222222222222"],
        "staging": ["sample-iac-staging-046", "333333333333"],
    },
    "repository_id": "7654321",
    "repository_owner_id": "1234567",
    "require_apis": True,
    "require_audit": True,
    "require_billing_review": True,
    "require_budgets": True,
    "require_least_privilege": True,
    "require_org_policy": True,
    "require_project_isolation": True,
    "require_quota_review": True,
    "require_secure_state": True,
    "require_ticket": True,
    "require_wif": True,
    "required_labels": ["environment", "managed-by", "owner"],
}
DEV = {
    "audit_logs_enabled": True,
    "billing_reviewed": True,
    "budget_alerts_enabled": True,
    "change_ticket": "CHG-GCP-DEV",
    "environment": "dev",
    "gcs_state_encrypted": True,
    "gcs_state_locking": True,
    "gcs_state_private": True,
    "gcs_state_versioning": True,
    "least_privilege_reviewed": True,
    "org_policy_reviewed": True,
    "owner": "platform-sre",
    "project_id": "sample-iac-dev-046",
    "project_number": "111111111111",
    "quota_reviewed": True,
    "region": "us-central1",
    "security_approved": True,
    "service_apis_reviewed": True,
    "static_service_account_key_used": False,
    "wif_enabled": True,
}
NAMES = [
    "terraform_data.identity_contract",
    "terraform_data.operations_contract",
    "terraform_data.project_contract",
    "terraform_data.state_contract",
]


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
DEPENDENCY = {'terraform_data.identity_contract': 'project_id',
 'terraform_data.operations_contract': 'state_id',
 'terraform_data.project_contract': None,
 'terraform_data.state_contract': 'identity_id'}

# Reviewed values for this fixed exercise. Compare the planned records, too.
KNOWN_INPUTS = {'terraform_data.identity_contract': {'least_privilege_reviewed': True,
                                      'static_service_account_key_used': False,
                                      'wif_enabled': True},
 'terraform_data.operations_contract': {'audit_logs_enabled': True,
                                        'budget_alerts_enabled': True,
                                        'change_ticket': 'CHG-GCP-DEV',
                                        'security_approved': True},
 'terraform_data.project_contract': {'billing_reviewed': True,
                                     'labels': {'environment': 'dev',
                                                'managed-by': 'terraform',
                                                'owner': 'platform-sre'},
                                     'org_policy_reviewed': True,
                                     'project_id': 'sample-iac-dev-046',
                                     'project_number': '111111111111',
                                     'quota_reviewed': True,
                                     'region': 'us-central1',
                                     'service_apis_reviewed': True},
 'terraform_data.state_contract': {'gcs_state_encrypted': True,
                                   'gcs_state_locking': True,
                                   'gcs_state_private': True,
                                   'gcs_state_versioning': True}}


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
        if dev and not same(c["after"].get("input"), KNOWN_INPUTS[address]):
            return ["planned input differs from the reviewed dev contract"]
        if not dev and (set(c) != {"actions"} or set(item) != {"address", "type", "mode", "change"}):
            return ["unexpected fixture fields"]
    return []


def validate(m, plan, policy):
    if not isinstance(m, dict) or not same(policy, EXPECTED):
        return ["invalid manifest or changed policy"]
    errors = plan_errors(plan)
    env = m.get("environment")
    if env not in policy["allowed_environments"]:
        return errors + ["invalid environment"]
    project, number = policy["projects"][env]
    if m.get("project_id") != project or m.get("project_number") != number:
        errors.append("unexpected project ID or number")
    if m.get("region") not in policy["allowed_regions"]:
        errors.append("unapproved region")
    for key in ("owner", "change_ticket"):
        if not isinstance(m.get(key), str) or not m[key].strip():
            errors.append("missing " + key)
    if (
        m.get("state_namespace")
        != "iac-" + str(env) + "-" + str(project) + "-foundation"
    ):
        errors.append("state isolation mismatch")
    proj = m.get("project")
    if not isinstance(proj, dict):
        proj = {}
    for key in (
        "billing_reviewed",
        "org_policy_reviewed",
        "service_apis_reviewed",
        "quota_reviewed",
        "api_enablement_approved",
        "environment_isolated",
    ):
        if proj.get(key) is not True:
            errors.append("missing project control " + key)
    ident = m.get("identity")
    if not isinstance(ident, dict):
        ident = {}
    for key in (
        "wif_enabled",
        "least_privilege_reviewed",
        "service_account_impersonation_reviewed",
    ):
        if ident.get(key) is not True:
            errors.append("missing identity control " + key)
    if ident.get("static_service_account_key_used") is not False:
        errors.append("static service account key forbidden")
    if ident.get("oidc_issuer") != "https://token.actions.githubusercontent.com":
        errors.append("unapproved OIDC issuer")
    if (
        ident.get("oidc_audience")
        != "https://iam.googleapis.com/projects/"
        + policy["pool_project_number"]
        + "/locations/global/workloadIdentityPools/ci-pool/providers/github"
    ):
        errors.append("OIDC audience mismatch")
    if ident.get("oidc_subject") != (
        "repo:example-org/platform-infra:environment:" + str(env)
    ):
        errors.append("OIDC subject mismatch")
    state = m.get("state")
    if not isinstance(state, dict):
        state = {}
    for key in (
        "private",
        "uniform_bucket_access",
        "public_access_prevention",
        "versioning",
        "encrypted",
        "locking",
        "environment_isolated",
    ):
        if state.get(key) is not True:
            errors.append("missing state control " + key)
    audit = m.get("audit")
    if not isinstance(audit, dict):
        audit = {}
    for key in (
        "cloud_audit_logs_enabled",
        "monitoring_enabled",
        "budget_alerts_enabled",
        "security_approved",
        "dbre_approved",
    ):
        if audit.get(key) is not True:
            errors.append("missing audit control " + key)
    labels = m.get("labels")
    if not isinstance(labels, dict):
        labels = {}
    for key in policy["required_labels"]:
        if not isinstance(labels.get(key), str) or not labels[key].strip():
            errors.append("missing label " + key)
    if (
        labels.get("environment") != env
        or labels.get("owner") != m.get("owner")
        or labels.get("managed-by") != "terraform"
    ):
        errors.append("label identity mismatch")

    if sorted(ident) != [
        "least_privilege_reviewed",
        "oidc_audience",
        "oidc_issuer",
        "oidc_subject",
        "pool_project_number",
        "repository_id",
        "repository_owner_id",
        "service_account_impersonation_reviewed",
        "static_service_account_key_used",
        "wif_enabled",
    ]:
        errors.append("unexpected identity fields")
    for key in ("repository_id", "repository_owner_id", "pool_project_number"):
        if ident.get(key) != policy[key]:
            errors.append("unexpected " + key)
    if proj.get("approved_apis") != [
        "serviceusage.googleapis.com",
        "compute.googleapis.com",
    ]:
        errors.append("unexpected exercise API list")
    if (
        state.get("bucket") != project + "-state"
        or state.get("prefix") != "foundation/" + env
    ):
        errors.append("unexpected state destination")
    if (
        state.get("restore_tested") is not True
        or audit.get("state_data_access_enabled") is not True
    ):
        errors.append("missing state recovery or data access review")
    if len(labels) > 64 or any(
        not re.fullmatch(r"[a-z][a-z0-9_-]{0,62}", k)
        or not isinstance(v, str)
        or not re.fullmatch(r"[a-z0-9_-]{0,63}", v)
        for k, v in labels.items()
    ):
        errors.append("invalid exercise label")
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
