import unittest
from check_cli import compare, parse_version

class CLITests(unittest.TestCase):
    def test_terraform(self):
        self.assertEqual(parse_version("Terraform v1.9.8\non linux_amd64"), "1.9.8")

    def test_opentofu(self):
        self.assertEqual(parse_version("OpenTofu v1.8.4"), "1.8.4")

    def test_expected_matches(self):
        self.assertTrue(compare("1.9.8", "Terraform v1.9.8")[0])

    def test_mismatch(self):
        self.assertFalse(compare("1.9.8", "Terraform v1.9.7")[0])

    def test_invalid(self):
        self.assertIsNone(parse_version("not a version"))

    def test_engine_matrix(self):
        for engine in ("terraform", "tofu"):
            for label in ("Terraform", "OpenTofu"):
                for suffix in ("", "-rc1", "-beta2", "+build", ".1", "x", "0", " extra"):
                    output = f"{label} v1.9.8{suffix}\non linux_amd64"
                    expected = not suffix and (engine == "terraform") == (label == "Terraform")
                    with self.subTest(engine=engine, output=output):
                        self.assertEqual(compare("1.9.8", output, engine)[0], expected)

    def test_ambiguous(self):
        for text in ("", "warning: Terraform v1.9.8", "Terraform v1.9.8\nOpenTofu v1.9.8",
                     "Terraform v1.09.8", "Terraform v1.9.8\nTerraform v1.9.7"):
            self.assertIsNone(parse_version(text))

    def test_windows_banner(self):
        self.assertTrue(compare("1.8.4", "OpenTofu v1.8.4\r\non windows_amd64", "tofu")[0])

    def test_unknown_engine(self):
        self.assertFalse(compare("1.9.8", "Terraform v1.9.8", "other")[0])

if __name__ == "__main__":
    unittest.main()
