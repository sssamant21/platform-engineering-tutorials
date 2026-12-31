"""Typed, synthetic review records only. This module has no executor."""
from dataclasses import dataclass, fields
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import re

LOW_RISK = {"retry_readonly_plan", "restart_disposable_runner", "reconcile_nonprod_catalog"}
POLICY = "guardrails-v3"
# Protected training inventory: tenant, environment, requester, action, DB, security.
INVENTORY = {
    "workspace-a": ("team-a", "prod", "alice", "retry_readonly_plan", False, False),
    "runner-b": ("team-b", "stage", "lee", "restart_disposable_runner", False, False),
    "catalog-b": ("team-b", "dev", "lee", "reconcile_nonprod_catalog", False, False),
    "payments": ("team-a", "prod", "alice", "retry_readonly_plan", True, True),
}
REVIEWERS = {"change": "bob", "sre": "sam", "dbre": "dana", "security": "jo"}


@dataclass(frozen=True)
class ChangeRequest:
    change_id: str
    tenant: str
    environment: str
    resource: str
    action: str
    requester: str
    policy_version: str
    artifact_digest: str
    emergency: bool
    ticket_id: str


@dataclass(frozen=True)
class Approval:
    subject: ChangeRequest
    reviewer: str
    issued: str
    expires: str
    revoked: bool
    approved: bool


@dataclass(frozen=True)
class Ticket:
    subject: ChangeRequest
    incident: str
    justification: str
    issued: str
    expires: str
    revoked: bool


@dataclass(frozen=True)
class Controls:
    identity_verified: bool
    policy_healthy: bool
    policy_passed: bool
    audit_healthy: bool
    dry_run_passed: bool
    rollback_verified: bool
    scope_limited: bool
    window_open: bool
    global_stop: bool
    tenant_stop: bool
    environment_stop: bool
    recovery_verified: bool


def validate(record, kind):
    if type(record) is not kind:
        raise ValueError("wrong record type")
    for field in fields(kind):
        value = getattr(record, field.name)
        if type(value) is not field.type:
            raise ValueError(field.name)
        if field.type is str and field.name != "ticket_id" and not value.strip():
            raise ValueError(field.name)
        if field.type is ChangeRequest:
            validate(value, ChangeRequest)


def parse_utc(value):
    # This exercise accepts whole seconds and explicit offsets only.
    if type(value) is not str or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", value):
        raise ValueError("expected timestamp with offset")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except OverflowError as exc:
        raise ValueError("timestamp out of range") from exc


def current(record, now, minutes):
    start, end = parse_utc(record.issued), parse_utc(record.expires)
    return not record.revoked and start <= now < end and end - start <= timedelta(minutes=minutes)


def digest(artifact):
    if type(artifact) is not bytes or not artifact:
        raise ValueError("artifact bytes required")
    return "sha256:" + sha256(artifact).hexdigest()


def evaluate(request, artifact, approvals, controls, clock, ticket=None):
    validate(request, ChangeRequest)
    validate(controls, Controls)
    now = parse_utc(clock)
    if type(approvals) is not dict or set(approvals) - set(REVIEWERS):
        raise ValueError("invalid approval set")
    for record in approvals.values():
        validate(record, Approval)
    if ticket is not None:
        validate(ticket, Ticket)
    profile = INVENTORY.get(request.resource)
    if not profile:
        return {"decision": "NO_GO", "failed_controls": ["unknown_resource"]}
    tenant, env, owner, action, database, security = profile
    checks = {
        "tenant_scope": request.tenant == tenant,
        "environment": request.environment == env,
        "identity": controls.identity_verified and request.requester == owner,
        "action_allowlist": request.action == action and action in LOW_RISK,
        "catalog_scope": request.action != "reconcile_nonprod_catalog" or request.environment != "prod",
        "plan_binding": request.artifact_digest == digest(artifact),
        "policy": controls.policy_healthy and controls.policy_passed and request.policy_version == POLICY,
        "kill_switch": not (controls.global_stop or controls.tenant_stop or controls.environment_stop),
        "audit": controls.audit_healthy,
        "dry_run": controls.dry_run_passed,
        "rollback": controls.rollback_verified,
        "scope": controls.scope_limited,
        "window": controls.window_open,
        "recovery": not database or controls.recovery_verified,
    }
    required = {"change"}
    if env == "prod" or request.emergency:
        required.add("sre")
    if database:
        required.add("dbre")
    if security or request.emergency:
        required.add("security")
    if request.emergency:
        checks["break_glass"] = bool(
            ticket and ticket.subject == request and request.ticket_id == ticket.incident
            and re.fullmatch(r"INC-[0-9]+", ticket.incident) and current(ticket, now, 15))
    else:
        checks["break_glass"] = ticket is None and request.ticket_id == ""
    reviewers = [a.reviewer for a in approvals.values()]
    checks["separation_of_duties"] = (request.requester not in reviewers
                                      and len(set(reviewers)) == len(reviewers))
    for role in sorted(required | set(approvals)):
        record = approvals.get(role)
        checks[role] = bool(record and record.reviewer == REVIEWERS[role]
                            and record.subject == request and record.approved
                            and current(record, now, 30))
    failed = [name for name, passed in checks.items() if not passed]
    return {"decision": "NO_GO" if failed else "REVIEW_READY", "failed_controls": failed}
