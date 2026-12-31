"""Contract checks only. No Google Cloud requests or token validation."""

import sys, json, re
from pathlib import Path

# Pinned teaching inputs. Changes require joint review with the fixtures.
EXPECTED = {
    "allowed_environments": ["dev", "staging", "prod"],
    "allowed_regions": ["us-central1", "us-east1", "us-east4", "us-west1"],
    "allowed_resource_types": ["terraform_data"],
    "deny_destructive_actions": True,
    "deny_primitive_roles": True,
    "deny_secret_payload_in_state": True,
    "deny_static_keys": True,
    "deny_unapproved_key_destruction": True,
    "pool_project_number": "444444444444",
    "projects": {
        "dev": ["sample-iac-dev-048", "111111111111"],
        "prod": ["sample-iac-prod-048", "222222222222"],
        "staging": ["sample-iac-staging-048", "333333333333"],
    },
    "repository_id": "7654321",
    "repository_owner_id": "1234567",
    "require_audit": True,
    "require_kms_recovery": True,
    "require_least_privilege": True,
    "require_org_policy": True,
    "require_secret_metadata_only": True,
    "require_secure_state": True,
    "require_security_approval": True,
    "require_specific_oidc_trust": True,
    "require_state_isolation": True,
    "require_ticket": True,
    "require_wif": True,
    "required_labels": ["environment", "managed-by", "owner"],
}
DEV = {
    "audit_logs_enabled": True,
    "change_ticket": "CHG-GCP-SEC-DEV",
    "dbre_approved": True,
    "environment": "dev",
    "gcs_state_private": True,
    "gcs_state_versioned": True,
    "iam_deny_reviewed": True,
    "impersonation_scoped": True,
    "kms_enabled": True,
    "kms_recovery_tested": True,
    "kms_rotation_reviewed": True,
    "least_privilege": True,
    "oidc_trust_reviewed": True,
    "org_policy_reviewed": True,
    "owner": "security-sre",
    "primitive_roles_used": False,
    "project_id": "sample-iac-dev-048",
    "project_number": "111111111111",
    "region": "us-central1",
    "secret_metadata_only": True,
    "secret_payload_in_state": False,
    "security_approved": True,
    "static_service_account_keys": False,
    "wif_enabled": True,
}
NAMES = [
    "terraform_data.iam_contract",
    "terraform_data.operations_contract",
    "terraform_data.kms_secrets_contract",
    "terraform_data.wif_contract",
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
DEPENDENCY = {'terraform_data.iam_contract': None,
 'terraform_data.kms_secrets_contract': 'wif_id',
 'terraform_data.operations_contract': 'security_id',
 'terraform_data.wif_contract': 'iam_id'}

# Reviewed values for this fixed exercise. Compare the planned records, too.
KNOWN_INPUTS = {'terraform_data.iam_contract': {'iam_deny_reviewed': True,
                                 'labels': {'environment': 'dev',
                                            'managed-by': 'terraform',
                                            'owner': 'security-sre'},
                                 'least_privilege': True,
                                 'org_policy_reviewed': True,
                                 'primitive_roles_used': False,
                                 'project_id': 'sample-iac-dev-048',
                                 'project_number': '111111111111',
                                 'region': 'us-central1'},
 'terraform_data.kms_secrets_contract': {'kms_enabled': True,
                                         'kms_recovery_tested': True,
                                         'kms_rotation_reviewed': True,
                                         'secret_metadata_only': True,
                                         'secret_payload_in_state': False},
 'terraform_data.operations_contract': {'audit_logs_enabled': True,
                                        'change_ticket': 'CHG-GCP-SEC-DEV',
                                        'dbre_approved': True,
                                        'gcs_state_private': True,
                                        'gcs_state_versioned': True,
                                        'security_approved': True},
 'terraform_data.wif_contract': {'impersonation_scoped': True,
                                 'oidc_trust_reviewed': True,
                                 'static_service_account_keys': False,
                                 'wif_enabled': True}}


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
    if m.get("state_namespace") != "iac-" + str(env) + "-" + str(project) + "-security":
        errors.append("state isolation mismatch")
    checks = {
        "iam": (
            [
                "least_privilege",
                "iam_deny_reviewed",
                "org_policy_reviewed",
                "break_glass_tested",
                "service_agent_access_reviewed",
            ],
            ["primitive_roles_used"],
        ),
        "identity": (
            ["wif_enabled", "impersonation_scoped", "gke_workload_identity_reviewed"],
            ["static_service_account_keys"],
        ),
        "kms": (
            [
                "enabled",
                "rotation_reviewed",
                "recovery_tested",
                "service_agent_grants_reviewed",
            ],
            ["key_version_destruction_approved"],
        ),
        "secrets": (
            [
                "metadata_only",
                "rotation_owner_assigned",
                "secret_accessor_least_privilege",
                "version_recovery_tested",
            ],
            ["payload_in_state"],
        ),
        "state": (
            [
                "private",
                "public_access_prevention",
                "versioned",
                "encrypted",
                "locking",
                "environment_isolated",
            ],
            [],
        ),
        "audit": (
            [
                "logs_enabled",
                "security_monitoring_enabled",
                "security_approved",
                "dbre_approved",
                "change_approved",
            ],
            [],
        ),
    }
    for section, (true_keys, false_keys) in checks.items():
        obj = m.get(section)
        if not isinstance(obj, dict):
            obj = {}
        for key in true_keys:
            if obj.get(key) is not True:
                errors.append("missing " + section + " control " + key)
        for key in false_keys:
            if obj.get(key) is not False:
                errors.append("forbidden " + section + " control " + key)
    ident = m.get("identity")
    if not isinstance(ident, dict):
        ident = {}
    if ident.get("oidc_issuer") != "https://token.actions.githubusercontent.com":
        errors.append("unapproved OIDC issuer")
    if (
        ident.get("oidc_audience")
        != "https://iam.googleapis.com/projects/"
        + policy["pool_project_number"]
        + "/locations/global/workloadIdentityPools/ci-pool/providers/github"
    ):
        errors.append("OIDC audience mismatch")
    if ident.get(
        "oidc_subject"
    ) != "repo:example-org/platform-infra:environment:" + str(env):
        errors.append("OIDC subject mismatch")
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
        "gke_workload_identity_reviewed",
        "impersonation_scoped",
        "oidc_audience",
        "oidc_issuer",
        "oidc_subject",
        "pool_project_number",
        "repository_id",
        "repository_owner_id",
        "static_service_account_keys",
        "wif_enabled",
    ]:
        errors.append("unexpected identity fields")
    for key in ("repository_id", "repository_owner_id", "pool_project_number"):
        if ident.get(key) != policy[key]:
            errors.append("unexpected " + key)
    expected_fields = {
        "audit": [
            "change_approved",
            "dbre_approved",
            "kms_data_access_enabled",
            "logs_enabled",
            "secret_data_access_enabled",
            "security_approved",
            "security_monitoring_enabled",
            "state_data_access_enabled",
        ],
        "change_ticket": None,
        "environment": None,
        "iam": [
            "break_glass_tested",
            "iam_deny_reviewed",
            "least_privilege",
            "member",
            "org_policy_reviewed",
            "primitive_roles_used",
            "role",
            "scope",
            "service_agent_access_reviewed",
        ],
        "identity": [
            "gke_workload_identity_reviewed",
            "impersonation_scoped",
            "oidc_audience",
            "oidc_issuer",
            "oidc_subject",
            "pool_project_number",
            "repository_id",
            "repository_owner_id",
            "static_service_account_keys",
            "wif_enabled",
        ],
        "kms": [
            "destruction_requested",
            "enabled",
            "key_location",
            "key_version_destruction_approved",
            "recovery_tested",
            "rotation_days",
            "rotation_reviewed",
            "service_agent_grants_reviewed",
            "version_state",
        ],
        "labels": ["environment", "managed-by", "owner"],
        "owner": None,
        "project_id": None,
        "project_number": None,
        "region": None,
        "secrets": [
            "metadata_only",
            "payload_in_state",
            "rotation_owner_assigned",
            "secret_accessor_least_privilege",
            "version_destroy_delay_days",
            "version_recovery_tested",
        ],
        "state": [
            "bucket",
            "encrypted",
            "environment_isolated",
            "locking",
            "prefix",
            "private",
            "public_access_prevention",
            "restore_tested",
            "uniform_bucket_access",
            "versioned",
        ],
        "state_namespace": None,
    }
    if set(m) != set(expected_fields):
        return errors + ["unexpected manifest fields"]
    for section, fields in expected_fields.items():
        if fields is not None and (
            not isinstance(m[section], dict) or sorted(m[section]) != fields
        ):
            return errors + ["missing or unexpected fields in " + section]
    state = m["state"]
    audit = m["audit"]
    iam = m["iam"]
    if (
        iam["role"] != "roles/secretmanager.secretAccessor"
        or iam["scope"] != f"projects/{project}/secrets/orders-db"
        or iam["member"]
        != f"serviceAccount:orders-runtime@{project}.iam.gserviceaccount.com"
    ):
        errors.append("unexpected runtime secret access")
    kms = m["kms"]
    if (
        kms["key_location"] != m.get("region")
        or kms["version_state"] != "ENABLED"
        or kms["destruction_requested"] is not False
        or type(kms["rotation_days"]) is not int
        or not 1 <= kms["rotation_days"] <= 90
    ):
        errors.append("unexpected exercise key controls")
    delay = m["secrets"]["version_destroy_delay_days"]
    if type(delay) is not int or delay != 30:
        errors.append("require exercise secret recovery delay")
    if (
        state["uniform_bucket_access"] is not True
        or audit["kms_data_access_enabled"] is not True
        or audit["secret_data_access_enabled"] is not True
    ):
        errors.append("insufficient state or audit controls")
    if (
        state.get("bucket") != project + "-state"
        or state.get("prefix") != "security/" + env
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
