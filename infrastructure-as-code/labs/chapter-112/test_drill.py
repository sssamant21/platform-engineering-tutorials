import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest

from drill import FIXTURE, connect, ingest, advance
from workflow_gate import WorkflowEvent, evaluate

SOURCE = "iac-plan-controller"
BASE = WorkflowEvent("evt-1", "INC-1", "team-a", "team-a", "otel", "retry_readonly_plan",
                     "stage", "approved", "executing", True, True, True, True, True,
                     True, True, True, 3, 1, False, False, False, False,
                     approval_current=True, binding_verified=True)


class Gate(unittest.TestCase):
    def test_edges(self):
        states = "received validated approved executing verifying completed failed".split()
        for i, source in enumerate(states):
            for j, dest in enumerate(states):
                e = replace(BASE, current_state=source, next_state=dest,
                            effect_verified=True, slo_healthy=True)
                expected = i < 5 and (j == i + 1 or j == 6)
                self.assertEqual(evaluate(e)["decision"] != "NO_GO", expected, (source, dest))

    def test_types(self):
        for name, kind in WorkflowEvent.__annotations__.items():
            for invalid in {bool: [1, None, "false"], int: [True, 0.1, "0"], str: [" ", None, 2]}[kind]:
                with self.assertRaises(ValueError):
                    evaluate(replace(BASE, **{name: invalid}))

    def test_denials(self):
        for change in (dict(environment="prod"), dict(source="unknown"), dict(max_retries=4),
                       dict(environment="prod", human_approved=True, action="reconcile_catalog"),
                       dict(database_affected=True, dbre_approved=True),
                       dict(security_affected=True, security_approved=True)):
            self.assertEqual(evaluate(replace(BASE, **change))["decision"], "NO_GO")

    def test_failure_path(self):
        e = replace(BASE, next_state="failed", policy_passed=False, approval_present=False)
        self.assertEqual(evaluate(e)["decision"], "FAILURE_RECORD_ONLY")
        self.assertEqual(evaluate(replace(e, audit_available=False))["decision"], "NO_GO")


class Drill(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "lab.db"
        self.db = connect(self.path)
        self.addCleanup(self.db.close)
        self.event = json.loads(FIXTURE.read_text())
        self.key, _ = ingest(self.db, self.event, 1000, SOURCE)

    def move(self, a, b, now=1001, **kw):
        return advance(self.db, self.key, a, b, now, **kw)

    def approve(self):
        self.move("received", "validated")
        self.move("validated", "approved")

    def test_negative_time(self):
        with self.assertRaises(ValueError):
            ingest(self.db, dict(self.event, observed_at=-1, event_id="early"), 0, SOURCE)

    def test_large_clock(self):
        with self.assertRaises(ValueError):
            ingest(self.db, dict(self.event, observed_at=2**63, event_id="late"), 2**63, SOURCE)

    def test_duplicates(self):
        for event in (self.event, dict(self.event, event_id="new")):
            self.assertEqual(ingest(self.db, event, 1002, SOURCE)[1], "duplicate")
        self.assertEqual(self.db.execute("SELECT count(*) FROM jobs").fetchone(), (1,))
        self.assertEqual(self.db.execute("SELECT count(*) FROM inbox").fetchone(), (2,))

    def test_conflicts(self):
        for changes in (dict(trace_id="changed"), dict(artifact="v9", event_id="new"),
                        dict(tenant="other"), dict(signature_verified=True),
                        dict(schema_version="old"), dict(action="terraform_apply")):
            with self.assertRaises(ValueError):
                ingest(self.db, dict(self.event, **changes), 1001, SOURCE)

    def test_freshness(self):
        for now, source in ((999, SOURCE), (1301, SOURCE), (1000, "other")):
            with self.assertRaises(ValueError):
                ingest(self.db, self.event, now, source)
        self.assertEqual(ingest(self.db, self.event, 1300, SOURCE)[1], "duplicate")

    def test_binding(self):
        with closing(connect(":memory:")) as db:
            key, _ = ingest(db, dict(self.event, artifact="changed"), 1000, SOURCE)
            advance(db, key, "received", "validated", 1001)
            with self.assertRaises(ValueError):
                advance(db, key, "validated", "approved", 1002)

    def test_expiry(self):
        self.approve()
        with self.assertRaises(ValueError):
            self.move("approved", "executing", 1300)
        self.assertEqual(self.move("approved", "failed", 1300, policy=False), "failed")

    def test_race(self):
        self.approve()
        barrier = Barrier(2, timeout=5)

        def claim(_):
            with closing(connect(self.path)) as db:
                barrier.wait()
                try:
                    return advance(db, self.key, "approved", "executing", 1002)
                except ValueError as error:
                    return str(error)

        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(claim, range(2)), ["executing", "stale worker or clock"])
        self.assertEqual(self.db.execute(
            "SELECT count(*) FROM audit WHERE status='executing'").fetchone(), (1,))

    def test_restart(self):
        self.approve()
        self.move("approved", "executing")
        self.db.close()
        with closing(connect(self.path)) as db:
            with self.assertRaises(ValueError):
                advance(db, self.key, "approved", "executing", 1002)
            self.assertEqual(advance(db, self.key, "executing", "verifying", 1002), "verifying")

    def test_retry(self):
        self.approve()
        for generation, now in enumerate((1001, 1002, 1004)):
            self.assertEqual(self.move("approved", "retry", now, generation=generation), "retry_scheduled")
        for now, generation in ((1007, 3), (1008, 2)):
            with self.assertRaises(ValueError):
                self.move("approved", "executing", now, generation=generation)
        self.assertEqual(self.move("approved", "retry", 1008, generation=3), "failed")
        self.assertEqual(self.db.execute("SELECT count(*) FROM dlq").fetchone(), (1,))
        with self.assertRaises(ValueError):
            self.move("failed", "approved", 1009)

    def test_audit_atomicity(self):
        self.approve()
        self.db.execute("CREATE TRIGGER outage BEFORE INSERT ON audit BEGIN SELECT RAISE(ABORT,'offline'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.move("approved", "executing")
        self.assertEqual(self.db.execute("SELECT state FROM jobs").fetchone(), ("approved",))

    def test_verify(self):
        self.approve()
        self.move("approved", "executing")
        self.move("executing", "verifying")
        for evidence in ({}, dict(verified=True), dict(healthy=True)):
            with self.assertRaises(ValueError):
                self.move("verifying", "completed", **evidence)
        self.assertEqual(self.move("verifying", "completed", verified=True, healthy=True), "completed")
