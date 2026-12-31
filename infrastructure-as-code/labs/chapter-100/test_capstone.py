from pathlib import Path
import tempfile, unittest, itertools
from dataclasses import replace
from finops_gate import Candidate, gate, reconcile
from capstone import (
    digest,
    review,
    read,
    ROOT,
    score,
    LIMITS,
    CRITICAL,
    allocate,
    ROLES,
)


class Tests(unittest.TestCase):
    def setUp(self):
        self.d = read(ROOT / "fixtures/safe.json")
        self.c = Candidate(1, 70, 30, 1, *([True] * 6))
        self.proof = dict.fromkeys(CRITICAL, True)

    def refresh(self):
        ref = digest({k: v for k, v in self.d.items() if k != "approvals"})
        for a in self.d["approvals"].values():
            a["digest"] = ref
        return review(self.d)

    def blocked(self, reason):
        r = self.refresh()
        self.assertEqual(r["decision"], "BLOCK")
        self.assertIn(reason, r["failed"])

    def test_short_approval_time(self):
        self.d["approvals"]["finance"]["at"] = "2026-10-08T3:00:00Z"
        self.assertEqual(review(self.d)["decision"], "BLOCK")

    def test_short_export_time(self):
        self.d["exported_at"] = "2026-10-8T02:00:00Z"
        self.assertEqual(self.refresh()["decision"], "BLOCK")

    def test_safe(self):
        r = review(self.d)
        self.assertEqual(r["decision"], "STAGING_ONLY")
        self.assertEqual(
            (r["spare_pct"], r["burn"], r["forecast_cents"]), ("30", "1/2", "682000/7")
        )
        self.assertEqual((r["mae_cents"], r["bias_cents"]), ("500", "0"))

    def test_flags(self):
        for bits in itertools.product([False, True], repeat=6):
            self.assertEqual(
                gate(Candidate(1, 70, 30, 1, *bits))["decision"] == "STAGING_ONLY",
                all(bits),
            )

    def test_truthy(self):
        for k in vars(self.c):
            for v in ["false", None, True if not k.endswith("_ok") else 1]:
                self.assertEqual(gate(replace(self.c, **{k: v}))["decision"], "BLOCK")

    def test_range(self):
        for k in ["p99_cpu", "slo_burn", "failover_headroom"]:
            for x in [-1, 101, float("inf"), float("nan")]:
                self.assertEqual(gate(replace(self.c, **{k: x}))["decision"], "BLOCK")

    def test_rows(self):
        for rows in [None, [], [None], [{}], ["x"]]:
            with self.assertRaises(ValueError):
                reconcile(rows, 0)

    def test_money(self):
        for v in [-1, True, 1.0, "1", None]:
            with self.assertRaises(ValueError):
                reconcile([dict(id="a", owner="x", cents=v)], 1)
            with self.assertRaises(ValueError):
                reconcile(self.d["rows"], v)

    def test_labels(self):
        for k in ("id", "owner"):
            for v in [" ", "  a", "", None, True]:
                self.d["rows"][0][k] = v
                with self.assertRaises(ValueError):
                    reconcile(self.d["rows"], 100000)

    def test_missing(self):
        for k in self.d:
            self.assertEqual(
                review({a: b for a, b in self.d.items() if a != k})["decision"], "BLOCK"
            )

    def test_schema(self):
        for obj in [None, {}, [], dict(self.d, unknown=True)]:
            self.assertEqual(review(obj)["decision"], "BLOCK")

    def test_parser(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "input"
            for s in ["NaN", "Infinity", "1.0", '{"x":1,"x":2}']:
                p.write_text(s)
                with self.assertRaises(ValueError):
                    read(p)

    def test_scope(self):
        for k in self.d["scope"]:
            original = self.d["scope"][k]
            self.d["scope"][k] = 1
            self.blocked("scope")
            self.d["scope"][k] = original

    def test_freshness(self):
        for s in ["2026-10-07T03:59:59Z", "2026-10-08T04:00:01Z"]:
            self.d["exported_at"] = s
            self.blocked("freshness")

    def test_invoice(self):
        self.d["invoice"] += 1
        self.blocked("ledger")

    def test_relabel(self):
        self.d["rows"][0]["owner"] = "orders"
        self.blocked("ledger")

    def test_total_preserved(self):
        self.d["allocation"].update(search=55000, orders=45000)
        self.blocked("allocation")

    def test_allocate(self):
        for n in range(1001):
            a = allocate(n, {"a": 3, "b": 2})
            self.assertEqual(sum(a.values()), n)
            self.assertEqual(a, allocate(n, {"b": 2, "a": 3}))
            self.assertLess(abs(a["a"] * 5 - 3 * n), 5)
        self.assertEqual(allocate(1, {"b": 1, "a": 1}), {"a": 1, "b": 0})

    def test_bad_weights(self):
        for weights in [{}, {"a": 0}, {"a": True}, {"": 1}]:
            with self.assertRaises(ValueError):
                allocate(1, weights)

    def test_forecast(self):
        self.d["holdouts"] = [[12000, 11000]] * 4
        self.blocked("forecast")
        self.d["holdouts"] = [[9000, 11000], [13000, 11000]] * 2
        self.blocked("forecast")

    def test_days(self):
        self.d["october"].pop()
        self.blocked("invalid evidence")

    def test_spike(self):
        self.d["october"] = [2000] * 6 + [4000]
        self.blocked("anomaly")

    def test_zero(self):
        self.d["october"] = [0] * 7
        self.blocked("anomaly")

    def test_budget(self):
        self.d["october"] = [3300] * 7
        self.blocked("budget")

    def test_plan(self):
        for k, v in [
            ("environment", "production"),
            ("action", "delete"),
            ("target", 8),
            ("quote", 100000),
        ]:
            old = self.d["plan"][k]
            self.d["plan"][k] = v
            self.blocked("plan")
            self.d["plan"][k] = old

    def test_capacity(self):
        for n in range(101):
            self.d["workload"]["memory"] = n
            self.assertEqual(self.refresh()["decision"] == "STAGING_ONLY", n <= 56)

    def test_slo(self):
        self.d["workload"]["bad_requests"] = 10
        self.assertEqual(self.refresh()["decision"], "STAGING_ONLY")
        self.d["workload"]["bad_requests"] = 11
        self.blocked("slo")

    def test_no_traffic(self):
        self.d["workload"]["requests"] = 0
        self.blocked("invalid evidence")

    def test_recovery_limits(self):
        r = self.d["recovery"]
        for k, v in [("rto_seconds", 1800), ("rpo_seconds", 300)]:
            r[k] = v
            self.assertEqual(self.refresh()["decision"], "STAGING_ONLY")
            r[k] += 1
            self.blocked("recovery")
            r[k] = v

    def test_recovery(self):
        for k in ("backup", "restore", "pitr", "integrity"):
            self.d["recovery"][k] = False
            self.blocked("recovery")
            self.d["recovery"][k] = True

    def test_controls(self):
        for k in self.d["controls"]:
            self.d["controls"][k] = 1
            self.blocked("controls")
            self.d["controls"][k] = True

    def test_actors(self):
        for k, a in self.d["approvals"].items():
            for v in ["a1", "unknown"] + list(ROLES.values()):
                a["actor"] = v
                self.assertEqual(
                    review(self.d)["decision"] == "STAGING_ONLY", v == ROLES[k]
                )
            a["actor"] = ROLES[k]

    def test_approval_time(self):
        for stamp in ["2026-10-08T01:59:59Z", "2026-10-08T04:00:01Z"]:
            self.d["approvals"]["dbre"]["at"] = stamp
            self.blocked("dbre")

    def test_changed(self):
        self.d["recovery"]["rto_seconds"] = 1000
        self.assertEqual(set(review(self.d)["failed"]), set(ROLES))

    def test_score(self):
        self.assertEqual(score(dict(LIMITS, billing=5), self.proof), "REVIEW_ONLY")
        self.assertEqual(score(dict(LIMITS, billing=4), self.proof), "NO_GO")

    def test_bad_score(self):
        for v in [True, -1, 16, 15.0]:
            self.assertEqual(score(dict(LIMITS, billing=v), self.proof), "NO_GO")

    def test_critical(self):
        for flags in itertools.product([True, False], repeat=len(CRITICAL)):
            self.assertEqual(
                score(LIMITS, dict(zip(CRITICAL, flags))) == "REVIEW_ONLY", all(flags)
            )


class Economics(unittest.TestCase):
    def test_balanced(self):
        from capstone import contract

        self.assertEqual(contract([10000, 10000]), 6000)

    def test_gap(self):
        from capstone import contract

        for v in [[10000], [], [True, 10000], [None, 1]]:
            with self.assertRaises(ValueError):
                contract(v)

    def test_loss(self):
        r = review(read(ROOT / "fixtures/safe.json"))
        self.assertEqual(r["contract_net_cents"], -4000)
        self.assertEqual(r["projected_savings_cents"], 20000)

    def test_purchase(self):
        d = read(ROOT / "fixtures/safe.json")
        d["controls"]["no_purchase"] = False
        self.assertIn("controls", review(d)["failed"])

    def test_realized(self):
        from capstone import audit

        self.assertEqual(
            audit(100000, 100, 96000, 120, True),
            dict(invoice_delta=4000, normalized_benefit="24000"),
        )

    def test_incomplete(self):
        from capstone import audit

        for v in [False, 1, "true", None]:
            self.assertIsNone(audit(100000, 100, 96000, 120, v))
        self.assertIsNone(audit(100000, 0, 96000, 120, True))
