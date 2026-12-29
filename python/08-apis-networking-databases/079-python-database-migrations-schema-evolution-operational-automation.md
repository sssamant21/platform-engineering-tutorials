# Chapter 079 — Python Database Migrations, Schema Evolution and Operational Automation

## Evolve a schema

```python
import sqlite3
from contextlib import closing
with closing(sqlite3.connect(":memory:")) as db:
    db.execute("CREATE TABLE books(title TEXT)")
    db.execute("INSERT INTO books VALUES ('Atlas')")
    db.execute("ALTER TABLE books ADD COLUMN copies INTEGER DEFAULT 1")
    print(db.execute("SELECT copies FROM books").fetchone()[0])
```

Expected output is `1`.

Check that the title survives. What happens if the migration runs twice?

SQLite supports adding a column with ALTER TABLE. ([1][doc-1]) The special database name :memory: opens an in-memory SQLite database. ([2][doc-2])

## Preserve an existing book during a change

Add a column in stages. Check that the old title survives and that the new column has a useful value.

```python
from contextlib import closing
import sqlite3

with closing(sqlite3.connect(":memory:")) as db:
    db.execute("CREATE TABLE books(title TEXT)")
    with db:
        db.execute("INSERT INTO books VALUES ('Atlas')")
        db.execute("ALTER TABLE books ADD COLUMN copies INTEGER")
        db.execute("UPDATE books SET copies = 1 WHERE copies IS NULL")
    print(db.execute("SELECT title, copies FROM books").fetchone())
```

Expected output

```text
('Atlas', 1)
```

The update fills a value for existing rows. A future insert that omits copies can still produce NULL. Try it and decide whether new writes need a default. The lab uses migration revisions to track schema changes.

[Reference for this lesson](https://alembic.sqlalchemy.org/en/latest/tutorial.html) · [Catalog project](catalog/README.md)

[Course directory](../README.md) · [Next example](../08-apis-networking-databases/080-python-apis-networking-databases-production-integration-capstone.md)

## Optional engineering extension

**Part 08 — APIs, Networking and Databases | Python 3.11+ | SQLAlchemy 2 | Alembic | PostgreSQL**

## Outcomes
Design versioned schema changes using Alembic, SQLAlchemy and PostgreSQL; deploy backward-compatible expand–migrate–contract changes; assess online DDL lock risks; test upgrades and downgrades; automate migration gates; and operate incident-safe rollbacks. The companion lab provides an executable local SQLite smoke profile and an **explicitly opt-in disposable PostgreSQL profile** for database-specific validation.

## Architecture
```text
Git migration review -> static checks -> disposable upgrade/downgrade tests
 -> preflight backups / compatibility / capacity / lock monitoring
 -> Alembic revision -> PostgreSQL transactional DDL where supported
 -> application dual-read/write / backfill / cutover
 -> contract after rollback window -> audit trail and SLO checks
```

An Alembic revision can define downgrade steps. ([3][doc-3]) Alembic upgrades can target a specific revision. ([4][doc-4])

## 1. Migration fundamentals
A schema migration is a versioned change to tables, indexes, constraints, data shape or database objects. Application deployment and database migration are separate release steps. Use forward-only, reviewed revisions where rollback cannot be guaranteed; preserve compatibility until all old application versions are drained. Alembic stores applied revision state in `alembic_version`, but that table does not prove a migration's data correctness.

## 2. SQLAlchemy and Alembic
SQLAlchemy's `MetaData`, `Table`, `Column`, constraints and indexes describe schema. Alembic's `env.py` configures the migration context and `target_metadata`. `alembic revision --autogenerate` proposes changes, **not** a production-safe migration. Review inferred drops, renames, type changes, defaults, constraints and data transformations. Use `alembic upgrade head`, `alembic current`, `alembic history`, and `alembic downgrade` only with an approved rollback plan.

The lab uses handwritten revisions. With `target_metadata = None` the example cannot compare application models with the database for autogeneration. To try that separately, load the application metadata in `env.py`, generate a candidate revision and review every operation. In particular a rename can appear as a drop and an addition.

Autogenerate produces candidate migrations that need review. ([5][doc-5])

## 3. Expand–migrate–contract
Suppose a directory needs to show a preferred name. The lab keeps the existing `patients.full_name` while introducing `display_name`. The same sequence works for a membership directory.
1. **Expand:** add nullable `display_name`; old clients continue using `full_name`.
2. **Migrate:** deploy compatible code, backfill in small idempotent batches with checkpoints, validate row counts and null ratios.
3. **Cutover:** switch reads to new column with feature flags; observe errors and replica lag.
4. **Contract:** only after old versions and rollback window are gone, enforce NOT NULL if justified, remove old reads/writes, and drop legacy column in a separately approved release.

Never combine a destructive drop with an application rollout that still needs the old column.

## 4. PostgreSQL online DDL and locks
PostgreSQL DDL takes locks, even when execution is fast. `ALTER TABLE ADD COLUMN` can be metadata-only for some defaults and versions but still takes an ACCESS EXCLUSIVE lock. `CREATE INDEX CONCURRENTLY` avoids blocking ordinary writes for much of its operation, but **cannot run inside a transaction block** and can leave an invalid index after failure. `DROP INDEX CONCURRENTLY` has restrictions too. Validate lock compatibility, disk headroom, index build time, replica lag and transaction age. Set approved `lock_timeout` and `statement_timeout`; do not increase global timeouts casually.

DROP INDEX CONCURRENTLY has restrictions on transaction blocks. ([6][doc-6]) The required table lock depends on the ALTER TABLE operation. ([7][doc-7])

## 5. Data migrations and backfills
Use stable primary-key ranges and small transactions, avoid large OFFSET scans, checkpoint progress and throttle by replication lag/IOPS. Backfills should be idempotent, restartable and observable. Consider `FOR UPDATE SKIP LOCKED` only when work partitioning semantics support it. Record processed rows, errors and lag without logging PII.

The sample scans missing values again on restart. Its cursor is in memory. During a mixed-version rollout, an older writer may change `full_name` after a row has been copied. A null count cannot detect that drift. Coordinate writers and reconcile differences under a defined source-of-truth policy before switching reads.

SKIP LOCKED skips rows that cannot be locked immediately. ([8][doc-8])

## 6. Transactional DDL and downgrade limits
PostgreSQL supports transactional DDL for many operations, but not every command. SQLite has different DDL and locking behavior; its tests are smoke tests, not PostgreSQL proof. A downgrade may be structurally possible but unable to recover dropped data. For irreversible changes, favor restore or forward-fix plans, rehearsed backups and explicit approval rather than promising automatic rollback.

## 7. CI/CD and change governance
Pipeline stages: syntax/format/lint, Alembic history consistency, migration dry-run against disposable clone, upgrade test, app compatibility tests, downgrade test where reversible, performance/lock rehearsal, approval, production canary and post-deploy validation. Ensure only one migration runner per environment through orchestration/advisory locking; avoid concurrent Alembic upgrades from every app pod.

## 8. Production incidents
1. Long transaction blocks `ALTER TABLE` and queues writes.
2. New NOT NULL constraint fails on legacy null rows.
3. Autogenerate proposes dropping a renamed column.
4. Rolling deployment mixes old and new schema clients.
5. Backfill overloads WAL and replica lag.
6. `CREATE INDEX CONCURRENTLY` fails and leaves invalid index.
7. Index build runs out of disk space.
8. Migration retries after ambiguous commit.
9. Concurrent migration runners race.
10. Application uses a column before expansion completes.
11. Default expression rewrites a large table.
12. Constraint validation scans too much data.
13. Downgrade cannot restore dropped values.
14. PostgreSQL failover interrupts migration.
15. Schema drift exists between staging and production.
16. Alembic revision graph has multiple heads.
17. Secret exposure in migration logs.
18. A rollback deploy restores old code but not old schema.

A concurrent index build cannot run in a transaction block. ([9][doc-9]) PostgreSQL breaks a deadlock by aborting a transaction. ([10][doc-10])

Promoting a standby requires a plan to prevent the old primary from accepting writes. ([11][doc-11])

## 9. Troubleshooting
| Signal | Cause | Response |
|---|---|---|
| Waiting DDL | Conflicting locks | Inspect `pg_locks` and blockers; cancel only by approval |
| Invalid index | Interrupted concurrent build | Inspect `pg_index.indisvalid`; approved cleanup/retry |
| Multiple Alembic heads | Parallel revision branches | Review and merge migration history |
| NOT NULL violation | Incomplete backfill | Validate data, resume safe batches |
| Replica lag | Large migration/WAL | Throttle backfill and monitor lag |
| Downgrade data loss | Destructive migration | Use restore/forward-fix strategy |
| Lock timeout | Migration lock budget exceeded | Retry during approved window after resolving blockers |
| Drift | Untracked schema changes | Compare catalog to versioned expected state |

The indisvalid flag indicates whether an index is valid for queries. ([12][doc-12])

## 10. Production runbooks
**Preflight:** confirm owner approval, current Alembic revision, tested backup/restore, replica health, free disk, active long transactions, expected locks, rollout compatibility and rollback decision points.

**Blocked migration:** stop additional runners, inspect lock graph and transaction age, cancel or defer only through incident procedure, then rerun on disposable clone.

**Failed concurrent index:** inspect validity, check disk/replica lag and plan approved drop/rebuild outside transaction.

**Backfill pressure:** pause or throttle worker, preserve checkpoint, confirm data consistency and restart with smaller batches.

**Rollback:** distinguish app rollback, schema downgrade, forward-fix and PITR; select based on reversibility, verify data and audit change.

## 11. Lab
[Chapter 079 — Alembic, Expand–Contract and Schema Migration SRE/DBRE Lab](labs/079-alembic-schema-migrations-expand-contract-sre-dbre-lab.md) includes full project files, Alembic revisions, automated smoke and PostgreSQL integration tests, incident drills, runbooks and a 100-point assessment.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. SQLite — [ALTER TABLE][doc-1]
2. Python 3.12 — [sqlite3 — DB-API 2.0 interface for SQLite databases][doc-2]
3. Alembic — [Tutorial][doc-3]
4. Alembic — [Commands][doc-4]
5. Alembic — [Auto Generating Migrations][doc-5]
6. PostgreSQL 16 — [PostgreSQL: Documentation: 16: DROP INDEX][doc-6]
7. PostgreSQL 16 — [PostgreSQL: Documentation: 16: ALTER TABLE][doc-7]
8. PostgreSQL 16 — [PostgreSQL: Documentation: 16: SELECT][doc-8]
9. PostgreSQL 16 — [PostgreSQL: Documentation: 16: CREATE INDEX][doc-9]
10. PostgreSQL 16 — [Explicit Locking][doc-10]
11. PostgreSQL current — [Failover][doc-11]
12. PostgreSQL 16 — [pg\_index][doc-12]

### Additional reading for the chapter and lab

13. SQLite — [Transaction][doc-13]
14. Alembic — [Operation Reference][doc-14]
15. PostgreSQL 16 — [PostgreSQL: Documentation: 16: UPDATE][doc-15]
16. PostgreSQL 16 — [LIMIT and OFFSET][doc-16]
17. Alembic — [Running “Batch” Migrations for SQLite and Other Databases][doc-17]
18. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-18]
19. GitHub — [Secure use reference - GitHub Docs][doc-19]
20. PostgreSQL 16 — [The Cumulative Statistics System][doc-20]
21. PostgreSQL 16 — [Continuous Archiving and Point-in-Time Recovery (PITR)][doc-21]
22. SQLAlchemy — [Engine Configuration — SQLAlchemy 2.0 Documentation][doc-22]
23. SQLAlchemy — [Connection Pooling — SQLAlchemy 2.0 Documentation][doc-23]
24. PostgreSQL 16 — [Constraints][doc-24]
25. SQLAlchemy — [Working with Engines and Connections — SQLAlchemy 2.0 Documentation][doc-25]
26. SQLAlchemy — [Column Elements and Expressions — SQLAlchemy 2.0 Documentation][doc-26]
27. Python 3.12 — [unittest — Unit testing framework][doc-27]
28. Python 3.12 — [venv — Creation of virtual environments][doc-28]
29. PostgreSQL 16 — [System Information Functions and Operators][doc-29]

[doc-1]: https://www.sqlite.org/lang_altertable.html
[doc-2]: https://docs.python.org/3.12/library/sqlite3.html
[doc-3]: https://alembic.sqlalchemy.org/en/latest/tutorial.html
[doc-4]: https://alembic.sqlalchemy.org/en/latest/api/commands.html
[doc-5]: https://alembic.sqlalchemy.org/en/latest/autogenerate.html
[doc-6]: https://www.postgresql.org/docs/16/sql-dropindex.html
[doc-7]: https://www.postgresql.org/docs/16/sql-altertable.html
[doc-8]: https://www.postgresql.org/docs/16/sql-select.html
[doc-9]: https://www.postgresql.org/docs/16/sql-createindex.html
[doc-10]: https://www.postgresql.org/docs/16/explicit-locking.html
[doc-11]: https://www.postgresql.org/docs/current/warm-standby-failover.html
[doc-12]: https://www.postgresql.org/docs/16/catalog-pg-index.html
[doc-13]: https://www.sqlite.org/lang_transaction.html
[doc-14]: https://alembic.sqlalchemy.org/en/latest/ops.html
[doc-15]: https://www.postgresql.org/docs/16/sql-update.html
[doc-16]: https://www.postgresql.org/docs/16/queries-limit.html
[doc-17]: https://alembic.sqlalchemy.org/en/latest/batch.html
[doc-18]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-19]: https://docs.github.com/en/actions/reference/security/secure-use
[doc-20]: https://www.postgresql.org/docs/16/monitoring-stats.html
[doc-21]: https://www.postgresql.org/docs/16/continuous-archiving.html
[doc-22]: https://docs.sqlalchemy.org/en/20/core/engines.html
[doc-23]: https://docs.sqlalchemy.org/en/20/core/pooling.html
[doc-24]: https://www.postgresql.org/docs/16/ddl-constraints.html
[doc-25]: https://docs.sqlalchemy.org/en/20/core/connections.html
[doc-26]: https://docs.sqlalchemy.org/en/20/core/sqlelement.html
[doc-27]: https://docs.python.org/3.12/library/unittest.html
[doc-28]: https://docs.python.org/3.12/library/venv.html
[doc-29]: https://www.postgresql.org/docs/16/functions-info.html

---

[Previous · 078](078-python-database-query-performance-batching-streaming-results.md) · [Part 8 directory](../README.md#part-8) · [Next · 080](080-python-apis-networking-databases-production-integration-capstone.md)
