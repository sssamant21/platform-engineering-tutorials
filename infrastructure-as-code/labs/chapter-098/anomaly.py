"""Both the increase and the multiple must clear their thresholds."""

from billing_gate import amount


def classify(
    current, baseline, complete=True, fresh=True, ratio="1.5", absolute_usd="20"
):
    if complete is not True or fresh is not True:
        return "UNKNOWN"
    try:
        c, b, r, m = map(amount, (current, baseline, ratio, absolute_usd))
    except ValueError:
        return "UNKNOWN"
    if b <= 0 or r <= 1 or m <= 0:
        return "UNKNOWN"
    return compare(c, b, r, m)


def compare(c, b, r, m):
    if b <= 0:
        return "UNKNOWN"
    return "REVIEW" if c - b >= m and c >= r * b else "OK"
