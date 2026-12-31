"""Narrow exercise checks for the synthetic update and first local dev plan."""
import json
import re
import sys
from pathlib import Path

ADDRESSES = {"terraform_data." + n + "_contract" for n in ("identity", "kms", "secrets", "audit")}
DEV = {"environment": "dev", "owner": "platform-sre", "aws_account_id": "111122223333",
       "oidc_subject": "repo:example-org/platform-infra:environment:dev", "oidc_audience": "sts.amazonaws.com",
       "kms_rotation_enabled": True, "kms_deletion_window_days": 14, "secret_rotation_enabled": True,
       "cloudtrail_enabled": True, "change_ticket": "CHG-SEC-DEV"}
INPUTS = {
    "terraform_data.identity_contract": {
        "account_id": DEV["aws_account_id"], "oidc_subject": DEV["oidc_subject"],
        "oidc_audience": DEV["oidc_audience"], "short_lived": True,
        "tags": {"Environment":"dev", "ManagedBy":"terraform", "Owner":DEV["owner"]}},
    "terraform_data.kms_contract": {
        "rotation_enabled":True, "deletion_window_days":14, "environment":"dev"},
    "terraform_data.secrets_contract": {"rotation_enabled":True, "secret_values_in_state":False},
    "terraform_data.audit_contract": {"change_ticket":DEV["change_ticket"], "cloudtrail_enabled":True},
}
COMPUTED = {"terraform_data.secrets_contract":{"kms_contract_id"},
            "terraform_data.audit_contract":{"identity_contract_id", "secrets_contract_id"}}


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def invalid(_):
    raise ValueError("invalid constant")


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique,
                      parse_constant=invalid)


def matches(values, expected):
    return (isinstance(values, list) and len(values) == len(expected)
            and all(isinstance(v, str) for v in values) and set(values) == expected)


def identity_matches(item, address):
    # Only addresses from ADDRESSES reach this function.
    module, _, resource = address.rpartition("terraform_data.")
    name, bracket, suffix = resource.partition("[")
    if item.get("name") != name:
        return False
    if module:
        if item.get("module_address") != module.rstrip("."):
            return False
    elif "module_address" in item:
        return False
    if bracket:
        return item.get("index") == json.loads(suffix[:-1])
    return "index" not in item


def fully_known(mask):
    if isinstance(mask, dict):
        return all(fully_known(x) for x in mask.values())
    if isinstance(mask, list):
        return all(fully_known(x) for x in mask)
    return mask is False


def plan_errors(plan, dev=False):
    if not isinstance(plan, dict) or plan.get("format_version") != "1.2":
        return ["unsupported plan"]
    # Terraform 1.7 may omit newer status flags.
    for k, want in (("complete", True), ("applyable", True), ("errored", False)):
        if plan.get(k, want if dev else None) is not want:
            return ["invalid plan status"]
    for k in ("deferred_changes", "resource_drift", "action_invocations"):
        if plan.get(k, []) != []:
            return ["unexpected plan operations"]
    if dev:
        variables = plan.get("variables")
        if not isinstance(variables, dict) or set(variables) != set(DEV):
            return ["unexpected dev inputs"]
        for key, wanted in DEV.items():
            entry = variables[key]
            if (not isinstance(entry, dict) or type(entry.get("value")) is not type(wanted)
                    or entry["value"] != wanted):
                return ["wrong dev input"]
    changes = plan.get("resource_changes")
    if not isinstance(changes, list) or len(changes) != len(ADDRESSES):
        return ["incomplete plan"]
    seen = set()
    for item in changes:
        if (not isinstance(item, dict) or item.get("mode") != "managed"
                or item.get("type") != "terraform_data" or "previous_address" in item
                or "deposed" in item):
            return ["invalid resource"]
        address = item.get("address")
        if not isinstance(address, str) or address not in ADDRESSES or address in seen:
            return ["unknown or repeated address"]
        seen.add(address)
        change = item.get("change")
        if not isinstance(change, dict) or "generated_config" in change:
            return ["unexpected change metadata"]
        if dev:
            after = change.get("after")
            unknown = change.get("after_unknown", {})
            if (not identity_matches(item, address) or not isinstance(after, dict)
                    or after.get("triggers_replace") is not None or not isinstance(unknown, dict)
                    or unknown.get("triggers_replace", False) is not False):
                return ["unexpected dev identity or replacement trigger"]
            fields = INPUTS.get(address, {})
            mask = unknown.get("input", {})
            if fields and (not isinstance(mask, dict)
                           or any(not fully_known(mask.get(k, False)) for k in fields)):
                return ["unresolved required input"]
        action = "create" if dev else ("update" if "kms" in address else "no-op")
        if (not isinstance(change, dict) or change.get("actions") != [action]
                or "importing" in change):
            return ["unexpected action"]
        if dev and (item.get("provider_name") != "terraform.io/builtin/terraform"
                    or change.get("before") is not None):
            return ["unexpected provider or existing object"]
        if dev:
            after = change.get("after")
            values = after.get("input") if isinstance(after, dict) else None
            expected = INPUTS[address]
            if not isinstance(values, dict) or set(values) - set(expected) - COMPUTED.get(address, set()):
                return ["unexpected planned input"]
            if any(values.get(k) is not None for k in COMPUTED.get(address, set())):
                return ["unexpected preassigned contract ID"]
            for field, wanted in expected.items():
                if type(values.get(field)) is not type(wanted) or values[field] != wanted:
                    return ["planned security control differs from dev baseline"]
        elif set(change) != {"actions"}:
            return ["unsupported fixture fields"]
    return []


FLAGS = (
    "require_ticket", "require_state_isolation", "require_short_lived_credentials",
    "deny_static_access_keys", "require_oidc_subject_scope", "require_least_privilege",
    "deny_wildcard_admin", "require_kms_rotation", "require_kms_key_policy_review",
    "deny_unrestricted_decrypt", "deny_secret_plaintext_in_state", "require_secret_rotation",
    "deny_public_secret_policy", "require_cloudtrail", "deny_destructive_actions",
)
CONTROLS = {
    "identity": {"short_lived_credentials":True, "static_access_keys":False,
                 "least_privilege_reviewed":True, "passrole_restricted":True, "wildcard_admin":False},
    "kms": {"customer_managed":True, "rotation_enabled":True, "unrestricted_decrypt":False,
            "key_policy_reviewed":True},
    "secrets": {"plaintext_in_state":False, "rotation_enabled":True,
                "resource_policy_public":False, "runtime_identity_retrieval":True},
    "audit": {"cloudtrail_enabled":True, "config_enabled":True, "security_reviewed":True},
}


def validate(m, plan, policy):
    if not isinstance(m, dict) or not isinstance(policy, dict):
        return ["invalid input"]
    envs = {"dev", "staging", "prod"}
    accounts = policy.get("accounts")
    subjects = policy.get("subjects")
    if (any(policy.get(k) is not True for k in FLAGS)
            or not matches(policy.get("allowed_environments"), envs)
            or policy.get("allowed_oidc_issuers") != ["token.actions.githubusercontent.com"]
            or policy.get("allowed_oidc_audiences") != ["sts.amazonaws.com"]
            or not matches(policy.get("required_tags"), {"Owner","Environment","ManagedBy"})
            or policy.get("allowed_resource_types") != ["terraform_data"]
            or not isinstance(accounts, dict) or set(accounts) != envs
            or not all(isinstance(a, str) and re.fullmatch("[0-9]{12}", a) for a in accounts.values())
            or len(set(accounts.values())) != 3
            or subjects != {e: "repo:example-org/platform-infra:environment:" + e for e in envs}):
        return ["invalid exercise policy"]
    errors = plan_errors(plan)
    env = m.get("environment")
    if not isinstance(env, str) or env not in envs:
        return errors + ["invalid environment"]
    account = accounts[env]
    if m.get("aws_account_id") != account or m.get("state_namespace") != f"iac-{env}-{account}":
        errors.append("account or state mismatch")
    fields = {"environment","aws_account_id","owner","change_ticket","state_namespace","tags"}
    if set(m) != fields | set(CONTROLS):
        errors.append("unexpected manifest shape")
    for key in ("owner", "change_ticket"):
        if not isinstance(m.get(key), str) or not m[key].strip():
            errors.append("missing " + key)
    if m.get("tags") != {"Environment":env, "Owner":m.get("owner"), "ManagedBy":"terraform"}:
        errors.append("tag mismatch")
    for group, rules in CONTROLS.items():
        values = m.get(group)
        if not isinstance(values, dict) or any(values.get(k) is not v for k, v in rules.items()):
            errors.append("invalid " + group + " controls")
            continue
        extra = {}
        if group == "identity":
            extra = {"oidc_issuer":policy["allowed_oidc_issuers"][0],
                     "oidc_audience":policy["allowed_oidc_audiences"][0], "oidc_subject":subjects[env]}
        elif group == "kms":
            days = values.get("deletion_window_days")
            if type(days) is not int or not 14 <= days <= 30:
                errors.append("invalid lab deletion window")
            extra = {"deletion_window_days":days}
        if set(values) != set(rules) | set(extra) or any(values.get(k) != v for k,v in extra.items()):
            errors.append("unexpected " + group + " metadata")
    return errors


def main(argv):
    try:
        if len(argv) == 3 and argv[1] == "--initial-dev":
            errors = plan_errors(read(argv[2]), dev=True)
        elif len(argv) == 4:
            errors = validate(*(read(p) for p in argv[1:]))
        else:
            return 2
    except (OSError, ValueError, RecursionError):
        print("Invalid or unreadable input", file=sys.stderr)
        return 2
    for error in errors:
        print("DENY", error)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
