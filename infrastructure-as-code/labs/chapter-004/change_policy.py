"""Local educational change gate; not a production Terraform plan parser."""
import json
import re
import sys
from pathlib import Path

ALLOWED_ACTIONS = {"create", "update", "delete", "replace", "no-op"}
ALLOWED_ENVIRONMENTS = {"lab", "staging", "prod"}

def validate_change(change):
    errors = []
    if not isinstance(change, dict):
        return ["Change request must be an object"]
    for field in ("ticket", "environment", "commit_sha", "owner", "rollback_plan", "verification"):
        if not isinstance(change.get(field), str) or not change[field].strip():
            errors.append(f"Missing or invalid {field}")
    env = change.get("environment")
    if not isinstance(env, str) or env not in ALLOWED_ENVIRONMENTS:
        errors.append("Unsupported environment")
    sha = change.get("commit_sha", "")
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{7,40}", sha):
        errors.append("commit_sha must be a 7-40 character hexadecimal Git SHA")
    actions = change.get("actions")
    if not isinstance(actions, list) or not actions or any(not isinstance(a, str) or a not in ALLOWED_ACTIONS for a in actions):
        errors.append("actions must be a nonempty list of known actions")
        actions = []
    approvals = change.get("approvals")
    if not isinstance(approvals, list) or any(not isinstance(a, str) or not a.strip() for a in approvals):
        errors.append("approvals must be a list of strings")
        approvals = []
    if env == "staging" and "platform-reviewer" not in approvals:
        errors.append("Staging platform reviewer approval required")
    if env == "prod" and "production-owner" not in approvals:
        errors.append("Production owner approval required")
    if env == "prod" and any(a in {"delete", "replace"} for a in actions):
        if "destructive-change" not in approvals:
            errors.append("Destructive production change approval required")
    return errors

def unique_fields(pairs):
    fields = {}
    for name, value in pairs:
        if name in fields:
            raise ValueError("duplicate field")
        fields[name] = value
    return fields


def main(argv):
    if len(argv) != 2:
        print("Usage: python3 change_policy.py change_request.json")
        return 1
    try:
        request = json.loads(Path(argv[1]).read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    except (OSError, ValueError, RecursionError):
        print("DENIED: unreadable or invalid JSON request")
        return 1
    errors = validate_change(request)
    if errors:
        for error in errors:
            print(f"DENIED: {error}")
        return 1
    print("PASS: sample checks only. No deployment authorized.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
