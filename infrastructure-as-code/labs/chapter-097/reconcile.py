"""Fail-closed reconciliation: integer cents, no missing pools or double charges."""


def reconcile(result):
    if (
        not isinstance(result, dict)
        or type(result.get("source_cents")) is not int
        or result["source_cents"] < 0
    ):
        return ["source invalid"]
    ledger = result.get("ledger_cents")
    if (
        not isinstance(ledger, dict)
        or not ledger
        or any(
            not isinstance(k, str) or not k or type(v) is not int or v < 0
            for k, v in ledger.items()
        )
    ):
        return ["ledger invalid"]
    if (
        type(result.get("allocated_cents")) is not int
        or type(result.get("unallocated_cents")) is not int
    ):
        return ["totals invalid"]
    allocated = sum(v for k, v in ledger.items() if k != "__unallocated__")
    unallocated = ledger.get("__unallocated__", 0)
    errors = []
    if (
        allocated != result["allocated_cents"]
        or unallocated != result["unallocated_cents"]
    ):
        errors.append("subtotals mismatch")
    if allocated + unallocated != result["source_cents"]:
        errors.append("reconciliation residual")
    return errors


def audit(doc, policy, result):
    """Verify every recipient against an independent SQL calculation."""
    from ledger_gate import validate
    import sqlite3
    from contextlib import closing

    errors = validate(doc, policy) or reconcile(result)
    if errors:
        return errors
    if set(result) != {
        "entries",
        "source_cents",
        "allocated_cents",
        "unallocated_cents",
        "ledger_cents",
    } or not isinstance(result["entries"], dict):
        return ["entries missing"]
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(
            "CREATE TABLE pool(line TEXT, team TEXT, cents INTEGER, weight INTEGER, PRIMARY KEY(line,team))"
        )
        for row in doc["records"]:
            weights = row["weights"] or {
                (
                    "__unallocated__"
                    if row["kind"] == "unallocated"
                    else row["tags"]["cost_center"]
                ): 1
            }
            db.executemany(
                "INSERT INTO pool VALUES(?,?,?,?)",
                [(row["line_id"], key, row["cents"], v) for key, v in weights.items()],
            )
        query = """
        WITH inputs AS (
          SELECT *, sum(weight) OVER (PARTITION BY line) AS denom FROM pool
        ), shares AS (
          SELECT *, cents*weight/denom AS floor_cents, cents*weight%denom AS rem FROM inputs
        ), ranked AS (
          SELECT *, row_number() OVER (PARTITION BY line ORDER BY rem DESC, team) AS pos,
                 cents-sum(floor_cents) OVER (PARTITION BY line) AS extra FROM shares
        )
        SELECT line,team,floor_cents+(pos<=extra) FROM ranked
        """
        expected = {}
        totals = {}
        for line, team, n in db.execute(query):
            expected.setdefault(line, {})[team] = n
            totals[team] = totals.get(team, 0) + n
    for shares in result["entries"].values():
        if not isinstance(shares, dict) or any(
            type(v) is not int or v < 0 for v in shares.values()
        ):
            return ["invalid posting"]
    if result["entries"] != expected or result["ledger_cents"] != totals:
        return ["allocation mismatch"]
    if result["source_cents"] != sum(r["cents"] for r in doc["records"]):
        return ["source mismatch"]
    return []
