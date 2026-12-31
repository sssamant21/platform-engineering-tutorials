"""Synthetic test quality data. Timestamps are whole exercise hours."""

REQUIRED = {
    "format",
    "static",
    "unit",
    "policy",
    "plan",
    "integration",
    "restore",
    "canary",
}
FIELDS = {
    "layers",
    "negative_cases",
    "skipped_critical",
    "max_age_hours",
    "unit_tests",
    "results",
    "artifact_digest",
    "source_commit",
}


def assess(e, now=100):
    if not isinstance(e, dict) or set(e) != FIELDS or type(now) is not int or now < 0:
        return ["matrix invalid"]
    layers = e["layers"]
    if (
        not isinstance(layers, list)
        or not all(isinstance(x, str) for x in layers)
        or set(layers) != REQUIRED
        or len(layers) != len(REQUIRED)
    ):
        return ["layers incomplete"]
    r = e["results"]
    if not isinstance(r, dict) or set(r) != REQUIRED:
        return ["results incomplete"]
    ages = []
    for layer in sorted(REQUIRED):
        row = r[layer]
        if (
            not isinstance(row, dict)
            or set(row) != {"passed", "completed_hour"}
            or row["passed"] is not True
        ):
            return ["missing or failed " + layer]
        t = row["completed_hour"]
        if type(t) is not int or not 0 <= t <= now:
            return ["invalid completion hour"]
        ages.append(now - t)
    if any(
        type(e[k]) is not int
        for k in ("unit_tests", "negative_cases", "skipped_critical", "max_age_hours")
    ):
        return ["invalid counts"]
    errors = []
    if e["unit_tests"] < 20 or not 10 <= e["negative_cases"] <= e["unit_tests"]:
        errors.append("test totals invalid")
    if e["skipped_critical"] != 0:
        errors.append("critical tests skipped")
    if max(ages) > 24 or e["max_age_hours"] != max(ages):
        errors.append("evidence stale or inconsistent")
    return errors
