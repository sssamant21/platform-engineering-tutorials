from contextlib import closing
import sqlite3
import unittest

from library import available, borrow, copy_database, initialize, return_book, snapshot


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        initialize(self.db, "Atlas", 2)

    def checkout(self):
        return borrow(self.db, "Atlas", "M1")

    def test_borrow(self):
        self.checkout()
        self.assertEqual(available(self.db, "Atlas"), 1)

    def test_no_overbooking(self):
        self.checkout()
        self.checkout()
        with self.assertRaises(ValueError):
            self.checkout()
        self.assertEqual(available(self.db, "Atlas"), 0)

    def test_unknown_title(self):
        with self.assertRaises(ValueError):
            borrow(self.db, "Birds", "M1")

    def test_missing_member(self):
        with self.assertRaises(ValueError):
            borrow(self.db, "Atlas", " ")

    def test_replay(self):
        loan = self.checkout()
        self.assertTrue(return_book(self.db, loan, "R1"))
        self.assertFalse(return_book(self.db, loan, "R1"))
        self.assertEqual(available(self.db, "Atlas"), 2)

    def test_wrong_loan(self):
        first, second = self.checkout(), self.checkout()
        return_book(self.db, first, "R1")
        with self.assertRaises(ValueError):
            return_book(self.db, second, "R1")
        self.assertEqual(available(self.db, "Atlas"), 1)

    def test_second_event_same_loan(self):
        loan = self.checkout()
        return_book(self.db, loan, "R1")
        with self.assertRaises(ValueError):
            return_book(self.db, loan, "R2")

    def test_unknown_loan(self):
        with self.assertRaises(ValueError):
            return_book(self.db, 42, "R1")

    def test_storage_failure(self):
        loan = self.checkout()
        before = snapshot(self.db)
        self.db.execute("""CREATE TRIGGER stop_insert BEFORE INSERT ON returns
                           BEGIN SELECT RAISE(ABORT, 'test failure'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            return_book(self.db, loan, "R1")
        self.assertEqual(snapshot(self.db), before)

    def test_restore_active_and_closed_loans(self):
        first, second = self.checkout(), self.checkout()
        return_book(self.db, first, "R1")
        with closing(sqlite3.connect(":memory:")) as restored:
            copy_database(self.db, restored)
            self.assertFalse(return_book(restored, first, "R1"))
            self.assertEqual(available(restored, "Atlas"), 1)
            self.assertTrue(return_book(restored, second, "R2"))
            self.assertEqual(available(self.db, "Atlas"), 1)
            self.assertEqual(available(restored, "Atlas"), 2)

    def test_refuse_existing_database(self):
        with closing(sqlite3.connect(":memory:")) as target:
            target.execute("CREATE TABLE keep_me (id INTEGER)")
            with self.assertRaises(ValueError):
                copy_database(self.db, target)
        self.db.execute("PRAGMA foreign_keys = OFF")
        with self.db:
            self.db.execute("INSERT INTO returns VALUES ('orphan', 999)")
        with closing(sqlite3.connect(":memory:")) as target:
            with self.assertRaisesRegex(RuntimeError, "Broken foreign key"):
                copy_database(self.db, target)
        with self.assertRaises(ValueError):
            copy_database(self.db, self.db)

    def test_open_transaction(self):
        self.db.execute("BEGIN")
        with (
            closing(sqlite3.connect(":memory:")) as target,
            self.assertRaises(ValueError),
        ):
            copy_database(self.db, target)
