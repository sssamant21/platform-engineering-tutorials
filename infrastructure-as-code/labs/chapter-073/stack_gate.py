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
            "backend_identity_verified",
            "owner_verified",
            "provider_target_verified",
        ],
        "secrets": [
            "encryption_enabled",
            "secret_provider_reviewed",
            "plaintext_secrets_denied",
            "key_recovery_reviewed",
            "log_redaction_reviewed",
        ],
        "state": [
            "checkpoint_backup_verified",
            "backend_access_scoped",
            "concurrency_controlled",
            "restore_rehearsed",
            "state_import_approved",
        ],
        "operations": [
            "preview_reviewed",
            "refresh_reviewed",
            "drift_reviewed",
            "canary_approved",
            "slo_reviewed",
        ],
        "dbre": [
            "backup_verified",
            "pitr_verified",
            "dbre_approved",
            "quorum_reviewed",
            "rpo_rto_reviewed",
        ],
    },
    "forbidden_controls": {"state": ["destructive_import"]},
    "require_ticket": True,
    "deny_prod_targets": True,
    "require_stack_identity": True,
    "require_secret_encryption": True,
    "require_checkpoint_backup": True,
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
    "Pulumi.yaml": "bb819ec37319a31093985de3b9081e9b32e894ab898e6ddac142aa7964caf08c",
    "__main__.py": "0963bc6dec2b3363e6718cc928158aa616499f43b9fc0d5b12a7d27fe3afc1bb",
    "Pulumi.dev.yaml": "1cc39bd97305cb8dfebbef901e6cee28dc6d8f0a64f5b0de03205a30f14c617b",
    "requirements.txt": "1f58d4b7dc26f3ce5d7f4c1115122ec5578503669b03612cc236d3492e906834",
    "verify_local.py": "2df236dd317231706491367e28e91a321fa61fa631fcd74eccb07db2edd55767",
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
        "project": "iac-ch073-pulumi",
        "backend": "local-file-simulation",
        "provider_target": "offline-local",
        "owner": "platform-sre-dbre",
        "change_ticket": "LAB-PULUMI-073",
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
