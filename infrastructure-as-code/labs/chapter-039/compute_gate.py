"""Narrow exercise checks for the synthetic update and first local dev plan."""

import json
import re
import sys
from pathlib import Path

ADDRESSES = {
    "terraform_data.alb_contract",
    "terraform_data.audit_contract",
    "terraform_data.compute_contract",
    "terraform_data.eks_contract",
}
DEV = {
    "alb_https_enabled": True,
    "asg_desired": 2,
    "asg_max": 3,
    "asg_min": 1,
    "availability_zones": ["us-east-1a", "us-east-1b"],
    "aws_account_id": "111122223333",
    "change_ticket": "CHG-COMPUTE-DEV",
    "cloudwatch_enabled": True,
    "ebs_encrypted": True,
    "eks_control_plane_logging": True,
    "eks_private_endpoint": True,
    "eks_secrets_encrypted": True,
    "environment": "dev",
    "imds_v2_required": True,
    "owner": "platform-sre",
    "pod_identity_enabled": True,
    "region": "us-east-1",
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
        action = "create" if dev else ("update" if "eks" in address else "no-op")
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
        "require_two_azs",
        "require_private_compute",
        "require_imdsv2",
        "require_ebs_encryption",
        "require_alb_https",
        "require_eks_private_endpoint",
        "require_eks_logging",
        "require_eks_encryption",
        "require_scoped_pod_identity",
        "require_monitoring",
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
    if m.get("region") not in policy["allowed_regions"]:
        errors.append("unapproved region")
    for key in ("owner", "change_ticket"):
        if not isinstance(m.get(key), str) or not m[key].strip():
            errors.append("missing " + key)
    if m.get("state_namespace") != "iac-" + str(env) + "-" + str(account) + "-compute":
        errors.append("state isolation mismatch")
    azs = m.get("availability_zones")
    if (
        not isinstance(azs, list)
        or len(azs) < 2
        or any(not isinstance(a, str) or not a for a in azs)
        or len(set(map(str, azs))) != len(azs)
    ):
        errors.append("at least two distinct AZs required")
    compute = m.get("compute")
    if not isinstance(compute, dict):
        compute = {}
    for key in (
        "private_instances",
        "imds_v2_required",
        "ebs_encrypted",
        "immutable_ami",
        "instance_profile_scoped",
    ):
        if compute.get(key) is not True:
            errors.append("missing compute control " + key)
    caps = [compute.get(k) for k in ("asg_min", "asg_desired", "asg_max")]
    if any(type(v) is not int for v in caps) or not (
        1 <= caps[0] <= caps[1] <= caps[2]
    ):
        errors.append("invalid ASG capacity")
    elif env == "prod" and caps[0] < 2:
        errors.append("production ASG min below two")
    alb = m.get("alb")
    if not isinstance(alb, dict):
        alb = {}
    for key in ("https_enabled", "security_group_reviewed"):
        if alb.get(key) is not True:
            errors.append("missing ALB control " + key)
    if alb.get("readiness_path") != "/readyz":
        errors.append("unapproved readiness path")
    if (
        type(alb.get("healthy_target_threshold")) is not int
        or not 2 <= alb["healthy_target_threshold"] <= 10
    ):
        errors.append("invalid ALB health threshold")
    eks = m.get("eks")
    if not isinstance(eks, dict):
        eks = {}
    for key in (
        "private_endpoint",
        "control_plane_logging",
        "secrets_encrypted",
        "managed_node_groups",
        "pod_identity_scoped",
        "addon_compatibility_reviewed",
    ):
        if eks.get(key) is not True:
            errors.append("missing EKS control " + key)
    nodes = [eks.get(k) for k in ("node_min", "node_desired", "node_max")]
    if any(type(v) is not int for v in nodes) or not (
        1 <= nodes[0] <= nodes[1] <= nodes[2]
    ):
        errors.append("invalid EKS node capacity")
    elif env == "prod" and nodes[0] < 2:
        errors.append("production node minimum below two")
    audit = m.get("audit")
    if not isinstance(audit, dict):
        audit = {}
    for key in ("cloudwatch_enabled", "security_reviewed", "slo_defined"):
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
    if not isinstance(azs, list) or any(
        not isinstance(z, str)
        or not re.fullmatch(re.escape(str(m.get("region"))) + "[a-z]", z)
        for z in azs
    ):
        errors.append("zone outside selected region")
    if eks.get("public_endpoint") is not False:
        errors.append("private-only API required")
    if alb.get("asg_elb_health_checks") is not True:
        errors.append("ELB health integration required")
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
