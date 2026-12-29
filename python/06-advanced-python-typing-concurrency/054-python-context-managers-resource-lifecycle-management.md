# Chapter 054 — Python Context Managers and Resource Lifecycle Management

## Guarantee cleanup

```python
from contextlib import contextmanager

@contextmanager
def session(events):
    try:
        yield
    finally:
        events.append("closed")

events = []
with session(events):
    events.append("opened")
print(events)
```

Expected output is `['opened', 'closed']`.

Raise and catch a ValueError around the block. Verify cleanup still runs.

A generator used with contextmanager must yield exactly once. ([1][doc-1]) A with statement uses a context manager to enter and leave a block. ([2][doc-2])

## Close a reading list after a mistake

Use a string as a practice file. Predict whether the second print runs when converting the page count fails.

```python
from io import StringIO

source = StringIO("Atlas,many")
try:
    with source:
        title, pages = source.read().split(",")
        print(int(pages))
except ValueError:
    print("Check the page count")
print(source.closed)
```

Expected output

```text
Check the page count
True
```

The context manager closes the stream before the error handler runs. Replace `many` with `24`. Both paths leave the stream closed. This tiny example assumes no quoted commas.

StringIO provides an in-memory text stream. ([3][doc-3])

[Python reference · contextlib](https://docs.python.org/3.12/library/contextlib.html) · [Reading club project](reading-lists/README.md)

[Course directory](../README.md) · [Next example](../06-advanced-python-typing-concurrency/055-python-threading-locks-concurrent-io.md)

## Optional engineering extension

For the examples below, copy `events.json` from the linked lab into the directory where you run the scripts.

**Part 06 — Advanced Python, Typing and Concurrency | Python 3.10+ | 6–8 hours**

## Objectives
Understand deterministic cleanup with `with`, implement `__enter__` and `__exit__`, use `contextlib.contextmanager`, `closing` and `ExitStack`, manage files and database connections safely, preserve exceptions, and implement an offline SRE/DBRE reporting workflow.

## 1. Why resource ownership matters
Operational tools open file descriptors, sockets, temporary files, database sessions, locks and telemetry exporters. Failure to release them can cause connection exhaustion, file descriptor leaks, blocked deployments and incomplete backups. Python's `with` statement defines a scoped lifecycle with cleanup even when the body raises.

```python
with open("events.json", encoding="utf-8") as handle:
    text = handle.read()
# file is closed here even if the body raised
```

Garbage collection is not a reliable substitute for explicit resource management.

## 2. The context manager protocol
`__enter__` acquires or exposes a resource and returns the value bound by `as`. `__exit__(exc_type, exc, tb)` runs when leaving the body. Returning a truthy value suppresses an exception; return `False` or `None` to propagate it.

```python
class Managed:
    def __enter__(self):
        self.open = True
        return self
    def __exit__(self, exc_type, exc, tb):
        self.open = False
        return False
```

Important nuance: if `__enter__` itself raises, that manager's `__exit__` is **not** called. Implement acquisition cleanup inside `__enter__` or use an `ExitStack` to register partial resources as they are acquired.

## 3. Generator-based context managers
`@contextlib.contextmanager` converts a generator that yields exactly once into a context manager. Put cleanup in `finally` and avoid accidentally swallowing exceptions.

```python
from contextlib import contextmanager

@contextmanager
def lease():
    resource = open("events.json", encoding="utf-8")
    try:
        yield resource
    finally:
        resource.close()

with lease() as file:
    print(file.read())
assert file.closed
```

Exceptions from the body are thrown back into the generator at the `yield` expression. If the generator catches and does not re-raise them, they can be suppressed.

A generator expression produces an iterator that evaluates its elements lazily. ([4][doc-4])

## 4. ExitStack and dynamic ownership
`contextlib.ExitStack` owns an arbitrary number of context managers and invokes cleanup in last-in-first-out order.

```python
from contextlib import ExitStack
paths = ["events.json"]
with ExitStack() as stack:
    handles = [stack.enter_context(open(path, "rb")) for path in paths]
    # all successfully entered handles are closed on exit
```

Use `stack.callback` for cleanup functions and `stack.pop_all()` only when intentionally transferring ownership.

ExitStack invokes registered exit callbacks in reverse order. ([1][doc-1])

## 5. Closing and suppress
`contextlib.closing(obj)` calls `obj.close()` at exit for objects without context-manager support. `contextlib.suppress` should be used narrowly, such as ignoring `FileNotFoundError` during best-effort temporary cleanup. Never suppress database transaction failures, authorization failures or unexpected exceptions merely to keep a pipeline green.

The closing context manager calls close on exit. ([1][doc-1])

## 6. Database connection versus transaction semantics
`sqlite3.Connection` supports `with connection:` as a **transaction** manager, but that context does **not** close the connection. The lab explicitly calls `connection.close()` in `finally`. The lab uses only an ephemeral `:memory:` SQLite database and parameterized SQL, not production PostgreSQL or other live systems.

For a real database, use a driver-specific connection/pool manager, explicitly scoped transactions, bounded timeouts, read-only credentials and tested rollback behavior. Never assume all drivers share sqlite3's context-manager semantics.

The fixture commits its initial rows before it yields the connection. To test rollback, open a transaction with `with connection:`, insert a row and raise an exception. Check the row count while the connection is still open. After leaving the outer fixture, a new query should raise `sqlite3.ProgrammingError` because the connection is closed.

The connection context manager handles transactions without closing the connection. ([5][doc-5])

## 7. Safe filesystem reporting
The lab bounds input to 64 KiB, validates strict JSON with duplicate-key and nonfinite-number rejection, validates metric units and values, and writes a sanitized JSON report through a temporary file and `os.replace`.

Atomic replacement depends on filesystem semantics and does not guarantee cross-filesystem durability. The lab is intended for a trusted private output directory: path checks can race with hostile filesystem modifications. Hardened multiuser environments require platform-specific safe-open and directory ownership controls.

Choose a separate input path and output directory. The lab refuses to replace an input that already occupies the report path. If setting the POSIX file mode or replacing the report fails, the error propagates and the temporary file is removed under normal filesystem conditions.

A successful replace operation is atomic, but crossing filesystems can fail. ([6][doc-6])

## 8. SRE/DBRE architecture
```text
synthetic events.json
    -> bounded_json_file context manager
    -> strict schema + metric validation
    -> ManagedReader (__enter__/__exit__)
    -> sqlite_snapshot context manager (:memory: only)
    -> parameterized aggregate query
    -> sanitized report
    -> atomic JSON file replacement
```

Synthetic thresholds (not production SLOs):

| System | Metric | Warning | Critical |
|---|---|---:|---:|
| PostgreSQL | replication_lag seconds | 30 | 120 |
| Elasticsearch | search_latency milliseconds | 200 | 500 |
| Kafka | consumer_lag messages | 1,000 | 10,000 |

The special database name :memory: opens an in-memory SQLite database. ([5][doc-5]) Kafka exposes consumer lag metrics for monitoring. ([7][doc-7])

PostgreSQL reports backend state and waits through pg_stat_activity. ([8][doc-8]) Additional replicas may increase search throughput depending on available resources. ([9][doc-9])

## 9. Failure modes and troubleshooting
| Symptom | Cause | Mitigation |
|---|---|---|
| File descriptor exhaustion | Missing `with` or leaked generator | Scope and close resources |
| Connection leak | Transaction manager mistaken for connection manager | Explicitly close connection |
| Hidden exception | Truthy `__exit__` | Return `False` |
| Partial acquisition leak | `__enter__` raises | Clean up within acquisition |
| Incomplete report | Write interrupted | Temporary file + atomic replacement |
| Path escape | Unvalidated filename | Restrict filenames and trusted directory |
| Corrupt input | Invalid JSON or schema | Reject and re-export |
| Lock contention | Transaction not finalized | Commit/rollback and close |

Exception is the base class for most application errors. ([10][doc-10])

## 10. Production runbooks
**Connection exhaustion:** stop new work, inspect active sessions and connection-pool metrics, release leaked sessions, restore bounded pool settings, and run regression tests.

**File descriptor leak:** inspect process descriptors, close suspended generators, verify all context manager paths and redeploy.

**Partial output or disk full:** retain previous known-good report, validate free space and permissions, retry only safe idempotent report generation, verify report checksum.

**Database failure:** roll back active transactions, close connections, investigate query/timeout behavior and replay against a read-only test environment.

**Rollback:** restore the prior implementation, run cleanup/exception tests, verify no resource leaks and resume scheduled execution.

## 11. Lab and assessment
[Chapter 054 — Resource Lifecycle SRE/DBRE Lab](labs/054-context-managers-resource-lifecycle-sre-dbre-lab.md) includes complete source code, synthetic fixtures, automated tests, failure injection, troubleshooting, runbooks and a 100-point assessment.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [contextlib — Utilities for with-statement contexts][doc-1]
2. Python 3.12 — [Compound statements][doc-2]
3. Python 3.12 — [io — Core tools for working with streams][doc-3]
4. Python 3.12 — [Expressions][doc-4]
5. Python 3.12 — [sqlite3 — DB-API 2.0 interface for SQLite databases][doc-5]
6. Python 3.12 — [os — Miscellaneous operating system interfaces][doc-6]
7. Apache Kafka 4.1 — [Monitoring][doc-7]
8. PostgreSQL current — [The Cumulative Statistics System][doc-8]
9. Elastic — [Tune Elasticsearch for search speed][doc-9]
10. Python 3.12 — [Built-in Exceptions][doc-10]

### Additional reading for the chapter and lab

11. Python 3.12 — [tempfile — Generate temporary files and directories][doc-11]
12. Python 3.12 — [unittest — Unit testing framework][doc-12]
13. Python 3.12 — [json — JSON encoder and decoder][doc-13]
14. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-14]
15. Python 3.12 — [py\_compile — Compile Python source files][doc-15]

[doc-1]: https://docs.python.org/3.12/library/contextlib.html
[doc-2]: https://docs.python.org/3.12/reference/compound_stmts.html
[doc-3]: https://docs.python.org/3.12/library/io.html
[doc-4]: https://docs.python.org/3.12/reference/expressions.html
[doc-5]: https://docs.python.org/3.12/library/sqlite3.html
[doc-6]: https://docs.python.org/3.12/library/os.html
[doc-7]: https://kafka.apache.org/41/operations/monitoring/
[doc-8]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-9]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-10]: https://docs.python.org/3.12/library/exceptions.html
[doc-11]: https://docs.python.org/3.12/library/tempfile.html
[doc-12]: https://docs.python.org/3.12/library/unittest.html
[doc-13]: https://docs.python.org/3.12/library/json.html
[doc-14]: https://docs.python.org/3.12/library/argparse.html
[doc-15]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 053](053-python-decorators-closures-operational-instrumentation.md) · [Part 6 directory](../README.md#part-6) · [Next · 055](055-python-threading-locks-concurrent-io.md)
