"""Offline enterprise IaC audit gate. Synthetic evidence; no cloud access."""
from dataclasses import dataclass, fields

WEIGHTS={
    "identity_and_tenant_isolation":15,
    "state_and_secrets_protection":10,
    "supply_chain_and_policy":10,
    "audit_and_compliance_evidence":15,
    "cost_allocation_and_budget":10,
    "capacity_and_slo":10,
    "recovery_drill":10,
    "change_governance":10,
    "dbre_integrity":10,
}
assert sum(WEIGHTS.values()) == 100

@dataclass(frozen=True)
class AuditEvidence:
    audit_id: str
    environment: str
    tenant: str
    authorized_tenant: str
    evidence_current: bool
    evidence_provenance_verified: bool
    identity_and_tenant_isolation: bool
    state_and_secrets_protection: bool
    supply_chain_and_policy: bool
    audit_and_compliance_evidence: bool
    cost_allocation_and_budget: bool
    capacity_and_slo: bool
    recovery_drill: bool
    change_governance: bool
    dbre_integrity: bool
    databases_in_scope: bool
    dbre_signoff: bool
    security_signoff: bool
    sre_signoff: bool

# Immutable exercise profiles selected independently of the submitted scope.
PROFILES = {"AUD-119": ("prod", "team-a", True), "EDGE-119": ("stage", "team-b", False)}
DAY = 100  # simulated UTC day of the assessment


@dataclass(frozen=True)
class Finding:
    audit_id: str
    finding_id: str
    severity: str
    owner: str
    data_impact: bool


@dataclass(frozen=True)
class ExceptionRecord:
    finding: Finding
    rationale: str
    mitigation: str
    mitigation_tested: bool
    issued: int
    expires: int
    remediation_due: int
    approver: str
    dbre_reviewer: str
    revoked: bool


def validate(item, expected):
    if type(item) is not expected:
        raise ValueError("invalid record type")
    for field in fields(item):
        v = getattr(item, field.name)
        if type(v) is not field.type:
            raise ValueError(field.name)
        if field.type is str and (not v.strip() or v != v.strip()):
            raise ValueError(field.name)
        if field.type is int and v < 0:
            raise ValueError(field.name)
        if field.type is Finding:
            validate(v, Finding)


def exceptions_for(audit_id, findings, exceptions):
    if type(findings) is not tuple or type(exceptions) is not tuple:
        raise ValueError("complete finding and exception tuples required")
    opened, waivers, failed, accepted = {}, {}, [], []
    for f in findings:
        validate(f, Finding)
        if (f.audit_id != audit_id or f.finding_id in opened
                or f.severity not in {"critical", "high"}):
            raise ValueError("invalid finding scope, severity or duplicate")
        opened[f.finding_id] = f
    for x in exceptions:
        validate(x, ExceptionRecord)
        key = x.finding.finding_id
        if key in waivers or key not in opened or x.finding != opened[key]:
            raise ValueError("duplicate, unmatched or changed finding")
        waivers[key] = x
    for key, f in opened.items():
        x = waivers.get(key)
        if f.severity == "critical":
            failed.append("critical:" + key)
        elif not x:
            failed.append("unapproved:" + key)
        elif (x.revoked or not x.mitigation_tested or x.approver != "security-1"
              or f.owner in {"security-1", "dbre-1"}
              or not x.issued <= DAY < x.remediation_due <= x.expires <= x.issued + 30
              or (f.data_impact and x.dbre_reviewer != "dbre-1")):
            failed.append("invalid_exception:" + key)
        else:
            accepted.append(key)
    return failed, accepted


def assess(e, findings, exceptions):
    """Internal scorecard. Empty tuples explicitly assert no open items."""
    validate(e, AuditEvidence)
    if e.audit_id not in PROFILES:
        raise ValueError("unknown audit")
    environment, tenant, db = PROFILES[e.audit_id]
    applicable = [k for k in WEIGHTS if db or k != "dbre_integrity"]
    possible = sum(WEIGHTS[k] for k in applicable)
    earned = sum(WEIGHTS[k] for k in applicable if getattr(e, k))
    failed = [k for k in applicable if not getattr(e, k)]
    checks = {
        "tenant_scope": e.tenant == e.authorized_tenant == tenant,
        "environment": e.environment == environment,
        "database_scope": e.databases_in_scope == db,
        "evidence_freshness": e.evidence_current,
        "evidence_provenance": e.evidence_provenance_verified,
        "security_signoff": e.security_signoff,
        "sre_signoff": e.sre_signoff,
        "dbre_signoff": not db or e.dbre_signoff,
    }
    failed.extend(k for k, ok in checks.items() if not ok)
    blocked, accepted = exceptions_for(e.audit_id, findings, exceptions)
    failed.extend(blocked)
    ready = 100 * earned >= 90 * possible and not failed
    return {"decision": "REVIEW_READY" if ready else "NO_GO",
            "score": round(100 * earned / possible, 2), "earned": earned,
            "possible": possible, "failed_controls": failed, "accepted_high": accepted}
