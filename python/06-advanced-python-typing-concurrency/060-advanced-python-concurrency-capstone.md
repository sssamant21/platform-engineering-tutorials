# Chapter 060 — Advanced Python Concurrency Capstone

## Build a batch processor

```python
from concurrent.futures import ThreadPoolExecutor
with ThreadPoolExecutor(max_workers=2) as pool:
    print(list(pool.map(str.strip, [" A ", " B "])))
```

Expected output is `['A', 'B']`.

Add handling for a missing name and compare ordered results with a sequential baseline.

Executor.map can overlap calls while yielding results in input order. ([1][doc-1])

## Check a concurrent result against a simple one

Count one entry per nonblank line. A title on both lists counts twice because two readers chose it.

```python
from concurrent.futures import ThreadPoolExecutor

def count(lines):
    return sum(1 for line in lines if line.strip())

lists = [["The Moon", "", "Blue Hills"], ["Blue Hills"]]
expected = [count(lines) for lines in lists]
with ThreadPoolExecutor(max_workers=2) as pool:
    actual = list(pool.map(count, lists))
assert actual == expected
print(actual, sum(actual))
```

Expected output

```text
[2, 1] 3
```

Add a third list containing only spaces. Expect a zero count and the same total. Then [run the project](reading-lists/README.md) to compare real files with one to four workers.

ThreadPoolExecutor runs submitted calls in a pool of threads. ([1][doc-1]) The default line ending for print is a newline. ([2][doc-2])

[Python reference · concurrent.futures](https://docs.python.org/3.12/library/concurrent.futures.html) · [Reading club project](reading-lists/README.md)

[Course directory](../README.md) · [Next example](../07-testing-debugging-code-quality/061-python-testing-foundations-unittest-pytest.md)

## Optional engineering extension

**Part 06 — Advanced Python, Typing and Concurrency | Python 3.11+ | 8–12 hours**

## Capstone mission
Build a production-minded **offline** SRE/DBRE telemetry processor that integrates asynchronous orchestration, bounded producer–consumer queues, thread-pool I/O adapters, process-pool CPU workers, thread-safe observability, cancellation, deadlines and deterministic reporting. The lab does not contact or mutate PostgreSQL, Elasticsearch, Kafka or any other live service.

## Learning outcomes
1. Choose the correct concurrency model for I/O, CPU and orchestration.
2. Explain GIL limitations, process isolation and serialization costs.
3. Build bounded queue and worker lifecycles with correct acknowledgement.
4. Guard cross-thread counters with `threading.Lock`.
5. Use `asyncio.Semaphore`, `TaskGroup` and `asyncio.timeout` correctly.
6. Identify limits of cooperative cancellation and executor shutdown.
7. Test failure propagation, ordering, validation and resource budgets.
8. Design operational runbooks and an acceptance gate.

## 1. Architecture and ownership
```text
strict synthetic telemetry fixtures
      |
      v
schema validation / duplicate detection / <=40 items
      |
      v
async producer -> bounded asyncio.Queue (1..16)
      |                    |
      |                    v
      |             TaskGroup consumers (1..4)
      |                    |
      |                    v
      |             asyncio.Semaphore
      |                    |
      |                    v
      |             ThreadPoolExecutor
      |             synthetic blocking I/O
      |             threading.Lock counters
      |                    |
      |                    v
      |             ProcessPoolExecutor
      |             spawn + pure CPU SHA-256
      |                    |
      |                    v
      |             deterministic results
      |                    |
      +------ queue.join / task_done / sentinels
                           |
                           v
                   sanitized JSON report
```

The queue expects one task_done call per completed item. ([3][doc-3])

## 2. Concurrency design decisions
**AsyncIO:** owns producer, queue, consumers and structured task lifetime. Asyncio tasks are cooperatively scheduled, not automatically parallel across cores.

**ThreadPoolExecutor:** isolates a synthetic blocking I/O adapter from the event loop. Worker functions may execute on different threads, so shared counters require a real `threading.Lock`.

**ProcessPoolExecutor:** isolates CPU-intensive deterministic hashing. Workers are top-level importable functions, and inputs/outputs are picklable dataclasses. Explicit `spawn` avoids inheriting multithreaded state through unsafe fork. Process startup and IPC overhead can dominate small workloads; benchmark before deploying.

**Queue:** `asyncio.Queue(maxsize=N)` bounds queued events. `await queue.put` applies backpressure. Every successful `get` receives exactly one `task_done` in `finally`. One private sentinel per consumer initiates normal shutdown.

**Semaphore:** caps simultaneous thread/process work. The semaphore does not limit already-created task count; input is separately capped.

An asyncio semaphore limits concurrent acquisitions. ([4][doc-4]) The spawn start method starts a fresh Python interpreter. ([5][doc-5])

## 3. Correctness and safety contracts
- Fail input validation before opening executors.
- Reject unknown engines, wrong metric units, nonfinite values and unsafe service names.
- Reject duplicate engine/service pairs and more than 40 events.
- Limit workers to 1–4 and queue size to 1–16.
- Use deterministic result sorting independent of scheduling.
- Keep CPU assessment pure. The thread adapter records reads and failures under a lock.
- Publish no partial report on TaskGroup failure.
- Report thread read/failure counts and the peak depth sampled after data puts. Shutdown tokens are excluded. Compare sorted results and counts when testing repeatability.
- Never include credentials, network endpoints or worker PIDs in reports.

A thread lock allows one holder at a time. ([6][doc-6])

## 4. Deadlines, cancellation and limitations
`asyncio.timeout` cancels the current async scope cooperatively. It does **not** kill synchronous thread workers or process-pool workers. Executor context managers wait for running work at shutdown, potentially exceeding the apparent deadline. This capstone bounds input size and CPU iterations to limit normal work, but **does not provide a hard wall-clock execution guarantee**. Production systems requiring a hard kill need supervised subprocesses, driver-level I/O timeouts and tested termination/cleanup policies. Cancellation of `run_in_executor` futures does not stop already-running work.

The timeout starts after input validation and executor construction. It covers the task group, including time spent awaiting executor results. Synchronous pool shutdown happens outside that scope and can block the event loop. This design is for a short standalone command. A service sharing its loop with other requests would need separate ownership of pool shutdown.

An asyncio timeout context converts its cancellation into TimeoutError outside the context. ([7][doc-7]) A context-managed executor waits for pending work during normal shutdown. ([1][doc-1])

run_in_executor schedules work in an executor. ([8][doc-8])

## 5. Observability and reliability
Collect queue peak depth, accepted/processed event counts, thread I/O failures, task failures, end-to-end latency, per-stage duration, timeout rate, process worker restarts, memory RSS and CPU quota pressure. The sample reports a small safe subset; extend with Prometheus/OpenTelemetry in a real deployment. Synthetic warning/critical thresholds are for training, not production SLOs.

| Engine | Metric | Warning | Critical |
|---|---|---:|---:|
| PostgreSQL | replication_lag seconds | 30 | 120 |
| Elasticsearch | search_latency milliseconds | 200 | 500 |
| Kafka | consumer_lag messages | 1,000 | 10,000 |

A thread event lets one thread signal others through a shared flag. ([6][doc-6]) Kafka exposes consumer lag metrics for monitoring. ([9][doc-9])

PostgreSQL reports backend state and waits through pg_stat_activity. ([10][doc-10]) Additional replicas may increase search throughput depending on available resources. ([11][doc-11])

## 6. Failure modes
| Failure | Detection | Mitigation |
|---|---|---|
| Queue saturation | High depth, slow puts | Backpressure and capacity review |
| Unfinished queue work | join hangs | Ensure task_done exactly once |
| Race condition | Wrong thread counters | Lock shared invariant |
| Process startup failure | BrokenProcessPool / spawn error | Main guard, importable worker |
| Serialization failure | Pickling error | Immutable picklable DTOs |
| Worker crash | TaskGroup ExceptionGroup | Fail batch, rebuild pool |
| Deadline exceeded | TimeoutError | Bound adapters and supervise |
| Memory exhaustion | RSS/cgroup alerts | Reduce workers and task budgets |
| Partial output | Count mismatch | Reject batch, never report healthy |
| Credential exposure | Unexpected fields | Strict allowlist and redaction |

A TaskGroup waits for its tasks when the context exits. ([7][doc-7])

## 7. Production runbooks
**Queue overload:** pause intake, inspect producer and consumer rates, validate downstream health, reduce batch size, replay only idempotent telemetry.

**Thread race or I/O hang:** collect thread stacks, inspect lock scope and driver timeouts, restore a known-good adapter and rerun stress tests.

**Process crash or memory pressure:** inspect worker exit codes, RSS, cgroup limits and pickling errors; restart a fresh pool and lower concurrency.

**Cancellation/timeout:** inspect active tasks and executor workers, enforce external hard-stop policy where needed, and verify cleanup.

**Corrupt telemetry:** quarantine the source export, reject partial reports, validate schemas and replay offline fixtures.

**Rollback:** restore previous code and budgets, run full unit and integration tests, verify deterministic results, and resume scheduled operations only after acceptance.

## 8. Acceptance gates
See [Chapter 060 Capstone Lab](labs/060-advanced-python-concurrency-capstone-sre-dbre-lab.md) for complete executable source, tests, incident simulations and a 100-point rubric. Require at least 90/100, all safety tests passing, and independent verification of test execution before production promotion.

**Part 06 completion:** Chapter 060 completes Chapters 051–060.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [concurrent.futures — Launching parallel tasks][doc-1]
2. Python 3.12 — [Built-in Functions][doc-2]
3. Python 3.12 — [Queues][doc-3]
4. Python 3.12 — [Synchronization Primitives][doc-4]
5. Python 3.12 — [multiprocessing — Process-based parallelism][doc-5]
6. Python 3.12 — [threading — Thread-based parallelism][doc-6]
7. Python 3.12 — [Coroutines and Tasks][doc-7]
8. Python 3.12 — [Event Loop][doc-8]
9. Apache Kafka 4.1 — [Monitoring][doc-9]
10. PostgreSQL current — [The Cumulative Statistics System][doc-10]
11. Elastic — [Tune Elasticsearch for search speed][doc-11]

### Additional reading for the chapter and lab

12. Python 3.12 — [Developing with asyncio][doc-12]
13. Prometheus — [Metric types][doc-13]
14. OpenTelemetry — [Instrumentation][doc-14]
15. Python 3.12 — [unittest — Unit testing framework][doc-15]
16. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-16]
17. Python 3.12 — [py\_compile — Compile Python source files][doc-17]
18. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-18]
19. Python 3.12 — [io — Core tools for working with streams][doc-19]

[doc-1]: https://docs.python.org/3.12/library/concurrent.futures.html
[doc-2]: https://docs.python.org/3.12/library/functions.html
[doc-3]: https://docs.python.org/3.12/library/asyncio-queue.html
[doc-4]: https://docs.python.org/3.12/library/asyncio-sync.html
[doc-5]: https://docs.python.org/3.12/library/multiprocessing.html
[doc-6]: https://docs.python.org/3.12/library/threading.html
[doc-7]: https://docs.python.org/3.12/library/asyncio-task.html
[doc-8]: https://docs.python.org/3.12/library/asyncio-eventloop.html
[doc-9]: https://kafka.apache.org/41/operations/monitoring/
[doc-10]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-11]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-12]: https://docs.python.org/3.12/library/asyncio-dev.html
[doc-13]: https://prometheus.io/docs/concepts/metric_types/
[doc-14]: https://opentelemetry.io/docs/languages/python/instrumentation/
[doc-15]: https://docs.python.org/3.12/library/unittest.html
[doc-16]: https://docs.python.org/3.12/library/argparse.html
[doc-17]: https://docs.python.org/3.12/library/py_compile.html
[doc-18]: https://docs.python.org/3.12/library/pathlib.html
[doc-19]: https://docs.python.org/3.12/library/io.html

---

[Previous · 059](059-python-advanced-asyncio-synchronization-resilient-concurrency.md) · [Part 6 directory](../README.md#part-6) · [Next · 061](../07-testing-debugging-code-quality/061-python-testing-foundations-unittest-pytest.md)
