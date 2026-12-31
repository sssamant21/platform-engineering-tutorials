"""Offline tenant authorization gate. No external identity or cloud calls."""

from dataclasses import dataclass

ENVIRONMENTS = {"dev", "stage", "prod"}
ACTIONS = {"plan", "apply", "read", "destroy"}
SENSITIVE = {"apply", "destroy"}


@dataclass(frozen=True)
class AccessRequest:
    principal: str
    principal_tenant: str
    resource_tenant: str
    environment: str
    action: str
    role: str
    workload_identity: bool
    policy_passed: bool
    approval_bound_to_plan: bool
    change_approved: bool
    security_approved: bool
    dbre_approved: bool
    database_resource: bool
    emergency_access: bool
    emergency_ticket_valid: bool
    emergency_expires_in_minutes: int

    destruction_approved: bool = False


TENANTS = ("orders", "billing")
GRANTS = {"reader": {"read"}, "operator": {"read", "plan", "apply"}, "admin": ACTIONS}


def identity(tenant, env, role):
    if role == "operator" and env == "prod":
        return "ci-" + tenant
    return f"{tenant}-{env}-{role}"


DIRECTORY = {
    identity(t, e, r): (t, e, r) for t in TENANTS for e in ENVIRONMENTS for r in GRANTS
}


def authorize(r: AccessRequest):
    """Resolved inputs only. Resource classification is bound in review.py."""
    if type(r) is not AccessRequest or any(
        type(x) is not str or not x.strip() or x != x.strip()
        for x in (
            r.principal,
            r.principal_tenant,
            r.resource_tenant,
            r.environment,
            r.action,
            r.role,
        )
    ):
        raise ValueError("canonical scope required")
    if (
        type(r.emergency_expires_in_minutes) is not int
        or r.emergency_expires_in_minutes < 0
    ):
        raise ValueError("invalid emergency TTL")
    elevated = r.action in SENSITIVE
    checks = dict(
        identity=DIRECTORY.get(r.principal)
        == (r.principal_tenant, r.environment, r.role),
        environment=r.environment in ENVIRONMENTS,
        action=r.action in ACTIONS,
        role=r.role in GRANTS,
        role_scope=r.action in GRANTS.get(r.role, set()),
        tenant_isolation=r.principal_tenant == r.resource_tenant
        and r.resource_tenant in TENANTS,
        workload_identity=r.workload_identity is True,
        policy=r.policy_passed is True,
        plan_binding=not elevated or r.approval_bound_to_plan is True,
        change_approval=not elevated or r.change_approved is True,
        security_approval=r.environment != "prod"
        or not elevated
        or r.security_approved is True,
        dbre_approval=not (r.database_resource and elevated) or r.dbre_approved is True,
        destruction=r.action != "destroy" or r.destruction_approved is True,
        break_glass=(
            r.emergency_access is False
            and r.emergency_ticket_valid is False
            and r.emergency_expires_in_minutes == 0
        )
        or (
            r.emergency_access is True
            and r.emergency_ticket_valid is True
            and 0 < r.emergency_expires_in_minutes <= 60
        ),
    )
    checks["types"] = all(
        type(v) is bool
        for k, v in vars(r).items()
        if k
        not in {
            "principal",
            "principal_tenant",
            "resource_tenant",
            "environment",
            "action",
            "role",
            "emergency_expires_in_minutes",
        }
    )
    failed = [k for k, v in checks.items() if not v]
    return dict(decision="DENY" if failed else "REVIEW_READY", failed=failed)
