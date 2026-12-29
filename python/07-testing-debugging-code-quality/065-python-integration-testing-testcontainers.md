# Chapter 065 — Python Integration Testing and Testcontainers

## Test a database round trip

```python
import sqlite3
from contextlib import closing
with closing(sqlite3.connect(":memory:")) as db:
    db.execute("CREATE TABLE books(title TEXT)")
    db.execute("INSERT INTO books VALUES (?)", ("Atlas",))
    print(db.execute("SELECT title FROM books").fetchone()[0])
```

Expected output is `Atlas`.

The driver and SQL engine work together. Explain which behaviors still need the target database.

## Check what a second connection sees

An in-memory query can read its own uncommitted changes. To check persistence, write to a temporary database file, close it and open it again.

Save this block as `test_example.py`. Run `python -m pytest -q test_example.py` after the [one-time setup](reading-goal/README.md).

```python
import sqlite3
from contextlib import closing

def test_saved_title(tmp_path):
    path = tmp_path / "books.db"
    with closing(sqlite3.connect(path)) as writer:
        writer.execute("CREATE TABLE books(title TEXT)")
        writer.execute("INSERT INTO books VALUES (?)", ("Ada's Atlas",))
        writer.commit()
    with closing(sqlite3.connect(path)) as reader:
        assert reader.execute("SELECT title FROM books").fetchall() == [("Ada's Atlas",)]
```

Expect one pass. Remove `writer.commit()` to see why reading through the original connection can hide a mistake. The placeholder handles the apostrophe. This tests SQLite on a local file. The optional lab covers PostgreSQL and Redis separately.

[Reference for this lesson](https://docs.python.org/3.12/library/sqlite3.html) · [Reading goal project](reading-goal/README.md)

[Course directory](../README.md) · [Next example](../07-testing-debugging-code-quality/066-python-debugging-profiling-diagnostics.md)

## Optional engineering extension

**Part 07 — Testing, Debugging and Code Quality | Python 3.11+ | 8–10 hours**

## Objectives
Build reproducible integration tests with pytest, disposable PostgreSQL and Redis containers, readiness checks, transactional isolation, teardown, safe CI, negative-path tests and production runbooks.

## 1. Integration tests versus unit tests
Unit tests validate pure logic and use in-memory fakes. Integration tests validate real drivers, SQL semantics, Redis TTL behavior, transaction boundaries and network connectivity. Integration tests should run against **disposable** resources only. Containerized testing does not prove compatibility with every production version, configuration or managed-service feature.

## 2. Architecture
```text
pytest session
  |-- explicit CH065_RUN_CONTAINERS + CH065_ALLOW_DOCKER opt-in
  |-- Testcontainers PostgreSQL (isolated ephemeral container)
  |      |-- psycopg driver + telemetry_events table
  |      |-- truncate disposable table before each test
  |-- Testcontainers Redis (isolated ephemeral container)
  |      |-- redis-py + PING readiness
  |      |-- unique per-test key namespace + TTL + scoped cleanup
  |-- TelemetryService with Store and Cache protocols
         |-- PostgreSQL authoritative idempotent INSERT ... ON CONFLICT
         |-- Redis best-effort derived cache
         |-- strict synthetic input validation
```

## 3. Testcontainers lifecycle
Testcontainers starts real containers using Docker and typically waits for startup readiness. The lab wraps containers in context managers around `yield` to request cleanup during normal teardown. If the runner dies, check for leftover lab resources by ID. Avoid global cleanup commands. Containers require a functioning Docker daemon, available images, connectivity to the mapped ports and permissions. Image pulls may require internet access. Use approved pinned image digests and restricted registries in production CI. Do not run Docker socket mounts in untrusted pull-request jobs.

## 4. PostgreSQL readiness and transaction boundaries
The PostgreSQL fixture connects only after Testcontainers startup, creates a small table, and uses a fresh test fixture per test. The table is truncated **only inside the disposable container**. `INSERT ... ON CONFLICT DO NOTHING RETURNING` verifies idempotent persistence. `commit()` lets other transactions see the inserted rows under the usual read-committed isolation level. A later rollback cannot undo those committed rows. A real system must handle transaction failures with rollback and avoid reusing failed connections.

Run these tests serially. Each test has a fresh connection, but all tests in a session reuse one table. Setup and inserts commit separately. The persistence test reads through a second connection so an uncommitted write cannot pass. The event key represents normalized content, so two identical measurements collapse even if taken at different times. Use a separate event identifier when repeated observations matter.

## 5. Redis readiness, isolation and cleanup
Redis `PING` verifies client connectivity. Every test uses a unique key prefix and deletes only keys it created. Never use `FLUSHDB` or `FLUSHALL` in a test harness that might accidentally connect to a shared service. The Redis cache uses TTL and is explicitly non-authoritative: cache failure does not invalidate a successful PostgreSQL write.

## 6. Safety and security
Require two explicit opt-in environment variables for container tests. Use synthetic data and local disposable resources. Never pass production credentials or hostnames into these fixtures. In CI, use isolated runners with limited Docker permissions, no production network route, reviewed dependencies and strict execution timeouts. Cleanup must be scoped; verify no containers or volumes remain after runs.

## 7. Environment and dependencies
Use Python 3.11+, pytest, testcontainers, psycopg and redis-py. Pin exact dependency versions and image digests in a reviewed lockfile for a real project. The lab includes example compatibility ranges rather than falsely claiming a validated lockfile.

## 8. CI integration
Recommended jobs: always-on offline unit tests, opt-in container integration tests on trusted branches, vulnerability scanning, logs/artifacts without secrets, and a manual production promotion gate. Do not run untrusted code with unrestricted Docker access.

## 9. Failure modes
| Symptom | Cause | Recovery |
|---|---|---|
| Docker unavailable | Daemon stopped or permissions | Start daemon; verify trusted runner |
| Image pull fails | Registry/network issue | Use approved cached/pinned images |
| PostgreSQL connect fails | Readiness or driver mismatch | Check redacted logs, host, mapped port and database name. Keep credentials private |
| Redis PING fails | Startup or port mapping | Inspect mapped port and readiness |
| Test contamination | Shared table or key prefix | Per-test cleanup and unique namespace |
| Leaked containers | Aborted teardown | Inspect owned resources and remove safely |
| Duplicate records | Missing unique key | Verify primary key and ON CONFLICT |
| False green test | Cache mock hides real driver failure | Maintain real Redis integration tests |
| Production data risk | Wrong DSN or cleanup scope | Block live credentials and destructive commands |

## 10. Production runbooks
**Integration suite failure:** capture sanitized container logs, verify image/driver versions, isolate failing test and block release.

**Docker runner outage:** verify daemon, registry and network, rerun only on trusted isolated infrastructure.

**PostgreSQL contamination:** stop suite, verify disposable DSN, reset only owned container and rerun.

**Redis leak:** inspect namespace and TTL, delete only owned keys, verify no shared keys were touched.

**Rollback:** restore prior adapter, fixtures and image pins; rerun unit/integration gates and document acceptance.

## 11. Lab
[Chapter 065 — Integration Testing with Testcontainers SRE/DBRE Lab](labs/065-integration-testing-testcontainers-sre-dbre-lab.md) contains complete application code, offline unit tests, real disposable PostgreSQL and Redis tests, CI workflow, failure simulations and a 100-point assessment.

---

[Previous · 064](064-python-property-based-testing-hypothesis.md) · [Part 7 directory](../README.md#part-7) · [Next · 066](066-python-debugging-profiling-diagnostics.md)
