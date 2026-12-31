"""Exact lab contract and synthetic governance checks."""

import json
import sys
from pathlib import Path

PARENT = {
    "AWSTemplateFormatVersion": "2010-09-09",
    "Description": "Chapter 067 offline parent nested-stack contract; DO NOT " "DEPLOY",
    "Parameters": {
        "Environment": {
            "Type": "String",
            "Default": "lab",
            "AllowedValues": ["lab", "dev"],
        }
    },
    "Resources": {
        "NestedDemo": {
            "Type": "AWS::CloudFormation::Stack",
            "Properties": {
                "TemplateURL": "https://example.invalid/chapter067/child-template.json",
                "Parameters": {"Environment": {"Ref": "Environment"}},
            },
        }
    },
    "Outputs": {
        "ChildEnvironment": {
            "Value": {"Fn::GetAtt": ["NestedDemo", "Outputs.Environment"]}
        },
        "ChildProfileName": {
            "Value": {"Fn::GetAtt": ["NestedDemo", "Outputs.ProfileName"]}
        },
    },
}
CHILD = {
    "AWSTemplateFormatVersion": "2010-09-09",
    "Description": "Chapter 067 offline child or standalone flat template. Do not "
    "deploy.",
    "Parameters": {
        "Environment": {
            "Type": "String",
            "Default": "lab",
            "AllowedValues": ["lab", "dev"],
        }
    },
    "Resources": {
        "DemoProfile": {
            "Type": "AWS::SSM::Parameter",
            "DeletionPolicy": "Delete",
            "UpdateReplacePolicy": "Delete",
            "Properties": {
                "Type": "String",
                "Value": {"Ref": "Environment"},
                "Description": {
                    "Fn::Sub": "Public "
                    "Chapter "
                    "067 "
                    "profile "
                    "for "
                    "${Environment}"
                },
            },
        }
    },
    "Outputs": {
        "Environment": {"Value": {"Ref": "Environment"}},
        "ProfileName": {"Value": {"Ref": "DemoProfile"}},
    },
}
MATRIX = {
    "permission_model": "SERVICE_MANAGED",
    "template": "child-template.json",
    "accounts": ["111122223333", "444455556666"],
    "regions": ["us-east-1", "us-west-2"],
    "preferences": {
        "RegionConcurrencyType": "SEQUENTIAL",
        "RegionOrder": ["us-east-1", "us-west-2"],
        "ConcurrencyMode": "STRICT_FAILURE_TOLERANCE",
        "FailureToleranceCount": 0,
        "MaxConcurrentCount": 1,
    },
    "ou_id": "ou-abcd-12345678",
}
BASELINE = {
    "allowed_environments": ["lab"],
    "required_labels": ["environment", "managed-by", "owner"],
    "required_controls": {
        "template": [
            "parent_contract_validated",
            "child_contract_validated",
            "immutable_artifacts",
            "parameter_contracts_reviewed",
            "exports_reviewed",
            "no_embedded_secrets",
        ],
        "stackset": [
            "account_allowlisted",
            "region_allowlisted",
            "ou_scope_reviewed",
            "permission_model_reviewed",
            "concurrency_bounded",
            "failure_tolerance_zero",
            "target_matrix_signed",
        ],
        "security": [
            "least_privilege",
            "execution_role_scoped",
            "no_plaintext_secrets",
            "cloudtrail_enabled",
            "provenance_verified",
            "change_approved",
        ],
        "operations": [
            "dbre_approved",
            "backup_verified",
            "rollback_documented",
            "drift_reviewed",
            "slo_reviewed",
            "restore_tested",
        ],
    },
    "forbidden_controls": {"stackset": ["destructive_operation"]},
    "require_ticket": True,
    "deny_prod_targets": True,
    "require_account_region_allowlist": True,
    "require_iam_review": True,
    "require_dbre_backup": True,
    "require_rollback": True,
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


def validate(parent, child, manifest, policy):
    for label, actual, expected in (
        ("parent", parent, PARENT),
        ("child", child, CHILD),
    ):
        if not isinstance(actual, dict) or set(actual) != set(expected):
            return ["unexpected sections in " + label]
        for key, want in expected.items():
            if json.dumps(actual[key], sort_keys=True) != json.dumps(
                want, sort_keys=True
            ):
                return ["unreviewed " + label + " section " + key]
    if not isinstance(manifest, dict) or not isinstance(policy, dict):
        return ["documents must be objects"]
    if json.dumps(policy, sort_keys=True) != json.dumps(BASELINE, sort_keys=True):
        return ["policy differs from reviewed lab scope"]
    expected = dict(
        account="offline-sandbox",
        ou="sandbox",
        deployment=MATRIX,
        region="us-east-1",
        stackset_name="chapter067-offline",
        environment="lab",
        owner="platform-sre-dbre",
        change_ticket="LAB-CFN-067",
        labels={
            "environment": "lab",
            "managed-by": "cloudformation",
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
    if len(args) != 4:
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
