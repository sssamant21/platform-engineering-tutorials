"""Review a sample registry independently. No entry authorizes a deployment."""

from datetime import datetime, timezone, timedelta
import re

SCOPE = dict(
    control_id="owner_tag",
    environment="staging",
    resource="db-lab",
    scope="db-lab",
    ticket="CHG-082",
)
FIELDS = set(SCOPE) | {
    "approver",
    "requester",
    "compensating_control",
    "reason",
    "expires_at",
}


def assess(items, now=None):
    if not isinstance(items, list):
        return ["exceptions must be a list"]
    if now is None:
        now = datetime.now(timezone.utc)
    if not isinstance(now, datetime) or now.utcoffset() is None:
        return ["invalid reference clock"]
    if len(items) > 1:
        return ["only one scoped exception supported"]
    errors = []
    for x in items:
        if (
            not isinstance(x, dict)
            or set(x) != FIELDS
            or any(not isinstance(v, str) or not v.strip() for v in x.values())
        ):
            return ["invalid registry fields"]
        if any(x[k] != v for k, v in SCOPE.items()):
            errors.append("scope mismatch")
        if x["approver"] != "security" or x["requester"] != "sre":
            errors.append("independent roles required")
        try:
            stamp = x["expires_at"]
            if not re.fullmatch(
                r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", stamp
            ):
                raise ValueError
            expiry = datetime.fromisoformat(stamp[:-1] + "+00:00")
            if not timedelta(0) < expiry - now <= timedelta(hours=24):
                errors.append("outside approval window")
        except ValueError:
            errors.append("invalid expiry")
    return errors
