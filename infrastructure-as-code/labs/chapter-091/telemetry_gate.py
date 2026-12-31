"""Synthetic observability claims only; no Prometheus, OTLP, cloud or DB calls."""

import json, sys, math
import dashboard_gate, slo_engine
from pathlib import Path

TARGET = {
    "environment": "offline-observability-lab",
    "cloud_account": "offline",
    "kube_context": "offline-kind",
    "repository": "sssamant21/platform-engineering-tutorials",
    "source_commit": "0123456789abcdef",
    "owner": "sre-dbre-lab",
}
CONTROLS = [
    "source_approved",
    "target_verified",
    "otel_collector_healthy",
    "prometheus_scrape_healthy",
    "logs_redacted",
    "traces_redacted",
    "audit_logs_enabled",
    "collector_tls_enforced",
    "exporter_authenticated",
    "metrics_cardinality_bounded",
    "metrics_fresh",
    "logs_fresh",
    "traces_fresh",
    "alert_routes_verified",
    "runbooks_linked",
    "slo_calculated",
    "burn_rate_reviewed",
    "error_budget_reviewed",
    "gitops_observed",
    "drift_observed",
    "policy_decisions_observed",
    "state_lock_observed",
    "provider_throttling_observed",
    "dbre_replication_observed",
    "dbre_backup_observed",
    "dbre_restore_rehearsed",
    "rpo_accepted",
    "rto_accepted",
    "slo_healthy",
    "retention_verified",
]
METRICS = [
    "iac_pipeline_runs_total",
    "iac_pipeline_duration_seconds",
    "iac_plan_destructive_changes_total",
    "iac_state_lock_wait_seconds",
    "iac_policy_denials_total",
    "iac_drift_findings",
    "iac_drift_detection_age_seconds",
    "iac_gitops_reconcile_duration_seconds",
    "iac_resource_orphans",
    "iac_observability_export_failures_total",
    "iac_dbre_restore_duration_seconds",
    "iac_change_slo_breaches_total",
]
LIMITS = {
    "max_critical_findings": 0,
    "max_telemetry_age_minutes": 5,
    "max_drift_age_minutes": 15,
    "max_export_failures": 0,
    "max_error_rate_percent": 1,
    "max_rpo_minutes": 15,
    "max_rto_minutes": 60,
}
DASH = Path(__file__).parent / "fixtures/dashboard-safe.json"
POLICY = dict(
    schema_version=1,
    target=TARGET,
    required_controls=CONTROLS,
    required_metrics=METRICS,
    require_exact_controls=True,
    **LIMITS
)
FIELDS = (
    set(TARGET)
    | {k[4:] for k in LIMITS}
    | {
        "ticket",
        "artifact_digest",
        "schema_version",
        "controls",
        "metrics",
        "period_attempts",
        "period_failed",
        "evaluated_minute",
        "last_sample_minute",
        "last_scan_minute",
    }
)


def unique(items):
    d = {}
    for k, v in items:
        if k in d:
            raise ValueError("duplicate")
        d[k] = v
    return d


def reject(s):
    raise ValueError("nonfinite")


def number(s):
    n = float(s)
    return n if math.isfinite(n) else reject(s)


def read(path):
    return json.loads(
        Path(path).read_text(encoding="utf-8"),
        object_pairs_hook=unique,
        parse_float=number,
        parse_constant=reject,
    )


def validate(e, p, *, dashboard=DASH):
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
    if any(e[k] != v for k, v in TARGET.items()):
        errors.append("target mismatch")
    if e["ticket"] != "CHG-091-LAB" or e["artifact_digest"] != "sha256:" + "a" * 64:
        errors.append("lab subject mismatch")
    try:
        report = read(dashboard)
        if dashboard_gate.assess(report) or any(
            report[k] != e[k]
            for k in [
                "environment",
                "ticket",
                "source_commit",
                "artifact_digest",
                "evaluated_minute",
            ]
        ):
            errors.append("dashboard rejected")
    except (OSError, ValueError, RecursionError):
        errors.append("dashboard unavailable")
    now = e["evaluated_minute"]
    if type(now) is not int or now != 100:
        return ["unexpected fixture clock"]
    for key, age in [
        ("last_sample_minute", "telemetry_age_minutes"),
        ("last_scan_minute", "drift_age_minutes"),
    ]:
        if type(e[key]) is not int or now - e[key] != e[age]:
            errors.append("age mismatch")
    bad, result = slo_engine.assess(
        e["period_attempts"], e["period_failed"], objective=0.99
    )
    if (
        bad
        or result["remaining_errors"] < 0
        or e["error_rate_percent"] != 100 * e["period_failed"] / e["period_attempts"]
    ):
        errors.append("SLO mismatch")
    if e.get("metrics") != METRICS:
        errors.append("metrics incomplete or reordered")
    for k, limit in LIMITS.items():
        field = k[4:]
        v = e.get(field)
        if (
            type(v) not in ((int, float) if field == "error_rate_percent" else (int,))
            or not 0 <= v <= limit
        ):
            errors.append(field + " invalid or exceeds limit")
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
        print("PASS: synthetic observability claims only")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
