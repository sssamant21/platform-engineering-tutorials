"""Offline failover authorization model; never controls production routing."""

from dataclasses import dataclass


@dataclass(frozen=True)
class FailoverEvidence:
    primary_fenced: bool
    quorum_verified: bool
    replica_lag_seconds: int
    max_lag_seconds: int
    backup_restorable: bool
    recovery_keys_ready: bool
    target_capacity_ready: bool
    dns_ready: bool
    incident_commander_approved: bool
    dbre_approved: bool
    rollback_plan_ready: bool


def decide(e: FailoverEvidence):
    if type(e) is not FailoverEvidence or any(
        type(x) is not int or x < 0 for x in (e.replica_lag_seconds, e.max_lag_seconds)
    ):
        raise ValueError("lag and limit must be nonnegative whole seconds")
    checks = {
        "fencing": e.primary_fenced is True,
        "quorum": e.quorum_verified is True,
        "lag": e.replica_lag_seconds <= e.max_lag_seconds,
        "backup": e.backup_restorable is True,
        "keys": e.recovery_keys_ready is True,
        "capacity": e.target_capacity_ready is True,
        "dns": e.dns_ready is True,
        "incident_approval": e.incident_commander_approved is True,
        "dbre_approval": e.dbre_approved is True,
        "rollback": e.rollback_plan_ready is True,
    }
    return {
        "decision": "REHEARSAL_READY" if all(checks.values()) else "BLOCK",
        "failed": [k for k, v in checks.items() if not v],
    }
