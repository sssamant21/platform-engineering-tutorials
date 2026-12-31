import unittest
from dataclasses import replace
from example import sample
from reliability_gate import assess, runner_slots


class Boundaries(unittest.TestCase):
    def test_invalid_metrics(self):
        for field, value in (
            ("requests_total", True), ("requests_successful", 1.1),
            ("queue_depth", 0.5), ("runner_capacity_percent", 101),
            ("runner_capacity_limit_percent", 120), ("runner_capacity_limit_percent", 0),
            ("p95_target_seconds", float("inf")), ("p95_provision_seconds", float("nan")),
            ("requests_total", 0), ("evidence_age_minutes", -1),
            ("availability_slo_percent", 0), ("platform", " "),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                assess(replace(sample, **{field: value}))

    def test_non_boolean(self):
        for field, value in vars(sample).items():
            if type(value) is bool:
                for bad in ("false", None, 1):
                    with self.subTest(field=field, bad=bad), self.assertRaises(ValueError):
                        assess(replace(sample, **{field: bad}))

    def test_window(self):
        for changes in (dict(window_days=29), dict(telemetry_complete=False),
                        dict(evidence_age_minutes=6), dict(db_restore_verified=False)):
            self.assertEqual(assess(replace(sample, **changes))["decision"], "NO_GO")

    def test_no_database(self):
        self.assertEqual(assess(replace(sample, manages_databases=False,
                         db_restore_verified=False, dbre_approved=False))["failed"], [])

    def test_limits_inclusive(self):
        self.assertFalse(assess(replace(sample, queue_depth=100,
                         runner_capacity_percent=80, p95_provision_seconds=120))["failed"])

    def test_budget(self):
        for bad in range(201):
            report = assess(replace(sample, requests_successful=100000 - bad))
            self.assertEqual(report["error_budget_remaining_requests"], 100 - bad)
            self.assertEqual(report["window_burn_rate"], bad / 100)
            self.assertEqual("availability" in report["failed"], bad > 100)
            self.assertEqual("budget_headroom" in report["failed"], bad >= 100)

    def test_fractional_budget(self):
        report = assess(replace(sample, requests_total=999, requests_successful=998))
        self.assertEqual(report["allowed_failures"], 0)
        self.assertEqual(report["error_budget_remaining_requests"], -0.001)

    def test_perfect_objective(self):
        report = assess(replace(sample, availability_slo_percent=100, requests_successful=100000))
        self.assertIsNone(report["window_burn_rate"])
        self.assertEqual(report["failed"], ["budget_headroom"])

    def test_capacity(self):
        self.assertEqual(runner_slots(120, 180, 75, 2, 4), 14)
        self.assertEqual(runner_slots(121, 180, 75, 2, 4), 15)
        self.assertEqual(runner_slots(0, 180, 75, 2, 4), 6)

    def test_capacity_limits(self):
        for args in ((1, 0, 75, 0, 0), (1, 1, 101, 1, 1), (1, 1, 0, 1, 1),
                     (1, 1, 75, -1, 1), (1, 1, 75, 1, 0.5)):
            with self.assertRaises(ValueError):
                runner_slots(*args)
