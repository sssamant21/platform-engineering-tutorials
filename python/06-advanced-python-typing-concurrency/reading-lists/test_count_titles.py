from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from count_titles import summarize


class ReadingLists(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def test_examples(self):
        examples = Path(__file__).with_name("lists")
        for workers in range(1, 5):
            with self.subTest(workers=workers):
                self.assertEqual(summarize(examples, workers), [("ada.txt", 2), ("bo.txt", 1)])

    def test_empty_folder(self):
        self.assertEqual(summarize(self.folder, 2), [])

    def test_whitespace(self):
        (self.folder / "a.txt").write_text("  \n\t\n", encoding="utf-8")
        self.assertEqual(summarize(self.folder), [("a.txt", 0)])

    def test_ignore_other_entries(self):
        (self.folder / "notes.csv").touch()
        (self.folder / "folder.txt").mkdir()
        self.assertEqual(summarize(self.folder), [])

    def test_order_and_duplicate_titles(self):
        for name in ["z.txt", "a.txt", "b.txt"]:
            (self.folder / name).write_text("Café\nCafé", encoding="utf-8")
        expected = [("a.txt", 2), ("b.txt", 2), ("z.txt", 2)]
        self.assertEqual(summarize(self.folder, 2), expected)

    def test_bad_input(self):
        (self.folder / "bad.txt").write_bytes(b"\xff")
        for workers in (1, 2):
            with self.assertRaises(UnicodeDecodeError):
                summarize(self.folder, workers)

    def test_missing_folder(self):
        with self.assertRaises(FileNotFoundError):
            summarize(self.folder / "missing")

    def test_bad_workers(self):
        for workers in (0, 5, True, 1.5):
            with self.assertRaises(ValueError):
                summarize(self.folder, workers)
