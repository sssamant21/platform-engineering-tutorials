"""Offline self-declared compliance claims; NOT external audit certification."""

import json, hashlib, sys
import evidence_chain, exception_gate, mapping_gate
from pathlib import Path

TARGET = {
    "environment": "offline-compliance-lab",
    "repository": "sssamant21/platform-engineering-tutorials",
    "cloud_account": "offline",
    "kube_context": "offline-kind",
    "source_commit": "0123456789abcdef0123456789abcdef01234567",
    "audit_period": "2026-Q4",
}
IDS = [
    "IAC-001",
    "IAC-002",
    "IAC-003",
    "IAC-004",
    "IAC-005",
    "IAC-006",
    "IAC-007",
    "IAC-008",
]
CONTROLS = [
    "source_approved",
    "protected_branch",
    "artifact_digest_verified",
    "oidc_scoped",
    "cloud_iam_least_privilege",
    "state_encrypted",
    "state_versioned",
    "secrets_scanned",
    "opa_enforced",
    "sentinel_enforced",
    "cloud_org_policy_enforced",
    "kubernetes_admission_enforced",
    "gitops_scoped",
    "audit_logs_enabled",
    "audit_retention_verified",
    "evidence_immutable",
    "evidence_hashes_verified",
    "sbom_verified",
    "provenance_verified",
    "scanner_fresh",
    "policy_bundle_pinned",
    "exception_owner_verified",
    "exception_approver_independent",
    "exception_expiry_verified",
    "backup_encrypted",
    "restore_rehearsed",
    "kms_decrypt_verified",
    "rpo_accepted",
    "rto_accepted",
    "slo_healthy",
    "dbre_approved",
    "security_approved",
]
LIMITS = {
    "max_critical_findings": 0,
    "max_exception_age_days": 30,
    "max_evidence_age_hours": 24,
    "max_rpo_minutes": 15,
    "max_rto_minutes": 60,
}
HEAD = "6299ca338e81903b78917e8cfb366ed5830c798e738652479c400e31fe7ebd1f"
ARTIFACT = "sha256:1428fe3fe346044225af13e66cfbcf85031ffb973ad7ef72215b9ee1b8dffb9f"

ROOT = Path(__file__).parent / "fixtures"
POLICY = dict(
    schema_version=1,
    target=TARGET,
    required_control_ids=IDS,
    required_controls=CONTROLS,
    require_exact_controls=True,
    **LIMITS
)
FIELDS = set(TARGET) | {
    "schema_version",
    "ticket",
    "artifact_digest",
    "control_ids",
    "critical_findings",
    "exception_age_days",
    "evidence_age_hours",
    "rpo_minutes",
    "rto_minutes",
    "controls",
}


def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError("duplicate field")
        obj[k] = v
    return obj


def reject(value):
    raise ValueError("noninteger")


def read(raw):
    return json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=unique,
        parse_float=reject,
        parse_constant=reject,
    )


def supporting(e, root, now):
    if type(now) is not int or now < 0:
        return ["invalid clock"]
    rows = read((root / "catalog-safe.json").read_bytes())
    exc = read((root / "exception-safe.json").read_bytes())
    entries = read((root / "chain.json").read_bytes())
    artifact = (
        "sha256:" + hashlib.sha256((root / "release.json").read_bytes()).hexdigest()
    )
    if artifact != ARTIFACT or artifact != e["artifact_digest"]:
        return ["artifact mismatch"]
    if mapping_gate.assess(rows):
        return ["invalid catalog"]
    if (
        exception_gate.assess(exc, now // 24)
        or e["exception_age_days"] != now // 24 - exc["issued_day"]
    ):
        return ["invalid exception or age"]
    errors = evidence_chain.assess(entries, expected_head=HEAD, expected_count=len(IDS))
    if errors:
        return errors
    ages = []
    for row, item in zip(sorted(rows, key=lambda x: x["id"]), entries):
        v = item["payload"]
        if (
            v["control"] != row["id"]
            or v["mapping_digest"] != evidence_chain.digest(row)
            or v["period"] != e["audit_period"]
            or v["artifact_digest"] != artifact
        ):
            return ["record mismatch"]
        if v["control"] == exc["control_id"]:
            if v["status"] != "EXCEPTION" or v[
                "exception_digest"
            ] != evidence_chain.digest(exc):
                return ["exception mismatch"]
        elif v["status"] != "PASS":
            return ["control failed"]
        if v["control"] == "IAC-006" and any(
            v[k] != e[k] for k in ("rpo_minutes", "rto_minutes")
        ):
            return ["restore mismatch"]
        ages.append(now - v["observed_hour"])
    if min(ages) < 0 or max(ages) > 24 or max(ages) != e["evidence_age_hours"]:
        return ["evidence age mismatch"]
    return []


def validate(e, p, *, root=ROOT, now=2400):
    if not isinstance(e, dict) or not isinstance(p, dict):
        return ["invalid documents"]
    if (
        p != POLICY
        or p["require_exact_controls"] is not True
        or any(type(p[k]) is not int for k in ["schema_version", *LIMITS])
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
    if e["ticket"] != "CHG-088-LAB":
        errors.append("ticket mismatch")
    try:
        errors += supporting(e, root, now)
    except (ValueError, OSError, KeyError, RecursionError):
        errors.append("missing or invalid supporting evidence")
    if e.get("control_ids") != IDS:
        errors.append("control IDs mismatch")
    if type(e.get("critical_findings")) is not int or e["critical_findings"] != 0:
        errors.append("critical findings")
    for k, limit in (
        ("exception_age_days", 30),
        ("evidence_age_hours", 24),
        ("rpo_minutes", 15),
        ("rto_minutes", 60),
    ):
        v = e.get(k)
        if type(v) is not int or not 0 <= v <= limit:
            errors.append(k + " exceeded or invalid")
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
    for err in errors:
        print("REJECT", err)
    if not errors:
        print("PASS evidence checks only. IAC-004 remains EXCEPTION")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
