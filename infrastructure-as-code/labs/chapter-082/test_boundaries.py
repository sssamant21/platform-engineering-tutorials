import unittest, hashlib, json, tempfile, subprocess, sys
from pathlib import Path
from compare_engines import cases
from staging import allowed, ARTIFACT
from test_policy_gate import SAFE, POLICY, ROOT
from policy_gate import read, validate
from test_exceptions import NOW, SAFE as ENTRY
from exceptions import assess
from promotion import Promotion, STAGES


class Boundaries(unittest.TestCase):
    def test_decision_table(self):
        for name, x, want in cases():
            with self.subTest(name=name):
                self.assertIs(allowed(x), want)

    def test_invalid_numbers(self):
        for raw in (b"NaN", b"Infinity", b"1.0"):
            with self.assertRaises(ValueError):
                read(raw)

    def test_duplicate_input(self):
        with self.assertRaises(ValueError):
            read(b'{"a":{"v":0,"v":1}}')

    def test_version(self):
        for n in (True, 1.0):
            self.assertTrue(validate(dict(SAFE, schema_version=n), POLICY))
            self.assertTrue(validate(SAFE, dict(POLICY, schema_version=n)))

    def test_limits(self):
        for k in ("max_destroy", "max_replace"):
            self.assertTrue(validate(SAFE, dict(POLICY, **{k: False})))

    def test_unknown(self):
        self.assertTrue(validate(SAFE, dict(POLICY, bypass=True)))
        self.assertTrue(validate(dict(SAFE, bypass=True), POLICY))

    def test_wrong_ticket(self):
        self.assertTrue(validate(dict(SAFE, ticket="CHG-082-OTHER"), POLICY))

    def test_changed_digest(self):
        self.assertTrue(
            validate(dict(SAFE, artifact_digest="sha256:" + "0" * 64), POLICY)
        )

    def test_destructive_artifact(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "sample"
            self.assertTrue(validate(SAFE, POLICY, artifact=p))
            raw = json.dumps(
                dict(read(ARTIFACT.read_bytes()), actions=[["create", "delete"]])
            ).encode()
            p.write_bytes(raw)
            e = dict(SAFE, artifact_digest="sha256:" + hashlib.sha256(raw).hexdigest())
            self.assertEqual(
                validate(e, POLICY, artifact=p), ["staging preview rejected"]
            )

    def test_parse_error(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "sample"
            p.write_text('{"private":"sample-marker"')
            r = subprocess.run(
                [sys.executable, ROOT / "policy_gate.py", p, ROOT / "policy.json"],
                capture_output=True,
            )
            self.assertEqual(r.returncode, 2)
            self.assertNotIn(b"sample-marker", r.stdout + r.stderr)

    def test_scope_binding(self):
        for k in ("environment", "scope", "resource", "control_id", "ticket"):
            self.assertTrue(assess([dict(ENTRY, **{k: "other"})], NOW))

    def test_no_bypass(self):
        self.assertFalse(assess([ENTRY], NOW))
        self.assertIn(
            "no waivers allowed", validate(dict(SAFE, exceptions=[ENTRY]), POLICY)
        )

    def test_registry_duplicate(self):
        self.assertTrue(assess([ENTRY, ENTRY], NOW))

    def test_ambiguous_requester(self):
        self.assertTrue(assess([dict(ENTRY, requester=" Security ")], NOW))

    def test_bad_clock(self):
        self.assertTrue(assess([ENTRY], NOW.replace(tzinfo=None)))

    def test_expiry_boundaries(self):
        for stamp in ("2026-10-19T00:00:00Z", "2026-10-20T00:00:01Z"):
            self.assertTrue(assess([dict(ENTRY, expires_at=stamp)], NOW))

    def test_positive_evidence_required(self):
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

    def test_nonbool(self):
        with self.assertRaises(PermissionError):
            Promotion().advance("source", 1)


class Wrapper(unittest.TestCase):
    def check_result(self, literal, expected):
        with tempfile.TemporaryDirectory() as tmp:
            mock = Path(tmp) / "opa"
            mock.write_text("#!/bin/sh\nprintf '%s\\n' '" + literal + "'\n")
            mock.chmod(0o700)
            result = subprocess.run(
                ["bash", "check-staging.sh", "examples/opa-input.json"],
                cwd=ROOT, env={"PATH": tmp + ":/usr/bin:/bin"}, capture_output=True,
            )
            self.assertEqual(result.returncode, expected)

    def test_untyped_allow(self):
        self.check_result("true", 2)

    def test_boolean_allow(self):
        self.check_result('{"result":[{"expressions":[{"value":true}]}]}', 0)

    def test_boolean_deny(self):
        self.check_result('{"result":[{"expressions":[{"value":false}]}]}', 1)

    def test_string_allow(self):
        self.check_result('{"result":[{"expressions":[{"value":"true"}]}]}', 2)
