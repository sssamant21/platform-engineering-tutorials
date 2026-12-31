"""Standard-library validation for a fixed, synthetic lab release."""

import hashlib, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCES = {
    "examples/playbook.yml": "ae369dc5a86ad9617a2565c355b3d1755e040cd75439a3794a67ceb100455d32",
    "examples/deployment.yaml": "c174fe9274defb257fc50acea665fcb4f9922c1175fc827abb2100945cf533af",
    "native.py": "0d49d472835d17131edd887dedd43333f18543ecf7f5a9477aee52e61f25b95e",
    "requirements.txt": "5e887e30df07af3ba1d264f4f7abf001487b8a04fd6e3df5d160c2d59df2cefa",
}
POLICY = {
    "schema_version": 1,
    "targets": {
        "environment": "lab",
        "inventory": "localhost",
        "kube_context": "offline-kind",
        "namespace": "iac-lab",
        "gitops_controller": "argocd",
        "promotion_branch": "release/lab",
    },
    "required_controls": [
        "signed_source",
        "pinned_collections",
        "immutable_image_digest",
        "oidc_scoped",
        "least_privilege",
        "inventory_verified",
        "kube_context_verified",
        "namespace_verified",
        "gitops_owner_verified",
        "no_direct_patch",
        "ansible_check_reviewed",
        "k8s_diff_reviewed",
        "policy_approved",
        "approval_signed",
        "backup_verified",
        "restore_rehearsed",
        "dbre_approved",
        "serial_rollout_bounded",
        "pdb_reviewed",
        "no_destructive_prune",
        "canary_healthy",
        "slo_healthy",
        "audit_recorded",
    ],
    "require_exact_controls": True,
}
EXPECTED = {
    "schema_version": 1,
    "environment": "lab",
    "inventory": "localhost",
    "kube_context": "offline-kind",
    "namespace": "iac-lab",
    "gitops_controller": "argocd",
    "promotion_branch": "release/lab",
    "owner": "platform-sre-dbre",
    "change_ticket": "CHG-079-LAB",
    "image_digest": "sha256:ee6521f290b2168b6e0935a181d4cff9be1ac3f505666ef0e3c98fae8199917a",
}


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def invalid(value):
    raise ValueError("nonstandard constant")


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)


def validate(e, p, root=ROOT):
    if not isinstance(e, dict) or not isinstance(p, dict):
        return ["invalid documents"]
    if json.dumps(p, sort_keys=True) != json.dumps(POLICY, sort_keys=True):
        return ["policy mismatch"]
    errors = []
    if set(e) != set(EXPECTED) | {"controls"}:
        errors.append("unexpected evidence fields")
    for key, value in EXPECTED.items():
        if type(e.get(key)) is not type(value) or e.get(key) != value:
            errors.append("wrong " + key)
    c = e.get("controls")
    if not isinstance(c, dict) or set(c) != set(POLICY["required_controls"]):
        errors.append("control set mismatch")
    else:
        errors.extend("missing " + k for k, v in c.items() if v is not True)
    for name, want in SOURCES.items():
        path = root / name
        try:
            if path.resolve() != path.absolute() or not path.is_file():
                return ["invalid path " + name]
            raw = path.read_bytes().replace(b"\r\n", b"\n")
            if hashlib.sha256(raw).hexdigest() != want:
                errors.append("unreviewed " + name)
            if (
                name.endswith("deployment.yaml")
                and ("registry.k8s.io/pause@" + EXPECTED["image_digest"]).encode()
                not in raw
            ):
                errors.append("image reference mismatch")
        except (OSError, RuntimeError):
            return ["unreadable " + name]
    return errors


def main(args):
    if len(args) != 2:
        return 2
    try:
        errors = validate(*(parse(Path(x).read_bytes()) for x in args))
    except (ValueError, RecursionError, OSError):
        print("Invalid input", file=sys.stderr)
        return 2
    if errors:
        print("DENY", ", ".join(errors))
        return 1
    print("PASS synthetic controls and reviewed sources")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
