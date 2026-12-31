import itertools, json, subprocess, sys, tempfile, unittest
from pathlib import Path
from drift_gate import ROOT, read, validate, POLICY
from snapshot_diff import assess
from remediation_gate import decide
from test_remediation_gate import BASE

E = read(ROOT / "safe.json")


class Integration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.scan = read(ROOT / "scan.json")
        self.change = read(ROOT / "change-safe.json")

    def result(self, **changes):
        for k, v in [("scan", self.scan), ("change-safe", self.change)]:
            (self.root / (k + ".json")).write_text(json.dumps(v))
        return validate(dict(E, **changes), POLICY, root=self.root)

    def test_coverage(self):
        self.assertFalse(self.result())
        for n in [98, 99, 101, True]:
            errors = self.result(inventory_coverage_percent=n)
            self.assertTrue(errors)
            self.assertEqual(
                "inventory_coverage_percent outside policy" in errors, n != 99
            )

    def test_page_missing(self):
        self.scan["pages"].pop()
        self.assertTrue(self.result())

    def test_order(self):
        self.scan["pages"].reverse()
        self.assertTrue(self.result())

    def test_more(self):
        self.scan["pages"][1]["more"] = True
        self.assertTrue(self.result())

    def test_duplicate(self):
        self.scan["pages"][1]["resources"]["app"] = {"replicas": 2}
        self.assertTrue(self.result())

    def test_unmanaged(self):
        self.scan["pages"][1]["resources"]["bucket"] = {}
        self.assertTrue(self.result())

    def test_partial(self):
        self.scan["pages"][1]["resources"] = {"unknown": {}}
        self.assertTrue(self.result())

    def test_db_resize(self):
        self.scan["pages"][1]["resources"]["db"]["class"] = "large"
        self.assertTrue(self.result())

    def test_rewritten_baseline(self):
        for x in [
            self.scan["desired"],
            self.scan["managed"],
            self.scan["pages"][1]["resources"],
        ]:
            x["db"]["class"] = "large"
        self.assertTrue(self.result())

    def test_managed(self):
        self.scan["managed"].pop("db")
        self.assertTrue(self.result())

    def test_clock(self):
        for k in ["snapshot_age_minutes", "detection_latency_minutes"]:
            self.assertTrue(self.result(**{k: 0}))
        self.scan["observed"] = 101
        self.assertTrue(self.result())

    def test_approval(self):
        for k, v in [
            ("reviewer", "sre-lab"),
            ("expires", 100),
            ("event_minute", 93),
            ("time_skew_minutes", 2),
            ("policy_version", "v2"),
        ]:
            with self.subTest(key=k):
                old = self.change[k]
                self.change[k] = v
                self.assertTrue(self.result())
                self.change[k] = old

    def test_binding(self):
        for obj, k in itertools.product(
            [self.scan, self.change],
            ["environment", "source_commit", "ticket", "scan_id", "artifact_digest"],
        ):
            v = obj[k]
            obj[k] = "other"
            self.assertTrue(self.result())
            obj[k] = v

    def test_missing(self):
        self.assertTrue(validate(E, POLICY, root=self.root))

    def test_policy(self):
        for delta in [
            dict(extra=True),
            dict(schema_version=True),
            dict(max_missing_evidence=False),
        ]:
            self.assertTrue(validate(E, dict(POLICY, **delta)))

    def test_schema(self):
        for delta in [
            dict(extra=True),
            dict(schema_version=True),
            dict(missing_evidence=0.0),
        ]:
            self.assertTrue(self.result(**delta))

    def test_nested_types(self):
        for v in [True, 1.0]:
            a = {"x": [{"id": 1}]}
            self.assertTrue(assess(a, a, {"x": [{"id": v}]})[1])

    def test_invalid_nested(self):
        for v in [float("nan"), float("inf"), object(), {1: "bad"}]:
            self.assertTrue(assess({"x": [v]}, {}, {})[0])

    def test_redaction(self):
        f = assess({"a": "private-marker"}, {"a": None}, {})[1]
        self.assertNotIn("private-marker", str(f))
        self.assertEqual(f[0]["present"], (True, True, False))

    def test_json(self):
        p = self.root / "bad"
        for raw in ['{"a":1,"a":2}', "NaN", "Infinity", "secret-marker"]:
            p.write_text(raw)
            r = subprocess.run(
                [sys.executable, "drift_gate.py", p, "policy.json"],
                cwd=ROOT.parent,
                capture_output=True,
            )
            self.assertEqual(r.returncode, 2)
            self.assertNotIn(b"secret-marker", r.stdout + r.stderr)

    def test_extra(self):
        self.assertEqual(decide(dict(BASE, unreviewed=True)), "quarantine")

    def test_matrix(self):
        kinds = "configuration identity policy state gitops database security cost evidence unknown".split()
        for env, k, sev, flags in itertools.product(
            ["dev", "staging", "production"],
            kinds,
            ["low", "medium", "high", "critical"],
            itertools.product([True, False], repeat=6),
        ):
            delete, db, fresh, complete, approved, allowed = flags
            f = dict(
                environment=env,
                kind=k,
                severity=sev,
                destructive=delete,
                database=db,
                fresh=fresh,
                inventory_complete=complete,
                approved=approved,
                allowlisted=allowed,
            )
            outcome = "quarantine"
            if (
                k in ("configuration", "cost", "gitops")
                and sev in ("low", "medium")
                and fresh
                and complete
                and not (delete or db)
            ):
                outcome = (
                    "proposal_only"
                    if approved and allowed and env != "production" and sev == "low"
                    else "review"
                )
            self.assertEqual(decide(f), outcome, f)
