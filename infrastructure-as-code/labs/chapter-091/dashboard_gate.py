"""Synthetic dashboard coverage; no Grafana API calls."""

REQUIRED = {"pipeline", "state", "policy", "drift", "gitops", "dbre", "slo", "audit"}


def assess(report):
    if not isinstance(report, dict):
        return ["dashboard invalid"]
    errors = []
    panels = report.get("panels")
    if (
        not isinstance(panels, list)
        or not all(isinstance(v, str) for v in panels)
        or set(panels) != REQUIRED
        or len(panels) != len(REQUIRED)
    ):
        errors.append("panels incomplete")
    for k in ("owner", "runbook"):
        if not isinstance(report.get(k), str) or not report[k].strip():
            errors.append(k + " missing")
    age = report.get("freshness_minutes")
    if type(age) not in (int, float) or not 0 <= age <= 5:
        errors.append("dashboard stale")
    if report.get("unknown_when_missing") is not True:
        errors.append("missing telemetry incorrectly healthy")
    if set(report) != {
        "panels",
        "owner",
        "runbook",
        "freshness_minutes",
        "unknown_when_missing",
        "environment",
        "ticket",
        "artifact_digest",
        "source_commit",
        "panel_minutes",
        "evaluated_minute",
    }:
        errors.append("unexpected dashboard schema")
    if report.get("runbook") != "runbook.md" or report.get("owner") != "sre-dbre":
        errors.append("routing mismatch")
    times = report.get("panel_minutes")
    now = report.get("evaluated_minute")
    if (
        type(now) is not int
        or now != 100
        or not isinstance(times, dict)
        or set(times) != REQUIRED
        or any(type(v) is not int or not 0 <= now - v <= 5 for v in times.values())
        or now - min(times.values()) != age
    ):
        errors.append("panel missing, inconsistent or stale")
    return errors
