"""Pure offline release simulation. No external changes."""

from dataclasses import dataclass, field
from gate import STAGES


@dataclass
class Delivery:
    completed: tuple = field(default=(), init=False)
    halted: bool = field(default=False, init=False)
    review: str = field(default="", init=False)

    def advance(self, stage, passed=None, *, review=None):
        if self.halted:
            raise RuntimeError("pipeline halted")
        if len(self.completed) >= len(STAGES) or stage != STAGES[len(self.completed)]:
            self.halted = True
            raise ValueError("invalid stage ordering")
        if (
            passed is not True
            or type(review) is not str
            or not review.strip()
            or (self.review and self.review != review)
        ):
            self.halted = True
            raise PermissionError("missing, failed or changed evidence at " + stage)
        self.review = review
        self.completed += (stage,)
        return self.completed


def reconcile(desired, live, *, writers, auto_sync, self_heal):
    """One already-synced Git revision, one image field, no sync window."""
    if writers != ("argocd",):
        return "ownership-conflict"
    if not all(type(x) is bool for x in (auto_sync, self_heal)):
        raise ValueError("unknown sync settings")
    if not all(isinstance(x, str) and x.strip() for x in (desired, live)):
        raise ValueError("missing image")
    if live == desired:
        return "in-sync"
    return "reconcile-from-git" if auto_sync and self_heal else "review-drift"
