"""Offline event-driven workflow decision gate; never executes infrastructure changes."""
from dataclasses import dataclass

ACTIONS={"observe","retry_readonly_plan","restart_disposable_runner","reconcile_catalog"}
STATES={"received","validated","approved","executing","verifying","completed","failed"}
@dataclass(frozen=True)
class WorkflowEvent:
    event_id: str
    correlation_id: str
    tenant: str
    authorized_tenant: str
    source: str
    action: str
    environment: str
    current_state: str
    next_state: str
    signature_verified: bool
    replay_protected: bool
    idempotency_key_present: bool
    policy_passed: bool
    audit_available: bool
    approval_present: bool
    dry_run_passed: bool
    rollback_ready: bool
    max_retries: int
    attempted_retries: int
    database_affected: bool
    dbre_approved: bool
    security_affected: bool
    security_approved: bool
    human_approved: bool = False
    effect_verified: bool = False
    slo_healthy: bool = False
    approval_current: bool = False
    binding_verified: bool = False

TRANSITIONS={
    "received":{"validated","failed"},
    "validated":{"approved","failed"},
    "approved":{"executing","failed"},
    "executing":{"verifying","failed"},
    "verifying":{"completed","failed"},
    "completed":set(),
    "failed":set(),
}

SOURCES = {"otel": "team-a", "iac-plan-controller": "payments"}


def evaluate(e: WorkflowEvent):
    """Internal assertions supplied by the reviewer, never by the incoming JSON."""
    for name, kind in WorkflowEvent.__annotations__.items():
        value = getattr(e, name)
        if type(value) is not kind or (kind is str and not value.strip()):
            raise ValueError(name)
    if min(e.max_retries, e.attempted_retries) < 0:
        raise ValueError("negative retry count")
    checks = {
        "state_transition": e.next_state in TRANSITIONS.get(e.current_state, set()),
        "audit": e.audit_available,
        "tenant_isolation": SOURCES.get(e.source) == e.tenant == e.authorized_tenant,
    }
    # Only a trusted internal caller may record failure for an existing workflow.
    if e.next_state != "failed":
        checks.update(
            event_signature=e.signature_verified,
            replay_protection=e.replay_protected,
            idempotency=e.idempotency_key_present,
            action_allowlist=e.action in ACTIONS,
            environment=e.environment in {"dev", "stage", "prod"},
            catalog_scope=e.action != "reconcile_catalog" or e.environment != "prod",
            retry_budget=e.attempted_retries <= e.max_retries <= 3,
        )
    if e.next_state in {"approved", "executing"}:
        checks.update(
            policy=e.policy_passed, approval=e.approval_present,
            current=e.approval_current, binding=e.binding_verified,
            dry_run=e.dry_run_passed, rollback=e.rollback_ready,
            human=e.environment != "prod" or e.human_approved,
            database_approval=not e.database_affected or (e.human_approved and e.dbre_approved),
            security_approval=not e.security_affected or (e.human_approved and e.security_approved),
        )
    if e.next_state == "completed":
        checks.update(effect=e.effect_verified, slo=e.slo_healthy)
    failed = [name for name, ok in checks.items() if not ok]
    decision = "FAILURE_RECORD_ONLY" if e.next_state == "failed" else "REVIEW_READY"
    return {"decision": "NO_GO" if failed else decision, "failed_controls": failed}
