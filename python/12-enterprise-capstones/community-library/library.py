"""Single-user community library with a replay-safe return history."""

from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def initialize(db, title, copies):
    if not isinstance(title, str) or not title.strip():
        raise ValueError("A title is required")
    if type(copies) is not int or copies < 1:
        raise ValueError("Use a positive number of copies")
    if db.in_transaction:
        raise ValueError("Finish the transaction before setup")
    db.execute("PRAGMA foreign_keys = ON")
    if db.execute("PRAGMA foreign_keys").fetchone() != (1,):
        raise RuntimeError("Foreign key enforcement unavailable")
    db.executescript("""
        CREATE TABLE books (
            title TEXT PRIMARY KEY NOT NULL,
            copies INTEGER NOT NULL CHECK (copies > 0)
        );
        CREATE TABLE loans (
            id INTEGER PRIMARY KEY,
            title TEXT NOT NULL REFERENCES books(title),
            member TEXT NOT NULL
        );
        CREATE TABLE returns (
            event TEXT PRIMARY KEY NOT NULL,
            loan INTEGER UNIQUE NOT NULL REFERENCES loans(id)
        );
    """)
    with db:
        db.execute("INSERT INTO books VALUES (?, ?)", (title, copies))


def available(db, title):
    row = db.execute(
        """
        SELECT b.copies - COUNT(l.id)
        FROM books AS b
        LEFT JOIN loans AS l ON l.title = b.title
            AND NOT EXISTS (SELECT 1 FROM returns WHERE loan = l.id)
        WHERE b.title = ?
        GROUP BY b.title, b.copies
    """,
        (title,),
    ).fetchone()
    if row is None:
        raise ValueError("Unknown title")
    return row[0]


def borrow(db, title, member):
    if not isinstance(member, str) or not member.strip():
        raise ValueError("A member ID is required")
    with db:
        if available(db, title) < 1:
            raise ValueError("No copies left")
        result = db.execute(
            "INSERT INTO loans(title, member) VALUES (?, ?)", (title, member.strip())
        )
        return result.lastrowid


def return_book(db, loan, event):
    if (
        type(loan) is not int
        or loan < 1
        or not isinstance(event, str)
        or not event.strip()
    ):
        raise ValueError("Invalid loan or event")
    with db:
        previous = db.execute(
            "SELECT loan FROM returns WHERE event = ?", (event,)
        ).fetchone()
        if previous is not None:
            if previous[0] != loan:
                raise ValueError("Event already belongs to another loan")
            return False
        if not db.execute("SELECT 1 FROM loans WHERE id = ?", (loan,)).fetchone():
            raise ValueError("Unknown loan")
        if db.execute("SELECT 1 FROM returns WHERE loan = ?", (loan,)).fetchone():
            raise ValueError("Already returned")
        db.execute("INSERT INTO returns VALUES (?, ?)", (event, loan))
        return True


def snapshot(db):
    return (
        db.execute("SELECT * FROM books ORDER BY title").fetchall(),
        db.execute("SELECT * FROM loans ORDER BY id").fetchall(),
        db.execute("SELECT * FROM returns ORDER BY event").fetchall(),
    )


def copy_database(source, destination):
    if source is destination:
        raise ValueError("Choose a separate destination")
    if source.in_transaction or destination.in_transaction:
        raise ValueError("Finish open transactions before copying")
    if destination.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
        raise ValueError("Choose an empty destination")
    source.backup(destination)
    destination.execute("PRAGMA foreign_keys = ON")
    if destination.execute("PRAGMA foreign_keys").fetchone() != (1,):
        raise RuntimeError("Foreign key enforcement unavailable")
    if destination.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise RuntimeError("SQLite integrity check failed")
    if destination.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise RuntimeError("Broken foreign key")
    if snapshot(source) != snapshot(destination):
        raise RuntimeError("Record comparison failed")


def main():
    with TemporaryDirectory() as folder, closing(sqlite3.connect(":memory:")) as db:
        initialize(db, "Atlas", 2)
        start = available(db, "Atlas")
        print("Starting copies", start)
        loan = borrow(db, "Atlas", "M1")
        print("After borrowing", available(db, "Atlas"))
        print("First return accepted", return_book(db, loan, "R1"))
        print("Replay accepted", return_book(db, loan, "R1"))
        backup = Path(folder) / "backup.db"
        with closing(sqlite3.connect(backup)) as target:
            copy_database(db, target)
        with (
            closing(sqlite3.connect(backup)) as saved,
            closing(sqlite3.connect(":memory:")) as restored,
        ):
            copy_database(saved, restored)
            print("Replay after restore accepted", return_book(restored, loan, "R1"))
            print("Restored copies", available(restored, "Atlas"))
            if (
                snapshot(db) != snapshot(restored)
                or available(restored, "Atlas") != start
            ):
                raise RuntimeError("Recovery check failed")
            print("All records match")


if __name__ == "__main__":
    main()
