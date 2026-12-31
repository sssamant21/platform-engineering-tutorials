"""Synthetic evidence replay. No live identities, actions or production approval."""

from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
import hashlib, json, sys
from finops_gate import Candidate, gate, whole, reconcile

ROOT = Path(__file__).parent
NOW = datetime(2026, 10, 8, 4, tzinfo=timezone.utc)
ROLES = {"finance": "f1", "sre": "s1", "dbre": "d1", "change": "c1"}
SCOPE = dict(
    account="training-100", currency="USD", basis="billed", period="2026-09", final=True
)
PLAN = dict(
    resource="training-100-pool",
    environment="staging",
    current=10,
    target=9,
    baseline=100000,
    quote=80000,
    author="a1",
    action="resize",
)
ROWS = [
    dict(id="A", owner="search", cents=49999),
    dict(id="B", owner="orders", cents=40000),
    dict(id="C", owner="shared", cents=10001),
]
LIMITS = dict(
    billing=15,
    allocation=10,
    forecast=10,
    economics=15,
    kubernetes=10,
    recovery=15,
    delivery=15,
    audit=10,
)
CRITICAL = {
    "invoice",
    "restore",
    "slo",
    "rollback",
    "independent",
    "integrity",
    "retention",
    "authorized",
}


def digest(obj):
    data = json.dumps(
        obj, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()
    return hashlib.sha256(data).hexdigest()


def unique(pairs):
    d = dict(pairs)
    if len(d) != len(pairs):
        raise ValueError("duplicate field")
    return d


def invalid(_):
    raise ValueError("invalid number")


def read(path):
    return json.loads(
        Path(path).read_text(encoding="utf8"),
        object_pairs_hook=unique,
        parse_constant=invalid,
        parse_float=invalid,
    )


def allocate(cents, weights):
    if (
        not whole(cents)
        or type(weights) is not dict
        or not weights
        or any(
            type(k) is not str or not k.strip() or not whole(v, 1)
            for k, v in weights.items()
        )
    ):
        raise ValueError("weights")
    total = sum(weights.values())
    result = {k: cents * v // total for k, v in weights.items()}
    order = sorted(weights, key=lambda k: (-(cents * weights[k] % total), k))
    for k in order[: cents - sum(result.values())]:
        result[k] += 1
    return result


def score(points, proof):
    """Training rubric only, never a release signal."""
    if (
        type(points) is not dict
        or set(points) != set(LIMITS)
        or any(not whole(v, 0, LIMITS[k]) for k, v in points.items())
        or type(proof) is not dict
        or set(proof) != CRITICAL
        or not all(v is True for v in proof.values())
    ):
        return "NO_GO"
    return "REVIEW_ONLY" if sum(points.values()) >= 90 else "NO_GO"


def age(stamp):
    if not isinstance(stamp, str) or len(stamp) != 20 or not stamp.isascii():
        raise ValueError("expected YYYY-MM-DDTHH:MM:SSZ")
    when = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return (NOW - when).total_seconds()


def exact(obj, keys):
    if type(obj) is not dict or set(obj) != set(keys.split()):
        raise ValueError("schema")


def contract(hours):
    """Two trial hours, $100 on-demand equivalent per hour for $70/hour."""
    if type(hours) is not list or len(hours) != 2 or not all(whole(v) for v in hours):
        raise ValueError("hourly demand")
    return sum(min(10000, v) - 7000 for v in hours)


def audit(before, units_before, after, units_after, comparable):
    """Linear variable cost illustration, separate from pre-change eligibility."""
    if (
        comparable is not True
        or not all(whole(v, 1) for v in (before, units_before, units_after))
        or not whole(after)
    ):
        return None
    return dict(
        invoice_delta=before - after,
        normalized_benefit=str(Fraction(before * units_after, units_before) - after),
    )


def evaluate(d):
    exact(
        d,
        "scope rows invoice plan allocation exported_at october holdouts recovery workload approvals controls eligible_hours",
    )
    failures = []

    def check(test, name):
        if not test:
            failures.append(name)

    check(digest(d["scope"]) == digest(SCOPE), "scope")
    check(0 <= age(d["exported_at"]) <= 86400, "freshness")
    plan = d["plan"]
    check(digest(plan) == digest(PLAN), "plan")
    if failures:
        return dict(decision="BLOCK", failed=failures)
    check(
        reconcile(d["rows"], d["invoice"])
        and d["invoice"] == plan["baseline"]
        and digest(d["rows"]) == digest(ROWS),
        "ledger",
    )
    amounts = allocate(ROWS[2]["cents"], {"search": 3, "orders": 2})
    for r in ROWS[:2]:
        amounts[r["owner"]] += r["cents"]
    check(
        digest(amounts) == digest(d["allocation"])
        and sum(amounts.values()) == d["invoice"],
        "allocation",
    )
    # Fixed October 1-7 closed-day series. Held-out pairs are forecast, actual.
    days = d["october"]
    if type(days) is not list or len(days) != 7 or not all(whole(x) for x in days):
        raise ValueError("days")
    forecast = Fraction(sum(days) * 31, 7)
    prior = Fraction(sum(days[:-1]), 6)
    check(
        prior > 0
        and not (days[-1] >= prior * Fraction(3, 2) and days[-1] - prior >= 2000),
        "anomaly",
    )
    check(forecast < 125000 * Fraction(4, 5), "budget")
    pairs = d["holdouts"]
    if (
        type(pairs) is not list
        or len(pairs) != 4
        or any(
            type(p) is not list or len(p) != 2 or not all(whole(x, 1) for x in p)
            for p in pairs
        )
    ):
        raise ValueError("holdouts")
    errors = [p - y for p, y in pairs]
    mae = Fraction(sum(map(abs, errors)), len(errors))
    bias = Fraction(sum(errors), len(errors))
    check(mae <= 1000 and abs(bias) <= 500, "forecast")
    w = d["workload"]
    exact(w, "cpu memory bad_requests requests")
    if (
        not all(whole(w[k], 0, 100) for k in ("cpu", "memory"))
        or not whole(w["requests"], 1)
        or not whole(w["bad_requests"], 0, w["requests"])
    ):
        raise ValueError("metrics")
    spare = 100 - Fraction(
        max(w["cpu"], w["memory"]) * plan["current"], plan["target"] - 1
    )
    burn = Fraction(w["bad_requests"] * 1000, w["requests"])
    rec = d["recovery"]
    exact(rec, "backup restore integrity pitr rpo_seconds rto_seconds")
    check(
        all(rec[k] is True for k in ("backup", "restore", "integrity", "pitr"))
        and whole(rec["rpo_seconds"], 0, 300)
        and whole(rec["rto_seconds"], 0, 1800),
        "recovery",
    )
    flags = d["controls"]
    exact(flags, "security retention rollback load_test quorum no_purchase reversible")
    check(all(v is True for v in flags.values()), "controls")
    approvals = d["approvals"]
    exact(approvals, "finance sre dbre change")
    ref = digest({k: v for k, v in d.items() if k != "approvals"})
    for role, who in ROLES.items():
        a = approvals[role]
        exact(a, "actor digest approved at")
        check(
            a["actor"] == who
            and who != plan["author"]
            and a["digest"] == ref
            and a["approved"] is True
            and 0 <= age(a["at"]) <= age(d["exported_at"]),
            role,
        )
    candidate = Candidate(
        plan["baseline"] - plan["quote"],
        w["cpu"],
        spare,
        burn,
        rec["backup"],
        rec["restore"],
        flags["rollback"],
        *(approvals[k]["approved"] for k in ("finance", "sre", "dbre"))
    )
    failures.extend(gate(candidate)["failed"])
    return dict(
        decision="BLOCK" if failures else "STAGING_ONLY",
        failed=sorted(set(failures)),
        allocated_cents=amounts,
        contract_net_cents=contract(d["eligible_hours"]),
        projected_savings_cents=candidate.savings_cents,
        forecast_cents=str(forecast),
        mae_cents=str(mae),
        bias_cents=str(bias),
        spare_pct=str(spare),
        burn=str(burn),
    )


def review(d):
    try:
        return evaluate(d)
    except (TypeError, ValueError, KeyError, OverflowError, RecursionError):
        return dict(decision="BLOCK", failed=["invalid evidence"])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(2)
    try:
        report = review(read(sys.argv[1]))
    except (OSError, ValueError, RecursionError):
        sys.exit(2)
    print(json.dumps(report, sort_keys=True))
    sys.exit(int(report["decision"] != "STAGING_ONLY"))
