"""Synthetic lease state machine; no cloud operations."""

from dataclasses import dataclass, field

STAGES = (
    "requested",
    "leased",
    "provisioned",
    "tested",
    "cleanup_pending",
    "destroyed",
    "verified",
    "closed",
)


@dataclass
class Lease:
    stages: tuple = field(default=(), init=False)
    quarantined: bool = field(default=False, init=False)

    def advance(self, stage, passed=None, owned_resources=None):
        if self.quarantined:
            raise RuntimeError("lease quarantined")
        expected = STAGES[len(self.stages)] if len(self.stages) < len(STAGES) else None
        if expected is None or stage != expected:
            self.quarantined = True
            raise ValueError("out of order")
        if passed is not True:
            self.quarantined = True
            raise PermissionError("failed stage " + stage)
        if stage in ("verified", "closed") and (
            type(owned_resources) is not int or owned_resources != 0
        ):
            self.quarantined = True
            raise PermissionError("owned resources not independently verified zero")
        self.stages += (stage,)
        return tuple(self.stages)


@dataclass(frozen=True)
class CleanupReview:
    """A separate inventory decision cannot change the original test outcome."""

    run_id: str
    owner: str
    account: str
    inventory_complete: bool
    remaining_ids: tuple
    credentials_revoked: bool

    def cleared(self):
        return (
            self.run_id == "iac087-run-0001"
            and self.owner == "sre-lab"
            and self.account == "offline-test-account"
            and self.inventory_complete is True
            and self.remaining_ids == ()
            and self.credentials_revoked is True
        )
