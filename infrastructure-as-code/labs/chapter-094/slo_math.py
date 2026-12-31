"""Trailing request windows sharing the same end time and population."""

from fractions import Fraction

WINDOWS = ("5m", "30m", "1h", "6h", "3d")


def valid(n, b):
    return type(n) is int and type(b) is int and 0 <= b <= n <= 2**63 - 1 and n > 0


def calculate(total, bad, objective=0.999, windows=None):
    if not valid(total, bad):
        return ["invalid counts"], None
    if type(objective) not in (int, float) or not 0 < objective < 1:
        return ["invalid objective"], None
    fraction = 1 - Fraction(str(objective))
    allowed = total * fraction
    out = dict(
        availability=(total - bad) / total,
        allowed_bad=float(allowed),
        remaining_bad=float(allowed - bad),
        budget_consumed=float(bad / allowed),
        exhausted=bad >= allowed,
    )
    if windows is None:
        return [], out
    if not isinstance(windows, dict) or not windows or not set(windows) <= set(WINDOWS):
        return ["invalid windows"], None
    burns = {}
    good = failed = 0
    for name in WINDOWS:
        if name not in windows:
            continue
        pair = windows[name]
        if not isinstance(pair, (list, tuple)) or len(pair) != 2 or not valid(*pair):
            return ["invalid window counts"], None
        n, b = pair
        if not good <= n - b <= total - bad or not failed <= b <= bad:
            return ["inconsistent nested windows"], None
        good, failed = n - b, b
        burns[name] = float(Fraction(b, n) / fraction)
    out["burn_rates"] = burns
    return [], out
