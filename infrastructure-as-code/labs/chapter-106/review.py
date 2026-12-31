"""Synthetic review of a platform proposal. No runner credentials or apply."""

from pathlib import Path
from hashlib import sha256
from datetime import datetime
import re, json, sys
from platform_gate import CATALOG, PlatformRequest, evaluate

ROOT = Path(__file__).parent
NOW = "2026-10-19T12:00:00Z"
REVIEWERS = dict(
    platform="reviewer-1", sre="reviewer-2", security="reviewer-3", dbre="reviewer-4"
)
DATABASE = dict(
    engine="postgresql",
    rpo_minutes=15,
    rto_minutes=60,
    pitr_days=14,
    restore_tested=True,
    classification="restricted",
    retention_owner="payments-data",
)
POLICY = "training-v1"


def unique(pairs):
    d = dict(pairs)
    if len(d) != len(pairs):
        raise ValueError("duplicate key")
    return d


def invalid(_):
    raise ValueError("invalid number")


def read(path):
    return json.loads(
        Path(path).read_text(encoding="utf8"),
        object_pairs_hook=unique,
        parse_float=invalid,
        parse_constant=invalid,
    )


def digest(obj):
    return sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def module_hash():
    root = ROOT / "native"
    files = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    if files != {"main.tf", "modules/service/main.tf"} or any(
        p.is_symlink() for p in root.rglob("*")
    ):
        raise ValueError("unexpected module contents")
    return digest(
        {
            p: sha256((root / p).read_text(encoding="utf8").encode()).hexdigest()
            for p in files
        }
    )


def utc(t):
    if type(t) is not str or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", t
    ):
        raise ValueError("timestamp")
    return datetime.fromisoformat(t[:-1] + "+00:00")


def proposal(service, environment, amount):
    e = CATALOG[service]
    return dict(
        namespace=f"{e.team}-{service}-{environment}",
        state_key=f"{environment}/{e.team}/{service}/{e.region}/terraform.tfstate",
        identity=f"plan-{environment}-{e.team}-{service}",
        cost_center=e.cost_center,
        dbre_required=e.database,
        monthly_usd=amount,
        module_version=e.module_version,
    )


def roles(e):
    return (
        {"platform", "sre"}
        | ({"dbre"} if e.database else set())
        | ({"security"} if e.tier == "critical" else set())
    )


def denied(*fail):
    return dict(decision="NO_GO", failed_controls=list(fail))


def check(d):
    if type(d) is not dict or set(d) != set(
        "request requester revision policy module_digest proposal actions database service_level reviews".split()
    ):
        return denied("schema")
    r = PlatformRequest(**d["request"])
    status = evaluate(r)
    if status["failed_controls"]:
        return status
    e = CATALOG[r.service]
    if d["requester"] != e.owner_id:
        return denied("requester")
    if (
        d["policy"] != POLICY
        or d["module_digest"] != module_hash()
        or type(d["revision"]) is not str
        or not re.fullmatch("[0-9a-f]{40}", d["revision"])
    ):
        return denied("release")
    if digest(d["proposal"]) != digest(
        proposal(r.service, r.environment, r.cost_estimate_usd)
    ):
        return denied("proposal")
    if d["actions"] not in (["create"], ["update"]):
        return denied("change_type")
    if digest(d["database"]) != digest(DATABASE if e.database else None):
        return denied("database")
    if digest(d["service_level"]) != digest(
        dict(
            slo_basis_points=e.slo_basis_points,
            on_call=e.team + "-oncall",
            rollback_tested=True,
        )
    ):
        return denied("service_level")
    reviews = d["reviews"]
    if type(reviews) is not dict or set(reviews) != roles(e):
        return denied("review_roles")
    ref = digest({k: v for k, v in d.items() if k != "reviews"})
    for role, a in reviews.items():
        if (
            type(a) is not dict
            or set(a) != {"actor", "approved", "digest", "at", "expires"}
            or a["actor"] != REVIEWERS[role]
            or a["actor"] == d["requester"]
            or a["approved"] is not True
            or a["digest"] != ref
            or not utc(a["at"]) <= utc(NOW) < utc(a["expires"])
        ):
            return denied("review_" + role)
    return dict(
        **status, roles=sorted(reviews), proposal=d["proposal"], review_digest=ref
    )


def review(d):
    try:
        return check(d)
    except (KeyError, ValueError, TypeError, OSError, RecursionError, OverflowError):
        return denied("invalid_input")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(2)
    try:
        result = review(read(sys.argv[1]))
    except (OSError, ValueError, RecursionError):
        sys.exit(2)
    print(json.dumps(result, sort_keys=True))
    sys.exit(int(result["decision"] != "REVIEW_READY"))
