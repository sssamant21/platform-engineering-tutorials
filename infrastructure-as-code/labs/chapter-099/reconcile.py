"""Compare normalized signed deltas only after scope and service checks."""

from amounts import amount


def classify(predicted_savings, realized_savings, complete=True, tolerance_usd="10"):
    if complete is not True:
        return "UNKNOWN"
    try:
        p, r, t = map(amount, (predicted_savings, realized_savings, tolerance_usd))
    except ValueError:
        return "UNKNOWN"
    if t < 0:
        return "UNKNOWN"
    if (p > 0) != (r > 0) or (p < 0) != (r < 0):
        return "REVIEW"
    return "RECONCILED" if abs(p - r) <= t else "REVIEW"
