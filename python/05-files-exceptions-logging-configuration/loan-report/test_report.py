import io
import json
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
import unittest

from report import main, overdue, parse_day

DAY = parse_day("2024-03-01")
SAMPLE = str(Path(__file__).with_name("loans.csv"))


def check(rows):
    return overdue(io.StringIO("id,title,due\n" + rows), DAY)


class LoanTests(unittest.TestCase):
    def test_fixture(self):
        output = io.StringIO()
        with redirect_stdout(output):
            main([SAMPLE, "--as-of", DAY.isoformat()])
        self.assertEqual(json.loads(output.getvalue()), [
            {"id": "BK-012", "title": "Birds, Volume 1", "days_late": 2}
        ])

    def test_empty(self):
        self.assertEqual(check(""), [])

    def test_due_today(self):
        self.assertEqual(check("BK-001,X,2024-03-01"), [])

    def test_same_title(self):
        rows = check("BK-001,X,2024-02-29\nBK-002,X,2024-02-28")
        self.assertEqual([r["days_late"] for r in rows], [1, 2])

    def test_header(self):
        with self.assertRaises(ValueError):
            overdue(io.StringIO("title,id,due\n"), DAY)

    def test_duplicate_even_when_current(self):
        with self.assertRaisesRegex(ValueError, "record 3 repeats"):
            check("BK-001,X,2024-03-02\nBK-001,Y,2024-02-28")

    def test_bad_rows(self):
        for row in ["BK-001,X", "BK-001,X,2024-02-28,y", "BK-001, ,2024-01-01",
                    "BK-001,X,2023-02-29", "BK-001,X,20240228", "BK-１２３,X,2024-02-28"]:
            with self.subTest(row=row), self.assertRaises(ValueError):
                check(row)

    def test_cli_error(self):
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                main([SAMPLE, "--as-of", "2024-02-31"])
        self.assertEqual(error.exception.code, 2)
        self.assertEqual(output.getvalue(), "")
