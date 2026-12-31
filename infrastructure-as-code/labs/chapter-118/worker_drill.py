"""Crash a child process only, using a new temporary synthetic SQLite ledger."""
from contextlib import closing
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

WORKER = """
import os, sqlite3, sys
db = sqlite3.connect("ledger.db")
db.execute("PRAGMA synchronous=FULL")
db.execute("BEGIN IMMEDIATE")
db.execute("UPDATE accounts SET balance=balance-25 WHERE id=1")
if sys.argv[1] == "after_debit":
    os._exit(71)
db.execute("UPDATE accounts SET balance=balance+25 WHERE id=2")
db.execute("INSERT INTO log VALUES(2)")
if sys.argv[1] == "before_commit":
    os._exit(72)
db.commit()
os._exit(73)
"""


def run(mode):
    expected = {"after_debit": 71, "before_commit": 72, "after_commit": 73}
    if mode not in expected:
        raise ValueError("unknown checkpoint")
    with TemporaryDirectory() as folder:
        path = folder + "/ledger.db"
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                PRAGMA journal_mode=DELETE;
                CREATE TABLE accounts(id INTEGER PRIMARY KEY, balance INTEGER NOT NULL);
                CREATE TABLE log(seq INTEGER PRIMARY KEY);
                INSERT INTO accounts VALUES(1,100),(2,100);
                INSERT INTO log VALUES(1);
            """)
        result = subprocess.run([sys.executable, "-I", "-c", WORKER, mode],
                                cwd=folder, timeout=10, check=False)
        if result.returncode != expected[mode]:
            raise RuntimeError("worker did not reach the expected checkpoint")
        with closing(sqlite3.connect(path)) as db:
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("invalid database")
            balances = db.execute("SELECT balance FROM accounts ORDER BY id").fetchall()
            log = db.execute("SELECT seq FROM log ORDER BY seq").fetchall()
            post = mode == "after_commit"
            if balances != ([(75,), (125,)] if post else [(100,), (100,)]) or log != (
                    [(1,), (2,)] if post else [(1,)]):
                raise ValueError("incorrect recovered ledger")
            return [x[0] for x in balances], [x[0] for x in log]


if __name__ == "__main__":
    for mode in ("after_debit", "before_commit", "after_commit"):
        print(mode, run(mode))
