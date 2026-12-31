import itertools, json, shutil, sqlite3, subprocess, sys, tempfile, unittest
from pathlib import Path
from capstone_gate import ROOT, read, validate, POLICY, operations, closed
from drift_decision import decide
from reconciliation import Case, STAGES
from restore_lab import drill, reconcile


def get(n):
    return read((ROOT / (n + ".json")).read_bytes())


E = get("safe")
O = get("operations")
C = get("case")


class Integration(unittest.TestCase):
    def changed(self, name, value):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "fixtures"
            shutil.copytree(ROOT, root)
            p = root / (name + ".json")
            if value is None:
                p.unlink()
            else:
                p.write_text(json.dumps(value))
            self.assertTrue(validate(E, POLICY, root=root))

    def test_missing(self):
        for n in ("coverage-safe", "operations", "case", "release", "audit"):
            self.changed(n, None)

    def test_release(self):
        self.changed("release", {})

    def test_subject(self):
        self.changed("operations", dict(O, run_id="old"))

    def test_record_hash(self):
        self.changed("operations", dict(O, lease_start=11, lease_end=56))

    def test_truncation(self):
        self.changed("audit", get("audit")[:-1])

    def test_coverage(self):
        r = get("coverage-safe")
        r["results"]["T-001"]["passed"] = False
        self.changed("coverage-safe", r)

    def test_layers(self):
        r = get("coverage-safe")
        r["layers"][0] = r["layers"][1]
        self.changed("coverage-safe", r)

    def test_counts(self):
        for k in [
            "negative_tests",
            "native_assertions",
            "rpo_minutes",
            "rto_minutes",
            "cost_usd",
            "lease_minutes",
        ]:
            self.assertTrue(validate(dict(E, **{k: E[k] - 1}), POLICY))

    def test_policy(self):
        for p in [
            dict(POLICY, extra=True),
            dict(POLICY, schema_version=True),
            dict(POLICY, max_cost_usd=100),
        ]:
            self.assertTrue(validate(E, p))

    def test_json(self):
        for raw in [b'{"a":2,"a":1}', b"NaN", b"Infinity", b"1.0"]:
            with self.assertRaises(ValueError):
                read(raw)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad"
            p.write_text("secret-marker")
            r = subprocess.run(
                [sys.executable, "capstone_gate.py", p, "policy.json"],
                capture_output=True,
                cwd=ROOT.parent,
            )
            self.assertEqual(r.returncode, 2)
            self.assertNotIn(b"secret-marker", r.stdout + r.stderr)

    def test_recovery_limit(self):
        o = dict(O, last_recovered=45, service_return=120)
        e = dict(E, rpo_minutes=15, rto_minutes=60)
        self.assertTrue(operations(o, e, 100))
        self.assertFalse(
            operations(dict(o, last_recovered=44), dict(e, rpo_minutes=16), 100)
        )
        self.assertFalse(
            operations(dict(o, service_return=121), dict(e, rto_minutes=61), 100)
        )

    def test_age(self):
        for age in [-1, 0, 24, 25]:
            self.assertEqual(
                operations(O, dict(E, evidence_age_hours=age), 99 + age), 0 <= age <= 24
            )

    def test_budget(self):
        for cost in [25, 26]:
            self.assertEqual(
                operations(dict(O, cost_usd=cost), dict(E, cost_usd=cost), 100),
                cost <= 25,
            )

    def test_cleanup(self):
        for k in [
            "credentials_revoked",
            "inventory_complete",
            "consistent",
            "decryption_verified",
            "probes_passed",
        ]:
            self.assertFalse(operations(dict(O, **{k: 1}), E, 100))
        self.assertFalse(operations(dict(O, remaining_ids=["vpc"]), E, 100))

    def test_review(self):
        for c in [
            dict(C, owner="security"),
            dict(C, stages=list(reversed(STAGES))),
            dict(C, slo_healthy=1),
            dict(C, post_change_matches=False),
        ]:
            self.assertFalse(closed(c))

    def test_matrix(self):
        for env, risk, delete, db in itertools.product(
            ["dev", "staging", "production"],
            ["low", "medium", "high", "critical"],
            [True, False],
            [True, False],
        ):
            expected = "quarantine"
            if (
                not delete
                and risk in ["low", "medium"]
                and not (db and env == "production")
            ):
                expected = (
                    "notify" if risk == "low" and env != "production" else "review"
                )
            self.assertEqual(
                decide(
                    dict(environment=env, impact=risk, destructive=delete, database=db)
                ),
                expected,
            )

    def test_unknown(self):
        for f in [
            dict(C["finding"], extra=True),
            dict(C["finding"], environment="prd"),
            dict(C["finding"], database=0),
        ]:
            self.assertEqual(decide(f), "quarantine")

    def test_missing_decision(self):
        for i, stage in enumerate(STAGES):
            c = Case()
            for s in STAGES[:i]:
                c.advance(s, True, True, True)
            with self.assertRaises(PermissionError):
                c.advance(stage)
            with self.assertRaises(RuntimeError):
                c.advance(stage, True, True, True)

    def test_restore(self):
        self.assertEqual(drill(), ([(1, 100), (2, 250)], [3]))

    def test_wrong_balance(self):
        db = sqlite3.connect(":memory:")
        try:
            db.execute("CREATE TABLE ledger AS SELECT 1 AS id,101 AS amount")
            with self.assertRaises(ValueError):
                reconcile(db, [(1, 100)])
        finally:
            db.close()
