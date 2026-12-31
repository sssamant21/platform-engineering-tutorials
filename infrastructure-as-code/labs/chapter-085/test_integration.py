import json, unittest, tempfile, shutil, subprocess, sys
from pathlib import Path
from readiness_gate import ROOT, POLICY, read, validate, healthy
from promotion import Promotion, STAGES
import dr_gate, threat_model

SAFE = read((ROOT / "safe.json").read_bytes())
DR = read((ROOT / "dr-safe.json").read_bytes())
THREATS = read((ROOT / "threat-safe.json").read_bytes())


class Integration(unittest.TestCase):
    def bad(self, **d):
        self.assertTrue(validate(dict(SAFE, **d), POLICY))

    def test_schema(self):
        for n in (True, 1.0):
            self.bad(schema_version=n)
            self.assertTrue(validate(SAFE, dict(POLICY, schema_version=n)))

    def test_unknown(self):
        self.bad(override=True)
        self.assertTrue(validate(SAFE, dict(POLICY, max_destroy=False)))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            read(b'{"a":{"k":1,"k":2}}')

    def test_exit(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "bad"
            f.write_text('{"demo":"marker"')
            r = subprocess.run(
                [
                    sys.executable,
                    ROOT.parent / "readiness_gate.py",
                    f,
                    ROOT.parent / "policy.json",
                ],
                capture_output=True,
            )
            self.assertEqual(r.returncode, 2)
            self.assertNotIn(b"marker", r.stdout + r.stderr)

    def test_identity(self):
        for k in (
            "azure_tenant",
            "namespace",
            "oidc_issuer",
            "oidc_audience",
            "ticket",
        ):
            self.bad(**{k: "other"})

    def test_time(self):
        for t in (999, 1900, True):
            self.assertTrue(validate(SAFE, POLICY, now=t))
        self.bad(expires_at=1901)

    def test_expired_approval(self):
        self.assertFalse(validate(SAFE, POLICY, now=1799))
        self.assertEqual(validate(SAFE, POLICY, now=1800), ["approval invalid"])

    def test_approvals(self):
        for role, a in SAFE["approvals"].items():
            left = SAFE["approvals"].copy()
            left.pop(role)
            self.bad(approvals=left)
            for delta in [
                dict(reviewer="author"),
                dict(plan_digest="sha256:" + "0" * 64),
                dict(expires_at=True),
            ]:
                self.bad(approvals={**left, role: dict(a, **delta)})

    def test_digests(self):
        for k in ("plan_digest", "artifact_digest"):
            self.bad(**{k: "sha256:" + "0" * 64})

    def test_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "sandbox"
            shutil.copytree(ROOT, root)
            self.assertFalse(validate(SAFE, POLICY, root=root))
            for name in ("plan", "artifact", "dr-safe", "threat-safe"):
                p = root / (name + ".json")
                raw = p.read_bytes()
                p.unlink()
                self.assertTrue(validate(SAFE, POLICY, root=root))
                p.write_bytes(b"{}")
                self.assertTrue(validate(SAFE, POLICY, root=root))
                p.write_bytes(raw)
            (root / "threat-safe.json").write_text(json.dumps(THREATS[:-1]))
            self.assertEqual(
                validate(SAFE, POLICY, root=root), ["threat review failed"]
            )

    def test_risks(self):
        self.assertTrue(threat_model.assess([]))
        for x in ([], {}, None):
            self.assertTrue(threat_model.assess([dict(THREATS[0], category=x)]))

    def test_threshold(self):
        for l, blocked in [(2, False), (3, True)]:
            self.assertEqual(
                bool(
                    threat_model.assess(
                        [dict(THREATS[0], likelihood=l, impact=4, status="open")]
                    )
                ),
                blocked,
            )

    def test_dr_summary(self):
        self.bad(measured_rpo_minutes=4)
        self.bad(measured_rto_minutes=25)

    def test_timeline(self):
        self.assertTrue(dr_gate.assess(dict(DR, last_verified=61)))
        self.assertTrue(dr_gate.assess(dict(DR, service_return=59)))
        self.assertTrue(dr_gate.assess(dict(DR, outage=True)))

    def test_dr_boundary(self):
        self.assertFalse(
            dr_gate.assess(
                dict(
                    DR,
                    last_verified=45,
                    rpo_minutes=15,
                    service_return=120,
                    rto_minutes=60,
                )
            )
        )
        self.assertEqual(
            dr_gate.assess(
                dict(
                    DR,
                    last_verified=44,
                    rpo_minutes=16,
                    service_return=121,
                    rto_minutes=61,
                )
            ),
            ["RPO exceeded", "RTO exceeded"],
        )

    def test_safety(self):
        for k in dr_gate.FLAGS:
            self.assertTrue(dr_gate.assess(dict(DR, **{k: False})))

    def test_canary(self):
        m = SAFE["canary"]
        self.assertTrue(healthy(dict(m, errors=9, p99_ms=250)))
        for d in [
            dict(samples=999),
            dict(errors=10),
            dict(errors=-1),
            dict(errors=False),
            dict(p99_ms=251),
            dict(budget_available=False),
        ]:
            self.bad(canary=dict(m, **d))

    def test_omitted(self):
        for i, stage in enumerate(STAGES):
            p = Promotion()
            for s in STAGES[:i]:
                p.advance(s, True)
            with self.assertRaises(PermissionError):
                p.advance(stage)
            self.assertEqual(p.completed, STAGES[:i])
            with self.assertRaises(RuntimeError):
                p.advance(stage, True)

    def test_terminal(self):
        p = Promotion()
        for s in STAGES:
            p.advance(s, True)
        with self.assertRaises(ValueError):
            p.advance(None, True)

    def test_audit_failure(self):
        p = Promotion()
        for s in STAGES[:-1]:
            p.advance(s, True)
        with self.assertRaises(PermissionError):
            p.advance("audit", False)
        self.assertEqual(p.completed[-1], "promote")
        self.assertTrue(p.halted)
