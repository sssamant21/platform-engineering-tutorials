"""Synthetic FinOps optimization evidence contract; no provider APIs."""

import json, hashlib, sys
from fractions import Fraction
from datetime import datetime, timezone
from savings import estimate
from pathlib import Path

TARGET = {
    "environment": "offline-finops-optimization",
    "billing_account": "offline-099",
    "currency": "USD",
    "cost_basis": "amortized",
    "owner": "platform-sre",
    "repository": "sssamant21/platform-engineering-tutorials",
}
BOOL = (
    "forecast_complete",
    "backup_verified",
    "slo_healthy",
    "rpo_healthy",
    "rto_healthy",
    "rollback_tested",
)
SNAPSHOT = "sha256:f3c4e20724c3c66de426d8c4ab07f2c1ab28d43ee7647a8a09d9341987cd4346"
ROOT = Path(__file__).parent
NOW = datetime(2026, 10, 8, 4, tzinfo=timezone.utc)


def reject(x):
    raise ValueError("invalid JSON numeric literal")


def unique(items):
    d = dict(items)
    if len(d) != len(items):
        raise ValueError("duplicate key")
    return d


def read(path):
    return json.loads(
        Path(path).read_text(encoding="utf-8"),
        object_pairs_hook=unique,
        parse_float=reject,
        parse_constant=reject,
    )


def headroom(current, target, cpu, memory):
    """Uniform fleet, unchanged per-node size, linear load after losing one node."""
    if any(type(x) is not int for x in (current, target, cpu, memory)) or not (
        2 <= target <= current <= 10000 and 0 <= cpu <= 100 and 0 <= memory <= 100
    ):
        return None
    return 100 - Fraction(max(cpu, memory) * current, target - 1)


def validate(d, p, *, now=NOW):
    expected = dict(
        schema_version=1, target=TARGET, max_age_hours=48, minimum_headroom_pct=20
    )
    if (
        not isinstance(d, dict)
        or p != expected
        or any(type(p[k]) is not int for k in expected if k != "target")
    ):
        return ["invalid documents or policy"]
    errors = []
    try:
        raw = json.dumps(
            {k: v for k, v in d.items() if k != "source_digest"},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        if (
            d.get("source_digest") != SNAPSHOT
            or "sha256:" + hashlib.sha256(raw).hexdigest() != SNAPSHOT
        ):
            errors.append("snapshot mismatch")
        if (
            any(d[k] != v for k, v in TARGET.items())
            or d["workload"] != "staging"
            or d["resource_id"] != "offline-099-ec2"
        ):
            errors.append("scope")
        if any(d[k] is not True for k in BOOL):
            errors.append("failed reliability evidence")
        stamp = datetime.strptime(d["exported_at"], "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc
        )
        age = d["export_age_hours"]
        if (
            type(age) is not int
            or not 0 <= age <= 48
            or (now - stamp).total_seconds() != age * 3600
        ):
            errors.append("age")
        if not estimate(d["baseline_monthly_usd"], d["target_monthly_usd"]):
            errors.append("invalid amounts")
        spare = headroom(
            d["current_nodes"], d["target_nodes"], d["cpu_p99_pct"], d["memory_p99_pct"]
        )
        if (
            spare is None
            or spare < 20
            or type(d["headroom_pct"]) is not int
            or spare != d["headroom_pct"]
        ):
            errors.append("capacity")
    except (ValueError, KeyError, TypeError, RecursionError):
        errors.append("invalid evidence")
    return errors


def main():
    if len(sys.argv) != 3:
        return 2
    try:
        d, p = map(read, sys.argv[1:])
    except (OSError, ValueError, RecursionError):
        return 2
    errors = validate(d, p)
    for e in errors:
        print("REJECT", e)
    if not errors:
        print("PASS synthetic optimization evidence only")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
