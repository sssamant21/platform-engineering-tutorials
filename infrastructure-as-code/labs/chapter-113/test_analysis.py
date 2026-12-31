import unittest
from dataclasses import replace
from itertools import product

from forecast import DEMAND, SAMPLE, forecast
from risk_gate import assess
from plan_summary import summarize


def entry(*actions):
    return {"change": {"actions": list(actions)}}


PLAN = {"format_version": "1.2", "planned_values": {}}


class Plans(unittest.TestCase):
    def test_drift_without_proposal(self):
        report = summarize(dict(PLAN, resource_drift=[entry("delete")]))
        self.assertEqual(report, dict(observed=1, proposed=0, destructive=0, replacements=0))

    def test_invalid_deferral_type(self):
        for value in (False, {}, "", 0, None):
            with self.assertRaises(ValueError):
                summarize(dict(PLAN, deferred_changes=value))

    def test_json_ambiguity(self):
        import subprocess, sys
        from pathlib import Path
        for tail in ('"errored":true,"errored":false', '"unknown":NaN'):
            doc = '{"format_version":"1.2","planned_values":{},' + tail + '}'
            proc = subprocess.run([sys.executable, str(Path(__file__).with_name("plan_summary.py"))],
                                  input=doc, text=True, capture_output=True)
            self.assertEqual(proc.returncode, 1)
            self.assertEqual(proc.stdout, "")

    def test_orders(self):
        report = summarize(dict(PLAN, resource_changes=[
            entry("delete", "create"), entry("create", "delete"), entry("delete"),
            entry("update"), entry("no-op")]))
        self.assertEqual(report, dict(observed=0, proposed=4, destructive=3, replacements=2))

    def test_incomplete(self):
        for values in (dict(errored=True), dict(complete=False), dict(format_version="2.0"),
                       dict(deferred_changes=[{}]), dict(resource_changes=None),
                       dict(resource_changes=[entry("forget")]), dict(resource_drift=[{}])):
            with self.assertRaises(ValueError):
                summarize(dict(PLAN, **values))

    def test_same_resource(self):
        row = dict(entry("update"), address="example.item")
        report = summarize(dict(PLAN, resource_drift=[row], resource_changes=[row]))
        self.assertEqual((report["observed"], report["proposed"]), (1, 1))


class Forecasts(unittest.TestCase):
    def test_weekly(self):
        result = forecast(DEMAND, 120, 20)
        self.assertEqual(result["days"], 14)
        self.assertEqual(result["seasonal_mae"], 4)
        self.assertAlmostEqual(result["previous_day_mae"], 164 / 14)
        self.assertEqual((result["point"], result["stress"], result["percent"]), (72, 76, 76))

    def test_stress(self):
        self.assertEqual(forecast(DEMAND, 120, 40)["percent"], 95)
        self.assertEqual(forecast(DEMAND, 120, 60)["percent"], 126.67)

    def test_invalid(self):
        for args in ((DEMAND[:13], 120, 20), (DEMAND + [None], 120, 20),
                     (DEMAND, 120, 120), (DEMAND, 100, -1), (DEMAND, True, 0)):
            with self.assertRaises(ValueError):
                forecast(*args)

    def test_decline(self):
        result = forecast([10] * 7 + [5] * 7, 10, 0)
        self.assertEqual(result["stress"], 5)


class Review(unittest.TestCase):
    def test_types(self):
        for key, val in vars(SAMPLE).items():
            for bad in {str: (None, " "), bool: ("false", 1, None),
                        int: (True, None, float("nan"), float("inf"))}[type(val)]:
                with self.assertRaises(ValueError):
                    assess(replace(SAMPLE, **{key: bad}))

    def test_scope(self):
        self.assertIn("tenant_scope", assess(replace(SAMPLE, tenant="x",
                      authorized_tenant="x"))["failed_controls"])

    def test_mandatory(self):
        for name in ("backup_verified", "restore_verified", "budget_available"):
            result = assess(replace(SAMPLE, **{name: False}))
            self.assertEqual(result["decision"], "NO_GO")
            self.assertEqual(result["risk_score"], 6)
        self.assertEqual(assess(replace(SAMPLE, database_affected=False, dbre_approved=False,
                         backup_verified=False, restore_verified=False))["decision"], "REVIEW_READY")

    def test_exact_limits(self):
        e = replace(SAMPLE, drift_resources=3, projected_capacity_utilization_pct=83,
                    plan_age_minutes=30, telemetry_age_minutes=5)
        self.assertEqual(assess(e)["risk_score"], 25)
        self.assertEqual(assess(e)["decision"], "REVIEW_READY")
        for kw in (dict(projected_capacity_utilization_pct=83.01), dict(plan_age_minutes=31),
                   dict(telemetry_age_minutes=6), dict(estimated_capacity_utilization_pct=100)):
            self.assertEqual(assess(replace(e, **kw))["decision"], "NO_GO")

    def test_matrix(self):
        for drift, destroy, privilege, current, projected in product(
                range(11), range(2), range(2), (55, 85, 100), (65, 75, 83, 85, 86, 101)):
            result = assess(replace(SAMPLE, drift_resources=drift, destructive_changes=destroy,
                            privileged_changes=privilege, estimated_capacity_utilization_pct=current,
                            projected_capacity_utilization_pct=projected))
            peak = max(current, projected)
            ready = (not destroy and not privilege and peak <= 85
                     and 3 * drift + 2 * max(0, peak - 75) <= 25)
            self.assertEqual(result["decision"] == "REVIEW_READY", ready)
            self.assertLessEqual(result["risk_score"], 100)
