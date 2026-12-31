"""Offline promotion only. Times are seconds on one simulated clock."""

from dataclasses import dataclass, field

STAGES = (
    "source",
    "validate",
    "preview",
    "policy",
    "approve",
    "backup",
    "revalidate",
    "canary",
    "health",
    "audit_ready",
    "promote",
    "audit",
)
TTL = 900


@dataclass
class Promotion:
    completed: tuple = field(default=(), init=False)
    stopped: bool = field(default=False, init=False)
    review: str = field(default="", init=False)
    started: int = field(default=0, init=False)
    last: int = field(default=0, init=False)

    def advance(self, stage, passed=None, *, review=None, now=None):
        if self.stopped:
            raise RuntimeError("promotion stopped")
        if len(self.completed) >= len(STAGES) or STAGES[len(self.completed)] != stage:
            self.stopped = True
            raise ValueError("stage out of order")
        if (
            passed is not True
            or type(now) is not int
            or now < self.last
            or type(review) is not str
            or not review.strip()
            or (self.review and self.review != review)
        ):
            self.stopped = True
            raise PermissionError("missing, failed or changed evidence at " + stage)
        if stage == "preview":
            self.started = now
        if (
            stage in ("approve", "revalidate", "canary", "promote")
            and now - self.started >= TTL
        ):
            self.stopped = True
            raise PermissionError("expired preview at " + stage)
        self.review = review
        self.last = now
        self.completed += (stage,)
        return self.completed
