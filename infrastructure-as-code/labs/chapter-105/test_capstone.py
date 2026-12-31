from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
import unittest, sqlite3, tempfile, itertools
from acceptance_gate import Acceptance, assess, WEIGHTS
from capstone import read, review, digest, FLAGS, REQUIRED, ORDER
from payments import exercise, record

ROOT = Path(__file__).parent / "fixtures"


class Component(unittest.TestCase):
    def setUp(self):
        self.good = Acceptance("payments", 15, 5, 60, 25, *([True] * 12))

    def test_all_combinations(self):
        keys = [k for k, v in vars(self.good).items() if type(v) is bool]
        weights = [10, 5, 10, 10, 15, 10, 5, 5, 5, 3, 1, 1]
        self.assertEqual(sum(WEIGHTS.values()), 100)
        for values in itertools.product([True, False], repeat=12):
            r = assess(replace(self.good, **dict(zip(keys, values))))
            self.assertEqual(
                r["score"], 20 + sum(w for w, ok in zip(weights, values) if ok)
            )
            self.assertEqual(r["decision"] == "REVIEW_READY", all(values))

    def test_kubernetes(self):
        r = assess(replace(self.good, kubernetes_restore_verified=False))
        self.assertEqual((r["score"], r["decision"]), (90, "NO_GO"))

    def test_rollback(self):
        r = assess(replace(self.good, rollback_verified=False))
        self.assertEqual((r["score"], r["decision"]), (95, "NO_GO"))

    def test_invalid_service(self):
        for v in [None, " ", "payments ", 1]:
            with self.assertRaises(ValueError):
                assess(replace(self.good, service=v))

    def test_types(self):
        for k, v in vars(self.good).items():
            if type(v) is bool:
                for x in [1, "false", "true", None]:
                    self.assertEqual(
                        assess(replace(self.good, **{k: x}))["decision"], "NO_GO"
                    )
            if type(v) is int:
                for x in [-1, True, None, "1", 1.5, float("inf")]:
                    with self.assertRaises(ValueError):
                        assess(replace(self.good, **{k: x}))

    def test_boundaries(self):
        for gap, time in itertools.product((14, 15, 16), (59, 60, 61)):
            r = assess(
                replace(self.good, rpo_observed_minutes=gap, rto_observed_minutes=time)
            )
            self.assertEqual(r["decision"] == "REVIEW_READY", gap <= 15 and time <= 60)


class Integrated(unittest.TestCase):
    def setUp(self):
        self.d = read(ROOT / "safe.json")
        self.t = self.d["timeline"]

    def refresh(self):
        ref = digest({k: v for k, v in self.d.items() if k != "reviews"})
        for v in self.d["reviews"].values():
            v["digest"] = ref

    def deny(self, reason=None):
        self.refresh()
        with patch("capstone.exercise") as probe:
            r = review(self.d)
            self.assertEqual(r["decision"], "NO_GO")
            if reason:
                self.assertIn(reason, r["failed"])
            probe.assert_not_called()

    def test_valid(self):
        r = review(self.d)
        self.assertEqual(
            (r["decision"], r["gap_seconds"], r["recovery_seconds"]),
            ("REVIEW_READY", 300, 1500),
        )
        self.assertEqual(r["local_probe"]["payment_cents"], 4200)

    def test_bad(self):
        r = review(read(ROOT / "unsafe.json"))
        self.assertEqual(
            (r["decision"], r["score"], r["failed"]), ("NO_GO", 95, ["rollback"])
        )

    def test_stale_approvals(self):
        self.t["detected"] = "2026-10-19T12:03:00Z"
        self.assertEqual(set(review(self.d)["failed"]), {"sre_signoff", "dbre_signoff"})

    def test_wrong_role(self):
        self.d["reviews"]["sre"]["actor"] = "dbre-3"
        self.deny("sre_signoff")

    def test_unapproved(self):
        self.d["reviews"]["dbre"]["approved"] = "false"
        self.deny("dbre_signoff")

    def test_review_time(self):
        for t in ["2026-10-19T13:59:59Z", "2026-10-19T15:00:01Z"]:
            self.d["reviews"]["dbre"]["at"] = t
            self.deny("dbre_signoff")

    def test_missing_field(self):
        for k in self.d:
            self.assertEqual(
                review({a: b for a, b in self.d.items() if a != k})["decision"], "NO_GO"
            )

    def test_scope(self):
        for k, v in self.d["scope"].copy().items():
            self.d["scope"][k] = "changed"
            self.deny()
            self.d["scope"][k] = v

    def test_controls(self):
        for k in FLAGS:
            self.d["checks"][k] = False
            self.deny(k)
            self.d["checks"][k] = True

    def test_prerequisites(self):
        for k in REQUIRED:
            self.d["required"][k] = 1
            self.deny(k)
            self.d["required"][k] = True

    def test_writer(self):
        for seq in [
            ["east-1", "west-2"],
            ["east-1", "none", "west-2", "none", "east-1"],
        ]:
            self.d["authority"] = seq
            self.deny("writer_sequence")

    def test_reversed(self):
        for a, b in zip(ORDER, ORDER[1:]):
            self.t[a], self.t[b] = self.t[b], self.t[a]
            self.deny()
            self.t[a], self.t[b] = self.t[b], self.t[a]

    def test_late_payment_reconciliation(self):
        self.t["payments_reconciled"] = "2026-10-19T12:19:00Z"
        self.deny()

    def test_fence(self):
        self.t["verified"] = self.t["promoted"]
        self.deny()

    def test_return(self):
        self.t["returned"] = self.t["return_fenced"]
        self.deny()

    def test_clock(self):
        for v in [
            None,
            True,
            "2026-10-19T12:01:00",
            "2026-02-29T12:00:00Z",
            "2026-10-19T12:00:00-04:00",
        ]:
            self.t["detected"] = v
            self.deny()

    def test_late_copy(self):
        self.t["copied"] = "2026-10-19T12:00:01Z"
        self.deny()

    def test_rpo_one_second(self):
        self.t["point"] = "2026-10-19T11:44:59Z"
        self.deny("rpo")

    def test_wrong_marker(self):
        self.t["point"] = "2026-10-19T11:59:00Z"
        self.refresh()
        self.assertEqual(review(self.d)["decision"], "NO_GO")

    def test_rto(self):
        self.t["validated"] = "2026-10-19T13:00:00Z"
        self.refresh()
        self.assertEqual(review(self.d)["decision"], "REVIEW_READY")
        self.t["validated"] = "2026-10-19T13:00:01Z"
        self.deny("rto")

    def test_no_database(self):
        with patch("capstone.exercise", side_effect=sqlite3.DatabaseError()):
            self.assertEqual(review(self.d)["decision"], "NO_GO")

    def test_input(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "input"
            for raw in ['{"x":1,"x":1}', "1.5", "NaN", "Infinity", "["]:
                p.write_text(raw)
                with self.assertRaises(ValueError):
                    read(p)


class Restore(unittest.TestCase):
    def test_replay(self):
        r = exercise()
        self.assertEqual(
            (r["missing_at_restore"], r["effects_including_probe"]), (["p3"], 4)
        )

    def test_copy(self):
        with self.assertRaisesRegex(ValueError, "checksum"):
            exercise(corrupt=True)

    def test_missing_event(self):
        with self.assertRaisesRegex(ValueError, "outbox"):
            exercise(omit_event=True)

    def test_divergence(self):
        with self.assertRaisesRegex(ValueError, "conflicting effect"):
            exercise(conflict=True)

    def test_skip_repair(self):
        with self.assertRaisesRegex(ValueError, "unreconciled"):
            exercise(skip_repair=True)

    def test_conflicting_retry(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript(
            "CREATE TABLE payments(id TEXT PRIMARY KEY,cents INTEGER,committed TEXT);CREATE TABLE outbox(id TEXT PRIMARY KEY,cents INTEGER);"
        )
        record(db, ("x", 100, "t"))
        with self.assertRaisesRegex(ValueError, "conflicting payment"):
            record(db, ("x", 200, "t"))
        self.assertEqual(db.execute("SELECT * FROM outbox").fetchall(), [("x", 100)])
