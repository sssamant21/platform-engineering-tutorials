import unittest, itertools, tempfile
from datetime import timedelta
from pathlib import Path
from fractions import Fraction
from evidence_gate import ROOT, read, headroom, NOW, validate
from review import review
from savings import estimate
from commitments import model, replay
from reconcile import classify
from optimization_gate import decide


class Review(unittest.TestCase):
    def setUp(self):
        self.d = read(ROOT / "fixtures/safe.json")
        self.p = read(ROOT / "policy.json")
        self.c = read(ROOT / "fixtures/change-safe.json")

    def test_join(self):
        r = review(self.d, self.p, self.c)
        self.assertEqual(r["decision"], "REVIEW_ONLY")
        self.assertEqual(r["projection"]["projected_savings_usd"], "250.00")

    def test_drift(self):
        for k, v in [
            ("resource_id", "other"),
            ("environment", "production"),
            ("target_nodes", 8),
            ("unchecked", True),
        ]:
            self.assertEqual(
                review(self.d, self.p, dict(self.c, **{k: v}))["decision"], "QUARANTINE"
            )

    def test_invalid_snapshot(self):
        for k, v in [
            ("schema_version", True),
            ("cpu_p99_pct", 100),
            ("memory_p99_pct", 100),
            ("source_digest", "sha256:" + "a" * 64),
            ("export_age_hours", 0),
            ("extra", 1),
        ]:
            self.assertEqual(
                review(dict(self.d, **{k: v}), self.p, self.c)["decision"], "QUARANTINE"
            )

    def test_stale(self):
        self.assertIn("age", validate(self.d, self.p, now=NOW + timedelta(hours=47)))

    def test_bad_policy(self):
        for p in (
            dict(self.p, schema_version=True),
            dict(self.p, extra=True),
            dict(self.p, max_age_hours=48.0),
        ):
            self.assertTrue(validate(self.d, p))

    def test_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "data"
            for raw in ['{"a":1,"a":2}', "NaN", "Infinity", "0.1", "["]:
                p.write_text(raw)
                with self.assertRaises(ValueError):
                    read(p)

    def test_failed_capacity(self):
        self.assertIn("capacity", validate(dict(self.d, memory_p99_pct=100), self.p))
        self.assertEqual(headroom(10, 8, 55, 60), Fraction(100, 7))

    def test_boundary(self):
        self.assertEqual(headroom(10, 9, 64, 60), 20)
        self.assertLess(headroom(10, 9, 65, 60), 20)

    def test_bad_nodes(self):
        for t in [0, 1, 11, True, 9.5, None]:
            self.assertIsNone(headroom(10, t, 55, 60))

    def test_capacity_grid(self):
        for n, u in itertools.product(range(2, 11), range(101)):
            self.assertEqual(headroom(10, n, u, 0) >= 20, 10 * u <= 80 * (n - 1))

    def test_change_grid(self):
        flags = [k for k, v in self.c.items() if type(v) is bool]
        for bits in itertools.product([True, False], repeat=len(flags)):
            c = dict(self.c, **dict(zip(flags, bits)))
            self.assertEqual(decide(c) == "REVIEW_ONLY", c == self.c)

    def test_rounding(self):
        self.assertEqual(estimate("1.005", "1")["projected_savings_usd"], "0.01")
        self.assertEqual(estimate(1, "1.005")["projected_savings_usd"], "-0.01")

    def test_numeric(self):
        for v in [
            "1e9999999999",
            "1_2",
            " 1",
            "1.0000001",
            True,
            float("inf"),
            0.5,
            {},
            None,
        ]:
            self.assertIsNone(estimate(10, v))
            self.assertIsNone(model(10, v, 90))
            self.assertEqual(classify(10, v), "UNKNOWN")

    def test_sign(self):
        for p, r in [(5, -4), (-1, 1), (5, 0), (0, -2)]:
            self.assertEqual(classify(p, r), "REVIEW")

    def test_rounded_break_even(self):
        self.assertFalse(model(100, 70, "69.9999")["break_even"])

    def test_full(self):
        self.assertEqual(replay([100, 100], 100, 70)["net_usd"], "60.00")

    def test_spike(self):
        r = replay([0, 200], 100, 70)
        self.assertEqual(
            (r["net_usd"], r["total_usd"], r["coverage_pct"]),
            ("-40.00", "240.00", "50.00"),
        )

    def test_coverage(self):
        r = replay([50, 100], 100, 70)
        self.assertEqual((r["coverage_pct"], r["utilization_pct"]), ("100.00", "75.00"))

    def test_zero(self):
        r = replay([0], 100, 70)
        self.assertIsNone(r["coverage_pct"])
        self.assertEqual(r["net_usd"], "-70.00")

    def test_missing_hours(self):
        for hours in [[], None, [-1], [None], [True], [0] * 8785]:
            self.assertIsNone(replay(hours, 100, 70))

    def test_hour_grid(self):
        for a, b in itertools.product(range(0, 201, 5), repeat=2):
            r = replay([a, b], 100, 70)
            total = 140 + max(0, a - 100) + max(0, b - 100)
            self.assertEqual(r["total_usd"], f"{total}.00")
            self.assertEqual(r["break_even"], a + b >= total)
