"""Offline golden-path request gate; never provisions infrastructure."""

from dataclasses import dataclass

ALLOWED_ENVIRONMENTS = frozenset({"dev", "stage"})
APPROVED_REGIONS = frozenset({"us-east-1", "us-west-2"})
APPROVED_TIERS = frozenset({"standard", "critical"})
MAX_MONTHLY_BUDGET_USD = 100000


@dataclass(frozen=True)
class PlatformRequest:
    team: str
    service: str
    environment: str
    region: str
    tier: str
    module_version_pinned: bool
    workload_identity_enabled: bool
    secrets_externalized: bool
    state_encrypted: bool
    state_locked: bool
    policy_checks_passed: bool
    plan_reviewed: bool
    cost_estimate_usd: int
    budget_approved: bool
    sre_approved: bool
    dbre_approved: bool
    contains_database: bool


@dataclass(frozen=True)
class Entry:
    team: str
    tier: str
    region: str
    owner_id: str
    cost_center: str
    budget: int
    database: bool
    module_version: str
    slo_basis_points: int


# Trusted training inputs. Never load policy from the submitted request.
CATALOG = {
    "payments-api": Entry(
        "checkout",
        "critical",
        "us-east-1",
        "dev-11",
        "cc-410",
        10000,
        True,
        "2.3.1",
        9995,
    ),
    "search-ui": Entry(
        "discovery",
        "standard",
        "us-west-2",
        "dev-22",
        "cc-510",
        2000,
        False,
        "1.4.0",
        9990,
    ),
}


def evaluate(request: PlatformRequest):
    if type(request) is not PlatformRequest or any(
        type(v) is not str or not v.strip() or v != v.strip()
        for v in (
            request.team,
            request.service,
            request.environment,
            request.region,
            request.tier,
        )
    ):
        raise ValueError("canonical service and scope required")
    if type(request.cost_estimate_usd) is not int or request.cost_estimate_usd < 0:
        raise ValueError("nonnegative whole USD required")
    entry = CATALOG.get(request.service)
    checks = dict(
        catalog=entry is not None,
        owner=entry is not None and request.team == entry.team,
        environment=request.environment in ALLOWED_ENVIRONMENTS,
        region=entry is not None
        and request.region in APPROVED_REGIONS
        and request.region == entry.region,
        tier=entry is not None
        and request.tier in APPROVED_TIERS
        and request.tier == entry.tier,
        classification=entry is not None
        and request.contains_database is entry.database,
        pinned_module=request.module_version_pinned is True,
        workload_identity=request.workload_identity_enabled is True,
        external_secrets=request.secrets_externalized is True,
        encrypted_state=request.state_encrypted is True,
        state_lock=request.state_locked is True,
        policy=request.policy_checks_passed is True,
        plan_review=request.plan_reviewed is True,
        budget=entry is not None
        and request.budget_approved is True
        and request.cost_estimate_usd <= min(entry.budget, MAX_MONTHLY_BUDGET_USD),
        sre_approval=request.sre_approved is True,
        dbre_approval=entry is not None
        and type(request.dbre_approved) is bool
        and (not entry.database or request.dbre_approved),
    )
    failed = [k for k, v in checks.items() if not v]
    return dict(decision="NO_GO" if failed else "REVIEW_READY", failed_controls=failed)
