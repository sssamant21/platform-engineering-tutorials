"""Offline service-catalog request evaluator. No API, deployment or auth side effects."""

from dataclasses import dataclass
import re

NAME = re.compile(r"^[a-z][a-z0-9-]{2,39}$")
TIERS = {"standard", "critical"}
ENVIRONMENTS = {"dev", "stage", "prod"}
DATA_CLASSES = {"public", "internal", "confidential", "restricted"}


@dataclass(frozen=True)
class CatalogRequest:
    service: str
    owner: str
    cost_center: str
    environment: str
    tier: str
    data_class: str
    template_version: str
    region_allowed: bool
    authenticated: bool
    authorized: bool
    policy_passed: bool
    estimated_monthly_cost: int
    approved_budget: int
    sre_approved: bool
    security_approved: bool
    database_requested: bool
    dbre_approved: bool
    rpo_minutes: int
    rto_minutes: int
    rollback_documented: bool


@dataclass(frozen=True)
class Entry:
    owner: str
    center: str
    tier: str
    classification: str
    version: str
    region: str
    budget: int
    database: bool
    rpo: int
    rto: int
    requester: str


CATALOG = {
    "orders-api": Entry(
        "orders-team",
        "CC-100",
        "critical",
        "confidential",
        "v1.2.3",
        "us-east-1",
        5000,
        True,
        15,
        60,
        "dev-11",
    ),
    "search-ui": Entry(
        "discovery",
        "CC-510",
        "standard",
        "internal",
        "v1.4.0",
        "us-west-2",
        2000,
        False,
        0,
        0,
        "dev-22",
    ),
}


def validate(request: CatalogRequest):
    """Evaluate resolved attributes. Do not bind this class to a user form."""
    r = request
    if type(r) is not CatalogRequest or any(
        type(x) is not str
        for x in (
            r.service,
            r.owner,
            r.cost_center,
            r.environment,
            r.tier,
            r.data_class,
            r.template_version,
        )
    ):
        raise ValueError("invalid fields")
    if any(
        type(x) is not int or x < 0
        for x in (
            r.estimated_monthly_cost,
            r.approved_budget,
            r.rpo_minutes,
            r.rto_minutes,
        )
    ):
        raise ValueError("whole nonnegative amounts required")
    e = CATALOG.get(r.service)
    checks = dict(
        service_name=bool(NAME.fullmatch(r.service)) and e is not None,
        owner=e and r.owner == e.owner,
        cost_center=e and r.cost_center == e.center,
        environment=r.environment in ENVIRONMENTS,
        tier=e and r.tier == e.tier and r.tier in TIERS,
        data_class=e
        and r.data_class == e.classification
        and r.data_class in DATA_CLASSES,
        template_pinned=e and r.template_version == e.version,
        region=r.region_allowed is True,
        authentication=r.authenticated is True,
        authorization=r.authorized is True,
        policy=r.policy_passed is True,
        budget=e and r.estimated_monthly_cost <= r.approved_budget == e.budget,
        sre_approval=type(r.sre_approved) is bool
        and (r.environment != "prod" and r.tier != "critical" or r.sre_approved),
        security_approval=type(r.security_approved) is bool
        and (
            r.data_class not in {"confidential", "restricted"}
            and r.tier != "critical"
            or r.security_approved
        ),
        database=e and r.database_requested is e.database,
        dbre_approval=e
        and type(r.dbre_approved) is bool
        and (not e.database or r.dbre_approved),
        recovery_contract=e and (r.rpo_minutes, r.rto_minutes) == (e.rpo, e.rto),
        rollback=r.rollback_documented is True,
    )
    failed = [k for k, ok in checks.items() if not ok]
    return dict(decision="NO_GO" if failed else "REVIEW_READY", failed=failed)
