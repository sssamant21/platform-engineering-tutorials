"""Fail-closed change gate; outputs advice only and never mutates infra."""

FIELDS = set(
    [
        "environment",
        "risk",
        "destructive",
        "database",
        "telemetry_fresh",
        "approved",
        "slo_healthy",
        "critical_incident",
        "state_preserved",
        "run_id",
        "service",
        "ticket",
        "source_commit",
        "artifact_digest",
    ]
)


def decide(change, *, alert, budget_exhausted):
    if (
        not isinstance(change, dict)
        or set(change) != FIELDS
        or any(
            not isinstance(change[k], str) or not change[k].strip()
            for k in ("ticket", "run_id", "service", "artifact_digest", "source_commit")
        )
        or type(budget_exhausted) is not bool
        or alert not in ("OK", "PAGE", "TICKET")
    ):
        return "QUARANTINE"
    if change.get("environment") not in ("dev", "staging", "production") or change.get(
        "risk"
    ) not in ("low", "medium", "high", "critical"):
        return "QUARANTINE"
    for k in (
        "destructive",
        "database",
        "telemetry_fresh",
        "approved",
        "slo_healthy",
        "critical_incident",
        "state_preserved",
    ):
        if type(change.get(k)) is not bool:
            return "QUARANTINE"
    if (
        change["destructive"]
        or change["database"]
        or change["risk"] in ("high", "critical")
        or not change["telemetry_fresh"]
        or not change["state_preserved"]
    ):
        return "QUARANTINE"
    if (
        alert != "OK"
        or budget_exhausted
        or change["critical_incident"]
        or not change["slo_healthy"]
        or not change["approved"]
        or change["environment"] == "production"
        or change["risk"] == "medium"
    ):
        return "HOLD"
    return "PROCEED"
