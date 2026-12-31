"""Contract checks only. No Azure requests or token validation."""

import sys, json, ipaddress
from pathlib import Path

# Pinned teaching inputs. Changes require joint review with the fixtures.
EXPECTED = {
    "allowed_environments": ["dev", "staging", "prod"],
    "allowed_locations": ["eastus", "eastus2", "centralus", "westus2"],
    "allowed_resource_types": ["terraform_data"],
    "deny_destructive_actions": True,
    "deny_public_database": True,
    "deny_public_management": True,
    "firewall": "10.10.0.4",
    "hub": "10.10.0.0/16",
    "minimum_usable": {"aks": 651, "app": 100, "database": 27, "private_endpoints": 27},
    "require_database_delegation": True,
    "require_network_audit": True,
    "require_nonoverlap": True,
    "require_nsg_review": True,
    "require_private_cidrs": True,
    "require_private_dns": True,
    "require_private_endpoint": True,
    "require_state_isolation": True,
    "require_ticket": True,
    "require_udr_review": True,
    "required_subnets": ["aks", "app", "private_endpoints", "database"],
    "required_tags": ["Environment", "ManagedBy", "Owner"],
    "subscriptions": {
        "dev": "22222222-2222-4222-8222-222222222222",
        "prod": "33333333-3333-4333-8333-333333333333",
        "staging": "44444444-4444-4444-8444-444444444444",
    },
}
DEV = {
    "aks_subnet_cidr": "10.42.0.0/22",
    "app_subnet_cidr": "10.42.4.0/24",
    "change_ticket": "CHG-AZNET-DEV",
    "database_subnet_cidr": "10.42.6.0/24",
    "database_subnet_delegated": True,
    "endpoint_subnet_cidr": "10.42.5.0/24",
    "environment": "dev",
    "flow_logs_enabled": True,
    "location": "eastus2",
    "nsg_reviewed": True,
    "owner": "network-sre",
    "private_dns_linked": True,
    "private_endpoint_enabled": True,
    "public_database_access_disabled": True,
    "subscription_id": "22222222-2222-4222-8222-222222222222",
    "udr_reviewed": True,
    "vnet_cidr": "10.42.0.0/16",
}
NAMES = [
    "terraform_data.observability_contract",
    "terraform_data.security_contract",
    "terraform_data.private_connectivity_contract",
    "terraform_data.vnet_contract",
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
DEPENDENCY = {'terraform_data.observability_contract': 'connectivity_id',
 'terraform_data.private_connectivity_contract': 'security_id',
 'terraform_data.security_contract': 'vnet_id',
 'terraform_data.vnet_contract': None}

# Reviewed values for this fixed exercise. Compare the planned records, too.
KNOWN_INPUTS = {'terraform_data.observability_contract': {'change_ticket': 'CHG-AZNET-DEV',
                                           'flow_logs_enabled': True},
 'terraform_data.private_connectivity_contract': {'database_subnet_delegated': True,
                                                  'private_dns_linked': True,
                                                  'private_endpoint_enabled': True,
                                                  'public_database_access_disabled': True},
 'terraform_data.security_contract': {'nsg_reviewed': True, 'udr_reviewed': True},
 'terraform_data.vnet_contract': {'location': 'eastus2',
                                  'subnet_cidrs': ['10.42.0.0/22',
                                                   '10.42.4.0/24',
                                                   '10.42.5.0/24',
                                                   '10.42.6.0/24'],
                                  'subscription_id': '22222222-2222-4222-8222-222222222222',
                                  'tags': {'Environment': 'dev',
                                           'ManagedBy': 'terraform',
                                           'Owner': 'network-sre'},
                                  'vnet_cidr': '10.42.0.0/16'}}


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
        action = "create" if dev else ("update" if "security" in address else "no-op")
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
    if m.get("subscription_id") != sub:
        errors.append("unexpected subscription")
    if m.get("location") not in policy["allowed_locations"]:
        errors.append("unapproved Azure location")
    for key in ("owner", "change_ticket"):
        if not isinstance(m.get(key), str) or not m[key].strip():
            errors.append("missing " + key)
    if m.get("state_namespace") != "iac-" + str(env) + "-" + str(sub) + "-network":
        errors.append("state isolation mismatch")

    subnets = m.get("subnets")
    if not isinstance(subnets, dict) or set(subnets) != set(policy["required_subnets"]):
        return errors + ["unexpected or missing subnets"]
    try:
        pools = [
            ipaddress.IPv4Network(x)
            for x in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
        ]
        vnet = ipaddress.IPv4Network(m.get("vnet_cidr"))
        if (
            str(vnet) != m.get("vnet_cidr")
            or not any(vnet.subnet_of(p) for p in pools)
            or vnet.overlaps(ipaddress.IPv4Network(policy["hub"]))
        ):
            errors.append("invalid spoke or hub conflict")
        parsed = {}
        for key, value in subnets.items():
            net = ipaddress.IPv4Network(value)
            if (
                str(net) != value
                or not net.subnet_of(vnet)
                or net.num_addresses - 5 < policy["minimum_usable"][key]
            ):
                errors.append("invalid allocation " + key)
            if any(net.overlaps(other) for other in parsed.values()):
                errors.append("subnet overlap")
            parsed[key] = net
    except (TypeError, ValueError):
        return errors + ["invalid IPv4 CIDR"]
    security = m.get("security")
    if not isinstance(security, dict):
        security = {}
    for key in (
        "nsg_reviewed",
        "udr_reviewed",
        "forced_tunnel_next_hop_reviewed",
        "nat_reviewed",
    ):
        if security.get(key) is not True:
            errors.append("missing network security control " + key)
    for key in ("management_ports_public", "allow_any_any_inbound"):
        if security.get(key) is not False:
            errors.append("forbidden public access " + key)
    conn = m.get("private_connectivity")
    if not isinstance(conn, dict):
        conn = {}
    for key in (
        "private_endpoint_enabled",
        "private_dns_zone_linked",
        "private_dns_resolution_tested",
        "database_subnet_delegated",
        "public_database_access_disabled",
        "private_endpoint_approved",
    ):
        if conn.get(key) is not True:
            errors.append("missing private connectivity " + key)
    audit = m.get("audit")
    if not isinstance(audit, dict):
        audit = {}
    for key in (
        "flow_logs_enabled",
        "network_watcher_enabled",
        "security_reviewed",
        "dbre_connectivity_tested",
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

    expected_route = {
        "prefix": "0.0.0.0/0",
        "type": "VirtualAppliance",
        "ip": policy["firewall"],
    }
    if not same(security.get("app_default_route"), expected_route):
        errors.append("unexpected app route")
    rules = [
        {
            "priority": 100,
            "source": subnets["aks"],
            "protocol": "Tcp",
            "port": 443,
            "action": "Allow",
        },
        {
            "priority": 4096,
            "source": "*",
            "protocol": "*",
            "port": "*",
            "action": "Deny",
        },
    ]
    if not same(security.get("app_inbound"), rules):
        errors.append("unexpected app ingress")
    if (
        conn.get("delegation") != "Microsoft.DBforPostgreSQL/flexibleServers"
        or conn.get("blob_zone") != "privatelink.blob.core.windows.net"
    ):
        errors.append("invalid delegation or Blob zone")
    try:
        ip = ipaddress.IPv4Address(conn.get("blob_endpoint_ip"))
        net = parsed["private_endpoints"]
        if (
            str(ip) != conn.get("blob_endpoint_ip")
            or ip not in net
            or int(ip) - int(net.network_address) < 4
            or ip == net.broadcast_address
        ):
            errors.append("unusable endpoint address")
    except (TypeError, ValueError):
        errors.append("invalid endpoint address")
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
