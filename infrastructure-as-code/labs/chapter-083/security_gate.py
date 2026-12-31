"""Offline declared security evidence only; no scanners or signatures verified."""

import json, hashlib, sys
import findings, supply_chain
from pathlib import Path

TARGET = {
    "environment": "lab",
    "repository": "sssamant21/platform-engineering-tutorials",
    "branch": "main",
    "cloud_account": "offline",
    "kube_context": "offline-kind",
    "scanner_policy_version": "v1",
}
CONTROLS = [
    "source_signed",
    "protected_branch",
    "scanner_version_pinned",
    "scanner_database_fresh",
    "iac_scan_passed",
    "secrets_scan_passed",
    "dependency_scan_passed",
    "container_scan_passed",
    "sbom_generated",
    "sbom_reviewed",
    "provenance_verified",
    "builder_identity_trusted",
    "artifact_digest_verified",
    "provider_lockfile_verified",
    "no_critical_vulnerabilities",
    "no_exposed_secrets",
    "exceptions_reviewed",
    "exceptions_not_expired",
    "state_encrypted",
    "state_access_scoped",
    "cloud_runtime_inventory",
    "drift_detection_enabled",
    "gitops_integrity",
    "oidc_scoped",
    "security_approved",
    "sre_approved",
    "dbre_approved",
    "backup_verified",
    "restore_rehearsed",
    "slo_healthy",
    "audit_retained",
]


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


ROOT = Path(__file__).parent / "fixtures"
BASELINE = dict(
    schema_version=1,
    target=TARGET,
    required_controls=CONTROLS,
    require_exact_controls=True,
    max_critical_findings=0,
    max_exposed_secrets=0,
)
FIELDS = set(TARGET) | {
    "schema_version",
    "ticket",
    "artifact_digest",
    "critical_findings",
    "exposed_secrets",
    "controls",
    "report",
    "report_digest",
    "scan_complete",
    "scanned_digest",
}


def validate(e, p, root=ROOT):
    if not isinstance(e, dict) or not isinstance(p, dict):
        return ["documents invalid"]
    if (
        p != BASELINE
        or p["require_exact_controls"] is not True
        or any(
            type(p[k]) is not int
            for k in ("schema_version", "max_critical_findings", "max_exposed_secrets")
        )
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
        if e.get(k) != v:
            errors.append("target mismatch " + k)
    if e["ticket"] != "CHG-083-LAB":
        errors.append("ticket invalid")
    if e["scan_complete"] is not True or e["report"] not in (
        "findings-safe.json",
        "findings-unsafe.json",
    ):
        return ["invalid report selection"]
    try:
        raw = (root / e["report"]).read_bytes()
        if e["report_digest"] != "sha256:" + hashlib.sha256(raw).hexdigest():
            errors.append("report mismatch")
        errors += findings.assess(read(raw), supply_chain.NOW)
        att = read((root / "attestation.json").read_bytes())
        errors += supply_chain.assess(att, root=root)
        if (
            not isinstance(att, dict)
            or e["artifact_digest"] != att.get("artifact_digest")
            or e["scanned_digest"] != e["artifact_digest"]
        ):
            errors.append("subject mismatch")
    except (OSError, ValueError, RecursionError):
        return ["missing or malformed evidence"]
    for k in ("critical_findings", "exposed_secrets"):
        if type(e.get(k)) is not int or e[k] != 0:
            errors.append(k + " unresolved")
    c = e.get("controls")
    if not isinstance(c, dict):
        c = {}
    if set(c) != set(CONTROLS):
        errors.append("control keys mismatch")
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
        print("PASS: offline declared security evidence")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
