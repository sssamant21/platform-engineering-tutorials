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
            "project_reviewed",
            "stack_identity_verified",
            "backend_reviewed",
            "resource_graph_reviewed",
            "provider_pinned",
        ],
        "state": [
            "state_encrypted",
            "state_backup_verified",
            "concurrency_controlled",
            "refresh_reviewed",
        ],
        "security": [
            "least_privilege",
            "no_plaintext_secrets",
            "secret_provider_reviewed",
            "supply_chain_verified",
            "audit_enabled",
        ],
        "change": [
            "preview_reviewed",
            "replacement_reviewed",
            "canary_approved",
            "change_approved",
            "rollback_documented",
        ],
        "dbre": [
            "backup_verified",
            "restore_rehearsed",
            "dbre_approved",
            "quorum_reviewed",
            "slo_reviewed",
            "rpo_rto_reviewed",
        ],
    },
    "forbidden_controls": {"state": ["destructive_action"]},
    "require_ticket": True,
    "deny_prod_targets": True,
    "require_stack_identity": True,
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
    "Pulumi.yaml": "c64b589d46fc5c98f287170cade89f1b1e6d35e41198823cf890814c4657fff6",
    "Pulumi.dev.yaml": "6c7608a3c0db8c26da183bb62499cd5e975018be42e0d4cdb0bdfd1e36582881",
    "__main__.py": "71bf25c26ec375d4e796f5bf4c271d3f37b1c5890553bda72c0db7446d0a7e59",
    "marker.py": "838676b6e8b5f1601fc0575acb0857e38eef7455298b3dd96c9d7ce97ebbcb54",
    "requirements.txt": "2ca6471a0d0a94f8768b19471547e38792aa54384eed879e0ea4108f132fa5a4",
    "verify_local.py": "d8155dca8ca93a4759e91b724544845673adbf80f817a5cb49a0be4f050e96b9",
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
        "backend": "local-file-simulation",
        "project": "iac-ch071-pulumi",
        "stack": "dev",
        "account": "offline-local",
        "owner": "platform-sre-dbre",
        "change_ticket": "LAB-PULUMI-071",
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
