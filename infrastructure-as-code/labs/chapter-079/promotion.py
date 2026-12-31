"""Offline environment promotion with synthetic approvals and telemetry."""

from dataclasses import dataclass, field
from math import isfinite

ENVIRONMENTS = ("dev", "staging", "prod")
STAGES = (
    "validate",
    "inventory",
    "dryrun",
    "diff",
    "policy",
    "approve",
    "backup",
    "canary",
    "health",
    "audit_ready",
    "promote",
    "audit",
)


def ownership(writers, controller, prune):
    """An image field has one intended writer. This exercise allows no pruning."""
    return (
        controller in ("argocd", "flux") and writers == (controller,) and prune is False
    )


def healthy(samples, errors, p99_ms, lag_s):
    """Illustrative five-minute window."""
    return (
        type(samples) is int
        and samples >= 1000
        and type(errors) is int
        and 0 <= errors
        and errors * 100 < samples
        and all(
            type(v) is int or (type(v) is float and isfinite(v))
            for v in (p99_ms, lag_s)
        )
        and 0 <= p99_ms <= 250
        and 0 <= lag_s <= 30
    )


@dataclass
class Promotion:
    completed: tuple = field(default=(), init=False)
    promoted: tuple = field(default=(), init=False)
    stopped: bool = field(default=False, init=False)
    review: str = field(default="", init=False)
    artifact: str = field(default="", init=False)

    def advance(
        self,
        environment,
        stage,
        *,
        passed=None,
        review=None,
        artifact=None,
        freeze=None,
    ):
        if self.stopped:
            raise RuntimeError("promotion halted")
        index, step = divmod(len(self.completed), len(STAGES))
        if index >= len(ENVIRONMENTS) or (environment, stage) != (
            ENVIRONMENTS[index],
            STAGES[step],
        ):
            self.stopped = True
            raise ValueError("wrong environment or stage")
        if (
            passed is not True
            or freeze is not False
            or type(review) is not str
            or not review.startswith(environment + "-")
            or not review[len(environment) + 1 :].strip()
            or (self.review and review != self.review)
            or type(artifact) is not str
            or not artifact.strip()
            or (self.artifact and self.artifact != artifact)
        ):
            self.stopped = True
            raise PermissionError(f"stopped at {environment}/{stage}")
        self.review = review
        self.artifact = artifact
        self.completed += ((environment, stage),)
        if stage == "promote":
            self.promoted += (environment,)
        if stage == "audit":
            self.review = ""
        return self.completed
