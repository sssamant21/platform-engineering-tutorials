"""Review the fixed Chapter 025 manifests, plan variables and resource actions."""
import json
import re
import sys
from pathlib import Path

TARGETS = {"module.network.terraform_data.contract", "module.database.terraform_data.contract",
           "terraform_data.application", "terraform_data.monitoring", "terraform_data.audit"}
OWNERS = {"dev": "platform-sre", "prod": "dbre-team"}
REGIONS = {"primary": "us-east-1", "dr": "us-west-2"}


def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError("duplicate JSON key")
        obj[k] = v
    return obj


def validate(manifest, plan, policy, initial=False):
    if not all(isinstance(obj, dict) for obj in (manifest, plan, policy)):
        return ["expected JSON objects"]
    if (policy.get("allowed_provider_sources") != ["hashicorp/aws"]
            or policy.get("allowed_regions") != list(REGIONS.values())
            or policy.get("allowed_identity_prefixes") != ["oidc://", "role://"]
            or policy.get("allowed_resource_types") != ["terraform_data"]
            or any(policy.get(k) is not True for k in ("require_prod_ticket", "deny_deletes", "deny_replacements"))):
        return ["unexpected lab policy"]
    env = manifest.get("environment")
    if (set(manifest) != {"schema_version", "environment", "owner", "change_ticket", "providers"}
            or type(manifest["schema_version"]) is not int or manifest["schema_version"] != 1
            or not isinstance(env, str) or env not in OWNERS or manifest["owner"] != OWNERS[env]
            or manifest["change_ticket"] != "CHG-DEMO-" + env.upper()):
        return ["manifest scope mismatch"]
    providers = manifest["providers"]
    if not isinstance(providers, list) or len(providers) != 2:
        return ["expected exactly primary and dr"]
    for alias, region in REGIONS.items():
        identity = f"oidc://platform/{env}" if alias == "primary" else f"role://platform/{env}/dr"
        if dict(source="hashicorp/aws", alias=alias, region=region, identity_ref=identity) not in providers:
            return ["unexpected provider configuration or fields"]
    version = plan.get("format_version")
    if (not isinstance(version, str) or not re.fullmatch(r"1[.][0-9]+", version)
            or plan.get("complete", True) is not True or plan.get("errored", False) is not False
            or type(plan.get("applyable", True)) is not bool or plan.get("resource_drift")
            or plan.get("deferred_changes") or plan.get("action_invocations")):
        return ["unsupported, drifted or incomplete plan"]
    variables = plan.get("variables")
    if not isinstance(variables, dict) or any(not isinstance(x, dict) or "value" not in x
                                              for x in variables.values()):
        return ["missing plan variables"]
    values = {k: v["value"] for k, v in variables.items()}
    controls = ("backup_enabled", "encryption_enabled", "deletion_protection")
    if (set(values) != {"environment", "owner", "change_ticket", "replicas", "subnet_ids", "release", *controls}
            or any(values[k] != manifest[k] for k in ("environment", "owner", "change_ticket"))
            or values["subnet_ids"] != {"primary": f"subnet-lab-{env}-a", "secondary": f"subnet-lab-{env}-b"}
            or type(values["replicas"]) is not int or not 1 <= values["replicas"] <= 12
            or not isinstance(values["release"], str) or not re.fullmatch("v[0-9]+", values["release"])
            or any(type(values[k]) is not bool for k in controls)):
        return ["invalid or mismatched plan inputs"]
    if env == "prod" and (values["replicas"] < 3 or not all(values[k] for k in controls)):
        return ["unsafe production inputs"]
    changes = plan.get("resource_changes")
    if not isinstance(changes, list) or len(changes) != len(TARGETS):
        return ["expected five records"]
    actions = {}
    for item in changes:
        if not isinstance(item, dict):
            return ["invalid resource"]
        addr = item.get("address")
        if (not isinstance(addr, str) or addr not in TARGETS or addr in actions
                or item.get("name") != addr.split(".")[-1] or item.get("type") != "terraform_data"
                or item.get("mode") != "managed" or item.get("provider_name") != "terraform.io/builtin/terraform"
                or item.get("module_address") != (addr.split(".terraform_data")[0] if addr.startswith("module.") else None)
                or any(k in item for k in ("index", "deposed", "previous_address"))):
            return ["unexpected or duplicate record"]
        change = item.get("change")
        if (not isinstance(change, dict) or "importing" in change or "generated_config" in change
                or (change.get("actions") == ["create"] and change.get("before") is not None)):
            return ["invalid change"]
        actions[addr] = change.get("actions")
    if plan.get("applyable") is False and any(a != ["no-op"] for a in actions.values()):
        return ["plan cannot be applied"]
    errors = []
    for addr, action in actions.items():
        if action in (["create", "delete"], ["delete", "create"]):
            errors.append(addr + " replacement denied")
        elif action not in (["create"], ["update"], ["no-op"]) or (initial and action != ["create"]):
            errors.append(addr + " unexpected action")
    return errors


def main(argv):
    if len(argv) not in (4, 5) or (len(argv) == 5 and argv[4] != "--initial"):
        print("Usage: python3 capstone_policy.py <manifest> <plan-or-> <policy> [--initial]")
        return 2
    try:
        def read(path):
            text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
            return json.loads(text, object_pairs_hook=unique)
        manifest, plan, policy = map(read, argv[1:4])
        errors = validate(manifest, plan, policy, initial=len(argv) == 5)
    except (OSError, ValueError, RecursionError):
        print("ERROR reading JSON", file=sys.stderr)
        return 2
    for error in errors:
        print("DENY", error)
    if errors == ["terraform_data.application replacement denied"]:
        actions = {r["address"]: r["change"]["actions"] for r in plan["resource_changes"]}
        if actions["terraform_data.application"] == ["create", "delete"]:
            return 3
    if errors:
        return 1
    print("PASS lab manifest, variables and actions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
