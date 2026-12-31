"""Offline self-declared capstone readiness; not native policy or cloud evidence."""

import json, hashlib, sys
import dr_gate, threat_model
from pathlib import Path

TARGET = {
    "environment": "lab",
    "aws_account": "offline",
    "azure_subscription": "offline",
    "gcp_project": "offline",
    "kube_context": "offline-kind",
    "repository": "sssamant21/platform-engineering-tutorials",
    "source_commit": "0123456789abcdef0123456789abcdef01234567",
    "oidc_subject": "repo:sssamant21/platform-engineering-tutorials:ref:refs/heads/main",
    "oidc_issuer": "https://token.actions.githubusercontent.com",
    "oidc_audience": "sts.amazonaws.com",
    "azure_tenant": "offline-tenant",
    "namespace": "demo-security",
}
CONTROLS = [
    "signed_source",
    "protected_branch",
    "codeowners_reviewed",
    "oidc_exact_issuer",
    "oidc_exact_audience",
    "oidc_exact_subject",
    "short_lived_identity",
    "no_static_cloud_keys",
    "aws_iam_scoped",
    "azure_rbac_scoped",
    "gcp_wif_scoped",
    "cloud_org_guardrails",
    "k8s_namespace_rbac",
    "k8s_admission_enforced",
    "gitops_controller_scoped",
    "network_policy_enforced",
    "secrets_manager_used",
    "no_exposed_secrets",
    "scanner_database_fresh",
    "iac_scan_passed",
    "dependency_scan_passed",
    "sbom_verified",
    "provenance_verified",
    "artifact_digest_verified",
    "provider_lockfile_verified",
    "opa_policy_enforced",
    "sentinel_policy_verified",
    "state_encrypted",
    "state_versioned",
    "state_locked",
    "state_access_scoped",
    "kms_recovery_verified",
    "security_approved",
    "sre_approved",
    "dbre_approved",
    "backup_isolated",
    "restore_rehearsed",
    "slo_healthy",
    "audit_immutable",
    "exception_expiry_verified",
]
BASELINE = {
    "max_critical_findings": 0,
    "max_exposed_secrets": 0,
    "max_destroy": 0,
    "max_replace": 0,
    "max_rpo_minutes": 15,
    "max_rto_minutes": 60,
}
ARTIFACT = "sha256:4faa2c31c5486b174b69e1311f1a6b498c587f013f5d4606f366974f5c8b4838"
PLAN = "sha256:b923afba553a8628e4c7f9e7ad72d64f12d4eb40d2528dedde7ddaf81fc24167"

ROOT = Path(__file__).parent / "fixtures"
POLICY = dict(
    schema_version=1,
    target=TARGET,
    required_controls=CONTROLS,
    require_exact_controls=True,
    **BASELINE
)
FIELDS = set(TARGET) | {
    "schema_version",
    "ticket",
    "controls",
    "artifact_digest",
    "plan_digest",
    "critical_findings",
    "exposed_secrets",
    "destroy_count",
    "replace_count",
    "measured_rpo_minutes",
    "measured_rto_minutes",
    "issued_at",
    "expires_at",
    "approvals",
    "canary",
}


def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError("duplicate field")
        obj[k] = v
    return obj


def reject(value):
    raise ValueError("invalid number")


def read(raw):
    return json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=unique,
        parse_float=reject,
        parse_constant=reject,
    )


def approved(a, now):
    roles = {"security", "sre", "dbre"}
    if not isinstance(a, dict) or set(a) != roles:
        return False
    for role, x in a.items():
        if (
            not isinstance(x, dict)
            or set(x) != {"reviewer", "plan_digest", "expires_at"}
            or x["reviewer"] != role + "-reviewer"
            or x["plan_digest"] != PLAN
            or type(x["expires_at"]) is not int
            or not now < x["expires_at"] <= 1900
        ):
            return False
    return True


def healthy(m):
    return (
        isinstance(m, dict)
        and set(m) == {"samples", "errors", "p99_ms", "budget_available"}
        and m["budget_available"] is True
        and all(type(m[k]) is int for k in ("samples", "errors", "p99_ms"))
        and m["samples"] >= 1000
        and 0 <= m["errors"] * 100 < m["samples"]
        and 0 <= m["p99_ms"] <= 250
    )


def validate(e, p, *, root=ROOT, now=1300):
    if not isinstance(e, dict) or not isinstance(p, dict):
        return ["invalid documents"]
    if (
        p != POLICY
        or p["require_exact_controls"] is not True
        or any(type(p[k]) is not int for k in ["schema_version", *BASELINE])
    ):
        return ["policy baseline mismatch"]
    if (
        set(e) != FIELDS
        or type(e["schema_version"]) is not int
        or e["schema_version"] != 1
    ):
        return ["schema mismatch"]
    errors = []
    for k, v in TARGET.items():
        if e[k] != v:
            errors.append("target mismatch " + k)
    if e["ticket"] != "CHG-085-LAB":
        errors.append("ticket mismatch")
    start, end = e["issued_at"], e["expires_at"]
    if (
        not all(type(x) is int for x in (now, start, end))
        or not 0 <= start <= now < end
        or end - start > 900
    ):
        return ["invalid session"]
    if not approved(e["approvals"], now):
        errors.append("approval invalid")
    if not healthy(e["canary"]):
        errors.append("canary failed")
    try:
        for name, expected in [("artifact", ARTIFACT), ("plan", PLAN)]:
            raw = (root / (name + ".json")).read_bytes()
            if (
                e[name + "_digest"] != expected
                or "sha256:" + hashlib.sha256(raw).hexdigest() != expected
            ):
                errors.append(name + " mismatch")
        threats = read((root / "threat-safe.json").read_bytes())
        issues = threat_model.assess(threats)
        if issues or {t["category"] for t in threats} != threat_model.CATEGORIES:
            errors.append("threat review failed")
        dr = read((root / "dr-safe.json").read_bytes())
        if dr_gate.assess(dr) or any(
            type(e["measured_" + k]) is not int or e["measured_" + k] != dr[k]
            for k in ("rpo_minutes", "rto_minutes")
        ):
            errors.append("recovery evidence failed")
    except (ValueError, OSError, RecursionError):
        return ["invalid supporting evidence"]
    for k in ("critical_findings", "exposed_secrets", "destroy_count", "replace_count"):
        if type(e.get(k)) is not int or e[k] != 0:
            errors.append(k + " prohibited")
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
        print("PASS: offline self-declared readiness only")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
