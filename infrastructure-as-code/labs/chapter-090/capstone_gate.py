"""Synthetic claims only; no native IaC, cloud, Kubernetes or DBRE execution."""

import json, hashlib, sys
import audit_chain, coverage_gate, drift_decision, reconciliation
from pathlib import Path

TARGET = {
    "environment": "offline-capstone-lab",
    "cloud_account": "offline",
    "kube_context": "offline-kind",
    "repository": "sssamant21/platform-engineering-tutorials",
    "source_commit": "0123456789abcdef0123456789abcdef01234567",
    "run_id": "iac090-run-0001",
    "owner": "sre-dbre-lab",
}
CONTROLS = [
    "source_approved",
    "protected_branch",
    "immutable_artifact",
    "exact_target",
    "oidc_scoped",
    "state_encrypted",
    "state_isolated",
    "secrets_scanned",
    "sbom_verified",
    "provenance_verified",
    "terraform_validated",
    "opentofu_validated",
    "terratest_passed",
    "molecule_converge_passed",
    "molecule_idempotence_passed",
    "pulumi_preview_reviewed",
    "cloudformation_changeset_reviewed",
    "bicep_whatif_reviewed",
    "opa_enforced",
    "sentinel_enforced",
    "negative_tests_passed",
    "aws_policy_checked",
    "azure_policy_checked",
    "gcp_policy_checked",
    "kubernetes_admission_enforced",
    "kubernetes_rbac_checked",
    "gitops_revision_verified",
    "drift_observation_fresh",
    "drift_remediation_approved",
    "no_auto_destroy",
    "exception_independently_approved",
    "audit_logs_enabled",
    "evidence_chain_verified",
    "retention_verified",
    "backup_encrypted",
    "restore_rehearsed",
    "kms_decrypt_verified",
    "rpo_accepted",
    "rto_accepted",
    "slo_healthy",
]
LIMITS = {
    "min_native_assertions": 5,
    "min_negative_tests": 10,
    "max_skipped_critical": 0,
    "max_critical_findings": 0,
    "max_orphaned_resources": 0,
    "max_evidence_age_hours": 24,
    "max_cost_usd": 25,
    "max_lease_minutes": 120,
    "max_rpo_minutes": 15,
    "max_rto_minutes": 60,
}
HEAD = "f194c93be256af98088ab411cea6e42015cf4a70a62a5b6951ec7536afa98ef7"
ARTIFACT = "sha256:ca89445125f15a8dee9d4738400179b5f8e50744ef208b8118ab6f129561b96b"

ROOT = Path(__file__).parent / "fixtures"
POLICY = dict(
    schema_version=1,
    target=TARGET,
    required_controls=CONTROLS,
    require_exact_controls=True,
    **LIMITS
)
FIELDS = (
    set(TARGET)
    | {"schema_version", "ticket", "artifact_digest", "controls"}
    | {k[4:] for k in LIMITS}
)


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
        parse_constant=reject,
        parse_float=reject,
    )


def operations(o, e, now):
    flags = {
        "inventory_complete",
        "credentials_revoked",
        "decryption_verified",
        "consistent",
        "probes_passed",
    }
    times = {
        "collected_hour",
        "lease_start",
        "lease_end",
        "last_recovered",
        "outage",
        "service_return",
        "cost_usd",
    }
    if not isinstance(o, dict) or set(o) != flags | times | {
        "remaining_ids",
        "artifact_digest",
        "run_id",
    }:
        return False
    if any(o[k] is not True for k in flags) or any(
        type(o[k]) is not int or o[k] < 0 for k in times
    ):
        return False
    return (
        type(now) is int
        and 0 <= now - o["collected_hour"] == e["evidence_age_hours"] <= 24
        and 0 < o["lease_end"] - o["lease_start"] == e["lease_minutes"] <= 120
        and o["remaining_ids"] == []
        and e["orphaned_resources"] == 0
        and o["cost_usd"] == e["cost_usd"] <= 25
        and 0 <= o["outage"] - o["last_recovered"] == e["rpo_minutes"] <= 15
        and 0 <= o["service_return"] - o["outage"] == e["rto_minutes"] <= 60
    )


def closed(c):
    if not isinstance(c, dict) or set(c) != {
        "run_id",
        "artifact_digest",
        "finding",
        "owner",
        "reviewer",
        "stages",
        "slo_healthy",
        "post_change_matches",
    }:
        return False
    if (
        drift_decision.decide(c["finding"]) != "review"
        or c["finding"]["environment"] != "staging"
        or c["stages"] != list(reconciliation.STAGES)
    ):
        return False
    if (
        c["owner"] != "platform"
        or c["reviewer"] != "security"
        or c["slo_healthy"] is not True
        or c["post_change_matches"] is not True
    ):
        return False
    return True


def inspect(e, root, now):
    raw = (root / "release.json").read_bytes()
    if (
        "sha256:" + hashlib.sha256(raw).hexdigest() != ARTIFACT
        or e["artifact_digest"] != ARTIFACT
    ):
        return ["release mismatch"]
    names = ["coverage-safe", "operations", "case"]
    records = [read((root / (n + ".json")).read_bytes()) for n in names]
    r, o, c = records
    if any(
        not isinstance(x, dict)
        or x.get("run_id") != e["run_id"]
        or x.get("artifact_digest") != ARTIFACT
        for x in records
    ):
        return ["record binding mismatch"]
    if (
        coverage_gate.assess(r)
        or len(r["test_ids"]) != e["native_assertions"]
        or r["negative_tests"] != e["negative_tests"]
    ):
        return ["coverage mismatch"]
    if not operations(o, e, now):
        return ["operations mismatch"]
    if not closed(c):
        return ["reconciliation blocked"]
    events = read((root / "audit.json").read_bytes())
    issues = audit_chain.assess(events, expected_head=HEAD, expected_count=3)
    if issues:
        return issues
    for name, x, event in zip(names, records, events):
        if event["payload"] != dict(
            run_id=e["run_id"],
            artifact_digest=ARTIFACT,
            record=name,
            record_digest=audit_chain.digest(x),
        ):
            return ["audit subject mismatch"]
    return []


def validate(e, p, *, root=ROOT, now=100):
    if not isinstance(e, dict) or not isinstance(p, dict):
        return ["documents invalid"]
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
    if e["ticket"] != "CHG-090-LAB":
        errors.append("ticket mismatch")
    try:
        errors += inspect(e, root, now)
    except (ValueError, OSError, KeyError, RecursionError):
        errors.append("missing or invalid evidence")
    for k, limit in LIMITS.items():
        if not k.startswith("max_"):
            continue
        field = k[4:]
        v = e.get(field)
        if type(v) is not int or not 0 <= v <= limit:
            errors.append(field + " invalid or exceeds limit")
    for k, limit in (("native_assertions", 5), ("negative_tests", 10)):
        v = e.get(k)
        if type(v) is not int or v < limit:
            errors.append(k + " insufficient")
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
        print("PASS: synthetic capstone claims only")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
