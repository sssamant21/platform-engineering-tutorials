"""Emit restricted metadata and SHA-256 from a local private state snapshot."""
import hashlib
import json
import sys
from pathlib import Path

import re

LINEAGE = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def invalid(value):
    raise ValueError("invalid constant")


def decode(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=invalid)


def parse(raw):
    state = decode(raw)
    if not isinstance(state, dict) or type(state.get("version")) is not int or state["version"] != 4:
        raise ValueError("expected v4 state")
    lineage = state.get("lineage")
    serial = state.get("serial")
    version = state.get("terraform_version")
    if not isinstance(lineage, str) or not LINEAGE.fullmatch(lineage):
        raise ValueError("invalid lineage")
    if type(serial) is not int or not 0 <= serial < 2**64:
        raise ValueError("invalid serial")
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("expected stable release")
    resources = state.get("resources")
    if not isinstance(resources, list) or not all(isinstance(r, dict) for r in resources):
        raise ValueError("invalid resource groups")
    return state


def inspect(path):
    raw = Path(path).read_bytes()
    state = parse(raw)
    resources = state["resources"]
    return {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "size_bytes": len(raw),
        "lineage": state.get("lineage"),
        "serial": state.get("serial"),
        "terraform_version": state.get("terraform_version"),
        "resource_count": len(resources),
    }

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python3 snapshot_manifest.py <private-state-json>", file=sys.stderr)
        raise SystemExit(1)
    try:
        print(json.dumps(inspect(sys.argv[1]), indent=2, sort_keys=True))
    except (OSError, ValueError, RecursionError) as exc:
        print("ERROR:", type(exc).__name__, file=sys.stderr)
        raise SystemExit(1)
