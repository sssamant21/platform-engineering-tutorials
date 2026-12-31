"""Offline chaos drill acceptance gate. Does not inject faults or call APIs."""

from dataclasses import dataclass


@dataclass(frozen=True)
class DrillEvidence:
    service: str
    blast_radius: str
    authorized: bool
    staging_only: bool
    stop_switch_verified: bool
    baseline_slo_ok: bool
    fault_observed: bool
    recovery_verified: bool
    data_integrity_verified: bool
    rollback_verified: bool
    rpo_observed_seconds: int
    rpo_target_seconds: int
    rto_observed_seconds: int
    rto_target_seconds: int
    dbre_approved: bool
    sre_approved: bool


def assess(d: DrillEvidence):
    if type(d) is not DrillEvidence or any(
        type(v) is not str or not v.strip() or v != v.strip()
        for v in (d.service, d.blast_radius)
    ):
        raise ValueError("service and blast radius required")
    metrics = (
        d.rpo_observed_seconds,
        d.rpo_target_seconds,
        d.rto_observed_seconds,
        d.rto_target_seconds,
    )
    if any(type(x) is not int or x < 0 for x in metrics):
        raise ValueError("recovery times must be nonnegative whole seconds")
    checks = {
        "authorization": d.authorized is True,
        "staging_boundary": d.staging_only is True,
        "stop_switch": d.stop_switch_verified is True,
        "baseline_slo": d.baseline_slo_ok is True,
        "fault_observed": d.fault_observed is True,
        "recovery": d.recovery_verified is True,
        "data_integrity": d.data_integrity_verified is True,
        "rollback": d.rollback_verified is True,
        "rpo": d.rpo_observed_seconds <= d.rpo_target_seconds,
        "rto": d.rto_observed_seconds <= d.rto_target_seconds,
        "dbre_approval": d.dbre_approved is True,
        "sre_approval": d.sre_approved is True,
    }
    return {
        "decision": "REVIEW_READY" if all(checks.values()) else "NO_GO",
        "failed": [key for key, ok in checks.items() if not ok],
    }
