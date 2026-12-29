import unittest

from importer import MAX_BYTES, summarize


class ImportTests(unittest.TestCase):
    def test_clock(self):
        result = summarize(b"one two", iter([10, 17]).__next__)
        self.assertEqual(result, {"bytes": 7, "words": 2, "elapsed_ns": 7})

    def test_empty(self):
        self.assertEqual(summarize(b"")["words"], 0)

    def test_utf8(self):
        self.assertEqual(summarize("é".encode())["bytes"], 2)

    def test_exact_limit(self):
        self.assertEqual(summarize(b"x" * MAX_BYTES)["words"], 1)

    def test_over_limit(self):
        with self.assertRaisesRegex(ValueError, "too large"):
            summarize(b"x" * (MAX_BYTES + 1))

    def test_wrong_type(self):
        with self.assertRaises(TypeError):
            summarize("text")

    def test_metadata_only(self):
        self.assertNotIn("PRIVATE", str(summarize(b"PRIVATE")))

    def test_invalid_encoding(self):
        with self.assertRaises(ValueError) as error:
            summarize(b"PRIVATE\xff")
        self.assertEqual(str(error.exception), "Invalid UTF-8")
