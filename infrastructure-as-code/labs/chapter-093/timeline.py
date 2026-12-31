"""Validate this exercise's ordered UTC incident record."""

from correlate import parse, label

STAGES = (
    "deployment",
    "onset",
    "detected",
    "mitigated",
    "data_verified",
    "service_ready",
    "verified",
)


def assess(events):
    if not isinstance(events, list) or len(events) != len(STAGES):
        return ["incomplete timeline"]
    seen = set()
    previous = None
    for stage, row in zip(STAGES, events):
        if (
            not isinstance(row, dict)
            or set(row)
            != {
                "event_id",
                "change_id",
                "timestamp",
                "observed_at",
                "stage",
                "incident_id",
                "environment",
                "service",
            }
            or not all(map(label, row.values()))
        ):
            return ["invalid event"]
        if row["stage"] != stage or row["event_id"] in seen:
            return ["duplicate or incorrect stage"]
        seen.add(row["event_id"])
        if any(
            row[k] != events[0][k]
            for k in ["incident_id", "change_id", "environment", "service"]
        ):
            return ["mixed incident"]
        try:
            stamp = parse(row["timestamp"])
            observed = parse(row["observed_at"])
        except ValueError:
            return ["invalid UTC timestamp"]
        if previous is not None and stamp < previous:
            return ["out of order"]
        if not 0 <= (observed - stamp).total_seconds() <= 120:
            return ["invalid ingestion delay"]
        previous = stamp
    return []
