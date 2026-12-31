"""Local SQLite training model. No queue, provider, network or executor."""
from contextlib import contextmanager, closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from workflow_gate import WorkflowEvent, evaluate

FIXTURE = Path(__file__).with_name("event.json")
SCOPE = ("tenant", "source", "environment", "action", "resource", "correlation_id")
EXPECTED = ("payments", "iac-plan-controller", "stage", "retry_readonly_plan",
            "staging-workspace", "INC-1234")
# Independently issued training record, valid at seconds [1000, 1300).
APPROVED = EXPECTED + ("revision-7",)


def connect(path):
    db = sqlite3.connect(path, isolation_level=None, timeout=5)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS inbox(
            source TEXT, event TEXT, body TEXT, PRIMARY KEY(source,event));
        CREATE TABLE IF NOT EXISTS jobs(
            intent TEXT PRIMARY KEY, artifact TEXT, state TEXT, retries INTEGER,
            earliest INTEGER, last_time INTEGER);
        CREATE TABLE IF NOT EXISTS audit(
            seq INTEGER PRIMARY KEY, intent TEXT, at_time INTEGER, status TEXT);
        CREATE TABLE IF NOT EXISTS dlq(intent TEXT PRIMARY KEY, reason TEXT);
    """)
    return db


@contextmanager
def write(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.execute("COMMIT")
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise


def ingest(db, event, now, principal):
    fields = set(SCOPE) | {"schema_version", "event_id", "artifact", "observed_at", "trace_id"}
    if type(event) is not dict or set(event) != fields:
        raise ValueError("schema")
    if any(type(event[k]) is not str or not event[k].strip() for k in fields - {"observed_at"}):
        raise ValueError("invalid string")
    if any(type(t) is not int or not 0 <= t < 2**63 for t in (now, event["observed_at"])):
        raise ValueError("clock")
    scope = tuple(event[k] for k in SCOPE)
    if event["schema_version"] != "1.0" or principal != event["source"] or scope != EXPECTED:
        raise ValueError("source or scope")
    if not 0 <= now - event["observed_at"] <= 300:
        raise ValueError("stale or future event")
    intent = json.dumps(scope)
    body = json.dumps(event, sort_keys=True)
    with write(db):
        pair = (principal, event["event_id"])
        old = db.execute("SELECT body FROM inbox WHERE source=? AND event=?", pair).fetchone()
        if old and old[0] != body:
            raise ValueError("event ID collision")
        job = db.execute("SELECT artifact FROM jobs WHERE intent=?", (intent,)).fetchone()
        if job and job[0] != event["artifact"]:
            raise ValueError("intent conflict")
        if not old:
            db.execute("INSERT INTO inbox VALUES(?,?,?)", (*pair, body))
        status = "duplicate" if job else "received"
        if not job:
            db.execute("INSERT INTO jobs VALUES(?,?,'received',0,?,?)",
                       (intent, event["artifact"], now, now))
        db.execute("INSERT INTO audit VALUES(NULL,?,?,?)", (intent, now, status))
    return intent, status


def advance(db, intent, expected, step, now, *, generation=0, policy=True, verified=False, healthy=False):
    """Internal steps only. Retry applies to a known pre-dispatch failure."""
    if type(now) is not int or not 0 <= now < 2**63:
        raise ValueError("clock")
    with write(db):
        row = db.execute("SELECT artifact,state,retries,earliest,last_time FROM jobs WHERE intent=?",
                         (intent,)).fetchone()
        if not row or row[1] != expected or now < row[4]:
            raise ValueError("stale worker or clock")
        artifact, state, retries, earliest, _ = row
        if step in {"executing", "retry"} and (type(generation) is not int or generation != retries):
            raise ValueError("stale retry generation")
        if step in {"executing", "retry"} and now < earliest:
            raise ValueError("backoff")
        if step == "retry" and state != "approved":
            raise ValueError("retry only before dispatch")
        exhausted = step == "retry" and retries >= 3
        dest = "failed" if exhausted else ("executing" if step == "retry" else step)
        gate = WorkflowEvent(
            event_id="internal", correlation_id=EXPECTED[-1], tenant="payments",
            authorized_tenant="payments", source=EXPECTED[1], action=EXPECTED[3],
            environment="stage", current_state=state, next_state=dest,
            signature_verified=True, replay_protected=True, idempotency_key_present=True,
            policy_passed=policy, audit_available=True, approval_present=True,
            dry_run_passed=True, rollback_ready=True, max_retries=3,
            attempted_retries=retries, database_affected=False, dbre_approved=False,
            security_affected=False, security_approved=False, effect_verified=verified,
            slo_healthy=healthy, approval_current=1000 <= now < 1300,
            binding_verified=tuple(json.loads(intent)) + (artifact,) == APPROVED)
        result = evaluate(gate)
        if result["decision"] == "NO_GO":
            raise ValueError(result["failed_controls"])
        status = dest
        if exhausted:
            db.execute("INSERT INTO dlq VALUES(?, 'retry budget exhausted')", (intent,))
        elif step == "retry":
            earliest = now + 2**retries
            retries += 1
            dest, status = state, "retry_scheduled"
        db.execute("UPDATE jobs SET state=?,retries=?,earliest=?,last_time=? WHERE intent=?",
                   (dest, retries, earliest, now, intent))
        db.execute("INSERT INTO audit VALUES(NULL,?,?,?)", (intent, now, status))
    return status


if __name__ == "__main__":
    event = json.loads(FIXTURE.read_text())
    with TemporaryDirectory() as folder:
        path = Path(folder) / "workflow.db"
        with closing(connect(path)) as db:
            key, status = ingest(db, event, 1000, "iac-plan-controller")
            print(status)
            print(ingest(db, event, 1001, "iac-plan-controller")[1])
            print(advance(db, key, "received", "validated", 1002))
            print(advance(db, key, "validated", "approved", 1003))
            print(advance(db, key, "approved", "executing", 1004))
        with closing(connect(path)) as db:
            print(advance(db, key, "executing", "verifying", 1005))
            print(advance(db, key, "verifying", "completed", 1006, verified=True, healthy=True))
