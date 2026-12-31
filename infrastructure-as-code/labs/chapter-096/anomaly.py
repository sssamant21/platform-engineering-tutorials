"""Synthetic spend anomaly review. Never triggers live alerts."""

from math import isfinite
from fractions import Fraction


def classify(
    current, baseline, complete=True, fresh=True, minimum_usd=10, threshold_ratio=1.5
):
    if complete is not True or fresh is not True:
        return "UNKNOWN"
    for v in (current, baseline, minimum_usd, threshold_ratio):
        if (
            type(v) not in (int, float)
            or (type(v) is float and not isfinite(v))
            or v > 10**15
        ):
            return "UNKNOWN"
    if current < 0 or baseline <= 0 or minimum_usd <= 0 or threshold_ratio <= 1:
        return "UNKNOWN"
    if current < minimum_usd:
        return "OK"
    return (
        "REVIEW"
        if Fraction(str(current))
        >= Fraction(str(baseline)) * Fraction(str(threshold_ratio))
        else "OK"
    )
