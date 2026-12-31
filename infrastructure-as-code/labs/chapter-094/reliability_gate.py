"""Synthetic SLO assurance claims; not real monitoring or DBRE evidence."""

import json, sys, math
from slo_math import calculate, WINDOWS
from alert_policy import classify
from change_gate import decide
from pathlib import Path

TARGET = {
    "environment": "offline-slo-lab",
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
    "plan_digest_verified",
    "provider_audit_enabled",
    "otel_collector_healthy",
    "prometheus_scrape_fresh",
    "logs_redacted",
    "traces_redacted",
    "sli_denominator_valid",
    "slo_objective_approved",
    "error_budget_calculated",
    "burn_rate_calculated",
    "multi_window_alerts_enabled",
    "alert_route_verified",
    "paging_delivery_verified",
    "runbook_linked",
    "incident_commander_assigned",
    "canary_slo_verified",
    "deployment_gate_enabled",
    "no_auto_destroy",
    "rollback_independently_approved",
    "state_snapshot_preserved",
    "drift_fresh",
    "gitops_health_verified",
    "policy_enforced",
    "dbre_backup_verified",
    "dbre_restore_rehearsed",
    "rpo_accepted",
    "rto_accepted",
    "application_slo_healthy",
    "audit_retention_verified",
    "postmortem_owner_assigned",
]
LIMITS = {
    "max_critical_findings": 0,
    "max_destructive_actions": 0,
    "max_missing_evidence": 0,
    "max_telemetry_age_minutes": 5,
    "max_alert_delivery_minutes": 5,
    "max_error_budget_consumed_percent": 100,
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
    | {"schema_version", "ticket", "artifact_digest", "controls"}
)
BINDING = {
    "run_id": "run-094",
    "service": "payments",
    "environment": "staging",
    "ticket": "CHG-094-LAB",
    "source_commit": "0123456789abcdef",
    "artifact_digest": "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
}


def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError("duplicate field")
        obj[k] = v
    return obj


def reject(x):
    raise ValueError("nonfinite number")


def number(x):
    v = float(x)
    return v if math.isfinite(v) else reject(x)


def read(path):
    return json.loads(
        Path(path).read_bytes().decode("utf-8"),
        object_pairs_hook=unique,
        parse_constant=reject,
        parse_float=number,
    )


def inspect(e, root):
    o, c, b = [
        read(root / (n + ".json")) for n in ["observations", "change-safe", "burn-safe"]
    ]
    times = {
        "window_end",
        "alert_fired",
        "alert_received",
        "recovered_through",
        "outage",
        "service_ready",
    }
    flags = {"integrity_verified", "application_probe_passed"}
    if not all(isinstance(x, dict) for x in [o, c, b]) or set(o) != set(
        BINDING
    ) | times | flags | {"period_requests", "period_bad", "windows"}:
        return ["record schema mismatch"]
    if any(x.get(k) != v for x in [c, o] for k, v in BINDING.items()):
        return ["subject mismatch"]
    if any(o[k] is not True for k in flags) or any(
        type(o[k]) is not int or not 0 <= o[k] <= 100 for k in times
    ):
        return ["invalid recovery or clock"]
    gaps = dict(
        telemetry_age_minutes=100 - o["window_end"],
        alert_delivery_minutes=o["alert_received"] - o["alert_fired"],
        rpo_minutes=o["outage"] - o["recovered_through"],
        rto_minutes=o["service_ready"] - o["outage"],
    )
    if (
        any(e[k] != v for k, v in gaps.items())
        or max(o["alert_received"], o["service_ready"]) > o["window_end"]
    ):
        return ["timeline mismatch"]
    windows = o["windows"]
    errors, m = calculate(o["period_requests"], o["period_bad"], windows=windows)
    if errors or not isinstance(windows, dict) or set(windows) != set(WINDOWS):
        return ["invalid windows"]
    if (
        o["period_bad"] * 100000
        != o["period_requests"] * e["error_budget_consumed_percent"]
    ):
        return ["budget mismatch"]
    counts = {k: v[0] for k, v in windows.items()}
    if (
        set(b) != {"burns", "counts", "fresh"}
        or b["fresh"] is not True
        or b["counts"] != counts
        or b["burns"] != m["burn_rates"]
        or classify(**b) == "UNKNOWN"
    ):
        return ["burn report invalid"]
    alert = classify(m["burn_rates"], counts)
    decision = decide(c, alert=alert, budget_exhausted=m["exhausted"])
    return [] if decision == "PROCEED" else [decision]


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
    if any(e[k] != v for k, v in TARGET.items()) or any(
        e[k] != BINDING[k] for k in ["ticket", "artifact_digest"]
    ):
        errors.append("wrong release or target")
    for k, limit in LIMITS.items():
        field = k[4:]
        if type(e[field]) is not int or not 0 <= e[field] <= limit:
            errors.append(field + " invalid or exceeds limit")
    if errors:
        return errors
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
        print("PASS: synthetic SLO claims only")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
