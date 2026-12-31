"""Contract checks only. No Azure requests or token validation."""

import sys, json, re, math
from datetime import datetime
from pathlib import Path

# Pinned teaching inputs. Changes require joint review with the fixtures.
EXPECTED = {
    "allowed_environments": ["dev", "staging", "prod"],
    "allowed_locations": ["eastus", "eastus2", "centralus", "westus2"],
    "allowed_resource_types": ["terraform_data"],
    "deny_destructive_actions": True,
    "max_rpo_minutes": 60,
    "max_rto_minutes": 240,
    "require_backup": True,
    "require_dbre_approval": True,
    "require_ha": True,
    "require_key_recovery": True,
    "require_monitoring": True,
    "require_pitr": True,
    "require_private_data": True,
    "require_restore_drill": True,
    "require_state_isolation": True,
    "require_storage_security": True,
    "require_ticket": True,
    "require_tls": True,
    "required_tags": ["Environment", "ManagedBy", "Owner"],
    "subscriptions": {
        "dev": "22222222-2222-4222-8222-222222222222",
        "prod": "33333333-3333-4333-8333-333333333333",
        "staging": "44444444-4444-4444-8444-444444444444",
    },
    "tenant_id": "11111111-1111-4111-8111-111111111111",
}
DEV = {
    "backup_enabled": True,
    "change_ticket": "CHG-AZDATA-DEV",
    "dbre_approved": True,
    "diagnostics_enabled": True,
    "encryption_enabled": True,
    "environment": "dev",
    "key_vault_purge_protection": True,
    "location": "eastus2",
    "owner": "data-platform-sre",
    "pitr_enabled": True,
    "postgresql_ha": True,
    "postgresql_private": True,
    "postgresql_retention_days": 14,
    "postgresql_tls": True,
    "restore_drill_tested": True,
    "rpo_minutes": 60,
    "rto_minutes": 240,
    "security_approved": True,
    "sql_private": True,
    "sql_tls": True,
    "storage_private": True,
    "storage_versioning": True,
    "subscription_id": "22222222-2222-4222-8222-222222222222",
}
NAMES = [
    "terraform_data.data_contract",
    "terraform_data.recovery_contract",
    "terraform_data.operations_contract",
    "terraform_data.storage_contract",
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
DEPENDENCY = {'terraform_data.data_contract': None,
 'terraform_data.operations_contract': 'recovery_id',
 'terraform_data.recovery_contract': 'storage_id',
 'terraform_data.storage_contract': 'data_id'}

# Reviewed values for this fixed exercise. Compare the planned records, too.
KNOWN_INPUTS = {'terraform_data.data_contract': {'location': 'eastus2',
                                  'postgresql_ha': True,
                                  'postgresql_private': True,
                                  'postgresql_retention_days': 14,
                                  'postgresql_tls': True,
                                  'sql_private': True,
                                  'sql_tls': True,
                                  'subscription_id': '22222222-2222-4222-8222-222222222222',
                                  'tags': {'Environment': 'dev',
                                           'ManagedBy': 'terraform',
                                           'Owner': 'data-platform-sre'}},
 'terraform_data.operations_contract': {'change_ticket': 'CHG-AZDATA-DEV',
                                        'dbre_approved': True,
                                        'diagnostics_enabled': True,
                                        'security_approved': True},
 'terraform_data.recovery_contract': {'backup_enabled': True,
                                      'pitr_enabled': True,
                                      'restore_drill_tested': True,
                                      'rpo_minutes': 60,
                                      'rto_minutes': 240},
 'terraform_data.storage_contract': {'encryption_enabled': True,
                                     'key_vault_purge_protection': True,
                                     'storage_private': True,
                                     'storage_versioning': True}}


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
        action = "create" if dev else ("update" if "recovery" in address else "no-op")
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


def drill_errors(recovery):
    try:
        times = []
        for field in ("last_commit_utc", "interruption_utc", "service_restored_utc"):
            t = recovery[field]
            if not isinstance(t, str) or not re.fullmatch(
                r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", t
            ):
                return ["invalid drill timestamp"]
            times.append(datetime.strptime(t, "%Y-%m-%dT%H:%M:%SZ"))
        commit, incident, ready = times
        if not commit <= incident < ready:
            return ["invalid drill sequence"]
        for name, delta in (
            ("rpo_minutes", incident - commit),
            ("rto_minutes", ready - incident),
        ):
            target = recovery[name]
            observed = recovery["observed_" + name]
            if type(target) is not int or not (
                int(name == "rto_minutes") <= target <= EXPECTED["max_" + name]
            ):
                return ["invalid target " + name]
            if (
                type(observed) is not int
                or observed != math.ceil(delta.total_seconds() / 60)
                or observed > target
            ):
                return ["inconsistent or missed " + name]
    except (KeyError, ValueError):
        return ["missing or invalid recovery evidence"]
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
        errors.append("wrong subscription or tenant")
    if m.get("location") not in policy["allowed_locations"]:
        errors.append("unapproved location")
    for key in ("owner", "change_ticket"):
        if not isinstance(m.get(key), str) or not m[key].strip():
            errors.append("missing " + key)
    if m.get("state_namespace") != "iac-" + str(env) + "-" + str(sub) + "-data":
        errors.append("state isolation mismatch")
    checks = {
        "database": (
            [
                "postgresql_private",
                "postgresql_tls",
                "postgresql_ha",
                "postgresql_pitr",
                "postgresql_backup_retention_reviewed",
                "sql_private",
                "sql_backup_enabled",
                "sql_restore_tested",
                "connection_pool_reviewed",
            ],
            [],
        ),
        "storage": (
            [
                "private",
                "versioning",
                "soft_delete",
                "encrypted",
                "shared_keys_disabled",
                "replication_reviewed",
                "restore_tested",
            ],
            [],
        ),
        "security": (
            [
                "key_vault_private",
                "purge_protection",
                "cmk_access_reviewed",
                "cmk_recovery_tested",
                "managed_identity_enabled",
            ],
            ["plaintext_secret_in_state"],
        ),
        "recovery": (
            [
                "backup_enabled",
                "restore_drill_tested",
                "geo_recovery_reviewed",
                "integrity_verified",
            ],
            [],
        ),
        "audit": (
            [
                "diagnostics_enabled",
                "alerts_enabled",
                "dbre_approved",
                "security_approved",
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
    recovery = m.get("recovery")
    if not isinstance(recovery, dict):
        recovery = {}

    errors.extend(drill_errors(recovery))
    if recovery.get("writer_fenced") is not True:
        errors.append("writer fencing required")
    db = m.get("database")
    if not isinstance(db, dict):
        db = {}
    days = db.get("postgresql_retention_days")
    if type(days) is not int or not 7 <= days <= 35:
        errors.append("invalid PostgreSQL retention")
    if db.get("sql_tls") is not True:
        errors.append("SQL TLS required")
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
