"""Local backup and isolated restore of a synthetic transfer ledger."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def validate(db):
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("physical consistency check failed")
    if db.execute("PRAGMA foreign_key_check").fetchall():
        raise ValueError("invalid account reference")
    balances = db.execute("SELECT id, balance FROM accounts ORDER BY id").fetchall()
    events = db.execute("SELECT * FROM transfers ORDER BY seq").fetchall()
    if balances != [(1, 75), (2, 125)] or events != [(1, 1, 2, 25)]:
        raise ValueError("unexpected balances or transaction history")


def transfer(db, seq, amount):
    with db:
        db.execute("INSERT INTO transfers VALUES (?,1,2,?)", (seq, amount))
        db.execute("UPDATE accounts SET balance=balance-? WHERE id=1", (amount,))
        db.execute("UPDATE accounts SET balance=balance+? WHERE id=2", (amount,))


def rehearse():
    with TemporaryDirectory() as folder:
        root = Path(folder)
        with closing(sqlite3.connect(root / "source.db")) as source:
            source.executescript("""
                PRAGMA foreign_keys=ON;
                CREATE TABLE accounts(id INTEGER PRIMARY KEY, balance INTEGER CHECK(balance>=0));
                CREATE TABLE transfers(seq INTEGER PRIMARY KEY, src INTEGER REFERENCES accounts(id),
                                       dst INTEGER REFERENCES accounts(id), amount INTEGER);
                INSERT INTO accounts VALUES(1,100),(2,100);
            """)
            transfer(source, 1, 25)
            with closing(sqlite3.connect(root / "backup.db")) as backup:
                source.backup(backup)
            transfer(source, 2, 10)
            if source.execute("SELECT COUNT(*) FROM transfers").fetchone() != (2,):
                raise ValueError("missing post-backup marker")
        with closing(sqlite3.connect(root / "backup.db")) as backup, \
             closing(sqlite3.connect(root / "restored.db")) as restored:
            backup.backup(restored)
            validate(restored)
            print("PASS: isolated restore contains transfer 1 only, balances 75 and 125")
            with restored:
                restored.execute("UPDATE accounts SET balance=balance+1 WHERE id=1")
            try:
                validate(restored)
            except ValueError as error:
                if str(error) != "unexpected balances or transaction history":
                    raise
                print("PASS: application check caught the changed balance")
                return
            raise AssertionError("unexpected balance passed verification")


if __name__ == "__main__":
    rehearse()
