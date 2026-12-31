"""Synthetic backup inventory and restore-readiness gate. No cloud API calls."""

from dataclasses import dataclass
from datetime import datetime, timedelta
import re
from hashlib import sha256


@dataclass(frozen=True)
class RecoveryPoint:
    id: str
    workload: str
    created_utc: str
    checksum_sha256: str
    source_region: str
    replica_region: str
    isolated_account: bool
    immutable_until_utc: str
    restore_verified: bool
    encryption_key_accessible: bool
    state_manifest_present: bool


def utc(value):
    if type(value) is not str or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|\+00:00)",
        value,
    ):
        raise ValueError("explicit UTC required")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def digest(payload: bytes) -> str:
    return sha256(payload).hexdigest()


def token(v):
    return type(v) is str and bool(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", v))


def validate(point, now_utc, max_age_minutes, *, payload, minimum_days=30):
    """Check one destination artifact. Full drill policy lives in drill.py."""
    if (
        type(point) is not RecoveryPoint
        or not token(point.id)
        or not token(point.workload)
        or type(max_age_minutes) is not int
        or not 0 <= max_age_minutes <= 5256000
        or type(minimum_days) is not int
        or not 1 <= minimum_days <= 3650
    ):
        raise ValueError("invalid contract")
    now, created, until = map(
        utc, (now_utc, point.created_utc, point.immutable_until_utc)
    )
    if created > now or until < created:
        raise ValueError("invalid timeline")
    age = now - created
    checks = dict(
        freshness=age <= timedelta(minutes=max_age_minutes),
        checksum=type(payload) is bytes
        and bool(payload)
        and digest(payload) == point.checksum_sha256,
        regional_separation=token(point.source_region)
        and token(point.replica_region)
        and point.source_region != point.replica_region,
        account_isolation=point.isolated_account is True,
        immutability=until > now and until - created >= timedelta(days=minimum_days),
        restore=point.restore_verified is True,
        key_access=point.encryption_key_accessible is True,
        state_manifest=point.state_manifest_present is True,
    )
    failed = [k for k, v in checks.items() if not v]
    return dict(
        decision="NO_GO" if failed else "REVIEW_READY",
        age_minutes=age.total_seconds() / 60,
        failed=failed,
    )
