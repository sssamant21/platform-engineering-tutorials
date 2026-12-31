import hashlib, json, sys, subprocess, tempfile, unittest
from pathlib import Path
from security_gate import validate, read, ARTIFACT
from test_security_gate import SAFE, POLICY, ROOT
from test_threat_model import SAFE as REGISTER
from threat_model import assess
from rotation import Rotation, STAGES


class BoundaryTests(unittest.TestCase):
    def test_schema_types(self):
        for v in (True, 1.0):
            self.assertTrue(validate(dict(SAFE, schema_version=v), POLICY))
            self.assertTrue(validate(SAFE, dict(POLICY, schema_version=v)))

    def test_extra_keys(self):
        self.assertTrue(validate(dict(SAFE, password="sample"), POLICY))
        self.assertTrue(validate(SAFE, dict(POLICY, override=True)))

    def test_boolean_control(self):
        self.assertTrue(
            validate(
                dict(SAFE, controls=dict(SAFE["controls"], signed_source=1)), POLICY
            )
        )

    def test_session_boundaries(self):
        for t in (1000, 1899):
            self.assertEqual(validate(SAFE, POLICY, now=t), [])
        for t in (999, 1900, True, None):
            self.assertTrue(validate(SAFE, POLICY, now=t))

    def test_session_lifetime(self):
        for v in (1901, 1000, False, "1900", 1900.0):
            self.assertTrue(validate(dict(SAFE, expires_at=v), POLICY))

    def test_wrong_digest(self):
        self.assertTrue(
            validate(dict(SAFE, artifact_digest="sha256:" + "0" * 64), POLICY)
        )

    def test_release_identity(self):
        for d in [dict(source_commit="a" * 40), dict(change_ticket="CHG-081-ALT")]:
            self.assertTrue(validate(dict(SAFE, **d), POLICY))

    def test_modified_release(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "release.json"
            self.assertTrue(validate(SAFE, POLICY, artifact=f))
            raw = ARTIFACT.read_bytes().replace(b"preview", b"apply")
            f.write_bytes(raw)
            self.assertTrue(
                validate(
                    dict(
                        SAFE,
                        artifact_digest="sha256:" + hashlib.sha256(raw).hexdigest(),
                    ),
                    POLICY,
                    artifact=f,
                )
            )

    def test_json(self):
        for b in (b'{"a":{"x":1,"x":2}}', b"NaN", b"Infinity", b"1.0"):
            with self.assertRaises(ValueError):
                read(b)

    def test_exit_and_redaction(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "sample"
            for raw, rc in [
                ('{"private":"dummy-marker"}', 1),
                ('{"private":"dummy-marker"', 2),
            ]:
                f.write_text(raw)
                r = subprocess.run(
                    [
                        sys.executable,
                        ROOT / "security_gate.py",
                        f,
                        ROOT / "policy.json",
                    ],
                    capture_output=True,
                )
                self.assertEqual(r.returncode, rc)
                self.assertNotIn(b"dummy-marker", r.stdout + r.stderr)

    def test_register_empty(self):
        self.assertTrue(assess([]))

    def test_status(self):
        self.assertTrue(assess([dict(REGISTER[1], status="unknown")]))

    def test_threshold(self):
        for impact, blocked in [(4, False), (5, True)]:
            self.assertEqual(
                bool(
                    assess(
                        [dict(REGISTER[1], likelihood=3, impact=impact, status="open")]
                    )
                ),
                blocked,
            )

    def test_missing_health(self):
        for i, stage in enumerate(STAGES):
            r = Rotation()
            for s in STAGES[:i]:
                r.advance(s, True)
            with self.assertRaises(PermissionError):
                r.advance(stage)
            self.assertEqual(r.completed, STAGES[:i])
            with self.assertRaises(RuntimeError):
                r.advance(stage, True)

    def test_truthy_health(self):
        with self.assertRaises(PermissionError):
            Rotation().advance("prepare", 1)

    def test_terminal(self):
        r = Rotation()
        for s in STAGES:
            r.advance(s, True)
        with self.assertRaises(ValueError):
            r.advance(None, True)
