from dataclasses import replace
from itertools import product
import unittest

from architecture_gate import ArchitectureEvidence, assess
from readiness import BASE, SAMPLE, review
from restore import rehearse


class Profiles(unittest.TestCase):
    def test_all_flags(self):
        for target, env, db in (("ARCH-116", "prod", True), ("EDGE-116", "stage", False)):
            for bits in product((False, True), repeat=15):
                result = assess(ArchitectureEvidence(target, env, *bits))
                earned = 10 * (sum(bits[:9]) + (bits[9] if db else 0))
                ready = (all(bits[:9]) and bits[10] == db and bits[11] and bits[12]
                         and (not db or (bits[9] and bits[13])) and not bits[14])
                self.assertEqual(result["earned"], earned)
                self.assertEqual(result["possible"], 100 if db else 90)
                self.assertEqual(result["decision"], "REVIEW_READY" if ready else "NO_GO")

    def test_invalid_flags(self):
        for key, value in vars(BASE).items():
            if type(value) is bool:
                for bad in (None, "false", 0, 1, [], {}):
                    with self.assertRaises(ValueError):
                        assess(replace(BASE, **{key: bad}))

    def test_registry(self):
        with self.assertRaises(ValueError):
            assess(replace(BASE, assessment_id="unregistered"))
        self.assertIn("environment_binding", assess(replace(BASE, environment="stage"))["failed_controls"])

    def test_score_ninety(self):
        for name in ("architecture_review", "multi_cloud_boundaries", "gitops_reconciliation"):
            result = assess(replace(BASE, **{name: False}))
            self.assertEqual((result["score"], result["decision"]), (90, "NO_GO"))
            self.assertEqual(result["failed_controls"], [name])


class DrillTests(unittest.TestCase):
    def test_baseline(self):
        result = review(BASE, SAMPLE)
        self.assertEqual(result["decision"], "REVIEW_READY")
        self.assertEqual((result["marker_gap_seconds"], result["recovery_seconds"]), (30, 480))

    def test_time_limits(self):
        for gap, elapsed in product((59, 60, 61), (599, 600, 601)):
            result = review(BASE, replace(SAMPLE, last_recovered_commit=1000-gap,
                                          service_verified=1000+elapsed))
            self.assertEqual(result["decision"] == "REVIEW_READY", gap <= 60 and elapsed <= 600)

    def test_exhausted(self):
        for bad in (99, 100, 101):
            failed = review(BASE, replace(SAMPLE, good=100000-bad))["failed_controls"]
            self.assertEqual("slo" in failed, bad > 100)
            self.assertEqual("budget_headroom" in failed, bad >= 100)

    def test_capacity(self):
        for capacity in (0, 999, 1000, 1001):
            result = review(BASE, replace(SAMPLE, surviving_capacity=capacity))
            self.assertEqual(result["decision"] == "REVIEW_READY", capacity >= 1000)

    def test_no_override(self):
        for changes in (dict(release="old"), dict(assessment_id="EDGE-116"),
                        dict(eligible=0, good=0), dict(telemetry_complete=False),
                        dict(window_days=29), dict(old_writer_fenced=1300),
                        dict(old_writer_fenced=1310), dict(old_writer_denied=False),
                        dict(new_writer_enabled=1500), dict(state_restored=False),
                        dict(audit_complete=False), dict(cost_reviewed=False)):
            result = review(BASE, replace(SAMPLE, **changes))
            self.assertEqual((result["score"], result["decision"]), (100, "NO_GO"))
        self.assertEqual(review(replace(BASE, critical_exception_open=True), SAMPLE)["decision"], "NO_GO")

    def test_malformed(self):
        for changes in (dict(good=100001), dict(last_recovered_commit=1001), dict(demand=True),
                        dict(service_verified=900), dict(eligible=-1), dict(old_writer_denied="true")):
            with self.assertRaises(ValueError):
                review(BASE, replace(SAMPLE, **changes))

    def test_isolated_restore(self):
        rehearse()
