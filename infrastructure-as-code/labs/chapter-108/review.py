"""Offline evidence replay. Directory, resource IDs and review records are synthetic."""

from tenant_gate import (
    AccessRequest,
    authorize,
    DIRECTORY,
    TENANTS,
    ENVIRONMENTS,
    SENSITIVE,
)
from datetime import datetime, timedelta
from pathlib import Path
import hashlib, json, re, sys

ROOT = Path(__file__).parent
NOW = "2026-10-19T12:00:00Z"
REVIEWERS = dict(
    change="change-1", security="security-2", dbre="dbre-3", retirement="owner-4"
)
POLICY = "tenant-policy-v1"


def target(tenant, env, kind):
    return dict(
        tenant=tenant,
        environment=env,
        kind=kind,
        namespace=f"{tenant}-{env}",
        state_key=f"{tenant}/{env}/{kind}/terraform.tfstate",
        key_alias=f"{tenant}-{env}-key",
    )


INVENTORY = {
    f"{t}/{e}/{k}": target(t, e, k)
    for t in TENANTS
    for e in ENVIRONMENTS
    for k in ("web", "postgres")
}


def digest(d):
    return hashlib.sha256(
        json.dumps(d, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def unique(pairs):
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("duplicate key")
    return values


def invalid(_):
    raise ValueError("number")


def read(path):
    return json.loads(
        Path(path).read_text(encoding="utf8"),
        object_pairs_hook=unique,
        parse_constant=invalid,
        parse_float=invalid,
    )


def utc(v):
    if type(v) is not str or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", v
    ):
        raise ValueError("UTC")
    return datetime.fromisoformat(v[:-1] + "+00:00")


def exact(d, keys):
    if type(d) is not dict or set(d) != set(keys):
        raise ValueError("schema")


def deny(reason):
    return dict(decision="DENY", failed=[reason])


def inspect(d):
    exact(
        d,
        [
            "principal",
            "resource",
            "action",
            "workload_identity",
            "plan",
            "policy",
            "reviews",
            "emergency",
        ],
    )
    tenant, env, role = DIRECTORY[d["principal"]]
    resource = INVENTORY[d["resource"]]
    if env != resource["environment"] or tenant != resource["tenant"]:
        return deny("tenant_or_environment")
    action = d["action"]
    db = resource["kind"] == "postgres"
    if d["plan"] != dict(resource=resource, action=action, release="v1.2.3"):
        return deny("plan_scope")
    emergency = d["emergency"]
    ref = digest(
        {k: d[k] for k in ["principal", "resource", "action", "plan", "emergency"]}
        | {"version": POLICY}
    )
    policy = d["policy"]
    exact(policy, ["version", "result", "digest", "evaluated"])
    now = utc(NOW)
    if not (
        policy["version"] == POLICY
        and policy["result"] == "allow"
        and policy["digest"] == ref
        and timedelta(0) <= now - utc(policy["evaluated"]) <= timedelta(minutes=5)
    ):
        return deny("policy")
    roles = set()
    if action in SENSITIVE:
        roles.add("change")
        if env == "prod":
            roles.add("security")
        if db:
            roles.add("dbre")
        if action == "destroy":
            roles.add("retirement")
    ttl = 0
    if emergency is not None:
        exact(emergency, ["id", "issued", "expires", "revoked", "authorized_by"])
        issued, expires = map(utc, [emergency["issued"], emergency["expires"]])
        if not (
            type(emergency["id"]) is str
            and re.fullmatch(r"INC-[0-9]{4,8}", emergency["id"])
            and emergency["revoked"] is False
            and emergency["authorized_by"] == "incident-5"
            and issued <= now < expires
            and expires - issued <= timedelta(hours=1)
        ):
            return deny("emergency")
        ttl = (int((expires - now).total_seconds()) + 59) // 60
        roles.add("security")
    reviews = d["reviews"]
    if type(reviews) is not dict or set(reviews) != roles:
        return deny("review_set")
    for role_name, a in reviews.items():
        exact(a, ["actor", "digest", "approved", "at", "expires"])
        if not (
            a["actor"] == REVIEWERS[role_name]
            and a["digest"] == ref
            and a["approved"] is True
            and utc(policy["evaluated"]) <= utc(a["at"]) <= now < utc(a["expires"])
        ):
            return deny("review_" + role_name)
    r = AccessRequest(
        principal=d["principal"],
        principal_tenant=tenant,
        resource_tenant=resource["tenant"],
        environment=env,
        action=action,
        role=role,
        workload_identity=d["workload_identity"],
        policy_passed=True,
        approval_bound_to_plan=bool(roles),
        change_approved="change" in roles,
        security_approved="security" in roles,
        dbre_approved="dbre" in roles,
        database_resource=db,
        emergency_access=emergency is not None,
        emergency_ticket_valid=emergency is not None,
        emergency_expires_in_minutes=ttl,
        destruction_approved="retirement" in roles,
    )
    return authorize(r)


def review(d):
    try:
        return inspect(d)
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        return deny("invalid_evidence")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(2)
    try:
        r = review(read(sys.argv[1]))
    except (ValueError, OSError, RecursionError):
        sys.exit(2)
    print(json.dumps(r, sort_keys=True))
    sys.exit(int(r["decision"] != "REVIEW_READY"))
