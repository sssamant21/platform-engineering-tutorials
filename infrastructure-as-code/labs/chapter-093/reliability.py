"""Request-based error budget and unique change failure rate."""

from fractions import Fraction
from correlate import label


def assess(changes, total_requests, failed_requests, objective=0.999):
    if not isinstance(changes, list) or not changes:
        return ["changes invalid"], None
    ids = set()
    failed = 0
    for c in changes:
        if (
            not isinstance(c, dict)
            or set(c) != {"change_id", "failed"}
            or not label(c["change_id"])
            or c["change_id"] in ids
            or type(c.get("failed")) is not bool
        ):
            return ["change invalid or duplicate"], None
        ids.add(c["change_id"])
        failed += int(c["failed"])
    if (
        type(total_requests) is not int
        or not 0 < total_requests <= 2**63 - 1
        or type(failed_requests) is not int
        or not 0 <= failed_requests <= total_requests
    ):
        return ["requests invalid"], None
    if type(objective) not in (int, float) or not 0 < objective < 1:
        return ["objective invalid"], None
    allowed = total_requests * (1 - Fraction(str(objective)))
    return [], {
        "change_failure_rate": failed / len(changes),
        "availability": (total_requests - failed_requests) / total_requests,
        "error_budget_allowed": float(allowed),
        "error_budget_remaining": float(allowed - failed_requests),
        "error_budget_consumed": float(failed_requests / allowed),
    }
