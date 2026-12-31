"""Contract checks only. No Azure requests or token validation."""

import sys, json
from pathlib import Path

# Pinned teaching inputs. Changes require joint review with the fixtures.
EXPECTED = {
    "allowed_environments": ["dev", "staging", "prod"],
    "allowed_oidc_audiences": ["api://AzureADTokenExchange"],
    "allowed_oidc_issuers": ["https://token.actions.githubusercontent.com"],
    "allowed_resource_types": ["terraform_data"],
    "deny_destructive_actions": True,
    "deny_plaintext_secret_state": True,
    "deny_privileged_roles": True,
    "deny_static_secrets": True,
    "repository": "example-org/platform-infra",
    "require_audit": True,
    "require_cmk_recovery": True,
    "require_key_vault_private": True,
    "require_key_vault_rbac": True,
    "require_managed_identity": True,
    "require_oidc": True,
    "require_purge_protection": True,
    "require_scoped_rbac": True,
    "require_secret_rotation": True,
    "require_secure_state": True,
    "require_state_isolation": True,
    "require_ticket": True,
    "required_tags": ["Environment", "ManagedBy", "Owner"],
    "subscriptions": {
        "dev": "22222222-2222-4222-8222-222222222222",
        "prod": "33333333-3333-4333-8333-333333333333",
        "staging": "44444444-4444-4444-8444-444444444444",
    },
    "tenant_id": "11111111-1111-4111-8111-111111111111",
    "workload_principals": {
        "dev": "55555555-1234-4123-8123-123456789012",
        "prod": "77777777-1234-4123-8123-123456789012",
        "staging": "66666666-1234-4123-8123-123456789012",
    },
}
DEV = {
    "audit_logs_enabled": True,
    "change_ticket": "CHG-AZSEC-DEV",
    "cmk_recovery_tested": True,
    "environment": "dev",
    "key_vault_private": True,
    "key_vault_purge_protection": True,
    "key_vault_rbac_enabled": True,
    "managed_identity_enabled": True,
    "oidc_federation_enabled": True,
    "owner": "security-sre",
    "privileged_role_assignment_used": False,
    "rbac_least_privilege_reviewed": True,
    "secret_rotation_enabled": True,
    "state_encrypted": True,
    "state_private": True,
    "static_client_secret_used": False,
    "subscription_id": "22222222-2222-4222-8222-222222222222",
    "tenant_id": "11111111-1111-4111-8111-111111111111",
}
NAMES = [
    "terraform_data.audit_contract",
    "terraform_data.rbac_contract",
    "terraform_data.identity_contract",
    "terraform_data.vault_contract",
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
DEPENDENCY = {'terraform_data.audit_contract': 'vault_id',
 'terraform_data.identity_contract': None,
 'terraform_data.rbac_contract': 'identity_id',
 'terraform_data.vault_contract': 'rbac_id'}

# Reviewed values for this fixed exercise. Compare the planned records, too.
KNOWN_INPUTS = {'terraform_data.audit_contract': {'audit_logs_enabled': True,
                                   'change_ticket': 'CHG-AZSEC-DEV',
                                   'state_encrypted': True,
                                   'state_private': True},
 'terraform_data.identity_contract': {'managed_identity_enabled': True,
                                      'oidc_federation_enabled': True,
                                      'static_client_secret_used': False,
                                      'subscription_id': '22222222-2222-4222-8222-222222222222',
                                      'tags': {'Environment': 'dev',
                                               'ManagedBy': 'terraform',
                                               'Owner': 'security-sre'},
                                      'tenant_id': '11111111-1111-4111-8111-111111111111'},
 'terraform_data.rbac_contract': {'privileged_role_assignment_used': False,
                                  'rbac_least_privilege_reviewed': True},
 'terraform_data.vault_contract': {'cmk_recovery_tested': True,
                                   'key_vault_private': True,
                                   'key_vault_purge_protection': True,
                                   'key_vault_rbac_enabled': True,
                                   'secret_rotation_enabled': True}}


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
        action = "create" if dev else ("update" if "rbac" in address else "no-op")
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
    sub = policy["subscriptions"][env]
    if m.get("subscription_id") != sub or m.get("tenant_id") != policy["tenant_id"]:
        errors.append("wrong tenant or subscription")
    fields = {
        "audit": [
            "activity_logs_enabled",
            "dbre_approved",
            "rotation_drill_passed",
            "security_reviewed",
        ],
        "change_ticket": None,
        "environment": None,
        "identity": [
            "managed_identity_enabled",
            "oidc_audience",
            "oidc_enabled",
            "oidc_issuer",
            "oidc_subject",
            "static_client_secret_used",
        ],
        "key_vault": [
            "cmk_recovery_tested",
            "diagnostics_enabled",
            "plaintext_secret_in_state",
            "private_access",
            "public_network_access_enabled",
            "purge_protection",
            "rbac_enabled",
            "secret_rotation_enabled",
            "soft_delete_enabled",
            "soft_delete_retention_days",
        ],
        "owner": None,
        "rbac": [
            "least_privilege_reviewed",
            "principal_id",
            "privileged_role_assignment_used",
            "role",
            "role_assignments_audited",
            "scope",
            "wildcard_scope_used",
        ],
        "state": [
            "azuread_auth",
            "encrypted",
            "locking_enabled",
            "private",
            "versioning_enabled",
        ],
        "state_namespace": None,
        "subscription_id": None,
        "tags": ["Environment", "ManagedBy", "Owner"],
        "tenant_id": None,
    }
    if set(m) != set(fields):
        return errors + ["unexpected or missing manifest fields"]
    for key, nested in fields.items():
        if nested is not None and (
            not isinstance(m[key], dict) or sorted(m[key]) != nested
        ):
            return errors + ["unexpected or missing fields in " + key]
    for key in ("owner", "change_ticket"):
        if not isinstance(m.get(key), str) or not m[key].strip():
            errors.append("missing " + key)
    if m.get("state_namespace") != "iac-" + str(env) + "-" + str(sub) + "-security":
        errors.append("state isolation mismatch")
    ident = m.get("identity")
    if not isinstance(ident, dict):
        ident = {}
    if ident.get("oidc_enabled") is not True:
        errors.append("OIDC required")
    if ident.get("static_client_secret_used") is not False:
        errors.append("static client secret forbidden")
    if ident.get("oidc_issuer") not in policy["allowed_oidc_issuers"]:
        errors.append("unapproved OIDC issuer")
    if ident.get("oidc_audience") not in policy["allowed_oidc_audiences"]:
        errors.append("unapproved OIDC audience")

    if (
        ident.get("oidc_subject")
        != "repo:" + policy["repository"] + ":environment:" + env
    ):
        errors.append("wrong repository or environment")
    if ident.get("managed_identity_enabled") is not True:
        errors.append("managed identity required")
    rbac = m.get("rbac")
    if not isinstance(rbac, dict):
        rbac = {}
    for key in ("least_privilege_reviewed", "role_assignments_audited"):
        if rbac.get(key) is not True:
            errors.append("missing RBAC control " + key)
    for key in ("privileged_role_assignment_used", "wildcard_scope_used"):
        if rbac.get(key) is not False:
            errors.append("forbidden RBAC " + key)
    vault = m.get("key_vault")
    if not isinstance(vault, dict):
        vault = {}
    for key in (
        "rbac_enabled",
        "private_access",
        "purge_protection",
        "soft_delete_enabled",
        "secret_rotation_enabled",
        "diagnostics_enabled",
        "cmk_recovery_tested",
    ):
        if vault.get(key) is not True:
            errors.append("missing vault control " + key)
    if vault.get("plaintext_secret_in_state") is not False:
        errors.append("plaintext secret in state forbidden")
    state = m.get("state")
    if not isinstance(state, dict):
        state = {}
    for key in (
        "encrypted",
        "private",
        "azuread_auth",
        "locking_enabled",
        "versioning_enabled",
    ):
        if state.get(key) is not True:
            errors.append("missing state control " + key)
    audit = m.get("audit")
    if not isinstance(audit, dict):
        audit = {}
    for key in (
        "activity_logs_enabled",
        "security_reviewed",
        "dbre_approved",
        "rotation_drill_passed",
    ):
        if audit.get(key) is not True:
            errors.append("missing audit control " + key)
    tags = m.get("tags")
    if not isinstance(tags, dict):
        tags = {}
    for key in policy["required_tags"]:
        if not isinstance(tags.get(key), str) or not tags[key].strip():
            errors.append("missing tag " + key)
    if (
        tags.get("Environment") != env
        or tags.get("Owner") != m.get("owner")
        or tags.get("ManagedBy") != "terraform"
    ):
        errors.append("tag identity mismatch")

    scope = f"/subscriptions/{sub}/resourceGroups/rg-{env}-app/providers/Microsoft.KeyVault/vaults/kv-{env}-app"
    if (
        rbac["scope"] != scope
        or rbac["role"] != "Key Vault Secrets User"
        or rbac["principal_id"] != policy["workload_principals"][env]
    ):
        errors.append("unexpected workload principal, scope or role")
    if vault["public_network_access_enabled"] is not False:
        errors.append("disable public vault access")
    days = vault["soft_delete_retention_days"]
    if type(days) is not int or not 7 <= days <= 90 or (env == "prod" and days != 90):
        errors.append("invalid exercise retention")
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
