import unittest
from dataclasses import replace
from backup_gate import RecoveryPoint, validate, digest


class BackupGateTests(unittest.TestCase):
    def setUp(self):
        self.p = RecoveryPoint(
            "rp-001",
            "payments-postgres",
            "2026-10-19T11:45:00Z",
            digest(b"synthetic"),
            "us-east-1",
            "us-west-2",
            True,
            "2026-11-19T12:00:00Z",
            True,
            True,
            True,
        )
        self.now = "2026-10-19T12:00:00Z"

    def check(self, p):
        return validate(p, self.now, 30, payload=b"synthetic")

    def test_valid(self):
        self.assertEqual(self.check(self.p)["decision"], "REVIEW_READY")

    def test_expired(self):
        self.assertIn(
            "freshness", validate(self.p, self.now, 10, payload=b"synthetic")["failed"]
        )

    def test_isolation(self):
        for field, value in [
            ("replica_region", "us-east-1"),
            ("isolated_account", False),
            ("immutable_until_utc", "2026-10-19T11:50:00Z"),
            ("restore_verified", False),
            ("encryption_key_accessible", False),
            ("state_manifest_present", False),
            ("checksum_sha256", "bad"),
        ]:
            with self.subTest(field=field):
                self.assertEqual(
                    self.check(replace(self.p, **{field: value}))["decision"], "NO_GO"
                )

    def test_future_backup_rejected(self):
        with self.assertRaises(ValueError):
            self.check(replace(self.p, created_utc="2026-10-19T13:00:00Z"))

    def test_naive_utc_rejected(self):
        with self.assertRaises(ValueError):
            self.check(replace(self.p, created_utc="2026-10-19T11:45:00"))

    def test_negative_age_limit_rejected(self):
        with self.assertRaises(ValueError):
            validate(self.p, self.now, -1, payload=b"synthetic")


if __name__ == "__main__":
    unittest.main()
