"""Offline fail-closed promotion sequence. No cloud apply."""

from dataclasses import dataclass, field

STAGES = (
    "source",
    "preview",
    "scan",
    "policy",
    "approval",
    "backup",
    "canary",
    "health",
    "promote",
    "audit",
)


@dataclass
class Promotion:
    completed: tuple = field(default=(), init=False)
    halted: bool = field(default=False, init=False)

    def advance(self, stage, passed=None):
        if self.halted:
            raise RuntimeError("halted")
        expected = (
            STAGES[len(self.completed)] if len(self.completed) < len(STAGES) else None
        )
        if expected is None or stage != expected:
            self.halted = True
            raise ValueError("out of order")
        if passed is not True:
            self.halted = True
            raise PermissionError("failed gate " + stage)
        self.completed += (stage,)
        return tuple(self.completed)
