"""Disposable SQLite backup and restore with synthetic order markers."""

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3, hashlib

ROWS = [
    (1, "2026-10-19T11:40:00Z", 1200),
    (2, "2026-10-19T11:50:00Z", 850),
    (3, "2026-10-19T11:57:00Z", 400),
]


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def restore(corrupt=False, wrong_amount=False):
    with TemporaryDirectory() as folder:
        root = Path(folder)
        copy = root / "backup.db"
        with closing(sqlite3.connect(root / "primary.db")) as source:
            source.execute(
                "CREATE TABLE orders(id INTEGER PRIMARY KEY, committed TEXT NOT NULL, cents INTEGER NOT NULL)"
            )
            with source:
                source.executemany("INSERT INTO orders VALUES (?,?,?)", ROWS[:2])
                if wrong_amount:
                    source.execute("UPDATE orders SET cents=1 WHERE id=1")
            with closing(sqlite3.connect(copy)) as dest:
                source.backup(dest)
            expected = checksum(copy)
            with source:
                source.execute("INSERT INTO orders VALUES (?,?,?)", ROWS[2])
            committed = source.execute("SELECT id FROM orders ORDER BY id").fetchall()
        if corrupt:
            copy.write_bytes(b"damaged synthetic backup")
        if checksum(copy) != expected:
            raise ValueError("digest mismatch")
        with closing(
            sqlite3.connect(copy.as_uri() + "?mode=ro", uri=True)
        ) as backup, closing(sqlite3.connect(root / "recovered.db")) as db:
            backup.backup(db)
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("integrity failure")
            rows = db.execute("SELECT * FROM orders ORDER BY id").fetchall()
            if rows != ROWS[:2]:
                raise ValueError("order mismatch")
            with db:
                db.execute("INSERT INTO orders VALUES (4,'2026-10-19T12:34:00Z',123)")
        with closing(sqlite3.connect(root / "recovered.db")) as db:
            if db.execute("SELECT cents FROM orders WHERE id=4").fetchone() != (123,):
                raise ValueError("write probe failed")
        lost = sorted({i for i, in committed} - {r[0] for r in rows})
        return dict(
            point=rows[-1][1],
            recovered_ids=[r[0] for r in rows],
            missing_ids=lost,
            write_probe=True,
            probe_at="2026-10-19T12:34:00Z",
        )


if __name__ == "__main__":
    print(restore())
