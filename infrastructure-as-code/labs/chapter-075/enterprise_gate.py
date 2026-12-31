"""Check synthetic evidence against the fixed chapter contract."""

import hashlib, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASELINE = {
    "allowed_environments": ["lab"],
    "required_labels": ["environment", "managed-by", "owner"],
    "required_controls": {
        "architecture": [
            "component_contract_reviewed",
            "provider_isolation_reviewed",
            "dependency_graph_reviewed",
            "target_matrix_signed",
            "artifacts_pinned",
        ],
        "targets": [
            "aws_account_verified",
            "aws_region_verified",
            "azure_tenant_verified",
            "azure_subscription_verified",
            "gcp_project_verified",
        ],
        "security": [
            "oidc_reviewed",
            "least_privilege",
            "no_plaintext_secrets",
            "state_encrypted",
            "audit_enabled",
        ],
        "delivery": [
            "preview_reviewed",
            "approval_signed",
            "canary_approved",
            "slo_healthy",
        ],
        "dbre": [
            "backup_verified",
            "restore_rehearsed",
            "dbre_approved",
            "quorum_reviewed",
            "rpo_rto_reviewed",
        ],
        "recovery": [
            "state_backup_verified",
            "lock_owner_reviewed",
            "rollback_documented",
            "cross_cloud_consistency_reviewed",
            "incident_commander_defined",
        ],
    },
    "forbidden_controls": {"delivery": ["destructive_action"]},
    "require_ticket": True,
    "deny_prod_targets": True,
    "require_preview": True,
    "require_approval": True,
    "require_backup": True,
    "require_dbre_approval": True,
    "require_canary": True,
    "require_slo": True,
}
IDENTITY = {
    "environment": "lab",
    "stack": "dev",
    "project": "iac-ch075-pulumi",
    "backend": "offline-mock",
    "aws_account": "offline-sandbox",
    "azure_subscription": "offline-sandbox",
    "gcp_project": "offline-sandbox",
    "owner": "platform-sre-dbre",
    "change_ticket": "LAB-PULUMI-075",
    "labels": {
        "environment": "lab",
        "managed-by": "pulumi",
        "owner": "platform-sre-dbre",
    },
    "aws_region": "lab-aws-region",
    "azure_tenant": "lab-tenant",
    "azure_region": "lab-azure-region",
    "gcp_region": "lab-gcp-region",
    "preview_stacks": {"aws": "dev-aws", "azure": "dev-azure", "gcp": "dev-gcp"},
}
SOURCES = {
    "Pulumi.yaml": "d11420ac7e843a116007aa6a5a899538bd59d234fd375bbefc3cf6cf2b6086bd",
    "__main__.py": "01ad7bf82a316a5df65e8ae1acc0e69da20b0c6d810d1b91ae9cc1a779c300a3",
    "requirements.txt": "341ee51b9f0e810e3b92e772fb20ec456d6e5247140b715638c33811452682a5",
    "orchestrator.py": "cca48251e7bf5af12306c73d1943216ece0b79d4e25906a96e6379f4b60a8006",
    "components.py": "786a2e7bd1178cc8bcd8f23ab21dd4a886dba748dc7c8097cb268613e997e2a3",
    "automation_preview.py": "e09269a29ea2a9c5d5095ac1be9c07024b7287b059c683573b7d773e74a0c482",
    "policy/PulumiPolicy.yaml": "65969d90353cf2e560e7646d50eab184533475db9b1016cf5bba45911a1fa9ab",
    "policy/__main__.py": "448c07e50bd0a00c8827bd0759d36a3b51b3f1b0cc913ca5ae0836d7ce2e95d7",
}


def unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("duplicate field")
        result[k] = v
    return result


def invalid(value):
    raise ValueError("nonstandard constant")


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)


def validate(manifest, policy, root=ROOT):
    if not isinstance(manifest, dict) or not isinstance(policy, dict):
        return ["expected objects"]
    if json.dumps(policy, sort_keys=True) != json.dumps(BASELINE, sort_keys=True):
        return ["policy differs from reviewed baseline"]
    for name, digest in SOURCES.items():
        path = root / name
        try:
            if (
                path.resolve() != path.absolute()
                or not path.is_file()
                or hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                != digest
            ):
                return ["source mismatch " + name]
        except (OSError, RuntimeError):
            return ["invalid source " + name]
    issues = []
    controls = BASELINE["required_controls"]
    if set(manifest) != set(IDENTITY) | set(controls):
        issues.append("unexpected or missing fields")
    for k, v in IDENTITY.items():
        if manifest.get(k) != v:
            issues.append("invalid " + k)
    for section, names in controls.items():
        denied = BASELINE["forbidden_controls"].get(section, [])
        values = manifest.get(section)
        if not isinstance(values, dict) or set(values) != set(names + denied):
            issues.append("invalid fields in " + section)
            continue
        for name in names + denied:
            if values[name] is not (name not in denied):
                issues.append("invalid " + section + "." + name)
    return issues


def main(args):
    if len(args) != 2:
        return 2
    try:
        issues = validate(*(parse(Path(p).read_text(encoding="utf-8")) for p in args))
    except (ValueError, OSError, RecursionError):
        print("Invalid evidence input", file=sys.stderr)
        return 2
    if issues:
        print("DENY", ", ".join(issues))
        return 1
    print("PASS synthetic declarations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
