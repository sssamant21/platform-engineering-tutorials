import sqlite3
import unittest

from catalog import download, fetch, local_catalog, save


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute(
            "CREATE TABLE books(id INTEGER PRIMARY KEY, title TEXT NOT NULL)"
        )

    def test_round_trip_and_replay(self):
        with local_catalog() as port:
            rows = download(lambda page: fetch(port, page))
        save(self.db, rows)
        save(self.db, rows)
        self.assertEqual(
            self.db.execute("SELECT * FROM books ORDER BY id").fetchall(),
            [(1, "Ada's Atlas"), (2, "Birds"), (3, "Poems")],
        )

    def test_missing_page(self):
        with local_catalog() as port, self.assertRaisesRegex(ValueError, "404"):
            fetch(port, 99)

    def test_cycle(self):
        with self.assertRaises(ValueError):
            download(lambda n: {"books": [], "next": 1})

    def test_limit(self):
        with self.assertRaises(ValueError):
            download(lambda n: {"books": [], "next": n + 1})

    def test_invalid_book(self):
        for row in [[True, "x"], [1, "  "], [1], [2**63, "x"]]:
            with self.subTest(row=row), self.assertRaises(ValueError):
                download(lambda n: {"books": [row], "next": None})

    def test_bad_page(self):
        with self.assertRaises(ValueError):
            download(lambda n: {})

    def test_empty(self):
        self.assertEqual(download(lambda n: {"books": [], "next": None}), [])

    def test_rollback(self):
        save(self.db, [(1, "Atlas")])
        with self.assertRaises(ValueError):
            save(self.db, [(2, "Poems"), (1, "Changed")])
        self.assertEqual(
            self.db.execute("SELECT * FROM books").fetchall(), [(1, "Atlas")]
        )
