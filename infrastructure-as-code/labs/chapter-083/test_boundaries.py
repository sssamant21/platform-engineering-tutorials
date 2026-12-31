import unittest, hashlib, shutil, tempfile
from pathlib import Path
from datetime import timedelta
from test_security_gate import SAFE, POLICY
from test_findings import SUP, NOW
from test_supply_chain import SAFE as ATT
from security_gate import validate, read, ROOT
import supply_chain, findings


class BoundaryTests(unittest.TestCase):
    def test_schema(self):
        for x in (True, 1.0):
            self.assertTrue(validate(dict(SAFE, schema_version=x), POLICY))
            self.assertTrue(validate(SAFE, dict(POLICY, schema_version=x)))

    def test_limits(self):
        for k in ("max_critical_findings", "max_exposed_secrets"):
            self.assertTrue(validate(SAFE, dict(POLICY, **{k: False})))

    def test_extra(self):
        self.assertTrue(validate(dict(SAFE, override=True), POLICY))
        self.assertTrue(validate(SAFE, dict(POLICY, override=True)))

    def test_duplicate_keys(self):
        with self.assertRaises(ValueError):
            read(b'{"a":0,"a":1}')

    def test_subject(self):
        for k in ("artifact_digest", "report_digest", "scanned_digest"):
            self.assertTrue(validate(dict(SAFE, **{k: "sha256:" + "0" * 64}), POLICY))

    def test_incomplete(self):
        for x in (1, False, None):
            self.assertTrue(validate(dict(SAFE, scan_complete=x), POLICY))

    def test_unsafe_report(self):
        name = "findings-unsafe.json"
        digest = "sha256:" + hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        self.assertIn(
            "finding 0 critical unresolved",
            validate(dict(SAFE, report=name, report_digest=digest), POLICY),
        )

    def test_untrusted_path(self):
        self.assertTrue(validate(dict(SAFE, report="../policy.json"), POLICY))

    def test_missing_or_changed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "test"
            shutil.copytree(ROOT, root)
            self.assertFalse(validate(SAFE, POLICY, root))
            for f in root.glob("*.json"):
                if f.stem in ("safe", "unsafe", "findings-unsafe"):
                    continue
                raw = f.read_bytes()
                f.unlink()
                self.assertTrue(validate(SAFE, POLICY, root))
                f.write_bytes(b"{}")
                self.assertTrue(validate(SAFE, POLICY, root))
                f.write_bytes(raw)

    def test_sbom_boundary(self):
        self.assertFalse(supply_chain.assess(ATT, NOW + timedelta(hours=18)))
        self.assertTrue(supply_chain.assess(ATT, NOW + timedelta(hours=18, seconds=1)))

    def test_future(self):
        self.assertTrue(supply_chain.assess(ATT, NOW - timedelta(hours=7)))

    def test_digest_substitution(self):
        for k in ("sbom_digest", "artifact_digest", "provenance_digest"):
            self.assertTrue(supply_chain.assess(dict(ATT, **{k: "sha256:" + "0" * 64})))

    def test_secret(self):
        self.assertTrue(findings.assess([dict(SUP, kind="secret")], NOW))
        self.assertTrue(
            findings.assess(
                [
                    dict(
                        id="a",
                        owner="x",
                        kind="secret",
                        fingerprint="demo",
                        severity="low",
                        status="open",
                    )
                ],
                NOW,
            )
        )

    def test_independence(self):
        for d in [
            dict(owner=" Security "),
            dict(approver="other"),
            dict(fingerprint="*"),
            dict(id="other"),
        ]:
            self.assertTrue(findings.assess([dict(SUP, **d)], NOW))

    def test_expiry(self):
        self.assertTrue(findings.assess([SUP], NOW + timedelta(days=1)))

    def test_duplicate(self):
        self.assertTrue(findings.assess([SUP, SUP], NOW))

    def test_unknown_kind(self):
        self.assertTrue(findings.assess([dict(SUP, kind="other")], NOW))
