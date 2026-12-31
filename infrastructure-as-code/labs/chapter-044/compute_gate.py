"""Contract checks only. No Azure requests or token validation."""

import sys, json, re
from pathlib import Path

# Pinned teaching inputs. Changes require joint review with the fixtures.
EXPECTED = {
    "allowed_environments": ["dev", "staging", "prod"],
    "allowed_locations": ["eastus", "eastus2", "centralus", "westus2"],
    "allowed_resource_types": ["terraform_data"],
    "allowed_vm_skus": ["Standard_D4s_v5", "Standard_D8s_v5", "Standard_D4ds_v5"],
    "db_budget": 300,
    "deny_destructive_actions": True,
    "exercise_minor": "1.35",
    "require_acr_private": True,
    "require_autoscaling": True,
    "require_image_digest": True,
    "require_monitoring": True,
    "require_oidc": True,
    "require_pdb": True,
    "require_private_cluster": True,
    "require_private_database": True,
    "require_state_isolation": True,
    "require_ticket": True,
    "require_workload_identity": True,
    "require_zone_spread": True,
    "required_tags": ["Environment", "ManagedBy", "Owner"],
    "subscriptions": {
        "dev": "22222222-2222-4222-8222-222222222222",
        "prod": "33333333-3333-4333-8333-333333333333",
        "staging": "44444444-4444-4444-8444-444444444444",
    },
}
DEV = {
    "acr_private": True,
    "aks_private_cluster": True,
    "autoscaling_enabled": True,
    "availability_zones": ["1", "2"],
    "change_ticket": "CHG-AZAKS-DEV",
    "diagnostics_enabled": True,
    "environment": "dev",
    "image_digest_pinned": True,
    "location": "eastus2",
    "node_count": 2,
    "node_vm_size": "Standard_D4s_v5",
    "oidc_issuer_enabled": True,
    "owner": "platform-sre",
    "pdb_enabled": True,
    "private_database_access": True,
    "subscription_id": "22222222-2222-4222-8222-222222222222",
    "upgrade_reviewed": True,
    "workload_identity_enabled": True,
}
NAMES = [
    "terraform_data.aks_contract",
    "terraform_data.application_contract",
    "terraform_data.compute_contract",
    "terraform_data.operations_contract",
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
DEPENDENCY = {'terraform_data.aks_contract': 'compute_id',
 'terraform_data.application_contract': 'aks_id',
 'terraform_data.compute_contract': None,
 'terraform_data.operations_contract': 'application_id'}

# Reviewed values for this fixed exercise. Compare the planned records, too.
KNOWN_INPUTS = {'terraform_data.aks_contract': {'acr_private': True,
                                 'aks_private_cluster': True,
                                 'oidc_issuer_enabled': True,
                                 'workload_identity_enabled': True},
 'terraform_data.application_contract': {'autoscaling_enabled': True,
                                         'image_digest_pinned': True,
                                         'pdb_enabled': True,
                                         'private_database_access': True},
 'terraform_data.compute_contract': {'availability_zones': ['1', '2'],
                                     'location': 'eastus2',
                                     'node_count': 2,
                                     'node_vm_size': 'Standard_D4s_v5',
                                     'subscription_id': '22222222-2222-4222-8222-222222222222',
                                     'tags': {'Environment': 'dev',
                                              'ManagedBy': 'terraform',
                                              'Owner': 'platform-sre'}},
 'terraform_data.operations_contract': {'change_ticket': 'CHG-AZAKS-DEV',
                                        'diagnostics_enabled': True,
                                        'upgrade_reviewed': True}}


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
        action = (
            "create" if dev else ("update" if "application" in address else "no-op")
        )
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
        errors.append("wrong subscription")
    if m.get("location") not in policy["allowed_locations"]:
        errors.append("unapproved location")
    for key in ("owner", "change_ticket"):
        if not isinstance(m.get(key), str) or not m[key].strip():
            errors.append("missing " + key)
    if m.get("state_namespace") != "iac-" + str(env) + "-" + str(sub) + "-compute":
        errors.append("state isolation mismatch")
    compute = m.get("compute")
    if not isinstance(compute, dict):
        compute = {}
    if compute.get("vm_sku") not in policy["allowed_vm_skus"]:
        errors.append("unapproved VM SKU")
    n = compute.get("node_count")
    if type(n) is not int or n < (3 if env == "prod" else 2) or n > 20:
        errors.append("node count outside approved bounds")
    zones = compute.get("availability_zones")
    if (
        not isinstance(zones, list)
        or len(zones) < 2
        or any(z not in ("1", "2", "3") for z in zones)
        or len(set(zones)) != len(zones)
    ):
        errors.append("insufficient zone spread")
    for key in ("vmss_health_probes", "upgrade_reviewed"):
        if compute.get(key) is not True:
            errors.append("missing compute control " + key)
    aks = m.get("aks")
    if not isinstance(aks, dict):
        aks = {}
    for key in (
        "private_cluster",
        "oidc_issuer_enabled",
        "workload_identity_enabled",
        "kubernetes_version_reviewed",
        "system_pool_dedicated",
        "autoscaler_enabled",
        "network_model_reviewed",
    ):
        if aks.get(key) is not True:
            errors.append("missing AKS control " + key)
    app = m.get("application")
    if not isinstance(app, dict):
        app = {}
    for key in (
        "image_digest_pinned",
        "acr_private",
        "acr_identity_reviewed",
        "pdb_enabled",
        "private_database_access",
        "ingress_tls_enabled",
    ):
        if app.get(key) is not True:
            errors.append("missing application control " + key)
    replicas = app.get("replicas")
    if type(replicas) is not int or replicas < 3:
        errors.append("insufficient replicas")
    audit = m.get("audit")
    if not isinstance(audit, dict):
        audit = {}
    for key in (
        "diagnostics_enabled",
        "alerting_enabled",
        "slo_reviewed",
        "dbre_connection_tested",
        "rollback_drill_passed",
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

    if type(n) is int and isinstance(zones, list) and n < len(zones):
        errors.append("more zones than nodes")
    version = aks.get("kubernetes_version")
    if not isinstance(version, str) or not re.fullmatch(
        re.escape(policy["exercise_minor"]) + r"[.](0|[1-9][0-9]*)", version
    ):
        errors.append("wrong exercise version")
    image = app.get("image")
    if not isinstance(image, str) or not re.fullmatch(
        r"example[.]azurecr[.]io/orders@sha256:[0-9a-f]{64}", image
    ):
        errors.append("require approved repository and digest format")
    lo, hi, surge = [
        aks.get(k) for k in ("user_pool_min", "user_pool_max", "node_surge")
    ]
    if not all(type(x) is int for x in (lo, hi, surge)) or not (
        3 <= lo <= hi <= 20 and 1 <= surge <= hi
    ):
        errors.append("invalid user pool or node surge")
    low, high, pdb, extra, draining, pool = [
        app.get(k)
        for k in (
            "hpa_min",
            "hpa_max",
            "pdb_min_available",
            "rollout_surge",
            "terminating_pods",
            "pool_per_pod",
        )
    ]
    if not all(
        type(x) is int for x in (low, high, pdb, extra, draining, pool, replicas)
    ):
        errors.append("integer scaling inputs required")
    elif not (
        3 <= low <= replicas <= high
        and 2 <= pdb < low
        and extra >= 1
        and draining >= 0
        and pool >= 1
    ):
        errors.append("invalid scaling or disruption limits")
    elif (high + extra + draining) * pool > policy["db_budget"]:
        errors.append("peak database sessions exceed budget")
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
