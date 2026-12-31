"""Synthetic layer evidence, not a test runner."""

REQUIRED = {
    "static",
    "unit",
    "policy",
    "terratest",
    "molecule",
    "cloud",
    "kubernetes",
    "gitops",
    "drift",
    "db_restore",
    "audit",
}


def assess(report):
    if not isinstance(report, dict) or set(report) != {
        "run_id",
        "artifact_digest",
        "layers",
        "test_ids",
        "results",
        "negative_tests",
        "skipped_critical",
        "negative_policy_tests",
        "db_restore_claimed",
    }:
        return ["report invalid"]
    layers = report["layers"]
    ids = report["test_ids"]
    results = report["results"]
    if (
        not isinstance(layers, list)
        or not all(isinstance(k, str) for k in layers)
        or set(layers) != REQUIRED
        or len(layers) != len(REQUIRED)
    ):
        return ["layers incomplete"]
    if (
        not isinstance(ids, list)
        or not all(isinstance(x, str) and x and x.strip() == x for x in ids)
        or len(ids) != len(set(ids))
    ):
        return ["test IDs invalid"]
    if not isinstance(results, dict) or set(results) != set(ids):
        return ["result IDs mismatch"]
    seen = set()
    for result in results.values():
        if (
            not isinstance(result, dict)
            or set(result) != {"layer", "passed"}
            or result["passed"] is not True
            or not isinstance(result["layer"], str)
        ):
            return ["incomplete or failed result"]
        seen.add(result["layer"])
    if seen != REQUIRED:
        return ["result coverage mismatch"]
    if type(report["negative_tests"]) is not int or report["negative_tests"] < 10:
        return ["negative suite insufficient"]
    if type(report["skipped_critical"]) is not int or report["skipped_critical"] != 0:
        return ["critical skipped"]
    if (
        report["negative_policy_tests"] is not True
        or report["db_restore_claimed"] is not True
    ):
        return ["required result absent"]
    return []
