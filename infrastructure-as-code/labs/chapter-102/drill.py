"""Offline inventory, copy verification and SQLite recovery exercise."""

from contextlib import closing
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import json, sqlite3, sys, shutil
from backup_gate import RecoveryPoint, digest, utc, validate

OUTAGE = "2026-10-19T12:00:00Z"
REVIEW = utc("2026-10-19T13:15:00Z")
SCOPE = dict(
    workload="payments",
    source_account="app-102",
    destination_account="vault-102",
    source_region="us-east-1",
    replica_region="us-west-2",
)
APPROVERS = dict(owner="payments-owner", dbre="recovery-dbre", sre="service-sre")
SLOTS = {"rp-1130": "2026-10-19T11:30:00Z", "rp-1145": "2026-10-19T11:45:00Z"}
PAYMENTS = [
    (1, SLOTS["rp-1130"], 500),
    (2, SLOTS["rp-1145"], 700),
    (3, "2026-10-19T11:57:00Z", 300),
]
FLAGS = {
    "locked",
    "independent_key",
    "isolated_identity",
    "state_recovered",
    "log_chain",
    "application_verified",
    "fenced",
    "retention_reviewed",
}


def unique(pairs):
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("duplicate key")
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


def exact(d, fields):
    if type(d) is not dict or set(d) != set(fields.split()):
        raise ValueError("schema")


def inventory(jobs):
    if type(jobs) is not list or len(jobs) != len(SLOTS):
        raise ValueError("missing scheduled job")
    seen = set()
    for j in jobs:
        exact(j, "id point destination_id finished status locked_until")
        key = j["id"]
        if (
            key in seen
            or j["point"] != SLOTS[key]
            or j["destination_id"] != "vault-102/" + key
        ):
            raise ValueError("lineage")
        seen.add(key)
        point, end, expiry = map(utc, (j["point"], j["finished"], j["locked_until"]))
        if (
            j["status"] != "COMPLETE"
            or not point <= end <= utc(OUTAGE)
            or end - point > timedelta(minutes=10)
        ):
            raise ValueError("copy")
        if expiry - end < timedelta(days=30) or expiry <= REVIEW:
            raise ValueError("retention")
    return max(jobs, key=lambda j: utc(j["point"]))


def exercise(d, *, damaged=False, bad_value=False):
    exact(d, "scope jobs controls approvers points restored tested_id")
    if d["scope"] != SCOPE or d["approvers"] != APPROVERS:
        raise ValueError("scope or approvals")
    if type(d["points"]) is not int or not 90 <= d["points"] <= 100:
        raise ValueError("score")
    flags = d["controls"]
    if (
        type(flags) is not dict
        or set(flags) != FLAGS
        or not all(x is True for x in flags.values())
    ):
        raise ValueError("controls")
    j = inventory(d["jobs"])
    if d["tested_id"] != j["destination_id"]:
        raise ValueError("restore identity")
    end = utc(d["restored"])
    if not utc(OUTAGE) <= end <= REVIEW:
        raise ValueError("timeline")
    elapsed = end - utc(OUTAGE)
    with TemporaryDirectory() as folder:
        root = Path(folder)
        source = root / "primary.db"
        backup = root / "source-copy.db"
        replica = root / (j["id"] + ".db")
        recovered = root / "restored.db"
        with closing(sqlite3.connect(source)) as db:
            db.execute(
                "CREATE TABLE payments(id INTEGER PRIMARY KEY, committed TEXT NOT NULL, cents INTEGER NOT NULL)"
            )
            with db:
                db.executemany("INSERT INTO payments VALUES(?,?,?)", PAYMENTS[:2])
                if bad_value:
                    db.execute("UPDATE payments SET cents=10 WHERE id=1")
            with closing(sqlite3.connect(backup)) as dest:
                db.backup(dest)
            with db:
                db.execute("INSERT INTO payments VALUES(?,?,?)", PAYMENTS[2])
            ids = {row[0] for row in db.execute("SELECT id FROM payments")}
        expected = digest(backup.read_bytes())
        shutil.copyfile(backup, replica)
        if damaged:
            replica.write_bytes(b"truncated")
        payload = replica.read_bytes()
        if digest(payload) != expected:
            raise ValueError("checksum")
        with closing(
            sqlite3.connect(replica.as_uri() + "?mode=ro", uri=True)
        ) as src, closing(sqlite3.connect(recovered)) as db:
            src.backup(db)
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("integrity")
            rows = db.execute("SELECT * FROM payments ORDER BY id").fetchall()
            if rows != PAYMENTS[:2] or rows[-1][1] != j["point"]:
                raise ValueError("payment mismatch")
            with db:
                db.execute("INSERT INTO payments VALUES (4,?,100)", (d["restored"],))
        with closing(sqlite3.connect(recovered)) as db:
            if db.execute("SELECT cents FROM payments WHERE id=4").fetchone() != (100,):
                raise ValueError("write probe")
        p = RecoveryPoint(
            j["id"],
            SCOPE["workload"],
            rows[-1][1],
            expected,
            SCOPE["source_region"],
            SCOPE["replica_region"],
            flags["isolated_identity"],
            j["locked_until"],
            True,
            flags["independent_key"],
            flags["state_recovered"],
        )
        report = validate(p, OUTAGE, 30, payload=payload)
        if elapsed > timedelta(minutes=60):
            report["decision"] = "NO_GO"
            report["failed"].append("rto")
        report.update(
            tested_id=j["destination_id"],
            missing_ids=sorted(ids - {r[0] for r in rows}),
            recovery_minutes=elapsed.total_seconds() / 60,
            copy_seconds=(utc(j["finished"]) - utc(j["point"])).total_seconds(),
        )
        return report


def review(d, **options):
    try:
        return exercise(d, **options)
    except (
        ValueError,
        KeyError,
        TypeError,
        sqlite3.Error,
        OSError,
        OverflowError,
        RecursionError,
    ) as exc:
        reason = (
            str(exc)
            if isinstance(exc, ValueError)
            and str(exc)
            in {
                "checksum",
                "payment mismatch",
                "lineage",
                "copy",
                "retention",
                "scope or approvals",
                "score",
                "controls",
                "restore identity",
                "timeline",
                "integrity",
                "write probe",
                "missing scheduled job",
            }
            else "invalid evidence or restore failure"
        )
        return dict(decision="NO_GO", failed=[reason])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(2)
    try:
        report = review(read(sys.argv[1]))
    except (ValueError, OSError, RecursionError):
        sys.exit(2)
    print(json.dumps(report, sort_keys=True))
    sys.exit(int(report["decision"] != "REVIEW_READY"))
