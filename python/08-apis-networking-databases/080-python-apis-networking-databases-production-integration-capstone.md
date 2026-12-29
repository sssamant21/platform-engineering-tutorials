# Chapter 080 — Python APIs, Networking and Databases Production Integration Capstone

## Import a catalog

```python
import json, sqlite3
from contextlib import closing
items = json.loads('[{"title":"Atlas"},{"title":"Poems"}]')
with closing(sqlite3.connect(":memory:")) as db:
    db.execute("CREATE TABLE books(title TEXT UNIQUE)")
    with db:
        db.executemany("INSERT INTO books VALUES (?)", [(b["title"],) for b in items])
    print(db.execute("SELECT count(*) FROM books").fetchone()[0])
```

Expected output is `2`.

Try a duplicate title. Catch IntegrityError outside the transaction and confirm the batch rolls back.

The executemany method repeats a DML statement for each parameter set. ([1][doc-1]) json.loads decodes a JSON document into Python values. ([2][doc-2])

## Recognize a replay

Two downloads can describe the same book. Use a stable ID so equal titles on different books remain possible.

```python
books = {}
for number, title in [(1, "Atlas"), (1, "Atlas"), (2, "Atlas")]:
    if number in books and books[number] != title:
        raise ValueError("Conflicting title")
    books[number] = title
print(len(books))
```

Expected output

```text
2
```

Change only the second title to Poems. The same ID now has conflicting data. [Try the local catalog](catalog/README.md) to retrieve two HTTP pages, save them twice and check rollback in SQLite.

[Reference for this lesson](https://docs.python.org/3.12/library/sqlite3.html) · [Catalog project](catalog/README.md)

[Course directory](../README.md) · [Choose a specialization](../README.md#part-9) · [Next example](../09-devops-sre-automation/081-python-infrastructure-automation-cli-design-operational-workflows.md)

## Optional engineering extension

**Part 08 — APIs, Networking and Databases | Chapter 080 of 120 | SRE/DBRE Capstone**

## Mission
Build a reliable ingestion service that collects operational metrics from a secured HTTP endpoint, concurrently polls multiple services with bounded concurrency, validates and deduplicates observations, persists them through SQLAlchemy transactions, and exposes an auditable checkpoint. Rehearse PostgreSQL connectivity with psycopg 3, version the schema with Alembic, export results in bounded batches, instrument failures and recover safely from partial outages.

**Production acceptance is not the same as publishing code.** The companion lab supplies an executable SQLite default profile with loopback HTTP fixtures and optional disposable PostgreSQL integration. External production endpoints and databases are never contacted by default.

## Architecture and data flow
```text
          approved configuration / secret manager
                          |
asyncio task group -> bounded semaphore -> httpx.AsyncClient
                          | TLS verify / Authorization bearer
                          | per-attempt timeout + retry budget
                    JSON validation
                          |
               deterministic idempotency key
                          |
          SQLAlchemy Engine + bounded QueuePool
                          |
          Alembic-managed observation table
                          |
              transactional UPSERT/insert
                          |
        PostgreSQL via psycopg 3 (optional)
                          |
       paginated exports / observability / SLOs
```

## Learning outcomes
1. Separate transport errors from HTTP 429/5xx and permanent 4xx failures.
2. Use `asyncio.Semaphore` and `httpx.AsyncClient` without unbounded fan-out.
3. Keep bearer tokens out of logs and require TLS verification for remote endpoints.
4. Apply JSON schema-like validation before SQL writes.
5. Calculate stable idempotency keys across retries; never assume a timeout means no commit.
6. Use SQLAlchemy transactions, bind parameters and explicit connection pool limits.
7. Version the schema with Alembic; test upgrade and downgrade on disposable data.
8. Compare SQLite smoke behavior with PostgreSQL/psycopg 3 semantics.
9. Export records in bounded chunks and plan server-side PostgreSQL cursors for larger datasets.
10. Emit structured operational metrics without leaking secrets or payloads.
11. Diagnose DNS, TLS, connection, pool, lock, statement and job deadline failures separately.
12. Produce an operational acceptance score and rollback decision.

## 1. HTTP client and concurrency
Use one reusable `httpx.AsyncClient` per batch, with explicit connect/read/write/pool timeouts and finite connection limits. `asyncio.Semaphore` caps in-flight requests. Retry only transient transport failures and explicit 429/502/503/504 responses, with bounded exponential backoff and a small jitter. Respect `Retry-After` only after validating it and enforcing a maximum wait; do not allow arbitrary server delays to exceed the job deadline. An HTTP 401/403 is an authentication/authorization incident, not a retry signal. For production, integrate circuit breaking and a bounded input queue.

The lab uses a task group and a semaphore, fixed exponential delays and phase timeouts. It has no overall job deadline or jitter. A worker reports expected HTTP and validation failures as outcomes. An unexpected error cancels sibling tasks, but individual writes already committed remain visible. Synchronous SQL can stall the event loop.

An asyncio semaphore limits concurrent acquisitions. ([3][doc-3]) An HTTPX AsyncClient can reuse connections across requests. ([4][doc-4])

A pool timeout limits the wait for an available connection. ([5][doc-5]) HTTPX can bound its connection pool with max_connections. ([6][doc-6])

## 2. Secure networking
The executable fixture is restricted to `http://127.0.0.1` on ephemeral ports and uses a synthetic bearer token. Production requires `https://`, certificate-chain and hostname verification, approved CA roots, secret rotation, egress allowlists, DNS controls, audit logging and network policy. Do not use `verify=False` or log authorization headers. A valid TLS handshake does not prove application identity or authorization.

A bearer token can be sent in the Authorization header. ([7][doc-7]) A TLS client checks the presented service identity against its reference identity. ([8][doc-8])

## 3. Database and transactions
The default integration uses SQLite with SQLAlchemy `QueuePool` for deterministic local tests. Production PostgreSQL uses the `postgresql+psycopg` dialect with finite `pool_size`, `max_overflow`, `pool_timeout`, `pool_pre_ping` and `connect_timeout`. Budget total connections as replicas × processes × (pool_size + max_overflow), including rollout overlap. The lab attempts an insert in one transaction. After a uniqueness failure it reads the existing payload on a new checkout. This assumes immutable rows that remain present during reconciliation. Prefer PostgreSQL `INSERT ... ON CONFLICT` for atomic deduplication under concurrency; an application-level SELECT-then-INSERT is race-prone. Retry SQLSTATE 40001/40P01 only by replaying the entire safe transaction with a bounded budget; reconcile ambiguous commits.

QueuePool distinguishes the pool size from overflow capacity. ([9][doc-9]) ON CONFLICT can update an existing row instead of raising a uniqueness error. ([10][doc-10])

Retry a serialization failure by repeating the complete transaction logic. ([11][doc-11])

## 4. Schema lifecycle
Use Alembic `revision`, `upgrade`, `current` and `downgrade` on a disposable database. Apply expand–backfill–cutover–contract across releases. Treat autogenerated diffs as drafts requiring review. A downgrade that drops a table destroys data and must never be used as a default production rollback. Concurrent migration runners must be prevented by deployment orchestration.

An Alembic revision can define downgrade steps. ([12][doc-12]) Alembic upgrades can target a specific revision. ([13][doc-13])

## 5. Batching and streaming
Ingest small, bounded groups with clear commit boundaries. The capstone's default export iterates ordered rows with a fixed `LIMIT` and keyset cursor; this avoids unbounded `fetchall`. For large PostgreSQL reports, named server-side psycopg cursors allow incremental fetching but hold a transaction snapshot; bound cursor lifetime and consider checkpointed keyset pagination for long jobs. `COPY` can improve bulk load throughput but requires WAL/replication monitoring and reconciliation.

The export starts a new read for each page. A new row with a key behind the cursor may be missed, while a later key can appear during the same export. Use a consistent snapshot when the report must represent one point in time.

Server-side cursors let clients fetch results in batches. ([14][doc-14])

## 6. Observability and SLOs
Collect counters for attempted/succeeded/failed polls, HTTP status classes, retries, validation failures, database write outcomes and duplicates. Record request duration, pool checkout wait, SQL latency, batch size, transaction age and backlog. Correlate with PostgreSQL `pg_stat_activity`, lock waits, WAL/replica lag and application logs. Never log token values, raw credentials or PII. Suggested acceptance targets are **exercise targets**, not universally appropriate production SLOs: 100% idempotent replay, zero secrets in logs, zero unbounded queues, successful controlled rollback, and all mandatory tests passing.

The pg_stat_activity view exposes current backend activity. ([15][doc-15]) Conflicting lock modes can make transactions wait. ([16][doc-16])

## 7. Failure matrix
| Failure | Signal | Containment |
|---|---|---|
| DNS resolution | `gaierror` / transport exception | Verify resolver; bounded retry only |
| TLS certificate | verification error | Restore trust/hostname; never bypass |
| HTTP 429 | rate limited | bounded retry/backoff |
| HTTP 503 | upstream outage | shed load, cap retries |
| HTTP 401 | token invalid | rotate credentials; no retry storm |
| Bad JSON | decode/validation failure | quarantine/reject payload |
| Duplicate event | unique constraint | idempotent no-op |
| Pool exhausted | SQLAlchemy QueuePool timeout | bound workers, inspect leaked connections |
| PostgreSQL 40001 | serialization conflict | whole safe transaction retry |
| PostgreSQL 40P01 | deadlock | lock order, bounded retry |
| COMMIT response lost | ambiguous outcome | reconcile by event key |
| Migration blocked | `pg_locks` wait | stop runners, inspect blockers |
| Replica lag | replay delay | throttle ingest/COPY |
| Memory growth | unbounded result materialization | keyset/stream batches |

A unique constraint restricts duplicate key values. ([17][doc-17]) PostgreSQL uses SQLSTATE 40001 for serialization failure. ([18][doc-18])

Idempotence concerns the intended server effect of repeated requests. ([19][doc-19])

## 8. Production incident game days
1. 429 throttling and recovery.
2. 503 temporary outage.
3. Persistent 503 exhausts retry budget.
4. 401 invalid token fails fast.
5. Malformed JSON rejected.
6. Oversized HTTP response rejected.
7. Client timeout and cancellation.
8. DNS/TLS failure diagnosis.
9. Duplicate observation replay.
10. Conflicting duplicate key payload.
11. Database pool checkout exhaustion.
12. Database restart/stale connection.
13. PostgreSQL 40001 retry design.
14. Deadlock and lock ordering.
15. Ambiguous commit reconciliation.
16. Schema expansion while old code runs.
17. Alembic downgrade data-loss review.
18. Large export with bounded memory.
19. COPY/WAL pressure and replica lag.
20. Credential exposure and rotation.
21. Rolling deployment doubles DB connections.
22. Backfill throttling and rollback.

An asyncio timeout context converts its cancellation into TimeoutError outside the context. ([20][doc-20]) Invalid JSON can raise JSONDecodeError. ([2][doc-2])

## 9. Operational runbooks
**API degradation:** inspect HTTP error classes and concurrency, confirm upstream rate limits, reduce fan-out, disable unsafe retries, verify token/TLS and run synthetic canary.

**Database pool exhaustion:** inspect checked-out connections and active transactions, calculate aggregate pool budget, cap concurrency, repair leaks and validate p95 latency.

**Duplicate or uncertain writes:** use immutable event key to reconcile database state; do not blindly replay after ambiguous COMMIT.

**Migration failure:** stop parallel runners, inspect revision/locks and schema drift, favor compatible application rollback or forward-fix; restore from backup only through approved DR procedure.

**Data export pressure:** reduce batch size, checkpoint by primary key, monitor RSS and long transactions, pause if replica lag or WAL exceeds thresholds.

**Incident closure:** rerun tests, compare SLO baselines, verify no secret leakage, attach change/rollback evidence and identify owners.

## 10. Capstone acceptance
The [complete lab](labs/080-apis-networking-databases-production-integration-capstone-sre-dbre-lab.md) includes project files, local HTTP fixture, asyncio client, SQLAlchemy repository, Alembic revisions, automated tests, optional psycopg PostgreSQL validation, incident exercises and a **100-point final assessment**.

**Part 08 completion:** Chapters 071–080 form the APIs, Networking and Databases learning path. Published chapter/lab files do not imply runtime acceptance or PostgreSQL production validation.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [sqlite3 — DB-API 2.0 interface for SQLite databases][doc-1]
2. Python 3.12 — [json — JSON encoder and decoder][doc-2]
3. Python 3.12 — [Synchronization Primitives][doc-3]
4. HTTPX — [Async Support - HTTPX][doc-4]
5. HTTPX — [Timeouts - HTTPX][doc-5]
6. HTTPX — [Resource Limits - HTTPX][doc-6]
7. RFC Editor — [RFC 6750 · Bearer token usage][doc-7]
8. RFC Editor — [RFC 9525: Service Identity in TLS][doc-8]
9. SQLAlchemy — [Connection Pooling — SQLAlchemy 2.0 Documentation][doc-9]
10. PostgreSQL 16 — [PostgreSQL: Documentation: 16: INSERT][doc-10]
11. PostgreSQL 16 — [Serialization Failure Handling][doc-11]
12. Alembic — [Tutorial][doc-12]
13. Alembic — [Commands][doc-13]
14. Psycopg — [Cursor types][doc-14]
15. PostgreSQL 16 — [The Cumulative Statistics System][doc-15]
16. PostgreSQL current — [Explicit Locking][doc-16]
17. PostgreSQL 16 — [Constraints][doc-17]
18. PostgreSQL 16 — [PostgreSQL: Documentation: 16: Appendix A. PostgreSQL Error Codes][doc-18]
19. RFC Editor — [RFC 9110: HTTP Semantics][doc-19]
20. Python 3.12 — [Coroutines and Tasks][doc-20]

### Additional reading for the chapter and lab

21. Python 3.12 — [Data Structures][doc-21]
22. Python 3.12 — [Built-in Types][doc-22]
23. SQLAlchemy — [Working with Engines and Connections — SQLAlchemy 2.0 Documentation][doc-23]
24. Python 3.12 — [ssl — TLS/SSL wrapper for socket objects][doc-24]
25. Alembic — [Auto Generating Migrations][doc-25]
26. PostgreSQL 16 — [LIMIT and OFFSET][doc-26]
27. PostgreSQL 16 — [Transaction Isolation][doc-27]
28. Python 3.12 — [unittest — Unit testing framework][doc-28]
29. Alembic — [Operation Reference][doc-29]
30. PostgreSQL 16 — [Numeric Types][doc-30]
31. PostgreSQL 16 — [Character Types][doc-31]
32. Python 3.12 — [http.server — HTTP servers][doc-32]
33. Python 3.12 — [venv — Creation of virtual environments][doc-33]
34. PostgreSQL 16 — [Database Connection Control Functions][doc-34]
35. PostgreSQL 16 — [SSL Support][doc-35]
36. RFC Editor — [RFC 9700: Best Current Practice for OAuth 2.0 Security][doc-36]
37. Psycopg — [Concurrent operations][doc-37]
38. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-38]
39. GitHub — [Secure use reference - GitHub Docs][doc-39]
40. Python 3.12 — [http.client — HTTP protocol client][doc-40]
41. Python 3.12 — [contextlib — Utilities for with-statement contexts][doc-41]
42. SQLite — [In-Memory Databases][doc-42]

[doc-1]: https://docs.python.org/3.12/library/sqlite3.html
[doc-2]: https://docs.python.org/3.12/library/json.html
[doc-3]: https://docs.python.org/3.12/library/asyncio-sync.html
[doc-4]: https://www.python-httpx.org/async/
[doc-5]: https://www.python-httpx.org/advanced/timeouts/
[doc-6]: https://www.python-httpx.org/advanced/resource-limits/
[doc-7]: https://www.rfc-editor.org/rfc/rfc6750.html
[doc-8]: https://www.rfc-editor.org/rfc/rfc9525.html
[doc-9]: https://docs.sqlalchemy.org/en/20/core/pooling.html
[doc-10]: https://www.postgresql.org/docs/16/sql-insert.html
[doc-11]: https://www.postgresql.org/docs/16/mvcc-serialization-failure-handling.html
[doc-12]: https://alembic.sqlalchemy.org/en/latest/tutorial.html
[doc-13]: https://alembic.sqlalchemy.org/en/latest/api/commands.html
[doc-14]: https://www.psycopg.org/psycopg3/docs/advanced/cursors.html
[doc-15]: https://www.postgresql.org/docs/16/monitoring-stats.html
[doc-16]: https://www.postgresql.org/docs/current/explicit-locking.html
[doc-17]: https://www.postgresql.org/docs/16/ddl-constraints.html
[doc-18]: https://www.postgresql.org/docs/16/errcodes-appendix.html
[doc-19]: https://www.rfc-editor.org/rfc/rfc9110.html
[doc-20]: https://docs.python.org/3.12/library/asyncio-task.html
[doc-21]: https://docs.python.org/3.12/tutorial/datastructures.html
[doc-22]: https://docs.python.org/3.12/library/stdtypes.html
[doc-23]: https://docs.sqlalchemy.org/en/20/core/connections.html
[doc-24]: https://docs.python.org/3.12/library/ssl.html
[doc-25]: https://alembic.sqlalchemy.org/en/latest/autogenerate.html
[doc-26]: https://www.postgresql.org/docs/16/queries-limit.html
[doc-27]: https://www.postgresql.org/docs/16/transaction-iso.html
[doc-28]: https://docs.python.org/3.12/library/unittest.html
[doc-29]: https://alembic.sqlalchemy.org/en/latest/ops.html
[doc-30]: https://www.postgresql.org/docs/16/datatype-numeric.html
[doc-31]: https://www.postgresql.org/docs/16/datatype-character.html
[doc-32]: https://docs.python.org/3.12/library/http.server.html
[doc-33]: https://docs.python.org/3.12/library/venv.html
[doc-34]: https://www.postgresql.org/docs/16/libpq-connect.html
[doc-35]: https://www.postgresql.org/docs/16/libpq-ssl.html
[doc-36]: https://www.rfc-editor.org/rfc/rfc9700.html
[doc-37]: https://www.psycopg.org/psycopg3/docs/advanced/async.html
[doc-38]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-39]: https://docs.github.com/en/actions/reference/security/secure-use
[doc-40]: https://docs.python.org/3.12/library/http.client.html
[doc-41]: https://docs.python.org/3.12/library/contextlib.html
[doc-42]: https://www.sqlite.org/inmemorydb.html

---

[Previous · 079](079-python-database-migrations-schema-evolution-operational-automation.md) · [Part 8 directory](../README.md#part-8) · [Next · 081](../09-devops-sre-automation/081-python-infrastructure-automation-cli-design-operational-workflows.md)
