# Chapter 076 — Python Database Connectivity and Connection Pooling Fundamentals

## Bind a parameter

```python
import sqlite3
from contextlib import closing
with closing(sqlite3.connect(":memory:")) as db:
    print(db.execute("SELECT length(?)", ("O'Neil",)).fetchone()[0])
```

Expected output is `6`.

The quote is part of the value. Try an empty string.

SQLite placeholders bind values separately from the SQL statement. ([1][doc-1]) The closing context manager calls close on exit. ([2][doc-2])

## Look up a title containing an apostrophe

The question mark holds a data value. The database driver handles quoting.

```python
from contextlib import closing
import sqlite3

with closing(sqlite3.connect(":memory:")) as db:
    db.execute("CREATE TABLE books(title TEXT)")
    title = "Ada's Atlas"
    db.execute("INSERT INTO books VALUES (?)", (title,))
    row = db.execute("SELECT title FROM books WHERE title = ?", (title,)).fetchone()
    print(row)
```

Expected output

```text
("Ada's Atlas",)
```

The comma makes a one-item tuple. Search for a missing title and expect `None`. In a pool, closing a borrowed connection typically returns it for reuse. Here closing destroys the temporary database.

The special database name :memory: opens an in-memory SQLite database. ([1][doc-1])

[Reference for this lesson](https://docs.sqlalchemy.org/en/20/core/pooling.html) · [Catalog project](catalog/README.md)

[Course directory](../README.md) · [Next example](../08-apis-networking-databases/077-python-postgresql-transactions-isolation-reliable-database-operations.md)

## Optional engineering extension

**Part 08 — APIs, Networking and Databases | Python 3.11+ | SRE/DBRE operations**

## Learning objectives
Explain Python DB-API 2.0 (PEP 249), PostgreSQL connectivity with psycopg 3, SQLAlchemy Engine and QueuePool, transaction boundaries, safe parameterized SQL, pool saturation, connect/read timeouts, retry safety, connection lifecycle, and incident response. Run the companion lab with built-in SQLite for deterministic offline testing, plus an **optional disposable PostgreSQL** integration profile.

## 1. Architecture
```text
API/worker -> bounded work admission -> SQLAlchemy Engine / QueuePool
  -> connection checkout (pool_timeout)
  -> psycopg driver (connect_timeout, TCP/TLS)
  -> PostgreSQL (statement_timeout, lock_timeout, idle_in_transaction_session_timeout)
  -> commit/rollback -> pool reset-on-return -> check-in
  -> safe metrics: pool wait, checked-out count, SQLSTATE, query duration
```
The local default profile uses SQLite for reproducible DB-API and transaction tests. SQLite differs from PostgreSQL in concurrency, isolation, SQLSTATE and pooling; do not interpret SQLite tests as proof of PostgreSQL production readiness.

SQLAlchemy documents SQLite-specific transaction behavior. ([3][doc-3]) A queue pool can limit the wait for a connection when capacity is exhausted. ([4][doc-4])

## 2. DB-API 2.0
PEP 249 defines `connect()`, connection objects, cursors, `execute()`, `fetchone()`, `fetchall()`, `commit()`, `rollback()`, exception classes and driver metadata such as `paramstyle` and `threadsafety`. Placeholder syntax varies by driver: psycopg uses `%s` for bound **values**, SQLite uses `?`, and SQLAlchemy `text()` uses named binds like `:patient_id`. Never concatenate user values into SQL. SQL identifiers cannot generally be bound as values; use allowlists or psycopg's `sql.Identifier`.

SQLite connections provide explicit commit and rollback methods. ([1][doc-1]) A DB-API driver declares its parameter marker style through paramstyle. ([5][doc-5])

Psycopg provides Identifier for composing SQL object names. ([6][doc-6])

## 3. psycopg 3
Install `psycopg[binary]` for local labs, or use the deployment-approved build in production. Connect with a trusted DSN and `connect_timeout`, then configure `statement_timeout`, `lock_timeout`, and idle-in-transaction timeout at role/database/session scope. Use `with psycopg.connect(...) as conn:` for transaction commit/rollback and connection cleanup; manage cursors with `with conn.cursor() as cur:`. Bind parameters using `cur.execute("SELECT ... WHERE id = %s", (id_value,))`. Use TLS verification such as `sslmode=verify-full` and an approved CA trust configuration for remote PostgreSQL.

A Psycopg connection can begin a transaction even for a SELECT. ([7][doc-7]) The libpq connection timeout applies separately to each host. ([8][doc-8])

The verify-full mode checks both the certificate chain and host name. ([9][doc-9]) Psycopg accepts query values separately from SQL text. ([10][doc-10])

## 4. SQLAlchemy Engine and pools
The Engine owns a dialect, connection management and pool. For a synchronous SQLAlchemy engine using `QueuePool`, pass the options to `create_engine(url, pool_size=5, max_overflow=2, pool_timeout=3, pool_pre_ping=True, pool_recycle=1800)`. The numbers are illustrative and time values are in seconds. The direct pool constructor takes a connection creator and uses `timeout`, `pre_ping` and `recycle` instead. With a positive pool size `N` and finite overflow `M >= 0`, one pool can check out up to `N + M` connections (seven here). Count all pools across processes, pods and overlapping rollout replicas when calculating total server load. `pool_pre_ping` detects stale connections at checkout but does not make an in-flight transaction safe to replay. `pool_recycle` limits connection age at checkout; it does not terminate an active long query. SQLAlchemy `engine.begin()` commits on success and rolls back on exception. `engine.connect()` does not imply automatic commit. A pool timeout means a connection could not be checked out within its budget; distinguish it from PostgreSQL connect timeout and SQL statement timeout.

The SQLite lab identifies a reading by both engine and service. Two engines can report the same service name. Bind both values on lookup to avoid ambiguous results. SQLite connection context managers handle transactions. Use `closing` to release the underlying DB-API connection.

An Engine.begin context can manage a transaction and connection together. ([11][doc-11]) QueuePool distinguishes the pool size from overflow capacity. ([4][doc-4])

create_engine configures a SQLAlchemy engine. ([12][doc-12])

## 5. Transactions and isolation
Transactions guarantee atomicity of grouped writes. Use explicit boundaries and keep them short; avoid network calls inside open transactions. Understand PostgreSQL READ COMMITTED, REPEATABLE READ and SERIALIZABLE, plus MVCC snapshots, deadlocks and serialization failures. A retryable SQLSTATE (`40001` serialization failure or `40P01` deadlock) may justify retrying the **entire transaction** with a bounded budget when its external side effects are safe. Never blindly retry a transaction after an ambiguous network failure; commit may have succeeded. Use idempotency keys and reconciliation.

At Read Committed each ordinary SELECT gets a fresh statement snapshot. ([13][doc-13])

## 6. SQL injection and secrets
Use driver bind parameters for values, allowlist schema/table names, apply least-privilege DB roles and separate read-only from writer identities. Never log connection strings with passwords, raw SQL containing PII, full query parameters or credentials. Load secrets from approved providers; rotate without exposing them to process listings. Use parameterized `text()` statements in SQLAlchemy.

## 7. Timeouts and reliability
Enforce budgets at several layers: client admission timeout, pool checkout timeout, driver connection timeout, PostgreSQL statement/lock timeout and overall request deadline. Align these with service SLOs and upstream budgets. A large pool is not a fix for a slow database; increasing connections can amplify lock contention and CPU pressure. Monitor `pg_stat_activity`, wait events, `pg_stat_statements` where enabled, locks, deadlocks and application pool utilization.

## 8. Production incident simulations
1. PostgreSQL max_connections exhausted by too many pods.
2. SQLAlchemy QueuePool timeout due to leaked checkout.
3. Database restart invalidates idle pooled connections.
4. Long transaction blocks VACUUM and causes bloat.
5. Lock wait exceeds `lock_timeout`.
6. Query exceeds `statement_timeout`.
7. Transaction deadlock (SQLSTATE 40P01).
8. Serialization conflict (40001).
9. Ambiguous commit after TCP reset; avoid blind replay.
10. SQL injection attempt against a patient identifier.
11. Wrong credentials or expired certificate.
12. DNS resolution and network timeout to RDS/Aurora.
13. Read replica lag makes a fresh read stale.
14. Connection pool multiplied across Kubernetes replicas.
15. Session state leaked between pooled connections.
16. Rolling deployment doubles connections temporarily.

The max_connections setting limits concurrent database connections. ([14][doc-14])

## 9. Troubleshooting
| Symptom | Diagnose | Action |
|---|---|---|
| QueuePool timeout | Checked-out/overflow count, request concurrency | Find leaks and slow transactions; bound admission |
| Too many connections | `pg_stat_activity`, replicas × pool | Reduce pools and excess workers |
| 40001/40P01 | SQLSTATE, transaction scope | Bounded retry of safe full transaction |
| Slow checkout | Pool saturation | Reduce query/transaction time |
| Stale connection | Restart/failover, network idle timeout | Pre-ping, recycle, reconnect safely |
| 28P01 | Authentication | Verify identity and rotate credential |
| 57014 | Statement cancelled | Optimize SQL, tune approved timeout |
| 55P03 | Lock not available | Inspect blockers, reduce lock duration |
| Connection refused | Listener, endpoint, network policy | Restore service path; avoid retry storm |

PostgreSQL uses SQLSTATE 40001 for serialization failure. ([15][doc-15])

## 10. Runbooks
**Pool exhaustion:** sum the capacity of every pool across workers and rollout replicas, active checkouts, slow queries, blocked transactions and DB connection ceiling. Restore a safe pool budget and rollback unapproved scaling.

**Transaction failures:** classify SQLSTATE, verify idempotency, retry entire safe transaction with bounded backoff; never repeat unknown committed external actions.

**Failover:** confirm new primary endpoint, DNS/TLS, stale pool invalidation, reconnect and transaction reconciliation before resuming writes.

**Security:** revoke exposed credentials, review audit logs, enforce least privilege and parameterization, validate TLS.

**Rollback:** restore previous pool, timeout and retry settings; rerun synthetic and approved PostgreSQL canaries, verify latency/error SLO and document change.

Retry a serialization failure by repeating the complete transaction logic. ([16][doc-16])

## 11. Companion lab and acceptance
[Chapter 076 — Database Connectivity, Pooling and Transactions SRE/DBRE Lab](labs/076-database-connectivity-pooling-transactions-sre-dbre-lab.md) contains complete executable Python, unit/integration tests, a SQLite default profile, optional PostgreSQL profile, fault injection, runbooks and a 100-point assessment. The PostgreSQL profile requires an explicit disposable database and is **not** run automatically.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [sqlite3 — DB-API 2.0 interface for SQLite databases][doc-1]
2. Python 3.12 — [contextlib — Utilities for with-statement contexts][doc-2]
3. SQLAlchemy — [SQLite — SQLAlchemy 2.0 Documentation][doc-3]
4. SQLAlchemy — [Connection Pooling — SQLAlchemy 2.0 Documentation][doc-4]
5. Python PEPs — [PEP 249 – Python Database API Specification v2.0][doc-5]
6. Psycopg — [sql – SQL string composition][doc-6]
7. Psycopg — [Transactions management][doc-7]
8. PostgreSQL 16 — [Database Connection Control Functions][doc-8]
9. PostgreSQL 16 — [SSL Support][doc-9]
10. Psycopg — [Passing parameters to SQL queries][doc-10]
11. SQLAlchemy — [Working with Engines and Connections — SQLAlchemy 2.0 Documentation][doc-11]
12. SQLAlchemy — [Engine Configuration — SQLAlchemy 2.0 Documentation][doc-12]
13. PostgreSQL 16 — [Transaction Isolation][doc-13]
14. PostgreSQL current — [Connections and Authentication][doc-14]
15. PostgreSQL 16 — [PostgreSQL: Documentation: 16: Appendix A. PostgreSQL Error Codes][doc-15]
16. PostgreSQL 16 — [Serialization Failure Handling][doc-16]

### Additional reading for the chapter and lab

17. PostgreSQL 16 — [Client Connection Defaults][doc-17]
18. SQLAlchemy — [Core Exceptions — SQLAlchemy 2.0 Documentation][doc-18]
19. Kubernetes — [The Kubernetes API][doc-19]
20. SQLite — [UPSERT][doc-20]
21. Python 3.12 — [unittest — Unit testing framework][doc-21]
22. Python 3.12 — [venv — Creation of virtual environments][doc-22]
23. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-23]
24. GitHub — [Secure use reference - GitHub Docs][doc-24]

[doc-1]: https://docs.python.org/3.12/library/sqlite3.html
[doc-2]: https://docs.python.org/3.12/library/contextlib.html
[doc-3]: https://docs.sqlalchemy.org/en/20/dialects/sqlite.html
[doc-4]: https://docs.sqlalchemy.org/en/20/core/pooling.html
[doc-5]: https://peps.python.org/pep-0249/
[doc-6]: https://www.psycopg.org/psycopg3/docs/api/sql.html
[doc-7]: https://www.psycopg.org/psycopg3/docs/basic/transactions.html
[doc-8]: https://www.postgresql.org/docs/16/libpq-connect.html
[doc-9]: https://www.postgresql.org/docs/16/libpq-ssl.html
[doc-10]: https://www.psycopg.org/psycopg3/docs/basic/params.html
[doc-11]: https://docs.sqlalchemy.org/en/20/core/connections.html
[doc-12]: https://docs.sqlalchemy.org/en/20/core/engines.html
[doc-13]: https://www.postgresql.org/docs/16/transaction-iso.html
[doc-14]: https://www.postgresql.org/docs/current/runtime-config-connection.html
[doc-15]: https://www.postgresql.org/docs/16/errcodes-appendix.html
[doc-16]: https://www.postgresql.org/docs/16/mvcc-serialization-failure-handling.html
[doc-17]: https://www.postgresql.org/docs/16/runtime-config-client.html
[doc-18]: https://docs.sqlalchemy.org/en/20/core/exceptions.html
[doc-19]: https://kubernetes.io/docs/concepts/overview/kubernetes-api/
[doc-20]: https://www.sqlite.org/lang_upsert.html
[doc-21]: https://docs.python.org/3.12/library/unittest.html
[doc-22]: https://docs.python.org/3.12/library/venv.html
[doc-23]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-24]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 075](075-python-socket-programming-dns-network-troubleshooting.md) · [Part 8 directory](../README.md#part-8) · [Next · 077](077-python-postgresql-transactions-isolation-reliable-database-operations.md)
