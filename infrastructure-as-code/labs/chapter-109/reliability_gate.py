"""Offline platform reliability SLO acceptance gate; no infrastructure actions."""
from dataclasses import dataclass
from fractions import Fraction
from math import ceil, isfinite

@dataclass(frozen=True)
class ReliabilityEvidence:
    platform: str
    window_days: int
    requests_total: int
    requests_successful: int
    availability_slo_percent: float
    p95_provision_seconds: float
    p95_target_seconds: float
    queue_depth: int
    queue_limit: int
    runner_capacity_percent: float
    runner_capacity_limit_percent: float
    state_backend_healthy: bool
    state_restore_tested: bool
    policy_engine_healthy: bool
    gitops_reconciliation_healthy: bool
    audit_events_complete: bool
    incident_runbook_tested: bool
    sre_approved: bool
    dbre_approved: bool
    manages_databases: bool

    telemetry_complete: bool
    evidence_age_minutes: int
    db_restore_verified: bool


def number(value, integer=False):
    if type(value) is int and 0 <= value <= 2**63 - 1:
        return Fraction(value)
    if not integer and type(value) is float and isfinite(value) and 0 <= value <= 2**63 - 1:
        return Fraction(str(value))
    raise ValueError("expected finite nonnegative metric of the declared type")


def runner_slots(jobs_per_hour, mean_seconds, target_percent, reserve, lost):
    """Minimum installed slots for average demand plus reserve and outage."""
    rate, duration, target = map(number, (jobs_per_hour, mean_seconds, target_percent))
    if duration == 0 or not 0 < target <= 100:
        raise ValueError("invalid duration or utilization target")
    return ceil(rate * duration / (36 * target)) + int(number(reserve, True) + number(lost, True))


def assess(e: ReliabilityEvidence):
    if type(e.platform) is not str or not e.platform.strip():
        raise ValueError("platform required")
    for name, kind in ReliabilityEvidence.__annotations__.items():
        value = getattr(e, name)
        if kind is bool and type(value) is not bool:
            raise ValueError(name)
        if kind in (int, float):
            number(value, kind is int)
    total = e.requests_total
    bad = total - e.requests_successful
    slo = number(e.availability_slo_percent)
    if not total or bad < 0 or not e.window_days or not 0 < slo <= 100:
        raise ValueError("invalid counts or objective")
    if not e.queue_limit or not e.p95_target_seconds or not 0 < e.runner_capacity_limit_percent <= 100:
        raise ValueError("invalid limit")
    if e.runner_capacity_percent > 100:
        raise ValueError("invalid utilization")
    budget = total * (100 - slo) / 100
    checks = {
        "window": e.window_days == 30,
        "telemetry": e.telemetry_complete and e.evidence_age_minutes <= 5,
        "availability": bad <= budget,
        "budget_headroom": bad < budget,
        "provision_latency": e.p95_provision_seconds <= e.p95_target_seconds,
        "queue": e.queue_depth <= e.queue_limit,
        "runner_capacity": e.runner_capacity_percent <= e.runner_capacity_limit_percent,
        "state_backend": e.state_backend_healthy,
        "state_restore": e.state_restore_tested,
        "policy": e.policy_engine_healthy,
        "gitops": e.gitops_reconciliation_healthy,
        "audit": e.audit_events_complete,
        "incident_runbook": e.incident_runbook_tested,
        "sre_signoff": e.sre_approved,
        "dbre_signoff": not e.manages_databases or e.dbre_approved,
        "db_restore": not e.manages_databases or e.db_restore_verified,
    }
    failed = [key for key, ok in checks.items() if not ok]
    return {
        "decision": "NO_GO" if failed else "REVIEW_READY",
        "availability_percent": float(Fraction(100 * e.requests_successful, total)),
        "observed_failures": bad,
        "allowed_failures": int(budget),
        "error_budget_remaining_requests": float(budget - bad),
        "window_burn_rate": float(bad / budget) if budget else None,
        "failed": failed,
    }
