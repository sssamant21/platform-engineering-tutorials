"""Offline final architecture readiness evidence gate. No infrastructure operations."""
from dataclasses import dataclass, fields

WEIGHTS={
 "architecture_review":10,"multi_cloud_boundaries":10,
 "tenant_isolation":10,"identity_least_privilege":10,
 "state_backup_and_locking":10,"policy_and_supply_chain":10,
 "gitops_reconciliation":10,"observability_and_slos":10,
 "recovery_drill":10,"dbre_integrity":10,
}

@dataclass(frozen=True)
class ArchitectureEvidence:
    assessment_id: str
    environment: str
    architecture_review: bool
    multi_cloud_boundaries: bool
    tenant_isolation: bool
    identity_least_privilege: bool
    state_backup_and_locking: bool
    policy_and_supply_chain: bool
    gitops_reconciliation: bool
    observability_and_slos: bool
    recovery_drill: bool
    dbre_integrity: bool
    databases_in_scope: bool
    security_signoff: bool
    sre_signoff: bool
    dbre_signoff: bool
    critical_exception_open: bool


# Example scope comes from the review registry, independently of submitted flags.
PROFILES = {"ARCH-116": ("prod", True), "EDGE-116": ("stage", False)}


def assess(e: ArchitectureEvidence):
    if type(e) is not ArchitectureEvidence:
        raise ValueError("expected architecture evidence")
    for field in fields(e):
        value = getattr(e, field.name)
        if type(value) is not field.type or (field.type is str and not value.strip()):
            raise ValueError(field.name)
    if e.environment not in {"dev", "stage", "prod"} or e.assessment_id not in PROFILES:
        raise ValueError("unknown environment or assessment")
    environment, database = PROFILES[e.assessment_id]
    required = [k for k in WEIGHTS if database or k != "dbre_integrity"]
    possible = sum(WEIGHTS[k] for k in required)
    earned = sum(WEIGHTS[k] for k in required if getattr(e, k))
    failed = [k for k in required if not getattr(e, k)]
    checks = {
        "environment_binding": e.environment == environment,
        "database_scope": e.databases_in_scope == database,
        "security_signoff": e.security_signoff,
        "sre_signoff": e.sre_signoff,
        "dbre_signoff": not database or e.dbre_signoff,
        "critical_exception": not e.critical_exception_open,
    }
    failed.extend(k for k, ok in checks.items() if not ok)
    ready = earned * 100 >= possible * 90 and not failed
    return {"decision": "REVIEW_READY" if ready else "NO_GO",
            "score": round(100 * earned / possible, 2), "earned": earned,
            "possible": possible, "failed_controls": failed}
