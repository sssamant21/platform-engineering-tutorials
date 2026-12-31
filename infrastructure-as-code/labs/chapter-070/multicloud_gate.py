"""Reviewed lab sources and synthetic attestations. Run native checks separately."""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PLAN = {
    "actionOnUnmanage": "detachAll",
    "denySettingsMode": "denyDelete",
    "maxConcurrency": 1,
    "targets": [
        {
            "stage": "aws-canary",
            "account": "offline-sandbox",
            "region": "us-east-1",
            "stack": "chapter070-canary",
        },
        {
            "stage": "aws-wave",
            "account": "offline-wave",
            "region": "us-east-1",
            "stack": "chapter070-wave",
        },
        {
            "stage": "azure",
            "tenant": "offline-sandbox",
            "subscription": "offline-sandbox",
            "group": "rg-ch070-lab",
            "location": "eastus",
            "storage": "ch070labstorage001",
        },
    ],
}
BASELINE = {
    "allowed_environments": ["lab"],
    "required_labels": ["environment", "managed-by", "owner"],
    "required_controls": {
        "architecture": [
            "ownership_defined",
            "aws_nested_contract_reviewed",
            "azure_module_contract_reviewed",
            "artifact_pinned",
            "target_matrix_signed",
        ],
        "aws": [
            "account_verified",
            "region_verified",
            "stackset_scope_reviewed",
            "change_set_reviewed",
            "execution_role_scoped",
        ],
        "azure": [
            "tenant_verified",
            "subscription_verified",
            "what_if_reviewed",
            "rbac_scoped",
            "deployment_stack_policy_reviewed",
        ],
        "security": [
            "least_privilege",
            "oidc_scoped",
            "no_plaintext_secrets",
            "audit_enabled",
            "supply_chain_verified",
            "change_approved",
        ],
        "operations": [
            "canary_approved",
            "slo_reviewed",
            "rollback_documented",
            "drift_reviewed",
            "incident_commander_defined",
        ],
        "dbre": [
            "backup_verified",
            "restore_rehearsed",
            "dbre_approved",
            "quorum_reviewed",
            "rpo_rto_reviewed",
        ],
    },
    "forbidden_controls": {"aws": ["destructive_action"], "azure": ["delete_all"]},
    "require_ticket": True,
    "deny_prod_targets": True,
    "require_aws_review": True,
    "require_azure_review": True,
    "require_backup": True,
    "require_dbre_approval": True,
    "require_slo_gate": True,
}
CONTROLS = {
    section: names + BASELINE["forbidden_controls"].get(section, [])
    for section, names in BASELINE["required_controls"].items()
}


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate field")
    return result


def invalid(value):
    raise ValueError("nonstandard constant")


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)


SOURCES = {
    "aws/parent-template.json": "259b209b0c4e62858d6a155247f5217d67dda9e27a9a516aebc3cf5fea92d1ff",
    "aws/child-template.json": "76ceec92cf3190b517de8114b16ff16e56cbc76d31a8164a96dc16045873de8d",
    "azure/main.bicep": "ce29acf6a99a6871b4f5bf2959e5b64078f6c1de076ccc7fc02a6e8d1cd74394",
    "azure/modules/private-storage.bicep": "3b8853ab03b6404088846f6b86d10d5f24fa951dffb9f18b13d658fbb88531b5",
    "azure/parameters/lab.bicepparam": "2b9a392d21c7a5f703e665af6df1826857d96c1111ee53aa5a72cfaa22907358",
}


def validate(manifest, policy, root=ROOT):
    for name, digest in SOURCES.items():
        path = root / name
        try:
            if (
                path.resolve() != path.absolute()
                or not path.is_file()
                or hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                != digest
            ):
                return ["unreviewed source " + name]
        except (OSError, RuntimeError):
            return ["invalid path " + name]
    if not isinstance(manifest, dict) or not isinstance(policy, dict):
        return ["documents must be objects"]
    if json.dumps(policy, sort_keys=True) != json.dumps(BASELINE, sort_keys=True):
        return ["policy differs from reviewed lab scope"]
    expected = dict(
        aws_account="offline-sandbox",
        aws_region="us-east-1",
        azure_tenant="offline-sandbox",
        azure_subscription="offline-sandbox",
        azure_resource_group="rg-ch070-lab",
        plan=PLAN,
        environment="lab",
        owner="platform-sre-dbre",
        change_ticket="LAB-MC-070",
        labels={
            "environment": "lab",
            "managed-by": "native-iac",
            "owner": "platform-sre-dbre",
        },
    )
    issues = []
    if set(manifest) != set(expected) | set(CONTROLS):
        issues.append("missing or unexpected fields")
    for key, want in expected.items():
        if json.dumps(manifest.get(key), sort_keys=True) != json.dumps(
            want, sort_keys=True
        ):
            issues.append("invalid " + key)
    for section, fields in CONTROLS.items():
        evidence = manifest.get(section)
        if not isinstance(evidence, dict) or set(evidence) != set(fields):
            issues.append("invalid " + section + " fields")
            continue
        for name in fields:
            if evidence[name] is not (
                name not in BASELINE["forbidden_controls"].get(section, [])
            ):
                issues.append("invalid " + section + "." + name)
    return issues


def main(args):
    if len(args) != 2:
        return 2
    try:
        issues = validate(*(parse(Path(p).read_text(encoding="utf-8")) for p in args))
    except (OSError, ValueError, RecursionError):
        print("Invalid input", file=sys.stderr)
        return 2
    if issues:
        print("DENY", ", ".join(issues))
        return 1
    print("PASS synthetic declarations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
