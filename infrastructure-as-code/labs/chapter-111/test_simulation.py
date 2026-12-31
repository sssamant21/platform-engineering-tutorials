import unittest
from dataclasses import replace
from itertools import product
from remediation_gate import Remediation, evaluate
from simulation import Approval, Drill, REVIEWERS, proposal

BASE = Remediation("INC-1", "retry_idempotent_plan", "stage", "team-a", "team-a",
                   True, True, True, True, True, True, True, True, 1, 97,
                   False, False, False, False, False)


class Rules(unittest.TestCase):
    def test_matrix(self):
        for action, env, flags in product(
                ("restart_disposable_runner", "retry_idempotent_plan",
                 "reconcile_nonprod_catalog", "terraform_apply", "database_failover"),
                ("dev", "stage", "prod", "unknown"), product((False, True), repeat=5)):
            db, sec, human, dba, security = flags
            r = replace(BASE, action=action, environment=env, database_affected=db,
                        security_affected=sec, human_approved=human,
                        dbre_approved=dba, security_approved=security)
            allowed = env != "unknown" and action not in ("terraform_apply", "database_failover")
            if env == "prod":
                allowed &= human and action != "reconcile_nonprod_catalog"
            if db:
                allowed &= human and dba
            if sec:
                allowed &= human and security
            self.assertEqual(evaluate(r)["decision"] == "REVIEW_READY", allowed, r)

    def test_types(self):
        for name, kind in Remediation.__annotations__.items():
            for value in {bool: ["false", 1, None], int: [True, 1.5, "1"],
                          str: [" ", 1, None]}[kind]:
                with self.assertRaises(ValueError):
                    evaluate(replace(BASE, **{name: value}))

    def test_tenant(self):
        r = replace(BASE, tenant="unknown", approved_tenant="unknown")
        self.assertIn("tenant_scope", evaluate(r)["failed_controls"])

    def test_limits(self):
        for count, confidence in product(range(5), (0, 94, 95, 100)):
            r = replace(BASE, blast_radius_resources=count, confidence_percent=confidence)
            self.assertEqual(evaluate(r)["decision"] == "REVIEW_READY",
                             1 <= count <= 3 and confidence >= 95)


class Simulation(unittest.TestCase):
    def setUp(self):
        self.d = Drill()
        self.a, self.b, self.c = map(proposal, ("INC-1", "INC-2", "INC-5"))
        self.db = proposal("INC-4")
        self.records = {k: Approval(self.db, v, 5, 15) for k, v in REVIEWERS.items()}

    def test_binding(self):
        for key, value in (("tenant", "team-b"), ("resource", "catalog-2"),
                           ("environment", "prod"), ("incident", "unknown"),
                           ("action", "terraform_apply"), ("artifact", "old")):
            self.assertEqual(self.d.review(replace(self.a, **{key: value}), 5, 5),
                             ["scope_or_artifact"])

    def test_freshness(self):
        for minute in (-1, 4, 11):
            self.assertEqual(self.d.review(self.a, 10, minute), ["freshness"])
        self.assertEqual(self.d.review(self.a, 10, 5), [])

    def test_health(self):
        for health in (None, "true", False):
            self.assertEqual(self.d.review(self.a, 0, 0, healthy=health), ["health"])

    def test_roles(self):
        for role in self.records:
            missing = self.records.copy()
            del missing[role]
            self.assertTrue(self.d.review(self.db, 5, 5, missing))
            for change in (dict(proposal=self.a), dict(revoked=True), dict(reviewer="wrong"),
                           dict(issued=6), dict(expires=16)):
                bad = replace(self.records[role], **change)
                self.assertTrue(self.d.review(self.db, 5, 5, {**self.records, role: bad}))
        self.assertFalse(self.d.review(self.db, 5, 5, self.records))

    def test_expiration(self):
        self.assertTrue(self.d.review(self.db, 15, 15, self.records))

    def test_reservation(self):
        self.assertFalse(self.d.review(self.a, 0, 0))
        self.assertEqual(self.d.review(self.b, 10, 10), ["busy"])
        self.assertFalse(self.d.review(proposal("INC-3"), 10, 10))
        with self.assertRaises(ValueError):
            self.d.finish(self.b, True)
        self.assertEqual(self.d.finish(self.a, True), "VERIFIED")
        self.assertEqual(self.d.review(self.a, 90, 90), ["duplicate"])

    def test_rate(self):
        self.assertFalse(self.d.review(self.a, 0, 0))
        self.d.finish(self.a, True)
        self.assertEqual(self.d.review(self.b, 9, 9), ["cooldown"])
        self.assertFalse(self.d.review(self.b, 10, 10))
        self.d.finish(self.b, True)
        self.assertEqual(self.d.review(self.c, 59, 59), ["rate"])
        self.assertFalse(self.d.review(self.c, 60, 60))

    def test_stop(self):
        for outcome in (False, None, "true"):
            drill = Drill()
            drill.review(self.a, 0, 0)
            self.assertEqual(drill.finish(self.a, outcome), "ESCALATE")
            self.assertEqual(drill.review(self.b, 100, 100), ["halted"])

    def test_clock(self):
        self.d.review(self.a, 10, 10)
        with self.assertRaises(ValueError):
            self.d.review(self.b, 9, 9)
