"""Synthetic cost/lease checks; not billing or cloud inventory."""


def assess(e, now=130):
    if not isinstance(e, dict):
        return ["budget evidence invalid"]
    errors = []
    if set(e) != {
        "environment",
        "owner",
        "run_id",
        "lease_minutes",
        "cost_usd",
        "orphaned_resources",
        "cleanup_verified",
        "inventory_complete",
        "remaining_ids",
        "start_minute",
        "expires_minute",
    }:
        return ["budget fields invalid"]
    start, end, ttl = e["start_minute"], e["expires_minute"], e["lease_minutes"]
    if (
        not all(type(x) is int for x in (start, end, ttl, now))
        or not 0 <= start <= now < end
        or end - start != ttl
    ):
        errors.append("lease invalid or expired")
    if e["inventory_complete"] is not True or e["remaining_ids"] != []:
        errors.append("inventory incomplete or nonempty")
    for k, expected in (
        ("environment", "ephemeral-lab"),
        ("owner", "sre-lab"),
        ("run_id", "iac087-run-0001"),
    ):
        if e.get(k) != expected:
            errors.append(k + " mismatch")
    for k, limit in (("cost_usd", 25), ("lease_minutes", 120)):
        v = e.get(k)
        if type(v) not in (int, float) or not 0 <= v <= limit:
            errors.append(k + " over limit")
    if type(e.get("orphaned_resources")) is not int or e["orphaned_resources"] != 0:
        errors.append("orphans")
    if e.get("cleanup_verified") is not True:
        errors.append("cleanup not verified")
    return errors
