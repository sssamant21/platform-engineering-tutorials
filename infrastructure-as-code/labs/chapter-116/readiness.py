"""Training review of one synthetic production design. No deployment operations."""
from dataclasses import dataclass, fields, replace
from architecture_gate import ArchitectureEvidence, assess

# Seconds from a common drill epoch. Throughput is in requests per second.
@dataclass(frozen=True)
class Drill:
    assessment_id: str
    release: str
    window_days: int
    eligible: int
    good: int
    telemetry_complete: bool
    demand: int
    surviving_capacity: int
    disruption: int
    last_recovered_commit: int
    old_writer_fenced: int
    new_writer_enabled: int
    service_verified: int
    old_writer_denied: bool
    state_restored: bool
    audit_complete: bool
    cost_reviewed: bool


BASE = ArchitectureEvidence(
    assessment_id="ARCH-116", environment="prod", architecture_review=True,
    multi_cloud_boundaries=True, tenant_isolation=True, identity_least_privilege=True,
    state_backup_and_locking=True, policy_and_supply_chain=True, gitops_reconciliation=True,
    observability_and_slos=True, recovery_drill=True, dbre_integrity=True,
    databases_in_scope=True, security_signoff=True, sre_signoff=True, dbre_signoff=True,
    critical_exception_open=False)
SAMPLE = Drill(assessment_id="ARCH-116", release="orders-v7", window_days=30,
               eligible=100000, good=99980, telemetry_complete=True, demand=800,
               surviving_capacity=1000, disruption=1000, last_recovered_commit=970,
               old_writer_fenced=1120, new_writer_enabled=1300, service_verified=1480,
               old_writer_denied=True, state_restored=True, audit_complete=True,
               cost_reviewed=True)


def review(evidence, drill):
    report = assess(evidence)
    if type(drill) is not Drill:
        raise ValueError("missing drill")
    for field in fields(drill):
        value = getattr(drill, field.name)
        if type(value) is not field.type or (field.type is int and value < 0):
            raise ValueError(field.name)
    if drill.good > drill.eligible or drill.last_recovered_commit > drill.disruption:
        raise ValueError("invalid counters or recovery marker")
    if drill.service_verified < drill.disruption:
        raise ValueError("negative elapsed time")
    elapsed = drill.service_verified - drill.disruption
    gap = drill.disruption - drill.last_recovered_commit
    bad = drill.eligible - drill.good
    checks = {
        "scope": evidence.assessment_id == drill.assessment_id == "ARCH-116"
                 and drill.release == "orders-v7",
        "coverage": drill.telemetry_complete and drill.window_days == 30 and drill.eligible > 0,
        "slo": 1000 * bad <= drill.eligible,
        "budget_headroom": 1000 * bad < drill.eligible,
        "capacity": drill.surviving_capacity > 0 and 5 * drill.demand <= 4 * drill.surviving_capacity,
        "rpo": gap <= 60,
        "rto": elapsed <= 600,
        "fencing": drill.old_writer_denied and drill.disruption <= drill.old_writer_fenced
                   < drill.new_writer_enabled <= drill.service_verified,
        "state_restore": drill.state_restored,
        "audit": drill.audit_complete,
        "cost": drill.cost_reviewed,
    }
    report["failed_controls"].extend(name for name, ok in checks.items() if not ok)
    if report["failed_controls"]:
        report["decision"] = "NO_GO"
    report.update(recovery_seconds=elapsed, marker_gap_seconds=gap, bad_requests=bad)
    return report


if __name__ == "__main__":
    for name, drill in [
        ("baseline", SAMPLE),
        ("loss of capacity", replace(SAMPLE, surviving_capacity=900)),
        ("late fence", replace(SAMPLE, old_writer_fenced=1310)),
        ("exhausted budget", replace(SAMPLE, good=99900)),
        ("missed recovery targets", replace(SAMPLE, last_recovered_commit=939, service_verified=1601)),
    ]:
        print(name, review(BASE, drill))
