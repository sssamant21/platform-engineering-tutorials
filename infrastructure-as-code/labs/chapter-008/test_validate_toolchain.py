import copy
import json
import unittest
from pathlib import Path
from validate_toolchain import validate

BASE = json.loads((Path(__file__).parent / "toolchain.json").read_text(encoding="utf-8"))

class ManifestTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate(BASE), [])

    def test_latest_rejected(self):
        data = copy.deepcopy(BASE)
        data["cli_version"] = "latest"
        self.assertTrue(validate(data))

    def test_unpinned_image_rejected(self):
        data = copy.deepcopy(BASE)
        data["ci_image"] = "infra/terraform:latest"
        self.assertTrue(validate(data))

    def test_missing_lockfile_rejected(self):
        data = copy.deepcopy(BASE)
        data["providers"][0]["lockfile_committed"] = False
        self.assertTrue(validate(data))

    def test_unpinned_modules_rejected(self):
        data = copy.deepcopy(BASE)
        data["module_sources_pinned"] = False
        self.assertTrue(validate(data))

    def test_unknown_engine_rejected(self):
        data = copy.deepcopy(BASE)
        data["engine"] = "other"
        self.assertTrue(validate(data))

    def test_bad_versions(self):
        for value in ("01.2.3", "1.9.8-rc1", "1.2", "v1.2.3", 123, None):
            self.assertTrue(validate(dict(BASE, cli_version=value)))

    def test_source_format(self):
        for value in ("/", "aws", "x/", "/random", "x/y/z", "x/ y", None):
            provider = dict(BASE["providers"][0], source=value)
            self.assertTrue(validate(dict(BASE, providers=[provider])))

    def test_constraint_subset(self):
        for value in ("latest", "3.x", "~> 3", "~> 3.06", "abc", None):
            provider = dict(BASE["providers"][0], constraint=value)
            self.assertTrue(validate(dict(BASE, providers=[provider])))
        for value in ("~> 3.6", "~> 3.6.0", "3.6.1", "= 3.6.1"):
            provider = dict(BASE["providers"][0], constraint=value)
            self.assertEqual(validate(dict(BASE, providers=[provider])), [])

    def test_duplicate_sources(self):
        self.assertTrue(validate(dict(BASE, providers=BASE["providers"] * 2)))

    def test_builtin_only(self):
        self.assertEqual(validate(dict(BASE, providers=[])), [])

    def test_flags_require_booleans(self):
        self.assertTrue(validate(dict(BASE, module_sources_pinned=1)))
        provider = dict(BASE["providers"][0], lockfile_committed="true")
        self.assertTrue(validate(dict(BASE, providers=[provider])))

if __name__ == "__main__":
    unittest.main()
