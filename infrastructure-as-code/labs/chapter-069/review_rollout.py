"""Reconcile ordered synthetic results. No Azure operations."""

from pathlib import Path
import sys
from deployment_gate import PLAN, parse


def review(rows):
    if not isinstance(rows, list):
        return "invalid evidence"
    for i, target in enumerate(PLAN["targets"]):
        stage = target["stage"]
        if i >= len(rows):
            return stage + " missing"
        expected = dict(
            **target,
            tenant="offline-sandbox",
            operation="run069-" + stage,
            preview="Reviewed",
            provisioning="Succeeded",
            health="Passed"
        )
        row = rows[i]
        if not isinstance(row, dict) or row != expected:
            if len(rows) > i + 1:
                return stage + " rejected and later activity detected"
            if isinstance(row, dict) and row.get("provisioning") == "Failed":
                return stage + " provisioning failed, preserve partial state"
            if isinstance(row, dict) and row.get("health") == "Failed":
                return stage + " health failed, freeze promotion"
            return stage + " scope, identity or evidence mismatch"
    if len(rows) != len(PLAN["targets"]):
        return "unexpected activity"
    return ""


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(2)
    try:
        reason = review(parse(Path(sys.argv[1]).read_text()))
    except (OSError, ValueError, RecursionError):
        raise SystemExit(2)
    print("HOLD " + reason if reason else "PASS two synthetic targets")
    raise SystemExit(int(bool(reason)))
