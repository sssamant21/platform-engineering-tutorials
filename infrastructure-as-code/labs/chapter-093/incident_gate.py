"""Synthetic incident assurance only; no real cloud or observability calls."""

import json, sys
import correlate, timeline, reliability
from pathlib import Path

TARGET = {
    "environment": "offline-incident-lab",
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
    "change_ticket_verified",
    "actor_identity_verified",
    "plan_digest_verified",
    "provider_audit_enabled",
    "cloud_inventory_complete",
    "otel_traces_present",
    "prometheus_metrics_fresh",
    "gitops_health_observed",
    "policy_enforced",
    "state_snapshot_preserved",
    "event_time_utc",
    "clock_skew_bounded",
    "trace_context_propagated",
    "slo_burn_rate_checked",
    "error_budget_reviewed",
    "incident_commander_assigned",
    "blast_radius_documented",
    "alternative_hypotheses_reviewed",
    "no_automatic_causal_claim",
    "no_auto_destroy",
    "rollback_approved",
    "dbre_backup_verified",
    "dbre_restore_rehearsed",
    "rpo_accepted",
    "rto_accepted",
    "slo_healthy",
    "evidence_retained",
    "postmortem_owner_assigned",
]
LIMITS = {
    "max_critical_findings": 0,
    "max_destructive_actions": 0,
    "max_missing_evidence": 0,
    "max_event_age_minutes": 15,
    "max_clock_skew_seconds": 30,
    "max_change_failure_rate_percent": 10,
    "max_rpo_minutes": 15,
    "max_rto_minutes": 60,
}
ROOT = Path(__file__).parent / "fixtures"
POLICY = dict(
    schema_version=1,
    target=TARGET,
    required_controls=CONTROLS,
    require_exact_controls=True,
    **LIMITS,
)
FIELDS = (
    set(TARGET)
    | {k[4:] for k in LIMITS}
    | {"schema_version", "ticket", "artifact_digest", "controls"}
)
NOW = correlate.parse("2026-10-19T20:42:00Z")
BINDING = dict(
    incident_id="INC-093",
    service="payments",
    environment="staging",
    run_id="run-093",
    source_commit=TARGET["source_commit"],
    ticket="CHG-093-LAB",
    artifact_digest="sha256:" + "a" * 64,
)


def unique(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError("duplicate field")
        d[k] = v
    return d


def reject(x):
    raise ValueError("integer required")


def read(path):
    return json.loads(
        Path(path).read_bytes().decode("utf-8"),
        object_pairs_hook=unique,
        parse_constant=reject,
        parse_float=reject,
    )


def inspect(e, root):
    rows, data, r, period = [
        read(root / (n + ".json"))
        for n in ["timeline", "correlation", "recovery", "period"]
    ]
    if (
        timeline.assess(rows)
        or not isinstance(data, dict)
        or set(data) != {"incident", "changes"}
    ):
        return ["invalid event records"]
    incident = data["incident"]
    if not isinstance(incident, dict) or set(incident) != set(BINDING) | {
        "onset",
        "dependency",
    }:
        return ["incident schema mismatch"]
    flags = {
        "balances_reconciled",
        "application_probe_passed",
        "stable_window_passed",
        "alternative_reviewed",
    }
    if (
        not isinstance(r, dict)
        or set(r)
        != set(BINDING)
        | flags
        | {"change_id", "recovered_through", "max_abs_offset_seconds"}
        or any(r[k] is not True for k in flags)
    ):
        return ["unverified recovery"]
    if any(r[k] != v or incident[k] != v for k, v in BINDING.items()) or any(
        rows[0][k] != r[k]
        for k in ["incident_id", "service", "environment", "change_id"]
    ):
        return ["subject mismatch"]
    offset = r["max_abs_offset_seconds"]
    if type(offset) is not int or offset != e["clock_skew_seconds"]:
        return ["offset mismatch"]
    errors, candidates = correlate.rank(**data)
    if (
        errors
        or incident["dependency"] != "postgresql"
        or {x["change_id"] for x in candidates} != {"CHG-093-A", "CHG-093-C"}
        or {c["change_id"] for c in data["changes"]}
        != {"CHG-093-A", "CHG-093-B", "CHG-093-C"}
    ):
        return ["invalid candidate inventory"]
    times = {x["stage"]: correlate.parse(x["timestamp"]) for x in rows}
    if any(correlate.parse(x["observed_at"]) > NOW for x in rows):
        return ["future evidence"]
    if correlate.parse(incident["onset"]) != times["onset"]:
        return ["onset mismatch"]
    match = [
        x
        for x in candidates
        if x["change_id"] == r["change_id"]
        and x["service_match"]
        and x["dependency_match"]
        and x["evidence_complete"]
    ]
    if (
        r["change_id"] != "CHG-093-A"
        or not match
        or match[0]["minutes_before_onset"]
        != (times["onset"] - times["deployment"]).total_seconds() / 60
    ):
        return ["change mismatch"]
    if (times["onset"] - times["deployment"]).total_seconds() <= 2 * offset:
        return ["uncertain ordering"]
    if (times["verified"] - times["service_ready"]).total_seconds() < 600:
        return ["stability window too short"]
    gaps = {
        "event_age_minutes": NOW - times["verified"],
        "rpo_minutes": times["onset"] - correlate.parse(r["recovered_through"]),
        "rto_minutes": times["service_ready"] - times["onset"],
    }
    if any(g.total_seconds() != 60 * e[k] for k, g in gaps.items()):
        return ["recovery timeline mismatch"]
    if (
        not isinstance(period, dict)
        or set(period)
        != {
            "service",
            "environment",
            "window",
            "total_requests",
            "failed_requests",
            "changes",
        }
        or period["window"] != "2026-09-19/2026-10-19"
        or any(period[k] != r[k] for k in ["environment", "service"])
    ):
        return ["period mismatch"]
    changes = period["changes"]
    errors, metrics = reliability.assess(
        changes, period["total_requests"], period["failed_requests"]
    )
    if errors or {c["change_id"] for c in changes} != {
        f"DEP-{i:02d}" for i in range(1, 51)
    }:
        return ["incomplete cohort"]
    if (
        sum(c["failed"] for c in changes) * 100
        != e["change_failure_rate_percent"] * len(changes)
        or metrics["error_budget_remaining"] < 0
    ):
        return ["reliability mismatch"]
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
    if any(e[k] != v for k, v in TARGET.items()) or any(
        e[k] != BINDING[k] for k in ["ticket", "artifact_digest"]
    ):
        errors.append("wrong target or release")
    for k, limit in LIMITS.items():
        field = k[4:]
        if type(e[field]) is not int or not 0 <= e[field] <= limit:
            errors.append(field + " invalid or above limit")
    if errors:
        return errors
    try:
        errors += inspect(e, root)
    except (OSError, ValueError, RecursionError, KeyError):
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
        print("PASS: synthetic incident claims only")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
