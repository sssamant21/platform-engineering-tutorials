"""Synthetic evidence only. No connection to a database or monitoring service."""

import sys
from datetime import datetime, timezone
from pathlib import Path
from capstone_gate import parse

FLAGS = (
    "wal_continuous",
    "writer_fenced",
    "integrity_verified",
    "client_verified",
    "telemetry_complete",
)
FIELDS = ("recovered_through", "interruption", "service_verified")
COUNTS = ("monthly_eligible", "monthly_failed", "recent_eligible", "recent_failed")


def assess(data):
    if (
        not isinstance(data, dict)
        or set(data) != {"scenario", *FIELDS, *FLAGS, *COUNTS}
        or data["scenario"] != "synthetic-postgresql"
    ):
        raise ValueError("wrong exercise schema")
    if any(data[k] is not True for k in FLAGS):
        raise ValueError(
            "missing integrity, fencing, client, telemetry or WAL evidence"
        )
    if any(type(data[k]) is not int for k in COUNTS):
        raise ValueError("counts must be integers")
    total, bad, recent, errors = (data[k] for k in COUNTS)
    if not (
        0 < recent <= total
        and 0 <= bad <= total
        and 0 <= errors <= min(bad, recent)
        and recent - errors <= total - bad
    ):
        raise ValueError("recent observations must be a nonempty subset of the month")
    if any(not isinstance(data[k], str) for k in FIELDS):
        raise ValueError("UTC timestamps required")
    point, start, end = (
        datetime.strptime(data[k], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        for k in FIELDS
    )
    if not point <= start < end:
        raise ValueError("invalid recovery timeline")
    loss = int((start - point).total_seconds())
    outage = int((end - start).total_seconds())
    # A 99.9% request SLO permits one failed request per thousand.
    remaining = total // 1000 - bad
    issues = []
    if loss > 900:
        issues.append("RPO exceeded")
    if outage > 3600:
        issues.append("RTO exceeded")
    if remaining < 0:
        issues.append("availability missed")
    return {
        "gap_seconds": loss,
        "outage_seconds": outage,
        "remaining_failures": remaining,
        "burn_rate": 1000 * errors / recent,
        "misses": issues,
    }


def main(args):
    if len(args) > 1:
        print("Usage: python3 recovery.py [fixture.json]", file=sys.stderr)
        return 2
    path = Path(args[0]) if args else Path(__file__).parent / "fixtures/recovery.json"
    try:
        result = assess(parse(path.read_bytes()))
    except (OSError, ValueError, RecursionError):
        print("Invalid recovery evidence. Check the file, UTC timeline, counts and required flags.", file=sys.stderr)
        return 2
    print("Synthetic recovery and request SLO", result)
    return int(bool(result["misses"]))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
