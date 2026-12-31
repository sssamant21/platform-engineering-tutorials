"""Synthetic preflight and canary review. No deployment, traffic or credentials."""
from dataclasses import dataclass, fields, replace
from deployment_gate import DeploymentEvidence, TARGETS, digest, preflight

NOW = "2026-10-20T12:00:00Z"
PLAN = b"synthetic orders plan"


def fixture(job_id, plan):
    env, tenant, cloud, account, region, key, state, revision, policy, db = TARGETS[job_id]
    return DeploymentEvidence(
        change_id=job_id, environment=env, tenant=tenant, approved_tenant=tenant,
        submitted_plan_digest=digest(plan), approved_plan_digest=digest(plan),
        requester="requester", approver="approver", approval_expiry="2026-10-20T12:20:00Z",
        checked_at=NOW, identity_scope=True, tenant_isolation=True, plan_integrity=True,
        policy_passed=True, dependency_ready=True, approval_bound=True,
        observability_ready=True, rollback_rehearsed=True, slo_healthy=True,
        database_recovery_ready=db, database_in_scope=db, dbre_approved=db,
        security_approved=True, sre_approved=True, critical_exception_open=False,
        cloud=cloud, account=account, region=region, state_key=key, state_version=state,
        revision=revision, policy_version=policy, approval_issued="2026-10-20T11:55:00Z",
        approval_revoked=False, window_open=True, audit_healthy=True, dispatch_stopped=False)


@dataclass(frozen=True)
class Window:
    job: str
    revision: str
    seconds: int
    age_seconds: int
    total: int
    errors: int
    p95_ms: int
    baseline_total: int
    baseline_errors: int
    baseline_p95_ms: int
    complete: bool
    integrity_ok: bool
    budget_available: bool


GOOD = Window("CHG-117", "orders-v7", 600, 20, 1000, 3, 180, 9000, 18, 160, True, True, True)


def canary(job, w):
    if type(w) is not Window or job not in TARGETS:
        raise ValueError("invalid window or target")
    for f in fields(w):
        v = getattr(w, f.name)
        if type(v) is not f.type or (f.type is int and v < 0):
            raise ValueError(f.name)
    if w.errors > w.total or w.baseline_errors > w.baseline_total:
        raise ValueError("invalid counts")
    checks = {
        "release": w.job == job and w.revision == TARGETS[job][7],
        "coverage": w.complete and w.age_seconds <= 60 and w.seconds == 600
                    and min(w.total, w.baseline_total) >= 1000,
        "errors": 100 * w.errors <= w.total and 100 * w.baseline_errors <= w.baseline_total,
        "error_delta": 200 * (w.errors * w.baseline_total - w.baseline_errors * w.total)
                       <= w.total * w.baseline_total,
        "latency": max(w.p95_ms, w.baseline_p95_ms) <= 250 and 5 * w.p95_ms <= 6 * w.baseline_p95_ms,
        "integrity": w.integrity_ok,
        "budget": w.budget_available,
    }
    failed = [name for name, ok in checks.items() if not ok]
    return {"decision": "HOLD" if failed else "REVIEW_NEXT_WAVE", "failed": failed}


def next_wave(job, evidence, data, approval, clock, window):
    current = preflight(job, evidence, data, approval, clock)
    if current["decision"] != "REVIEW_READY":
        return {"decision": "HOLD", "failed": current["failed_controls"]}
    return canary(job, window)


if __name__ == "__main__":
    for job in TARGETS:
        data = job.encode()
        approval = fixture(job, data)
        print(job, preflight(job, approval, data, approval, NOW))
    approved = fixture("CHG-117", PLAN)
    for sample in (GOOD, replace(GOOD, errors=8), replace(GOOD, age_seconds=61),
                   replace(GOOD, integrity_ok=False)):
        print(next_wave("CHG-117", approved, PLAN, approved, "2026-10-20T12:11:00Z", sample))
