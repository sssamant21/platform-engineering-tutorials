import json, tempfile, unittest, subprocess, sys
from pathlib import Path
from telemetry_gate import validate, read, DASH, POLICY
from dashboard_gate import assess as dashboard
from cardinality_gate import assess as series
from slo_engine import assess

E = read(DASH.parent / "safe.json")
D = read(DASH)


class Integration(unittest.TestCase):
    def test_age_mismatch(self):
        for k in [
            "telemetry_age_minutes",
            "drift_age_minutes",
            "last_scan_minute",
            "last_sample_minute",
            "evaluated_minute",
        ]:
            self.assertTrue(validate(dict(E, **{k: E[k] + 1}), POLICY))

    def test_future(self):
        self.assertTrue(
            validate(dict(E, last_sample_minute=101, telemetry_age_minutes=-1), POLICY)
        )

    def test_subject(self):
        for k in ["ticket", "artifact_digest", "source_commit"]:
            self.assertTrue(validate(dict(E, **{k: "other"}), POLICY))

    def test_schema(self):
        for changes in [
            dict(schema_version=True),
            dict(extra=True),
            dict(export_failures=0.0),
        ]:
            self.assertTrue(validate(dict(E, **changes), POLICY))

    def test_policy(self):
        for changes in [
            dict(schema_version=True),
            dict(extra=True),
            dict(max_export_failures=False),
        ]:
            self.assertTrue(validate(E, dict(POLICY, **changes)))

    def test_empty(self):
        self.assertTrue(
            validate(
                dict(E, period_attempts=0, period_failed=0, error_rate_percent=0),
                POLICY,
            )
        )

    def test_disagreement(self):
        self.assertTrue(validate(dict(E, error_rate_percent=0), POLICY))

    def test_limit(self):
        for n in [99, 100, 101]:
            self.assertEqual(
                bool(
                    validate(
                        dict(E, period_failed=n, error_rate_percent=n / 100), POLICY
                    )
                ),
                n > 100,
            )

    def test_budget_precision(self):
        self.assertEqual(assess(1000, 1)[1]["remaining_errors"], 0)

    def test_window_subset(self):
        for t, n in [(1001, 2), (10, 3), (999, 0)]:
            self.assertTrue(assess(1000, 2, window_total=t, window_errors=n)[0])

    def test_large(self):
        self.assertTrue(assess(2**63, 0)[0])

    def test_histogram(self):
        self.assertEqual(
            series({"environment": 3, "tool": 4}, finite_buckets=7, targets=2),
            ([], 240),
        )
        self.assertTrue(
            series({"environment": 3, "tool": 4}, 239, finite_buckets=7, targets=2)[0]
        )

    def test_dimensions(self):
        for k in ["targets", "finite_buckets"]:
            for v in [True, 0, -1, 1.5]:
                self.assertTrue(series({"environment": 1}, **{k: v})[0])

    def test_panel_shape(self):
        self.assertTrue(dashboard(dict(D, panels=[{}])))

    def test_panel_time(self):
        for t in [94, 101, None, True]:
            self.assertTrue(
                dashboard(dict(D, panel_minutes=dict(D["panel_minutes"], dbre=t)))
            )

    def test_panel_boundary(self):
        self.assertFalse(
            dashboard(
                dict(
                    D,
                    panel_minutes=dict(D["panel_minutes"], dbre=95),
                    freshness_minutes=5,
                )
            )
        )

    def test_missing_dashboard(self):
        self.assertTrue(validate(E, POLICY, dashboard=DASH.parent / "absent"))

    def test_dashboard_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "dashboard"
            for change in [
                dict(ticket="other"),
                dict(owner="unknown"),
                dict(runbook="../wrong"),
                dict(panel_minutes={}),
                dict(freshness_minutes=0),
            ]:
                p.write_text(json.dumps(dict(D, **change)))
                self.assertTrue(validate(E, POLICY, dashboard=p))

    def test_input_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "input"
            for raw in ['{"a":0,"a":1}', "NaN", "Infinity", "1e900", "secret-marker"]:
                p.write_text(raw)
                r = subprocess.run(
                    [sys.executable, "telemetry_gate.py", p, "policy.json"],
                    cwd=DASH.parent.parent,
                    capture_output=True,
                )
                self.assertEqual(r.returncode, 2)
                self.assertNotIn(b"secret-marker", r.stdout + r.stderr)
