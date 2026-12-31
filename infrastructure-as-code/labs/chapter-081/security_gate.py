"""Offline self-declared security controls; no IAM, KMS or signature verification."""

import hashlib, json, sys
from pathlib import Path

TARGET = {
    "environment": "lab",
    "cloud_account": "offline-sandbox",
    "repository": "sssamant21/platform-engineering-tutorials",
    "branch": "main",
    "oidc_issuer": "https://token.actions.githubusercontent.com",
    "oidc_audience": "sts.amazonaws.com",
    "oidc_subject": "repo:sssamant21/platform-engineering-tutorials:ref:refs/heads/main",
    "state_backend": "offline-fixture",
}
CONTROLS = [
    "signed_source",
    "protected_branch",
    "codeowners_reviewed",
    "oidc_exact_issuer",
    "oidc_exact_audience",
    "oidc_exact_subject",
    "short_lived_credentials",
    "least_privilege",
    "no_static_cloud_keys",
    "runner_isolated",
    "toolchain_pinned",
    "provider_lockfile",
    "sbom_reviewed",
    "artifact_provenance",
    "state_encrypted",
    "state_versioned",
    "state_access_scoped",
    "state_audit_enabled",
    "kms_key_recoverable",
    "secrets_manager_used",
    "no_plaintext_secrets",
    "secret_rotation_tested",
    "kubernetes_rbac_scoped",
    "gitops_controller_scoped",
    "policy_enforced",
    "security_approved",
    "sre_approved",
    "dbre_approved",
    "backup_isolated",
    "restore_rehearsed",
    "audit_immutable",
]
EXPECTED = {
    "source_commit": "0123456789abcdef0123456789abcdef01234567",
    "change_ticket": "CHG-081-LAB",
    "operation": "preview",
    "environment": "lab",
}
ARTIFACT = Path(__file__).parent / "fixtures/release.json"
BASELINE = dict(
    schema_version=1,
    target=TARGET,
    required_controls=CONTROLS,
    require_exact_controls=True,
)
FIELDS = set(TARGET) | {
    "schema_version",
    "change_ticket",
    "source_commit",
    "artifact_digest",
    "controls",
    "issued_at",
    "expires_at",
}


def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError("duplicate key")
        obj[k] = v
    return obj


def reject_number(value):
    raise ValueError("non-integer number")


def read(raw):
    return json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=unique,
        parse_constant=reject_number,
        parse_float=reject_number,
    )


def validate(e, p, *, now=1300, artifact=ARTIFACT):
    """The clock is a fixed exercise time in seconds, independent of the input."""
    if not isinstance(e, dict) or not isinstance(p, dict):
        return ["documents must be objects"]
    if (
        type(p.get("schema_version")) is not int
        or p.get("require_exact_controls") is not True
        or p != BASELINE
    ):
        return ["policy baseline invalid"]
    errors = []
    if (
        set(e) != FIELDS
        or type(e.get("schema_version")) is not int
        or e.get("schema_version") != 1
    ):
        errors.append("schema mismatch")
    for key, value in TARGET.items():
        if e.get(key) != value:
            errors.append("target mismatch: " + key)
    start, end = e.get("issued_at"), e.get("expires_at")
    if (
        not all(type(t) is int for t in (now, start, end))
        or not 0 <= start <= now < end
        or end - start > 900
    ):
        errors.append("invalid session window")
    c = e.get("controls")
    if not isinstance(c, dict) or set(c) != set(CONTROLS):
        errors.append("control set mismatch")
    else:
        errors.extend("unverified " + k for k in CONTROLS if c[k] is not True)
    try:
        raw = artifact.read_bytes()
        release = read(raw)
    except (OSError, ValueError, RecursionError):
        return errors + ["unreadable release"]
    if release != EXPECTED or any(
        e.get(k) != EXPECTED[k] for k in ("source_commit", "change_ticket")
    ):
        errors.append("release binding mismatch")
    if e.get("artifact_digest") != "sha256:" + hashlib.sha256(raw).hexdigest():
        errors.append("artifact digest mismatch")
    return errors


def main():
    if len(sys.argv) != 3:
        return 2
    try:
        e, p = [read(Path(x).read_bytes()) for x in sys.argv[1:]]
    except (OSError, ValueError, RecursionError):
        print("INVALID input")
        return 2
    errors = validate(e, p)
    for err in errors:
        print("REJECT", err)
    if not errors:
        print("PASS offline evidence only")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
