"""Contract checks only. No Azure requests or token validation."""

import sys, json
from pathlib import Path

# Pinned teaching inputs. Changes require joint review with the fixtures.
EXPECTED = {
    "allowed_environments": ["dev", "staging", "prod"],
    "allowed_locations": ["eastus", "eastus2", "centralus", "westus2"],
    "allowed_oidc_audiences": ["api://AzureADTokenExchange"],
    "allowed_oidc_issuers": ["https://token.actions.githubusercontent.com"],
    "allowed_resource_types": ["terraform_data"],
    "deny_destructive_actions": True,
    "deny_static_secrets": True,
    "repository": "example-org/platform-infra",
    "require_activity_logs": True,
    "require_azure_policy": True,
    "require_key_vault_private": True,
    "require_managed_identity": True,
    "require_oidc": True,
    "require_scoped_rbac": True,
    "require_secure_state": True,
    "require_state_isolation": True,
    "require_state_recovery": True,
    "require_ticket": True,
    "required_tags": ["Environment", "ManagedBy", "Owner"],
    "subscriptions": {
        "dev": "22222222-2222-4222-8222-222222222222",
        "prod": "33333333-3333-4333-8333-333333333333",
        "staging": "44444444-4444-4444-8444-444444444444",
    },
    "tenant_id": "11111111-1111-4111-8111-111111111111",
}
DEV = {
    "activity_logs_enabled": True,
    "azure_policy_enabled": True,
    "change_ticket": "CHG-AZURE-DEV",
    "environment": "dev",
    "location": "eastus2",
    "oidc_federation_enabled": True,
    "owner": "platform-sre",
    "rbac_least_privilege_reviewed": True,
    "state_encrypted": True,
    "state_locking_enabled": True,
    "state_private": True,
    "static_client_secret_used": False,
    "subscription_id": "22222222-2222-4222-8222-222222222222",
    "tenant_id": "11111111-1111-4111-8111-111111111111",
}
NAMES = [
    "terraform_data.audit_contract",
    "terraform_data.governance_contract",
    "terraform_data.state_contract",
    "terraform_data.subscription_contract",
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
DEPENDENCY = {'terraform_data.audit_contract': 'state_contract_id',
 'terraform_data.governance_contract': 'subscription_contract_id',
 'terraform_data.state_contract': 'governance_id',
 'terraform_data.subscription_contract': None}

# Reviewed values for this fixed exercise. Compare the planned records, too.
KNOWN_INPUTS = {'terraform_data.audit_contract': {'activity_logs_enabled': True,
                                   'change_ticket': 'CHG-AZURE-DEV'},
 'terraform_data.governance_contract': {'azure_policy_enabled': True,
                                        'oidc_federation_enabled': True,
                                        'rbac_least_privilege_reviewed': True,
                                        'static_client_secret_used': False},
 'terraform_data.state_contract': {'encrypted': True,
                                   'locking_enabled': True,
                                   'private': True},
 'terraform_data.subscription_contract': {'environment': 'dev',
                                          'location': 'eastus2',
                                          'subscription_id': '22222222-2222-4222-8222-222222222222',
                                          'tags': {'Environment': 'dev',
                                                   'ManagedBy': 'terraform',
                                                   'Owner': 'platform-sre'},
                                          'tenant_id': '11111111-1111-4111-8111-111111111111'}}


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
        action = "create" if dev else ("update" if "governance" in address else "no-op")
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
    if m.get("location") not in policy["allowed_locations"]:
        errors.append("unapproved location")
    for key in ("owner", "change_ticket"):
        if not isinstance(m.get(key), str) or not m[key].strip():
            errors.append("missing " + key)
    if m.get("state_namespace") != "iac-" + str(env) + "-" + str(sub):
        errors.append("state isolation mismatch")
    ident = m.get("identity")
    if not isinstance(ident, dict):
        ident = {}
    if ident.get("oidc_federation_enabled") is not True:
        errors.append("OIDC federation required")
    if ident.get("static_client_secret_used") is not False:
        errors.append("static secret forbidden")
    if ident.get("oidc_issuer") not in policy["allowed_oidc_issuers"]:
        errors.append("unapproved OIDC issuer")
    if ident.get("oidc_audience") not in policy["allowed_oidc_audiences"]:
        errors.append("unapproved OIDC audience")

    if (
        ident.get("oidc_subject")
        != "repo:" + policy["repository"] + ":environment:" + env
    ):
        errors.append("wrong repository or environment")
    if set(ident) != {
        "oidc_federation_enabled",
        "static_client_secret_used",
        "oidc_issuer",
        "oidc_audience",
        "oidc_subject",
        "least_privilege_reviewed",
        "role_assignment_wildcard",
    }:
        errors.append("unexpected identity fields")
    if ident.get("least_privilege_reviewed") is not True:
        errors.append("least privilege review required")
    if ident.get("role_assignment_wildcard") is not False:
        errors.append("wildcard role assignment forbidden")
    gov = m.get("governance")
    if not isinstance(gov, dict):
        gov = {}
    for key in (
        "azure_policy_enabled",
        "rbac_scoped",
        "resource_providers_reviewed",
        "allowed_locations_enforced",
    ):
        if gov.get(key) is not True:
            errors.append("missing governance control " + key)
    state = m.get("state")
    if not isinstance(state, dict):
        state = {}
    for key in (
        "encrypted",
        "private_endpoint_or_restricted_network",
        "azuread_auth",
        "locking_enabled",
        "versioning_enabled",
        "backup_recovery_tested",
    ):
        if state.get(key) is not True:
            errors.append("missing state control " + key)
    security = m.get("security")
    if not isinstance(security, dict):
        security = {}
    for key in (
        "key_vault_private",
        "managed_identity_enabled",
        "activity_logs_enabled",
        "defender_reviewed",
    ):
        if security.get(key) is not True:
            errors.append("missing security control " + key)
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
