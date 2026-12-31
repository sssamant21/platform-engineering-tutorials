"""Independent synthetic billed-cost exercise. Never join to the amortized ledger."""

from contextlib import closing
from pathlib import Path
import sqlite3
from billing_gate import read, micros

ROOT = Path(__file__).parent / "fixtures"
KINDS = {"usage": 1, "fee": 1, "tax": 1, "credit": -1, "refund": -1}


def reconcile(report):
    if (
        not isinstance(report, dict)
        or set(report)
        != {"account", "month", "currency", "basis", "lines", "invoice_usd"}
        or (report["account"], report["month"], report["currency"], report["basis"])
        != ("aws-lab", "2026-10", "USD", "billed")
    ):
        raise ValueError("invalid invoice scope")
    rows = report["lines"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("no lines")
    seen = set()
    items = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"id", "kind", "magnitude_usd"}:
            raise ValueError("invalid line")
        key, kind = row["id"], row["kind"]
        if (
            not isinstance(key, str)
            or not key
            or key != key.strip()
            or key in seen
            or not isinstance(kind, str)
            or kind not in KINDS
        ):
            raise ValueError("invalid ID or kind")
        seen.add(key)
        items.append((key, kind, KINDS[kind] * micros(row["magnitude_usd"])))
    if sum(abs(x[2]) for x in items) > 2**63 - 1:
        raise ValueError("SQL range exceeded")
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE lines(id TEXT PRIMARY KEY, kind TEXT, amount INTEGER)")
        db.executemany("INSERT INTO lines VALUES(?,?,?)", items)
        grouped = dict(db.execute("SELECT kind,SUM(amount) FROM lines GROUP BY kind"))
    net = sum(grouped.values())
    if net != micros(report["invoice_usd"]):
        raise ValueError("invoice variance")
    return grouped, net


if __name__ == "__main__":
    print(
        "Billed components and total in microdollars",
        reconcile(read(ROOT / "invoice.json")),
    )
