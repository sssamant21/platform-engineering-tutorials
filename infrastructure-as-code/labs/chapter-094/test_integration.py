import itertools, json, subprocess, sys, tempfile, unittest
from pathlib import Path
from reliability_gate import ROOT, read, validate, POLICY
from change_gate import decide
from slo_math import calculate
from alert_policy import classify

E = read(ROOT / "safe.json")
C = read(ROOT / "change-safe.json")
B = read(ROOT / "burn-safe.json")


class Alerts(unittest.TestCase):
    def test_matrix(self):
        for a, b, c, d, e in itertools.product(
            [0, 14.39, 14.4], [0, 14.39, 14.4], [0, 5.99, 6], [0, 1, 5.99, 6], [0, 1]
        ):
            burns = dict(zip(["5m", "1h", "30m", "6h", "3d"], [a, b, c, d, e]))
            page = min(a, b) >= 14.4 or min(c, d) >= 6
            expected = "PAGE" if page else "TICKET" if min(d, e) >= 1 else "OK"
            self.assertEqual(classify(burns, B["counts"]), expected)

    def test_missing(self):
        b = {"5m": 15, "1h": 15}
        self.assertEqual(classify(b, B["counts"]), "PAGE")
        self.assertEqual(classify(b, B["counts"], False), "UNKNOWN")
        self.assertEqual(classify({"1h": 15}, B["counts"]), "UNKNOWN")

    def test_budget_exact(self):
        r = calculate(1000, 1)[1]
        self.assertEqual(r["remaining_bad"], 0)
        self.assertTrue(r["exhausted"])

    def test_threshold(self):
        r = calculate(100000, 72, windows={"5m": [5000, 72]})[1]
        self.assertEqual(r["burn_rates"]["5m"], 14.4)

    def test_nested(self):
        for pair in [[999, 1], [1001, 4], [1000, 1], [2000, 6]]:
            self.assertTrue(
                calculate(10000, 5, windows={"5m": [1000, 2], "1h": pair})[0]
            )

    def test_period(self):
        for pair in [[200, 0], [100, 0], [99, 3]]:
            self.assertTrue(calculate(100, 2, windows={"5m": pair})[0])

    def test_finite(self):
        for x in [float("nan"), float("inf"), True, -1, 1001]:
            self.assertEqual(
                classify(dict(B["burns"], **{"1h": x}), B["counts"]), "UNKNOWN"
            )

    def test_control(self):
        for status, exhausted, expected in [
            ("PAGE", False, "HOLD"),
            ("TICKET", False, "HOLD"),
            ("OK", True, "HOLD"),
            ("UNKNOWN", False, "QUARANTINE"),
            ("OK", 1, "QUARANTINE"),
        ]:
            self.assertEqual(
                decide(C, alert=status, budget_exhausted=exhausted), expected
            )

    def test_extra(self):
        self.assertEqual(
            decide(dict(C, unexpected=True), alert="OK", budget_exhausted=False),
            "QUARANTINE",
        )


class Gate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.records = {
            n: read(ROOT / (n + ".json"))
            for n in ["observations", "change-safe", "burn-safe"]
        }
        self.o = self.records["observations"]
        self.b = self.records["burn-safe"]
        self.c = self.records["change-safe"]

    def result(self, **changes):
        for k, v in self.records.items():
            (self.root / (k + ".json")).write_text(json.dumps(v))
        return validate(dict(E, **changes), POLICY, root=self.root)

    def test_summary(self):
        for k in [
            "telemetry_age_minutes",
            "alert_delivery_minutes",
            "rpo_minutes",
            "rto_minutes",
            "error_budget_consumed_percent",
        ]:
            self.assertTrue(self.result(**{k: 0}))

    def test_exhausted(self):
        self.o["period_bad"] = 1000
        self.assertEqual(self.result(error_budget_consumed_percent=100), ["HOLD"])

    def test_ticket(self):
        self.o["period_bad"] = 300
        for k, bad in [("3d", 250), ("6h", 50)]:
            self.o["windows"][k][1] = bad
            self.b["burns"][k] = 1
        self.assertEqual(self.result(error_budget_consumed_percent=30), ["HOLD"])

    def test_page(self):
        for k, bad in zip(["5m", "30m", "1h", "6h", "3d"], [15, 75, 150, 150, 150]):
            self.o["windows"][k][1] = bad
            self.b["burns"][k] = 1000 * bad / self.b["counts"][k]
        self.assertEqual(self.result(), ["HOLD"])

    def test_forged_burn(self):
        self.b["burns"]["6h"] = 0
        self.assertTrue(self.result())

    def test_stale(self):
        self.o["window_end"] = 94
        self.assertTrue(self.result(telemetry_age_minutes=6))

    def test_time_boundary(self):
        self.o["window_end"] = 95
        self.assertFalse(self.result(telemetry_age_minutes=5))

    def test_missing_window(self):
        self.o["windows"].pop("3d")
        self.assertTrue(self.result())

    def test_timeline(self):
        self.o["alert_received"] = 79
        self.assertTrue(self.result())

    def test_recovery(self):
        for k in ["application_probe_passed", "integrity_verified"]:
            self.o[k] = 1
            self.assertTrue(self.result())
            self.o[k] = True

    def test_subject(self):
        for obj in [self.o, self.c]:
            for k in [
                "ticket",
                "run_id",
                "service",
                "source_commit",
                "environment",
                "artifact_digest",
            ]:
                old = obj[k]
                obj[k] = "other"
                self.assertTrue(self.result())
                obj[k] = old

    def test_change(self):
        self.c["database"] = True
        self.assertEqual(self.result(), ["QUARANTINE"])

    def test_missing(self):
        self.assertTrue(validate(E, POLICY, root=self.root))

    def test_schema(self):
        for delta in [
            dict(extra=True),
            dict(schema_version=True),
            dict(missing_evidence=0.0),
        ]:
            self.assertTrue(self.result(**delta))

    def test_policy(self):
        for delta in [
            dict(extra=True),
            dict(schema_version=True),
            dict(max_missing_evidence=False),
        ]:
            self.assertTrue(validate(E, dict(POLICY, **delta)))

    def test_json(self):
        p = self.root / "bad"
        for raw in ['{"a":1,"a":2}', "NaN", "Infinity", "secret-marker"]:
            p.write_text(raw)
            r = subprocess.run(
                [sys.executable, "reliability_gate.py", p, "policy.json"],
                cwd=ROOT.parent,
                capture_output=True,
            )
            self.assertEqual(r.returncode, 2)
            self.assertNotIn(b"secret-marker", r.stdout + r.stderr)
