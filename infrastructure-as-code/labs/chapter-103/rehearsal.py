"""Synthetic incident evidence and local single-writer rehearsal only."""

from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime, timedelta
import json, re, sys, sqlite3
from failover_gate import FailoverEvidence, decide
from authority import demonstrate

SCOPE = dict(
    service="orders",
    environment="staging",
    source="east",
    target="west",
    incident="dr-103",
    epoch=1,
)
ROLES = dict(commander="ic-1", sre="sre-2", dbre="dbre-3")
FLAGS = {
    "security",
    "state_owner",
    "gitops_scoped",
    "integrity",
    "slo",
    "transaction",
    "failback_reconciled",
    "failback_approved",
}
ORDER = "impact detected fenced observed promoted routed validated".split()


def utc(x):
    if type(x) is not str or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z", x
    ):
        raise ValueError("UTC required")
    return datetime.fromisoformat(x[:-1] + "+00:00")


def unique(items):
    values = dict(items)
    if len(values) != len(items):
        raise ValueError("duplicate")
    return values


def invalid(_):
    raise ValueError("non-integer")


def read(path):
    return json.loads(
        Path(path).read_text(encoding="utf8"),
        object_pairs_hook=unique,
        parse_float=invalid,
        parse_constant=invalid,
    )


def exact(d, keys):
    if type(d) is not dict or set(d) != set(keys):
        raise ValueError("schema")


def inspect(d):
    exact(
        d,
        "scope approvals controls gate timeline marker fence_receipt lag_sampled score".split(),
    )
    e = FailoverEvidence(**d["gate"])
    failed = decide(e)["failed"]

    def require(ok, name):
        if not ok:
            failed.append(name)

    require(d["scope"] == SCOPE and type(d["scope"]["epoch"]) is int, "scope")
    require(d["approvals"] == ROLES, "approvals")
    require(e.max_lag_seconds == 15, "lag_policy")
    require(type(d["score"]) is int and 90 <= d["score"] <= 100, "score")
    exact(d["controls"], FLAGS)
    failed.extend(sorted(k for k in FLAGS if d["controls"][k] is not True))
    exact(d["timeline"], ORDER)
    t = {k: utc(d["timeline"][k]) for k in ORDER}
    if (
        not all(t[a] <= t[b] for a, b in zip(ORDER, ORDER[1:]))
        or t["impact"] != utc("2026-10-19T12:00:00Z")
        or t["validated"] > utc("2026-10-19T14:00:00Z")
    ):
        raise ValueError("timeline")
    receipt = d["fence_receipt"]
    exact(
        receipt,
        "incident service source epoch method result observer observed_at".split(),
    )
    require(
        receipt
        == dict(
            incident="dr-103",
            service="orders",
            source="east",
            epoch=1,
            method="storage-deny",
            result="confirmed",
            observer="monitor-4",
            observed_at=d["timeline"]["observed"],
        )
        and type(receipt["epoch"]) is int,
        "fence_receipt",
    )
    require(
        t["fenced"] < t["observed"] < t["promoted"]
        and t["promoted"] - t["observed"] <= timedelta(seconds=30),
        "fence_window",
    )
    sampled = utc(d["lag_sampled"])
    require(
        t["observed"] <= sampled <= t["promoted"]
        and t["promoted"] - sampled <= timedelta(seconds=10),
        "stale_lag",
    )
    point = utc(d["marker"])
    if point > t["impact"]:
        raise ValueError("future recovery point")
    gap = t["impact"] - point
    duration = t["validated"] - t["impact"]
    require(gap <= timedelta(seconds=30), "rpo")
    require(duration <= timedelta(minutes=60), "rto")
    return dict(
        decision="BLOCK" if failed else "REHEARSAL_READY",
        failed=failed,
        gap_seconds=gap.total_seconds(),
        recovery_seconds=duration.total_seconds(),
    )


def review(d):
    try:
        report = inspect(d)
        if not report["failed"]:
            with TemporaryDirectory() as folder:
                report.update(demonstrate(Path(folder) / "authority.db"))
        return report
    except (
        TypeError,
        ValueError,
        KeyError,
        OverflowError,
        RecursionError,
        OSError,
        sqlite3.Error,
    ):
        return dict(decision="BLOCK", failed=["invalid evidence or rehearsal failure"])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(2)
    try:
        report = review(read(sys.argv[1]))
    except (OSError, ValueError, RecursionError):
        sys.exit(2)
    print(json.dumps(report, sort_keys=True))
    sys.exit(int(report["decision"] != "REHEARSAL_READY"))
