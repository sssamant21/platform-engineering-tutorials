"""Offline self-declared identity evidence gate, not real cloud enforcement."""

import json, hashlib, sys
import iam, rbac
from pathlib import Path

TARGET = {
    "environment": "lab",
    "aws_account": "offline",
    "azure_subscription": "offline",
    "gcp_project": "offline",
    "kube_context": "offline-kind",
    "repository": "sssamant21/platform-engineering-tutorials",
    "oidc_issuer": "https://token.actions.githubusercontent.com",
    "oidc_audience": "sts.amazonaws.com",
    "oidc_subject": "repo:sssamant21/platform-engineering-tutorials:ref:refs/heads/main",
}
CONTROLS = [
    "signed_source",
    "protected_branch",
    "exact_oidc_issuer",
    "exact_oidc_audience",
    "exact_oidc_subject",
    "short_lived_identity",
    "no_static_cloud_keys",
    "aws_iam_least_privilege",
    "aws_passrole_scoped",
    "aws_permission_boundary",
    "aws_scp_enforced",
    "azure_rbac_scoped",
    "azure_federation_scoped",
    "gcp_wif_scoped",
    "gcp_no_service_account_keys",
    "state_encrypted",
    "state_access_scoped",
    "kms_access_scoped",
    "secrets_manager_used",
    "kubernetes_namespace_rbac",
    "kubernetes_no_cluster_admin",
    "kubernetes_admission_enforced",
    "kubernetes_network_policy",
    "kubernetes_no_privileged_pods",
    "gitops_controller_scoped",
    "ansible_become_scoped",
    "dbre_approved",
    "backup_verified",
    "restore_rehearsed",
    "slo_healthy",
    "audit_immutable",
    "break_glass_timeboxed",
]
READER_DIGEST = (
    "sha256:ab135772a520c73ac0bb14d13c9646de9f97abed508a7674e3476d74c64e48fc"
)

ROOT = Path(__file__).parent / "fixtures"
BASELINE = dict(
    schema_version=1,
    target=TARGET,
    required_controls=CONTROLS,
    require_exact_controls=True,
)
FIELDS = set(TARGET) | {
    "schema_version",
    "controls",
    "ticket",
    "artifact_digest",
    "iam_digest",
    "rbac_digest",
    "issued_at",
    "expires_at",
}


def unique(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("duplicate field")
        data[key] = value
    return data


def reject(value):
    raise ValueError("invalid number")


def read(raw):
    return json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=unique,
        parse_float=reject,
        parse_constant=reject,
    )


def validate(e, p, *, root=ROOT, now=1300):
    if not isinstance(e, dict) or not isinstance(p, dict):
        return ["documents invalid"]
    if (
        p != BASELINE
        or type(p["schema_version"]) is not int
        or p["require_exact_controls"] is not True
    ):
        return ["policy baseline mismatch"]
    if (
        set(e) != FIELDS
        or type(e["schema_version"]) is not int
        or e["schema_version"] != 1
    ):
        return ["schema invalid"]
    errors = []
    for k, v in TARGET.items():
        if e[k] != v:
            errors.append("target mismatch " + k)
    if e["ticket"] != "CHG-084-LAB":
        errors.append("wrong ticket")
    start, end = e["issued_at"], e["expires_at"]
    if (
        not all(type(x) is int for x in (start, end, now))
        or not 0 <= start <= now < end
        or end - start > 900
    ):
        errors.append("invalid exercise session")
    for name, key, assess in [
        ("iam-safe", "iam_digest", iam.assess),
        ("rbac-safe", "rbac_digest", rbac.assess),
        ("reader", "artifact_digest", None),
    ]:
        try:
            raw = (root / (name + ".json")).read_bytes()
            digest = "sha256:" + hashlib.sha256(raw).hexdigest()
            if digest != e[key]:
                errors.append(name + " digest mismatch")
            if assess is not None:
                errors.extend(assess(read(raw)))
            elif digest != READER_DIGEST:
                errors.append("unreviewed manifest")
        except (ValueError, OSError, RecursionError):
            errors.append("invalid " + name)
    c = e.get("controls")
    if not isinstance(c, dict):
        c = {}
    if set(c) != set(CONTROLS):
        errors.append("control set mismatch")
    for k in CONTROLS:
        if c.get(k) is not True:
            errors.append("missing control " + k)
    return errors


def main():
    if len(sys.argv) != 3:
        return 2
    try:
        e, p = [read(Path(x).read_bytes()) for x in sys.argv[1:]]
    except (OSError, ValueError, RecursionError) as exc:
        print("INVALID", type(exc).__name__)
        return 2
    errors = validate(e, p)
    for error in errors:
        print("REJECT", error)
    if not errors:
        print("PASS: offline declared identity evidence only")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
