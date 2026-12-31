from dataclasses import replace
from itertools import product
import unittest

from examples import BASE, MARKS, RECORDS, examples_only
from final_gate import assess, review, ELIGIBLE, PHASES


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.approvals = examples_only(BASE, MARKS, RECORDS)

    def test_matrix(self):
        flags = [key for key, value in vars(BASE).items() if type(value) is bool]
        self.assertEqual(len(flags), 16)
        for values in product((False, True), repeat=len(flags)):
            result = assess(replace(BASE, **dict(zip(flags, values))))
            self.assertEqual(result["decision"] == ELIGIBLE, all(values))
            self.assertEqual(result["score"], 10 * sum(values[2:12]))

    def test_scope(self):
        for changes in (dict(tenant="other", authorized_tenant="other"), dict(environment="prod"),
                        dict(environment="dev"), dict(assessment_id="unknown")):
            self.assertEqual(assess(replace(BASE, **changes))["decision"], "NO_GO")

    def test_types(self):
        for key, value in vars(BASE).items():
            for bad in {str: [None, " "], bool: ["false", None, 1, 0], int: [True, 0.5, "0"]}[type(value)]:
                with self.assertRaises(ValueError):
                    assess(replace(BASE, **{key: bad}))

    def test_phase_boundaries(self):
        for points in (23, 24, 25):
            marks = dict(MARKS, build=points)
            result = review(BASE, marks, RECORDS, examples_only(BASE, marks, RECORDS))
            self.assertEqual(result["decision"] == ELIGIBLE, points >= 24)
        for key, limit in PHASES.items():
            for bad in (True, -1, limit+1):
                with self.assertRaises(ValueError):
                    review(BASE, dict(MARKS, **{key: bad}), RECORDS, self.approvals)
        with self.assertRaises(ValueError):
            review(BASE, {}, RECORDS, self.approvals)

    def test_conflicting_evidence(self):
        for changes in (dict(tenant="other"), dict(assessment_id="other"), dict(environment="prod"),
                        dict(release="old"), dict(collected_day=112), dict(collected_day=121),
                        dict(passed=False), dict(verified=False), dict(chapter=119),
                        dict(evidence_id="EXAMPLE-117")):
            records = (replace(RECORDS[0], **changes),) + RECORDS[1:]
            self.assertEqual(review(BASE, MARKS, records, examples_only(BASE, MARKS, records))
                             ["decision"], "NO_GO")

    def test_incomplete(self):
        for records in ((), RECORDS[:-1], RECORDS + RECORDS[:1]):
            self.assertIn("evidence_coverage", review(BASE, MARKS, records, self.approvals)["failed_controls"])

    def test_revised_report_same_id(self):
        updated = (replace(RECORDS[0], report_text="Independent retest, revision 2"),) + RECORDS[1:]
        self.assertEqual(review(BASE, MARKS, updated, self.approvals)["decision"], "NO_GO")
        fresh = examples_only(BASE, MARKS, updated)
        self.assertEqual(review(BASE, MARKS, updated, fresh)["decision"], ELIGIBLE)

    def test_empty_report(self):
        with self.assertRaises(ValueError):
            review(BASE, MARKS, (replace(RECORDS[0], report_text=" "),) + RECORDS[1:], self.approvals)

    def test_duplicate_report_body(self):
        duplicate = (replace(RECORDS[0], report_text=RECORDS[1].report_text),) + RECORDS[1:]
        self.assertIn("evidence_coverage", review(BASE, MARKS, duplicate,
                      examples_only(BASE, MARKS, duplicate))["failed_controls"])

    def test_binding(self):
        self.assertEqual(review(BASE, MARKS, RECORDS[::-1], self.approvals)["decision"], ELIGIBLE)
        for marks, records in ((dict(MARKS, build=29), RECORDS),
                               (MARKS, (replace(RECORDS[0], evidence_id="new"),) + RECORDS[1:])):
            self.assertEqual(review(BASE, marks, records, self.approvals)["decision"], "NO_GO")

    def test_signatures(self):
        for changes in (dict(issued_day=118), dict(issued_day=121), dict(expires_day=120),
                        dict(expires_day=127), dict(approved=False), dict(revoked=True),
                        dict(role="sre"), dict(reviewer="sam"), dict(subject="wrong")):
            changed = (replace(self.approvals[0], **changes),) + self.approvals[1:]
            self.assertEqual(review(BASE, MARKS, RECORDS, changed)["decision"], "NO_GO")
        self.assertEqual(review(BASE, MARKS, RECORDS, self.approvals[:2])["decision"], "NO_GO")
