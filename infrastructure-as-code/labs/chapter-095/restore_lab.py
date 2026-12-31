"""Local snapshot boundary and application reconciliation. No managed DB access."""

import sqlite3, tempfile
from contextlib import closing
from pathlib import Path

EXPECTED = [(1, 100), (2, 250)]


def verify(db):
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("integrity check failed")
    rows = db.execute("SELECT id, cents FROM payments ORDER BY id").fetchall()
    if rows != EXPECTED:
        raise ValueError("payment reconciliation failed")
    return rows


def drill():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        with closing(sqlite3.connect(root / "source.db")) as src:
            with src:
                src.execute(
                    "CREATE TABLE payments(id INTEGER PRIMARY KEY, cents INTEGER NOT NULL)"
                )
                src.executemany("INSERT INTO payments VALUES(?,?)", EXPECTED)
            with closing(sqlite3.connect(root / "snapshot.db")) as bak:
                src.backup(bak)
            with src:
                src.execute("INSERT INTO payments VALUES(3,75)")
            committed = {x[0] for x in src.execute("SELECT id FROM payments")}
        with closing(sqlite3.connect(root / "snapshot.db")) as bak, closing(
            sqlite3.connect(root / "restored.db")
        ) as dst:
            bak.backup(dst)
            rows = verify(dst)
            missing = sorted(committed - {r[0] for r in rows})
            if missing != [3]:
                raise ValueError("wrong transaction boundary")
            return rows, missing


if __name__ == "__main__":
    print("Restored rows and missing post-snapshot IDs", drill())
