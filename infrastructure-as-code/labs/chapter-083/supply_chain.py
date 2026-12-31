"""Synthetic records. Byte comparisons cannot establish signer identity."""

import hashlib, json
from datetime import datetime, timezone, timedelta
from pathlib import Path

NOW = datetime(2026, 10, 19, tzinfo=timezone.utc)
ROOT = Path(__file__).parent / "fixtures"


def assess(e, now=NOW, root=ROOT):
    if not isinstance(e, dict) or set(e) != {
        "source_commit",
        "builder_id",
        "artifact_digest",
        "sbom_digest",
        "provenance_digest",
    }:
        return ["attestation invalid"]
    if (
        e["builder_id"] != "offline-trusted-builder"
        or e["source_commit"] != "0123456789abcdef0123456789abcdef01234567"
    ):
        return ["unexpected build"]
    if not isinstance(now, datetime) or now.utcoffset() is None:
        return ["invalid clock"]
    for name in ("artifact", "sbom", "provenance"):
        try:
            raw = (root / (name + ".json")).read_bytes()
            if e[name + "_digest"] != "sha256:" + hashlib.sha256(raw).hexdigest():
                return [name + " digest mismatch"]
            obj = json.loads(raw)
            if (
                not isinstance(obj, dict)
                or (json.dumps(obj, indent=2) + "\n").encode() != raw
            ):
                return ["unexpected fixture encoding"]
            if name == "artifact" and obj != {"component": "demo", "version": "1.0"}:
                return ["unexpected component"]
            if name == "provenance" and obj != {
                k: v for k, v in e.items() if k != "provenance_digest"
            }:
                return ["provenance mismatch"]
            if name == "sbom":
                if (
                    set(obj) != {"subject", "components", "generated_at"}
                    or obj["subject"] != e["artifact_digest"]
                    or obj["components"] != ["demo@1.0"]
                ):
                    return ["inventory mismatch"]
                created = datetime.strptime(
                    obj["generated_at"], "%Y-%m-%dT%H:%M:%SZ"
                ).replace(tzinfo=timezone.utc)
                if not timedelta(0) <= now - created <= timedelta(hours=24):
                    return ["SBOM outside window"]
        except (OSError, ValueError, TypeError, RecursionError):
            return ["invalid " + name]
    return []
