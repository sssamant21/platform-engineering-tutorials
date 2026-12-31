"""Offline serial rollout. Every stage requires fresh synthetic evidence."""

from dataclasses import dataclass, field
from math import isfinite

TARGETS = ("aws", "azure", "gcp")
ORDER = (
    "validate",
    "preview",
    "approve",
    "backup",
    "canary",
    "health",
    "audit_ready",
    "promote",
    "audit",
)


def healthy(samples, error_rate, p99_ms, lag_s):
    """Five-minute example thresholds for one deployment."""
    numbers = (error_rate, p99_ms, lag_s)
    return (
        type(samples) is int
        and samples >= 1000
        and all(type(v) is int or (type(v) is float and isfinite(v)) for v in numbers)
        and 0 <= error_rate < 0.01
        and 0 <= p99_ms <= 250
        and 0 <= lag_s <= 30
    )


def recovery(last_verified, outage, restored):
    """Seconds on one timeline. Assume an independently verified recovery point."""
    if (
        not all(type(v) is int for v in (last_verified, outage, restored))
        or not 0 <= last_verified <= outage <= restored
    ):
        raise ValueError("missing or inconsistent timeline")
    loss = outage - last_verified
    elapsed = restored - outage
    return dict(
        loss_s=loss, elapsed_s=elapsed, rpo_met=loss <= 300, rto_met=elapsed <= 1800
    )


@dataclass
class Rollout:
    completed: tuple = field(default=(), init=False)
    promoted: tuple = field(default=(), init=False)
    stopped: bool = field(default=False, init=False)
    review: str = field(default="", init=False)

    def advance(self, target, stage, *, passed=None, review=None):
        if self.stopped:
            raise RuntimeError("rollout stopped")
        index, step = divmod(len(self.completed), len(ORDER))
        if index >= len(TARGETS) or (target, stage) != (TARGETS[index], ORDER[step]):
            self.stopped = True
            raise ValueError("unexpected target or stage")
        if (
            passed is not True
            or type(review) is not str
            or not review.strip()
            or not review.startswith(target + "-")
            or not review[len(target) + 1 :].strip()
            or (self.review and review != self.review)
        ):
            self.stopped = True
            raise PermissionError(f"halt at {target}/{stage}")
        self.review = review
        self.completed += ((target, stage),)
        if stage == "promote":
            self.promoted += (target,)
        if stage == "audit":
            self.review = ""
        return self.completed
