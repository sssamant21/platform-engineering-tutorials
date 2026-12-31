"""Read-only IaC readiness gate, using only Python stdlib."""
import json
import os
import re
import sys
from pathlib import Path

EXCLUDED = {".terraform", ".git", "__pycache__", ".venv"}

def validate(data):
    if not isinstance(data, dict):
        return ["manifest must be object"]
    errors = []
    if data.get("engine") not in ("terraform", "tofu"):
        errors.append("invalid engine")
    if not isinstance(data.get("cli_version"), str) or not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", data["cli_version"]):
        errors.append("cli_version must be exact")
    if not isinstance(data.get("ci_image"), str) or not re.fullmatch(r"[^@\s]+@sha256:[a-f0-9]{64}", data["ci_image"]):
        errors.append("ci_image must be immutable digest")
    stacks = data.get("stacks")
    if not isinstance(stacks, list) or not stacks:
        return errors + ["stacks must be nonempty list"]
    ids, backends, identities = set(), set(), set()
    for i, s in enumerate(stacks):
        p = f"stacks[{i}]"
        if not isinstance(s, dict):
            errors.append(f"{p}: invalid stack")
            continue
        for field in ("id", "service", "owner", "cost_center", "backend_key", "ci_identity"):
            if not isinstance(s.get(field), str) or not s[field].strip():
                errors.append(f"{p}: missing {field}")
        if s.get("cloud") not in ("aws", "azure", "gcp"):
            errors.append(f"{p}: invalid cloud")
        if s.get("environment") not in ("dev", "staging", "prod"):
            errors.append(f"{p}: invalid environment")
        for field, seen in (("id", ids), ("backend_key", backends), ("ci_identity", identities)):
            value = s.get(field)
            if isinstance(value, str):
                if value in seen:
                    errors.append(f"{p}: duplicate {field}")
                seen.add(value)
        env, cloud = s.get("environment"), s.get("cloud")
        prefix = f"{cloud}-{env}-"
        stack_id = s.get("id")
        if not isinstance(stack_id, str) or not stack_id.startswith(prefix):
            errors.append(f"{p}: id inconsistent with target")
        else:
            slug = stack_id[len(prefix):]
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
                errors.append(f"{p}: invalid stack slug")
            if s.get("backend_key") != f"iac/{cloud}/{env}/{slug}.tfstate":
                errors.append(f"{p}: inconsistent backend_key")
        identity = s.get("ci_identity")
        if not isinstance(identity, str) or not re.fullmatch(
            r"oidc-(dev|staging|prod)-[a-z0-9]+(?:-[a-z0-9]+)*", identity
        ) or not identity.startswith(f"oidc-{env}-"):
            errors.append(f"{p}: invalid ci_identity for environment")
        if s.get("service") not in ("database", "rds", "network", "kubernetes"):
            errors.append(f"{p}: unrecognized service")
        if type(s.get("data_bearing")) is not bool:
            errors.append(f"{p}: data_bearing must be boolean")
        if s.get("service") in ("database", "rds") and s.get("data_bearing") is not True:
            errors.append(f"{p}: database must be data-bearing")
        state = s.get("state")
        if not isinstance(state, dict) or any(state.get(k) is not True for k in ("encrypted", "locking", "versioning")):
            errors.append(f"{p}: state encryption, locking and versioning required")
        if not isinstance(s.get("auto_apply"), bool):
            errors.append(f"{p}: auto_apply must be boolean")
        approvals = s.get("approvals")
        if not isinstance(approvals, list) or any(not isinstance(a, str) or not a.strip() for a in approvals):
            errors.append(f"{p}: approvals must be string list")
            approvals = []
        if s.get("environment") == "prod":
            if s.get("auto_apply") is not False:
                errors.append(f"{p}: production auto_apply prohibited")
            if "service-owner" not in approvals:
                errors.append(f"{p}: service-owner approval required")
            if s.get("data_bearing") is True and "dbre" not in approvals:
                errors.append(f"{p}: production data stack DBRE approval required")
    return errors

def forbidden_artifacts(root):
    root = Path(root)
    errors = []
    def failed(_):
        errors.append("unable to scan lab directory")

    for folder, dirs, files in os.walk(root, onerror=failed):
        dirs[:] = [name for name in dirs if name not in EXCLUDED]
        for filename in files:
            name = filename.lower()
            if (name.endswith((".tfstate", ".tfplan", ".pem", ".key", ".tfvars", ".tfvars.json"))
                    or ".tfstate." in name or name in {".env", "credentials.tfrc.json"}):
                errors.append(f"forbidden artifact: {(Path(folder) / filename).relative_to(root)}")
    return errors

def check_gitignore(root):
    p = Path(root) / ".gitignore"
    if not p.is_file():
        return [".gitignore missing"]
    lines = set(p.read_text(encoding="utf-8").splitlines())
    return [f".gitignore missing {v}" for v in (".terraform/", "*.tfstate", "*.tfplan") if v not in lines]

def unique_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate field")
    return obj


def main(argv):
    if len(argv) != 2:
        print("Usage: python3 preflight.py readiness.json")
        return 1
    try:
        path = Path(argv[1])
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
        lab = Path(__file__).resolve().parent
        errors = validate(data) + forbidden_artifacts(lab) + check_gitignore(lab)
    except (OSError, ValueError, RecursionError):
        print("DENY: invalid document or unreadable input")
        return 1
    for error in errors:
        print("DENY:", error)
    if errors:
        return 1
    print("PASS: Lab declarations and filename checks only")
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
