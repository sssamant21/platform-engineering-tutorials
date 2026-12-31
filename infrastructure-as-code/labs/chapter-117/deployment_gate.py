"""Offline deployment evidence assessment; never deploys infrastructure."""
from dataclasses import dataclass, fields
from datetime import datetime, timezone, timedelta
from hashlib import sha256
import re

WEIGHTS={"identity_scope":10,"tenant_isolation":10,"plan_integrity":15,
 "policy_passed":10,"dependency_ready":10,"approval_bound":10,
 "observability_ready":10,"rollback_rehearsed":10,"slo_healthy":10,
 "database_recovery_ready":5}
assert sum(WEIGHTS.values())==100
MANDATORY=tuple(k for k in WEIGHTS if k!="database_recovery_ready")

@dataclass(frozen=True)
class DeploymentEvidence:
    change_id: str
    environment: str
    tenant: str
    approved_tenant: str
    submitted_plan_digest: str
    approved_plan_digest: str
    requester: str
    approver: str
    approval_expiry: str
    checked_at: str
    identity_scope: bool
    tenant_isolation: bool
    plan_integrity: bool
    policy_passed: bool
    dependency_ready: bool
    approval_bound: bool
    observability_ready: bool
    rollback_rehearsed: bool
    slo_healthy: bool
    database_recovery_ready: bool
    database_in_scope: bool
    dbre_approved: bool
    security_approved: bool
    sre_approved: bool
    critical_exception_open: bool

    cloud: str
    account: str
    region: str
    state_key: str
    state_version: str
    revision: str
    policy_version: str
    approval_issued: str
    approval_revoked: bool
    window_open: bool
    audit_healthy: bool
    dispatch_stopped: bool


# Training inventory selected by the trusted job, independently of the submission.
# Environment, tenant, cloud, account/subscription/project, region, backend key,
# state version, release, policy, database impact.
TARGETS = {
    "CHG-117": ("prod", "team-a", "aws", "orders-account", "us-east-1",
                "orders/prod", "s17", "orders-v7", "policy-3", True),
    "CHG-118": ("stage", "team-b", "azure", "edge-sub", "eastus",
                "edge/stage", "s11", "edge-v4", "policy-3", False),
    "CHG-119": ("stage", "team-c", "gcp", "search-project", "us-central1",
                "search/stage", "s22", "search-v5", "policy-3", True),
}


def utc_timestamp(value):
    if type(value) is not str or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", value):
        raise ValueError("timestamp must include seconds and offset")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except OverflowError as exc:
        raise ValueError("invalid timestamp") from exc


def digest(data):
    if type(data) is not bytes or not data:
        raise ValueError("expected nonempty plan bytes")
    return "sha256:" + sha256(data).hexdigest()


def assess(e: DeploymentEvidence):
    """Component score for typed assertions. Use preflight for artifact checks."""
    if type(e) is not DeploymentEvidence:
        raise ValueError("expected deployment evidence")
    for field in fields(e):
        v = getattr(e, field.name)
        if type(v) is not field.type or (field.type is str and not v.strip()):
            raise ValueError(field.name)
    if e.change_id not in TARGETS:
        raise ValueError("unknown change")
    expected = TARGETS[e.change_id]
    actual = (e.environment, e.tenant, e.cloud, e.account, e.region, e.state_key,
              e.state_version, e.revision, e.policy_version, e.database_in_scope)
    db = expected[-1]
    now, start, end = map(utc_timestamp, (e.checked_at, e.approval_issued, e.approval_expiry))
    applicable = list(MANDATORY) + (["database_recovery_ready"] if db else [])
    possible = sum(WEIGHTS[k] for k in applicable)
    earned = sum(WEIGHTS[k] for k in applicable if getattr(e, k))
    failed = [k for k in applicable if not getattr(e, k)]
    checks = {
        "target": actual == expected,
        "tenant_binding": e.tenant == e.approved_tenant,
        "plan_digest_binding": e.submitted_plan_digest == e.approved_plan_digest
                               and re.fullmatch(r"sha256:[0-9a-f]{64}", e.submitted_plan_digest),
        "separation_of_duties": e.requester == "requester" and e.approver == "approver",
        "approval_expiry": start <= now < end and end - start <= timedelta(minutes=30),
        "unrevoked": not e.approval_revoked,
        "security_approval": e.security_approved,
        "sre_approval": e.sre_approved,
        "dbre_approval": not db or e.dbre_approved,
        "critical_exception": not e.critical_exception_open,
        "window": e.window_open,
        "audit": e.audit_healthy,
        "dispatch": not e.dispatch_stopped,
    }
    failed.extend(k for k, ok in checks.items() if not ok)
    return {"decision": "REVIEW_READY" if earned * 100 >= possible * 90 and not failed else "NO_GO",
            "score": round(100 * earned / possible, 2), "earned": earned,
            "possible": possible, "failed_controls": failed}


def preflight(job_id, e, plan, approved, clock):
    """Compare with an independently retrieved, immutable training approval."""
    result = assess(e)
    if type(approved) is not DeploymentEvidence:
        raise ValueError("approval required")
    original = assess(approved)
    if (e.change_id != job_id or approved.change_id != job_id
            or original["decision"] != "REVIEW_READY" or approved != e):
        result["failed_controls"].append("approval_record")
    if digest(plan) != e.submitted_plan_digest:
        result["failed_controls"].append("artifact_bytes")
    now = utc_timestamp(clock)
    if not utc_timestamp(e.checked_at) <= now < utc_timestamp(e.approval_expiry):
        result["failed_controls"].append("dispatch_time")
    if result["failed_controls"]:
        result["decision"] = "NO_GO"
    return result
