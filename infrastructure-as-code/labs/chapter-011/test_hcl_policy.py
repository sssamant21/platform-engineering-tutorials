import tempfile
import unittest
from pathlib import Path
from hcl_policy import validate

SOURCE = Path(__file__).parent

class HCLPolicyTests(unittest.TestCase):
    def test_lab_passes(self):
        self.assertEqual(validate(SOURCE), [])

    def test_missing_files(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(any("missing" in x for x in validate(d)))

    def test_untyped_variable(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            for name in ("versions.tf", "main.tf", "outputs.tf"):
                (p / name).write_text('terraform { required_version = ">= 1.5" }' if name == "versions.tf" else "", encoding="utf-8")
            (p / "variables.tf").write_text('variable "region" { default = "test" }', encoding="utf-8")
            self.assertTrue(any("untyped" in x for x in validate(p)))

    def test_hardcoded_credential(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            for name in ("versions.tf", "main.tf", "outputs.tf"):
                (p / name).write_text('terraform { required_version = ">= 1.5" }' if name == "versions.tf" else "", encoding="utf-8")
            (p / "variables.tf").write_text('variable "region" {\n type = string\n}', encoding="utf-8")
            (p / "main.tf").write_text('password = "fake-test-value"', encoding="utf-8")
            self.assertTrue(any("credential" in x for x in validate(p)))

    def test_missing_version(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            for name in ("versions.tf", "main.tf", "outputs.tf"):
                (p / name).write_text("", encoding="utf-8")
            (p / "variables.tf").write_text('variable "region" {\n type = string\n}', encoding="utf-8")
            self.assertTrue(any("required_version" in x for x in validate(p)))

class PolicyRegressionTests(unittest.TestCase):
    def check(self, name, text):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for f in SOURCE.glob("*.tf"):
                (root / f.name).write_bytes(f.read_bytes())
            (root / name).write_text(text, encoding="utf-8")
            return validate(root)

    def test_commented_versions(self):
        for value in ['# required_version', '// required_version = "1.5.0"',
                      '/* terraform { required_version = "1.5.0" } */']:
            self.assertTrue(self.check("versions.tf", value))

    def test_misplaced_version(self):
        self.assertTrue(self.check("versions.tf", 'locals { required_version = "1.5.0" }'))

    def test_empty_version(self):
        self.assertTrue(self.check("versions.tf", 'terraform { required_version = " " }'))

    def test_extra_file(self):
        self.assertTrue(self.check("other.tf", 'variable "untyped" {}'))

    def test_unrelated_type(self):
        self.assertTrue(self.check("variables.tf", 'variable "x" {}\nlocals {\n type = "string"\n}'))

    def test_nested_type(self):
        self.assertTrue(self.check("variables.tf", 'variable "x" { default = { type = "string" } }'))

    def test_any(self):
        self.assertTrue(self.check("variables.tf", 'variable "x" { type = any }'))

    def test_typed_single_line(self):
        self.assertFalse(self.check("variables.tf", 'variable "x" { type = list(string) }'))

    def test_ignore_commented_examples(self):
        self.assertFalse(self.check("other.tf", '/*\npassword = "sample"\nvariable "x" {}\n*/'))

    def test_inline_literal(self):
        self.assertTrue(self.check("other.tf", 'locals { api_token = "fake-example" }'))

    def test_quoted_braces(self):
        self.assertFalse(self.check("other.tf", 'locals { text = "https://example.org/#{" }'))


if __name__ == "__main__":
    unittest.main()
