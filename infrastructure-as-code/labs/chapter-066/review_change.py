"""Read only the synthetic, single-page Chapter 066 response subset."""

from pathlib import Path
import sys
from template_gate import parse

PREFIX = "arn:aws:cloudformation:us-east-1:111122223333:"
STACK = "chapter066-offline"
STACK_ID = PREFIX + "stack/" + STACK + "/aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
NAME = "create-demo"
CHANGE_ID = PREFIX + "changeSet/" + NAME + "/11111111-2222-4333-8444-555555555555"
FIELDS = {
    "StackId",
    "StackName",
    "ChangeSetId",
    "ChangeSetName",
    "CreationTime",
    "Status",
    "ExecutionStatus",
    "Parameters",
    "Capabilities",
    "IncludeNestedStacks",
    "Changes",
}


def review(doc):
    if not isinstance(doc, dict) or set(doc) != FIELDS:
        return ["incomplete, paginated or unsupported response"]
    issues = []
    if doc["StackName"] != STACK or doc["StackId"] != STACK_ID:
        issues.append("stack identity")
    if doc["ChangeSetName"] != NAME or doc["ChangeSetId"] != CHANGE_ID:
        issues.append("change set identity")
    if doc["CreationTime"] != "2026-01-01T12:00:00Z":
        issues.append("fixture timestamp")
    if doc["Status"] != "CREATE_COMPLETE" or doc["ExecutionStatus"] != "AVAILABLE":
        issues.append("status")
    if doc["Parameters"] != [dict(ParameterKey="Environment", ParameterValue="lab")]:
        issues.append("parameter scope")
    if doc["Capabilities"] != [] or doc["IncludeNestedStacks"] is not False:
        issues.append("capabilities or nested scope")
    changes = doc["Changes"]
    if not isinstance(changes, list) or len(changes) != 1:
        return issues + ["expected one resource action"]
    change = changes[0]
    if (
        not isinstance(change, dict)
        or set(change) != {"Type", "ResourceChange"}
        or change["Type"] != "Resource"
    ):
        return issues + ["unsupported change"]
    resource = change["ResourceChange"]
    if not isinstance(resource, dict):
        return issues + ["invalid resource"]
    if resource.get("Replacement") in ("True", "Conditional"):
        issues.append("possible replacement")
    if resource.get("ResourceType") == "AWS::RDS::DBInstance":
        issues.append("DBRE review required")
    if resource != dict(
        Action="Add",
        LogicalResourceId="DemoParameter",
        ResourceType="AWS::SSM::Parameter",
    ):
        issues.append("outside single-add exercise")
    return issues


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(2)
    try:
        issues = review(parse(Path(sys.argv[1]).read_text(encoding="utf-8")))
    except (OSError, ValueError, RecursionError):
        raise SystemExit(2)
    print(
        "HOLD " + ", ".join(issues) if issues else "PASS synthetic create example only"
    )
    raise SystemExit(int(bool(issues)))
