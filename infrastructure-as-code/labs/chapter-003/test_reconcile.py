import os
import subprocess
import sys
from unittest.mock import patch
import tempfile
import unittest
from pathlib import Path
from reconcile import DESIRED, reconcile

SCRIPT = Path(__file__).resolve().with_name("reconcile.py")


class ReconcileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.tmp.name)
        self.path = Path("iac-chapter-003-python/desired.txt")

    def test_missing_file_check_is_read_only(self):
        self.assertEqual(reconcile(self.path), 2)
        self.assertFalse(self.path.exists())

    def test_apply_then_idempotent(self):
        self.assertEqual(reconcile(self.path, True), 0)
        self.assertEqual(self.path.read_text(), DESIRED)
        self.assertEqual(reconcile(self.path), 0)

    def test_drift_detection_and_repair(self):
        reconcile(self.path, True)
        self.path.write_text("owner=manual\n")
        self.assertEqual(reconcile(self.path), 2)
        self.assertEqual(self.path.read_text(), "owner=manual\n")
        self.assertEqual(reconcile(self.path, True), 0)
        self.assertEqual(self.path.read_text(), DESIRED)

    def test_rejects_outside_path(self):
        with self.assertRaises(ValueError):
            reconcile(Path(self.tmp.name) / "outside.txt", True)

    def test_other_workspace(self):
        with self.assertRaises(ValueError):
            reconcile(Path("other") / self.path, True)
        self.assertFalse(Path("other").exists())

    def test_dry_run_no_directory(self):
        self.assertEqual(reconcile(self.path), 2)
        self.assertFalse(self.path.parent.exists())

    def test_repeat_apply_does_not_write(self):
        reconcile(self.path, True)
        with patch("reconcile.os.replace") as replace:
            self.assertEqual(reconcile(self.path, True), 0)
            replace.assert_not_called()

    def test_linked_directory(self):
        self.path.parent.symlink_to(Path.cwd(), target_is_directory=True)
        with self.assertRaises(ValueError):
            reconcile(self.path, True)
        self.assertFalse(Path("desired.txt").exists())

    def test_linked_file(self):
        self.path.parent.mkdir()
        self.path.symlink_to("another.txt")
        with self.assertRaises(ValueError):
            reconcile(self.path, True)

    def test_shared_file(self):
        reconcile(self.path, True)
        os.link(self.path, "second.txt")
        with self.assertRaises(ValueError):
            reconcile(self.path, True)

    def test_failed_replace_preserves_original(self):
        self.path.parent.mkdir()
        self.path.write_text("manual")
        with patch("reconcile.os.replace", side_effect=OSError):
            with self.assertRaises(OSError):
                reconcile(self.path, True)
        self.assertEqual(self.path.read_text(), "manual")
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_cli_status(self):
        args = ["--path", str(self.path)]
        for flags, status in [([], 1), (["--path"], 1), (["--path", "other"], 1),
                              (args + ["--app"], 1), (args, 2),
                              (args + ["--apply"], 0), (args, 0)]:
            with self.subTest(flags=flags):
                run = subprocess.run([sys.executable, str(SCRIPT), *flags],
                                     capture_output=True, check=False)
                self.assertEqual(run.returncode, status, run.stderr)

if __name__ == "__main__":
    unittest.main()
