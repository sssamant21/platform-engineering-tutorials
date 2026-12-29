# Chapter 074 — Python Async HTTP Clients and Concurrent API Operations

## Simulate two responses

```python
import asyncio

async def fetch(page):
    await asyncio.sleep(0)
    return {"page": page}

async def main():
    print(await asyncio.gather(fetch(1), fetch(2)))

asyncio.run(main())
```

Expected output is `[{'page': 1}, {'page': 2}]`.

The fake client performs no HTTP calls. Add one failure and inspect what the caller receives.

## Wait for two independent shelves

Use an asynchronous task for each shelf. The simulated pause lets another task run. Only request pages together when neither depends on the other.

```python
import asyncio

async def count(shelf):
    await asyncio.sleep(0)
    return len(shelf)

async def main():
    async with asyncio.TaskGroup() as group:
        a = group.create_task(count(["Atlas", "Poems"]))
        b = group.create_task(count(["Birds"]))
    print(a.result() + b.result())

asyncio.run(main())
```

Expected output

```text
3
```

Save this as a script and run it with Python 3.11 or later. If a task raises an ordinary error, the group cancels unfinished siblings and waits for cleanup. The optional lab uses `gather` with explicit cleanup to preserve individual exceptions.

[Reference for this lesson](https://www.python-httpx.org/async/) · [Catalog project](catalog/README.md)

[Course directory](../README.md) · [Next example](../08-apis-networking-databases/075-python-socket-programming-dns-network-troubleshooting.md)

## Optional engineering extension

**Part 08 — APIs, Networking and Databases | Python 3.11+ | 10–14 hours**

## Outcomes
Build production-aware asynchronous SRE/DBRE HTTP collectors with `asyncio`, `httpx.AsyncClient`, bounded concurrency, connection pools, explicit timeouts, safe retries, cancellation, rate limiting and backpressure. Validate behavior using a disposable loopback HTTP service and deterministic automated tests.

## Architecture
```text
SRE scheduler -> bounded work queue -> N asyncio workers
    -> Semaphore (max in-flight requests)
    -> httpx.AsyncClient (pooled connections)
    -> timeout/retry/budget policy
    -> loopback synthetic PostgreSQL/Elasticsearch/Kafka HTTP API
    -> validated JSON -> structured results and counters
    -> cancellation/shutdown/drain
```

## 1. asyncio fundamentals
A definition using `async def` without `yield` defines a coroutine function. Calling it returns a coroutine object. An `await` can suspend the current task when the result is pending. An already available result may let the task continue immediately. Use `asyncio.create_task`, `TaskGroup`, `gather`, `Semaphore`, `Queue` and `asyncio.timeout` deliberately. Concurrency is not parallel CPU execution: blocking synchronous calls in the event loop stall all tasks. Offload blocking code with `asyncio.to_thread` when appropriate and use separate workers/processes for CPU-bound workloads.

## 2. httpx and aiohttp
`httpx.AsyncClient` offers async requests, pooling, explicit timeout/connection limits, optional HTTP/2 with the extra dependency, `http2=True` and server negotiation, and transport injection for tests. `aiohttp.ClientSession` is an alternative with a different API and connector configuration. Reuse clients for related calls; do not create a new client per request. Close clients via `async with`. Do not share mutable auth state indiscriminately.

## 3. Pooling and backpressure
Configure `httpx.Limits(max_connections=N, max_keepalive_connections=M)`. A semaphore limits in-flight application requests; pool limits cap connections. These protect different boundaries. A positive `maxsize` limits the items inside an `asyncio.Queue`. It does not limit the number of tasks waiting to put items or the memory used by those tasks. Bound the producer count as well. A queue may block producers; design shedding, expiry or admission control for overload. Expose queue depth, wait duration, active requests, error classes and drops with bounded-cardinality labels.

## 4. Timeouts, retries and deadlines
Configure connect, read, write and pool timeouts. Apply a total deadline using `asyncio.timeout` around the whole operation or batch. Retry only safe/idempotent requests and only documented transient statuses such as 429, 502, 503 and 504. Bound attempts, exponential backoff and jitter; respect bounded Retry-After when supported. Avoid retries from both transport and application layers. Cancellation should propagate; never swallow `asyncio.CancelledError` accidentally.

## 5. Cancellation and shutdown
Use `TaskGroup` for structured concurrency; the first child failure other than cancellation normally cancels remaining children. The group waits for them before raising grouped errors. KeyboardInterrupt and SystemExit are special cases. `asyncio.gather` has different failure/cancellation behavior; choose intentionally. During shutdown, stop producers, drain or discard queue according to SLO, cancel workers, close sessions and report incomplete items. Protect critical cleanup with `try/finally` but do not suppress cancellation.

The lab uses `gather`. By default it propagates the first exception while other tasks may continue. The `finally` block cancels and awaits unfinished siblings before closing the client. The semaphore covers the retry sleeps as well as requests. The 100-item cap bounds task creation. An asyncio deadline relies on cooperative cancellation and cleanup can take longer.

## 6. Rate limiting and fairness
Use semaphores for concurrency, token buckets for rate, and bounded queues for pending work. A semaphore alone is **not** a requests-per-second limiter. A per-client rate budget may be insufficient when multiple pods share one upstream quota. For multi-pod workloads, coordinate distributed quotas or conservative per-replica limits.

## 7. Security
For remote endpoints require HTTPS with certificate and hostname verification, trusted host/path allowlists, strict redirect handling and scoped credentials. Never log tokens, query secrets or raw response bodies. The lab intentionally permits only `http://127.0.0.1` and uses synthetic data; do not copy that exception into production.

## 8. Production incident simulations
1. PostgreSQL lag endpoint slows down; async read timeout prevents hangs.
2. Elasticsearch telemetry returns 503 then recovers with bounded retry.
3. Kafka lag API responds 429; throttle and avoid retry storms.
4. Pool exhaustion causes PoolTimeout; inspect connection limits.
5. Producer floods work queue; backpressure prevents memory blowup.
6. A worker is cancelled during sleep; cancellation propagates and resources close.
7. One TaskGroup task fails; siblings are cancelled predictably.
8. API responds with malformed JSON or wrong units; fail contract.
9. Event loop is blocked by `time.sleep`; replace with `asyncio.sleep`.
10. Request limit is exceeded; semaphore prevents concurrency spikes.
11. Global deadline expires; outstanding tasks are cancelled.
12. TLS certificate fails; repair trust, never disable verification.
13. Multiple pods exceed shared rate limit; coordinate quotas.
14. Unbounded retry loop amplifies outage; enforce attempt and time budgets.

## 9. Troubleshooting
| Symptom | Cause | Safe response |
|---|---|---|
| Event-loop lag | Blocking sync I/O or CPU work | Use async I/O, offload blocking calls |
| PoolTimeout | Pool saturation | Bound concurrency, inspect connection reuse |
| ReadTimeout | Slow upstream | Tune budgets based on SLO, reduce payload |
| 429 | Shared quota exceeded | Rate limiter, bounded backoff |
| Queue growth | Arrival rate > service rate | Bounded queue and load shedding |
| Cancelled tasks leak resources | Missing cleanup | Use `async with` and `finally` |
| Partial results | TaskGroup cancellation | Track completed/failed work and retry safely |
| TLS failure | Certificate or hostname | Repair trust, never bypass |
| High memory | Unbounded tasks/results | Batch, stream and cap work |

## 10. Production runbooks
**429/503 surge:** cap concurrent requests, reduce poll frequency, inspect upstream saturation, enforce retry budgets and restore known-good client settings.

**Queue overload:** inspect queue depth and service rate, pause producers or shed noncritical work, increase capacity only after identifying bottleneck.

**Cancellation incident:** inspect shutdown deadlines and task lifecycle, verify cleanup and ensure partial work is auditable.

**Pool exhaustion:** compare worker concurrency to connection limits, inspect keepalive reuse and identify slow consumers.

**Rollback:** restore approved client/concurrency settings, rerun synthetic integration tests, validate production SLO and document approval.

## 11. Lab
[Chapter 074 — Async HTTP and Concurrency SRE/DBRE Lab](labs/074-async-http-concurrency-sre-dbre-lab.md) contains complete `httpx` client and disposable loopback server, unit/integration tests, concurrency-limit assertions, retry and cancellation drills, CI template, runbooks and a 100-point acceptance rubric.

---

[Previous · 073](073-python-http-requests-sessions-pagination-resilient-api-integrations.md) · [Part 8 directory](../README.md#part-8) · [Next · 075](075-python-socket-programming-dns-network-troubleshooting.md)
