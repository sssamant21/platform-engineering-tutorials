"""Offline record review. No identity verification or deployment actions."""

import json, sys, re, sqlite3
from hashlib import sha256
from pathlib import Path
from datetime import datetime, timedelta
from acceptance_gate import Acceptance, assess
from payments import exercise

SCOPE = dict(
    run="dr-105",
    service="payments",
    environment="staging",
    source="east",
    target="west",
    rpo_seconds=900,
    rto_seconds=3600,
    copy_id="west/pay-1155",
)
ROLES = dict(sre="sre-2", dbre="dbre-3")
FLAGS = "immutable_copy independent_keys state_restore kubernetes_restore database_integrity fencing quorum business_transaction rollback evidence".split()
REQUIRED = "authorized scope_verified stop_switch telemetry isolated_copy log_continuity gitops_scoped one_writer no_duplicate_effects slo_healthy security failback_approved failback_reconciled cleanup".split()
ORDER = "point copied impact detected fenced verified promoted payments_reconciled routed transaction validated reconciled return_fenced returned closed".split()
NOW = "2026-10-19T15:00:00Z"


def digest(d):
    return sha256(
        json.dumps(d, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def utc(x):
    if type(x) is not str or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", x
    ):
        raise ValueError("time")
    return datetime.fromisoformat(x[:-1] + "+00:00")


def unique(items):
    values = dict(items)
    if len(values) != len(items):
        raise ValueError("duplicate")
    return values


def invalid(_):
    raise ValueError("invalid number")


def read(path):
    return json.loads(
        Path(path).read_text(encoding="utf8"),
        object_pairs_hook=unique,
        parse_float=invalid,
        parse_constant=invalid,
    )


def exact(obj, keys):
    if type(obj) is not dict or set(obj) != set(keys):
        raise ValueError("schema")


def evaluate(d):
    exact(d, ["scope", "timeline", "checks", "required", "authority", "reviews"])
    if digest(d["scope"]) != digest(SCOPE):
        raise ValueError("scope")
    exact(d["checks"], FLAGS)
    exact(d["required"], REQUIRED)
    exact(d["reviews"], ROLES)
    exact(d["timeline"], ORDER)
    t = {k: utc(d["timeline"][k]) for k in ORDER}
    if (
        any(t[a] > t[b] for a, b in zip(ORDER, ORDER[1:]))
        or not t["fenced"] < t["verified"] < t["promoted"]
        or not t["return_fenced"] < t["returned"]
        or t["closed"] > utc(NOW)
    ):
        raise ValueError("timeline")
    if t["impact"] != utc("2026-10-19T12:00:00Z") or t["transaction"] != utc(
        "2026-10-19T12:24:00Z"
    ):
        raise ValueError("incident mismatch")
    gap = int((t["impact"] - t["point"]).total_seconds())
    elapsed = int((t["validated"] - t["impact"]).total_seconds())
    ref = digest({k: v for k, v in d.items() if k != "reviews"})
    signed = []
    for role, actor in ROLES.items():
        a = d["reviews"][role]
        exact(a, ["actor", "approved", "at", "digest"])
        signed.append(
            a["actor"] == actor
            and a["approved"] is True
            and a["digest"] == ref
            and t["closed"] <= utc(a["at"]) <= utc(NOW)
        )
    checks = d["checks"].copy()
    extra = [k for k in REQUIRED if d["required"][k] is not True]
    if d["authority"] != ["east-1", "none", "west-2", "none", "east-3"]:
        extra.append("writer_sequence")
    if extra:
        checks["evidence"] = False
    # Round up only for the component's whole-minute comparison to integer limits.
    result = assess(
        Acceptance(
            "payments",
            15,
            (gap + 59) // 60,
            60,
            (elapsed + 59) // 60,
            *(checks[k] for k in FLAGS),
            *signed
        )
    )
    result["failed"].extend(extra)
    result.update(gap_seconds=gap, recovery_seconds=elapsed)
    if result["decision"] == "REVIEW_READY":
        proof = exercise()
        if proof["marker"] != d["timeline"]["point"] or proof["reconciled"] is not True:
            raise ValueError("restore evidence")
        result["local_probe"] = proof
    return result


def review(d):
    try:
        return evaluate(d)
    except (
        ValueError,
        KeyError,
        TypeError,
        OverflowError,
        RecursionError,
        OSError,
        sqlite3.Error,
    ):
        return dict(
            decision="NO_GO",
            score=None,
            failed=["invalid evidence or local recovery failure"],
        )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(2)
    try:
        r = review(read(sys.argv[1]))
    except (ValueError, OSError, RecursionError):
        sys.exit(2)
    print(json.dumps(r, sort_keys=True))
    sys.exit(int(r["decision"] != "REVIEW_READY"))
