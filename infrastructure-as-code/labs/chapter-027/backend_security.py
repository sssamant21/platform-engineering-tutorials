"""Evaluate a fictional four-target inventory. No cloud calls or IAM evaluation."""
import json
import sys
from pathlib import Path

TYPES = {"s3", "azurerm", "gcs", "hcp"}
CONTROLS = {"encryption", "versioning", "locking", "tls", "audit_logging", "restore_tested"}
FLAGS = {"require_private", "require_prod_remote", "forbid_wildcard_permissions"}
METHODS = {"s3": "s3-lockfile", "azurerm": "blob-lease", "gcs": "gcs-lock-object", "hcp": "workspace"}
PREFIXES = {"s3": "oidc", "azurerm": "managed-identity", "gcs": "workload-identity", "hcp": "team"}
RIGHTS = {
    "s3": {"bucket": {"s3:ListBucket"}, "state": {"s3:GetObject", "s3:PutObject"},
           "lock": {"s3:GetObject", "s3:PutObject", "s3:DeleteObject"}},
    "azurerm": {"container": {"Storage Blob Data Contributor"}},
    "gcs": {"bucket": {"roles/storage.objectAdmin"}},
    "hcp": {"workspace": {"state-read", "state-write", "run-apply"}},
}


def unique(items):
    result = {}
    for k, v in items:
        if k in result:
            raise ValueError("duplicate JSON key")
        result[k] = v
    return result


def exact(values, expected):
    return (isinstance(values, list) and len(values) == len(expected)
            and all(isinstance(x, str) for x in values) and set(values) == expected)


def valid_profile(kind, profile):
    if not isinstance(profile, dict):
        return False
    fields = {"environment", "storage", "state_key", "identity_ref", "lock_method", "permissions"}
    if kind in ("s3", "gcs"):
        fields.add("lock_key")
    if set(profile) != fields:
        return False
    env, key, store = profile["environment"], profile["state_key"], profile["storage"]
    if (env not in ("dev", "staging", "prod") or not isinstance(store, str) or not store.strip()
            or not isinstance(key, str) or profile["lock_method"] != METHODS[kind]
            or profile["identity_ref"] != PREFIXES[kind] + "://platform/" + env):
        return False
    if kind == "hcp":
        if not key.startswith(f"iac-{env}-") or not key.split("-", 2)[2]:
            return False
    else:
        parts = key.split("/")
        suffix = "default.tfstate" if kind == "gcs" else "terraform.tfstate"
        if (len(parts) != 4 or parts[:2] != ["iac", env] or parts[3] != suffix
                or not parts[2].isascii() or not parts[2].isalnum()):
            return False
    if kind == "s3" and profile["lock_key"] != key + ".tflock":
        return False
    if kind == "gcs" and profile["lock_key"] != key.removesuffix(".tfstate") + ".tflock":
        return False
    grants = profile["permissions"]
    return (isinstance(grants, dict) and set(grants) == set(RIGHTS[kind])
            and all(exact(grants[k], wanted) for k, wanted in RIGHTS[kind].items()))


def validate(inventory, policy):
    if (not isinstance(policy, dict) or set(policy) != FLAGS | {"profiles", "required_controls", "allowed_backend_types"}
            or any(policy[k] is not True for k in FLAGS)
            or not exact(policy["required_controls"], CONTROLS)
            or not exact(policy["allowed_backend_types"], TYPES)
            or not isinstance(policy["profiles"], dict) or set(policy["profiles"]) != TYPES
            or any(not valid_profile(k, p) for k, p in policy["profiles"].items())):
        return ["invalid lab policy"]
    if (not isinstance(inventory, dict) or set(inventory) != {"backends"}
            or not isinstance(inventory["backends"], list) or len(inventory["backends"]) != len(TYPES)):
        return ["expected all four lab profiles"]
    remaining = TYPES.copy()
    errors = []
    for i, row in enumerate(inventory["backends"]):
        kind = row.get("backend_type") if isinstance(row, dict) else None
        if not isinstance(kind, str) or kind not in remaining:
            return ["unknown or duplicate backend"]
        remaining.remove(kind)
        controls = row.get("controls")
        if row.get("public_access") is not False:
            errors.append(f"entry {i} requires private access")
        if not isinstance(controls, dict) or set(controls) != CONTROLS:
            errors.append(f"entry {i} has missing or extra controls")
        else:
            for name in sorted(CONTROLS):
                if controls[name] is not True:
                    errors.append(f"entry {i} missing {name}")
        profile = {k: v for k, v in row.items() if k not in ("backend_type", "public_access", "controls")}
        trusted = policy["profiles"][kind]
        if not valid_profile(kind, profile):
            errors.append(f"entry {i} invalid identity, target, lock or permissions")
        elif any(profile[k] != trusted[k] for k in trusted if k != "permissions"):
            errors.append(f"entry {i} differs from reviewed target")
    return errors


def main(argv):
    if len(argv) != 3:
        return 2
    try:
        args = [json.loads(Path(p).read_text(encoding="utf-8"), object_pairs_hook=unique) for p in argv[1:]]
    except (OSError, ValueError, RecursionError):
        print("ERROR reading JSON", file=sys.stderr)
        return 2
    errors = validate(*args)
    for error in errors:
        print("DENY", error)
    if errors:
        return 1
    print("PASS declared controls only")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
