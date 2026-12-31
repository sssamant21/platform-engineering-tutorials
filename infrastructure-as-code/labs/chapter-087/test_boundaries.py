import unittest, shutil, subprocess, sys, json, tempfile
from pathlib import Path
from dataclasses import replace
from integration_gate import ROOT, POLICY, validate, read
from lifecycle import Lease, STAGES, CleanupReview
import budget_gate, evidence_gate


def sample(name):
    return read((ROOT / "fixtures" / name).read_bytes())


SAFE = sample("safe.json")
B = sample("budget-safe.json")
R = sample("evidence-safe.json")
C = CleanupReview("iac087-run-0001", "sre-lab", "offline-test-account", True, (), True)


class BoundaryTests(unittest.TestCase):
    def test_schema(self):
        for n in (True, 1.0):
            self.assertTrue(validate(dict(SAFE, schema_version=n), POLICY))
            self.assertTrue(validate(SAFE, dict(POLICY, schema_version=n)))

    def test_unknown(self):
        self.assertTrue(validate(dict(SAFE, override=True), POLICY))
        self.assertTrue(validate(SAFE, dict(POLICY, max_destroy=0)))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            read(b'{"a":{"k":1,"k":2}}')

    def test_exit(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "bad"
            f.write_text('{"demo":"marker"')
            r = subprocess.run(
                [sys.executable, ROOT / "integration_gate.py", f, ROOT / "policy.json"],
                capture_output=True,
            )
            self.assertEqual(r.returncode, 2)
            self.assertNotIn(b"marker", r.stdout + r.stderr)

    def test_ticket(self):
        self.assertTrue(validate(dict(SAFE, ticket="CHG-087-OTHER"), POLICY))

    def test_digest(self):
        self.assertTrue(
            validate(dict(SAFE, artifact_digest="sha256:" + "0" * 64), POLICY)
        )

    def test_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            shutil.copytree(ROOT / "fixtures", root / "fixtures")
            shutil.copytree(ROOT / "native/module", root / "native/module")
            self.assertFalse(validate(SAFE, POLICY, root=root))
            for k in (
                "fixtures/budget-safe.json",
                "fixtures/evidence-safe.json",
                "native/module/main.tf",
            ):
                f = root / k
                raw = f.read_bytes()
                f.unlink()
                self.assertTrue(validate(SAFE, POLICY, root=root))
                f.write_bytes(b"{}")
                self.assertTrue(validate(SAFE, POLICY, root=root))
                f.write_bytes(raw)

    def test_summary(self):
        for k in ("native_assertions", "negative_tests", "lease_minutes", "cost_usd"):
            self.assertTrue(validate(dict(SAFE, **{k: SAFE[k] + 1}), POLICY))

    def test_window(self):
        for t in range(90, 150):
            self.assertEqual(not validate(SAFE, POLICY, now=t), 100 <= t < 145)

    def test_bad_clock(self):
        for t in (True, None, 120.5):
            self.assertTrue(budget_gate.assess(B, t))

    def test_ttl(self):
        for n in (0, -1, 121, True):
            self.assertTrue(
                budget_gate.assess(
                    dict(B, lease_minutes=n, expires_minute=100 + n), 100
                )
            )
        self.assertFalse(
            budget_gate.assess(dict(B, lease_minutes=120, expires_minute=220))
        )

    def test_cost_boundary(self):
        self.assertFalse(budget_gate.assess(dict(B, cost_usd=25)))
        self.assertTrue(budget_gate.assess(dict(B, cost_usd=25.01)))

    def test_inventory(self):
        self.assertTrue(budget_gate.assess(dict(B, remaining_ids=["disk"])))
        self.assertTrue(budget_gate.assess(dict(B, inventory_complete=False)))

    def test_layers(self):
        for x in ({}, [], 1):
            self.assertTrue(evidence_gate.assess(dict(R, layers=[x] + R["layers"][1:])))

    def test_missing(self):
        self.assertTrue(evidence_gate.assess(dict(R, results={})))

    def test_failed_layers(self):
        for k, row in R["results"].items():
            for v in (False, 1, None):
                r = R["results"].copy()
                r[k] = dict(row, passed=v)
                self.assertTrue(evidence_gate.assess(dict(R, results=r)))

    def test_reused(self):
        r = R["results"].copy()
        r["molecule"] = r["terraform"]
        self.assertTrue(evidence_gate.assess(dict(R, results=r)))

    def test_missing_decision(self):
        for i, s in enumerate(STAGES):
            lease = Lease()
            for step in STAGES[:i]:
                lease.advance(step, True, 0)
            with self.assertRaises(PermissionError):
                lease.advance(s, owned_resources=0)
            self.assertTrue(lease.quarantined)

    def test_terminal(self):
        lease = Lease()
        for s in STAGES:
            lease.advance(s, True, 0)
        with self.assertRaises(ValueError):
            lease.advance(None, True)

    def test_independent_cleanup(self):
        lease = Lease()
        for s in STAGES[:3]:
            lease.advance(s, True)
        with self.assertRaises(PermissionError):
            lease.advance("tested", False)
        self.assertTrue(C.cleared())
        self.assertTrue(lease.quarantined)
        with self.assertRaises(RuntimeError):
            lease.advance("cleanup_pending", True)

    def test_cleanup_scope(self):
        for k, v in dict(
            run_id="other",
            owner="other",
            account="prod",
            remaining_ids=("disk",),
            inventory_complete=False,
            credentials_revoked=False,
        ).items():
            self.assertFalse(replace(C, **{k: v}).cleared())


class PrecisionOverLimit(unittest.TestCase):
    def test_over_limit_json(self):
        raw = b'{"rpo_minutes":15.0000000000000001}'
        try:
            observation = read(raw)
        except ValueError:
            return
        self.assertTrue(validate(dict(SAFE, **observation), POLICY))


class PrecisionNegative(unittest.TestCase):
    def test_negative_json(self):
        raw = b'{"rpo_minutes":-1e-400}'
        try:
            observation = read(raw)
        except ValueError:
            return
        self.assertTrue(validate(dict(SAFE, **observation), POLICY))


class PrecisionRecoveryTime(unittest.TestCase):
    def test_recovery_time_json(self):
        raw = b'{"rto_minutes":60.000000000000001}'
        try:
            observation = read(raw)
        except ValueError:
            return
        self.assertTrue(validate(dict(SAFE, **observation), POLICY))
