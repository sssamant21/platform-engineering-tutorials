"""Evaluate actual and projected full-period dollars independently."""

from billing_gate import amount

LEVELS = ("OK", "NOTICE", "WATCH", "BREACH")


def level(value, limit):
    return LEVELS[sum(100 * value >= pct * limit for pct in (50, 80, 100))]


def evaluate(actual, forecast, budget, thresholds=(50, 80, 100)):
    if (
        type(thresholds) not in (tuple, list)
        or list(thresholds) != [50, 80, 100]
        or any(type(x) is not int for x in thresholds)
    ):
        return None
    try:
        a, f, b = map(amount, (actual, forecast, budget))
    except ValueError:
        return None
    if not b:
        return None
    return dict(actual=level(a, b), projected=level(f, b), highest=level(max(a, f), b))


def classify(actual, forecast, budget, thresholds=(50, 80, 100)):
    result = evaluate(actual, forecast, budget, thresholds)
    return result["highest"] if result else "UNKNOWN"
