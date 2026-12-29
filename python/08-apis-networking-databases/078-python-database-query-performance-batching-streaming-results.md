# Chapter 078 — Python Database Query Performance, Batching and Streaming Results

## Read a batch

```python
import sqlite3
from contextlib import closing
with closing(sqlite3.connect(":memory:")) as db:
    rows = db.execute("SELECT 1 UNION ALL SELECT 2 ORDER BY 1")
    print(rows.fetchmany(1), rows.fetchmany(1))
```

Expected output is `[(1,)] [(2,)]`.

Call fetchmany again. Distinguish the end of results from a failed query. ([1][doc-1])

## Process a final partial batch

Five books arrive in groups of two. A short final group still contains a book.

```python
from contextlib import closing
import sqlite3

with closing(sqlite3.connect(":memory:")) as db:
    cursor = db.execute("SELECT column1 FROM (VALUES (5),(4),(3),(2),(1)) ORDER BY 1")
    while rows := cursor.fetchmany(2):
        print([row[0] for row in rows])
```

Expected output

```text
[1, 2]
[3, 4]
[5]
```

Try a batch size of three. Stop when there are no rows. `fetchmany` limits the rows handed to this loop. A client-side driver may already have buffered the query result.

[Reference for this lesson](https://www.psycopg.org/psycopg3/docs/advanced/cursors.html) · [Catalog project](catalog/README.md)

[Course directory](../README.md) · [Next example](../08-apis-networking-databases/079-python-database-migrations-schema-evolution-operational-automation.md)

Sources [1][doc-1]

## Optional engineering extension

**Part 08 — APIs, Networking and Databases | Python 3.11+ | PostgreSQL 15+ | psycopg 3**

## Outcomes
Diagnose slow SQL with PostgreSQL `EXPLAIN (ANALYZE, BUFFERS)`, build safe psycopg 3 batch inserts and COPY pipelines, stream large query results through server-side cursors, bound memory and transaction duration, and respond to production SRE/DBRE incidents. The companion lab requires a **disposable PostgreSQL database** for full integration tests; guard tests run offline.

## Architecture
```text
Python ETL/SRE worker -> psycopg 3 connection
  -> prepared/parameterized SQL -> PostgreSQL planner + indexes
  -> EXPLAIN ANALYZE / BUFFERS / pg_stat_statements
  -> cursor.fetchmany / named server cursor -> bounded batches
  -> COPY FROM STDIN -> WAL/checkpoints/replication
  -> query timeouts + transaction lifecycle -> metrics/runbooks
```

Sources [2][doc-2], [3][doc-3]

## 1. Query plans
Use `EXPLAIN` to inspect estimated cost without executing a query. `EXPLAIN ANALYZE` **executes** the statement, so for mutating statements use a disposable database or explicit transaction rollback; even a rolled-back statement can have side effects such as sequence advancement and external function calls. `BUFFERS` reveals shared hits, reads, dirtied and written blocks. Inspect actual versus estimated rows, sequential/index/bitmap scans, nested-loop/hash/merge joins, sort spills, temp blocks, planning time and execution time. Plans depend on statistics, parameter selectivity, indexes, work_mem and PostgreSQL version. Avoid assuming an index scan is always better than a sequential scan. ([4][doc-4], [5][doc-5])

## 2. Performance baselines
Record p50/p95/p99 latency, rows processed per second, client memory high-water mark, WAL volume, CPU, IOPS, temp files, lock waits and transaction age. Capture sanitized SQL fingerprints and query IDs, excluding sensitive identifiers. Compare warm/cold cache and realistic row distributions. Use `ANALYZE` after large data changes; check `pg_stat_statements` only where enabled. Avoid changing global settings without change control. ([7][doc-7], [8][doc-8])

Sources [6][doc-6]

## 3. psycopg 3 parameterization
Use `cur.execute("SELECT ... WHERE id = %s", (value,))` for values. For SQL identifiers, use `psycopg.sql.Identifier` with a strict allowlist; never interpolate untrusted table/column names. Do not put secrets in DSNs printed to logs. For bulk inserts, `executemany` can batch protocol operations; measure it against COPY for large ingest. ([9][doc-9], [10][doc-10])

## 4. Batch inserts and COPY
Bound batch size and transaction size to control memory, WAL spikes and lock duration. `executemany` is convenient for moderate volumes; psycopg 3 COPY supports high-throughput ingestion. For row-wise COPY, use `with cur.copy("COPY ... FROM STDIN") as copy: copy.write_row(tuple)`. Use explicit column lists and a staging table where appropriate. COPY can increase WAL, checkpoint pressure and replication lag; coordinate with DBRE capacity controls. Do not treat successful COPY as proof downstream replicas are caught up. ([11][doc-11], [13][doc-13])

In this lab `batch_size` controls how many rows are passed to one `executemany` call. All calls share one transaction. An invalid row late in the input rolls back earlier batches too. For periodic commits, design checkpoints and replay handling before changing this boundary.

Sources [12][doc-12], [14][doc-14]

## 5. Streaming large results
A regular cursor's `fetchmany` bounds the number of rows returned to the application per call, but may still buffer the entire result client-side depending on driver and query mode. A **named server-side cursor** (`conn.cursor(name="...")`) fetches incremental batches from PostgreSQL, limiting buffered rows when the caller also discards processed rows. Named cursors generally require an open transaction and hold a snapshot; long-lived cursors can impede VACUUM and increase MVCC bloat. Prefer keyset pagination or short-lived batched transactions for sustained production exports when possible. Avoid OFFSET pagination at very large offsets. ([2][doc-2], [15][doc-15])

If you break out early, use `with contextlib.closing(stream_events()) as rows:` around the loop. This releases the named cursor and connection promptly. Here `fetchmany(batch_size)` sets the fetch count. `itersize` controls iteration over the cursor itself. ([16][doc-16])

## 6. Timeouts
Set driver `connect_timeout`, session `statement_timeout`, `lock_timeout` and `idle_in_transaction_session_timeout` to approved values. PostgreSQL SQLSTATE `57014` denotes query cancellation, often from statement timeout. A statement timeout is not a full job deadline. Bound overall job time and use safe cancellation/rollback. Avoid retrying non-idempotent COPY after an ambiguous COMMIT; reconcile by batch/job key. ([17][doc-17], [18][doc-18], [19][doc-19])

## 7. Indexes and execution-plan tradeoffs
B-tree indexes support equality and ordered ranges. Composite index order, covering/index-only scans, partial indexes and selectivity affect plans. Index-only scans depend on visibility map coverage. A query that reads a large fraction of a table may favor a sequential scan. `CREATE INDEX CONCURRENTLY` reduces write blocking but has operational requirements and may leave invalid indexes on failure. Measure write amplification and storage cost. ([20][doc-20], [21][doc-21], [22][doc-22])

Sources [23][doc-23], [24][doc-24]

## 8. Production incident simulations
1. Large SELECT consumes application memory due to eager `fetchall`.
2. Named cursor holds a transaction open and delays VACUUM.
3. COPY bulk load causes WAL/replication lag.
4. Misestimated cardinality selects a poor join plan.
5. Missing index causes excessive heap reads.
6. Index-only scan performs heap fetches due to visibility.
7. Sort spills to disk.
8. Connection timeout during database failover.
9. Statement timeout cancels a slow query.
10. Lock timeout blocks ingestion.
11. COPY fails on invalid row; transaction rolls back.
12. Duplicate batch replay creates duplicate rows without idempotency.
13. Pool exhaustion under parallel exporters.
14. Autovacuum competes with ingestion I/O.
15. Huge OFFSET pagination degrades over time.
16. Long transaction bloats a high-churn table.
17. Read replica lag increases during batch loads.
18. Disk full during COPY or temp-file spill.
19. Stale statistics cause row estimate errors.
20. Query text logging leaks sensitive parameters.

Sources [5][doc-5], [17][doc-17]

## 9. Troubleshooting matrix
| Signal | Hypothesis | Safe first action |
|---|---|---|
| Slow scan, many shared reads | Missing index/low selectivity | EXPLAIN, stats and index review |
| Large temp read/write | Sort/hash spill | Inspect plan, cardinality, work_mem budget |
| Long `xact_start` | Open named cursor/transaction | Close cursor, shorten batch |
| WAL/replication lag surge | COPY or large commit | Reduce batch size, throttle ingest |
| SQLSTATE 57014 | Statement timeout/cancel | Investigate query plan and approved SLO |
| SQLSTATE 55P03 | Lock unavailable, including NOWAIT or lock timeout | Inspect blockers and lock order |
| High RSS | Eager result materialization | Stream with named cursor |
| Slow large OFFSET | Deep pagination | Keyset pagination |
| Unexpected seq scan | Planner statistics/cost | Analyze stats and actual selectivity |

Sources [4][doc-4], [6][doc-6]

## 10. Production runbooks
**Slow query:** capture sanitized query ID, `EXPLAIN (ANALYZE, BUFFERS)` on an approved safe query, inspect stats, index selectivity and I/O; change only after baseline comparison. ([6][doc-6])

**Export memory pressure:** replace eager materialization with bounded server-side streaming, monitor cursor transaction age, reduce batch size and consider keyset checkpoints.

**COPY-induced lag:** throttle ingest, shorten commits, monitor WAL/checkpoint/replica lag and verify downstream freshness before resuming full rate.

**Timeout incident:** distinguish connect, pool, lock, statement and job deadline; roll back incomplete work and reconcile ambiguous commits.

**Rollback:** revert approved query/index/batch settings, rerun disposable tests and canaries, verify latency, memory and replication SLOs.

Sources [17][doc-17]

## 11. Lab and assessment
[Chapter 078 — Query Performance, COPY and Streaming SRE/DBRE Lab](labs/078-postgresql-query-performance-batching-streaming-sre-dbre-lab.md) includes complete psycopg 3 source, an opt-in disposable PostgreSQL test suite, EXPLAIN plan checks, named cursor streaming, executemany, COPY, timeout and rollback tests, incident drills and a 100-point assessment.

Sources [2][doc-2], [11][doc-11]

## Official references and further reading

Numbers in the text open the cited sources. Product links explain the tools used in examples. Sample data, thresholds and assessment rules are course choices.

1. Python 3.12 — [sqlite3 — DB-API 2.0 interface for SQLite databases][doc-1]
2. Psycopg — [Cursor types][doc-2]
3. Psycopg — [Pipeline mode support][doc-3]
4. PostgreSQL 16 — [Using EXPLAIN][doc-4]
5. PostgreSQL 16 — [PostgreSQL: Documentation: 16: EXPLAIN][doc-5]
6. PostgreSQL 16 — [The Cumulative Statistics System][doc-6]
7. PostgreSQL 16 — [PostgreSQL: Documentation: 16: ANALYZE][doc-7]
8. PostgreSQL 16 — [PostgreSQL: Documentation: 16: F.32. pg\_stat\_statements — track statistics of SQL planning and execution][doc-8]
9. Psycopg — [Passing parameters to SQL queries][doc-9]
10. Psycopg — [sql – SQL string composition][doc-10]
11. Psycopg — [Using COPY TO and COPY FROM][doc-11]
12. Psycopg — [Cursor classes][doc-12]
13. PostgreSQL 16 — [PostgreSQL: Documentation: 16: COPY][doc-13]
14. Psycopg — [Transactions management][doc-14]
15. PostgreSQL 16 — [PostgreSQL: Documentation: 16: DECLARE][doc-15]
16. Python 3.12 — [contextlib — Utilities for with-statement contexts][doc-16]
17. PostgreSQL 16 — [Client Connection Defaults][doc-17]
18. PostgreSQL 16 — [PostgreSQL: Documentation: 16: Appendix A. PostgreSQL Error Codes][doc-18]
19. PostgreSQL 16 — [Database Connection Control Functions][doc-19]
20. PostgreSQL 16 — [Multicolumn Indexes][doc-20]
21. PostgreSQL 16 — [PostgreSQL: Documentation: 16: CREATE INDEX][doc-21]
22. PostgreSQL 16 — [Index-Only Scans and Covering Indexes][doc-22]
23. PostgreSQL 16 — [Partial Indexes][doc-23]
24. PostgreSQL 16 — [Index Types][doc-24]

### Additional reading for the chapter and lab

25. PostgreSQL 16 — [PostgreSQL: Documentation: 16: TRUNCATE][doc-25]
26. PostgreSQL 16 — [PostgreSQL: Documentation: 16: DROP SCHEMA][doc-26]
27. PostgreSQL 16 — [Numeric Types][doc-27]
28. Python 3.12 — [unittest — Unit testing framework][doc-28]
29. PostgreSQL 16 — [SSL Support][doc-29]
30. Python 3.12 — [venv — Creation of virtual environments][doc-30]
31. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-31]
32. GitHub — [Secure use reference - GitHub Docs][doc-32]

[doc-1]: https://docs.python.org/3.12/library/sqlite3.html
[doc-2]: https://www.psycopg.org/psycopg3/docs/advanced/cursors.html
[doc-3]: https://www.psycopg.org/psycopg3/docs/advanced/pipeline.html
[doc-4]: https://www.postgresql.org/docs/16/using-explain.html
[doc-5]: https://www.postgresql.org/docs/16/sql-explain.html
[doc-6]: https://www.postgresql.org/docs/16/monitoring-stats.html
[doc-7]: https://www.postgresql.org/docs/16/sql-analyze.html
[doc-8]: https://www.postgresql.org/docs/16/pgstatstatements.html
[doc-9]: https://www.psycopg.org/psycopg3/docs/basic/params.html
[doc-10]: https://www.psycopg.org/psycopg3/docs/api/sql.html
[doc-11]: https://www.psycopg.org/psycopg3/docs/basic/copy.html
[doc-12]: https://www.psycopg.org/psycopg3/docs/api/cursors.html
[doc-13]: https://www.postgresql.org/docs/16/sql-copy.html
[doc-14]: https://www.psycopg.org/psycopg3/docs/basic/transactions.html
[doc-15]: https://www.postgresql.org/docs/16/sql-declare.html
[doc-16]: https://docs.python.org/3.12/library/contextlib.html
[doc-17]: https://www.postgresql.org/docs/16/runtime-config-client.html
[doc-18]: https://www.postgresql.org/docs/16/errcodes-appendix.html
[doc-19]: https://www.postgresql.org/docs/16/libpq-connect.html
[doc-20]: https://www.postgresql.org/docs/16/indexes-multicolumn.html
[doc-21]: https://www.postgresql.org/docs/16/sql-createindex.html
[doc-22]: https://www.postgresql.org/docs/16/indexes-index-only-scans.html
[doc-23]: https://www.postgresql.org/docs/16/indexes-partial.html
[doc-24]: https://www.postgresql.org/docs/16/indexes-types.html
[doc-25]: https://www.postgresql.org/docs/16/sql-truncate.html
[doc-26]: https://www.postgresql.org/docs/16/sql-dropschema.html
[doc-27]: https://www.postgresql.org/docs/16/datatype-numeric.html
[doc-28]: https://docs.python.org/3.12/library/unittest.html
[doc-29]: https://www.postgresql.org/docs/16/libpq-ssl.html
[doc-30]: https://docs.python.org/3.12/library/venv.html
[doc-31]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-32]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 077](077-python-postgresql-transactions-isolation-reliable-database-operations.md) · [Part 8 directory](../README.md#part-8) · [Next · 079](079-python-database-migrations-schema-evolution-operational-automation.md)
