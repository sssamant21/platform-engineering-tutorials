"""Exact Chapter 066 lab contract. No AWS calls or production approval."""

import json
import sys
from pathlib import Path

REVIEWED = {
    "AWSTemplateFormatVersion": "2010-09-09",
    "Description": "Offline Chapter 066 review only. Deployment would create an "
    "SSM parameter.",
    "Parameters": {
        "Environment": {
            "Type": "String",
            "Default": "lab",
            "AllowedValues": ["lab", "dev"],
        }
    },
    "Mappings": {
        "Profiles": {"lab": {"Tier": "sandbox"}, "dev": {"Tier": "integration"}}
    },
    "Conditions": {"IsDev": {"Fn::Equals": [{"Ref": "Environment"}, "dev"]}},
    "Resources": {
        "DemoParameter": {
            "Type": "AWS::SSM::Parameter",
            "DeletionPolicy": "Delete",
            "UpdateReplacePolicy": "Delete",
            "Properties": {
                "Type": "String",
                "Value": {
                    "Fn::FindInMap": ["Profiles", {"Ref": "Environment"}, "Tier"]
                },
                "Description": {
                    "Fn::Sub": "Chapter "
                    "066 "
                    "public "
                    "profile "
                    "for "
                    "${Environment}"
                },
            },
        }
    },
    "Outputs": {
        "ParameterName": {"Value": {"Ref": "DemoParameter"}},
        "DevelopmentTier": {"Condition": "IsDev", "Value": "integration"},
    },
}
BASELINE = {
    "allowed_environments": ["lab"],
    "required_labels": ["environment", "managed-by", "owner"],
    "required_controls": {
        "template": [
            "version_present",
            "resources_present",
            "parameters_reviewed",
            "outputs_no_secrets",
            "conditions_reviewed",
            "retention_reviewed",
        ],
        "change_set": [
            "account_verified",
            "region_verified",
            "replacement_reviewed",
            "iam_changes_reviewed",
            "change_set_fresh",
        ],
        "security": [
            "least_privilege",
            "execution_role_scoped",
            "no_plaintext_secrets",
            "cloudtrail_enabled",
            "termination_protection_reviewed",
        ],
        "operations": [
            "dbre_approved",
            "backup_verified",
            "rollback_documented",
            "drift_reviewed",
            "slo_reviewed",
            "change_approved",
        ],
    },
    "forbidden_controls": {"change_set": ["destructive_action"]},
    "require_ticket": True,
    "deny_prod_targets": True,
    "require_iam_review": True,
    "require_dbre_backup": True,
    "require_rollback": True,
    "deny_destructive_actions": True,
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


def validate(template, manifest, policy):
    if not isinstance(template, dict):
        return ["expected a template object"]
    if set(template) != set(REVIEWED):
        return ["unexpected template sections"]
    for section, want in REVIEWED.items():
        if json.dumps(template[section], sort_keys=True) != json.dumps(
            want, sort_keys=True
        ):
            return ["unreviewed template section " + section]
    if not isinstance(manifest, dict) or not isinstance(policy, dict):
        return ["documents must be objects"]
    if json.dumps(policy, sort_keys=True) != json.dumps(BASELINE, sort_keys=True):
        return ["policy differs from reviewed lab scope"]
    expected = dict(
        account="offline",
        region="us-east-1",
        stack="chapter066-offline",
        environment="lab",
        owner="platform-sre-dbre",
        change_ticket="LAB-CFN-066",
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
        if manifest.get(key) != want:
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
    if len(args) != 3:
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
