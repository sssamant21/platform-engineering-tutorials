"""Check the two-region AWS production exercise against a reviewed baseline."""
import json
import re
import sys
from pathlib import Path

# This fixed exercise deliberately allows a single source and constraint.
# Change the baseline and tests together when teaching another profile.
BASELINE = {
    "allowed_sources": ["hashicorp/aws"],
    "allowed_environments": ["prod"],
    "constraint": "~> 5.0",
    "default_region": "us-east-1",
    "dr_region": "us-west-2",
    "identity_ref": "oidc://ci/platform-prod",
    "require_prod_ticket": True,
}


def unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj


def validate(manifest, policy):
    if not isinstance(manifest, dict) or not isinstance(policy, dict):
        return ["manifest and policy must be objects"]
    if policy != BASELINE or policy.get("require_prod_ticket") is not True:
        return ["policy differs from reviewed AWS exercise"]
    errors = []
    if set(manifest) != {"environment", "owner", "change_ticket", "providers"}:
        errors.append("missing or unexpected manifest fields")
    if manifest.get("environment") not in policy["allowed_environments"]:
        errors.append("expected production environment")
    owner = manifest.get("owner")
    if not isinstance(owner, str) or not re.fullmatch("[a-z][a-z0-9-]{0,62}", owner):
        errors.append("expected a team slug")
    ticket = manifest.get("change_ticket")
    if not isinstance(ticket, str) or not re.fullmatch("CHG-DEMO-[0-9]{3}", ticket):
        errors.append("expected a fictional change ticket")
    providers = manifest.get("providers")
    if not isinstance(providers, list) or len(providers) != 2:
        return errors + ["expected exactly two configurations"]
    seen = set()
    for i, item in enumerate(providers):
        if not isinstance(item, dict) or set(item) != {"source", "constraint", "alias", "region", "identity_ref"}:
            errors.append(f"entry {i} has missing or unapproved fields")
            continue
        alias = item["alias"]
        if alias not in (None, "dr"):
            errors.append(f"entry {i} has invalid alias")
            continue
        if alias in seen:
            errors.append("duplicate alias")
        seen.add(alias)
        if item["source"] not in policy["allowed_sources"]:
            errors.append(f"entry {i} has unapproved source")
        if item["constraint"] != policy["constraint"]:
            errors.append(f"entry {i} requires the approved root constraint")
        if item["region"] != policy["default_region" if alias is None else "dr_region"]:
            errors.append(f"entry {i} has wrong region")
        if item["identity_ref"] != policy["identity_ref"]:
            errors.append(f"entry {i} has unexpected identity reference")
    if seen != {None, "dr"}:
        errors.append("default and dr configurations required")
    return errors


def main(argv):
    if len(argv) != 3:
        return 2
    try:
        args = [json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)
                for path in argv[1:]]
    except (OSError, ValueError, RecursionError):
        print("ERROR reading JSON", file=sys.stderr)
        return 2
    errors = validate(*args)
    for error in errors:
        print("DENY", error)
    if errors:
        return 1
    print("PASS fictional AWS manifest only")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
