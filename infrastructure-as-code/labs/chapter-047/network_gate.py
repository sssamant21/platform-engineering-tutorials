"""Contract checks only. No Google Cloud requests or token validation."""

import sys, json, re, ipaddress
from pathlib import Path

# Pinned teaching inputs. Changes require joint review with the fixtures.
EXPECTED = {
    "allocations": {
        "dev": ["10.64.0.0/20", "10.68.0.0/16", "10.69.0.0/20"],
        "prod": ["10.84.0.0/20", "10.88.0.0/16", "10.89.0.0/20"],
        "staging": ["10.74.0.0/20", "10.78.0.0/16", "10.79.0.0/20"],
    },
    "allowed_environments": ["dev", "staging", "prod"],
    "allowed_regions": ["us-central1", "us-east1", "us-east4", "us-west1"],
    "allowed_resource_types": ["terraform_data"],
    "deny_destructive_actions": True,
    "deny_public_management_and_database_ingress": True,
    "hybrid": "10.200.0.0/16",
    "projects": {
        "dev": "sample-iac-dev-047",
        "prod": "sample-iac-prod-047",
        "staging": "sample-iac-staging-047",
    },
    "psa": "10.100.0.0/16",
    "require_custom_vpc": True,
    "require_dbre_approval": True,
    "require_dns_review": True,
    "require_flow_logs": True,
    "require_hybrid_review": True,
    "require_nat": True,
    "require_nonoverlapping_cidrs": True,
    "require_private_google_access": True,
    "require_private_service_review": True,
    "require_restricted_firewall": True,
    "require_state_isolation": True,
    "require_ticket": True,
    "required_labels": ["environment", "managed-by", "owner"],
}
DEV = {
    "change_ticket": "CHG-GCP-NET-DEV",
    "cloud_dns_reviewed": True,
    "cloud_nat_enabled": True,
    "database_public_ingress": False,
    "dbre_approved": True,
    "environment": "dev",
    "firewall_logging": True,
    "firewall_restricted": True,
    "hybrid_routes_reviewed": True,
    "monitoring_enabled": True,
    "owner": "network-sre",
    "pod_cidr": "10.68.0.0/16",
    "private_google_access": True,
    "private_service_connect_reviewed": True,
    "project_id": "sample-iac-dev-047",
    "region": "us-central1",
    "security_approved": True,
    "services_cidr": "10.69.0.0/20",
    "ssh_public_ingress": False,
    "subnet_cidr": "10.64.0.0/20",
    "vpc_custom_mode": True,
    "vpc_flow_logs_enabled": True,
}
NAMES = [
    "terraform_data.connectivity_contract",
    "terraform_data.firewall_contract",
    "terraform_data.operations_contract",
    "terraform_data.vpc_contract",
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
DEPENDENCY = {'terraform_data.connectivity_contract': 'firewall_id',
 'terraform_data.firewall_contract': 'vpc_id',
 'terraform_data.operations_contract': 'connectivity_id',
 'terraform_data.vpc_contract': None}

# Reviewed values for this fixed exercise. Compare the planned records, too.
KNOWN_INPUTS = {'terraform_data.connectivity_contract': {'cloud_dns_reviewed': True,
                                          'cloud_nat_enabled': True,
                                          'hybrid_routes_reviewed': True,
                                          'private_service_connect_reviewed': True},
 'terraform_data.firewall_contract': {'database_public_ingress': False,
                                      'firewall_logging': True,
                                      'firewall_restricted': True,
                                      'ssh_public_ingress': False},
 'terraform_data.operations_contract': {'change_ticket': 'CHG-GCP-NET-DEV',
                                        'dbre_approved': True,
                                        'monitoring_enabled': True,
                                        'security_approved': True,
                                        'vpc_flow_logs_enabled': True},
 'terraform_data.vpc_contract': {'custom_mode': True,
                                 'labels': {'environment': 'dev',
                                            'managed-by': 'terraform',
                                            'owner': 'network-sre'},
                                 'pod_cidr': '10.68.0.0/16',
                                 'private_google_access': True,
                                 'project_id': 'sample-iac-dev-047',
                                 'region': 'us-central1',
                                 'services_cidr': '10.69.0.0/20',
                                 'subnet_cidr': '10.64.0.0/20'}}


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
        action = "create" if dev else ("update" if "firewall" in address else "no-op")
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


def check_inventory(cidrs):
    pools = [
        ipaddress.IPv4Network(c)
        for c in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    ]
    seen = []
    for value in cidrs:
        try:
            if not isinstance(value, str):
                raise ValueError
            net = ipaddress.IPv4Network(value)
            if str(net) != value or not any(net.subnet_of(p) for p in pools):
                raise ValueError
        except (ValueError, TypeError):
            return ["invalid canonical RFC1918 IPv4 range"]
        if any(net.overlaps(other) for other in seen):
            return ["overlapping inventory ranges"]
        seen.append(net)
    return []


def validate(m, plan, policy):
    if not isinstance(m, dict) or not same(policy, EXPECTED):
        return ["invalid manifest or changed policy"]
    errors = plan_errors(plan)
    env = m.get("environment")
    if env not in policy["allowed_environments"]:
        return errors + ["invalid environment"]
    project = policy["projects"][env]
    if m.get("project_id") != project:
        errors.append("unexpected project")
    if m.get("region") not in policy["allowed_regions"]:
        errors.append("unapproved region")
    for key in ("owner", "change_ticket"):
        if not isinstance(m.get(key), str) or not m[key].strip():
            errors.append("missing " + key)
    if m.get("state_namespace") != "iac-" + str(env) + "-" + str(project) + "-network":
        errors.append("state isolation mismatch")
    vpc = m.get("vpc")
    if not isinstance(vpc, dict):
        vpc = {}
    for key in (
        "custom_mode",
        "shared_vpc_reviewed",
        "private_google_access",
        "secondary_ranges_reviewed",
    ):
        if vpc.get(key) is not True:
            errors.append("missing VPC control " + key)

    current = [vpc.get(k) for k in ("subnet_cidr", "pod_cidr", "services_cidr")]
    if current != policy["allocations"][env]:
        errors.append("unexpected IPAM allocation")
    other = [
        v for e, values in policy["allocations"].items() if e != env for v in values
    ]
    errors.extend(check_inventory(current + other + [policy["hybrid"], policy["psa"]]))
    if set(vpc) != {
        "custom_mode",
        "shared_vpc_reviewed",
        "subnet_cidr",
        "pod_cidr",
        "services_cidr",
        "private_google_access",
        "secondary_ranges_reviewed",
    }:
        errors.append("unexpected VPC fields")
    fw = m.get("firewall")
    if not isinstance(fw, dict):
        fw = {}
    for key in (
        "restricted",
        "logging",
        "least_privilege_targets",
        "hierarchical_policy_reviewed",
    ):
        if fw.get(key) is not True:
            errors.append("missing firewall control " + key)
    for key in ("public_ssh_ingress", "public_database_ingress"):
        if fw.get(key) is not False:
            errors.append("public ingress forbidden " + key)
    conn = m.get("connectivity")
    if not isinstance(conn, dict):
        conn = {}
    for key in (
        "cloud_nat_enabled",
        "nat_capacity_reviewed",
        "private_service_connect_reviewed",
        "cloud_dns_reviewed",
        "hybrid_routes_reviewed",
        "peering_nontransitive_reviewed",
    ):
        if conn.get(key) is not True:
            errors.append("missing connectivity control " + key)
    audit = m.get("audit")
    if not isinstance(audit, dict):
        audit = {}
    for key in (
        "vpc_flow_logs_enabled",
        "monitoring_enabled",
        "dbre_approved",
        "security_approved",
        "change_approved",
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

    expected_fw = {
        "action": "allow",
        "direction": "INGRESS",
        "hierarchical_policy_reviewed": True,
        "least_privilege_targets": True,
        "logging": True,
        "ports": ["443"],
        "priority": 900,
        "protocol": "tcp",
        "public_database_ingress": False,
        "public_ssh_ingress": False,
        "restricted": True,
        "source_ranges": ["10.200.10.0/28"],
        "target_service_accounts": [
            "app-runtime@sample-iac-prod-047.iam.gserviceaccount.com"
        ],
    }
    expected_fw["target_service_accounts"] = [
        f"app-runtime@{project}.iam.gserviceaccount.com"
    ]
    if not same(fw, expected_fw):
        errors.append("unexpected ingress policy")
    if (
        conn.get("nat_region") != m.get("region")
        or conn.get("nat_next_hop") != "default-internet-gateway"
    ):
        errors.append("unexpected public NAT path")
    if (
        conn.get("hybrid_cidr") != policy["hybrid"]
        or conn.get("psa_cidr") != policy["psa"]
    ):
        errors.append("unexpected hybrid or service allocation")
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
