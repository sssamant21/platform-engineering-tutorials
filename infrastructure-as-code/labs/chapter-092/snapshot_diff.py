"""Strict synthetic desired/state/actual comparison. No provider semantics."""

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


def assess(desired, managed, actual):
    if any(not isinstance(x, dict) for x in (desired, managed, actual)):
        return ["snapshots invalid"], None
    errors = []
    for label, snapshot in (
        ("desired", desired),
        ("managed", managed),
        ("actual", actual),
    ):
        try:
            if not valid(snapshot):
                errors.append(label + " invalid entry")
        except RecursionError:
            return ["snapshot depth invalid"], None
    if errors:
        return errors, None
    findings = []
    for resource in sorted(set(desired) | set(managed) | set(actual)):
        d = desired.get(resource)
        m = managed.get(resource)
        a = actual.get(resource)
        present = (resource in desired, resource in managed, resource in actual)
        if present == (True, True, True) and same(d, m) and same(m, a):
            continue
        if present == (False, False, True):
            kind = "unmanaged"
        elif present == (False, True, False):
            kind = "state_only"
        elif present == (True, False, False):
            kind = "desired_only"
        elif present == (True, True, False):
            kind = "missing_remote"
        elif present == (False, True, True):
            kind = "unowned_state"
        elif present == (True, False, True):
            kind = "unmanaged_desired"
        else:
            kind = "three_way_mismatch"
        findings.append(
            {
                "resource": resource,
                "kind": kind,
                "present": present,
                "desired_matches_state": present[0] and present[1] and same(d, m),
                "state_matches_actual": present[1] and present[2] and same(m, a),
                "desired_matches_actual": present[0] and present[2] and same(d, a),
            }
        )
    return [], findings
