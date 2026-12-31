"""Offline declared integration evidence. No cloud, Terratest, Molecule or DB execution."""

import json, hashlib, sys
import evidence_gate, budget_gate
from pathlib import Path

TARGET = {
    "environment": "ephemeral-lab",
    "cloud_account": "offline-test-account",
    "kube_context": "offline-kind",
    "repository": "sssamant21/platform-engineering-tutorials",
    "region": "us-east-1",
    "run_id": "iac087-run-0001",
    "owner": "sre-lab",
}
CONTROLS = [
    "source_signed",
    "protected_branch",
    "test_only_oidc",
    "exact_cloud_target",
    "unique_run_id",
    "owner_assigned",
    "lease_active",
    "ttl_bounded",
    "cost_budget_set",
    "resources_tagged",
    "state_isolated",
    "state_encrypted",
    "terraform_plan_reviewed",
    "terratest_passed",
    "molecule_converge_passed",
    "molecule_idempotence_passed",
    "native_resource_assertions",
    "negative_tests_passed",
    "kubernetes_admission_tested",
    "kubernetes_rbac_tested",
    "gitops_reconciliation_tested",
    "database_isolated",
    "backup_verified",
    "restore_rehearsed",
    "kms_access_verified",
    "rpo_accepted",
    "rto_accepted",
    "slo_healthy",
    "cleanup_executed",
    "cleanup_inventory_zero",
    "credentials_revoked",
    "audit_retained",
]
LIMITS = {
    "min_native_assertions": 5,
    "min_negative_tests": 10,
    "max_skipped_critical": 0,
    "max_orphaned_resources": 0,
    "max_cost_usd": 25,
    "max_lease_minutes": 120,
    "max_rpo_minutes": 15,
    "max_rto_minutes": 60,
}
EXPECTED = "sha256:eb2f0f3c236b5cb6f0993f38e4dd473c44a9ed27671430da7d127798bad0addd"

ROOT = Path(__file__).parent
POLICY = dict(
    schema_version=1,
    target=TARGET,
    required_controls=CONTROLS,
    require_exact_controls=True,
    **LIMITS
)
FIELDS = set(TARGET) | {
    "schema_version",
    "ticket",
    "artifact_digest",
    "native_assertions",
    "negative_tests",
    "skipped_critical",
    "orphaned_resources",
    "cost_usd",
    "lease_minutes",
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


def validate(e, p, *, root=ROOT, now=130):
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
    if e["ticket"] != "CHG-087-LAB":
        errors.append("ticket mismatch")
    try:
        digest = (
            "sha256:"
            + hashlib.sha256((root / "native/module/main.tf").read_bytes()).hexdigest()
        )
        if digest != EXPECTED or e["artifact_digest"] != digest:
            errors.append("module digest mismatch")
        b = read((root / "fixtures/budget-safe.json").read_bytes())
        r = read((root / "fixtures/evidence-safe.json").read_bytes())
        if budget_gate.assess(b, now) or any(
            b[k] != e[k]
            for k in (
                "run_id",
                "environment",
                "owner",
                "cost_usd",
                "lease_minutes",
                "orphaned_resources",
            )
        ):
            errors.append("budget or inventory mismatch")
        if evidence_gate.assess(r) or any(
            r[k] != e[k]
            for k in (
                "run_id",
                "artifact_digest",
                "native_assertions",
                "negative_tests",
                "skipped_critical",
            )
        ):
            errors.append("test report mismatch")
    except (ValueError, OSError, RecursionError):
        return ["missing or malformed evidence"]
    for k, minv in (("native_assertions", 5), ("negative_tests", 10)):
        if type(e.get(k)) is not int or e[k] < minv:
            errors.append(k + " insufficient")
    for k in ("skipped_critical", "orphaned_resources"):
        if type(e.get(k)) is not int or e[k] != 0:
            errors.append(k + " prohibited")
    for k, maxv in (
        ("cost_usd", 25),
        ("lease_minutes", 120),
        ("rpo_minutes", 15),
        ("rto_minutes", 60),
    ):
        v = e.get(k)
        if type(v) not in (int, float) or not 0 <= v <= maxv:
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
        print("PASS: synthetic integration evidence only")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
