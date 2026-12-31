"""A real local snapshot with a simulated outage. No production database."""

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3, hashlib, os


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def restore(snapshot, destination, expected_digest, expected_rows):
    if destination.is_symlink() or destination.exists() or checksum(snapshot) != expected_digest:
        raise ValueError("destination exists or snapshot changed")
    # Publish only verified data. This Linux lab uses a private local filesystem.
    with TemporaryDirectory(dir=destination.parent) as tmp:
        candidate = Path(tmp).resolve() / "candidate.db"
        with closing(
            sqlite3.connect(snapshot.as_uri() + "?mode=ro", uri=True)
        ) as src, closing(sqlite3.connect(candidate)) as dst:
            src.backup(dst)
        with closing(sqlite3.connect(candidate.as_uri() + "?mode=ro", uri=True)) as db:
            if db.execute("pragma integrity_check").fetchall() != [("ok",)]:
                raise ValueError("integrity check failed")
            rows = db.execute("select id,amount from ledger order by id").fetchall()
            if rows != expected_rows:
                raise ValueError("ledger mismatch")
        # An existing destination, including a symlink, cannot be overwritten.
        os.link(candidate, destination)
        return rows


def exercise():
    with TemporaryDirectory(prefix="ch080-") as tmp:
        root = Path(tmp).resolve()
        snapshot = root / "snapshot.db"
        expected = [(1, 100), (2, 250)]
        with closing(sqlite3.connect(root / "source.db")) as db:
            db.execute(
                "create table ledger(id integer primary key, amount integer not null)"
            )
            db.executemany("insert into ledger values (?,?)", expected)
            db.commit()
            with closing(sqlite3.connect(snapshot)) as backup:
                db.backup(backup)
            digest = checksum(snapshot)
            db.execute("insert into ledger values (3,75)")
            db.commit()
            committed = db.execute("select id from ledger order by id").fetchall()
        rows = restore(snapshot, root / "restored.db", digest, expected)
        missing = sorted({i for (i,) in committed} - {i for i, _ in rows})
        if missing != [3]:
            raise RuntimeError("unexpected recovery gap")
        damaged = root / "damaged.db"
        damaged.write_bytes(snapshot.read_bytes()[:-100])
        try:
            restore(damaged, root / "blocked.db", digest, expected)
        except ValueError:
            if (root / "blocked.db").exists():
                raise
        else:
            raise RuntimeError("modified backup accepted")
        return missing


if __name__ == "__main__":
    print(
        "PASS snapshot restored and damaged copy rejected. Missing committed IDs",
        exercise(),
    )
