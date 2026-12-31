"""Reconcile synthetic single-page SDK responses for one lab rollout."""

from pathlib import Path
import sys
import json
from stackset_gate import MATRIX, parse

STACKSET_ID = "chapter067-offline:aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
TARGETS = {(a, r) for a in MATRIX["accounts"] for r in MATRIX["regions"]}


def reconcile(doc, expected_id):
    if not isinstance(doc, dict) or set(doc) != {"operation", "results", "instances"}:
        return ["invalid evidence bundle"]
    envelope = doc["operation"]
    if (
        not isinstance(envelope, dict)
        or set(envelope) != {"StackSetOperation"}
        or not isinstance(envelope["StackSetOperation"], dict)
    ):
        return ["invalid operation"]
    op = envelope["StackSetOperation"]
    issues = []
    # The offline contract accepts only the reviewed projection of SDK fields.
    if set(op) != {"StackSetId", "OperationId", "Action", "Status",
                   "OperationPreferences", "StatusDetails"}:
        issues.append("unreviewed operation fields")
    if (
        not isinstance(expected_id, str)
        or not expected_id.strip()
        or op.get("OperationId") != expected_id
        or op.get("StackSetId") != STACKSET_ID
    ):
        issues.append("operation identity mismatch")
    if op.get("Action") != "UPDATE" or op.get("Status") != "SUCCEEDED":
        issues.append("update incomplete")
    if json.dumps(op.get("OperationPreferences"), sort_keys=True) != json.dumps(
        MATRIX["preferences"], sort_keys=True
    ):
        issues.append("unapproved operation preferences")
    details = op.get("StatusDetails")
    if (
        not isinstance(details, dict)
        or set(details) != {"FailedStackInstancesCount"}
        or type(details.get("FailedStackInstancesCount")) is not int
        or details["FailedStackInstancesCount"] != 0
    ):
        issues.append("failed instance count missing or nonzero")
    for label in ("results", "instances"):
        page = doc[label]
        if (
            not isinstance(page, dict)
            or set(page) != {"Summaries"}
            or not isinstance(page["Summaries"], list)
        ):
            issues.append(label + " incomplete or paginated")
            continue
        seen = set()
        for row in page["Summaries"]:
            if not isinstance(row, dict) or not all(
                isinstance(row.get(k), str) for k in ("Account", "Region")
            ):
                issues.append(label + " malformed row")
                continue
            fields = {"Account", "Region", "OrganizationalUnitId", "Status"}
            if label == "instances":
                fields.update({"StackSetId", "StackId", "LastOperationId",
                               "StackInstanceStatus", "DriftStatus"})
            if set(row) != fields:
                issues.append(label + " unsupported summary fields")
            key = (row["Account"], row["Region"])
            if key not in TARGETS or key in seen:
                issues.append(label + " unexpected or duplicate target")
                continue
            seen.add(key)
            pair = "/".join(key)
            if row.get("OrganizationalUnitId") != MATRIX["ou_id"]:
                issues.append(pair + " wrong OU")
            if label == "results":
                if row.get("Status") != "SUCCEEDED":
                    issues.append(pair + " operation unsuccessful")
                continue
            if (
                row.get("StackSetId") != STACKSET_ID
                or row.get("LastOperationId") != expected_id
            ):
                issues.append(pair + " stale or unrelated instance")
            arn = f"arn:aws:cloudformation:{key[1]}:{key[0]}:stack/StackSet-chapter067-offline-demo/11111111-2222-4333-8444-555555555555"
            if row.get("StackId") != arn:
                issues.append(pair + " stack identity mismatch")
            if row.get("Status") != "CURRENT" or row.get("StackInstanceStatus") != {
                "DetailedStatus": "SUCCEEDED"
            }:
                issues.append(pair + " instance not current and successful")
            if row.get("DriftStatus") not in ("NOT_CHECKED", "IN_SYNC"):
                issues.append(pair + " drift requires review")
        for missing in sorted(TARGETS - seen):
            issues.append(label + " missing " + "/".join(missing))
    return issues


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(2)
    try:
        issues = reconcile(
            parse(Path(sys.argv[1]).read_text(encoding="utf-8")), sys.argv[2]
        )
    except (ValueError, OSError, RecursionError):
        raise SystemExit(2)
    print(
        "HOLD " + ", ".join(issues)
        if issues
        else "PASS four synthetic rollout targets. Drift and application health require separate evidence."
    )
    raise SystemExit(int(bool(issues)))
