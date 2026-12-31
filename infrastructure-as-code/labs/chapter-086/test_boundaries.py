import json, unittest, tempfile, subprocess, sys
from pathlib import Path
from test_gate import ROOT, POLICY, read, validate
from pipeline import Pipeline, STAGES
from coverage_gate import assess, REQUIRED

SAFE = read((ROOT / "fixtures/safe.json").read_bytes())
M = read((ROOT / "fixtures/matrix-safe.json").read_bytes())


class Boundaries(unittest.TestCase):
    def test_schema(self):
        for n in (True, 1.0):
            self.assertTrue(validate(dict(SAFE, schema_version=n), POLICY))
            self.assertTrue(validate(SAFE, dict(POLICY, schema_version=n)))

    def test_unknown(self):
        self.assertTrue(validate(dict(SAFE, override=True), POLICY))
        self.assertTrue(validate(SAFE, dict(POLICY, max_destroy=False)))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            read(b'{"a":{"k":1,"k":2}}')

    def test_exit(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "bad"
            f.write_text('{"demo":"marker"')
            r = subprocess.run(
                [sys.executable, ROOT / "test_gate.py", f, ROOT / "policy.json"],
                capture_output=True,
            )
            self.assertEqual(r.returncode, 2)
            self.assertNotIn(b"marker", r.stdout + r.stderr)

    def test_ticket(self):
        self.assertTrue(validate(dict(SAFE, ticket="CHG-086-OTHER"), POLICY))

    def test_digest(self):
        self.assertTrue(
            validate(dict(SAFE, artifact_digest="sha256:" + "0" * 64), POLICY)
        )

    def test_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertTrue(validate(SAFE, POLICY, root=root))
            (root / "native").mkdir()
            (root / "fixtures").mkdir()
            f = root / "native/main.tf"
            f.write_bytes((ROOT / "native/main.tf").read_bytes())
            self.assertTrue(validate(SAFE, POLICY, root=root))
            p = root / "fixtures/matrix-safe.json"
            p.write_text(json.dumps(M))
            self.assertFalse(validate(SAFE, POLICY, root=root))
            f.write_bytes(f.read_bytes() + b" ")
            self.assertIn("module digest mismatch", validate(SAFE, POLICY, root=root))

    def test_summary(self):
        for k in ("unit_tests", "negative_tests"):
            self.assertIn(
                "matrix summary mismatch",
                validate(dict(SAFE, **{k: SAFE[k] + 1}), POLICY),
            )

    def test_types(self):
        for x in ({}, [], 1):
            self.assertTrue(assess(dict(M, layers=[x] + M["layers"][1:])))

    def test_counts(self):
        for n in range(0, 53):
            with self.subTest(n=n):
                self.assertEqual(not assess(dict(M, negative_cases=n)), 10 <= n <= 50)

    def test_failed_layers(self):
        for layer in REQUIRED:
            for v in (False, 1, None):
                r = M["results"].copy()
                r[layer] = dict(r[layer], passed=v)
                self.assertTrue(assess(dict(M, results=r)))

    def test_missing(self):
        self.assertTrue(assess(dict(M, results={})))

    def test_clock(self):
        for t in (98, True, None):
            self.assertTrue(assess(M, t))

    def test_max_age(self):
        for hour in range(0, 102):
            r = M["results"].copy()
            r["restore"] = dict(r["restore"], completed_hour=hour)
            m = dict(M, results=r, max_age_hours=max(1, 100 - hour))
            with self.subTest(hour=hour):
                self.assertEqual(not assess(m), 76 <= hour <= 100)

    def test_hidden_staleness(self):
        r = M["results"].copy()
        r["unit"] = dict(r["unit"], completed_hour=70)
        self.assertTrue(assess(dict(M, results=r)))

    def test_omitted(self):
        for i, stage in enumerate(STAGES):
            p = Pipeline()
            for s in STAGES[:i]:
                p.advance(s, True)
            with self.assertRaises(PermissionError):
                p.advance(stage)
            self.assertEqual(p.completed, STAGES[:i])
            with self.assertRaises(RuntimeError):
                p.advance(stage, True)

    def test_terminal(self):
        p = Pipeline()
        for s in STAGES:
            p.advance(s, True)
        with self.assertRaises(ValueError):
            p.advance(None, True)

    def test_nonbool(self):
        with self.assertRaises(PermissionError):
            Pipeline().advance("source", 1)


class PrecisionOverLimit(unittest.TestCase):
    def test_over_limit_json(self):
        raw = b'{"measured_rpo_minutes":15.0000000000000001}'
        try:
            observation = read(raw)
        except ValueError:
            return
        self.assertTrue(validate(dict(SAFE, **observation), POLICY))


class PrecisionNegative(unittest.TestCase):
    def test_negative_json(self):
        raw = b'{"measured_rpo_minutes":-1e-400}'
        try:
            observation = read(raw)
        except ValueError:
            return
        self.assertTrue(validate(dict(SAFE, **observation), POLICY))


class PrecisionRecoveryTime(unittest.TestCase):
    def test_recovery_time_json(self):
        raw = b'{"measured_rto_minutes":60.000000000000001}'
        try:
            observation = read(raw)
        except ValueError:
            return
        self.assertTrue(validate(dict(SAFE, **observation), POLICY))
