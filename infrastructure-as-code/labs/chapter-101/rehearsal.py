"""Fixed training drill. Timeline and human attestations are simulated."""

from dr_gate import RecoveryEvidence, evaluate, parse_utc
from restore import restore
import json, sys, sqlite3
from pathlib import Path

CONTROLS = {
    "fenced",
    "keys",
    "authentication",
    "routing",
    "latency",
    "integrity",
    "failback",
    "telemetry",
}
REVIEWERS = {"owner": "orders-owner", "sre": "sre-1", "dbre": "dbre-1"}
CLOCK = parse_utc("2026-10-19T13:30:00Z")


def unique(pairs):
    d = dict(pairs)
    if len(d) != len(pairs):
        raise ValueError("duplicate key")
    return d


def invalid(_):
    raise ValueError("non-integer numeric value")


def read(path):
    return json.loads(
        Path(path).read_text(encoding="utf8"),
        object_pairs_hook=unique,
        parse_constant=invalid,
        parse_float=invalid,
    )


def review(d):
    try:
        if type(d) is not dict or set(d) != {
            "evidence",
            "controls",
            "reviewers",
            "detected",
            "database_ready",
            "reviewed",
            "points",
        }:
            raise ValueError("schema")
        e = RecoveryEvidence(**d["evidence"])
        if (e.service, e.tier, e.rpo_target_minutes, e.rto_target_minutes) != (
            "orders-db",
            "tier-1",
            15,
            60,
        ):
            raise ValueError("contract")
        report = evaluate(e)
        failed = report["failed_controls"]
        start, detected, ready, end, reviewed = map(
            parse_utc,
            [
                e.outage_started,
                d["detected"],
                d["database_ready"],
                e.service_restored,
                d["reviewed"],
            ],
        )
        if not (
            parse_utc("2026-10-19T12:00:00Z")
            == start
            <= detected
            <= ready
            <= end
            <= reviewed
            <= CLOCK
        ):
            raise ValueError("milestones")
        flags = d["controls"]
        if type(flags) is not dict or set(flags) != CONTROLS:
            raise ValueError("controls")
        failed.extend(sorted(k for k in flags if flags[k] is not True))
        if d["reviewers"] != REVIEWERS:
            failed.append("reviewers")
        if type(d["points"]) is not int or not 90 <= d["points"] <= 100:
            failed.append("score")
        proof = restore()
        if not ready <= parse_utc(proof["probe_at"]) <= end:
            raise ValueError("probe outside validation window")
        if (
            parse_utc(proof["point"]) != parse_utc(e.latest_recoverable_point)
            or proof["write_probe"] is not True
        ):
            return dict(decision="NO_GO", failed_controls=["unverified_restore"])
        report["restore"] = proof
        report["decision"] = "NO_GO" if failed else "REVIEW_READY"
        return report
    except (
        TypeError,
        ValueError,
        KeyError,
        RecursionError,
        OverflowError,
        OSError,
        sqlite3.Error,
    ):
        return dict(decision="NO_GO", failed_controls=["invalid_or_unverified"])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(2)
    try:
        result = review(read(sys.argv[1]))
    except (ValueError, OSError, RecursionError):
        sys.exit(2)
    print(json.dumps(result, sort_keys=True))
    sys.exit(int(result["decision"] != "REVIEW_READY"))
