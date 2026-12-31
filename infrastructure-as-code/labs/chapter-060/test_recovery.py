from unittest import TestCase
from pathlib import Path
from capstone_gate import parse
from recovery import assess, FLAGS

DATA = parse((Path(__file__).parent / "fixtures/recovery.json").read_bytes())


class RecoveryTests(TestCase):
    def test_example(self):
        self.assertEqual(
            assess(DATA),
            dict(
                gap_seconds=600,
                outage_seconds=2700,
                remaining_failures=250,
                burn_rate=3.0,
                misses=[],
            ),
        )

    def test_exact_limits(self):
        self.assertEqual(
            assess(
                dict(
                    DATA,
                    recovered_through="2026-11-16T09:45:00Z",
                    service_verified="2026-11-16T11:00:00Z",
                    monthly_failed=1000,
                )
            )["misses"],
            [],
        )

    def test_all_misses(self):
        self.assertEqual(
            assess(
                dict(
                    DATA,
                    recovered_through="2026-11-16T09:44:59Z",
                    service_verified="2026-11-16T11:00:01Z",
                    monthly_failed=1001,
                )
            )["misses"],
            ["RPO exceeded", "RTO exceeded", "availability missed"],
        )

    def test_zero_loss(self):
        self.assertEqual(
            assess(dict(DATA, recovered_through=DATA["interruption"]))["gap_seconds"], 0
        )

    def test_missing_fields(self):
        for k in DATA:
            item = DATA.copy()
            del item[k]
            self.assertRaises(ValueError, assess, item)

    def test_required_evidence(self):
        for k in FLAGS:
            for v in (False, 1, None, "true"):
                self.assertRaises(ValueError, assess, dict(DATA, **{k: v}))

    def test_unordered_events(self):
        for k in ("service_verified", "recovered_through"):
            self.assertRaises(
                ValueError,
                assess,
                dict(
                    DATA,
                    **{
                        k: (
                            "2026-11-16T10:00:01Z"
                            if k == "recovered_through"
                            else DATA["interruption"]
                        )
                    }
                ),
            )

    def test_invalid_timestamp(self):
        self.assertRaises(ValueError, assess, dict(DATA, interruption="10:00"))

    def test_inconsistent_counts(self):
        for values in (
            {"monthly_failed": True},
            {"monthly_eligible": 0},
            {"recent_eligible": 0},
            {"recent_failed": 751},
            {"recent_failed": -1},
            {"recent_eligible": 1000000},
        ):
            self.assertRaises(ValueError, assess, dict(DATA, **values))

    def test_no_rounding_up(self):
        self.assertEqual(
            assess(dict(DATA, monthly_eligible=999999))["remaining_failures"], 249
        )


class RecoveryCommandTests(TestCase):
    def run_case(self, expected, **changes):
        import json
        import subprocess
        import sys
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            copied = Path(folder) / "exercise copy.json"
            copied.write_text(json.dumps(dict(DATA, **changes)), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, Path(__file__).resolve().with_name("recovery.py"), copied],
                cwd=folder, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(result.returncode, expected, result.stderr)
            return result.stdout

    def test_exact_boundaries(self):
        output = self.run_case(0, recovered_through="2026-11-16T09:45:00Z",
                               service_verified="2026-11-16T11:00:00Z")
        self.assertIn("'gap_seconds': 900", output)
        self.assertIn("'outage_seconds': 3600", output)

    def test_gap_one_second_over(self):
        output = self.run_case(1, recovered_through="2026-11-16T09:44:59Z")
        self.assertIn("['RPO exceeded']", output)

    def test_outage_one_second_over(self):
        output = self.run_case(1, service_verified="2026-11-16T11:00:01Z")
        self.assertIn("['RTO exceeded']", output)

    def test_monthly_budget_exhausted(self):
        self.assertIn("['availability missed']", self.run_case(1, monthly_failed=1001))

    def test_unverified_service(self):
        self.assertEqual(self.run_case(2, client_verified=False), "")

    def test_recovery_across_midnight(self):
        output = self.run_case(0, recovered_through="2026-11-16T23:45:00Z",
                               interruption="2026-11-16T23:55:00Z",
                               service_verified="2026-11-17T00:40:00Z")
        self.assertIn("'outage_seconds': 2700", output)
