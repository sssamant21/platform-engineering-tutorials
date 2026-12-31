"""Local fault between two dependent writes, followed by idempotent retry."""

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3


class Interrupted(Exception):
    pass


def submit(db, interrupt=False):
    with db:
        inserted = db.execute(
            "INSERT INTO orders VALUES('o-104',2500) ON CONFLICT(id) DO NOTHING"
        ).rowcount
        if not inserted:
            return False
        if interrupt:
            raise Interrupted()
        db.execute("INSERT INTO charges VALUES('o-104',2500)")
        return True


def exercise():
    with TemporaryDirectory() as folder:
        path = Path(folder) / "orders.db"
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
            CREATE TABLE orders(id TEXT PRIMARY KEY, cents INTEGER NOT NULL);
            CREATE TABLE charges(id TEXT PRIMARY KEY REFERENCES orders(id), cents INTEGER NOT NULL);
            """)
            db.execute("PRAGMA foreign_keys=ON")
            try:
                submit(db, True)
            except Interrupted:
                pass
            else:
                raise ValueError("fault not observed")
        with closing(sqlite3.connect(path)) as db:
            db.execute("PRAGMA foreign_keys=ON")
            if any(
                db.execute("SELECT COUNT(*) FROM " + table).fetchone() != (0,)
                for table in ("orders", "charges")
            ):
                raise ValueError("partial transaction")
            if not submit(db) or submit(db):
                raise ValueError("retry failed")
        with closing(sqlite3.connect(path)) as db:
            for table in ("orders", "charges"):
                if db.execute("SELECT * FROM " + table).fetchall() != [("o-104", 2500)]:
                    raise ValueError("business mismatch")
            if db.execute("PRAGMA foreign_key_check").fetchall():
                raise ValueError("orphan")
        return dict(
            rolled_back=True, orders=1, charges=1, cents=2500, duplicate_rejected=True
        )


if __name__ == "__main__":
    print(exercise())
