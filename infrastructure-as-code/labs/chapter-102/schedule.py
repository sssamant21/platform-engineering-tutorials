"""Event-time simulation with discrete capture slots and a fixed copy delay."""


def worst_gap(interval, delay, missed=0):
    if (
        any(type(n) is not int or n < 0 for n in (interval, delay, missed))
        or not interval
    ):
        raise ValueError("invalid schedule")
    return interval * (1 + missed) + delay


if __name__ == "__main__":
    for skipped in [0, 1]:
        gap = worst_gap(15, 10, skipped)
        print(
            "missed",
            skipped,
            "gap bound in minutes",
            gap,
            "within 30 minutes",
            gap <= 30,
        )


def reconcile_slots(expected, observed):
    """Plan work from a reconciled inventory of due slots. No external calls."""
    if (
        type(expected) is not list
        or not expected
        or any(type(k) is not str or not k.strip() for k in expected)
        or len(set(expected)) != len(expected)
        or type(observed) is not dict
        or set(observed) - set(expected)
    ):
        raise ValueError("ambiguous schedule")
    actions = {
        "PENDING": "POLL",
        "COPYING": "POLL",
        "FAILED": "REVIEW_RETRY",
        "PARTIAL": "QUARANTINE",
        "COMPLETE": "VERIFY_DESTINATION",
    }
    result = {}
    for key in expected:
        if key not in observed:
            result[key] = "CHECK_PROVIDER"
        elif type(observed[key]) is not str or observed[key] not in actions:
            raise ValueError("unknown job state")
        else:
            result[key] = actions[observed[key]]
    return result
