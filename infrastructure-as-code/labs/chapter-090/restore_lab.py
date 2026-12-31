"""Run a disposable SQLite restore with a known transaction boundary."""

from contextlib import closing
from pathlib import Path
import sqlite3, tempfile


def reconcile(db, expected):
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("integrity check failed")
    rows = db.execute("SELECT id, amount FROM ledger ORDER BY id").fetchall()
    if rows != expected:
        raise ValueError("restored ledger differs from snapshot boundary")
    return rows


def drill():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        expected = [(1, 100), (2, 250)]
        with closing(sqlite3.connect(root / "source.db")) as src:
            with src:
                src.execute(
                    "CREATE TABLE ledger(id INTEGER PRIMARY KEY, amount INTEGER NOT NULL)"
                )
                src.executemany("INSERT INTO ledger VALUES (?,?)", expected)
            with closing(sqlite3.connect(root / "backup.db")) as backup:
                src.backup(backup)
            with src:
                src.execute("INSERT INTO ledger VALUES (3,75)")
            committed = {row[0] for row in src.execute("SELECT id FROM ledger")}
        with closing(sqlite3.connect(root / "backup.db")) as backup, closing(
            sqlite3.connect(root / "restore.db")
        ) as restored:
            backup.backup(restored)
            rows = reconcile(restored, expected)
            missing = sorted(committed - {row[0] for row in rows})
            if missing != [3]:
                raise ValueError("unexpected loss boundary")
            return rows, missing


if __name__ == "__main__":
    rows, missing = drill()
    print("Restored", rows, "Missing post-snapshot IDs", missing)
