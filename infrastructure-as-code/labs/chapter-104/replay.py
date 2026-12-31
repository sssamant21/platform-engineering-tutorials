"""Review recorded synthetic drill events. Never starts a remote experiment."""

from pathlib import Path
from datetime import datetime, timedelta
import json, sys, sqlite3, re
from chaos_gate import DrillEvidence, assess
from transaction import exercise

SCOPE = dict(
    environment="staging",
    cluster="isolated-104",
    namespace="orders-dr",
    target="orders-0",
    fault="dependency-delay",
    run="dr-104",
)
APPROVALS = dict(owner="orders-owner", security="sec-1", sre="sre-2", dbre="dbre-3")
PREFLIGHT = "authorized stop_switch backup_restored isolated rollback_ready independent_monitor".split()
CONTROL = "stop_available telemetry quorum fenced backup_ok".split()
AFTER = "fault_removed rollback integrity transaction slo single_writer gitops_reconciled sre_signed dbre_signed".split()


def reject(_):
    raise ValueError("invalid number")


def unique(items):
    d = dict(items)
    if len(d) != len(items):
        raise ValueError("duplicate key")
    return d


def read(path):
    return json.loads(
        Path(path).read_text(encoding="utf8"),
        object_pairs_hook=unique,
        parse_float=reject,
        parse_constant=reject,
    )


def exact(obj, keys):
    return type(obj) is dict and set(obj) == set(keys)


def flags(obj, keys):
    return exact(obj, keys) and all(v is True for v in obj.values())


def utc(v):
    if type(v) is not str or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", v
    ):
        raise ValueError("timestamp")
    return datetime.fromisoformat(v[:-1] + "+00:00")


def metrics(m, baseline):
    if not exact(m, ["requests", "errors", "p99_ms"]) or any(
        type(x) is not int for x in m.values()
    ):
        return False
    n, e, p = m["requests"], m["errors"], m["p99_ms"]
    if n < 1000 or not 0 <= e <= n or p <= 0:
        return False
    return e * 1000 <= n and p <= 250 if baseline else e * 100 < n * 2 and p < 500


def denied(phase, reason, slot=None):
    return dict(decision="NO_GO", phase=phase, failed=[reason], slot_seconds=slot)


def monitor(samples):
    """Stop at the first bad observation. Missing expected samples also abort."""
    if type(samples) is not list:
        return denied("ABORT", "stream", 0)
    for i, offset in enumerate((0, 10, 20, 30)):
        if i >= len(samples):
            return denied("ABORT", "missing", offset)
        s = samples[i]
        if not exact(
            s, CONTROL + ["second", "targets", "metrics", "active", "stop_requested"]
        ):
            return denied("ABORT", "schema", offset)
        if type(s["second"]) is not int or s["second"] != offset:
            return denied("ABORT", "cadence", offset)
        if s["stop_requested"] is not False:
            return denied("ABORT", "stop_requested", offset)
        for key in CONTROL:
            if s[key] is not True:
                return denied("ABORT", key, offset)
        if s["targets"] != [SCOPE["target"]]:
            return denied("ABORT", "scope", offset)
        if not metrics(s["metrics"], False):
            return denied("ABORT", "threshold", offset)
        if s["active"] is not (offset < 30):
            return denied("ABORT", "fault_state", offset)
    if len(samples) != 4:
        return denied("ABORT", "extra_sample", 30)
    return None


def review(d):
    if not exact(
        d,
        "scope approvals preflight baseline samples timeline after final score".split(),
    ):
        return denied("BLOCK", "schema")
    if d["scope"] != SCOPE or d["approvals"] != APPROVALS:
        return denied("BLOCK", "scope_or_authorization")
    if not flags(d["preflight"], PREFLIGHT) or not metrics(d["baseline"], True):
        return denied("BLOCK", "preflight")
    stop = monitor(d["samples"])
    if stop:
        return stop
    if not flags(d["after"], AFTER) or not metrics(d["final"], True):
        return denied("REJECT", "recovery")
    if type(d["score"]) is not int or not 90 <= d["score"] <= 100:
        return denied("REJECT", "score")
    keys = "point onset impact alert decision validated".split()
    if not exact(d["timeline"], keys):
        return denied("REJECT", "timeline")
    try:
        point, onset, impact, alert, decision, validated = [
            utc(d["timeline"][k]) for k in keys
        ]
    except ValueError:
        return denied("REJECT", "timeline")
    if not (
        point <= impact
        and onset <= impact <= alert <= decision <= validated
        and validated - onset >= timedelta(seconds=30)
        and impact - onset < timedelta(seconds=30)
    ):
        return denied("REJECT", "timeline")
    gap = int((impact - point).total_seconds())
    elapsed = int((validated - impact).total_seconds())
    if alert - onset > timedelta(seconds=20):
        return denied("REJECT", "detection")
    p = d["preflight"]
    a = d["after"]
    evidence = DrillEvidence(
        "orders",
        "orders-dr/orders-0",
        p["authorized"],
        d["scope"]["environment"] == "staging",
        p["stop_switch"],
        metrics(d["baseline"], True),
        d["samples"][0]["active"],
        a["transaction"],
        a["integrity"],
        a["rollback"],
        gap,
        300,
        elapsed,
        900,
        a["dbre_signed"],
        a["sre_signed"],
    )
    result = assess(evidence)
    result.update(
        phase="REVIEW" if not result["failed"] else "REJECT",
        gap_seconds=gap,
        recovery_seconds=elapsed,
        detection_seconds=int((alert - onset).total_seconds()),
        decision_seconds=int((decision - alert).total_seconds()),
    )
    if not result["failed"]:
        try:
            result["local_probe"] = exercise()
        except (OSError, sqlite3.Error, ValueError):
            return denied("REJECT", "local_probe")
    return result


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(2)
    try:
        report = review(read(sys.argv[1]))
    except (OSError, ValueError, RecursionError):
        sys.exit(2)
    print(json.dumps(report, sort_keys=True))
    sys.exit(int(report["decision"] != "REVIEW_READY"))
