"""Deterministic lab encoding. The caller must supply a trusted checkpoint."""

import hashlib, json


def digest(payload):
    return hashlib.sha256(
        json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()


def link(payload, previous):
    body = dict(previous_digest=previous, payload=payload)
    return dict(body, digest=digest(body))


def assess(entries, *, expected_head, expected_count):
    if (
        not isinstance(entries, list)
        or not entries
        or type(expected_count) is not int
        or len(entries) != expected_count
    ):
        return ["chain length invalid"]
    previous = "GENESIS"
    for entry in entries:
        if (
            not isinstance(entry, dict)
            or set(entry) != {"payload", "digest", "previous_digest"}
            or not isinstance(entry["payload"], dict)
        ):
            return ["invalid entry"]
        try:
            actual = link(entry["payload"], previous)
        except (ValueError, TypeError, RecursionError):
            return ["invalid payload"]
        if entry != actual:
            return ["entry or link mismatch"]
        previous = actual["digest"]
    return [] if previous == expected_head else ["checkpoint mismatch"]
