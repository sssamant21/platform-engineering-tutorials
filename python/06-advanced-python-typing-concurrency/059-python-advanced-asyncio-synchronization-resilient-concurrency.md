# Chapter 059 — Advanced AsyncIO Synchronization and Resilient Concurrency

## Limit concurrency

```python
import asyncio

async def main():
    slots = asyncio.Semaphore(1)
    async with slots:
        print(slots.locked())

asyncio.run(main())
```

Expected output is `True`.

One acquisition consumes the only slot. Repeat with two slots.

An asyncio semaphore limits concurrent acquisitions. ([1][doc-1])

## Release a slot after an error

One scanner is available. A failed scan should leave it ready for the next book.

```python
import asyncio

async def main():
    scanner = asyncio.Semaphore(1)
    try:
        async with scanner:
            print(scanner.locked())
            raise ValueError("Unreadable label")
    except ValueError as error:
        print(error)
    print(scanner.locked())

asyncio.run(main())
```

Expected output

```text
True
Unreadable label
False
```

The context manager releases the permit as the exception leaves the block. Try two permits. `locked()` tells you whether another acquire would have to wait. It does not count active tasks.

[Python reference · asyncio-sync](https://docs.python.org/3.12/library/asyncio-sync.html) · [Reading club project](reading-lists/README.md)

[Course directory](../README.md) · [Next example](../06-advanced-python-typing-concurrency/060-advanced-python-concurrency-capstone.md)

## Optional engineering extension

**Part 06 — Advanced Python, Typing and Concurrency | Python 3.11+ | 6–8 hours**

## Objectives
Implement correct coordination with `asyncio.Lock`, `Event`, `Condition`, `Semaphore`, and `Barrier`; prevent coroutine races; apply bounded retries and deadlines; use `TaskGroup` to contain failures; and instrument an offline SRE/DBRE telemetry workflow.

## 1. Concurrency is not automatically thread safety
Coroutines usually switch at `await` points, but interleavings can still violate shared-state invariants. A read–await–write sequence can lose updates. Async synchronization primitives protect tasks on one event loop; they are **not** OS-thread synchronization primitives. Use `threading.Lock` when multiple threads share data.

## 2. Lock
```python
import asyncio

async def main():
    counters = {"processed": 0}
    lock = asyncio.Lock()
    async with lock:
        counters["processed"] += 1
    print(counters["processed"])

asyncio.run(main())
```
Protect an invariant, not an entire network call. Never hold a lock across slow I/O. `asyncio.Lock` acquisition is documented as fair among waiting tasks, but do not build strict global scheduling guarantees around this.

## 3. Event
`asyncio.Event` is a one-to-many readiness signal. `set()` wakes waiters and stays set until `clear()`. It is not a counting semaphore or durable message queue; consumers can miss transient state changes if a producer clears it prematurely.

## 4. Condition
`asyncio.Condition` combines a lock with notifications. Always wait using `wait_for(predicate)` while holding the condition; a notification alone does not prove that the desired state is true. The lab implements a versioned readiness condition and demonstrates waiting for a minimum version.

## 5. Semaphore
A semaphore bounds active work. Use `async with semaphore` so permits are released even on exceptions. Avoid holding a permit during retry backoff; doing so wastes capacity and can cause starvation. A semaphore does not bound the number of queued tasks; cap submission separately.

A bounded semaphore rejects releases above its initial capacity. ([1][doc-1])

## 6. Barrier
`asyncio.Barrier(parties)` coordinates a fixed number of tasks at a phase boundary. Every participant must reach the barrier, or peers may wait indefinitely. Wrap barriers in deadlines and handle cancellation/broken-barrier behavior. Prefer queues or events for open-ended producer–consumer systems.

Cancelling a task while an asyncio barrier is filling reduces the waiting count. It leaves the barrier usable and does not reduce the required number of parties. If the group can no longer assemble, `await barrier.abort()` wakes waiting peers with `BrokenBarrierError`. Give the whole exercise a deadline.

## 7. Retry engineering
Retries are safe only for idempotent operations or operations with deduplication guarantees. The lab retries **synthetic read-only** telemetry, limits attempts to 1–4, and applies small exponential backoff. In production, use jitter, a total deadline, per-attempt timeouts, rate limits and a circuit breaker where appropriate. Never automatically retry a database write whose outcome is unknown.

## 8. Structured concurrency and deadlines
`asyncio.TaskGroup` owns child tasks and cancels siblings after a non-cancellation failure. Ordinary failures are collected in an `ExceptionGroup`. See Chapter 057 for the special handling of base exceptions and interrupts. `asyncio.timeout` enforces a cooperative deadline; blocking synchronous I/O and cancellation suppression can prevent prompt shutdown. Always preserve `CancelledError` and verify cleanup.

An asyncio timeout context converts its cancellation into TimeoutError outside the context. ([2][doc-2]) In Python 3.12, CancelledError derives from BaseException. ([3][doc-3])

## 9. Architecture
```text
synthetic PostgreSQL / Elasticsearch / Kafka telemetry
  -> strict validation
  -> TaskGroup + overall timeout
  -> Semaphore (bounded active I/O)
  -> retry loop (bounded attempts, exponential backoff)
  -> Lock-protected counters
  -> deterministic sorted JSON report
  -> optional Event / Condition readiness and Barrier phase lab
```

| Engine | Metric | Warning | Critical |
|---|---|---:|---:|
| PostgreSQL | replication_lag seconds | 30 | 120 |
| Elasticsearch | search_latency milliseconds | 200 | 500 |
| Kafka | consumer_lag messages | 1,000 | 10,000 |

All readings, thresholds and failures are synthetic. No live datastore access.

A TaskGroup waits for its tasks when the context exits. ([2][doc-2]) Kafka exposes consumer lag metrics for monitoring. ([4][doc-4])

PostgreSQL reports backend state and waits through pg_stat_activity. ([5][doc-5]) Additional replicas may increase search throughput depending on available resources. ([6][doc-6])

## 10. Troubleshooting
| Symptom | Root cause | Mitigation |
|---|---|---|
| Lost counters | Unsynchronized read–await–write | Lock the invariant |
| Event waiter hangs | Event never set or cleared early | Inspect signal lifecycle |
| Condition waiter hangs | Wrong predicate or missed notification | Predicate + notify under lock |
| Semaphore exhaustion | Permit leaked or slow I/O | Use async context manager and timeouts |
| Barrier hangs | Participant missing | Fixed parties and deadline |
| Retry storm | No budget or jitter | Bound attempts, backoff, rate limit |
| Partial results | Worker failure | Fail closed with TaskGroup |
| Slow shutdown | Blocking call ignores cancellation | Async driver and I/O timeout |

## 11. Production runbooks
**Deadlock or stuck condition:** capture task stacks and lock ownership, inspect predicates and notification ordering, then restore a known-good implementation.

**Retry storm:** disable retries, preserve read-only fallback, inspect downstream error rates, apply bounded backoff and rate limits.

**Semaphore saturation:** measure wait time and active permits, reduce input, identify slow adapters and tune bounded concurrency.

**Cancellation incident:** inspect TaskGroup errors, preserve cancellation propagation and validate cleanup.

**Rollback:** restore previous concurrency and retry budgets, rerun deterministic synthetic tests, and compare output.

## 12. Hands-on lab
[Chapter 059 — Advanced AsyncIO Synchronization SRE/DBRE Lab](labs/059-advanced-asyncio-synchronization-sre-dbre-lab.md) includes complete Python source, automated tests, failure injection, troubleshooting, runbooks and a 100-point assessment.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Synchronization Primitives][doc-1]
2. Python 3.12 — [Coroutines and Tasks][doc-2]
3. Python 3.12 — [Exceptions][doc-3]
4. Apache Kafka 4.1 — [Monitoring][doc-4]
5. PostgreSQL current — [The Cumulative Statistics System][doc-5]
6. Elastic — [Tune Elasticsearch for search speed][doc-6]

### Additional reading for the chapter and lab

7. Python 3.12 — [Developing with asyncio][doc-7]
8. Python 3.12 — [unittest — Unit testing framework][doc-8]
9. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-9]
10. Python 3.12 — [py\_compile — Compile Python source files][doc-10]

[doc-1]: https://docs.python.org/3.12/library/asyncio-sync.html
[doc-2]: https://docs.python.org/3.12/library/asyncio-task.html
[doc-3]: https://docs.python.org/3.12/library/asyncio-exceptions.html
[doc-4]: https://kafka.apache.org/41/operations/monitoring/
[doc-5]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-6]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-7]: https://docs.python.org/3.12/library/asyncio-dev.html
[doc-8]: https://docs.python.org/3.12/library/unittest.html
[doc-9]: https://docs.python.org/3.12/library/argparse.html
[doc-10]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 058](058-python-asyncio-queues-backpressure-streaming-pipelines.md) · [Part 6 directory](../README.md#part-6) · [Next · 060](060-advanced-python-concurrency-capstone.md)
