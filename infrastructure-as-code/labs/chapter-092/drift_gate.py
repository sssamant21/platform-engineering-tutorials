"""Offline self-declared drift observation gate; not native cloud evidence."""

import json, sys
import snapshot_diff, change_intel
from pathlib import Path

TARGET = {
    "environment": "offline-drift-observability-lab",
    "cloud_account": "offline",
    "kube_context": "offline-kind",
    "repository": "sssamant21/platform-engineering-tutorials",
    "source_commit": "0123456789abcdef",
    "owner": "sre-dbre-lab",
}
CONTROLS = [
    "source_approved",
    "protected_branch",
    "immutable_artifact",
    "exact_target",
    "read_only_scanner",
    "inventory_complete",
    "inventory_fresh",
    "state_version_preserved",
    "terraform_refresh_reviewed",
    "opentofu_refresh_reviewed",
    "pulumi_preview_reviewed",
    "cloudformation_drift_reviewed",
    "bicep_whatif_reviewed",
    "aws_config_checked",
    "azure_resource_graph_checked",
    "gcp_asset_inventory_checked",
    "kubernetes_diff_reviewed",
    "gitops_revision_verified",
    "opa_policy_enforced",
    "sentinel_policy_enforced",
    "change_ticket_verified",
    "actor_identity_verified",
    "exception_independently_approved",
    "no_auto_destroy",
    "remediation_requires_review",
    "audit_logs_enabled",
    "evidence_integrity_verified",
    "dbre_backup_verified",
    "dbre_restore_rehearsed",
    "rpo_accepted",
    "rto_accepted",
    "slo_healthy",
]
LIMITS = {
    "max_critical_findings": 0,
    "max_destructive_actions": 0,
    "max_missing_evidence": 0,
    "max_snapshot_age_minutes": 15,
    "min_inventory_coverage_percent": 99,
    "max_detection_latency_minutes": 15,
    "max_rpo_minutes": 15,
    "max_rto_minutes": 60,
}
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
    | {k[4:] for k in LIMITS}
    | {"schema_version", "artifact_digest", "ticket", "controls"}
)
SUBJECT = dict(
    environment=TARGET["environment"],
    source_commit=TARGET["source_commit"],
    ticket="CHG-092-LAB",
    artifact_digest="sha256:" + "a" * 64,
    scan_id="scan-092",
)
EXPECTED = {"app": {"replicas": 2}, "db": {"class": "small"}}


def unique(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError("duplicate")
        out[k] = v
    return out


def reject(x):
    raise ValueError("unsupported number")


def read(path):
    return json.loads(
        Path(path).read_bytes().decode("utf-8"),
        object_pairs_hook=unique,
        parse_constant=reject,
        parse_float=reject,
    )


def inspect(e, root):
    scan = read(root / "scan.json")
    change = read(root / "change-safe.json")
    if (
        not isinstance(scan, dict)
        or set(scan)
        != set(SUBJECT) | {"observed", "changed", "desired", "managed", "pages"}
        or change_intel.assess(change)
    ):
        return ["invalid scan or change"]
    if any(scan[k] != v or change[k] != v for k, v in SUBJECT.items()):
        return ["different run or subject"]
    observed, changed = scan["observed"], scan["changed"]
    if (
        type(observed) is not int
        or type(changed) is not int
        or not 0 <= changed <= observed <= 100
        or changed != change["event_minute"]
        or 100 - observed != e["snapshot_age_minutes"]
        or observed - changed != e["detection_latency_minutes"]
    ):
        return ["observation timeline mismatch"]
    pages = scan["pages"]
    if not isinstance(pages, list) or len(pages) != 2:
        return ["inventory incomplete"]
    actual = {}
    for n, page in enumerate(pages, 1):
        if (
            not isinstance(page, dict)
            or set(page) != {"number", "more", "resources"}
            or type(page["number"]) is not int
            or page["number"] != n
            or page["more"] is not (n < len(pages))
        ):
            return ["pagination error"]
        resources = page["resources"]
        if (
            not isinstance(resources, dict)
            or not resources
            or actual.keys() & resources.keys()
        ):
            return ["invalid page contents"]
        actual.update(resources)
    coverage = 100 * len(actual.keys() & EXPECTED.keys()) / len(EXPECTED)
    if coverage != e["inventory_coverage_percent"] or coverage != 100:
        return ["expected inventory incomplete"]
    if not snapshot_diff.same(scan["desired"], EXPECTED):
        return ["desired baseline mismatch"]
    errors, findings = snapshot_diff.assess(scan["desired"], scan["managed"], actual)
    if errors or findings:
        return ["unresolved snapshot differences"]
    return []


def validate(e, p, *, root=ROOT):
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
    if (
        any(e[k] != v for k, v in TARGET.items())
        or e["ticket"] != SUBJECT["ticket"]
        or e["artifact_digest"] != SUBJECT["artifact_digest"]
    ):
        errors.append("target or release mismatch")
    for k, limit in LIMITS.items():
        field = k[4:]
        v = e[field]
        if type(v) is not int or not (
            limit <= v <= 100 if k.startswith("min_") else 0 <= v <= limit
        ):
            errors.append(field + " outside policy")
    try:
        errors += inspect(e, root)
    except (OSError, ValueError, RecursionError):
        errors.append("missing or invalid records")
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
        e, p = [read(x) for x in sys.argv[1:]]
    except (OSError, ValueError, RecursionError) as exc:
        print("INVALID", type(exc).__name__)
        return 2
    errors = validate(e, p)
    for err in errors:
        print("REJECT", err)
    if not errors:
        print("PASS: synthetic drift claims only")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
