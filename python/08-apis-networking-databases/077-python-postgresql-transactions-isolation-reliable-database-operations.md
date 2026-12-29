# Chapter 077 — Python PostgreSQL Transactions, Isolation and Reliable Database Operations

## Undo a change

```python
import sqlite3
from contextlib import closing
with closing(sqlite3.connect(":memory:")) as db:
    db.execute("CREATE TABLE scores(n INTEGER)")
    db.execute("BEGIN")
    db.execute("INSERT INTO scores VALUES (7)")
    db.rollback()
    print(db.execute("SELECT count(*) FROM scores").fetchone()[0])
```

Expected output is `0`.

Compare commit. This illustrates rollback locally and leaves PostgreSQL isolation for the lab.

A rollback discards pending changes in an open transaction. ([1][doc-1])

## Undo a partially completed batch

The second insert repeats a unique ID. Let the error leave the transaction block before catching it.

```python
import sqlite3
from contextlib import closing

with closing(sqlite3.connect(":memory:")) as db:
    db.execute("CREATE TABLE books(id INTEGER PRIMARY KEY)")
    try:
        with db:
            db.executemany("INSERT INTO books VALUES (?)", [(1,), (1,)])
    except sqlite3.IntegrityError:
        print("Batch cancelled")
    print(db.execute("SELECT count(*) FROM books").fetchone()[0])
```

Expected output

```text
Batch cancelled
0
```

Change the second ID to 2 and only the count prints. SQLite demonstrates rollback here. PostgreSQL has different concurrency rules. The lab reserves a request ID within the same transaction as both balance updates.

SQLite permits only one simultaneous write transaction. ([2][doc-2])

[Reference for this lesson](https://www.postgresql.org/docs/current/transaction-iso.html) · [Catalog project](catalog/README.md)

[Course directory](../README.md) · [Next example](../08-apis-networking-databases/078-python-database-query-performance-batching-streaming-results.md)

## Optional engineering extension

**Part 08 — APIs, Networking and Databases | Python 3.11+ | psycopg 3 | SRE/DBRE**

## Objectives
Implement safe PostgreSQL transactions in Python using psycopg 3, understand MVCC and isolation levels, use savepoints, diagnose locks and deadlocks, handle SQLSTATE 40001 and 40P01, design idempotent retries, and operate database workloads safely during failover and contention.

## Architecture
```text
Python worker -> psycopg 3 connection -> explicit transaction
  -> parameterized SQL -> PostgreSQL MVCC snapshots and row locks
  -> COMMIT or ROLLBACK
  -> SQLSTATE classification -> bounded whole-transaction retry (only if safe)
  -> idempotency ledger + reconciliation for ambiguous commits
```

## 1. Transaction semantics
A transaction groups changes into an atomic unit. PostgreSQL provides atomicity, consistency, isolation and durability subject to configured durability and replication semantics. A successful COMMIT confirms the server accepted the transaction; a client-side network error during COMMIT can leave the outcome **unknown**. Never blindly repeat an externally visible write after an ambiguous outcome. Use a stable idempotency key and query the authoritative database before replay.

With psycopg 3, `with psycopg.connect(dsn) as conn:` manages commit/rollback and closes the connection. Explicit `with conn.transaction():` creates a transaction or savepoint according to connection state; avoid mixing implicit transactions and explicit transaction blocks unintentionally. psycopg defaults to non-autocommit, so even SELECT can start a transaction. Keep transactions short and close idle-in-transaction sessions.

A Psycopg connection can begin a transaction even for a SELECT. ([3][doc-3]) ROLLBACK discards changes in the current transaction. ([4][doc-4])

## 2. MVCC
PostgreSQL Multi-Version Concurrency Control lets readers observe consistent row versions while writers create new versions. Visibility depends on snapshots and isolation level. Long-lived snapshots delay cleanup of dead tuples, increasing bloat and vacuum pressure. Monitor `pg_stat_activity.xact_start`, `backend_xmin`, wait events and autovacuum. A row version visible to one transaction may not be visible to another.

## 3. Isolation levels
| Isolation | Snapshot/behavior | Operational risk |
|---|---|---|
| READ COMMITTED | New snapshot per statement | Nonrepeatable reads; application must handle concurrent changes |
| REPEATABLE READ | Stable transaction snapshot | Serialization failures can occur under conflicting updates |
| SERIALIZABLE | Serializable Snapshot Isolation | SQLSTATE 40001; retry complete safe transaction |
| READ UNCOMMITTED | Treated as READ COMMITTED by PostgreSQL | No dirty reads despite name |

Isolation is not a substitute for uniqueness constraints, conditional updates or application idempotency. PostgreSQL's REPEATABLE READ prevents phantoms within the transaction snapshot, unlike some generic SQL descriptions.

SET TRANSACTION can specify a transaction isolation level. ([5][doc-5])

## 4. Locks and deadlocks
`SELECT ... FOR UPDATE` obtains row locks. Two transactions locking resources in opposite order can deadlock; PostgreSQL detects a cycle and aborts one transaction with SQLSTATE `40P01`. Use a consistent lock order, short transactions and targeted indexes. `lock_timeout` bounds waiting for locks; `statement_timeout` bounds statement execution. Do not kill sessions without operational authorization.

PostgreSQL breaks a deadlock by aborting a transaction. ([6][doc-6]) The statement timeout limits how long a statement can run. ([7][doc-7])

Deadlock timeout controls the delay before a deadlock check. ([8][doc-8])

## 5. Savepoints
`SAVEPOINT name`, `ROLLBACK TO SAVEPOINT name`, and `RELEASE SAVEPOINT name` allow a transaction to recover from a local error without aborting all prior work. psycopg's nested `conn.transaction()` can manage savepoints. Savepoints do not commit independently; an outer rollback still undoes all changes.

A savepoint permits rolling back part of a transaction. ([9][doc-9])

## 6. Safe retries
Retry the **entire transaction**, not just the last failed statement, for retryable `40001` and `40P01`. Use a small attempt cap, jitter, deadline and metrics. Do not retry arbitrary `OperationalError` or unknown commit outcomes. Keep non-database side effects (emails, Kafka publishes, HTTP calls) outside retried blocks or use transactional outbox patterns. Preserve stable idempotency keys across retries. SQLSTATE `23505` unique violations are usually business conflicts, not automatically retryable.

## 7. psycopg 3 patterns
```python
import psycopg
from psycopg import IsolationLevel
from psycopg.rows import dict_row

def locked_balance(test_dsn, account_id):
    with psycopg.connect(test_dsn, connect_timeout=3, row_factory=dict_row) as conn:
        conn.isolation_level = IsolationLevel.READ_COMMITTED
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("SELECT balance FROM ch077_lab.account WHERE id = %s FOR UPDATE", (account_id,))
                row = cur.fetchone()
                if row is None:
                    raise ValueError("account missing")
                return row["balance"]
```
This helper assumes the lab schema exists. The row lock ends when its transaction finishes. Put any dependent write inside that transaction. For practice, use a disposable test database and configure TLS verification and scoped credentials. Avoid changing isolation level while a transaction is active.

Under Read Committed, two SELECT statements in one transaction can see different committed balances. The revised test commits a change on another connection between reads. Under Repeatable Read, the second query keeps the original snapshot. A serialization failure may occur at commit, so the retry boundary must include transaction exit.

At Read Committed each ordinary SELECT gets a fresh statement snapshot. ([10][doc-10])

## 8. PostgreSQL production observability
Inspect `pg_stat_activity`, `pg_locks`, `pg_stat_database.deadlocks`, `pg_stat_statements` where installed, transaction age and `pg_blocking_pids(pid)`. Track SQLSTATE classes, retry attempts, lock wait duration, serialization failures, connection utilization and idempotency conflicts without exposing parameters or PII. Never log raw DSNs or customer identifiers.

The pg_locks view reports held and requested locks. ([11][doc-11]) The pg_stat_statements extension groups statistics for normalized statements. ([12][doc-12])

## 9. Production incident simulations
1. Concurrent updates to the same account.
2. READ COMMITTED sees a changed value on a later statement.
3. REPEATABLE READ retains snapshot across statements.
4. SERIALIZABLE conflict raises 40001.
5. Opposite lock ordering produces 40P01.
6. Nested savepoint recovers from a unique violation.
7. Outer rollback undoes released savepoint changes.
8. Long transaction blocks vacuum cleanup.
9. Lock timeout aborts a blocked statement.
10. Statement timeout cancels slow SQL.
11. Network loss during COMMIT causes ambiguous outcome.
12. Duplicate request is safely deduplicated by idempotency key.
13. Nonretryable 23505 is classified correctly.
14. Failover disconnects an in-flight transaction.
15. Retry storm overloads the primary.
16. Transactional outbox prevents duplicate Kafka side effects.
17. Connection pool holds idle-in-transaction sessions.
18. Replica lag causes stale reads after a write.

## 10. Troubleshooting matrix
| Symptom | SQLSTATE/Signal | Response |
|---|---|---|
| Serialization conflict | 40001 | Retry whole safe transaction with bounded jitter |
| Deadlock | 40P01 | Enforce lock order; bounded whole-transaction retry |
| Unique violation | 23505 | Resolve business/idempotency conflict |
| Lock unavailable | 55P03 (lock timeout or NOWAIT) | Inspect blockers, shorten transactions |
| Statement timeout | 57014 | Optimize query or approved budget |
| Connection failure | 08xxx | Determine commit outcome before replay |
| Idle in transaction | `pg_stat_activity` | Close transactions, set session timeouts |
| Bloat and vacuum lag | Long `backend_xmin` | Investigate long snapshots and vacuum |

The pg_stat_activity view exposes current backend activity. ([13][doc-13]) PostgreSQL uses SQLSTATE 40001 for serialization failure. ([14][doc-14])

## 11. Runbooks
**Deadlock storm:** capture SQLSTATE, identify conflicting statements and lock order, limit retries, inspect `pg_locks` and deploy consistent lock ordering.

**Serialization failures:** verify isolation and retry eligibility, cap whole-transaction attempts, reduce contention and confirm no external side effects.

**Ambiguous COMMIT:** stop blind replay, query idempotency ledger on primary, reconcile transaction outcome and record evidence.

**Long transaction:** inspect `xact_start`, blockers and backend state; coordinate termination only through approved incident/change procedure.

**Failover:** validate new primary, TLS and connection pool health; reconcile uncertain writes and resume through canary operations.

**Rollback:** restore approved isolation, retry and timeout policies, rerun tests and production canaries, verify SLO and record change approval.

Retry a serialization failure by repeating the complete transaction logic. ([15][doc-15])

## 12. Lab
[Chapter 077 — PostgreSQL Transactions, Isolation and Reliability SRE/DBRE Lab](labs/077-postgresql-transactions-isolation-reliability-sre-dbre-lab.md) contains complete psycopg 3 source, an explicitly gated disposable PostgreSQL test profile, automated integration tests, fault injection, runbooks and a 100-point assessment. PostgreSQL is required for the live integration tests; they are not represented as SQLite-equivalent.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [sqlite3 — DB-API 2.0 interface for SQLite databases][doc-1]
2. SQLite — [Transaction][doc-2]
3. Psycopg — [Transactions management][doc-3]
4. PostgreSQL 16 — [Transactions][doc-4]
5. PostgreSQL 16 — [PostgreSQL: Documentation: 16: SET TRANSACTION][doc-5]
6. PostgreSQL 16 — [Explicit Locking][doc-6]
7. PostgreSQL 16 — [Client Connection Defaults][doc-7]
8. PostgreSQL 16 — [Lock Management][doc-8]
9. PostgreSQL 16 — [PostgreSQL: Documentation: 16: SAVEPOINT][doc-9]
10. PostgreSQL 16 — [Transaction Isolation][doc-10]
11. PostgreSQL 16 — [pg\_locks][doc-11]
12. PostgreSQL 16 — [PostgreSQL: Documentation: 16: F.32. pg\_stat\_statements — track statistics of SQL planning and execution][doc-12]
13. PostgreSQL 16 — [The Cumulative Statistics System][doc-13]
14. PostgreSQL 16 — [PostgreSQL: Documentation: 16: Appendix A. PostgreSQL Error Codes][doc-14]
15. PostgreSQL 16 — [Serialization Failure Handling][doc-15]

### Additional reading for the chapter and lab

16. Psycopg — [Passing parameters to SQL queries][doc-16]
17. PostgreSQL 16 — [System Information Functions and Operators][doc-17]
18. Apache Kafka 4.1 — [Design][doc-18]
19. PostgreSQL 16 — [PostgreSQL: Documentation: 16: INSERT][doc-19]
20. PostgreSQL current — [Transaction Isolation][doc-20]
21. PostgreSQL 16 — [PostgreSQL: Documentation: 16: TRUNCATE][doc-21]
22. PostgreSQL 16 — [PostgreSQL: Documentation: 16: DROP SCHEMA][doc-22]
23. PostgreSQL 16 — [Database Connection Control Functions][doc-23]
24. PostgreSQL 16 — [Numeric Types][doc-24]
25. Python 3.12 — [concurrent.futures — Launching parallel tasks][doc-25]
26. Python 3.12 — [unittest — Unit testing framework][doc-26]
27. PostgreSQL 16 — [SSL Support][doc-27]
28. Python 3.12 — [venv — Creation of virtual environments][doc-28]
29. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-29]
30. GitHub — [Secure use reference - GitHub Docs][doc-30]

[doc-1]: https://docs.python.org/3.12/library/sqlite3.html
[doc-2]: https://www.sqlite.org/lang_transaction.html
[doc-3]: https://www.psycopg.org/psycopg3/docs/basic/transactions.html
[doc-4]: https://www.postgresql.org/docs/16/tutorial-transactions.html
[doc-5]: https://www.postgresql.org/docs/16/sql-set-transaction.html
[doc-6]: https://www.postgresql.org/docs/16/explicit-locking.html
[doc-7]: https://www.postgresql.org/docs/16/runtime-config-client.html
[doc-8]: https://www.postgresql.org/docs/16/runtime-config-locks.html
[doc-9]: https://www.postgresql.org/docs/16/sql-savepoint.html
[doc-10]: https://www.postgresql.org/docs/16/transaction-iso.html
[doc-11]: https://www.postgresql.org/docs/16/view-pg-locks.html
[doc-12]: https://www.postgresql.org/docs/16/pgstatstatements.html
[doc-13]: https://www.postgresql.org/docs/16/monitoring-stats.html
[doc-14]: https://www.postgresql.org/docs/16/errcodes-appendix.html
[doc-15]: https://www.postgresql.org/docs/16/mvcc-serialization-failure-handling.html
[doc-16]: https://www.psycopg.org/psycopg3/docs/basic/params.html
[doc-17]: https://www.postgresql.org/docs/16/functions-info.html
[doc-18]: https://kafka.apache.org/41/design/design/
[doc-19]: https://www.postgresql.org/docs/16/sql-insert.html
[doc-20]: https://www.postgresql.org/docs/current/transaction-iso.html
[doc-21]: https://www.postgresql.org/docs/16/sql-truncate.html
[doc-22]: https://www.postgresql.org/docs/16/sql-dropschema.html
[doc-23]: https://www.postgresql.org/docs/16/libpq-connect.html
[doc-24]: https://www.postgresql.org/docs/16/datatype-numeric.html
[doc-25]: https://docs.python.org/3.12/library/concurrent.futures.html
[doc-26]: https://docs.python.org/3.12/library/unittest.html
[doc-27]: https://www.postgresql.org/docs/16/libpq-ssl.html
[doc-28]: https://docs.python.org/3.12/library/venv.html
[doc-29]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-30]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 076](076-python-database-connectivity-connection-pooling-fundamentals.md) · [Part 8 directory](../README.md#part-8) · [Next · 078](078-python-database-query-performance-batching-streaming-results.md)
