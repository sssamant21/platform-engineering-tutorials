"""Synthetic change correlation; no cryptographic or audit verification."""

import re


def assess(change):
    if not isinstance(change, dict):
        return ["change invalid"]
    if set(change) != set(
        [
            "ticket",
            "commit",
            "approved_commit",
            "actor",
            "approved_actor",
            "policy_version",
            "approved_policy_version",
            "time_skew_minutes",
            "exception_valid",
            "environment",
            "artifact_digest",
            "source_commit",
            "scan_id",
            "event_minute",
            "approval_minute",
            "expires",
            "reviewer",
        ]
    ):
        return ["change schema invalid"]
    errors = []
    if not isinstance(change.get("ticket"), str) or not re.fullmatch(
        r"CHG-[0-9]{3,}-[A-Z0-9-]+", change["ticket"]
    ):
        errors.append("ticket invalid")
    for k in ("commit", "approved_commit"):
        v = change.get(k)
        if not isinstance(v, str) or not re.fullmatch(r"[0-9a-f]{16,64}", v):
            errors.append(k + " invalid")
    if change.get("commit") != change.get("approved_commit"):
        errors.append("commit mismatch")
    if (
        change.get("actor") != change.get("approved_actor")
        or not isinstance(change.get("actor"), str)
        or not change["actor"]
    ):
        errors.append("actor mismatch")
    if (
        change.get("policy_version") != change.get("approved_policy_version")
        or not isinstance(change.get("policy_version"), str)
        or not change["policy_version"]
    ):
        errors.append("policy mismatch")
    skew = change.get("time_skew_minutes")
    if type(skew) not in (int, float) or not 0 <= skew <= 15:
        errors.append("time skew invalid")
    if change.get("exception_valid") is not True:
        errors.append("exception invalid")
    if any(
        type(change[k]) is not int
        for k in ["approval_minute", "event_minute", "expires", "time_skew_minutes"]
    ):
        return ["invalid minutes"]
    if (
        not 0
        <= change["approval_minute"]
        <= change["event_minute"]
        <= 100
        < change["expires"]
        or change["event_minute"] - change["approval_minute"] != skew
    ):
        errors.append("approval window mismatch")
    if (
        change["actor"] != "sre-lab"
        or change["reviewer"] != "security-lab"
        or change["policy_version"] != "v1"
        or change["commit"] != change["source_commit"]
    ):
        errors.append("approval mismatch")
    return errors
