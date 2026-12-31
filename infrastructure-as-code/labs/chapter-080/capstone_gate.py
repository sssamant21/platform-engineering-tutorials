"""Fixed synthetic release contract. No cloud or signature verification."""

import hashlib, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
POLICY = {
    "schema_version": 1,
    "targets": {
        "environment": "lab",
        "aws_account": "offline-sandbox",
        "azure_subscription": "offline-sandbox",
        "gcp_project": "offline-sandbox",
        "kube_context": "offline-kind",
        "ansible_inventory": "localhost",
        "pulumi_stack": "dev",
        "terraform_workspace": "lab",
        "gitops_branch": "release/lab",
        "azure_tenant": "lab-tenant",
        "aws_region": "lab-aws-region",
        "gcp_region": "lab-gcp-region",
        "namespace": "iac-lab",
        "opentofu_workspace": "lab-tofu",
        "azure_region": "lab-azure-region",
    },
    "required_controls": [
        "source_signed",
        "codeowners_reviewed",
        "toolchain_pinned",
        "sbom_reviewed",
        "oidc_scoped",
        "least_privilege",
        "targets_verified",
        "backend_encrypted",
        "backend_versioned",
        "state_lock_verified",
        "preview_reviewed",
        "artifact_digest_verified",
        "policy_enforced",
        "no_destroy",
        "no_stateful_replacement",
        "security_approved",
        "sre_approved",
        "dbre_approved",
        "backup_verified",
        "restore_rehearsed",
        "rpo_rto_defined",
        "quorum_reviewed",
        "fencing_reviewed",
        "gitops_ownership_verified",
        "canary_approved",
        "slo_healthy",
        "audit_immutable",
        "finops_reviewed",
    ],
    "require_exact_controls": True,
    "allowed_tools": [
        "terraform",
        "opentofu",
        "pulumi",
        "cloudformation",
        "bicep",
        "ansible",
        "kubernetes",
        "helm",
        "argocd",
        "flux",
    ],
}
EXPECTED = {
    "source_commit": "0123456789abcdef0123456789abcdef01234567",
    "targets": {
        "environment": "lab",
        "aws_account": "offline-sandbox",
        "azure_subscription": "offline-sandbox",
        "gcp_project": "offline-sandbox",
        "kube_context": "offline-kind",
        "ansible_inventory": "localhost",
        "pulumi_stack": "dev",
        "terraform_workspace": "lab",
        "gitops_branch": "release/lab",
        "azure_tenant": "lab-tenant",
        "aws_region": "lab-aws-region",
        "gcp_region": "lab-gcp-region",
        "namespace": "iac-lab",
        "opentofu_workspace": "lab-tofu",
        "azure_region": "lab-azure-region",
    },
    "ticket": "CHG-080-LAB",
    "tools": [
        "terraform",
        "opentofu",
        "pulumi",
        "cloudformation",
        "bicep",
        "ansible",
        "kubernetes",
        "helm",
        "argocd",
        "flux",
    ],
    "writers": {
        "network-a": "terraform",
        "network-b": "opentofu",
        "api-image": "argocd",
        "worker-image": "flux",
        "host-config": "ansible",
    },
    "changes": ["create", "update"],
    "prune": False,
}


def unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("duplicate key")
        result[k] = v
    return result


def invalid(value):
    raise ValueError("nonstandard constant")


def read(raw):
    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)


def same(a, b):
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def validate(e, p, artifact=ROOT / "fixtures/release.json"):
    if not isinstance(e, dict) or not same(p, POLICY):
        return ["invalid evidence or policy"]
    required = dict(
        POLICY["targets"],
        schema_version=1,
        owner="sre-dbre",
        source_commit=EXPECTED["source_commit"],
        ticket=EXPECTED["ticket"],
        tools=POLICY["allowed_tools"],
    )
    errors = []
    if set(e) != set(required) | {"artifact_digest", "controls"}:
        errors.append("unexpected evidence fields")
    for key, want in required.items():
        if not same(e.get(key), want):
            errors.append("invalid " + key)
    c = e.get("controls")
    if not isinstance(c, dict) or set(c) != set(POLICY["required_controls"]):
        errors.append("control set mismatch")
    else:
        errors.extend("unverified " + k for k, v in c.items() if v is not True)
    try:
        raw = artifact.read_bytes()
        proposal = read(raw)
    except (OSError, ValueError, RecursionError):
        return errors + ["invalid artifact"]
    if e.get("artifact_digest") != "sha256:" + hashlib.sha256(raw).hexdigest():
        errors.append("digest mismatch")
    if not same(proposal, EXPECTED):
        errors.append("unreviewed release")
    return errors


def main(args):
    if len(args) != 2:
        return 2
    try:
        errors = validate(*(read(Path(x).read_bytes()) for x in args))
    except (ValueError, OSError, RecursionError):
        return 2
    if errors:
        print("DENY", ", ".join(errors))
        return 1
    print("PASS synthetic release")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
