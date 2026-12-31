import copy
import io
import itertools
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock
from validate_toolchain import audit, check_tool, main

BASE = json.loads(Path(__file__).with_name("workstation-manifest.json").read_text())
ITEMS = {i["command"]: i for group in BASE.values() for i in group}


def probe(cmd, output, code=0):
    result = subprocess.CompletedProcess([], code, output, "")
    return check_tool(ITEMS[cmd], lambda _: sys.executable, Mock(return_value=result))


class AuditTests(unittest.TestCase):
    def test_availability(self):
        for flags in itertools.product([True, False], repeat=len(ITEMS)):
            present = dict(zip(ITEMS, flags))
            errors, notes = audit(BASE, lambda i: (present[i["command"]], "mock"))
            expected = present["git"] and present["python3"] and (present["terraform"] or present["tofu"])
            with self.subTest(present=present):
                self.assertEqual(not errors, expected)
                self.assertEqual(len(notes), 6)
                self.assertEqual(sum(n[0] == "WARN" for n in notes),
                                 sum(not present[k] for k in ("code", "ansible", "terraform", "tofu")))

    def test_invalid_before_execution(self):
        for group in BASE:
            for bad in (None, 42, {}, [], {"command": []}, {"name": "X", "command": "other"}):
                checker = Mock()
                errors, _ = audit(dict(BASE, **{group: [bad]}), checker)
                self.assertTrue(errors)
                checker.assert_not_called()

    def test_engine_identity(self):
        self.assertTrue(audit(dict(BASE, iac_engines=[ITEMS["git"]]))[0])

    def test_missing_groups(self):
        for m in (None, [], {}, dict(BASE, required=[]), dict(BASE, iac_engines=[])):
            self.assertTrue(audit(m)[0])

    def test_duplicate(self):
        self.assertTrue(audit(dict(BASE, required=BASE["required"] * 2))[0])

    def test_altered_arguments(self):
        m = copy.deepcopy(BASE)
        m["iac_engines"][1]["args"] = ["help"]
        checker = Mock()
        self.assertTrue(audit(m, checker)[0])
        checker.assert_not_called()

    def test_not_found(self):
        self.assertIn("PATH", check_tool(ITEMS["terraform"], which=lambda _: None)[1])

    def test_banners(self):
        for cmd, banner in {"terraform": "Terraform v1.5.0", "tofu": "OpenTofu v1.8.2",
                            "git": "git version 2.45.0.windows.1", "python3": "Python 3.9.1",
                            "ansible": "ansible [core 2.17.1]", "code": "1.90.1"}.items():
            self.assertTrue(probe(cmd, banner)[0], cmd)

    def test_wrong_output(self):
        for output in ("", "OK", "git version 2.50.1", "Terraform v1.4.9"):
            self.assertFalse(probe("terraform", output)[0])
        self.assertFalse(probe("python3", "Python 3.8.9")[0])

    def test_nonzero(self):
        self.assertFalse(probe("tofu", "OpenTofu v1.9.0", 1)[0])

    def test_failure_modes(self):
        for exc in (OSError(), subprocess.TimeoutExpired("git", 8), UnicodeError()):
            self.assertFalse(check_tool(ITEMS["git"], lambda _: sys.executable, Mock(side_effect=exc))[0])

    def test_invalid_json(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            p = Path(tmp) / "manifest.json"
            for raw in (b"{", bytes([255]), b'{"required":[],' + json.dumps(BASE).encode()[1:]):
                p.write_bytes(raw)
                self.assertEqual(main(["audit", str(p)]), 1)


if __name__ == "__main__":
    unittest.main()
