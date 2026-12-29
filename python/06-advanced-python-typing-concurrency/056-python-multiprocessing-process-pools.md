# Chapter 056 — Python Multiprocessing and Process Pools

## Map work across processes

```python
from concurrent.futures import ProcessPoolExecutor

if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=2) as pool:
        print(list(pool.map(abs, [-2, 3])))
```

Expected output is `[2, 3]`.

Save this as a script. Process startup can dominate small tasks. Compare ordinary map.

Process pool calls and return values must be picklable. ([1][doc-1])

## Compare two ways to count words

Save this as a Python file and run it from a terminal. New processes need to import the worker function safely.

```python
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context

def words(title):
    return len(title.split())

if __name__ == "__main__":
    titles = ["Blue Hills", "Atlas"]
    direct = list(map(words, titles))
    with ProcessPoolExecutor(2, mp_context=get_context("spawn")) as pool:
        parallel = list(pool.map(words, titles))
    print(direct, parallel == direct)
```

Expected output

```text
[2, 1] True
```

The guard keeps an imported copy from starting another pool. The comparison checks correctness. A tiny word count rarely justifies starting processes. Try longer titles and check that the two versions still agree.

Executor.map can overlap calls while yielding results in input order. ([1][doc-1])

[Python reference · concurrent.futures](https://docs.python.org/3.12/library/concurrent.futures.html) · [Reading club project](reading-lists/README.md)

[Course directory](../README.md) · [Next example](../06-advanced-python-typing-concurrency/057-python-asyncio-asynchronous-io.md)

## Optional engineering extension

**Part 06 — Advanced Python, Typing and Concurrency | Python 3.10+ | 6–8 hours**

## Learning objectives
Understand processes versus threads, CPU-bound workloads, `multiprocessing.Process`, `ProcessPoolExecutor`, pickling and serialization boundaries, worker isolation, process startup methods, task budgets, futures, timeouts, worker failure recovery and safe SRE/DBRE reporting.

## 1. Threads versus processes
Threads share process memory and often suit I/O-bound work. Separate processes have independent Python interpreters and address spaces; CPU-bound Python code can use multiple cores, subject to platform scheduling, container CPU quotas and serialization overhead. More processes are not automatically faster. Measure workload size, startup overhead, memory pressure, interprocess transfer and queueing.

## 2. multiprocessing.Process
```python
from multiprocessing import Process
def cpu_task():
    print("synthetic CPU work")
if __name__ == "__main__":
    process = Process(target=cpu_task)
    process.start()
    process.join(timeout=5)
    if process.is_alive():
        process.terminate()
        process.join()
        raise TimeoutError("worker did not finish within five seconds")
    if process.exitcode != 0:
        raise RuntimeError(f"worker exited with code {process.exitcode}")
```
A process is not a thread. It does not automatically share mutable Python objects. `terminate()` is abrupt and may leave locks, queues and external state inconsistent; it is a last-resort safety measure, not a normal shutdown mechanism.

## 3. ProcessPoolExecutor
```python
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context

def square(n: int) -> int:
    return n * n

if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=2, mp_context=get_context("spawn")) as pool:
        futures = [pool.submit(square, x) for x in (2, 3, 4)]
        print([future.result() for future in futures])
```

Keep submitted worker functions defined at module top level so they can be imported and pickled. Protect process-pool entrypoints with `if __name__ == "__main__":`, especially on Windows and when using spawn. Interactive shells and notebooks may not provide an importable `__main__`; run the lab as normal files.

An executor returns a Future when you submit work. ([1][doc-1])

## 4. Serialization and isolation
Pool tasks cross a serialization boundary. Arguments and return values must be picklable; lambdas, nested functions, open sockets, locks and live database connections are usually unsuitable. Never unpickle untrusted input. Prefer small immutable dataclasses or primitive data-transfer objects, validated before dispatch. Avoid copying large datasets into every task.

Unpickling untrusted data can execute arbitrary code. ([2][doc-2])

## 5. Start methods
`spawn` starts a fresh interpreter and is supported on Windows and POSIX. `forkserver` is available on supported POSIX systems. `fork` can be unsafe when inheriting a multithreaded parent with locked resources; do not use it casually in SRE tools. Platform defaults vary by Python version. The lab explicitly allows spawn or forkserver when supported.

Python 3.14 changed the default on supported POSIX platforms such as Linux to `forkserver`. Windows and macOS use `spawn` by default. The lab selects `spawn` explicitly. A listed start method can still fail if the environment denies a required operation, such as opening the local socket used by the fork server. Run the script as a file with the main guard in place.

Python 3.14 changed the default start method on supported POSIX systems to forkserver. ([3][doc-3]) The spawn start method starts a fresh Python interpreter. ([4][doc-4])

## 6. CPU-bound workloads
The lab uses repeated SHA-256 hashing to simulate CPU-heavy, deterministic telemetry fingerprinting. This is a teaching workload, **not** cryptographic signing or a benchmark proving process pools outperform threads. Workers classify synthetic PostgreSQL, Elasticsearch and Kafka metrics and return sanitized results.

hashlib provides SHA-256 digests. ([5][doc-5])

## 7. Deadlines and process lifecycle
`future.result(timeout=seconds)` limits the caller's wait, **not** the worker's execution. `future.cancel()` only cancels tasks that have not started. The `with ProcessPoolExecutor(...)` context waits for running tasks to finish, even after a timeout is raised. The lab uses bounded task iteration counts; production systems requiring a hard execution deadline must use process termination or an external supervisor with verified cleanup semantics. Python 3.14 adds `terminate_workers()` and `kill_workers()`; availability depends on interpreter version.

The lab checks each submitted future against one shared deadline with `wait`. Calling `result()` after completion propagates the worker’s actual exception. A cancel request may fail once the executor marks a job running, even before your function starts executing. Leaving the pool context waits for outstanding work.

A timeout on Future.result limits the caller’s wait. ([1][doc-1]) A Future cannot cancel a call that is already running. ([1][doc-1])

## 8. SRE/DBRE architecture
```text
synthetic telemetry job fixtures
  -> strict schema and resource-budget validation
  -> bounded ProcessPoolExecutor (1..4 workers)
  -> spawn-isolated CPU hashing + severity classification
  -> pickled immutable JobResult objects
  -> monotonic batch deadline and failure propagation
  -> sorted deterministic JSON report (no worker PIDs or secrets)
```

| System | Metric | Warning | Critical |
|---|---|---:|---:|
| PostgreSQL | replication_lag seconds | 30 | 120 |
| Elasticsearch | search_latency milliseconds | 200 | 500 |
| Kafka | consumer_lag messages | 1,000 | 10,000 |

Thresholds are synthetic, not production SLO policy.

Kafka exposes consumer lag metrics for monitoring. ([6][doc-6]) PostgreSQL reports backend state and waits through pg_stat_activity. ([7][doc-7])

Additional replicas may increase search throughput depending on available resources. ([8][doc-8])

## 9. Failure modes and troubleshooting
| Symptom | Cause | Response |
|---|---|---|
| Worker cannot start | Missing main guard or non-importable module | Run from .py with main guard |
| Pickling error | Lambda or unpicklable argument | Use top-level functions and DTOs |
| BrokenProcessPool | Worker exited unexpectedly | Fail batch, inspect exit reason, restart safely |
| High RSS | Too many workers or large arguments | Reduce pool and transfer size |
| Timeout but process persists | Future timeout is not termination | Use bounded jobs or supervisor |
| Slow performance | Startup/IPC overhead dominates | Benchmark and increase task granularity |
| Non-deterministic results | Completion-order aggregation | Sort before output |
| Corrupt data | Missing validation | Validate before serialization |

## 10. Production runbooks
**Worker crash:** stop accepting new jobs, inspect exit codes and resource limits, restart a fresh pool, and replay only safe idempotent work.

**CPU saturation:** inspect per-core utilization, cgroup quotas, process count and run queue; reduce workers or workload size.

**Memory pressure:** examine process RSS and input copying, reduce parallelism, and avoid shipping huge objects between workers.

**Timeout:** identify whether tasks are running or queued, cancel pending work, and use a supervisor if hard termination is required.

**Serialization failure:** inspect DTO schemas and importability; do not use pickle for untrusted input.

**Rollback:** restore previous worker budget and start method, rerun the offline suite and compare checksums.

## 11. Lab
[Chapter 056 — Process Pool SRE/DBRE Lab](labs/056-multiprocessing-process-pools-sre-dbre-lab.md) provides executable source, tests, failure simulations, runbooks and a 100-point assessment.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [concurrent.futures — Launching parallel tasks][doc-1]
2. Python 3.12 — [pickle — Python object serialization][doc-2]
3. Python 3.14 — [multiprocessing — Process-based parallelism][doc-3]
4. Python 3.12 — [multiprocessing — Process-based parallelism][doc-4]
5. Python 3.12 — [hashlib — Secure hashes and message digests][doc-5]
6. Apache Kafka 4.1 — [Monitoring][doc-6]
7. PostgreSQL current — [The Cumulative Statistics System][doc-7]
8. Elastic — [Tune Elasticsearch for search speed][doc-8]

### Additional reading for the chapter and lab

9. Python 3.12 — [threading — Thread-based parallelism][doc-9]
10. Python 3.14 — [concurrent.futures — Launching parallel tasks][doc-10]
11. Python 3.12 — [unittest — Unit testing framework][doc-11]
12. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-12]
13. Python 3.12 — [py\_compile — Compile Python source files][doc-13]

[doc-1]: https://docs.python.org/3.12/library/concurrent.futures.html
[doc-2]: https://docs.python.org/3.12/library/pickle.html
[doc-3]: https://docs.python.org/3.14/library/multiprocessing.html
[doc-4]: https://docs.python.org/3.12/library/multiprocessing.html
[doc-5]: https://docs.python.org/3.12/library/hashlib.html
[doc-6]: https://kafka.apache.org/41/operations/monitoring/
[doc-7]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-8]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-9]: https://docs.python.org/3.12/library/threading.html
[doc-10]: https://docs.python.org/3.14/library/concurrent.futures.html
[doc-11]: https://docs.python.org/3.12/library/unittest.html
[doc-12]: https://docs.python.org/3.12/library/argparse.html
[doc-13]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 055](055-python-threading-locks-concurrent-io.md) · [Part 6 directory](../README.md#part-6) · [Next · 057](057-python-asyncio-asynchronous-io.md)
