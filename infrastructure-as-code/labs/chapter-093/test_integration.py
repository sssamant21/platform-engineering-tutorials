import itertools, json, subprocess, sys, tempfile, unittest
from pathlib import Path
from incident_gate import ROOT, POLICY, read, validate
from correlate import rank
from reliability import assess

E = read(ROOT / "safe.json")
D = read(ROOT / "correlation.json")
I = D["incident"]
A = D["changes"][0]


class Ranking(unittest.TestCase):
    def test_fixture(self):
        errors, out = rank(**D)
        self.assertFalse(errors)
        self.assertEqual(
            [(x["change_id"], x["score"]) for x in out],
            [("CHG-093-A", 9), ("CHG-093-C", 5)],
        )

    def test_missing_dependency(self):
        i = I.copy()
        a = A.copy()
        i.pop("dependency")
        a.pop("dependency")
        self.assertEqual(rank(i, [a])[1][0]["score"], 7)

    def test_duplicate(self):
        self.assertTrue(rank(I, [A, A])[0])

    def test_blank(self):
        for field in ("change_id", "service", "environment", "dependency"):
            self.assertTrue(rank(I, [dict(A, **{field: " "})])[0])

    def test_permutation(self):
        for order in itertools.permutations(D["changes"]):
            self.assertEqual(rank(I, list(order)), rank(**D))

    def test_matrix(self):
        for same, svc, dep, complete, t in itertools.product(
            [False, True],
            [False, True],
            [False, True],
            [False, True],
            ["18:59:59", "19:00:00", "19:59:59", "20:00:00", "20:00:01"],
        ):
            row = dict(
                A,
                service="payments" if svc else "other",
                environment="staging" if same else "prod",
                dependency="postgresql" if dep else "redis",
                timestamp="2026-10-19T" + t + "Z",
                evidence_complete=complete,
            )
            errors, out = rank(I, [row])
            self.assertFalse(errors)
            self.assertEqual(
                bool(out), same and (svc or dep) and "19:00:00" <= t <= "20:00:00"
            )
            if out:
                self.assertFalse(out[0]["causal_proof"])

    def test_budget(self):
        self.assertEqual(
            assess([dict(change_id="x", failed=False)], 1000, 1)[1][
                "error_budget_remaining"
            ],
            0,
        )

    def test_large(self):
        self.assertTrue(assess([dict(change_id="x", failed=False)], 2**63, 0)[0])


class Gate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.records = {
            n: read(ROOT / (n + ".json"))
            for n in ["timeline", "correlation", "recovery", "period"]
        }
        self.rows = self.records["timeline"]

    def result(self, **changes):
        for k, v in self.records.items():
            (self.root / (k + ".json")).write_text(json.dumps(v))
        return validate(dict(E, **changes), POLICY, root=self.root)

    def test_summary(self):
        for k in [
            "rto_minutes",
            "rpo_minutes",
            "change_failure_rate_percent",
            "clock_skew_seconds",
            "event_age_minutes",
        ]:
            self.assertTrue(self.result(**{k: 0}))

    def test_period_missing(self):
        self.records["period"]["changes"].pop()
        self.assertTrue(self.result())

    def test_count(self):
        for n in [5, 6]:
            for j, row in enumerate(self.records["period"]["changes"]):
                row["failed"] = j < n
            self.assertEqual(
                bool(self.result(change_failure_rate_percent=n * 2)), n > 5
            )

    def test_budget(self):
        for n in [10, 11]:
            self.records["period"]["failed_requests"] = n
            self.assertEqual(bool(self.result()), n > 10)

    def test_period_scope(self):
        self.records["period"]["environment"] = "prod"
        self.assertTrue(self.result())

    def test_link(self):
        r = self.records["recovery"]
        for k in [
            "ticket",
            "incident_id",
            "change_id",
            "run_id",
            "source_commit",
            "environment",
            "artifact_digest",
        ]:
            v = r[k]
            r[k] = "other"
            self.assertTrue(self.result())
            r[k] = v

    def test_probes(self):
        for k in [
            "application_probe_passed",
            "balances_reconciled",
            "stable_window_passed",
            "alternative_reviewed",
        ]:
            self.records["recovery"][k] = 1
            self.assertTrue(self.result())
            self.records["recovery"][k] = True

    def test_future_restore(self):
        self.records["recovery"]["recovered_through"] = "2026-10-19T20:01:00Z"
        self.assertTrue(self.result())

    def test_short_stability(self):
        self.rows[-1].update(
            timestamp="2026-10-19T20:39:00Z", observed_at="2026-10-19T20:39:15Z"
        )
        self.assertTrue(self.result(event_age_minutes=3))

    def test_lag(self):
        self.rows[0]["observed_at"] = "2026-10-19T19:57:01Z"
        self.assertTrue(self.result())

    def test_mixed_case(self):
        self.rows[2]["incident_id"] = "INC-OTHER"
        self.assertTrue(self.result())

    def test_incomplete(self):
        self.rows.pop()
        self.assertTrue(self.result())

    def test_stage(self):
        self.rows[2]["stage"] = "mitigated"
        self.assertTrue(self.result())

    def test_clock_overlap(self):
        self.rows[0].update(
            timestamp="2026-10-19T19:59:55Z", observed_at="2026-10-19T20:00:01Z"
        )
        self.records["correlation"]["changes"][0]["timestamp"] = self.rows[0][
            "timestamp"
        ]
        self.assertIn("uncertain ordering", self.result())

    def test_alternative(self):
        self.records["correlation"]["changes"].pop()
        self.assertTrue(self.result())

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

    def test_json(self):
        p = self.root / "bad"
        for raw in ['{"a":1,"a":2}', "NaN", "Infinity", "secret-marker"]:
            p.write_text(raw)
            r = subprocess.run(
                [sys.executable, "incident_gate.py", p, "policy.json"],
                cwd=ROOT.parent,
                capture_output=True,
            )
            self.assertEqual(r.returncode, 2)
            self.assertNotIn(b"secret-marker", r.stdout + r.stderr)
