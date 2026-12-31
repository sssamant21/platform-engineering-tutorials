"""Offline platform acceptance scorecard; no cloud, GitOps or database operations."""
from dataclasses import dataclass

WEIGHTS = {
    "catalog_ownership": 10,
    "golden_path_versioned": 10,
    "tenant_isolation": 15,
    "identity_least_privilege": 10,
    "policy_enforced": 10,
    "plan_hash_approved": 5,
    "state_restore_verified": 10,
    "kubernetes_slo_verified": 10,
    "database_recovery_verified": 10,
    "audit_complete": 5,
    "incident_rehearsed": 5,
}
assert sum(WEIGHTS.values()) == 100

@dataclass(frozen=True)
class PlatformAcceptance:
    platform: str
    catalog_ownership: bool
    golden_path_versioned: bool
    tenant_isolation: bool
    identity_least_privilege: bool
    policy_enforced: bool
    plan_hash_approved: bool
    state_restore_verified: bool
    kubernetes_slo_verified: bool
    database_recovery_verified: bool
    audit_complete: bool
    incident_rehearsed: bool
    security_signed: bool
    sre_signed: bool
    dbre_signed: bool
    database_in_scope: bool

MANDATORY = ("catalog_ownership", "tenant_isolation", "identity_least_privilege",
             "policy_enforced", "plan_hash_approved", "state_restore_verified",
             "kubernetes_slo_verified", "audit_complete")


def assess(e: PlatformAcceptance):
    """Score applicable controls. The caller must independently establish scope."""
    if type(e.platform) is not str or not e.platform.strip():
        raise ValueError("platform is required")
    for name in PlatformAcceptance.__annotations__:
        if name != "platform" and type(getattr(e, name)) is not bool:
            raise ValueError(f"{name} must be a boolean")
    excluded = [] if e.database_in_scope else ["database_recovery_verified"]
    applicable = {k: v for k, v in WEIGHTS.items() if k not in excluded}
    possible = sum(applicable.values())
    failed = [k for k in applicable if not getattr(e, k)]
    earned = possible - sum(applicable[k] for k in failed)
    mandatory = [k for k in failed if k in MANDATORY or k == "database_recovery_verified"]
    signatures = ["security_signed", "sre_signed"]
    if e.database_in_scope:
        signatures.append("dbre_signed")
    missing = [k for k in signatures if not getattr(e, k)]
    ready = earned * 100 >= 90 * possible and not mandatory and not missing
    return {
        "score": round(earned * 100 / possible, 2),
        "earned": earned, "possible": possible, "not_applicable": excluded,
        "decision": "REVIEW_READY" if ready else "NO_GO",
        "failed": failed, "mandatory_failed": mandatory,
        "signatures_complete": not missing, "missing_signatures": missing,
    }
