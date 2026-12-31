"""Check one illustrative exception. No deployment authority is granted."""

SCOPE = dict(
    control_id="IAC-004",
    resource="test/account-001",
    owner="sre",
    approver="security",
    ticket="CHG-088-LAB",
)


def assess(e, now_day=100):
    if not isinstance(e, dict) or type(now_day) is not int or now_day < 0:
        return ["exception invalid"]
    if set(e) != set(SCOPE) | {
        "reason",
        "compensating_control",
        "issued_day",
        "expiry_day",
        "approved",
    }:
        return ["exception fields invalid"]
    errors = []
    if any(e[k] != v for k, v in SCOPE.items()):
        errors.append("scope or reviewer invalid")
    for k in ("reason", "compensating_control"):
        if not isinstance(e[k], str) or not e[k].strip():
            errors.append(k + " missing")
    start, end = e["issued_day"], e["expiry_day"]
    if (
        type(start) is not int
        or type(end) is not int
        or not 0 <= start <= now_day < end
        or end - start > 30
    ):
        errors.append("expired or invalid lifetime")
    if e["approved"] is not True:
        errors.append("approval missing")
    return errors
