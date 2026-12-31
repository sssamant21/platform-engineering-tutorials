"""Local single-store model. SQLite serializes authority changes and writes."""

import sqlite3
from contextlib import closing


def initialize(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
        CREATE TABLE authority (id INTEGER PRIMARY KEY CHECK(id=1),
          owner TEXT CHECK(owner IN ('east','west','none')), epoch INTEGER NOT NULL,
          pending TEXT NOT NULL);
        INSERT INTO authority VALUES (1,'east',1,'none');
        CREATE TABLE ledger (request TEXT PRIMARY KEY, owner TEXT, epoch INTEGER);
        """)


def transition(path, owner, epoch, action):
    """A comparison and the state change happen in one conditional SQL update."""
    if (
        owner not in ("east", "west")
        or type(epoch) is not int
        or not 1 <= epoch < 2**63
        or (action == "fence" and epoch == 2**63 - 1)
    ):
        return False
    if action == "fence":
        sql = """UPDATE authority SET owner='none',pending=?,epoch=epoch+1
               WHERE owner=? AND epoch=? AND pending='none'"""
        args = ("west" if owner == "east" else "east", owner, epoch)
    elif action == "promote":
        sql = """UPDATE authority SET owner=?,pending='none'
               WHERE owner='none' AND pending=? AND epoch=?"""
        args = (owner, owner, epoch)
    else:
        return False
    with closing(sqlite3.connect(path)) as db, db:
        return db.execute(sql, args).rowcount == 1


def write(path, owner, epoch, request):
    if (
        owner not in ("east", "west")
        or type(epoch) is not int
        or not 1 <= epoch < 2**63
        or type(request) is not str
        or not request.strip()
    ):
        return False
    with closing(sqlite3.connect(path)) as db, db:
        return (
            db.execute(
                """INSERT INTO ledger(request,owner,epoch)
        SELECT ?,owner,epoch FROM authority WHERE owner=? AND epoch=?
        ON CONFLICT(request) DO NOTHING""",
                (request, owner, epoch),
            ).rowcount
            == 1
        )


def ledger(path):
    with closing(sqlite3.connect(path)) as db:
        return db.execute(
            "SELECT request,owner,epoch FROM ledger ORDER BY rowid"
        ).fetchall()


def demonstrate(path):
    initialize(path)
    events = []

    def expect(ok, label):
        if not ok:
            raise ValueError("authority invariant")
        events.append(label)

    expect(write(path, "east", 1, "order-1"), "east-1 committed")
    expect(transition(path, "east", 1, "fence"), "east fenced")
    expect(
        not write(path, "east", 1, "stale") and not write(path, "west", 2, "early"),
        "both rejected during handoff",
    )
    expect(transition(path, "west", 2, "promote"), "west-2 promoted")
    expect(not write(path, "east", 1, "cached-route"), "stale route rejected")
    expect(write(path, "west", 2, "order-2"), "west-2 committed")
    expect(not write(path, "west", 2, "order-1"), "duplicate rejected")
    # The shared ledger stands in for a completed reconciliation.
    expect(
        ledger(path) == [("order-1", "east", 1), ("order-2", "west", 2)],
        "ledger verified",
    )
    expect(transition(path, "west", 2, "fence"), "west fenced")
    expect(transition(path, "east", 3, "promote"), "east-3 promoted")
    expect(
        not write(path, "east", 1, "old-session")
        and not write(path, "west", 2, "delayed"),
        "both stale generations rejected",
    )
    expect(write(path, "east", 3, "order-3"), "east-3 committed")
    return dict(events=events, ledger=ledger(path))
