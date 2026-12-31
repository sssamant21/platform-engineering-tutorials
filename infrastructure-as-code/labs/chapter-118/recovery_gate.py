"""Offline chaos and disaster recovery acceptance gate. Never injects failures."""
from dataclasses import dataclass, fields

WEIGHTS={"blast_radius":10,"abort_controls":10,"baseline_slos":10,
 "failure_observability":10,"state_restore":10,"gitops_recovery":10,
 "identity_and_policy":10,"rto_met":10,"rpo_met":10,"data_integrity":10}
assert sum(WEIGHTS.values())==100

@dataclass(frozen=True)
class DrillEvidence:
    drill_id: str
    environment: str
    tenant: str
    authorized_tenant: str
    approved_fault: str
    proposed_fault: str
    measured_rto_seconds: int
    target_rto_seconds: int
    measured_rpo_seconds: int
    target_rpo_seconds: int
    blast_radius: bool
    abort_controls: bool
    baseline_slos: bool
    failure_observability: bool
    state_restore: bool
    gitops_recovery: bool
    identity_and_policy: bool
    data_integrity: bool
    database_in_scope: bool
    dbre_approved: bool
    security_approved: bool
    sre_approved: bool
    kill_switch_active: bool
    critical_exception_open: bool


@dataclass(frozen=True)
class Contract:
    tenant: str
    fault: str
    target: str
    rto: int
    rpo: int


# The second case requires all acknowledged transactions to survive.
CONTRACTS = {
    "DR-118": Contract("team-a", "regional_recovery", "orders-stage", 300, 60),
    "DR-LOCAL": Contract("team-b", "worker_exit", "ledger-stage", 30, 0),
}


def validate(record, expected):
    if type(record) is not expected:
        raise ValueError("wrong record type")
    for field in fields(record):
        value = getattr(record, field.name)
        if type(value) is not field.type or (field.type is str and not value.strip()):
            raise ValueError(field.name)
        if field.type is int and value < 0:
            raise ValueError(field.name)


def assess(e: DrillEvidence):
    """Post-drill score only. No authorization or fault injection."""
    validate(e, DrillEvidence)
    if e.drill_id not in CONTRACTS or e.target_rto_seconds == 0:
        raise ValueError("unknown drill or invalid RTO")
    c = CONTRACTS[e.drill_id]
    checks = {k: getattr(e, k) for k in WEIGHTS if k not in ("rto_met", "rpo_met")}
    checks["rto_met"] = e.measured_rto_seconds <= c.rto
    checks["rpo_met"] = e.measured_rpo_seconds <= c.rpo
    score = sum(points for key, points in WEIGHTS.items() if checks[key])
    checks.update(
        staging_only=e.environment == "stage",
        tenant_scope=e.tenant == e.authorized_tenant == c.tenant,
        fault_binding=e.approved_fault == e.proposed_fault == c.fault,
        objective_binding=(e.target_rto_seconds, e.target_rpo_seconds) == (c.rto, c.rpo),
        database_scope=e.database_in_scope,
        sre_approval=e.sre_approved,
        security_approval=e.security_approved,
        dbre_approval=e.dbre_approved,
        kill_switch=not e.kill_switch_active,
        critical_exception=not e.critical_exception_open,
    )
    failed = [key for key, ok in checks.items() if not ok]
    return {"decision": "REVIEW_READY" if score >= 90 and not failed else "NO_GO",
            "score": score, "failed_controls": failed}
