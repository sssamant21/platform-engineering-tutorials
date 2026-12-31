"""Offline advanced automation acceptance gate; no external actions."""
from dataclasses import dataclass, fields

WEIGHTS={
 "event_authentication":10,"replay_and_idempotency":10,
 "tenant_isolation":15,"least_privilege":10,"deterministic_policy":10,
 "human_approval_binding":10,"kill_switch_tested":10,
 "audit_complete":5,"rollback_rehearsed":10,"slo_validation":5,
 "dbre_recovery_evidence":5,
}
MANDATORY=("event_authentication","replay_and_idempotency","tenant_isolation",
 "least_privilege","deterministic_policy","human_approval_binding",
 "kill_switch_tested","audit_complete","rollback_rehearsed","slo_validation")
assert sum(WEIGHTS.values())==100

@dataclass(frozen=True)
class Evidence:
    change_id: str
    tenant: str
    environment: str
    event_authentication: bool
    replay_and_idempotency: bool
    tenant_isolation: bool
    least_privilege: bool
    deterministic_policy: bool
    human_approval_binding: bool
    kill_switch_tested: bool
    audit_complete: bool
    rollback_rehearsed: bool
    slo_validation: bool
    dbre_recovery_evidence: bool
    database_in_scope: bool
    security_approved: bool
    sre_approved: bool
    dbre_approved: bool
    unsafe_ai_instruction_detected: bool


# Independent exercise catalog: tenant, resource, action, database scope.
CATALOG = {
    "CHG-115": ("team-a", "payments-plan", "retry_readonly_plan", True),
    "CHG-116": ("team-b", "runner-7", "restart_disposable_runner", False),
}


def assess(e: Evidence):
    """Score internal assertions for a completed staging drill."""
    if type(e) is not Evidence:
        raise ValueError("expected Evidence")
    for field in fields(Evidence):
        value = getattr(e, field.name)
        if type(value) is not field.type or (field.type is str and not value.strip()):
            raise ValueError(field.name)
    if e.change_id not in CATALOG:
        raise ValueError("unknown change")
    tenant, _, _, database = CATALOG[e.change_id]
    required = list(MANDATORY)
    if database:
        required.append("dbre_recovery_evidence")
    possible = sum(WEIGHTS[k] for k in required)
    earned = sum(WEIGHTS[k] for k in required if getattr(e, k))
    failed = [key for key in required if not getattr(e, key)]
    checks = {
        "tenant_scope": e.tenant == tenant,
        "staging_only": e.environment == "stage",
        "database_scope": e.database_in_scope == database,
        "unsafe_ai_instruction": not e.unsafe_ai_instruction_detected,
        "security_approval": e.security_approved,
        "sre_approval": e.sre_approved,
        "dbre_approval": not database or e.dbre_approved,
    }
    failed.extend(k for k, ok in checks.items() if not ok)
    ready = not failed and 100 * earned >= 90 * possible
    return {"decision": "REVIEW_READY" if ready else "NO_GO",
            "score": round(100 * earned / possible, 2), "earned": earned,
            "possible": possible, "failed_controls": failed}
