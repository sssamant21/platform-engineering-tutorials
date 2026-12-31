"""Synthetic closed-day contract. No provider API or wall clock."""

import json, re, sys
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).parent / "fixtures"
TARGET = dict(
    environment="offline-finops-forecast",
    billing_account="offline-098",
    currency="USD",
    cost_basis="amortized",
    owner="platform-sre",
    repository="sssamant21/platform-engineering-tutorials",
)
POLICY = dict(
    schema_version=1,
    target=TARGET,
    max_export_age_hours=48,
    min_days=7,
    max_days=31,
    thresholds=[50, 80, 100],
)
NOW = datetime(2026, 10, 8, 4, tzinfo=timezone.utc)


def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError("duplicate key")
        obj[k] = v
    return obj


def reject(x):
    raise ValueError("unsupported number")


def read(path):
    return json.loads(
        Path(path).read_text(encoding="utf-8"),
        object_pairs_hook=unique,
        parse_constant=reject,
        parse_float=reject,
    )


def amount(v):
    if type(v) not in (str, int, float, Decimal) or not re.fullmatch(
        r"(0|[1-9][0-9]{0,11})(?:\.[0-9]{1,6})?", str(v)
    ):
        raise ValueError("unsupported decimal")
    return Fraction(str(v))


def money(n):
    """Round nonnegative dollars half up for display only."""
    if n < 0:
        raise ValueError("negative amount")
    cents = int(n * 100 + Fraction(1, 2))
    return f"{cents//100}.{cents%100:02d}"


def validate(d, p, *, now=NOW):
    if not isinstance(d, dict) or not isinstance(p, dict):
        return ["invalid documents"]
    if (
        p != POLICY
        or any(
            type(p[k]) is not int
            for k in ("schema_version", "max_export_age_hours", "min_days", "max_days")
        )
        or any(type(v) is not int for v in p["thresholds"])
    ):
        return ["policy mismatch"]
    if (
        set(d)
        != set(TARGET) | {"schema_version", "days", "exported_at", "export_age_hours"}
        or type(d["schema_version"]) is not int
        or d["schema_version"] != 1
    ):
        return ["schema mismatch"]
    if any(d[k] != v for k, v in TARGET.items()):
        return ["wrong scope"]
    if not isinstance(now, datetime) or now.utcoffset() != timedelta(0):
        return ["UTC clock required"]
    age = d["export_age_hours"]
    try:
        stamp = datetime.strptime(d["exported_at"], "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc
        )
    except (ValueError, TypeError):
        return ["invalid timestamp"]
    if (
        type(age) is not int
        or not 0 <= age <= 48
        or (now - stamp).total_seconds() != age * 3600
    ):
        return ["stale or inconsistent age"]
    rows = d["days"]
    if not isinstance(rows, list) or not 7 <= len(rows) <= 31:
        return ["day count"]
    cutoff = now.date() - timedelta(days=1)
    if stamp.date() != now.date() or cutoff.day != len(rows):
        return ["latest closed day missing or partial"]
    for i, r in enumerate(rows, 1):
        if not isinstance(r, dict) or set(r) != {
            "day",
            "cost_usd",
            "source_id",
            "owner",
            "complete",
        }:
            return ["invalid row"]
        if (
            r["complete"] is not True
            or r["day"] != cutoff.replace(day=i).isoformat()
            or r["source_id"] != f"CUR-098-{i}"
            or r["owner"] != TARGET["owner"]
        ):
            return ["day or source mismatch"]
        try:
            if type(r["cost_usd"]) not in (str, int):
                return ["invalid export amount"]
            amount(r["cost_usd"])
        except ValueError:
            return ["invalid cost"]
    return []


def main():
    if len(sys.argv) != 3:
        return 2
    try:
        d, p = [read(x) for x in sys.argv[1:]]
    except (OSError, ValueError, RecursionError) as exc:
        print("INVALID", type(exc).__name__)
        return 2
    errors = validate(d, p)
    for e in errors:
        print("REJECT", e)
    if not errors:
        print("PASS synthetic billing only")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
