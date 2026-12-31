"""Reconcile synthetic observations with an approved training contract."""
from dataclasses import dataclass, replace
from recovery_gate import CONTRACTS, DrillEvidence, assess, validate


@dataclass(frozen=True)
class Scope:
    drill_id: str
    environment: str
    tenant: str
    resource: str
    fault: str
    targets: int
    duration_seconds: int
    disposable: bool
    synthetic_only: bool
    approvals_current: bool
    watchdog_ready: bool
    kill_switch_active: bool
    policy_ready: bool
    audit_ready: bool
    telemetry_ready: bool
    rollback_ready: bool
    baseline_healthy: bool


@dataclass(frozen=True)
class Outcome:
    drill_id: str
    resource: str
    fault_duration: int
    disrupted: int
    last_recovered_commit: int
    fenced: int
    promoted: int
    service_verified: int
    old_writer_denied: bool
    sequence_verified: bool
    all_acknowledged_present: bool
    telemetry_continuous: bool
    abort_triggered: bool
    baseline_restored: bool


def preflight(job, scope):
    validate(scope, Scope)
    c = CONTRACTS[job]
    checks = {
        "scope": (scope.drill_id, scope.environment, scope.tenant, scope.resource, scope.fault)
                 == (job, "stage", c.tenant, c.target, c.fault),
        "bounds": scope.targets == 1 and 0 < scope.duration_seconds <= 60,
        "isolation": scope.disposable and scope.synthetic_only,
        "approvals": scope.approvals_current,
        "stop": scope.watchdog_ready and not scope.kill_switch_active,
        "visibility": scope.policy_ready and scope.audit_ready and scope.telemetry_ready,
        "recovery": scope.rollback_ready and scope.baseline_healthy,
    }
    return [k for k, passed in checks.items() if not passed]


def review(job, scope, evidence, outcome):
    failed = preflight(job, scope)
    validate(outcome, Outcome)
    report = assess(evidence)
    c = CONTRACTS[job]
    if outcome.last_recovered_commit > outcome.disrupted or outcome.service_verified < outcome.disrupted:
        raise ValueError("invalid chronology")
    elapsed = outcome.service_verified - outcome.disrupted
    # A known idle period is not data loss when the entire acknowledged set survived.
    gap = 0 if outcome.all_acknowledged_present else outcome.disrupted - outcome.last_recovered_commit
    checks = {
        "drill_binding": evidence.drill_id == outcome.drill_id == job and outcome.resource == c.target,
        "duration": 0 < outcome.fault_duration <= scope.duration_seconds,
        "rto_evidence": elapsed == evidence.measured_rto_seconds and elapsed <= c.rto,
        "rpo_evidence": gap == evidence.measured_rpo_seconds and gap <= c.rpo,
        "marker_sequence": outcome.sequence_verified,
        "zero_loss": c.rpo != 0 or outcome.all_acknowledged_present,
        "visibility_continuous": outcome.telemetry_continuous,
        "no_abort": not outcome.abort_triggered,
        "steady_state": outcome.baseline_restored,
    }
    if c.fault == "regional_recovery":
        checks["writer_fencing"] = (outcome.old_writer_denied and
            outcome.disrupted <= outcome.fenced < outcome.promoted <= outcome.service_verified)
    report["failed_controls"].extend(failed + [k for k, ok in checks.items() if not ok])
    if report["failed_controls"]:
        report["decision"] = "NO_GO"
    report.update(elapsed_seconds=elapsed, recovery_gap_seconds=gap)
    return report


SCOPE = Scope("DR-118", "stage", "team-a", "orders-stage", "regional_recovery", 1, 60,
              True, True, True, True, False, True, True, True, True, True)
EVIDENCE = DrillEvidence(
    drill_id="DR-118", environment="stage", tenant="team-a", authorized_tenant="team-a",
    approved_fault="regional_recovery", proposed_fault="regional_recovery",
    measured_rto_seconds=240, target_rto_seconds=300, measured_rpo_seconds=15,
    target_rpo_seconds=60, blast_radius=True, abort_controls=True, baseline_slos=True,
    failure_observability=True, state_restore=True, gitops_recovery=True,
    identity_and_policy=True, data_integrity=True, database_in_scope=True,
    dbre_approved=True, security_approved=True, sre_approved=True,
    kill_switch_active=False, critical_exception_open=False)
OUTCOME = Outcome("DR-118", "orders-stage", 45, 1000, 985, 1050, 1100, 1240,
                  True, True, False, True, False, True)


if __name__ == "__main__":
    for name, outcome in [
        ("baseline", OUTCOME),
        ("late fence", replace(OUTCOME, fenced=1101)),
        ("missing telemetry", replace(OUTCOME, telemetry_continuous=False)),
        ("aborted", replace(OUTCOME, abort_triggered=True)),
        ("unreported breach", replace(OUTCOME, last_recovered_commit=939, service_verified=1301)),
    ]:
        print(name, review("DR-118", SCOPE, EVIDENCE, outcome))
