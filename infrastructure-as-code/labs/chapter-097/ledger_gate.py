"""Synthetic cost ledger validation; no native cloud or financial settlement."""

import json, re, sys, hashlib
from datetime import datetime, timezone
from pathlib import Path

TARGET = {
    "environment": "offline-chargeback-lab",
    "billing_account": "offline-097",
    "usage_month": "2026-09",
    "currency": "USD",
    "cost_basis": "amortized",
    "repository": "sssamant21/platform-engineering-tutorials",
}
KINDS = ("direct", "shared", "unallocated")
TAGS = ("owner", "cost_center", "application")
ROOT = Path(__file__).parent / "fixtures"
DIGEST = "sha256:acfbb9c4d03df6ac5e52273fa3535ffbbcda6777788b24f3c0e59e6ac06624b2"
POLICY = {
    "schema_version": 1,
    "target": {
        "environment": "offline-chargeback-lab",
        "billing_account": "offline-097",
        "usage_month": "2026-09",
        "currency": "USD",
        "cost_basis": "amortized",
        "repository": "sssamant21/platform-engineering-tutorials",
    },
    "accepted_kinds": ["direct", "shared", "unallocated"],
    "required_tags": ["owner", "cost_center", "application"],
    "max_export_age_hours": 72,
    "require_unique_lines": True,
}
KEYS = set(
    [
        "line_id",
        "kind",
        "cents",
        "provider",
        "billing_account",
        "usage_month",
        "currency",
        "cost_basis",
        "export_id",
        "source_digest",
        "tags",
        "weights",
    ]
)
EXPECTED = {"compute-a": "direct", "shared-k8s": "shared", "unknown": "unallocated"}
CENTERS = {"payments", "analytics"}


def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError("duplicate key")
        obj[k] = v
    return obj


def reject(value):
    raise ValueError("integer required")


def decode(raw):
    return json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=unique,
        parse_constant=reject,
        parse_float=reject,
    )


def read(path):
    return decode(Path(path).read_bytes())


def validate(doc, policy, *, source=ROOT / "source.json"):
    if not isinstance(doc, dict) or not isinstance(policy, dict):
        return ["document invalid"]
    if (
        policy != POLICY
        or policy["require_unique_lines"] is not True
        or any(
            type(policy[k]) is not int
            for k in ("schema_version", "max_export_age_hours")
        )
    ):
        return ["policy mismatch"]
    if (
        set(doc) != set(TARGET) | {"schema_version", "records", "export_age_hours"}
        or type(doc["schema_version"]) is not int
        or doc["schema_version"] != 1
    ):
        return ["schema mismatch"]
    if any(doc[k] != v for k, v in TARGET.items()):
        return ["scope mismatch"]
    age = doc["export_age_hours"]
    if type(age) is not int or not 0 <= age <= 72:
        return ["invalid age"]
    rows = doc["records"]
    if not isinstance(rows, list) or len(rows) != len(EXPECTED):
        return ["incomplete or duplicate records"]
    seen = set()
    for r in rows:
        if not isinstance(r, dict) or set(r) != KEYS:
            return ["row schema"]
        lid = r["line_id"]
        if (
            not isinstance(lid, str)
            or lid in seen
            or lid not in EXPECTED
            or EXPECTED[lid] != r["kind"]
        ):
            return ["line identity"]
        seen.add(lid)
        if type(r["cents"]) is not int or not 0 <= r["cents"] <= 2**63 - 1:
            return ["invalid cents"]
        if r["source_digest"] != DIGEST:
            return ["source digest mismatch"]
        t = r["tags"]
        if (
            not isinstance(t, dict)
            or set(t) != set(TAGS)
            or any(
                not isinstance(v, str) or not re.fullmatch("[a-z][a-z0-9_-]*", v)
                for v in t.values()
            )
        ):
            return ["tags"]
        w = r["weights"]
        if not isinstance(w, dict):
            return ["weights"]
        if r["kind"] == "shared":
            if set(w) != CENTERS or any(
                type(v) is not int or v <= 0 for v in w.values()
            ):
                return ["shared weights"]
        elif w:
            return ["nonshared weights"]
    try:
        raw = source.read_bytes()
        if "sha256:" + hashlib.sha256(raw).hexdigest() != DIGEST:
            return ["source bytes changed"]
        manifest = decode(raw)
        stamp = datetime.fromisoformat(manifest["exported_at"].replace("Z", "+00:00"))
        if (
            datetime(2026, 10, 1, 4, tzinfo=timezone.utc) - stamp
        ).total_seconds() != 3600 * age:
            return ["age mismatch"]
        stripped = [{k: v for k, v in r.items() if k != "source_digest"} for r in rows]
        if sorted(stripped, key=lambda r: r["line_id"]) != manifest["records"]:
            return ["source or allocation inputs changed"]
    except (OSError, ValueError, RecursionError):
        return ["source unavailable"]
    return []


def main():
    if len(sys.argv) != 3:
        return 2
    try:
        d, p = [read(x) for x in sys.argv[1:]]
    except (OSError, ValueError, RecursionError) as e:
        print("INVALID", type(e).__name__)
        return 2
    errors = validate(d, p)
    for e in errors:
        print("REJECT", e)
    if not errors:
        print("PASS synthetic ledger only")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
