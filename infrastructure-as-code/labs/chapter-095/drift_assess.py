"""Three-way synthetic drift; missing inventory cannot certify health."""

import math


def valid(v):
    if isinstance(v, dict):
        return all(
            type(k) is str and k and k == k.strip() and valid(x) for k, x in v.items()
        )
    if isinstance(v, list):
        return all(valid(x) for x in v)
    return (
        v is None
        or type(v) in (int, bool, str)
        or (type(v) is float and math.isfinite(v))
    )


def same(a, b):
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def assess(desired, managed, actual, complete=True):
    if complete is not True or any(
        not isinstance(x, dict) for x in (desired, managed, actual)
    ):
        return ["inventory incomplete or snapshots invalid"], None
    if not all(valid(x) for x in [desired, managed, actual]):
        return ["invalid snapshot"], None
    findings = []
    for name in sorted(set(desired) | set(managed) | set(actual)):
        d = name in desired
        m = name in managed
        a = name in actual
        if (
            d
            and m
            and a
            and same(desired[name], managed[name])
            and same(managed[name], actual[name])
        ):
            continue
        if a and not d and not m:
            kind = "unmanaged"
        elif d and m and not a:
            kind = "missing_remote"
        elif m and not d and not a:
            kind = "state_only"
        elif d and not m and not a:
            kind = "desired_only"
        else:
            kind = "mismatch"
        findings.append({"resource": name, "kind": kind})
    return [], findings
