"""Disposable SQLite recovery, outbox replay and independent effect ledger."""

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
import sqlite3, shutil

ROWS = [
    ("p1", 1000, "2026-10-19T11:50:00Z"),
    ("p2", 2500, "2026-10-19T11:55:00Z"),
    ("p3", 700, "2026-10-19T11:58:00Z"),
]


def record(db, row):
    with db:
        existing = db.execute(
            "SELECT cents FROM payments WHERE id=?", (row[0],)
        ).fetchone()
        if existing:
            if existing != (row[1],):
                raise ValueError("conflicting payment")
            return False
        db.execute("INSERT INTO payments VALUES(?,?,?)", row)
        db.execute("INSERT INTO outbox VALUES(?,?)", row[:2])
        return True


def deliver(sink, event):
    with sink:
        sink.execute(
            "INSERT INTO effects VALUES(?,?) ON CONFLICT(id) DO NOTHING", event
        )
        if sink.execute(
            "SELECT cents FROM effects WHERE id=?", (event[0],)
        ).fetchone() != (event[1],):
            raise ValueError("conflicting effect")


def exercise(*, corrupt=False, omit_event=False, conflict=False, skip_repair=False):
    with TemporaryDirectory() as folder:
        root = Path(folder)
        snapshot = root / "snapshot.db"
        copy = root / "secondary.db"
        recovered = root / "restored.db"
        with closing(sqlite3.connect(root / "source.db")) as src:
            src.executescript("""
            CREATE TABLE payments(id TEXT PRIMARY KEY,cents INTEGER NOT NULL,committed TEXT NOT NULL);
            CREATE TABLE outbox(id TEXT PRIMARY KEY,cents INTEGER NOT NULL);
            """)
            for row in ROWS[:2]:
                record(src, row)
            if omit_event:
                with src:
                    src.execute("DELETE FROM outbox WHERE id='p2'")
            with closing(sqlite3.connect(snapshot)) as dest:
                src.backup(dest)
            record(src, ROWS[2])
            journal = src.execute("SELECT * FROM payments ORDER BY id").fetchall()
        expected = sha256(snapshot.read_bytes()).digest()
        shutil.copyfile(snapshot, copy)
        if corrupt:
            copy.write_bytes(b"damaged")
        if sha256(copy.read_bytes()).digest() != expected:
            raise ValueError("copy checksum")
        with closing(
            sqlite3.connect(copy.as_uri() + "?mode=ro", uri=True)
        ) as backup, closing(sqlite3.connect(recovered)) as db:
            backup.backup(db)
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("integrity")
            rows = db.execute("SELECT * FROM payments ORDER BY id").fetchall()
            if rows != ROWS[:2]:
                raise ValueError("bad point")
            missing = [row for row in journal if row not in rows]
            if missing != [ROWS[2]]:
                raise ValueError("unexpected divergence")
            # Only this synthetic exercise has an authoritative journal and approved replay.
            if not skip_repair:
                for row in missing:
                    record(db, row)
            if db.execute("SELECT * FROM payments ORDER BY id").fetchall() != journal:
                raise ValueError("unreconciled")
            probe = ("probe", 1, "2026-10-19T12:24:00Z")
            if not record(db, probe) or record(db, probe):
                raise ValueError("retry")
        with closing(sqlite3.connect(recovered)) as db, closing(
            sqlite3.connect(root / "sink.db")
        ) as sink:
            events = db.execute("SELECT * FROM outbox ORDER BY id").fetchall()
            if events != [r[:2] for r in journal + [probe]]:
                raise ValueError("outbox mismatch")
            sink.execute(
                "CREATE TABLE effects(id TEXT PRIMARY KEY,cents INTEGER NOT NULL)"
            )
            deliver(sink, ("p1", 999 if conflict else 1000))
            for event in events + events:
                deliver(sink, event)
            if sink.execute("SELECT * FROM effects ORDER BY id").fetchall() != events:
                raise ValueError("bad effects")
        return dict(
            marker=rows[-1][2],
            missing_at_restore=[r[0] for r in missing],
            reconciled=True,
            payment_cents=sum(r[1] for r in journal),
            effects_including_probe=len(events),
        )


if __name__ == "__main__":
    print(exercise())
