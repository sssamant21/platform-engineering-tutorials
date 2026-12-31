"""Reviewed lab sources and synthetic attestations. Run native checks separately."""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASELINE = {
    "allowed_environments": ["lab"],
    "required_labels": ["environment", "managed-by", "owner"],
    "required_controls": {
        "architecture": [
            "custom_resource_reviewed",
            "component_contract_reviewed",
            "provider_isolation_reviewed",
            "dependency_graph_reviewed",
            "urn_aliases_reviewed",
        ],
        "resources": [
            "stateful_protected",
            "parents_explicit",
            "providers_pinned",
            "secret_outputs_denied",
            "replacement_approved",
        ],
        "security": [
            "least_privilege",
            "no_plaintext_secrets",
            "supply_chain_verified",
            "audit_enabled",
            "workload_identity_reviewed",
        ],
        "operations": [
            "preview_reviewed",
            "canary_approved",
            "rollback_documented",
            "state_backup_verified",
            "slo_reviewed",
        ],
        "dbre": [
            "backup_verified",
            "restore_rehearsed",
            "dbre_approved",
            "quorum_reviewed",
            "rpo_rto_reviewed",
        ],
    },
    "forbidden_controls": {"resources": ["destructive_action"]},
    "require_ticket": True,
    "deny_prod_targets": True,
    "require_provider_review": True,
    "require_preview": True,
    "require_backup": True,
    "require_dbre_approval": True,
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
    "Pulumi.yaml": "5ccce3f09d2675ce57a8cd6f2d0ab5c10c5ab32acbc1e9c3cee1fe1a300902b4",
    "__main__.py": "e2555338ba643c2294d8140e8f2c50fa8380fa1eac15a17204c1f4f2b43bbf13",
    "components.py": "482fb76fedf9d85c9e7b0d5bd969e417a8e3e9e324ea4b4512d6243fa7b84977",
    "requirements.txt": "2ca6471a0d0a94f8768b19471547e38792aa54384eed879e0ea4108f132fa5a4",
    "verify_local.py": "7f3fecdfd4d777865e00641e0416bd62f23b4feda305ea75333fed6f1fcc3c44",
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
    expected = {
        "environment": "lab",
        "stack": "dev",
        "project": "iac-ch072-pulumi",
        "provider_target": "local-command",
        "region": "local",
        "owner": "platform-sre-dbre",
        "change_ticket": "LAB-PULUMI-072",
        "labels": {
            "environment": "lab",
            "managed-by": "pulumi",
            "owner": "platform-sre-dbre",
        },
    }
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
