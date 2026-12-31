"""Offline self-declared IaC testing evidence gate, NOT native tool execution."""

import json, hashlib, sys
from coverage_gate import assess
from pathlib import Path

TARGET = {
    "environment": "lab",
    "repository": "sssamant21/platform-engineering-tutorials",
    "cloud_account": "offline",
    "kube_context": "offline-kind",
    "source_commit": "0123456789abcdef0123456789abcdef01234567",
    "policy_version": "v1",
}
CONTROLS = [
    "source_signed",
    "protected_branch",
    "toolchain_pinned",
    "provider_lockfile_verified",
    "format_passed",
    "syntax_passed",
    "static_scan_passed",
    "secrets_scan_passed",
    "unit_tests_passed",
    "negative_tests_passed",
    "policy_tests_passed",
    "policy_enforced",
    "plan_reviewed",
    "no_destructive_actions",
    "target_verified",
    "artifact_digest_verified",
    "identity_scoped",
    "state_locked",
    "state_encrypted",
    "integration_tests_passed",
    "ephemeral_isolation",
    "cleanup_verified",
    "kubernetes_rbac_tested",
    "admission_tested",
    "gitops_reconciliation_tested",
    "dbre_approved",
    "backup_verified",
    "restore_rehearsed",
    "slo_healthy",
    "audit_retained",
]
BASELINE = {
    "min_unit_tests": 20,
    "min_negative_tests": 10,
    "max_skipped_critical": 0,
    "max_destroy": 0,
    "max_replace": 0,
    "max_rpo_minutes": 15,
    "max_rto_minutes": 60,
}
EXPECTED = "sha256:2f2e2b3a9a461cbcbce0b4415682edf07b847a336fed1b565fcf245055ac3732"

ROOT = Path(__file__).parent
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
    "artifact_digest",
    "unit_tests",
    "negative_tests",
    "skipped_critical",
    "destroy_count",
    "replace_count",
    "measured_rpo_minutes",
    "measured_rto_minutes",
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
    raise ValueError("invalid number")


def checked_float(token):
    # Reject conversion if it moves a JSON observation across a decimal boundary.
    from decimal import Decimal, InvalidOperation
    from math import isfinite

    value = float(token)
    try:
        if isfinite(value) and Decimal(str(value)) == Decimal(token):
            return value
    except InvalidOperation:
        pass
    raise ValueError("observation loses precision")


def read(raw):
    return json.loads(
        raw.decode("utf-8"), object_pairs_hook=unique,
        parse_constant=reject, parse_float=checked_float,
    )


def validate(e, p, *, root=ROOT, now=100):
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
    if e["ticket"] != "CHG-086-LAB":
        errors.append("ticket mismatch")
    try:
        raw = (root / "native/main.tf").read_bytes()
        digest = "sha256:" + hashlib.sha256(raw).hexdigest()
        m = read((root / "fixtures/matrix-safe.json").read_bytes())
        if digest != EXPECTED or e["artifact_digest"] != digest:
            errors.append("module digest mismatch")
        issues = assess(m, now)
        if issues:
            errors.extend(issues)
        elif (
            any(
                m[k] != e[k]
                for k in (
                    "source_commit",
                    "artifact_digest",
                    "unit_tests",
                    "skipped_critical",
                )
            )
            or m["negative_cases"] != e["negative_tests"]
        ):
            errors.append("matrix summary mismatch")
    except (ValueError, OSError, RecursionError):
        return ["missing or malformed evidence"]
    for k, minimum in (("unit_tests", 20), ("negative_tests", 10)):
        if type(e.get(k)) is not int or e[k] < minimum:
            errors.append(k + " below minimum")
    for k in ("skipped_critical", "destroy_count", "replace_count"):
        if type(e.get(k)) is not int or e[k] != 0:
            errors.append(k + " prohibited")
    for k, limit in (("measured_rpo_minutes", 15), ("measured_rto_minutes", 60)):
        v = e.get(k)
        if type(v) not in (int, float) or isinstance(v, bool) or not 0 <= v <= limit:
            errors.append(k + " exceeded/invalid")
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
        print("PASS: synthetic test evidence only")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
