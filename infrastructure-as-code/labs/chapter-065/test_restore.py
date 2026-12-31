from pathlib import Path
import os
import tempfile
import unittest
from restore import NAMES, expected, write_pair, snapshot, recover, read_pair


class RestoreTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        root = Path(d.name)
        self.src, self.back, self.dest = [root / n for n in ("src", "backup", "dest")]
        write_pair(self.src, {n: expected(n) for n in NAMES})
        self.manifest = snapshot(self.src, self.back)
        self.a = self.back / NAMES[0]
        self.b = self.back / NAMES[1]

    def denied(self):
        with self.assertRaises(ValueError):
            recover(self.back, self.dest, self.manifest)
        self.assertFalse(self.dest.exists())

    def test_round_trip(self):
        recover(self.back, self.dest, self.manifest)
        self.assertEqual(read_pair(self.src), read_pair(self.dest))

    def test_same_size_corruption(self):
        self.b.write_bytes(self.b.read_bytes().replace(b"18065", b"18066"))
        self.denied()

    def test_missing(self):
        self.b.unlink()
        self.denied()

    def test_swapped(self):
        self.a.write_bytes(self.b.read_bytes())
        self.denied()

    def test_extra(self):
        (self.back / "canary_a.failed").touch()
        self.denied()

    def test_symlink(self):
        self.b.unlink()
        self.b.symlink_to(self.src / NAMES[1])
        self.denied()

    def test_hard_link(self):
        self.b.unlink()
        os.link(self.src / NAMES[1], self.b)
        self.denied()

    def test_mode(self):
        self.a.chmod(0o644)
        self.denied()

    def test_wrong_manifest(self):
        self.manifest[NAMES[0]] = "wrong"
        self.denied()

    def test_existing_target(self):
        with self.assertRaises(FileExistsError):
            recover(self.back, self.src, self.manifest)

    def test_bad_baseline(self):
        p = self.src / NAMES[0]
        p.write_bytes(p.read_bytes().replace(b"18065", b"18066"))
        with self.assertRaises(ValueError):
            snapshot(self.src, self.dest)
        self.assertFalse(self.dest.exists())
