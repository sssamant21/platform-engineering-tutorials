"""Order and health checks for synthetic release records only."""

import sys
from pathlib import Path
from multicloud_gate import PLAN, parse


def reason(row, target):
    fields = {
        "target",
        "operation",
        "preview",
        "status",
        "seconds",
        "requests",
        "errors",
        "p99_ms",
    }
    if not isinstance(row, dict) or set(row) != fields or row["target"] != target:
        return "wrong target or missing evidence"
    if row["operation"] != "mc070-" + target["stage"] or row["preview"] != "reviewed":
        return "operation or preview mismatch"
    if row["status"] != "succeeded":
        return "provisioning incomplete"
    seconds, total, errors, p99 = (
        row[k] for k in ("seconds", "requests", "errors", "p99_ms")
    )
    if (
        not all(type(n) is int for n in (seconds, total, errors, p99))
        or seconds != 300
        or total < 1000
        or not 0 <= errors <= total
        or p99 <= 0
    ):
        return "insufficient or invalid telemetry"
    if 1000 * errors > total:
        return "error rate above 0.1%"
    if p99 > 250:
        return "p99 above 250 ms"
    return ""


def review(rows):
    if not isinstance(rows, list):
        return "invalid release records"
    for i, target in enumerate(PLAN["targets"]):
        if i >= len(rows):
            return target["stage"] + " missing"
        issue = reason(rows[i], target)
        if issue:
            later = " / later activity after required stop" if i + 1 < len(rows) else ""
            return target["stage"] + " / " + issue + later
    return "unexpected activity" if len(rows) != len(PLAN["targets"]) else ""


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(2)
    try:
        issue = review(parse(Path(sys.argv[1]).read_text()))
    except (OSError, ValueError, RecursionError):
        raise SystemExit(2)
    print(
        "HOLD " + issue if issue else "PASS three simulated targets and health windows"
    )
    raise SystemExit(int(bool(issue)))
