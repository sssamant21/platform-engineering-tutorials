# Chapter 058 — Python AsyncIO Queues, Backpressure and Streaming Pipelines

## Bound a queue

```python
import asyncio

async def main():
    queue = asyncio.Queue(maxsize=1)
    await queue.put("letter")
    print(queue.full(), await queue.get())
    queue.task_done()
    await queue.join()

asyncio.run(main())
```

Expected output is `True letter`.

A second put would wait for space. Try put_nowait before get and handle QueueFull.

A positive maxsize bounds an asyncio queue. ([1][doc-1])

## Give a waiting producer room

Think of a one-slot returns tray. The first book fills it. A second put has to wait until someone takes a book.

```python
import asyncio

async def main():
    tray = asyncio.Queue(maxsize=1)
    await tray.put("Atlas")
    waiting = asyncio.create_task(tray.put("Poems"))
    await asyncio.sleep(0)
    print(waiting.done())
    print(await tray.get())
    tray.task_done()
    await waiting
    print(await tray.get())
    tray.task_done()
    await tray.join()

asyncio.run(main())
```

Expected output

```text
False
Atlas
Poems
```

`get` frees a slot. `task_done` records completion. `join` waits for the unfinished count to reach zero. Change the capacity to two and predict the first line. The queue limits waiting items only.

The queue expects one task_done call per completed item. ([1][doc-1]) Awaiting asyncio.sleep suspends the current task so other tasks can run. ([2][doc-2])

[Python reference · asyncio-queue](https://docs.python.org/3.12/library/asyncio-queue.html) · [Reading club project](reading-lists/README.md)

[Course directory](../README.md) · [Next example](../06-advanced-python-typing-concurrency/059-python-advanced-asyncio-synchronization-resilient-concurrency.md)

## Optional engineering extension

**Part 06 — Advanced Python, Typing and Concurrency | Python 3.11+ | 6–8 hours**

## Learning outcomes
Design producer–consumer systems with `asyncio.Queue`, bounded memory, cooperative backpressure, correct `task_done()` / `join()` accounting, task cancellation, structured concurrency and graceful shutdown. Build an offline SRE/DBRE telemetry pipeline with deterministic reports and explicit failure policies.

## 1. Why queues matter for operations
An SRE poller may collect telemetry faster than a downstream analyzer or exporter can consume it. Without backpressure, the number of pending objects grows until the process exhausts memory. A bounded queue converts overload into producer waiting and makes capacity observable. Queue size is not a rate limit: set both concurrency and arrival-rate policies in production.

## 2. Queue API and invariants
```python
import asyncio

async def main():
    q = asyncio.Queue(maxsize=2)
    await q.put("item")       # suspends this task when full
    item = await q.get()      # suspends this task when empty
    try:
        print(item)
    finally:
        q.task_done()         # exactly once for every successful get()
    await q.join()            # waits for unfinished task count to reach zero

asyncio.run(main())
```
Calling `task_done()` too many times raises `ValueError`; calling it too few times makes `join()` hang. `join()` confirms acknowledgement, **not** successful processing: if a worker acknowledges failed work, your application must separately record that failure and avoid publishing a misleading success report.

## 3. Producer and consumer
A producer validates and enqueues immutable events. A consumer obtains events, processes them, records results and acknowledges every acquired item in a `finally` block. Keep the queue bounded and limit the number of consumer tasks. `asyncio.Queue` is designed for async tasks in one event loop; it is **not thread-safe** and must not be shared directly with OS threads.

## 4. Backpressure and fairness
`await queue.put(item)` suspends the producer when the queue reaches `maxsize`. This bounds queued items, but not items currently being processed, input already loaded into memory or downstream buffers. The lab uses an in-memory list capped at 100 items; a true large-scale streaming adapter should ingest incrementally with bounded parsing, byte limits and a fixed worker pool.

## 5. Structured concurrency with TaskGroup
Python 3.11 `asyncio.TaskGroup` scopes worker tasks and requests cancellation of its other workers when a worker raises an exception other than `CancelledError`. The lab places producer activity inside the same TaskGroup scope; producer validation failures cause the group to cancel consumers and wait for cleanup. TaskGroup reports worker failures through `ExceptionGroup`. The lab does not emit a partial report when a failure occurs.

A TaskGroup waits for its tasks when the context exits. ([2][doc-2])

## 6. Graceful shutdown
After producing all data, enqueue **one copy of a dedicated shutdown token per consumer**, await `queue.join()`, and let the TaskGroup wait for workers to exit. The lab uses a private singleton sentinel, compared with `is`. Every sentinel acquired by a worker is acknowledged. Do not enqueue shutdown tokens before producers finish. On error, rely on TaskGroup cancellation rather than attempting a normal sentinel drain of an incomplete pipeline.

## 7. Cancellation and timeouts
`asyncio.timeout` provides an overall operation deadline. On expiry, tasks are cancelled cooperatively and the outer scope raises `TimeoutError`. Avoid swallowing `CancelledError`. An async worker performing blocking synchronous I/O can still stall the loop. Use async drivers, per-request network timeouts and controlled shutdown budgets.

An asyncio timeout context converts its cancellation into TimeoutError outside the context. ([2][doc-2]) In Python 3.12, CancelledError derives from BaseException. ([3][doc-3])

A cancelled task can raise CancelledError at the next opportunity. ([2][doc-2])

## 8. Async queue lifecycle and Python versions
Python 3.13 introduced `Queue.shutdown()`, including immediate shutdown semantics; these APIs are not available in Python 3.11. This lab deliberately uses portable sentinels for Python 3.11+. For `shutdown(immediate=True)`, understand that it can release `join()` even if work was not completed, so it must not be treated as proof of successful processing.

The lab records queue depth immediately after each data item is added. It excludes shutdown tokens. This sampled peak can change with scheduling. Compare counts and sorted results across runs, and check the peak against the configured capacity separately. The input and output lists also consume memory. The lab limits the input to 100 events.

Python 3.13 added shutdown for asyncio queues. ([4][doc-4])

## 9. SRE/DBRE architecture
```text
synthetic PostgreSQL / Elasticsearch / Kafka readings
   -> strict schema validation
   -> producer (await queue.put)
   -> bounded asyncio.Queue (maxsize 1..32)
   -> 1..8 async consumers
   -> acknowledgement via task_done
   -> enqueue one sentinel per worker, then await queue.join()
   -> TaskGroup + overall timeout
   -> deterministic sanitized JSON summary
```

| Engine | Metric | Warning | Critical |
|---|---|---:|---:|
| PostgreSQL | replication_lag seconds | 30 | 120 |
| Elasticsearch | search_latency milliseconds | 200 | 500 |
| Kafka | consumer_lag messages | 1,000 | 10,000 |

All readings and thresholds are synthetic. The lab has no live infrastructure connections or writes.

Kafka exposes consumer lag metrics for monitoring. ([5][doc-5]) PostgreSQL reports backend state and waits through pg_stat_activity. ([6][doc-6])

Additional replicas may increase search throughput depending on available resources. ([7][doc-7])

## 10. Production capacity planning
Monitor queue depth, enqueue wait duration, oldest-item age, consumer utilization, processing rate, dropped/failed count and end-to-end latency. Use Little's Law as a sanity check for stable systems: average in-flight work ≈ arrival rate × average time in system. For example, 20 events/s with 0.25 s end-to-end latency implies roughly five events in the system on average. This does not determine safe burst capacity by itself.

Little’s law relates long-run average occupancy, arrival rate and time in the system under its stated conditions. ([8][doc-8])

## 11. Troubleshooting
| Symptom | Likely cause | Recovery |
|---|---|---|
| Producer stalled | Queue full, consumers too slow | Check depth and downstream latency |
| `queue.join()` hangs | Missing `task_done()` | Audit every successful `get()` |
| `task_done()` raises | Duplicate acknowledgement | Ensure exactly one call |
| Silent data loss | Acknowledging failed processing | Fail closed and record failure |
| Task leak | Workers not awaited | Use TaskGroup |
| Memory spike | Unbounded input or task creation | Bound input, queue and workers |
| Deadline exceeded | Slow consumer or blocking I/O | Inspect lag and enforce timeouts |
| Incomplete shutdown | Missing sentinel | Send one token per consumer |

## 12. Production runbooks
**Queue saturation:** identify the slow stage, reduce intake, validate consumer health, adjust bounded concurrency and replay only safe idempotent events.

**Stuck join:** inspect unfinished-task accounting and blocked consumers, stop new production, recover missing acknowledgements in a controlled test, and restart a known-good version.

**Cancellation storm:** inspect upstream deadlines, avoid suppressing cancellation, ensure async cleanup and reduce overloaded fan-out.

**Telemetry schema failure:** quarantine invalid input, fail the batch, fix exporter contract and replay synthetic fixtures before production rollout.

**Rollback:** restore previous queue capacity, consumer count and code; rerun backpressure, cancellation and shutdown tests.

## 13. Hands-on lab
[Chapter 058 — Async Queue and Backpressure SRE/DBRE Lab](labs/058-asyncio-queues-backpressure-streaming-sre-dbre-lab.md) includes complete executable source, tests, failure injection, runbooks and a 100-point assessment.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Queues][doc-1]
2. Python 3.12 — [Coroutines and Tasks][doc-2]
3. Python 3.12 — [Exceptions][doc-3]
4. Python 3.13 — [Queues][doc-4]
5. Apache Kafka 4.1 — [Monitoring][doc-5]
6. PostgreSQL current — [The Cumulative Statistics System][doc-6]
7. Elastic — [Tune Elasticsearch for search speed][doc-7]
8. John D. C. Little — [A Proof for the Queuing Formula L = λW][doc-8]

### Additional reading for the chapter and lab

9. Python 3.12 — [unittest — Unit testing framework][doc-9]
10. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-10]
11. Python 3.12 — [py\_compile — Compile Python source files][doc-11]

[doc-1]: https://docs.python.org/3.12/library/asyncio-queue.html
[doc-2]: https://docs.python.org/3.12/library/asyncio-task.html
[doc-3]: https://docs.python.org/3.12/library/asyncio-exceptions.html
[doc-4]: https://docs.python.org/3.13/library/asyncio-queue.html
[doc-5]: https://kafka.apache.org/41/operations/monitoring/
[doc-6]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-7]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-8]: https://fisherp.scripts.mit.edu/wordpress/wp-content/uploads/2015/11/ContentServer.pdf
[doc-9]: https://docs.python.org/3.12/library/unittest.html
[doc-10]: https://docs.python.org/3.12/library/argparse.html
[doc-11]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 057](057-python-asyncio-asynchronous-io.md) · [Part 6 directory](../README.md#part-6) · [Next · 059](059-python-advanced-asyncio-synchronization-resilient-concurrency.md)
