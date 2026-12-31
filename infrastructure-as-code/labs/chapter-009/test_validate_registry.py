import copy
import json
import unittest
from pathlib import Path
from validate_registry import validate

BASE = json.loads((Path(__file__).parent / "registry-policy.json").read_text(encoding="utf-8"))

class RegistryTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate(BASE), [])

    def test_checksum_disabled(self):
        d = copy.deepcopy(BASE)
        d["verify_checksums"] = False
        self.assertTrue(validate(d))

    def test_untrusted_mirror(self):
        d = copy.deepcopy(BASE)
        d["mirror"]["enabled"] = True
        self.assertTrue(validate(d))

    def test_duplicate_provider(self):
        d = copy.deepcopy(BASE)
        d["providers"].append(copy.deepcopy(d["providers"][0]))
        self.assertTrue(any("duplicate source" in e for e in validate(d)))

    def test_lockfile_missing(self):
        d = copy.deepcopy(BASE)
        d["providers"][0]["lockfile_committed"] = False
        self.assertTrue(any("lockfile" in e for e in validate(d)))

    def test_shared_writable_cache(self):
        d = copy.deepcopy(BASE)
        d["cache"]["shared_writable"] = True
        self.assertTrue(validate(d))

    def test_unapproved_registry(self):
        d = copy.deepcopy(BASE)
        d["providers"][0]["source"] = "untrusted.example/team/random"
        self.assertTrue(any("unapproved registry" in e for e in validate(d)))

    def test_trust_matrix(self):
        from itertools import product
        for enabled, shared, mirrored, trusted, verify, locked in product((True, False), repeat=6):
            doc = copy.deepcopy(BASE)
            doc["cache"].update(enabled=enabled, shared_writable=shared)
            doc["mirror"].update(enabled=mirrored, trusted=trusted)
            doc["verify_checksums"] = verify
            doc["providers"][0]["lockfile_committed"] = locked
            expected = not shared and (not mirrored or trusted) and verify and locked
            with self.subTest(doc=doc):
                self.assertEqual(not validate(doc), expected)

    def test_strict_flags(self):
        for group in ("cache", "mirror"):
            for key in BASE[group]:
                for bad in (None, "true", 0, 1, []):
                    doc = copy.deepcopy(BASE)
                    doc[group][key] = bad
                    self.assertTrue(validate(doc))
                del doc[group][key]
                self.assertTrue(validate(doc))

    def test_registry_names(self):
        host = "registry.terraform.io"
        for extra in ("bad..example", "-bad.example", "corp:443", "UPPER.example", host, None):
            self.assertTrue(validate(dict(BASE, allowed_registries=[host, extra])))

    def test_provider_syntax(self):
        for name in ("", "a_b", "a--b", "-bad", "a/b"):
            provider = dict(BASE["providers"][0], source="registry.terraform.io/hashicorp/" + name)
            self.assertTrue(validate(dict(BASE, providers=[provider])))

    def test_lab_constraints(self):
        for value in ("latest", "3.6", "~> 03.6", "", None):
            provider = dict(BASE["providers"][0], constraint=value)
            self.assertTrue(validate(dict(BASE, providers=[provider])))
        for value in ("~> 3.6", "~> 3.6.0", "3.6.1", "= 3.6.1"):
            provider = dict(BASE["providers"][0], constraint=value)
            self.assertEqual(validate(dict(BASE, providers=[provider])), [])

if __name__ == "__main__":
    unittest.main()
