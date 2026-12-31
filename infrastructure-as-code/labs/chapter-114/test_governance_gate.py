import unittest
from dataclasses import replace, fields
from itertools import product

from examples import BASE, DATA, NOW, SAFE, END, URGENT, TICKET, records
from governance_gate import evaluate, parse_utc


class GovernanceTests(unittest.TestCase):
    def setUp(self):
        self.a = records(BASE)

    def test_valid(self):
        self.assertEqual(evaluate(BASE, DATA, self.a, SAFE, NOW)["decision"], "REVIEW_READY")

    def test_cross_tenant(self):
        for key, value in (("tenant", "team-b"), ("environment", "stage"),
                           ("resource", "missing"), ("requester", "unknown"),
                           ("policy_version", "old")):
            r = replace(BASE, **{key: value})
            self.assertEqual(evaluate(r, DATA, records(r), SAFE, NOW)["decision"], "NO_GO")

    def test_separation_of_duties(self):
        for user in ("alice", "alice ", "ALICE", "sam", "unregistered"):
            a = dict(self.a, change=replace(self.a["change"], reviewer=user))
            self.assertIn("change", evaluate(BASE, DATA, a, SAFE, NOW)["failed_controls"])

    def test_expired_approval(self):
        for now in (END, "2026-10-20T14:15:00+02:00", "2026-10-20T11:54:59Z"):
            self.assertIn("change", evaluate(BASE, DATA, self.a, SAFE, now)["failed_controls"])

    def test_plan_mismatch(self):
        self.assertIn("plan_binding", evaluate(BASE, DATA+b"!", self.a, SAFE, NOW)["failed_controls"])
        r = replace(BASE, artifact_digest="sha256:abc")
        self.assertIn("plan_binding", evaluate(r, DATA, records(r), SAFE, NOW)["failed_controls"])
        with self.assertRaises(ValueError):
            evaluate(replace(BASE, artifact_digest=" "), DATA, self.a, SAFE, NOW)

    def test_kill_switch(self):
        for name in ("tenant_stop", "environment_stop", "global_stop"):
            c = replace(SAFE, **{name: True})
            self.assertIn("kill_switch", evaluate(URGENT, DATA, records(URGENT), c, NOW, TICKET)["failed_controls"])

    def test_unsafe_action(self):
        for action in ("terraform_apply", "terraform_destroy", "force_unlock", "failover",
                       "reconcile_nonprod_catalog", "change_iam"):
            r = replace(URGENT, action=action)
            result = evaluate(r, DATA, records(r), SAFE, NOW, replace(TICKET, subject=r))
            self.assertIn("action_allowlist", result["failed_controls"])

    def test_critical_controls(self):
        for field in fields(SAFE):
            c = replace(SAFE, **{field.name: not getattr(SAFE, field.name)})
            self.assertEqual(evaluate(URGENT, DATA, records(URGENT), c, NOW, TICKET)["decision"], "NO_GO")

    def test_database_review(self):
        db = replace(BASE, resource="payments")
        self.assertIn("dbre", evaluate(db, DATA, self.a, SAFE, NOW)["failed_controls"])
        self.assertEqual(evaluate(db, DATA, records(db), SAFE, NOW)["decision"], "REVIEW_READY")

    def test_security_review(self):
        db = replace(BASE, resource="payments")
        a = records(db)
        del a["security"]
        self.assertEqual(evaluate(db, DATA, a, SAFE, NOW)["failed_controls"], ["security"])

    def test_break_glass(self):
        for ticket in (None, replace(TICKET, revoked=True), replace(TICKET, incident="fake"),
                       replace(TICKET, subject=BASE), replace(TICKET, expires=END),
                       replace(TICKET, expires=NOW)):
            result = evaluate(URGENT, DATA, records(URGENT), SAFE, NOW, ticket)
            self.assertIn("break_glass", result["failed_controls"])

    def test_timezone_required(self):
        for value in ("2026-10-20T12:00:00", "2026-10-20T12:00:00+01:60", "bad", True):
            with self.assertRaises(ValueError):
                parse_utc(value)

    def test_malformed_evidence(self):
        for bad in (None, 0, 1, "false"):
            for field in fields(SAFE):
                with self.assertRaises(ValueError):
                    evaluate(BASE, DATA, self.a, replace(SAFE, **{field.name: bad}), NOW)
            with self.assertRaises(ValueError):
                evaluate(replace(BASE, emergency=bad), DATA, self.a, SAFE, NOW)

    def test_revoked_and_denied(self):
        for key in ("change", "sre"):
            for changes in (dict(revoked=True), dict(approved=False),
                            dict(issued="2026-10-20T11:44:59Z")):
                a = {**self.a, key: replace(self.a[key], **changes)}
                self.assertIn(key, evaluate(BASE, DATA, a, SAFE, NOW)["failed_controls"])

    def test_binding(self):
        for name in vars(BASE):
            new = True if name == "emergency" else "different"
            a = dict(self.a, change=replace(self.a["change"], subject=replace(BASE, **{name: new})))
            self.assertIn("change", evaluate(BASE, DATA, a, SAFE, NOW)["failed_controls"])

    def test_matrix(self):
        runner = replace(BASE, tenant="team-b", environment="stage", resource="runner-b",
                         action="restart_disposable_runner", requester="lee")
        catalog = replace(runner, resource="catalog-b", environment="dev",
                          action="reconcile_nonprod_catalog")
        cases = [(BASE, {"change", "sre"}), (runner, {"change"}), (catalog, {"change"}),
                 (replace(BASE, resource="payments"), {"change", "sre", "dbre", "security"})]
        for (request, roles), emergency, bits, stops in product(
                cases, (False, True), product((False, True), repeat=4),
                product((False, True), repeat=3)):
            r = replace(request, emergency=emergency, ticket_id="INC-7" if emergency else "")
            ticket = replace(TICKET, subject=r) if emergency else None
            approved = {k: v for (k, v), ok in zip(records(r).items(), bits) if ok}
            controls = replace(SAFE, global_stop=stops[0], tenant_stop=stops[1], environment_stop=stops[2])
            needed = roles | ({"sre", "security"} if emergency else set())
            ready = needed.issubset(approved) and not any(stops)
            result = evaluate(r, DATA, approved, controls, NOW, ticket)
            self.assertEqual(result["decision"], "REVIEW_READY" if ready else "NO_GO")
