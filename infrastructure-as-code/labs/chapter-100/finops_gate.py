from fractions import Fraction
from dataclasses import dataclass


@dataclass(frozen=True)
class Candidate:
    savings_cents: int
    p99_cpu: float
    failover_headroom: float
    slo_burn: float
    backup_ok: bool
    restore_ok: bool
    rollback_ok: bool
    finance_ok: bool
    sre_ok: bool
    dbre_ok: bool


def whole(x, lo=0, hi=10**12):
    return type(x) is int and lo <= x <= hi


def label(x):
    return (
        type(x) is str
        and x.isascii()
        and x.isprintable()
        and x == x.strip()
        and 0 < len(x) <= 80
    )


def reconcile(rows, invoice_cents):
    """Nonnegative, normalized line amounts. Signed adjustments are upstream."""
    if type(rows) is not list or not rows or not whole(invoice_cents):
        raise ValueError("invalid ledger")
    ids = set()
    for r in rows:
        if (
            type(r) is not dict
            or set(r) != {"id", "owner", "cents"}
            or not label(r["id"])
            or r["id"] in ids
            or not label(r["owner"])
            or not whole(r["cents"])
        ):
            raise ValueError("invalid row")
        ids.add(r["id"])
    return sum(r["cents"] for r in rows) == invoice_cents


def metric(v, low, high):
    return type(v) in (int, float, Fraction) and low <= v <= high


def gate(c):
    """Component check only. Use capstone.review for joined evidence."""
    if type(c) is not Candidate:
        return {"decision": "BLOCK", "failed": ["candidate"]}
    checks = dict(
        savings=whole(c.savings_cents, 1),
        peak=metric(c.p99_cpu, 0, 70),
        failover=metric(c.failover_headroom, 30, 100),
        slo=metric(c.slo_burn, 0, 1),
    )
    for name in ("backup", "restore", "rollback", "finance", "sre", "dbre"):
        checks[name] = getattr(c, name + "_ok") is True
    failed = [k for k, v in checks.items() if not v]
    return {"decision": "BLOCK" if failed else "STAGING_ONLY", "failed": failed}
