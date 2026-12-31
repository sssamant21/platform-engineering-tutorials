"""Local review simulation. The review record must come from a trusted channel in CI."""

import re
from hashlib import sha256
from pathlib import Path
from orchestration_gate import parse, same

POLICY = {
    "scope": "chapter-059-local-only",
    "environments": ["dev", "staging"],
    "unit": "database",
    "required_event": "reviewed_commit",
    "allow_cloud_credentials": False,
    "require_approval": True,
    "max_age_seconds": 900,
    "terragrunt": "0.93.8",
    "opentofu": "1.11.5",
}


def policy():
    return parse(
        (Path(__file__).parent / "examples/ci-policy.yaml.example").read_bytes()
    )


def digest(data):
    return sha256(data).hexdigest()


SOURCES = (
    "environment.hcl",
    "network/main.tf",
    "network/terragrunt.hcl",
    "database/main.tf",
    "database/terragrunt.hcl",
    "database/backend.tf",
    "network/backend.tf",
    "root.hcl",
)


def evidence(group, state):
    inputs = {
        p: digest(((group.parent if p == "root.hcl" else group) / p).read_bytes())
        for p in SOURCES
    }
    # Include any unexpected automatically loaded configuration in the
    # inventory so that the fixed lab policy rejects even a fresh review.
    for unit in ("database", "network"):
        for f in (group / unit).iterdir():
            if f.name.endswith((".tf", ".tofu", ".tf.json", ".tofu.json",
                                ".tfvars", ".tfvars.json", ".hcl")):
                inputs[unit + "/" + f.name] = digest(f.read_bytes())
    db = state / "database/terraform.tfstate"
    return {
        "environment": group.name,
        "unit": "database",
        "source": inputs,
        "backend": str(db.resolve()),
        "state": digest(db.read_bytes()) if db.exists() else None,
        "upstream": digest((state / "network/terraform.tfstate").read_bytes()),
        "plan": digest((group / "database/unit.tfplan").read_bytes()),
        "terragrunt": "0.93.8",
        "opentofu": "1.11.5",
    }


def permit(rules, review, current, now, *, state_root):
    if (
        not same(rules, POLICY)
        or not isinstance(review, dict)
        or not isinstance(current, dict)
    ):
        return False
    if set(review) != {"evidence", "approved", "event", "cloud_credentials", "issued"}:
        return False
    issued = review["issued"]
    if (
        type(issued) is not int
        or type(now) is not int
        or not 0 <= now - issued < rules["max_age_seconds"]
    ):
        return False
    if (
        review["approved"] is not True
        or review["event"] != rules["required_event"]
        or review["cloud_credentials"] is not False
    ):
        return False
    if current.get("environment") not in rules["environments"] or any(
        current.get(k) != rules[k] for k in ("unit", "terragrunt", "opentofu")
    ):
        return False
    if (
        set(current)
        != {
            "environment",
            "unit",
            "source",
            "backend",
            "state",
            "upstream",
            "plan",
            "terragrunt",
            "opentofu",
        }
        or current["state"] is not None
    ):
        return False
    # The caller supplies the isolated root independently of both records.
    expected = state_root / current["environment"] / "database" / "terraform.tfstate"
    if not state_root.is_absolute() or current["backend"] != str(expected):
        return False
    sources = current["source"]
    if not isinstance(sources, dict) or set(sources) != set(SOURCES):
        return False
    for value in (current["plan"], current["upstream"], *sources.values()):
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            return False
    return same(review["evidence"], current)
