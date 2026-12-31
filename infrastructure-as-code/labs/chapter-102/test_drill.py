import unittest, itertools, tempfile, sqlite3
from unittest.mock import patch
from pathlib import Path
from dataclasses import replace
from backup_gate import RecoveryPoint, digest, validate, utc
from drill import review, read, FLAGS, OUTAGE
from schedule import worst_gap

ROOT = Path(__file__).parent / "fixtures"


class Drill(unittest.TestCase):
    def setUp(self):
        self.d = read(ROOT / "safe.json")
        self.j = self.d["jobs"][-1]
        self.p = RecoveryPoint(
            "rp-001",
            "payments",
            "2026-10-19T11:30:00Z",
            digest(b"a"),
            "east",
            "west",
            True,
            "2026-11-18T11:30:00Z",
            True,
            True,
            True,
        )

    def check_point(self, **fields):
        return validate(replace(self.p, **fields), OUTAGE, 30, payload=b"a")

    def deny(self, reason=None):
        r = review(self.d)
        self.assertEqual(r["decision"], "NO_GO")
        if reason:
            self.assertIn(reason, r["failed"])

    def test_digest_known(self):
        self.assertEqual(
            digest(b"test"),
            "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
        )

    def test_hash_wrong(self):
        self.assertIn("checksum", self.check_point(checksum_sha256="0" * 64)["failed"])

    def test_bytes_required(self):
        for v in (None, b"", b"wrong", "a"):
            self.assertIn("checksum", validate(self.p, OUTAGE, 30, payload=v)["failed"])

    def test_utc(self):
        self.assertEqual(utc(OUTAGE), utc(OUTAGE.replace("Z", "+00:00")))
        for v in [
            False,
            None,
            "2026-10-19T12:00:00-01:00",
            "2026-10-19T12:00:00.0000001Z",
            "2026-02-29T12:00:00Z",
        ]:
            with self.assertRaises(ValueError):
                utc(v)

    def test_age_limit(self):
        self.assertEqual(self.check_point()["decision"], "REVIEW_READY")
        self.assertIn(
            "freshness",
            self.check_point(created_utc="2026-10-19T11:29:59.999999Z")["failed"],
        )

    def test_limits(self):
        for v in [True, 1.5, "5", None, float("inf")]:
            with self.assertRaises(ValueError):
                validate(self.p, OUTAGE, v, payload=b"a")

    def test_lock_end(self):
        self.assertIn(
            "immutability",
            self.check_point(immutable_until_utc="2026-11-18T11:29:59Z")["failed"],
        )

    def test_boolean(self):
        for k, v in vars(self.p).items():
            if type(v) is bool:
                for x in [1, "false", None]:
                    self.assertEqual(self.check_point(**{k: x})["decision"], "NO_GO")

    def test_regions(self):
        for v in [None, "", "east", "EAST", "east ", " west"]:
            self.assertIn(
                "regional_separation", self.check_point(replica_region=v)["failed"]
            )

    def test_safe(self):
        r = review(self.d)
        self.assertEqual(r["decision"], "REVIEW_READY")
        self.assertEqual(
            (
                r["age_minutes"],
                r["copy_seconds"],
                r["recovery_minutes"],
                r["missing_ids"],
            ),
            (15, 300, 35, [3]),
        )

    def test_partial(self):
        self.assertEqual(review(read(ROOT / "unsafe.json"))["failed"], ["copy"])

    def test_corrupt(self):
        self.assertEqual(review(self.d, damaged=True)["failed"], ["checksum"])

    def test_wrong_value(self):
        self.assertEqual(review(self.d, bad_value=True)["failed"], ["payment mismatch"])

    def test_db_error(self):
        with patch("drill.sqlite3.connect", side_effect=sqlite3.DatabaseError()):
            self.deny()

    def test_time_limit(self):
        self.d["restored"] = "2026-10-19T13:00:00Z"
        self.assertEqual(review(self.d)["decision"], "REVIEW_READY")
        self.d["restored"] = "2026-10-19T13:00:00.000001Z"
        self.deny("rto")

    def test_future(self):
        for stamp in ["2026-10-19T11:59:59Z", "2026-10-19T13:15:01Z"]:
            self.d["restored"] = stamp
            self.deny("timeline")

    def test_copy_lag(self):
        self.j["finished"] = "2026-10-19T11:55:00Z"
        self.assertEqual(review(self.d)["decision"], "REVIEW_READY")
        for stamp in [
            "2026-10-19T11:55:01Z",
            "2026-10-19T11:44:59Z",
            "2026-10-19T12:01:00Z",
        ]:
            self.j["finished"] = stamp
            self.deny("copy")

    def test_missing_job(self):
        self.d["jobs"].pop()
        self.deny("missing scheduled job")

    def test_order(self):
        self.d["jobs"].reverse()
        self.assertEqual(review(self.d)["tested_id"], "vault-102/rp-1145")

    def test_duplicate(self):
        self.d["jobs"][0] = self.j
        self.deny("lineage")

    def test_mismatch(self):
        self.j["destination_id"] = "vault-102/rp-1130"
        self.deny("lineage")

    def test_stale_test(self):
        self.d["tested_id"] = "vault-102/rp-1130"
        self.deny("restore identity")

    def test_wrong_point(self):
        self.j["point"] = self.j["finished"]
        self.deny("lineage")

    def test_destination_expiry(self):
        self.j["locked_until"] = "2026-11-18T11:50:00Z"
        self.assertEqual(review(self.d)["decision"], "REVIEW_READY")
        self.j["locked_until"] = "2026-11-18T11:49:59Z"
        self.deny("retention")

    def test_scope(self):
        for k in self.d["scope"]:
            old = self.d["scope"][k]
            self.d["scope"][k] = "wrong"
            self.deny("scope or approvals")
            self.d["scope"][k] = old

    def test_approvals(self):
        self.d["approvers"]["dbre"] = self.d["approvers"]["sre"]
        self.deny("scope or approvals")

    def test_score(self):
        for n in [True, 101, 89, None, "100", 90, 100]:
            self.d["points"] = n
            self.assertEqual(
                review(self.d)["decision"] == "REVIEW_READY", n in (90, 100)
            )

    def test_flags(self):
        for bits in itertools.product([True, False], repeat=len(FLAGS)):
            self.d["controls"] = dict(zip(FLAGS, bits))
            self.assertEqual(review(self.d)["decision"] == "REVIEW_READY", all(bits))

    def test_missing(self):
        for k in self.d:
            self.assertEqual(
                review({a: b for a, b in self.d.items() if a != k})["decision"], "NO_GO"
            )

    def test_invalid_json(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "input"
            for s in ["1.0", "NaN", "Infinity", '{"id":1,"id":2}']:
                p.write_text(s)
                with self.assertRaises(ValueError):
                    read(p)

    def test_schedule(self):
        self.assertEqual(worst_gap(15, 10), 25)
        self.assertEqual(worst_gap(15, 10, 1), 40)

    def test_invalid_schedule(self):
        for v in [0, -1, True, 1.5, None]:
            with self.assertRaises(ValueError):
                worst_gap(v, 10)


class Scheduler(unittest.TestCase):
    def test_idempotence(self):
        from schedule import reconcile_slots

        states = {"a": "COMPLETE", "b": "COPYING"}
        result = reconcile_slots(["a", "b", "c"], states)
        self.assertEqual(
            result, {"a": "VERIFY_DESTINATION", "b": "POLL", "c": "CHECK_PROVIDER"}
        )
        self.assertEqual(reconcile_slots(["a", "b", "c"], states), result)

    def test_problem_jobs(self):
        from schedule import reconcile_slots

        self.assertEqual(
            reconcile_slots(["p", "f"], {"p": "PARTIAL", "f": "FAILED"}),
            {"p": "QUARANTINE", "f": "REVIEW_RETRY"},
        )

    def test_ambiguous(self):
        from schedule import reconcile_slots

        for keys, states in [
            (["a", "a"], {}),
            (["a"], {"a": None}),
            (["a"], {"b": "COMPLETE"}),
            (["a"], {"a": "TYPO"}),
        ]:
            with self.assertRaises(ValueError):
                reconcile_slots(keys, states)
