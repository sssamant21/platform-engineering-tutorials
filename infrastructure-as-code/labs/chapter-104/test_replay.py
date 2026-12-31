from pathlib import Path
from unittest.mock import patch
from dataclasses import replace
import unittest, tempfile, sqlite3, itertools
from chaos_gate import DrillEvidence, assess
from replay import read, review, metrics, CONTROL, PREFLIGHT, AFTER
from transaction import exercise
from campaign import status

ROOT = Path(__file__).parent / "fixtures"


class Replay(unittest.TestCase):
    def setUp(self):
        self.d = read(ROOT / "safe.json")
        self.samples = self.d["samples"]
        self.t = self.d["timeline"]
        self.good = DrillEvidence(
            "orders", "orders-dr", *([True] * 8), 60, 300, 240, 900, True, True
        )

    def deny(self, phase, reason=None):
        with patch("replay.exercise") as probe:
            r = review(self.d)
            self.assertEqual((r["decision"], r["phase"]), ("NO_GO", phase))
            if reason:
                self.assertIn(reason, r["failed"])
            probe.assert_not_called()
        return r

    def test_good(self):
        r = review(self.d)
        self.assertEqual(
            (
                r["decision"],
                r["gap_seconds"],
                r["recovery_seconds"],
                r["detection_seconds"],
                r["decision_seconds"],
            ),
            ("REVIEW_READY", 60, 240, 10, 10),
        )

    def test_bad(self):
        self.d = read(ROOT / "unsafe.json")
        self.assertEqual(self.deny("ABORT", "telemetry")["slot_seconds"], 10)

    def test_flag_matrix(self):
        keys = [k for k, v in vars(self.good).items() if type(v) is bool]
        for values in itertools.product([True, False], repeat=len(keys)):
            self.assertEqual(
                assess(replace(self.good, **dict(zip(keys, values))))["decision"]
                == "REVIEW_READY",
                all(values),
            )

    def test_types(self):
        for k, v in vars(self.good).items():
            if type(v) is bool:
                for x in ("false", 1, None):
                    self.assertEqual(
                        assess(replace(self.good, **{k: x}))["decision"], "NO_GO"
                    )
            elif type(v) is int:
                for x in (-1, True, 1.1, float("inf"), None):
                    with self.assertRaises(ValueError):
                        assess(replace(self.good, **{k: x}))
            else:
                for x in ("  ", None, 1):
                    with self.assertRaises(ValueError):
                        assess(replace(self.good, **{k: x}))

    def test_preflight(self):
        for k in PREFLIGHT:
            self.d["preflight"][k] = "false"
            self.deny("BLOCK", "preflight")
            self.d["preflight"][k] = True

    def test_scope(self):
        for k in self.d["scope"]:
            old = self.d["scope"][k]
            self.d["scope"][k] = "*"
            self.deny("BLOCK")
            self.d["scope"][k] = old

    def test_approvals(self):
        self.d["approvals"]["sre"] = self.d["approvals"]["dbre"]
        self.deny("BLOCK")

    def test_zero_traffic(self):
        self.d["baseline"]["requests"] = 0
        self.deny("BLOCK")

    def test_thresholds(self):
        for a, b, expected in [
            (19, 499, True),
            (20, 499, False),
            (19, 500, False),
            (0, 0, False),
            (-1, 200, False),
            (1, True, False),
        ]:
            self.assertEqual(
                metrics(dict(requests=1000, errors=a, p99_ms=b), False), expected
            )

    def test_baseline(self):
        for a, b, expected in [(1, 250, True), (2, 250, False), (1, 251, False)]:
            self.assertEqual(
                metrics(dict(requests=1000, errors=a, p99_ms=b), True), expected
            )

    def test_controls(self):
        for sample in self.samples:
            for k in CONTROL:
                sample[k] = False
                self.assertEqual(
                    self.deny("ABORT", k)["slot_seconds"], sample["second"]
                )
                sample[k] = True

    def test_stop(self):
        self.samples[0]["stop_requested"] = True
        self.samples[1]["telemetry"] = False
        self.assertEqual(self.deny("ABORT", "stop_requested")["slot_seconds"], 0)

    def test_lost_last(self):
        self.samples.pop()
        self.deny("ABORT", "missing")

    def test_duplicate(self):
        self.samples[2]["second"] = 10
        self.deny("ABORT", "cadence")

    def test_extra(self):
        self.samples.append(self.samples[-1])
        self.deny("ABORT", "extra_sample")

    def test_no_fault(self):
        self.samples[0]["active"] = False
        self.deny("ABORT", "fault_state")

    def test_persistent_fault(self):
        self.samples[-1]["active"] = True
        self.deny("ABORT", "fault_state")

    def test_escape(self):
        for v in [[], ["orders-1"], ["orders-0", "orders-1"]]:
            self.samples[1]["targets"] = v
            self.deny("ABORT", "scope")

    def test_errors(self):
        self.samples[2]["metrics"]["errors"] = 20
        self.deny("ABORT", "threshold")

    def test_missing_metrics(self):
        del self.samples[0]["metrics"]
        self.deny("ABORT", "schema")

    def test_recovery(self):
        for k in AFTER:
            self.d["after"][k] = False
            self.deny("REJECT", "recovery")
            self.d["after"][k] = True

    def test_final(self):
        self.d["final"]["p99_ms"] = 251
        self.deny("REJECT", "recovery")

    def test_rpo(self):
        self.t["point"] = "2026-10-19T11:55:00Z"
        self.assertEqual(review(self.d)["decision"], "REVIEW_READY")
        self.t["point"] = "2026-10-19T11:54:59Z"
        self.deny("REJECT", "rpo")

    def test_rto(self):
        self.t["validated"] = "2026-10-19T12:15:00Z"
        self.assertEqual(review(self.d)["decision"], "REVIEW_READY")
        self.t["validated"] = "2026-10-19T12:15:01Z"
        self.deny("REJECT", "rto")

    def test_impact_clock(self):
        self.t["impact"] = "2026-10-19T12:00:05Z"
        r = review(self.d)
        self.assertEqual(
            (r["gap_seconds"], r["recovery_seconds"], r["detection_seconds"]),
            (65, 235, 10),
        )

    def test_detection(self):
        self.t.update(alert="2026-10-19T12:00:21Z", decision="2026-10-19T12:00:22Z")
        self.deny("REJECT", "detection")

    def test_reversed(self):
        self.t["point"] = self.t["alert"]
        self.deny("REJECT", "timeline")

    def test_bad_time(self):
        for x in [None, "2026-10-19T12:00:00", "2026-02-29T12:00:00Z"]:
            self.t["impact"] = x
            self.deny("REJECT", "timeline")

    def test_score(self):
        for v in (True, 89, 101, None, "90"):
            self.d["score"] = v
            self.deny("REJECT", "score")

    def test_parser(self):
        with tempfile.TemporaryDirectory() as p:
            f = Path(p) / "input"
            for raw in ["NaN", "1.0", "Infinity", '{"a":1,"a":2}']:
                f.write_text(raw)
                with self.assertRaises(ValueError):
                    read(f)

    def test_local(self):
        self.assertEqual(
            exercise(),
            dict(
                rolled_back=True,
                orders=1,
                charges=1,
                cents=2500,
                duplicate_rejected=True,
            ),
        )

    def test_db_failure(self):
        with patch("replay.exercise", side_effect=sqlite3.OperationalError()):
            self.assertEqual(review(self.d)["decision"], "NO_GO")

    def test_freshness(self):
        records = [(self.t["validated"], "REVIEW_READY")]
        self.assertEqual(status(records, "2026-10-26T12:03:59Z"), "CURRENT")
        self.assertEqual(status(records, "2026-10-26T12:04:00Z"), "REQUEST_REVIEW")

    def test_latest_failure(self):
        records = [
            (self.t["validated"], "REVIEW_READY"),
            ("2026-10-20T12:04:00Z", "NO_GO"),
        ]
        self.assertEqual(status(records, "2026-10-21T12:04:00Z"), "REMEDIATE")

    def test_malformed_history(self):
        self.assertEqual(status({}, self.t["validated"]), "INVALID")

    def test_missing_history_invalid_clock(self):
        self.assertEqual(status([], "bad-clock"), "INVALID")

    def test_timestamp_upper_bound(self):
        self.t.update({key: "9999-12-31T23:59:55Z" for key in self.t})
        self.deny("REJECT", "timeline")

    def test_history(self):
        row = (self.t["validated"], "REVIEW_READY")
        self.assertEqual(status([], self.t["validated"]), "REQUEST_REVIEW")
        self.assertEqual(status([row, row], self.t["validated"]), "INVALID")
        self.assertEqual(status([row], self.t["onset"]), "INVALID")
