"""Demonstrate request retries across SQLite connections."""

from pathlib import Path
import sqlite3, tempfile
from contextlib import closing
from portal import ROOT, read, submit, initialize


def run():
    form = read(ROOT / "fixtures/orders.json")
    with tempfile.TemporaryDirectory() as t:
        path = Path(t) / "requests.db"
        with closing(sqlite3.connect(path)) as db:
            initialize(db)
            first = submit(db, form, "dev-11")
        with closing(sqlite3.connect(path)) as db:
            retry = submit(db, form, "dev-11")
            changed = submit(db, dict(form, replicas=4), "dev-11")
            count = db.execute("SELECT COUNT(*) FROM requests").fetchone()[0]
        return dict(
            created=not first["reused"],
            retry_reused=retry["reused"],
            changed=changed["code"],
            rows=count,
        )


if __name__ == "__main__":
    print(run())
