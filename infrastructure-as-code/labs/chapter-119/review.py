"""Worked Orders audit. All amounts in USD cents, time in seconds unless noted."""
from dataclasses import dataclass, replace
from audit_gate import AuditEvidence, DAY, ExceptionRecord, Finding, assess, validate

BASE = AuditEvidence(
    audit_id="AUD-119", environment="prod", tenant="team-a", authorized_tenant="team-a",
    evidence_current=True, evidence_provenance_verified=True, identity_and_tenant_isolation=True,
    state_and_secrets_protection=True, supply_chain_and_policy=True, audit_and_compliance_evidence=True,
    cost_allocation_and_budget=True, capacity_and_slo=True, recovery_drill=True,
    change_governance=True, dbre_integrity=True, databases_in_scope=True,
    dbre_signoff=True, security_signoff=True, sre_signoff=True)
HIGH = Finding("AUD-119", "H-17", "high", "platform-1", True)
WAIVER = ExceptionRecord(HIGH, "Migration in progress", "Independent daily access review",
                         True, 90, 110, 107, "security-1", "dbre-1", False)


@dataclass(frozen=True)
class Measurements:
    audit_id: str
    release: str
    period: str
    report_day: int
    register_complete: bool
    invoice: int
    direct: int
    shared: int
    unallocated: int
    eligible: int
    good: int
    window_days: int
    telemetry_complete: bool
    peak_rps: int
    surviving_rps: int
    recovery_seconds: int
    data_gap_seconds: int
    writer_fenced: bool
    integrity_verified: bool


SAMPLE = Measurements("AUD-119", "orders-v7", "month-03", 99, True,
                      980000, 800000, 180000, 0, 100000, 99980, 30, True,
                      800, 1000, 480, 30, True, True)


def review(evidence, m, findings, exceptions):
    validate(evidence, AuditEvidence)
    validate(m, Measurements)
    if m.good > m.eligible:
        raise ValueError("good requests exceed eligible population")
    # The worked case has a fixed scope, period and approved limits.
    bad = m.eligible - m.good
    checks = {
        "binding": m.audit_id == evidence.audit_id == "AUD-119"
                   and m.release == "orders-v7" and m.period == "month-03",
        "register": m.register_complete and 0 <= DAY - m.report_day <= 1,
        "reconciliation": m.direct + m.shared + m.unallocated == m.invoice,
        "allocation": m.unallocated == 0,
        "budget": m.invoice <= 1000000,
        "coverage": m.telemetry_complete and m.window_days == 30 and m.eligible > 0,
        "slo": 1000 * bad <= m.eligible,
        "headroom": 1000 * bad < m.eligible,
        "capacity": m.surviving_rps > 0 and 5 * m.peak_rps <= 4 * m.surviving_rps,
        "rto": m.recovery_seconds <= 600,
        "rpo": m.data_gap_seconds <= 60,
        "fencing": m.writer_fenced,
        "integrity": m.integrity_verified,
    }
    cost = all(checks[k] for k in ("reconciliation", "allocation", "budget"))
    slo = all(checks[k] for k in ("coverage", "slo", "headroom", "capacity"))
    recovered = all(checks[k] for k in ("rto", "rpo", "fencing"))
    effective = replace(evidence,
        cost_allocation_and_budget=evidence.cost_allocation_and_budget and cost,
        capacity_and_slo=evidence.capacity_and_slo and slo,
        recovery_drill=evidence.recovery_drill and recovered,
        dbre_integrity=evidence.dbre_integrity and m.integrity_verified)
    report = assess(effective, findings, exceptions)
    report["failed_controls"].extend(k for k, ok in checks.items() if not ok)
    if report["failed_controls"]:
        report["decision"] = "NO_GO"
    report.update(budget_remaining_cents=1000000-m.invoice, failures=bad)
    return report


if __name__ == "__main__":
    for label, m, waiver in [
        ("Current exception", SAMPLE, WAIVER),
        ("Expired exception", SAMPLE, replace(WAIVER, expires=100, remediation_due=100)),
        ("Over budget", replace(SAMPLE, invoice=1000001, direct=820001), WAIVER),
        ("No error budget", replace(SAMPLE, good=99900), WAIVER),
        ("Recovery breach", replace(SAMPLE, data_gap_seconds=61), WAIVER),
    ]:
        print(label, review(BASE, m, (HIGH,), (waiver,)))
