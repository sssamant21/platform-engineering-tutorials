"""Request-based SLO arithmetic; no real metric ingestion."""

from fractions import Fraction


def assess(total, errors, objective=0.999, window_total=None, window_errors=None):
    if (
        type(total) is not int
        or not 0 < total <= 2**63 - 1
        or type(errors) is not int
        or not 0 <= errors <= total
    ):
        return ["invalid request counts"], None
    if type(objective) not in (int, float) or not 0 < objective < 1:
        return ["invalid objective"], None
    fraction = 1 - Fraction(str(objective))
    allowed = total * fraction
    result = {
        "availability": (total - errors) / total,
        "allowed_errors": float(allowed),
        "remaining_errors": float(allowed - errors),
        "budget_consumed": float(errors / allowed),
    }
    if window_total is not None or window_errors is not None:
        if (
            type(window_total) is not int
            or not 0 < window_total <= 2**63 - 1
            or type(window_errors) is not int
            or not 0 <= window_errors <= window_total
        ):
            return ["invalid short window"], None
        if window_errors > errors or window_total - window_errors > total - errors:
            return ["window outside period"], None
        result["burn_rate"] = float(Fraction(window_errors, window_total) / fraction)
    return [], result
