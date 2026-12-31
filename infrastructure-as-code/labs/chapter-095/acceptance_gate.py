"""Synthetic capstone evidence gate. NOT production acceptance."""

import json, sys
import drift_assess, incident_assess, slo_assess, remediation_assess, alert_policy
from pathlib import Path

TARGET = {
    "environment": "offline-capstone-lab",
    "cloud_account": "offline",
    "kube_context": "offline-kind",
    "repository": "sssamant21/platform-engineering-tutorials",
    "source_commit": "0123456789abcdef",
    "owner": "sre-dbre-lab",
}
CONTROLS = [
    "source_approved",
    "protected_branch",
    "immutable_plan",
    "target_verified",
    "state_version_preserved",
    "read_only_inventory",
    "inventory_complete",
    "inventory_fresh",
    "aws_audit_healthy",
    "azure_audit_healthy",
    "gcp_audit_healthy",
    "otel_collector_healthy",
    "prometheus_scrape_fresh",
    "metrics_cardinality_bounded",
    "logs_redacted",
    "traces_redacted",
    "gitops_revision_verified",
    "drift_three_way_reviewed",
    "change_ticket_verified",
    "incident_timeline_utc",
    "alternative_causes_reviewed",
    "sli_denominator_valid",
    "error_budget_verified",
    "multi_window_alerts_verified",
    "paging_delivery_verified",
    "incident_commander_assigned",
    "no_auto_destroy",
    "rollback_approved",
    "dbre_backup_verified",
    "dbre_restore_rehearsed",
    "rpo_accepted",
    "rto_accepted",
    "application_slo_healthy",
    "data_integrity_verified",
    "audit_evidence_retained",
    "cleanup_zero_orphans",
]
LIMITS = {
    "max_critical_findings": 0,
    "max_destructive_actions": 0,
    "max_missing_evidence": 0,
    "max_inventory_age_minutes": 15,
    "max_telemetry_age_minutes": 5,
    "max_error_budget_consumed_percent": 100,
    "max_rpo_minutes": 15,
    "max_rto_minutes": 60,
    "max_orphan_resources": 0,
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
    "run_id": "run-095",
    "service": "payments",
    "environment": "staging",
    "ticket": "CHG-095-LAB",
    "source_commit": "0123456789abcdef",
    "artifact_digest": "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
}
BASELINE = {"app": {"replicas": 2}, "db": {"class": "small"}}
STAGES = [
    "deployment",
    "onset",
    "page_sent",
    "page_received",
    "data_verified",
    "service_ready",
    "verified",
]
utc = incident_assess.utc
NOW = utc("2026-10-19T20:42:00Z")


def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError("duplicate key")
        obj[k] = v
    return obj


def reject(value):
    raise ValueError("integer required")


def read(path):
    return json.loads(
        Path(path).read_bytes().decode("utf-8"),
        object_pairs_hook=unique,
        parse_constant=reject,
        parse_float=reject,
    )


def record(root, name):
    r = read(root / (name + ".json"))
    if (
        not isinstance(r, dict)
        or set(r) != {"subject", "data"}
        or r["subject"] != BINDING
        or not isinstance(r["data"], dict)
    ):
        raise ValueError("wrong subject")
    return r["data"]


def inspect(e, root):
    before, after, incident, recovery, o, change = [
        record(root, n)
        for n in [
            "drift",
            "rescan",
            "incident",
            "recovery",
            "observations",
            "change-safe",
        ]
    ]
    if set(before) != {"desired", "managed", "actual"} or set(after) != set(before) | {
        "complete"
    }:
        return ["snapshot schema"]
    if not all(drift_assess.same(x["desired"], BASELINE) for x in (before, after)):
        return ["baseline mismatch"]
    expected = [
        {"resource": "db", "kind": "mismatch"},
        {"resource": "rogue", "kind": "unmanaged"},
    ]
    if drift_assess.assess(**before) != ([], expected) or drift_assess.assess(
        **after
    ) != ([], []):
        return ["unresolved or missing drift evidence"]
    if set(incident) != {"incident", "changes"}:
        return ["incident schema"]
    errors, ranked = incident_assess.candidates(**incident)
    if (
        errors
        or [x["change_id"] for x in ranked] != ["CHG-095-A"]
        or {x["change_id"] for x in incident["changes"]} != {"CHG-095-A", "CHG-095-B"}
    ):
        return ["incident scope"]
    primary = next(x for x in incident["changes"] if x["change_id"] == "CHG-095-A")
    if not primary["evidence_complete"] or any(
        incident["incident"][k] != BINDING[k] for k in ("service", "environment")
    ):
        return ["candidate incomplete"]
    flags = {"integrity_verified", "application_probe", "alternative_reviewed"}
    if (
        set(recovery) != flags | {"receiver", "events", "recovered_through"}
        or any(recovery[k] is not True for k in flags)
        or recovery["receiver"] != "oncall"
    ):
        return ["recovery unverified"]
    events = recovery["events"]
    if (
        incident_assess.assess(events)
        or [x.get("stage") for x in events] != STAGES
        or any(x["change_id"] != "CHG-095-A" for x in events)
    ):
        return ["timeline invalid"]
    t = {x["stage"]: utc(x["timestamp"]) for x in events}
    if (
        t["onset"] != utc(incident["incident"]["onset"])
        or t["deployment"] != utc(primary["timestamp"])
        or t["onset"] <= t["deployment"]
    ):
        return ["incident time mismatch"]
    if (t["page_received"] - t["page_sent"]).total_seconds() > 300 or (
        t["verified"] - t["service_ready"]
    ).total_seconds() < 600:
        return ["late page or insufficient stability"]
    if (
        set(o)
        != {
            "inventory",
            "telemetry",
            "total",
            "bad",
            "windows",
            "orphan_ids",
            "cleanup_complete",
            "access_revoked",
        }
        or o["orphan_ids"] != []
        or o["cleanup_complete"] is not True
        or o["access_revoked"] is not True
    ):
        return ["cleanup incomplete"]
    if min(utc(o["inventory"]), utc(o["telemetry"])) < t["verified"]:
        return ["observations predate verification"]
    gaps = dict(
        inventory_age_minutes=NOW - utc(o["inventory"]),
        telemetry_age_minutes=NOW - utc(o["telemetry"]),
        rpo_minutes=t["onset"] - utc(recovery["recovered_through"]),
        rto_minutes=t["service_ready"] - t["onset"],
    )
    if any(v.total_seconds() != 60 * e[k] for k, v in gaps.items()):
        return ["observation mismatch"]
    w = o["windows"]
    errors, m = slo_assess.assess(o["total"], o["bad"], windows=w)
    if errors or not isinstance(w, dict) or set(w) != set(slo_assess.WINDOWS):
        return ["incomplete SLO evidence"]
    if (
        o["bad"] * 100000 != o["total"] * e["error_budget_consumed_percent"]
        or m["exhausted"]
    ):
        return ["budget mismatch or exhausted"]
    if alert_policy.classify(m["burn_rates"], {k: v[0] for k, v in w.items()}) != "OK":
        return ["alert or insufficient data"]
    if (
        change.get("environment") != BINDING["environment"]
        or remediation_assess.decide(change) != "PROPOSAL_ONLY"
    ):
        return ["change blocked"]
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
        errors.append("wrong release or target")
    for k, limit in LIMITS.items():
        field = k[4:]
        if type(e[field]) is not int or not 0 <= e[field] <= limit:
            errors.append(field + " invalid or exceeds limit")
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
        print("PASS: synthetic capstone claims only")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
