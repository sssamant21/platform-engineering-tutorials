"""Offline stage decisions for a change-bearing plan."""

from dataclasses import dataclass, field

STAGES = (
    "static",
    "init",
    "validate",
    "plan",
    "policy",
    "approval",
    "backup",
    "revalidate",
    "apply",
    "health",
    "audit",
)


@dataclass
class Pipeline:
    completed: tuple = field(default=(), init=False)
    halted: bool = field(default=False, init=False)
    review: str = field(default="", init=False)

    def advance(self, stage, ok=None, *, review=None):
        if self.halted:
            raise RuntimeError("halted")
        if len(self.completed) >= len(STAGES) or STAGES[len(self.completed)] != stage:
            self.halted = True
            raise ValueError("out of order")
        if (
            ok is not True
            or type(review) is not str
            or not review.strip()
            or (self.review and review != self.review)
        ):
            self.halted = True
            raise PermissionError("missing, failed or changed evidence at " + stage)
        self.review = review
        self.completed += (stage,)
        return self.completed
