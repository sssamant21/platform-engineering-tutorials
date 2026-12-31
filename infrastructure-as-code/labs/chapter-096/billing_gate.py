"""Offline synthetic cloud billing contract. No provider billing API calls."""

import json, re, sys, hashlib
from datetime import datetime, timezone

from pathlib import Path

TARGET = {
    "environment": "offline-finops-lab",
    "account": "offline-096",
    "repository": "sssamant21/platform-engineering-tutorials",
    "owner": "sre-dbre-lab",
    "usage_date": "2026-10-18",
}
TAGS = ["owner", "environment", "cost_center", "application", "managed_by"]
PROVIDERS = ("aws", "azure", "gcp")
BOUND_DIGEST = "sha256:bc9821ef6b397641885b1298fe3e47722ff9fb00553fa29c9c882414dbaf742b"
ROOT = Path(__file__).parent / "fixtures"
POLICY = dict(
    schema_version=1,
    target=TARGET,
    required_tags=TAGS,
    accepted_providers=list(PROVIDERS),
    currency="USD",
    cost_basis="amortized",
    max_export_age_hours=48,
    max_unallocated_percent=0,
    require_unique_lines=True,
)
EXPECTED = {"a1": "aws", "a2": "azure", "a3": "gcp"}
KEYS = set(
    "line_id provider account service resource_id usage_date currency cost_usd cost_basis export_id source_digest tags".split()
)
EXPECTED_TAGS = dict(
    owner={"platform-sre"},
    environment={"lab"},
    application={"training"},
    managed_by={"terraform"},
    cost_center={"data", "platform"},
)


def unique(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError("duplicate field")
        out[k] = v
    return out


def reject(v):
    raise ValueError("unexpected numeric literal")


def decode(raw):
    return json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=unique,
        parse_constant=reject,
        parse_float=reject,
    )


def read(path):
    return decode(Path(path).read_bytes())


def micros(value):
    """Nonnegative normalized USD with up to six decimal places."""
    if type(value) not in (int, str) or not re.fullmatch(
        r"(0|[1-9][0-9]{0,11})(?:\.[0-9]{1,6})?", str(value)
    ):
        raise ValueError("amount invalid")
    units, _, frac = str(value).partition(".")
    return int(units) * 1000000 + int(frac.ljust(6, "0"))


def center(tags):
    if not isinstance(tags, dict) or set(tags) != set(TAGS):
        return None
    if any(
        type(v) is not str or v.strip().lower() not in EXPECTED_TAGS[k]
        for k, v in tags.items()
    ):
        return None
    return tags["cost_center"].strip().lower()


def validate(doc, policy, *, diagnostic=False):
    if not isinstance(doc, dict) or not isinstance(policy, dict):
        return ["invalid document"]
    if (
        policy != POLICY
        or policy["require_unique_lines"] is not True
        or any(
            type(policy[k]) is not int
            for k in (
                "schema_version",
                "max_unallocated_percent",
                "max_export_age_hours",
            )
        )
    ):
        return ["policy baseline mismatch"]
    if (
        set(doc) != set(TARGET) | {"records", "schema_version", "export_age_hours"}
        or type(doc["schema_version"]) is not int
        or doc["schema_version"] != 1
    ):
        return ["schema mismatch"]
    errors = []
    if any(doc[k] != v for k, v in TARGET.items()):
        errors.append("wrong scope")
    age = doc["export_age_hours"]
    if type(age) is not int or not 0 <= age <= 48:
        errors.append("export stale")
    rows = doc["records"]
    if not isinstance(rows, list) or not rows:
        return ["records invalid"]
    seen = set()
    for i, row in enumerate(rows):
        if not isinstance(row, dict) or set(row) - {"tags"} != KEYS - {"tags"}:
            errors.append("row schema invalid")
            continue
        key = row["line_id"]
        if (
            not isinstance(key, str)
            or key in seen
            or key not in EXPECTED
            or EXPECTED[key] != row["provider"]
        ):
            errors.append("invalid line identity")
        else:
            seen.add(key)
        if (
            any(row[k] != TARGET[k] for k in ("account", "usage_date"))
            or row["export_id"] != "EXPORT-096"
            or row["source_digest"] != BOUND_DIGEST
        ):
            errors.append("source mismatch")
        if row["currency"] != "USD" or row["cost_basis"] != "amortized":
            errors.append("currency or basis mismatch")
        if any(
            not isinstance(row[k], str) or not row[k].strip()
            for k in ("service", "resource_id")
        ):
            errors.append("metadata invalid")
        try:
            micros(row["cost_usd"])
        except ValueError:
            errors.append("invalid amount")
        if diagnostic is not True and not center(row.get("tags")):
            errors.append(f"unallocated line {i}")
    if seen != set(EXPECTED):
        errors.append("incomplete inventory")
    return errors


def verify(doc, policy, source=ROOT / "source.json"):
    errors = validate(doc, policy)
    if errors:
        return errors
    try:
        raw = source.read_bytes()
        if "sha256:" + hashlib.sha256(raw).hexdigest() != BOUND_DIGEST:
            return ["source bytes changed"]
        original = decode(raw)
        now = datetime(2026, 10, 19, 4, tzinfo=timezone.utc)
        stamp = datetime.fromisoformat(original["exported_at"].replace("Z", "+00:00"))
        if (now - stamp).total_seconds() != doc["export_age_hours"] * 3600:
            return ["export age mismatch"]
        stripped = [
            {k: v for k, v in row.items() if k != "source_digest"}
            for row in doc["records"]
        ]
        if sorted(stripped, key=lambda r: r["line_id"]) != original["records"]:
            return ["source reconciliation failed"]
    except (OSError, ValueError, RecursionError):
        return ["source unavailable"]
    return []


def main():
    if len(sys.argv) != 3:
        return 2
    try:
        doc, policy = [read(x) for x in sys.argv[1:]]
    except (OSError, ValueError, RecursionError) as exc:
        print("INVALID", type(exc).__name__)
        return 2
    errors = verify(doc, policy)
    for err in errors:
        print("REJECT", err)
    if not errors:
        print("PASS synthetic export only")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
