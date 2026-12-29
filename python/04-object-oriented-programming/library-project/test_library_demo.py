import unittest
from datetime import date

from library_demo import Book, CatalogLabel, Library, LoanPolicy, ShortLoan, StandardLoan


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.start = date(2026, 12, 30)
        self.books = [Book("A1", "Atlas"), Book("P1", "Poems")]
        self.library = Library(self.books, ShortLoan())

    def test_empty_catalog(self):
        empty = Library([], StandardLoan())
        self.assertEqual(len(empty), 0)
        self.assertEqual(list(empty.available()), [])

    def test_invalid_book(self):
        for code, title in [("", "Atlas"), ("A", " "), (None, "Atlas")]:
            with self.subTest(code=code, title=title), self.assertRaises(ValueError):
                Book(code, title)

    def test_duplicate_code(self):
        with self.assertRaises(ValueError):
            Library(self.books + [Book(" A1 ", "Other")], ShortLoan())

    def test_distinct_copies(self):
        library = Library([Book("A1", "Atlas"), Book("A2", "Atlas")], StandardLoan())
        library.borrow("A1", self.start)
        self.assertEqual(library.labels(CatalogLabel()), ["A2 - Atlas"])

    def test_policies(self):
        self.assertEqual(ShortLoan().due_date(self.start), date(2027, 1, 2))
        self.assertEqual(StandardLoan().due_date(self.start), date(2027, 1, 13))

    def test_abstract_policy(self):
        with self.assertRaises(TypeError):
            LoanPolicy()

    def test_failed_policy_leaves_book_available(self):
        class Invalid(LoanPolicy):
            def days(self):
                return True

        library = Library(self.books, Invalid())
        with self.assertRaises(ValueError):
            library.borrow("A1", self.start)
        self.assertEqual(list(library.available()), self.books)

    def test_unknown_code(self):
        with self.assertRaises(KeyError):
            self.library.borrow("missing", self.start)

    def test_double_loan(self):
        loan = self.library.borrow("A1", self.start)
        with self.assertRaises(ValueError):
            self.library.borrow("A1", self.start)
        self.assertIs(self.library.return_book("A1"), loan)

    def test_return_without_loan(self):
        with self.assertRaises(ValueError):
            self.library.return_book("A1")

    def test_catalog_and_availability(self):
        self.library.borrow("A1", self.start)
        self.assertEqual(len(self.library), 2)
        self.assertEqual(list(self.library), self.books)
        self.assertEqual(list(self.library.available()), self.books[1:])

    def test_custom_formatter(self):
        class TitleOnly:
            def format(self, book):
                return book.title

        self.assertEqual(self.library.labels(TitleOnly()), ["Atlas", "Poems"])

    def test_room_success(self):
        with self.library.reading_room("P1", self.start) as book:
            self.assertEqual(book.title, "Poems")
            self.assertEqual(list(self.library.available()), self.books[:1])
        self.assertEqual(list(self.library.available()), self.books)

    def test_room_exception(self):
        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            with self.library.reading_room("P1", self.start):
                raise RuntimeError("interrupted")
        self.assertEqual(list(self.library.available()), self.books)

    def test_failed_entry_preserves_loan(self):
        first = self.library.borrow("P1", self.start)
        with self.assertRaises(ValueError):
            with self.library.reading_room("P1", self.start):
                self.fail("Should not enter")
        self.assertIs(self.library.return_book("P1"), first)

    def test_new_loan_survives_cleanup(self):
        with self.library.reading_room("P1", self.start):
            self.library.return_book("P1")
            new = self.library.borrow("P1", self.start)
        self.assertIs(self.library.return_book("P1"), new)


if __name__ == "__main__":
    unittest.main()
