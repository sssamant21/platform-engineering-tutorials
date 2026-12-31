import json, unittest, tempfile, subprocess, sys, shutil
from pathlib import Path
from compliance_gate import ROOT, POLICY, read, validate, HEAD
import evidence_chain as chain, exception_gate, mapping_gate


def sample(name):
    return read((ROOT / name).read_bytes())


SAFE = sample("safe.json")
X = sample("exception-safe.json")
C = sample("chain.json")


class Integration(unittest.TestCase):
    def test_schema(self):
        for n in (True, 1.0):
            self.assertTrue(validate(dict(SAFE, schema_version=n), POLICY))
            self.assertTrue(validate(SAFE, dict(POLICY, schema_version=n)))

    def test_unknown(self):
        self.assertTrue(validate(dict(SAFE, override=True), POLICY))
        self.assertTrue(validate(SAFE, dict(POLICY, max_critical_findings=False)))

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
                    ROOT.parent / "compliance_gate.py",
                    f,
                    ROOT.parent / "policy.json",
                ],
                capture_output=True,
            )
            self.assertEqual(r.returncode, 2)
            self.assertNotIn(b"marker", r.stdout + r.stderr)

    def test_ticket(self):
        self.assertTrue(validate(dict(SAFE, ticket="CHG-088-OTHER"), POLICY))

    def test_digest(self):
        self.assertTrue(
            validate(dict(SAFE, artifact_digest="sha256:" + "0" * 64), POLICY)
        )

    def test_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "copy"
            shutil.copytree(ROOT, root)
            self.assertFalse(validate(SAFE, POLICY, root=root))
            for name in (
                "release.json",
                "chain.json",
                "catalog-safe.json",
                "exception-safe.json",
            ):
                f = root / name
                raw = f.read_bytes()
                f.unlink()
                self.assertTrue(validate(SAFE, POLICY, root=root))
                f.write_bytes(b"{}")
                self.assertTrue(validate(SAFE, POLICY, root=root))
                f.write_bytes(raw)
            x = dict(X, reason="another reason")
            (root / "exception-safe.json").write_text(json.dumps(x))
            self.assertIn("exception mismatch", validate(SAFE, POLICY, root=root))

    def test_summary(self):
        for k in (
            "evidence_age_hours",
            "exception_age_days",
            "rpo_minutes",
            "rto_minutes",
        ):
            self.assertTrue(validate(dict(SAFE, **{k: SAFE[k] + 1}), POLICY))

    def test_clock(self):
        for t in (None, True, -1, 2398):
            self.assertTrue(validate(SAFE, POLICY, now=t))

    def test_age_boundary(self):
        self.assertFalse(validate(dict(SAFE, evidence_age_hours=24), POLICY, now=2423))
        self.assertTrue(
            validate(
                dict(SAFE, evidence_age_hours=25, exception_age_days=6),
                POLICY,
                now=2424,
            )
        )

    def test_exception_window(self):
        for t in range(90, 115):
            self.assertEqual(not exception_gate.assess(X, t), 95 <= t < 110)

    def test_lifetime(self):
        self.assertFalse(exception_gate.assess(dict(X, expiry_day=125)))
        self.assertTrue(exception_gate.assess(dict(X, expiry_day=126)))

    def test_scope(self):
        for k, v in dict(
            resource="test/*",
            owner=" Security ",
            approver="sre",
            ticket="other",
            control_id="IAC-001",
        ).items():
            self.assertTrue(exception_gate.assess(dict(X, **{k: v})))

    def test_unsupported_mapping(self):
        rows = sample("catalog-safe.json")
        for k in rows[0]:
            self.assertTrue(
                mapping_gate.assess([dict(rows[0], **{k: "unsupported"})] + rows[1:])
            )

    def test_truncation(self):
        for n in range(8):
            self.assertTrue(chain.assess(C[:n], expected_count=8, expected_head=HEAD))

    def test_order(self):
        self.assertTrue(chain.assess(C[::-1], expected_count=8, expected_head=HEAD))

    def test_rebuilt(self):
        previous = "GENESIS"
        changed = []
        for i, item in enumerate(C):
            p = dict(item["payload"])
            if i == 0:
                p["status"] = "FAIL"
            changed.append(chain.link(p, previous))
            previous = changed[-1]["digest"]
        self.assertEqual(
            chain.assess(changed, expected_count=8, expected_head=HEAD),
            ["checkpoint mismatch"],
        )

    def test_link_binding(self):
        self.assertNotEqual(
            chain.link({}, "a")["digest"], chain.link({}, "b")["digest"]
        )

    def test_nonfinite(self):
        with self.assertRaises(ValueError):
            chain.digest({"value": float("nan")})
