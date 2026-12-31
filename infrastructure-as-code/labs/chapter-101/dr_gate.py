"""Offline DR policy evaluator. No provider APIs or destructive actions."""

from dataclasses import dataclass
from datetime import datetime, timedelta
import re


@dataclass(frozen=True)
class RecoveryEvidence:
    service: str
    tier: str
    rpo_target_minutes: int
    rto_target_minutes: int
    latest_recoverable_point: str
    outage_started: str
    service_restored: str
    backup_immutable: bool
    restore_test_passed: bool
    state_recoverable: bool
    secrets_recoverable: bool
    region_independent: bool
    owner_approved: bool


def parse_utc(value):
    if type(value) is not str or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|\+00:00)",
        value,
    ):
        raise ValueError("explicit UTC timestamp required")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def evaluate(e):
    """Component only. Contract binding and recovery proof are in rehearsal.py."""
    if (
        type(e) is not RecoveryEvidence
        or any(
            type(v) is not str or not v.strip() or v != v.strip()
            for v in (e.service, e.tier)
        )
        or any(
            type(v) is not int or not 0 <= v <= 5256000
            for v in (e.rpo_target_minutes, e.rto_target_minutes)
        )
    ):
        raise ValueError("invalid recovery contract")
    point, outage, restored = map(
        parse_utc, (e.latest_recoverable_point, e.outage_started, e.service_restored)
    )
    if not point <= outage <= restored:
        raise ValueError("inconsistent recovery timeline")
    gap = outage - point
    elapsed = restored - outage
    checks = dict(
        rpo=gap <= timedelta(minutes=e.rpo_target_minutes),
        rto=elapsed <= timedelta(minutes=e.rto_target_minutes),
        immutable_backup=e.backup_immutable is True,
        restore_test=e.restore_test_passed is True,
        iac_state=e.state_recoverable is True,
        secrets=e.secrets_recoverable is True,
        failure_domain=e.region_independent is True,
        approval=e.owner_approved is True,
    )
    return dict(
        decision="REVIEW_READY" if all(checks.values()) else "NO_GO",
        observed_rpo_minutes=gap.total_seconds() / 60,
        observed_rto_minutes=elapsed.total_seconds() / 60,
        failed_controls=[k for k, v in checks.items() if not v],
    )
