import unittest
from delivery import Delivery, STAGES, TARGETS, healthy
from game_day import simulate
from test_dr import SAFE


def advance(d, target, stage, **kw):
    options = dict(
        passed=True,
        artifact="r1",
        approval=target + "-approval",
        dr=SAFE,
        metrics=dict(samples=1000, errors=2, p99_ms=150, lag_minutes=1),
    )
    options.update(kw)
    d.advance(target, stage, **options)


def before(stop=None):
    d = Delivery()
    for target in TARGETS:
        for stage in STAGES:
            if (target, stage) == stop:
                return d
            advance(d, target, stage)
    return d


class DeliveryTests(unittest.TestCase):
    def test_success(self):
        d = before()
        self.assertEqual(d.promoted, TARGETS)
        self.assertEqual(len(d.completed), 33)

    def test_all_denials(self):
        for i, t in enumerate(TARGETS):
            for s in STAGES:
                with self.subTest(target=t, stage=s):
                    d = before((t, s))
                    with self.assertRaises(PermissionError):
                        advance(d, t, s, passed=False)
                    self.assertEqual(d.promoted, TARGETS[: i + (s == "audit")])
                    with self.assertRaises(RuntimeError):
                        advance(d, t, s)

    def test_skip(self):
        with self.assertRaises(ValueError):
            advance(Delivery(), "aws", "policy")

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            advance(before(("aws", "scan")), "aws", "source")

    def test_wrong_target(self):
        with self.assertRaises(ValueError):
            advance(Delivery(), "azure", "source")

    def test_terminal(self):
        with self.assertRaises(ValueError):
            advance(before(), "gcp", "audit")

    def test_no_default(self):
        with self.assertRaises(PermissionError):
            Delivery().advance("aws", "source", artifact="r1")

    def test_nonboolean(self):
        for flag in (1, None, "yes"):
            with self.assertRaises(PermissionError):
                advance(Delivery(), "aws", "source", passed=flag)

    def test_stale(self):
        with self.assertRaises(PermissionError):
            advance(before(("aws", "canary")), "aws", "canary", approval="aws-new")

    def test_wrong_approval(self):
        with self.assertRaises(PermissionError):
            advance(
                before(("azure", "approval")), "azure", "approval", approval="aws-x"
            )

    def test_artifact_changed(self):
        with self.assertRaises(PermissionError):
            advance(before(("azure", "source")), "azure", "source", artifact="r2")

    def test_missing_dr(self):
        with self.assertRaises(PermissionError):
            advance(before(("aws", "backup")), "aws", "backup", dr=None)

    def test_no_metrics(self):
        with self.assertRaises(PermissionError):
            advance(before(("aws", "health")), "aws", "health", metrics={})

    def test_limits(self):
        self.assertTrue(healthy(1000, 9, 250, 5))
        for case in [
            (999, 0, 1, 1),
            (1000, 10, 1, 1),
            (1000, 0, 251, 1),
            (1000, 0, 1, 6),
        ]:
            self.assertFalse(healthy(*case))

    def test_bad_metrics(self):
        for v in (None, False, -1, float("inf"), float("nan"), "0"):
            for i in range(4):
                a = [1000, 0, 100, 1]
                a[i] = v
                self.assertFalse(healthy(*a))

    def test_scenarios(self):
        for case, targets, stop in [
            ("healthy", TARGETS, None),
            ("lag", ("aws",), ("azure", "health")),
            ("fencing", ("aws",), ("azure", "promote")),
            ("audit", ("aws", "azure"), ("azure", "audit")),
        ]:
            d, s = simulate(case)
            self.assertEqual((d.promoted, s), (targets, stop))
            if stop:
                self.assertIn(("azure", "canary"), d.completed)


if __name__ == "__main__":
    unittest.main()
