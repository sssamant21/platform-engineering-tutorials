"""Synthetic integration test report schema; not native evidence verification."""

REQUIRED = {
    "terraform",
    "terratest",
    "molecule",
    "kubernetes",
    "gitops",
    "database_restore",
}


def assess(e):
    if not isinstance(e, dict):
        return ["report invalid"]
    errors = []
    if set(e) != {
        "layers",
        "native_assertions",
        "negative_tests",
        "skipped_critical",
        "cleanup_signed_off",
        "run_id",
        "artifact_digest",
        "results",
    }:
        return ["invalid report fields"]
    if (
        e["run_id"] != "iac087-run-0001"
        or not isinstance(e["artifact_digest"], str)
        or not isinstance(e["results"], dict)
        or set(e["results"]) != REQUIRED
    ):
        return ["invalid report identity or results"]
    for layer, row in e["results"].items():
        if (
            not isinstance(row, dict)
            or set(row) != {"test_id", "passed"}
            or row["test_id"] != e["run_id"] + "-" + layer
            or row["passed"] is not True
        ):
            errors.append("invalid result " + layer)
    layers = e.get("layers")
    if (
        not isinstance(layers, list)
        or not all(isinstance(x, str) for x in layers)
        or set(layers) != REQUIRED
        or len(layers) != len(REQUIRED)
    ):
        errors.append("missing layers")
    for k, minv in (("native_assertions", 5), ("negative_tests", 10)):
        v = e.get(k)
        if type(v) is not int or v < minv:
            errors.append(k + " insufficient")
    if type(e.get("skipped_critical")) is not int or e["skipped_critical"] != 0:
        errors.append("critical skipped")
    if e.get("cleanup_signed_off") is not True:
        errors.append("cleanup approval missing")
    return errors
