"""Shared normalized preview contract. No live plan ingestion."""

from pathlib import Path

ARTIFACT = Path(__file__).parent / "examples/opa-input.json"
ALLOWED = (["create"], ["update"], ["read"], ["no-op"])


def allowed(x):
    return (
        isinstance(x, dict)
        and len(x) == 6
        and x.get("environment") == "staging"
        and x.get("source_signed") is True
        and x.get("plan_digest_verified") is True
        and x.get("state_encrypted") is True
        and type(x.get("destructive_changes")) in (int, float)
        and x["destructive_changes"] == 0
        and isinstance(x.get("actions"), list)
        and len(x["actions"]) > 0
        and all(a in ALLOWED for a in x["actions"])
    )


def decision(raw):
    """Require exactly one OPA expression with a Boolean value."""
    import json

    try:
        [row] = json.loads(raw)["result"]
        [expression] = row["expressions"]
        value = expression["value"]
    except (ValueError, KeyError, TypeError, RecursionError):
        return None
    return value if type(value) is bool else None


if __name__ == "__main__":
    import sys

    result = decision(sys.stdin.read())
    if result is None:
        sys.exit(2)
    print("true" if result else "false")
