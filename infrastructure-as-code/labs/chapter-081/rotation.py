"""Offline secret rotation state machine; never touches real secrets."""

from dataclasses import dataclass, field

STAGES = ("prepare", "distribute", "verify", "revoke", "audit")


@dataclass
class Rotation:
    completed: tuple = field(default=(), init=False)
    halted: bool = field(default=False, init=False)

    def advance(self, stage, healthy=None):
        if self.halted:
            raise RuntimeError("rotation halted")
        expected = (
            STAGES[len(self.completed)] if len(self.completed) < len(STAGES) else None
        )
        if expected is None or stage != expected:
            self.halted = True
            raise ValueError("out of order")
        if healthy is not True:
            self.halted = True
            raise PermissionError("rotation gate failed: " + stage)
        self.completed += (stage,)
        return tuple(self.completed)
