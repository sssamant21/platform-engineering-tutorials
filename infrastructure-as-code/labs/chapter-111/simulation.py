"""Single-process training simulation. No command execution or live authorization."""
from dataclasses import dataclass, replace
from remediation_gate import Remediation, evaluate


@dataclass(frozen=True)
class Target:
    tenant: str
    environment: str
    action: str
    artifact: str
    database: bool = False
    security: bool = False


# Stand-ins for an independent inventory, incident registry and approval service.
TARGETS = {
    "runner-7": Target("team-a", "stage", "restart_disposable_runner", "runbook-v4"),
    "catalog-2": Target("team-b", "dev", "reconcile_nonprod_catalog", "catalog-v1"),
    "db-plan": Target("team-b", "prod", "retry_idempotent_plan", "config-v8", True, True),
}
INCIDENTS = {"INC-1": "runner-7", "INC-2": "runner-7", "INC-3": "catalog-2",
             "INC-4": "db-plan", "INC-5": "runner-7"}
REVIEWERS = {"human": "sam", "dbre": "lee", "security": "jo"}


@dataclass(frozen=True)
class Proposal:
    incident: str
    resource: str
    tenant: str
    environment: str
    action: str
    artifact: str


@dataclass(frozen=True)
class Approval:
    proposal: Proposal
    reviewer: str
    issued: int
    expires: int
    revoked: bool = False


def proposal(incident):
    resource = INCIDENTS[incident]
    target = TARGETS[resource]
    return Proposal(incident, resource, target.tenant, target.environment,
                    target.action, target.artifact)


def approved(record, role, request, now):
    return (type(record) is Approval and record.proposal == request
            and record.reviewer == REVIEWERS[role] and record.revoked is False
            and type(record.issued) is int and type(record.expires) is int
            and 0 <= record.issued <= now < record.expires <= record.issued + 10)


class Drill:
    """One simulated reviewer. Times are minutes since drill start."""

    def __init__(self):
        self.seen = set()
        self.active = {}
        self.history = {}
        self.stopped = set()
        self.clock = 0

    def review(self, request, now, observed, approvals=None, healthy=True):
        if type(now) is not int or now < self.clock or type(observed) is not int:
            raise ValueError("invalid drill clock")
        self.clock = now
        if type(request) is not Proposal or type(request.incident) is not str:
            raise ValueError("invalid proposal")
        if request.incident not in INCIDENTS or request != proposal(request.incident):
            return ["scope_or_artifact"]
        resource = request.resource
        target = TARGETS[resource]
        approvals = {} if approvals is None else approvals
        if type(approvals) is not dict or set(approvals) - set(REVIEWERS):
            raise ValueError("invalid approvals")
        signed = {role: approved(approvals.get(role), role, request, now) for role in REVIEWERS}
        # Fixed positive component inputs represent a successful synthetic preflight.
        gate = Remediation(
            incident_id=request.incident, action=request.action, environment=request.environment,
            tenant=request.tenant, approved_tenant=target.tenant, idempotent=True,
            preapproved=True, policy_passed=True, dry_run_passed=True, change_window_open=True,
            rollback_available=True, audit_sink_healthy=True, state_lock_clear=True,
            blast_radius_resources=1, confidence_percent=97, database_affected=target.database,
            security_affected=target.security, human_approved=signed["human"],
            dbre_approved=signed["dbre"], security_approved=signed["security"])
        reasons = evaluate(gate)["failed_controls"]
        history = self.history.get(resource, [])
        checks = {
            "freshness": 0 <= observed <= now <= observed + 5,
            "health": healthy is True,
            "duplicate": request not in self.seen,
            "busy": resource not in self.active,
            "halted": resource not in self.stopped,
            "cooldown": not history or now - history[-1] >= 10,
            "rate": sum(t > now - 60 for t in history) < 2,
        }
        reasons.extend(k for k, ok in checks.items() if not ok)
        if not reasons:
            self.seen.add(request)
            self.active[resource] = request
            self.history.setdefault(resource, []).append(now)
        return reasons

    def finish(self, request, verified):
        if self.active.get(request.resource) != request:
            raise ValueError("no matching reservation")
        del self.active[request.resource]
        if verified is not True:
            self.stopped.add(request.resource)
            return "ESCALATE"
        return "VERIFIED"


if __name__ == "__main__":
    drill = Drill()
    first, second = proposal("INC-1"), proposal("INC-2")
    print("Initial:", drill.review(first, 10, 9) or "REVIEW_READY")
    print("Replay:", drill.review(first, 11, 9))
    print(drill.finish(first, True))
    print("New incident:", drill.review(second, 12, 12))
    print("After cooldown:", drill.review(second, 20, 20) or "REVIEW_READY")
    print(drill.finish(second, None))
    print("Later:", drill.review(proposal("INC-5"), 90, 90))
    print("Changed artifact:", drill.review(replace(first, artifact="other"), 91, 91))
