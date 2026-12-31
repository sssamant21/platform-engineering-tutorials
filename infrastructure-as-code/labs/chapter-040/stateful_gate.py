"""Narrow exercise checks for the synthetic update and first local dev plan."""

import json
import re
import sys
from pathlib import Path

ADDRESSES = {
    "terraform_data.database_contract",
    "terraform_data.object_storage_contract",
    "terraform_data.recovery_contract",
    "terraform_data.volume_contract",
}
DEV = {
    "aws_account_id": "111122223333",
    "backup_restore_tested": True,
    "backup_retention_days": 7,
    "change_ticket": "CHG-STATEFUL-DEV",
    "cloudwatch_enabled": True,
    "database_deletion_protection": True,
    "database_encrypted": True,
    "database_multi_az": True,
    "dr_region": "us-west-2",
    "ebs_encrypted": True,
    "efs_encrypted": True,
    "environment": "dev",
    "kms_decrypt_tested": True,
    "owner": "dbre-sandbox",
    "primary_region": "us-east-1",
    "rpo_minutes": 60,
    "rto_minutes": 240,
    "s3_encryption_enabled": True,
    "s3_public_access_blocked": True,
    "s3_versioning_enabled": True,
}


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def invalid(_):
    raise ValueError("invalid constant")


def read(path):
    return json.loads(
        Path(path).read_text(encoding="utf-8"),
        object_pairs_hook=unique,
        parse_constant=invalid,
    )


def matches(values, expected):
    return (
        isinstance(values, list)
        and len(values) == len(expected)
        and all(isinstance(v, str) for v in values)
        and set(values) == expected
    )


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
            if (
                not isinstance(entry, dict)
                or type(entry.get("value")) is not type(wanted)
                or entry["value"] != wanted
            ):
                return ["wrong dev input"]
    changes = plan.get("resource_changes")
    if not isinstance(changes, list) or len(changes) != len(ADDRESSES):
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
        action = "create" if dev else ("update" if "recovery" in address else "no-op")
        if (
            not isinstance(change, dict)
            or change.get("actions") != [action]
            or "importing" in change
        ):
            return ["unexpected action"]
        if dev and (
            item.get("provider_name") != "terraform.io/builtin/terraform"
            or change.get("before") is not None
        ):
            return ["unexpected provider or existing object"]
    return []


def validate(m, plan, policy):
    if not isinstance(m, dict) or not isinstance(policy, dict):
        return ["invalid input"]
    flags = (
        "require_ticket",
        "require_state_isolation",
        "require_multi_az",
        "require_database_encryption",
        "require_deletion_protection",
        "require_pitr",
        "require_restorable_backups",
        "require_s3_versioning",
        "require_s3_encryption",
        "deny_public_s3",
        "require_volume_encryption",
        "require_cross_region_dr",
        "require_kms_recovery",
        "require_dr_drill",
        "require_audit",
        "deny_destructive_actions",
    )
    accounts = policy.get("accounts")
    if (
        any(policy.get(k) is not True for k in flags)
        or not matches(policy.get("allowed_environments"), {"dev", "staging", "prod"})
        or not matches(
            policy.get("allowed_regions"), {"us-east-1", "us-east-2", "us-west-2"}
        )
        or not matches(
            policy.get("required_tags"), {"Environment", "ManagedBy", "Owner"}
        )
        or policy.get("allowed_resource_types") != ["terraform_data"]
        or not isinstance(accounts, dict)
        or set(accounts) != set(policy["allowed_environments"])
        or not all(
            isinstance(a, str) and re.fullmatch("[0-9]{12}", a)
            for a in accounts.values()
        )
        or len(set(accounts.values())) != len(accounts)
    ):
        return ["invalid exercise policy"]
    errors = plan_errors(plan)
    env = m.get("environment")
    if env not in policy["allowed_environments"]:
        return errors + ["invalid environment"]
    account = accounts[env]
    if m.get("aws_account_id") != account:
        errors.append("unexpected account")
    if not matches(
        policy.get("allowed_database_engines"), {"postgres", "aurora-postgresql"}
    ):
        return errors + ["invalid engine policy"]
    primary = m.get("primary_region")
    dr = m.get("dr_region")
    if primary not in policy["allowed_regions"]:
        errors.append("unapproved primary region")
    if dr not in policy["allowed_regions"] or dr == primary:
        errors.append("invalid DR region")
    for key in ("owner", "change_ticket"):
        if not isinstance(m.get(key), str) or not m[key].strip():
            errors.append("missing " + key)
    if m.get("state_namespace") != "iac-" + str(env) + "-" + str(account) + "-stateful":
        errors.append("state isolation mismatch")
    db = m.get("database")
    if not isinstance(db, dict):
        db = {}
    if db.get("engine") not in policy["allowed_database_engines"]:
        errors.append("unapproved database engine")
    for key in (
        "multi_az",
        "encrypted",
        "deletion_protection",
        "pitr_enabled",
        "private_subnets",
        "backup_restore_tested",
    ):
        if db.get(key) is not True:
            errors.append("missing database control " + key)
    retention = db.get("backup_retention_days")
    if type(retention) is not int or not 7 <= retention <= 35:
        errors.append("database backup retention must be 7-35 days")
    s3 = m.get("s3")
    if not isinstance(s3, dict):
        s3 = {}
    for key in (
        "versioning",
        "encrypted",
        "public_access_blocked",
        "lifecycle_reviewed",
        "restore_tested",
    ):
        if s3.get(key) is not True:
            errors.append("missing S3 control " + key)
    volumes = m.get("volumes")
    if not isinstance(volumes, dict):
        volumes = {}
    for key in (
        "ebs_encrypted",
        "efs_encrypted",
        "ebs_snapshot_tested",
        "efs_restore_tested",
    ):
        if volumes.get(key) is not True:
            errors.append("missing volume control " + key)
    recovery = m.get("recovery")
    if not isinstance(recovery, dict):
        recovery = {}
    for key, low, high in (("rpo_minutes", 0, 1440), ("rto_minutes", 1, 1440)):
        v = recovery.get(key)
        if type(v) is not int or not low <= v <= high:
            errors.append("invalid recovery objective " + key)
    for key in (
        "cross_region_backup",
        "writer_fencing_tested",
        "kms_decrypt_tested",
        "dr_drill_passed",
    ):
        if recovery.get(key) is not True:
            errors.append("missing recovery control " + key)
    audit = m.get("audit")
    if not isinstance(audit, dict):
        audit = {}
    for key in (
        "cloudwatch_enabled",
        "cloudtrail_enabled",
        "security_reviewed",
        "dbre_approved",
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
    for name in ("rpo_minutes", "rto_minutes"):
        target = recovery.get(name)
        observed = recovery.get("observed_" + name)
        if (
            type(target) is not int
            or type(observed) is not int
            or not 0 <= observed <= target
        ):
            errors.append("missing or missed recovery measurement " + name)
    if env == "prod":
        for name, limit in (("rpo_minutes", 15), ("rto_minutes", 60)):
            if type(recovery.get(name)) is int and recovery[name] > limit:
                errors.append("production objective relaxed " + name)
    if db.get("publicly_accessible") is not False:
        errors.append("private database required")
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
