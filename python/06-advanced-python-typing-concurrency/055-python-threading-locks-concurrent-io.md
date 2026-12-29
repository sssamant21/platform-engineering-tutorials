# Chapter 055 — Python Threading, Locks and Concurrent I/O

## Share a counter

```python
from threading import Lock, Thread
counts = [0]
lock = Lock()

def add():
    with lock:
        counts[0] += 1

workers = [Thread(target=add) for _ in range(2)]
for worker in workers:
    worker.start()
for worker in workers:
    worker.join()
print(counts[0])
```

Expected output is `2`.

The lock protects the update. Explain why the main thread waits for both workers.

A thread lock allows one holder at a time. ([1][doc-1])

## Return one count per reader

When each worker returns its own answer, only the caller needs to add them. The tiny lists let us check the result by hand.

```python
from concurrent.futures import ThreadPoolExecutor

shelves = [["Atlas", "Poems"], ["Birds"]]
with ThreadPoolExecutor(max_workers=2) as pool:
    counts = list(pool.map(len, shelves))
print(counts, sum(counts))
```

Expected output

```text
[2, 1] 3
```

Results follow input order even if the second task finishes first. Try one worker. For lists already in memory, ordinary `map` is simpler. Threads become useful when independent file reads spend time waiting.

ThreadPoolExecutor runs submitted calls in a pool of threads. ([2][doc-2])

[Python reference · threading](https://docs.python.org/3.12/library/threading.html) · [Reading club project](reading-lists/README.md)

[Course directory](../README.md) · [Next example](../06-advanced-python-typing-concurrency/056-python-multiprocessing-process-pools.md)

## Optional engineering extension

**Part 06 — Advanced Python, Typing and Concurrency | Python 3.10+ | 6–8 hours**

## Objectives
Explain thread scheduling, the GIL, I/O concurrency, `ThreadPoolExecutor`, `Future`, `threading.Lock`, `threading.Event`, race conditions, bounded pools, cooperative cancellation, timeouts and safe concurrent SRE/DBRE telemetry collection.

## 1. Threading model and the GIL
A thread shares the process address space with other threads. This is useful for overlapping I/O waits, but introduces races around shared mutable state. In standard CPython builds the global interpreter lock generally prevents simultaneous execution of Python bytecode by multiple threads; it does **not** make application-level read-modify-write operations logically atomic. Threading is usually a good fit for network and file I/O, not a default way to accelerate CPU-bound Python code. Free-threaded Python builds have different guarantees; always synchronize shared state.

In standard CPython 3.12 the GIL limits simultaneous execution of Python bytecode. ([1][doc-1]) Free-threaded CPython builds can run Python threads in parallel. ([3][doc-3])

## 2. Creating threads
```python
from threading import Thread
def read_status(): print("synthetic status")
worker = Thread(target=read_status, name="status-reader")
worker.start()
worker.join(timeout=1)
if worker.is_alive():
    raise TimeoutError("worker still running")
```

`join(timeout)` returns even if the thread is still running. It does not terminate the worker. Avoid unmanaged daemon threads for operations requiring cleanup.

A timed join can return while the worker is still alive. ([1][doc-1])

## 3. ThreadPoolExecutor
```python
from concurrent.futures import ThreadPoolExecutor, as_completed

def read_status():
    return "synthetic status"

with ThreadPoolExecutor(max_workers=3) as pool:
    futures = [pool.submit(read_status) for _ in range(3)]
    for future in as_completed(futures):
        print(future.result())
```

The executor manages worker reuse and shutdown. `future.result(timeout=...)` bounds how long the caller waits for that result; it does **not** interrupt the running task. A `with` executor waits for running work during shutdown.

A context-managed executor waits for pending work during normal shutdown. ([2][doc-2])

## 4. Race conditions and Lock
```python
from threading import Lock
lock = Lock()
count = 0
def increment():
    global count
    with lock:
        count += 1
```

The lock protects a multi-step invariant, not just one bytecode operation. Keep critical sections short; never hold a lock while making slow network calls. Use separate counters or queues when contention is high. Prefer immutable task inputs and results to shared mutable dictionaries.

## 5. Cooperative cancellation with Event
```python
from threading import Event
stop = Event()
def work():
    if stop.is_set():
        return
    # perform a bounded read-only step
```

A stop event is advisory: the worker must check it. It cannot kill a thread blocked indefinitely in a socket call. Real adapters require connect/read timeouts, overall deadlines and a shutdown policy.

A thread event lets one thread signal others through a shared flag. ([1][doc-1])

## 6. Whole-batch deadlines
The lab computes one monotonic deadline and gives `wait([future], timeout=remaining)` only the remaining budget. An empty completed set signals a missed deadline. For a completed future, `result()` returns its value or raises the worker’s own exception. This preserves a driver’s `TimeoutError` as a separate failure. On error the caller sets the stop flag and requests cancellation of work that has yet to start. The executor still waits for running tasks to finish. The lab's simulated delays are capped at 50 ms; production I/O adapters must independently enforce bounded waits.

The lab inspects futures in submission order. A slow first task can delay discovery of a later failure. Use `as_completed` when completion order matters. A pool limits running threads, while the separate 100-target check limits submissions.

The as_completed iterator yields futures as they finish. ([2][doc-2]) A monotonic clock cannot go backwards. ([4][doc-4])

## 7. Operational architecture
```text
synthetic PostgreSQL / Elasticsearch / Kafka targets
    -> strict metric and service validation
    -> bounded ThreadPoolExecutor (1..8 workers)
    -> read-only worker + cooperative cancellation
    -> Lock-protected started/completed/failed counters
    -> Future results collected against batch deadline
    -> deterministic, sanitized JSON summary
```

| Engine | Metric | Warning | Critical |
|---|---|---:|---:|
| PostgreSQL | replication_lag (seconds) | 30 | 120 |
| Elasticsearch | search_latency (milliseconds) | 200 | 500 |
| Kafka | consumer_lag (messages) | 1,000 | 10,000 |

All values and thresholds are synthetic.

Kafka exposes consumer lag metrics for monitoring. ([5][doc-5]) PostgreSQL reports backend state and waits through pg_stat_activity. ([6][doc-6])

Additional replicas may increase search throughput depending on available resources. ([7][doc-7])

## 8. Thread-safety and reliability design
Avoid using one SQLite connection across arbitrary worker threads. Avoid sharing cursors, mutable ORM sessions, HTTP clients without documented thread-safety or authentication refresh state. Prefer one adapter per worker or a documented thread-safe pool. Bound outstanding tasks and avoid unbounded `executor.map` ingestion. Record queue length, worker utilization, failure rate, deadline expirations and tail latency.

By default, a SQLite connection rejects use from a different thread. ([8][doc-8]) Calling start schedules a thread’s run method in a separate thread of control. ([1][doc-1])

## 9. Troubleshooting
| Symptom | Likely cause | Mitigation |
|---|---|---|
| Counter mismatch | Unprotected shared mutation | Guard invariant with Lock |
| Process hangs on exit | Running worker blocked | Set I/O timeout and cooperative stop |
| Pool starvation | Too few workers / slow I/O | Profile, bound tasks, tune capacity |
| Excessive threads | Unbounded submission | Set max_workers and task cap |
| Deadline ignored | Assuming result timeout kills thread | Enforce adapter I/O timeout |
| Deadlock | Nested locks or waiting inside worker | Audit lock ordering and dependencies |
| Non-deterministic output | Completion-order aggregation | Sort results before reporting |
| Secret leakage | Logging task payloads | Use sanitized fixed labels |

## 10. Production runbooks
**Thread pool saturation:** inspect active/queued tasks and upstream latency, pause new submissions, restore bounded pool capacity and verify downstream health.

**Deadlock:** capture thread stacks, identify lock order or future-wait cycles, roll back unsafe changes and rerun deterministic concurrency tests.

**Timeout incident:** distinguish waiting deadline from I/O timeout, set cooperative stop, cancel pending futures, and verify running workers eventually exit.

**Metric corruption:** disable automated decisions, audit shared-state ownership, add lock-protected snapshots and replay synthetic fixtures.

**Rollback:** restore prior worker settings and adapter implementation, run race and timeout tests, and compare sorted reports.

A Future cannot cancel a call that is already running. ([2][doc-2])

## 11. Hands-on lab
[Chapter 055 — Thread-Safe Concurrent Telemetry Lab](labs/055-threading-locks-concurrent-io-sre-dbre-lab.md) provides executable code, tests, timeout simulations, production runbooks and a 100-point assessment.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [threading — Thread-based parallelism][doc-1]
2. Python 3.12 — [concurrent.futures — Launching parallel tasks][doc-2]
3. Python 3.14 — [Python support for free threading][doc-3]
4. Python 3.12 — [time — Time access and conversions][doc-4]
5. Apache Kafka 4.1 — [Monitoring][doc-5]
6. PostgreSQL current — [The Cumulative Statistics System][doc-6]
7. Elastic — [Tune Elasticsearch for search speed][doc-7]
8. Python 3.12 — [sqlite3 — DB-API 2.0 interface for SQLite databases][doc-8]

### Additional reading for the chapter and lab

9. Python 3.12 — [unittest — Unit testing framework][doc-9]
10. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-10]
11. Python 3.12 — [py\_compile — Compile Python source files][doc-11]

[doc-1]: https://docs.python.org/3.12/library/threading.html
[doc-2]: https://docs.python.org/3.12/library/concurrent.futures.html
[doc-3]: https://docs.python.org/3.14/howto/free-threading-python.html
[doc-4]: https://docs.python.org/3.12/library/time.html
[doc-5]: https://kafka.apache.org/41/operations/monitoring/
[doc-6]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-7]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-8]: https://docs.python.org/3.12/library/sqlite3.html
[doc-9]: https://docs.python.org/3.12/library/unittest.html
[doc-10]: https://docs.python.org/3.12/library/argparse.html
[doc-11]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 054](054-python-context-managers-resource-lifecycle-management.md) · [Part 6 directory](../README.md#part-6) · [Next · 056](056-python-multiprocessing-process-pools.md)
