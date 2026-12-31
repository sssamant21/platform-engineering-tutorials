from dataclasses import replace
from itertools import product
import unittest

from deployment_gate import TARGETS, WEIGHTS, assess, preflight
from rollout import GOOD, NOW, PLAN, canary, fixture, next_wave


class Deployment(unittest.TestCase):
    def setUp(self):
        self.e = fixture("CHG-117", PLAN)

    def test_matrix(self):
        names = list(WEIGHTS) + ["database_in_scope", "dbre_approved", "security_approved",
                                "sre_approved", "critical_exception_open"]
        for job, db in (("CHG-117", True), ("CHG-118", False), ("CHG-119", True)):
            original = fixture(job, PLAN)
            for bits in product((False, True), repeat=15):
                report = assess(replace(original, **dict(zip(names, bits))))
                eligible = (all(bits[:9]) and bits[10] == db and bits[12] and bits[13]
                            and not bits[14] and (not db or (bits[9] and bits[11])))
                self.assertEqual(report["decision"] == "REVIEW_READY", eligible)
                self.assertEqual(report["possible"], 100 if db else 95)

    def test_rebound_target(self):
        for key in ("tenant", "cloud", "account", "region", "state_key", "state_version",
                    "revision", "policy_version", "environment"):
            changed = replace(self.e, **{key: "other"})
            self.assertIn("target", preflight("CHG-117", changed, PLAN, changed, NOW)["failed_controls"])

    def test_cross_job(self):
        for expected, supplied in product(TARGETS, repeat=2):
            e = fixture(supplied, PLAN)
            result = preflight(expected, e, PLAN, e, NOW)
            self.assertEqual(result["decision"] == "REVIEW_READY", expected == supplied)

    def test_reject_bad_types(self):
        for field, v in vars(self.e).items():
            for bad in ([None, 1, "false"] if type(v) is bool else [" ", None]):
                with self.assertRaises(ValueError):
                    assess(replace(self.e, **{field: bad}))

    def test_duties(self):
        for person in ("requester ", "REQUESTER", "alias"):
            self.assertIn("separation_of_duties", assess(replace(self.e, approver=person))["failed_controls"])

    def test_stops(self):
        for key in ("audit_healthy", "dispatch_stopped", "window_open", "approval_revoked"):
            changed = replace(self.e, **{key: not getattr(self.e, key)})
            self.assertEqual(assess(changed)["decision"], "NO_GO")

    def test_dispatch_clock(self):
        for time in ("2026-10-20T11:59:59Z", "2026-10-20T14:20:00+02:00", self.e.approval_expiry):
            result = next_wave("CHG-117", self.e, PLAN, self.e, time, GOOD)
            self.assertEqual(result["decision"], "HOLD")
        for issued in ("2026-10-20T11:49:59Z", "2026-10-20T12:00:01Z"):
            self.assertIn("approval_expiry", assess(replace(self.e, approval_issued=issued))["failed_controls"])

    def test_artifact(self):
        changed = PLAN + b"!"
        for e in (self.e, fixture("CHG-117", changed)):
            result = next_wave("CHG-117", e, changed, self.e, NOW, GOOD)
            self.assertEqual(result["decision"], "HOLD")


class Canary(unittest.TestCase):
    def test_limits(self):
        for errors, p95, age, integrity in product(range(12), (191, 192, 193), (59, 60, 61), (True, False)):
            window = replace(GOOD, errors=errors, p95_ms=p95, age_seconds=age, integrity_ok=integrity)
            ok = errors <= 7 and p95 <= 192 and age <= 60 and integrity
            self.assertEqual(canary("CHG-117", window)["decision"] == "REVIEW_NEXT_WAVE", ok)

    def test_missing(self):
        for changes in (dict(total=999), dict(seconds=599), dict(complete=False),
                        dict(budget_available=False), dict(baseline_total=0, baseline_errors=0),
                        dict(job="CHG-119"), dict(revision="old")):
            self.assertEqual(canary("CHG-117", replace(GOOD, **changes))["decision"], "HOLD")

    def test_absolute_limits(self):
        for changes in (dict(errors=11, baseline_errors=90), dict(baseline_errors=91),
                        dict(p95_ms=251, baseline_p95_ms=240), dict(baseline_p95_ms=251)):
            self.assertEqual(canary("CHG-117", replace(GOOD, **changes))["decision"], "HOLD")

    def test_malformed(self):
        for changes in (dict(errors=1001), dict(total=True), dict(complete=None), dict(age_seconds=-1)):
            with self.assertRaises(ValueError):
                canary("CHG-117", replace(GOOD, **changes))
