"""Fixtures only. All identities, review records and clock values are invented."""
from dataclasses import replace
from governance_gate import Approval, ChangeRequest, Controls, Ticket, digest, evaluate

NOW = "2026-10-20T12:00:00Z"
START = "2026-10-20T11:55:00Z"
END = "2026-10-20T12:15:00Z"
DATA = b"training plan revision 7"
BASE = ChangeRequest("CHG-114", "team-a", "prod", "workspace-a", "retry_readonly_plan",
                     "alice", "guardrails-v3", digest(DATA), False, "")
SAFE = Controls(identity_verified=True, policy_healthy=True, policy_passed=True,
                audit_healthy=True, dry_run_passed=True, rollback_verified=True,
                scope_limited=True, window_open=True, global_stop=False, tenant_stop=False,
                environment_stop=False, recovery_verified=True)


def records(subject):
    return {role: Approval(subject, user, START, END, False, True)
            for role, user in [("change", "bob"), ("sre", "sam"),
                               ("dbre", "dana"), ("security", "jo")]}


URGENT = replace(BASE, change_id="CHG-115", resource="payments", emergency=True, ticket_id="INC-7")
TICKET = Ticket(URGENT, "INC-7", "Investigate stalled plan", START, "2026-10-20T12:10:00Z", False)


if __name__ == "__main__":
    approvals = records(BASE)
    print("Routine", evaluate(BASE, DATA, approvals, SAFE, NOW))
    print("Changed bytes", evaluate(BASE, DATA + b"!", approvals, SAFE, NOW))
    print("Dispatch stopped", evaluate(BASE, DATA, approvals, replace(SAFE, tenant_stop=True), NOW))
    print("Emergency", evaluate(URGENT, DATA, records(URGENT), SAFE, NOW, TICKET))
    print("At expiry", evaluate(URGENT, DATA, records(URGENT), SAFE, TICKET.expires, TICKET))
