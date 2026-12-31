"""Synthetic decisions only. No Pulumi operations or CI credentials."""

from dataclasses import dataclass, field
from math import isfinite

ORDER = ("validate", "preview", "approve", "canary", "health", "promote")


def healthy(samples, error_rate, p99_ms):
    """Example five-minute canary thresholds. Rates are fractions."""
    return (
        type(samples) is int
        and samples >= 1000
        and all(
            type(x) in (float, int) and (type(x) is int or isfinite(x))
            for x in (error_rate, p99_ms)
        )
        and 0 <= error_rate < 0.01
        and 0 <= p99_ms <= 250
    )


@dataclass
class Pipeline:
    stages: tuple = field(default=(), init=False)
    stopped: bool = field(default=False, init=False)
    review: str = field(default="", init=False)

    def advance(self, stage, *, allowed=None, review=None):
        if self.stopped:
            raise RuntimeError("pipeline already stopped")
        if len(self.stages) >= len(ORDER) or stage != ORDER[len(self.stages)]:
            self.stopped = True
            raise ValueError("out-of-order stage")
        if (
            allowed is not True
            or type(review) is not str
            or not review.strip()
            or (self.review and self.review != review)
        ):
            self.stopped = True
            raise PermissionError("missing, rejected or changed evidence")
        self.review = review
        self.stages += (stage,)
        return self.stages
