"""Local example. Identities and approvals are fixtures, never credentials."""

import json, re, sqlite3, sys
from pathlib import Path
from datetime import datetime
from hashlib import sha256
from catalog_gate import CATALOG, CatalogRequest, validate

ROOT = Path(__file__).parent
ACTORS = dict(platform="platform-1", sre="sre-2", dbre="dbre-3", security="security-4")
NOW = "2026-10-19T12:00:00Z"
FIELDS = {"request_id", "service", "environment", "region", "template", "replicas"}
HELP = {
    "schema": "Submit only request_id, service, environment, region, template and replicas.",
    "access": "Use your own service and a permitted development or staging environment.",
    "region": "Select the region approved for this service.",
    "template": "Refresh the catalog and select the supported release.",
    "replicas": "Use a whole replica count between 2 and 6.",
    "capacity": "Critical services require at least three replicas.",
    "budget": "Reduce replica count or request a budget review from FinOps.",
    "conflict": "Fetch the original request or use a new ID for a changed request.",
    "review": "Refresh the plan and collect all required independent reviews.",
    "policy": "Wait for a successful policy check on the current proposal.",
    "changed": "The proposal changed. Generate a new request and obtain fresh reviews.",
    "invalid": "Check the JSON and retry with a valid request.",
}


def deny(code):
    return dict(decision="NO_GO", code=code, message=HELP[code])


def unique(pairs):
    d = dict(pairs)
    if len(d) != len(pairs):
        raise ValueError("duplicate key")
    return d


def invalid(_):
    raise ValueError("numeric type")


def read(path):
    return json.loads(
        Path(path).read_text(encoding="utf8"),
        object_pairs_hook=unique,
        parse_float=invalid,
        parse_constant=invalid,
    )


def fingerprint(obj):
    return sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def utc(x):
    if type(x) is not str or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", x
    ):
        raise ValueError("UTC")
    return datetime.fromisoformat(x[:-1] + "+00:00")


def plan(form, principal):
    if (
        type(form) is not dict
        or set(form) != FIELDS
        or any(type(form[k]) is not str for k in FIELDS - {"replicas"})
        or not re.fullmatch(r"req-[0-9]{3,10}", form["request_id"])
    ):
        return deny("schema")
    name = form["service"]
    env = form["environment"]
    e = CATALOG.get(name)
    if not e or principal != e.requester or env not in ("dev", "stage"):
        return deny("access")
    if form["region"] != e.region:
        return deny("region")
    if form["template"] != e.version:
        return deny("template")
    n = form["replicas"]
    if type(n) is not int or not 2 <= n <= 6:
        return deny("replicas")
    if e.tier == "critical" and n < 3:
        return deny("capacity")
    estimate = 1000 + n * 1000 if e.database else n * 400
    if estimate > e.budget:
        return deny("budget")
    roles = {"platform"}
    if e.tier == "critical":
        roles.add("sre")
    if e.classification in ("confidential", "restricted") or e.tier == "critical":
        roles.add("security")
    if e.database:
        roles.add("dbre")
    entity = dict(
        apiVersion="backstage.io/v1alpha1",
        kind="Component",
        metadata=dict(name=name, namespace="default"),
        spec=dict(
            type="service" if e.database else "website",
            lifecycle="experimental",
            owner="group:default/" + e.owner,
        ),
    )
    output = dict(
        service=name,
        environment=env,
        team=e.owner,
        region=e.region,
        template=e.version,
        replicas=n,
        monthly_usd=estimate,
        cost_center=e.center,
        state_key=f"{env}/{e.owner}/{name}/terraform.tfstate",
        dbre_required=e.database,
    )
    bundle = dict(
        form=form.copy(),
        actor=principal,
        policy="policy-107-v1",
        entity=entity,
        proposal=output,
        roles=sorted(roles),
        catalog=vars(e).copy(),
    )
    return dict(decision="AWAITING_REVIEW", bundle=bundle, digest=fingerprint(bundle))


def review(form, principal, proof):
    r = plan(form, principal)
    if r["decision"] == "NO_GO":
        return r
    if type(proof) is not dict or set(proof) != {
        "digest",
        "policy_passed",
        "rollback_documented",
        "reviews",
    }:
        return deny("review")
    if proof["digest"] != r["digest"]:
        return deny("changed")
    if proof["policy_passed"] is not True or proof["rollback_documented"] is not True:
        return deny("policy")
    approvals = proof["reviews"]
    if type(approvals) is not dict or sorted(approvals) != r["bundle"]["roles"]:
        return deny("review")
    for role, a in approvals.items():
        try:
            if (
                type(a) is not dict
                or set(a) != {"actor", "approved", "digest", "at", "expires"}
                or a["actor"] != ACTORS[role]
                or a["actor"] == principal
                or a["approved"] is not True
                or a["digest"] != r["digest"]
                or not utc(a["at"]) <= utc(NOW) < utc(a["expires"])
            ):
                return deny("review")
        except ValueError:
            return deny("review")
    e = CATALOG[form["service"]]
    resolved = CatalogRequest(
        form["service"],
        e.owner,
        e.center,
        form["environment"],
        e.tier,
        e.classification,
        e.version,
        form["region"] == e.region,
        principal is not None,
        principal == e.requester,
        proof["policy_passed"],
        r["bundle"]["proposal"]["monthly_usd"],
        e.budget,
        "sre" in approvals,
        "security" in approvals,
        e.database,
        "dbre" in approvals,
        e.rpo,
        e.rto,
        proof["rollback_documented"],
    )
    if validate(resolved)["decision"] != "REVIEW_READY":
        return deny("policy")
    return dict(r, decision="REVIEW_READY")


def initialize(db):
    db.execute(
        "CREATE TABLE IF NOT EXISTS requests(actor TEXT, id TEXT, digest TEXT NOT NULL, PRIMARY KEY(actor,id))"
    )


def submit(db, form, principal):
    r = plan(form, principal)
    if r["decision"] == "NO_GO":
        return r
    key = (principal, form["request_id"])
    with db:
        created = db.execute(
            "INSERT INTO requests VALUES(?,?,?) ON CONFLICT(actor,id) DO NOTHING",
            (*key, r["digest"]),
        ).rowcount
        previous = db.execute(
            "SELECT digest FROM requests WHERE actor=? AND id=?", key
        ).fetchone()[0]
        if previous != r["digest"]:
            return deny("conflict")
    return dict(r, reused=not bool(created))


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(2)
    try:
        form = read(sys.argv[1])
        principal = sys.argv[2]
        result = (
            review(form, principal, read(sys.argv[3]))
            if len(sys.argv) == 4
            else plan(form, principal)
        )
    except (ValueError, OSError, RecursionError):
        sys.exit(2)
    print(json.dumps(result, sort_keys=True))
    sys.exit(int(result["decision"] == "NO_GO"))
