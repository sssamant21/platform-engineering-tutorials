from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from itertools import product
import sqlite3, unittest, tempfile
from dr_gate import RecoveryEvidence, parse_utc, evaluate
from rehearsal import read, review, CONTROLS, REVIEWERS
from restore import restore

ROOT = Path(__file__).parent / "fixtures"


class Rehearsal(unittest.TestCase):
    def setUp(self):
        self.d = read(ROOT / "safe.json")
        self.e = RecoveryEvidence(**self.d["evidence"])

    def deny(self):
        self.assertEqual(review(self.d)["decision"], "NO_GO")

    def test_safe(self):
        r = review(self.d)
        self.assertEqual(
            (r["decision"], r["observed_rpo_minutes"], r["observed_rto_minutes"]),
            ("REVIEW_READY", 10, 35),
        )

    def test_unsafe(self):
        bad = review(read(ROOT / "unsafe.json"))
        self.assertEqual(set(bad["failed_controls"]), {"rto", "fenced"})

    def test_exact_limit(self):
        c = replace(
            self.e,
            latest_recoverable_point="2026-10-19T11:45:00Z",
            service_restored="2026-10-19T13:00:00Z",
        )
        self.assertEqual(evaluate(c)["decision"], "REVIEW_READY")

    def test_above_limit(self):
        c = replace(
            self.e,
            latest_recoverable_point="2026-10-19T11:44:59.999999Z",
            service_restored="2026-10-19T13:00:00.000001Z",
        )
        self.assertEqual(evaluate(c)["failed_controls"], ["rpo", "rto"])

    def test_zero_targets(self):
        c = replace(self.e, rpo_target_minutes=0, rto_target_minutes=0)
        self.assertEqual(evaluate(c)["decision"], "NO_GO")
        self.assertEqual(
            evaluate(
                replace(
                    c,
                    latest_recoverable_point=c.outage_started,
                    service_restored=c.outage_started,
                )
            )["decision"],
            "REVIEW_READY",
        )

    def test_midnight(self):
        c = replace(
            self.e,
            latest_recoverable_point="2024-02-29T23:50:00Z",
            outage_started="2024-03-01T00:01:00Z",
            service_restored="2024-03-01T00:21:00Z",
        )
        self.assertEqual(evaluate(c)["observed_rpo_minutes"], 11)

    def test_bad_time(self):
        for t in [
            None,
            False,
            "",
            "2026-02-29T12:00:00Z",
            "2026-10-19T12:00:00-07:00",
            "2026-10-19T12:00:00.0000001Z",
            "2026-10-19T12:00:00-00:00",
        ]:
            with self.assertRaises(ValueError):
                parse_utc(t)

    def test_offset(self):
        self.assertEqual(
            parse_utc(self.e.outage_started), parse_utc("2026-10-19T12:00:00+00:00")
        )

    def test_reversed(self):
        with self.assertRaises(ValueError):
            evaluate(replace(self.e, service_restored=self.e.latest_recoverable_point))

    def test_contract(self):
        for k in ("tier", "service"):
            for v in [None, 1, "  ", "a "]:
                with self.assertRaises(ValueError):
                    evaluate(replace(self.e, **{k: v}))

    def test_targets(self):
        for k in ("rpo_target_minutes", "rto_target_minutes"):
            for v in [True, -1, None, 1.0, "1", float("inf"), 10**30]:
                with self.assertRaises(ValueError):
                    evaluate(replace(self.e, **{k: v}))

    def test_boolean_types(self):
        for k, v in vars(self.e).items():
            if type(v) is bool:
                for x in ["false", "true", 1, None]:
                    self.assertEqual(
                        evaluate(replace(self.e, **{k: x}))["decision"], "NO_GO"
                    )

    def test_contract_binding(self):
        for k, v in [
            ("service", "other"),
            ("tier", "tier-2"),
            ("rpo_target_minutes", 20),
            ("rto_target_minutes", 65),
        ]:
            self.d["evidence"] = dict(vars(self.e), **{k: v})
            self.deny()

    def test_omissions(self):
        for k in self.d:
            self.assertEqual(
                review({a: b for a, b in self.d.items() if a != k})["decision"], "NO_GO"
            )

    def test_omitted_evidence(self):
        for k in vars(self.e):
            self.d["evidence"] = {a: b for a, b in vars(self.e).items() if a != k}
            self.deny()

    def test_unverified(self):
        self.d["evidence"]["latest_recoverable_point"] = "2026-10-19T11:59:00Z"
        self.deny()
        self.assertNotIn("observed_rpo_minutes", review(self.d))

    def test_controls(self):
        with patch("rehearsal.restore", return_value=restore()):
            for bits in product((True, False), repeat=len(CONTROLS)):
                self.d["controls"] = dict(zip(CONTROLS, bits))
                self.assertEqual(
                    review(self.d)["decision"] == "REVIEW_READY", all(bits)
                )

    def test_score(self):
        for n in [True, 101, 89, None, "100", 90, 100]:
            self.d["points"] = n
            self.assertEqual(
                review(self.d)["decision"] == "REVIEW_READY", n in (90, 100)
            )

    def test_reviewers(self):
        for r in REVIEWERS:
            self.d["reviewers"] = dict(REVIEWERS, **{r: "author"})
            self.deny()

    def test_database_ready(self):
        self.d["evidence"]["service_restored"] = self.d["database_ready"]
        self.deny()

    def test_detection(self):
        self.d["detected"] = "2026-10-19T11:59:00Z"
        self.deny()

    def test_late_review(self):
        self.d["reviewed"] = "2026-10-19T13:31:00Z"
        self.deny()

    def test_backup(self):
        report = restore()
        self.assertEqual(report["recovered_ids"], [1, 2])
        self.assertEqual(report["missing_ids"], [3])
        self.assertTrue(report["write_probe"])

    def test_corruption(self):
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            restore(corrupt=True)

    def test_consistency(self):
        with self.assertRaisesRegex(ValueError, "order mismatch"):
            restore(wrong_amount=True)

    def test_no_db(self):
        with patch("rehearsal.restore", side_effect=sqlite3.DatabaseError()):
            self.deny()

    def test_parser(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "input"
            for s in ['{"a":1,"a":2}', "1.5", "NaN", "Infinity"]:
                p.write_text(s)
                with self.assertRaises(ValueError):
                    read(p)
