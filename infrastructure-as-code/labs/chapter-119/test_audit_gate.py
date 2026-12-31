import unittest
from dataclasses import replace
from itertools import product
from audit_gate import AuditEvidence, WEIGHTS, assess
from review import BASE, HIGH, WAIVER, SAMPLE, review


class AuditGateTests(unittest.TestCase):
    def test_baseline(self):
        r = assess(BASE, (), ())
        self.assertEqual((r["decision"], r["score"], r["failed_controls"]), ("REVIEW_READY", 100, []))

    def test_mandatory_controls(self):
        for key in WEIGHTS:
            result = assess(replace(BASE, **{key: False}), (), ())
            self.assertEqual(result["failed_controls"], [key])
            self.assertEqual(result["decision"], "NO_GO")

    def test_all_flags(self):
        for audit, env, tenant, db in (("AUD-119", "prod", "team-a", True),
                                       ("EDGE-119", "stage", "team-b", False)):
            for flags in product((False, True), repeat=15):
                e = AuditEvidence(audit, env, tenant, tenant, *flags)
                result = assess(e, (), ())
                ok = (all(flags[:10]) and flags[11] == db and flags[13] and flags[14]
                      and (not db or (flags[10] and flags[12])))
                self.assertEqual(result["decision"] == "REVIEW_READY", ok)
                self.assertEqual(result["possible"], 100 if db else 90)

    def test_cross_tenant(self):
        for changes in (dict(tenant="x", authorized_tenant="x"), dict(environment="dev"),
                        dict(authorized_tenant="team-b"), dict(databases_in_scope=False)):
            self.assertEqual(assess(replace(BASE, **changes), (), ())["decision"], "NO_GO")

    def test_types(self):
        for name, value in vars(BASE).items():
            if type(value) is bool:
                for invalid in (None, "false", 0, 1):
                    with self.assertRaises(ValueError):
                        review(replace(BASE, **{name: invalid}), SAMPLE, (), ())

    def test_critical_finding(self):
        critical = replace(HIGH, severity="critical")
        waiver = replace(WAIVER, finding=critical)
        self.assertIn("critical:H-17", assess(BASE, (critical,), (waiver,))["failed_controls"])

    def test_unapproved_high(self):
        other = replace(HIGH, finding_id="H-18")
        result = assess(BASE, (HIGH, other), (WAIVER,))
        self.assertEqual(result["failed_controls"], ["unapproved:H-18"])

    def test_exception_scope(self):
        for findings, waivers in [
            ((HIGH, HIGH), (WAIVER,)), ((HIGH,), (WAIVER, WAIVER)), ((), (WAIVER,)),
            ((replace(HIGH, owner="new-owner"),), (WAIVER,)),
            ((replace(HIGH, audit_id="other"),), ()), (None, ()),
        ]:
            with self.assertRaises(ValueError):
                assess(BASE, findings, waivers)

    def test_exception_times(self):
        for issued, due, expiry in product((79, 90, 100, 101), (99, 100, 101, 110), (100, 110, 120)):
            waiver = replace(WAIVER, issued=issued, remediation_due=due, expires=expiry)
            expected = issued <= 100 < due <= expiry and expiry-issued <= 30
            self.assertEqual(assess(BASE, (HIGH,), (waiver,))["decision"] == "REVIEW_READY", expected)

    def test_exception_controls(self):
        for changes in (dict(revoked=True), dict(mitigation_tested=False), dict(approver=HIGH.owner),
                        dict(dbre_reviewer="missing")):
            self.assertEqual(assess(BASE, (HIGH,), (replace(WAIVER, **changes),))["decision"], "NO_GO")
        with self.assertRaises(ValueError):
            assess(BASE, (HIGH,), (replace(WAIVER, rationale=" "),))

    def test_approved_high_exception(self):
        result = assess(BASE, (HIGH,), (WAIVER,))
        self.assertEqual(result["accepted_high"], ["H-17"])
        self.assertEqual(result["decision"], "REVIEW_READY")

    def test_no_db_scope(self):
        e = replace(BASE, audit_id="EDGE-119", environment="stage", tenant="team-b",
                    authorized_tenant="team-b", databases_in_scope=False, dbre_integrity=False,
                    dbre_signoff=False)
        result = assess(e, (), ())
        self.assertEqual((result["decision"], result["earned"], result["score"]), ("REVIEW_READY", 90, 100))


class MeasurementsTests(unittest.TestCase):
    def result(self, **kwargs):
        return review(BASE, replace(SAMPLE, **kwargs), (HIGH,), (WAIVER,))

    def test_cost(self):
        for cents in (999999, 1000000, 1000001):
            result = self.result(invoice=cents, direct=cents-180000)
            self.assertEqual(result["decision"] == "REVIEW_READY", cents <= 1000000)
        self.assertIn("reconciliation", self.result(shared=179999)["failed_controls"])
        self.assertIn("allocation", self.result(direct=799999, unallocated=1)["failed_controls"])

    def test_capacity_and_slo(self):
        for failures, rps in product((99, 100, 101), (799, 800, 801)):
            result = self.result(good=100000-failures, peak_rps=rps)
            self.assertEqual(result["decision"] == "REVIEW_READY", failures < 100 and rps <= 800)
            self.assertEqual("slo" in result["failed_controls"], failures > 100)

    def test_recovery(self):
        for time, gap, fenced, correct in product((600, 601), (60, 61), (False, True), (False, True)):
            result = self.result(recovery_seconds=time, data_gap_seconds=gap,
                                 writer_fenced=fenced, integrity_verified=correct)
            self.assertEqual(result["decision"] == "REVIEW_READY",
                             time <= 600 and gap <= 60 and fenced and correct)

    def test_gaps(self):
        for changes in (dict(report_day=98), dict(report_day=101), dict(period="old"),
                        dict(release="other"), dict(audit_id="other"), dict(register_complete=False),
                        dict(eligible=0, good=0), dict(window_days=29), dict(telemetry_complete=False)):
            self.assertEqual(self.result(**changes)["decision"], "NO_GO")

    def test_bad_numbers(self):
        for changes in (dict(invoice=True), dict(direct=-1), dict(shared=1.2), dict(good=100001)):
            with self.assertRaises(ValueError):
                self.result(**changes)

    def test_existing_failure_preserved(self):
        e = replace(BASE, recovery_drill=False, cost_allocation_and_budget=False)
        self.assertEqual(review(e, SAMPLE, (), ())["score"], 80)
