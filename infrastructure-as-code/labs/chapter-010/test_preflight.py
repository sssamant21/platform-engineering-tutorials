import copy
import json
import tempfile
import unittest
from pathlib import Path
from preflight import validate, forbidden_artifacts, check_gitignore

BASE = json.loads((Path(__file__).parent / "readiness.json").read_text(encoding="utf-8"))

class PreflightTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate(BASE), [])
    def test_auto_apply(self):
        d = copy.deepcopy(BASE); d["stacks"][1]["auto_apply"] = True
        self.assertTrue(any("auto_apply" in e for e in validate(d)))
    def test_dbre(self):
        d = copy.deepcopy(BASE); d["stacks"][1]["approvals"] = ["service-owner"]
        self.assertTrue(any("DBRE" in e for e in validate(d)))
    def test_duplicate_backend(self):
        d = copy.deepcopy(BASE); d["stacks"][1]["backend_key"] = d["stacks"][0]["backend_key"]
        self.assertTrue(any("duplicate backend_key" in e for e in validate(d)))
    def test_state_encryption(self):
        d = copy.deepcopy(BASE); d["stacks"][1]["state"]["encrypted"] = False
        self.assertTrue(any("state encryption" in e for e in validate(d)))
    def test_latest_cli(self):
        d = copy.deepcopy(BASE); d["cli_version"] = "latest"
        self.assertTrue(any("cli_version" in e for e in validate(d)))
    def test_mutable_image(self):
        d = copy.deepcopy(BASE); d["ci_image"] = "iac:latest"
        self.assertTrue(any("ci_image" in e for e in validate(d)))
    def test_missing_owner(self):
        d = copy.deepcopy(BASE); d["stacks"][0]["owner"] = ""
        self.assertTrue(any("owner" in e for e in validate(d)))
    def test_artifact_and_cleanup(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "unsafe.tfstate"; p.write_text("dummy", encoding="utf-8")
            self.assertTrue(forbidden_artifacts(d))
            p.unlink()
            self.assertEqual(forbidden_artifacts(d), [])
    def test_cache_exclusion(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / ".terraform"; p.mkdir()
            (p / "sample.tfstate").write_text("dummy", encoding="utf-8")
            self.assertEqual(forbidden_artifacts(d), [])
    def test_gitignore(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / ".gitignore").write_text(".terraform/\n*.tfstate\n*.tfplan\n", encoding="utf-8")
            self.assertEqual(check_gitignore(d), [])

    def check(self, **fields):
        d = copy.deepcopy(BASE)
        d["stacks"][1].update(fields)
        return validate(d)

    def test_identity(self):
        for value in ("oidc-staging-platform", "oidc-dev-other", "admin", None):
            self.assertTrue(self.check(ci_identity=value))

    def test_relabel(self):
        self.assertTrue(self.check(environment="dev", approvals=[], auto_apply=True))
        self.assertTrue(self.check(backend_key="iac/aws/staging/rds.tfstate"))

    def test_database_alias(self):
        self.assertFalse(self.check(service="rds"))
        self.assertTrue(self.check(service="rds", approvals=["service-owner"]))
        self.assertTrue(self.check(service="database", data_bearing=False))

    def test_approval_matrix(self):
        for data in (False, True):
            for auto in (False, True):
                for roles in ([], ["dbre"], ["service-owner"], ["service-owner", "dbre"]):
                    allowed = not auto and "service-owner" in roles and (not data or "dbre" in roles)
                    errors = self.check(service="kubernetes", data_bearing=data,
                                        approvals=roles, auto_apply=auto)
                    self.assertEqual(not errors, allowed)

    def test_invalid_types(self):
        for change in (dict(service=[]), dict(data_bearing=1), dict(approvals=[None]),
                       dict(environment={}), dict(cloud=[]), dict(id=None)):
            self.assertTrue(self.check(**change))

    def test_version_format(self):
        for v in ("01.9.8", "1.9.8-rc", "v1.9.8", None):
            self.assertTrue(validate(dict(BASE, cli_version=v)))

    def test_nested_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "nested"
            folder.mkdir()
            for name in ("test.tfstate.backup", "x.tfplan", "x.pem", "x.key",
                         "x.auto.tfvars.json", "x.tfvars", ".env", "credentials.tfrc.json"):
                path = folder / name
                path.touch()
                self.assertTrue(forbidden_artifacts(tmp), name)
                path.unlink()
            self.assertFalse(forbidden_artifacts(tmp))

if __name__ == "__main__":
    unittest.main()
