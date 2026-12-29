# Chapter 107 — Python High-Performance Concurrency, Async and Parallel Processing

## Local exercise

Process eight synthetic messages with two workers. Preserve input order in the result and compare it to a sequential run.

## Preserve message order

```python
from concurrent.futures import ThreadPoolExecutor

messages = [f"note {i}" for i in range(8)]
expected = [message.upper() for message in messages]
with ThreadPoolExecutor(max_workers=2) as pool:
    results = list(pool.map(str.upper, messages))
print(len(results), results == expected)
```

Expected output

```text
8 True
```

The pool returns results in input order even if tasks finish in a different order. Tiny string operations usually need only a simple loop. Here the goal is to test ordering.

ThreadPoolExecutor runs submitted calls in a pool of threads. ([1][doc-1])

[Python reference · concurrent.futures](https://docs.python.org/3.12/library/concurrent.futures.html)

[Course directory](../README.md) · [Extended lab](labs/107-high-performance-concurrency-async-parallel-processing-sre-dbre-lab.md) · [Next example](108-python-production-observability-tracing-reliability-engineering.md)

## Optional engineering extension

**Part 11 — Production Security and Performance | Chapter 107/120 | Python 3.11+**

[Complete SRE/DBRE lab](labs/107-high-performance-concurrency-async-parallel-processing-sre-dbre-lab.md) · [Executable project](labs/107/README.md)

## Learning objectives

Design bounded Python concurrency for I/O and CPU workloads; select threads, processes, `asyncio`, and `concurrent.futures`; understand CPython's GIL and free-threaded builds; prevent races, deadlocks, starvation, queue explosions and resource exhaustion; benchmark and operate safe SRE/DBRE workloads.

## Architecture

```text
HTTP/Kafka/CronJob ingress -> admission control -> bounded queue
                                              |
                         +--------------------+--------------------+
                         |                    |                    |
                  asyncio tasks       thread I/O pool       process CPU pool
                         |                    |                    |
                  nonblocking DB        blocking SDKs       CPU transformations
                  and HTTP clients      and file I/O        / parsing
                         +--------------------+--------------------+
                                              |
                            per-backend concurrency budgets
                                              |
                  metrics: inflight, queue, wait, p95/p99, errors
                                              |
                       SLO-based throttle / cancel / rollback
```

A Future cannot cancel a call that is already running. ([1][doc-1])

## 1. Concurrency versus parallelism

Concurrency is overlapping work or making progress across tasks; parallelism is simultaneous execution on multiple compute resources. Async tasks can multiplex one thread, threads can overlap I/O, and process pools can use multiple CPU cores. More workers can increase context switching, contention, memory and downstream saturation. Size pools from workload and resource measurements rather than fixed folklore.

Calling start schedules a thread’s run method in a separate thread of control. ([2][doc-2])

## 2. GIL and free-threaded Python

Traditional CPython builds use a Global Interpreter Lock that generally prevents multiple Python threads from executing Python bytecode simultaneously. Blocking I/O and many native extensions release the GIL; threads remain useful for I/O. CPU-heavy pure Python often benefits from multiprocessing, vectorized native code or specialized workers.

Free-threaded CPython builds (introduced experimentally in Python 3.13, with evolving support) can disable the GIL but have compatibility, overhead and extension-safety considerations. **Do not assume all Python deployments are free-threaded**; inspect interpreter/build configuration and test third-party libraries. Shared mutable state still needs synchronization even without the GIL.

Some extension modules can re-enable the GIL in a free-threaded build. ([3][doc-3]) PEP 703 describes making the CPython GIL optional. ([4][doc-4])

In standard CPython 3.12 the GIL limits simultaneous execution of Python bytecode. ([2][doc-2])

## 3. threading and synchronization

Use `threading.Lock`, `RLock`, `Semaphore`, `Event`, `Condition` and thread-safe queues deliberately. Keep critical sections short, enforce consistent lock ordering and avoid I/O while holding locks. Protect read-modify-write state; apparent atomicity in one CPython version is not a portability guarantee. Set worker limits and use explicit shutdown.

Common failures: races, lost updates, lock inversion/deadlock, thread leaks, unbounded executor queues, thread starvation and context propagation mistakes.

A thread lock allows one holder at a time. ([2][doc-2])

## 4. concurrent.futures

`ThreadPoolExecutor` handles blocking I/O; `ProcessPoolExecutor` isolates CPU-bound Python work. Use `with` for lifecycle cleanup, `Future.result(timeout=...)` when appropriate, and carefully handle exceptions. `Executor.map` may buffer submissions depending on version/options, so **use explicit bounded submission for large or untrusted iterables**. Avoid nested waits on the same saturated executor and process-pool submission of non-picklable callables.

Process pools require picklable top-level functions, guarded `if __name__ == "__main__"` entrypoints, awareness of start methods, startup costs, serialization and per-process memory. Kubernetes CPU quotas may make more workers counterproductive.

In Python 3.11–3.13, `Executor.map` collects the input eagerly. Python 3.14 adds `buffersize` and changes the default process start method away from fork. Keep worker functions importable and protect the entry point. A timeout on `Future.result` limits the caller’s wait. A running job can continue, and leaving the pool context waits for shutdown.

A context-managed executor waits for pending work during normal shutdown. ([1][doc-1]) Python 3.14 added buffersize to Executor.map. ([5][doc-5])

## 5. asyncio fundamentals

The event loop cooperatively schedules coroutines at `await` points. `asyncio.gather`, `TaskGroup` (3.11+), semaphores, queues and cancellation support structured concurrent work. Use async-aware drivers and clients. Calling synchronous database SDKs, `time.sleep` or CPU-heavy functions in the event loop blocks other requests. Move blocking calls to `asyncio.to_thread` or a properly bounded executor, but remember that thread offload is not automatic CPU parallelism.

Awaiting asyncio.sleep suspends the current task so other tasks can run. ([6][doc-6]) asyncio.run cannot run inside another running event loop in the same thread. ([7][doc-7])

## 6. Cancellation, deadlines and timeouts

A timeout should enforce an end-to-end deadline and budget downstream retries. `asyncio.wait_for` requests cancellation on timeout; cancellation may take time if the task suppresses it. Catch `CancelledError` for cleanup and normally re-raise; do not swallow it and continue unsafe work. Make cleanup idempotent, release semaphores/connections in `finally`, and treat remote operations as possibly completed even when the local client timed out.

Task cancellation delivers CancelledError at a cancellation opportunity. ([8][doc-8]) An asyncio timeout context converts its cancellation into TimeoutError outside the context. ([6][doc-6])

## 7. Backpressure and queueing

Bound both active work and waiting work. Use `asyncio.Semaphore` to cap concurrent I/O, bounded `asyncio.Queue(maxsize=N)` for producer/consumer pipelines, and `queue.Queue(maxsize=N)` for threads. When saturated, block producers, reject requests with appropriate retry guidance, or shed noncritical load. Never replace a bounded active-task limit with an unlimited backlog.

For a stable system, Little’s Law relates average items in the system L to effective arrival rate λ and average time in that system W, including queueing. At 20 admitted requests per second and 0.2 seconds each, L averages four requests. Use the same system boundary for all three measurements. Queue growth indicates sustained demand exceeds service capacity; increasing concurrency can worsen database locks or threadpool rejection.

The lab submits one small batch at a time to bound waiting tasks as well as active workers. A semaphore alone would allow a large backlog. Batches preserve order and may wait for a slow member. Returned values still occupy memory proportional to total results. Stream results to a bounded consumer when the input is large.

An asyncio semaphore limits concurrent acquisitions. ([9][doc-9]) A positive maxsize bounds an asyncio queue. ([10][doc-10])

An overloaded service can reject requests to protect capacity. ([11][doc-11])

## 8. Resource limits and operational budgets

Limit CPU, memory, file descriptors, threads, processes, connection pools, API rate and Kafka partitions. In Kubernetes, observe cgroup CPU throttling, OOM kills and pod resource requests/limits. Ensure Python worker pools and backend connections do not exceed database capacity across all replicas. Apply jittered bounded retries, circuit breakers, idempotency keys and shutdown draining.

## 9. Benchmarking and tail latency

Benchmark serial, threaded, process and async implementations on representative workloads. Record interpreter, CPU cores/quota, pool size, dataset, warmup, duration, throughput, errors, p50/p95/p99 and RSS. Distinguish synthetic sleep-based I/O demos from real service performance. Processes may lose to serial execution on tiny jobs because of IPC overhead. Do not average per-pod p99 to obtain fleet p99.

## 10. SRE/DBRE production scenarios

**PostgreSQL pool exhaustion:** a Python API's 20 replicas each open 40 connections against a 300-connection limit. Calculate aggregate worst-case demand (800), cap per-replica pools and apply request backpressure. Inspect `pg_stat_activity`, locks, pool wait and query latency. ()

**Elasticsearch search rejection:** unbounded async fanout triggers threadpool rejections and I/O pressure. Limit concurrent searches, shrink page sizes, honor 429 retry budgets and inspect shard/IO metrics. ()

**MongoDB pool wait:** blocked client calls in the event loop stall unrelated requests. Choose compatible async clients or bounded thread offload; inspect pool wait and index plans. ()

**Kafka consumer lag:** CPU-heavy deserialization delays polling/heartbeats. Separate CPU workers, bound inflight records, preserve partition ordering and offset commit semantics. ()

**Kubernetes throttling:** process pool sized to host CPUs exceeds pod CPU quota; tune worker count using actual quota and profile throughput.

Kafka exposes consumer lag metrics for monitoring. ([12][doc-12]) Elasticsearch thread pools can queue work before execution. ([13][doc-13])

PyMongo can cap connections per pool with maxPoolSize. ([14][doc-14]) The max_connections setting limits concurrent database connections. ([15][doc-15])

## 11. Troubleshooting and runbooks

**Deadlock:** capture thread stacks, identify lock ownership/order, stop new admissions, recover safely and reproduce under tests.

**Event-loop stall:** measure loop delay, identify blocking synchronous code and move to bounded offload.

**Runaway tasks:** inspect task counts and cancellation propagation; stop admission and drain with a deadline.

**Process pool failure:** check pickling, worker crashes, memory, startup method and shutdown; replay idempotently.

**Connection pool exhaustion:** inspect backend capacity, aggregate replica count, pool waits, leaked connections and retry storms.

**Queue saturation:** cap backlog, shed load and restore downstream health rather than scaling blindly.

**Incident recovery:** preserve metrics/traces, limit blast radius, roll back worker/pool changes and verify p95/p99/error budgets.

An incident commander coordinates the response. ([16][doc-16])

## 12. Executable labs

The [complete SRE/DBRE lab](labs/107-high-performance-concurrency-async-parallel-processing-sre-dbre-lab.md) and [project](labs/107/README.md) implement bounded thread/process pools, async semaphore, cancellation, timeouts, lock-protected counters, backpressure, deterministic percentiles, microbenchmarks and synthetic incident diagnosis. They include automated tests, guided production simulations and a 100-point final assessment.

**Validation boundary:** No live database/cloud calls, no production load tests and no claims of measured speedups. The local simulator tests passed on Linux. See the course status for remaining integration and independent review work.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [concurrent.futures — Launching parallel tasks][doc-1]
2. Python 3.12 — [threading — Thread-based parallelism][doc-2]
3. Python 3 — [Python support for free threading][doc-3]
4. Python PEPs — [PEP 703 – Making the Global Interpreter Lock Optional in CPython][doc-4]
5. Python 3.14 — [concurrent.futures — Launching parallel tasks][doc-5]
6. Python 3.12 — [Coroutines and Tasks][doc-6]
7. Python 3.12 — [Runners][doc-7]
8. Python 3 — [Coroutines and tasks][doc-8]
9. Python 3.12 — [Synchronization Primitives][doc-9]
10. Python 3.12 — [Queues][doc-10]
11. Google SRE — [Google SRE: Load Balancing with Client Side Throttling][doc-11]
12. Apache Kafka 4.1 — [Monitoring][doc-12]
13. Elastic — [Thread pool settings][doc-13]
14. MongoDB — [Connection Pools - PyMongo Driver - MongoDB Docs][doc-14]
15. PostgreSQL current — [Connections and Authentication][doc-15]
16. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-16]

### Additional reading for the chapter and lab

17. Python 3.12 — [multiprocessing — Process-based parallelism][doc-17]
18. Python 3.12 — [Glossary][doc-18]
19. Python 3.12 — [queue — A synchronized queue class][doc-19]
20. Python 3.14 — [multiprocessing — Process-based parallelism][doc-20]
21. Python 3.12 — [Developing with asyncio][doc-21]
22. Python 3.12 — [resource — Resource usage information][doc-22]
23. Kubernetes — [Resource Management for Pods and Containers][doc-23]
24. Python 3.12 — [timeit — Measure execution time of small code snippets][doc-24]
25. pyperf — [Python pyperf module][doc-25]
26. Python 3.12 — [statistics — Mathematical statistics functions][doc-26]
27. Google SRE — [Google SRE - Cascading Failures: Reducing System Outage][doc-27]
28. Python 3.12 — [unittest — Unit testing framework][doc-28]
29. Python 3.12 — [venv — Creation of virtual environments][doc-29]
30. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-30]
31. GitHub — [Secure use reference - GitHub Docs][doc-31]

[doc-1]: https://docs.python.org/3.12/library/concurrent.futures.html
[doc-2]: https://docs.python.org/3.12/library/threading.html
[doc-3]: https://docs.python.org/3/howto/free-threading-python.html
[doc-4]: https://peps.python.org/pep-0703/
[doc-5]: https://docs.python.org/3.14/library/concurrent.futures.html
[doc-6]: https://docs.python.org/3.12/library/asyncio-task.html
[doc-7]: https://docs.python.org/3.12/library/asyncio-runner.html
[doc-8]: https://docs.python.org/3/library/asyncio-task.html
[doc-9]: https://docs.python.org/3.12/library/asyncio-sync.html
[doc-10]: https://docs.python.org/3.12/library/asyncio-queue.html
[doc-11]: https://sre.google/sre-book/handling-overload/
[doc-12]: https://kafka.apache.org/41/operations/monitoring/
[doc-13]: https://www.elastic.co/docs/reference/elasticsearch/configuration-reference/thread-pool-settings
[doc-14]: https://www.mongodb.com/docs/languages/python/pymongo-driver/current/connect/connection-options/connection-pools/
[doc-15]: https://www.postgresql.org/docs/current/runtime-config-connection.html
[doc-16]: https://sre.google/sre-book/managing-incidents/
[doc-17]: https://docs.python.org/3.12/library/multiprocessing.html
[doc-18]: https://docs.python.org/3.12/glossary.html
[doc-19]: https://docs.python.org/3.12/library/queue.html
[doc-20]: https://docs.python.org/3.14/library/multiprocessing.html
[doc-21]: https://docs.python.org/3.12/library/asyncio-dev.html
[doc-22]: https://docs.python.org/3.12/library/resource.html
[doc-23]: https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/
[doc-24]: https://docs.python.org/3.12/library/timeit.html
[doc-25]: https://pyperf.readthedocs.io/en/latest/
[doc-26]: https://docs.python.org/3.12/library/statistics.html
[doc-27]: https://sre.google/sre-book/addressing-cascading-failures/
[doc-28]: https://docs.python.org/3.12/library/unittest.html
[doc-29]: https://docs.python.org/3.12/library/venv.html
[doc-30]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-31]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 106](106-python-application-performance-profiling-optimization.md) · [Part 11 directory](../README.md#part-11) · [Next · 108](108-python-production-observability-tracing-reliability-engineering.md)
