from contextlib import redirect_stdout
from io import StringIO
import unittest
from readclub.__main__ import main
from readclub.goals import daily_goal

class ReadingTests(unittest.TestCase):
    def test_rounding(self):
        self.assertEqual(daily_goal(30, days=5), 6)
        self.assertEqual(daily_goal(31, days=5), 7)
        self.assertEqual(daily_goal(0), 0)

    def test_environment(self):
        output = StringIO()
        with redirect_stdout(output):
            code = main(["31"], {"READCLUB_DAYS": "5"})
        self.assertEqual(code, 0)
        self.assertEqual(output.getvalue(), "Read 7 pages per day for 5 days.\n")

    def test_invalid_duration(self):
        with self.assertRaises(ValueError):
            daily_goal(31, days=0)
