"""Offline IaC change-risk assessment. No model inference or infrastructure changes."""
from dataclasses import dataclass
from fractions import Fraction
from math import isfinite

@dataclass(frozen=True)
class ChangeEvidence:
    change_id: str
    tenant: str
    authorized_tenant: str
    environment: str
    drift_resources: int
    destructive_changes: int
    privileged_changes: int
    estimated_capacity_utilization_pct: float
    projected_capacity_utilization_pct: float
    telemetry_fresh: bool
    drift_plan_reviewed: bool
    policy_passed: bool
    plan_hash_approved: bool
    audit_available: bool
    rollback_tested: bool
    security_approved: bool
    sre_approved: bool
    dbre_approved: bool
    database_affected: bool

    plan_age_minutes: int
    telemetry_age_minutes: int
    backup_verified: bool
    restore_verified: bool
    budget_available: bool


def assess(e: ChangeEvidence):
    for name, kind in ChangeEvidence.__annotations__.items():
        value = getattr(e, name)
        if kind is float:
            if type(value) not in (int, float) or not 0 <= value <= 10**9 or not isfinite(value):
                raise ValueError(name)
        elif type(value) is not kind or (kind is str and not value.strip()):
            raise ValueError(name)
        elif kind is int and value < 0:
            raise ValueError(name)
    if e.estimated_capacity_utilization_pct > 100:
        raise ValueError("current utilization exceeds installed capacity")
    # Forecast demand as a percentage of surviving capacity can exceed 100.
    peak = Fraction(str(max(e.estimated_capacity_utilization_pct,
                            e.projected_capacity_utilization_pct)))
    points = {
        "drift": 3 * e.drift_resources,
        "destructive": 25 * e.destructive_changes,
        "privileged": 20 * e.privileged_changes,
        "capacity": 2 * max(0, peak - 75),
    }
    score = min(100, sum(points.values()))
    checks = {
        "tenant_scope": e.tenant == e.authorized_tenant and e.tenant in {"team-a", "team-b"},
        "environment": e.environment in {"dev", "stage", "prod"},
        "telemetry": e.telemetry_fresh and e.telemetry_age_minutes <= 5,
        "plan_review": e.drift_plan_reviewed and e.plan_age_minutes <= 30,
        "policy": e.policy_passed,
        "plan_binding": e.plan_hash_approved,
        "audit": e.audit_available,
        "rollback": e.rollback_tested,
        "budget": e.budget_available,
        "capacity": peak <= 85,
        "destructive_change": e.destructive_changes == 0,
        "privileged_change": e.privileged_changes == 0,
        "security_signoff": e.environment != "prod" or e.security_approved,
        "sre_signoff": e.environment != "prod" or e.sre_approved,
        "dbre_signoff": not e.database_affected or e.dbre_approved,
        "backup": not e.database_affected or e.backup_verified,
        "restore": not e.database_affected or e.restore_verified,
        "risk_threshold": score <= 25,
    }
    failed = [name for name, ok in checks.items() if not ok]
    return {"decision": "NO_GO" if failed else "REVIEW_READY",
            "risk_score": float(score), "failed_controls": failed,
            "points": {k: float(v) if isinstance(v, Fraction) else v for k, v in points.items()}}
