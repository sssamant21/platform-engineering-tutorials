"""A single-user library simulation. Run with python library_demo.py."""
from abc import ABC, abstractmethod
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Protocol


@dataclass(frozen=True)
class Book:
    code: str
    title: str

    def __post_init__(self):
        for name in ("code", "title"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Invalid {name}")
            object.__setattr__(self, name, value.strip())


class LoanPolicy(ABC):
    @abstractmethod
    def days(self) -> int:
        """Return the number of calendar days for a loan."""

    def due_date(self, start: date) -> date:
        days = self.days()
        if type(days) is not int or days < 1:
            raise ValueError("Loan length must be a positive integer")
        return start + timedelta(days=days)


class StandardLoan(LoanPolicy):
    def days(self):
        return 14


class ShortLoan(LoanPolicy):
    def days(self):
        return 3


class Formatter(Protocol):
    def format(self, book: Book) -> str: ...


class CatalogLabel:
    def format(self, book):
        return f"{book.code} - {book.title}"


@dataclass(frozen=True)
class Loan:
    book: Book
    due: date


class Library:
    def __init__(self, books, policy: LoanPolicy):
        self._books: dict[str, Book] = {}
        self._loans: dict[str, Loan] = {}
        self._policy = policy
        for book in books:
            if not isinstance(book, Book):
                raise TypeError("Expected a Book")
            if book.code in self._books:
                raise ValueError("Duplicate book code")
            self._books[book.code] = book

    def __len__(self):
        return len(self._books)

    def __iter__(self):
        return iter(self._books.values())

    def available(self):
        for book in self:
            if book.code not in self._loans:
                yield book

    def labels(self, formatter: Formatter):
        return [formatter.format(book) for book in self.available()]

    def borrow(self, code, start):
        book = self._books[code]
        if code in self._loans:
            raise ValueError("Already on loan")
        loan = Loan(book, self._policy.due_date(start))
        self._loans[code] = loan
        return loan

    def return_book(self, code):
        if code not in self._loans:
            raise ValueError("No active loan")
        return self._loans.pop(code)

    @contextmanager
    def reading_room(self, code, start):
        loan = self.borrow(code, start)
        try:
            yield loan.book
        finally:
            # An early return followed by a new loan must leave the new loan intact.
            if self._loans.get(code) is loan:
                self.return_book(code)


def main():
    library = Library([Book("A1", "Atlas"), Book("P1", "Poems")], ShortLoan())
    today = date(2026, 12, 30)
    label = CatalogLabel()
    print("Books in catalog", len(library))
    loan = library.borrow("A1", today)
    print(loan.book.title, "due", loan.due)
    with library.reading_room("P1", today) as book:
        print("Reading", book.title)
        print("Available inside", library.labels(label))
    print("Available after", library.labels(label))
    library.return_book("A1")
    print("Available at closing", library.labels(label))


if __name__ == "__main__":
    main()
