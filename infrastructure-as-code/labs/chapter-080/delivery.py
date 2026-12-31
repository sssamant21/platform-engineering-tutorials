"""Offline progressive deployment. No external calls."""

from dataclasses import dataclass, field
from math import isfinite
from dr import assess

TARGETS = ("aws", "azure", "gcp")
STAGES = (
    "source",
    "scan",
    "preview",
    "policy",
    "approval",
    "backup",
    "canary",
    "health",
    "audit_ready",
    "promote",
    "audit",
)


def healthy(samples, errors, p99_ms, lag_minutes):
    return (
        type(samples) is int
        and samples >= 1000
        and type(errors) is int
        and 0 <= errors
        and errors * 100 < samples
        and all(
            type(x) is int or (type(x) is float and isfinite(x))
            for x in (p99_ms, lag_minutes)
        )
        and 0 <= p99_ms <= 250
        and 0 <= lag_minutes <= 5
    )


@dataclass
class Delivery:
    completed: tuple = field(default=(), init=False)
    promoted: tuple = field(default=(), init=False)
    halted: bool = field(default=False, init=False)
    artifact: str = field(default="", init=False)
    approval: str = field(default="", init=False)

    def advance(
        self,
        target,
        stage,
        *,
        passed=None,
        artifact=None,
        approval=None,
        dr=None,
        metrics=None,
    ):
        if self.halted:
            raise RuntimeError("delivery halted")
        index, step = divmod(len(self.completed), len(STAGES))
        if index >= len(TARGETS) or (target, stage) != (TARGETS[index], STAGES[step]):
            self.halted = True
            raise ValueError("wrong target or stage")
        valid = (
            passed is True
            and type(artifact) is str
            and artifact.strip()
            and (not self.artifact or artifact == self.artifact)
        )
        if step >= STAGES.index("approval"):
            valid = (
                valid
                and type(approval) is str
                and approval.startswith(target + "-")
                and approval[len(target) + 1 :].strip()
                and (not self.approval or approval == self.approval)
            )
        if stage in ("backup", "promote"):
            valid = valid and not assess(dr)
        if stage in ("health", "promote"):
            valid = (
                valid
                and type(metrics) is dict
                and set(metrics) == {"samples", "errors", "p99_ms", "lag_minutes"}
                and healthy(**metrics)
            )
        if not valid:
            self.halted = True
            raise PermissionError(f"stopped at {target}/{stage}")
        self.artifact = artifact
        if stage == "approval":
            self.approval = approval
        if stage == "promote":
            self.promoted += (target,)
        if stage == "audit":
            self.approval = ""
        self.completed += ((target, stage),)
        return self.completed
