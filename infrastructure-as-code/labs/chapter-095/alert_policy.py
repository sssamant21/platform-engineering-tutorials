"""A 99.9% SLO. Missing unrelated windows cannot mask a confirmed page."""

from slo_assess import WINDOWS


def classify(burns, counts, fresh=True, min_requests=100):
    if (
        fresh is not True
        or not isinstance(burns, dict)
        or not isinstance(counts, dict)
        or type(min_requests) is not int
        or min_requests <= 0
    ):
        return "UNKNOWN"
    if (set(burns) | set(counts)) - set(WINDOWS):
        return "UNKNOWN"

    def usable(k):
        v = burns.get(k)
        n = counts.get(k)
        return (
            type(v) in (int, float)
            and 0 <= v <= 1000
            and type(n) is int
            and min_requests <= n <= 2**63 - 1
        )

    def both(a, b, limit):
        return usable(a) and usable(b) and burns[a] >= limit and burns[b] >= limit

    if both("5m", "1h", 14.4) or both("30m", "6h", 6):
        return "PAGE"
    if not all(map(usable, WINDOWS)):
        return "UNKNOWN"
    if both("6h", "3d", 1):
        return "TICKET"
    return "OK"
