"""Offline final SRE/DBRE readiness gate. No production access or certification."""
from dataclasses import dataclass, fields
WEIGHTS={"architecture":10,"identity_and_isolation":10,"iac_state_and_drift":10,
"delivery_and_gitops":10,"policy_and_supply_chain":10,"observability_slos":10,
"incident_and_rollback":10,"disaster_recovery":10,"cost_and_capacity":10,
"dbre_integrity":10}
assert sum(WEIGHTS.values())==100

@dataclass(frozen=True)
class FinalEvidence:
    assessment_id: str
    tenant: str
    authorized_tenant: str
    environment: str
    evidence_verified: bool
    labs_executed: bool
    architecture: bool
    identity_and_isolation: bool
    iac_state_and_drift: bool
    delivery_and_gitops: bool
    policy_and_supply_chain: bool
    observability_slos: bool
    incident_and_rollback: bool
    disaster_recovery: bool
    cost_and_capacity: bool
    dbre_integrity: bool
    databases_in_scope: bool
    security_signoff: bool
    sre_signoff: bool
    dbre_signoff: bool
    critical_findings: int
    unapproved_high_findings: int


ELIGIBLE = "ELIGIBLE_FOR_INDEPENDENT_REVIEW"
PHASES = {"design": 20, "build": 30, "operate": 20, "recover": 20, "audit": 10}


def validate(record, kind):
    if type(record) is not kind:
        raise ValueError("invalid record")
    for field in fields(record):
        value = getattr(record, field.name)
        if type(value) is not field.type:
            raise ValueError(field.name)
        if field.type is str and (not value.strip() or value != value.strip()):
            raise ValueError(field.name)
        if field.type is int and value < 0:
            raise ValueError(field.name)


def assess(e: FinalEvidence):
    """Evaluate mandatory domain evidence for the full, database-backed exam."""
    validate(e, FinalEvidence)
    score = sum(weight for key, weight in WEIGHTS.items() if getattr(e, key))
    failed = [key for key in WEIGHTS if not getattr(e, key)]
    controls = {
        "assessment_scope": e.assessment_id == "FINAL-120",
        "tenant_scope": e.tenant == e.authorized_tenant == "tenant-a",
        "staging_only": e.environment == "stage",
        "database_scope": e.databases_in_scope,
        "evidence_unverified": e.evidence_verified,
        "labs_not_executed": e.labs_executed,
        "security_signoff": e.security_signoff,
        "sre_signoff": e.sre_signoff,
        "dbre_signoff": e.dbre_signoff,
        "critical_findings": e.critical_findings == 0,
        "unapproved_high_findings": e.unapproved_high_findings == 0,
    }
    failed.extend(k for k, ok in controls.items() if not ok)
    return {"decision": ELIGIBLE if score >= 90 and not failed else "NO_GO",
            "score": score, "failed_controls": failed}


@dataclass(frozen=True)
class Record:
    chapter: int
    assessment_id: str
    tenant: str
    environment: str
    release: str
    evidence_id: str
    report_text: str
    collected_day: int
    verified: bool
    passed: bool


@dataclass(frozen=True)
class Signoff:
    role: str
    reviewer: str
    subject: str
    issued_day: int
    expires_day: int
    revoked: bool
    approved: bool


REVIEWERS = {"security": "jo", "sre": "sam", "dbre": "dana"}
DAY = 120
RELEASE = "orders-stage-v1"


def subject(e, phases, records):
    """Stable fingerprint for these typed lab values. No authentication."""
    from dataclasses import asdict
    from hashlib import sha256
    import json

    packet = [asdict(e), phases, [asdict(r) for r in sorted(records, key=lambda r: r.chapter)]]
    return sha256(json.dumps(packet, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def review(e, phases, records, reviews):
    report = assess(e)
    failed = report["failed_controls"]
    if type(phases) is not dict or set(phases) != set(PHASES):
        raise ValueError("five phase marks required")
    for key, limit in PHASES.items():
        if type(phases[key]) is not int or not 0 <= phases[key] <= limit:
            raise ValueError(key)
    report["phase_score"] = sum(phases.values())
    if report["phase_score"] < 90:
        failed.append("phase_score")
    if type(records) is not tuple or type(reviews) is not tuple:
        raise ValueError("explicit record and sign-off tuples required")
    for r in records:
        validate(r, Record)
        if ((r.assessment_id, r.tenant, r.environment, r.release)
                != (e.assessment_id, e.tenant, e.environment, RELEASE)
                or not 0 <= DAY - r.collected_day <= 7 or not r.verified or not r.passed):
            failed.append(f"chapter_{r.chapter}")
    if (len(records) != 4 or {r.chapter for r in records} != {116, 117, 118, 119}
            or len({r.evidence_id for r in records}) != 4
            or len({r.report_text for r in records}) != 4):
        failed.append("evidence_coverage")
    binding = subject(e, phases, records)
    latest = max((r.collected_day for r in records), default=DAY)
    for sign in reviews:
        validate(sign, Signoff)
        if (sign.reviewer != REVIEWERS.get(sign.role) or sign.subject != binding
                or sign.revoked or not sign.approved
                or not latest <= sign.issued_day <= DAY < sign.expires_day <= sign.issued_day + 7):
            failed.append("invalid_signoff:" + sign.role)
    if (len(reviews) != 3 or {s.role for s in reviews} != set(REVIEWERS)
            or len({s.reviewer for s in reviews}) != 3):
        failed.append("reviewer_coverage")
    if failed:
        report["decision"] = "NO_GO"
    return report
