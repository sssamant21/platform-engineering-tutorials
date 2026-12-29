# Chapter 057 — Python AsyncIO and Asynchronous I/O

## Await two results

```python
import asyncio

async def main():
    values = await asyncio.gather(asyncio.sleep(0.01, result="A"), asyncio.sleep(0, result="B"))
    print(values)

asyncio.run(main())
```

Expected output is `['A', 'B']`.

gather returns results in argument order. Reverse the arguments.

## Wait for two lists together

Run the following async examples as scripts with Python 3.11 or later. Each task can let another task run while it waits.

```python
import asyncio

async def count(books):
    await asyncio.sleep(0)
    return len(books)

async def main():
    async with asyncio.TaskGroup() as group:
        ada = group.create_task(count(["Atlas", "Poems"]))
        bo = group.create_task(count(["Birds"]))
    print(ada.result() + bo.result())

asyncio.run(main())
```

Expected output

```text
3
```

`sleep(0)` gives other tasks a turn. It simulates a pause. On successful exit the group has waited for both results. Try an empty list for Bo. Calling `result()` too early can raise `InvalidStateError`.

[Python reference · asyncio-task](https://docs.python.org/3.12/library/asyncio-task.html) · [Reading club project](reading-lists/README.md)

[Course directory](../README.md) · [Next example](../06-advanced-python-typing-concurrency/058-python-asyncio-queues-backpressure-streaming-pipelines.md)

## Optional engineering extension

**Part 06 — Advanced Python, Typing and Concurrency | Python 3.11+ | 6–8 hours**

## Objectives
Explain the event loop, coroutines, `async`/`await`, task scheduling, `asyncio.gather`, structured concurrency with `TaskGroup`, deadlines, cancellation, `asyncio.Semaphore`, asynchronous context managers and safe operational resource cleanup. Implement an executable offline SRE/DBRE telemetry collector.

## 1. The event loop and cooperative scheduling
`asyncio` runs many waiting operations in a single event-loop thread by allowing coroutines to suspend at `await` points. Unlike threads, coroutine switches are normally cooperative. This is useful for high-concurrency I/O-bound tasks, but a blocking `time.sleep()`, synchronous database query or CPU-heavy loop inside a coroutine stalls the event loop.

```python
import asyncio

async def check_status() -> str:
    await asyncio.sleep(0.01)
    return "synthetic-ok"

if __name__ == "__main__":
    print(asyncio.run(check_status()))
```

`asyncio.run` creates and closes the event loop. Do not call it inside an already running loop; in notebooks, `await` the coroutine instead.

## 2. Coroutines, tasks and gather
Calling an `async def` function without `yield` produces a coroutine object. Its body runs when the coroutine is awaited or scheduled. An `async def` function containing `yield` produces an asynchronous generator instead. Iterate over that object with `async for`. `asyncio.create_task` schedules a coroutine. `asyncio.gather` waits for multiple awaitables and returns results in input order, even if completion order differs. With the default settings, `gather` propagates the first ordinary exception to its caller. The remaining awaitables continue running unless something else cancels them. Cancelling a still-pending `gather` cancels unfinished children. If `asyncio.run` ends immediately after the error, its shutdown can also cancel them. This makes explicit lifecycle management important.

## 3. TaskGroup and structured concurrency
Python 3.11 introduced `asyncio.TaskGroup`. It scopes child tasks so the parent does not exit the group until they finish or are cancelled and cleaned up. If a child raises an exception other than `CancelledError`, the group requests cancellation of the remaining children and waits for cleanup. Ordinary failures are collected in an `ExceptionGroup`. A `BaseExceptionGroup` can contain other base exceptions. The group re-raises `KeyboardInterrupt` or `SystemExit` directly after cleanup.

```python
import asyncio

async def main():
    async def check_status():
        await asyncio.sleep(0)
        return "ok"

    async with asyncio.TaskGroup() as group:
        first = group.create_task(check_status())
        second = group.create_task(check_status())
    print(first.result(), second.result())

asyncio.run(main())
```

Do not swallow `asyncio.CancelledError` without correctly restoring cancellation semantics; cleanup should generally run in `finally` or `__aexit__`.

## 4. Timeouts and cancellation
`asyncio.timeout(seconds)` defines a scope-level deadline. When reached, it cancels the current task and raises `TimeoutError` outside the timeout context. This is cooperative cancellation: a coroutine that blocks the event loop or suppresses cancellation can defeat expected deadlines. Use driver-level connect/read timeouts in addition to an overall operation deadline.

Catch `TimeoutError` outside `async with asyncio.timeout(...)`. The timeout manager converts the cancellation that it initiated when it exits. An unrelated cancellation should normally propagate as `CancelledError`. In the lab, a cancelled read still leaves the resource context and releases its semaphore permit.

## 5. Semaphore-based concurrency limits
`asyncio.Semaphore(N)` bounds the number of tasks simultaneously inside a critical I/O section. It does **not** bound the number of task objects created. The lab also caps submitted targets at 100. For unbounded streams, use a bounded queue and a fixed worker pool rather than creating one task per item.

## 6. Async resource lifecycle
`async with` invokes `__aenter__` and `__aexit__`. Async context managers can release connections, semaphores and sessions even when a task is cancelled. Cleanup that itself awaits can be cancelled again; production designs should establish explicit shutdown deadlines and test cleanup under cancellation.

```python
class Session:
    async def close(self):
        self.closed = True

    async def __aenter__(self):
        self.closed = False
        return self
    async def __aexit__(self, exc_type, exc, tb):
        await self.close()
        return False
```

## 7. Async generators and streaming
`async for` consumes an asynchronous iterator, and `async def` with `yield` defines an async generator. Use `contextlib.aclosing` to ensure cleanup when breaking early from a generator. For pipelines, bounded queues provide backpressure between producers and consumers.

## 8. SRE/DBRE architecture
```text
synthetic PostgreSQL / Elasticsearch / Kafka targets
  -> strict input validation and task cap
  -> asyncio event loop
  -> TaskGroup (structured lifetime)
  -> Semaphore (bounded active polling)
  -> AsyncResource (async with cleanup)
  -> timeout scope + cooperative cancellation
  -> sorted sanitized JSON report
```

| System | Metric | Warning | Critical |
|---|---|---:|---:|
| PostgreSQL | replication_lag seconds | 30 | 120 |
| Elasticsearch | search_latency milliseconds | 200 | 500 |
| Kafka | consumer_lag messages | 1,000 | 10,000 |

All fixtures and thresholds are synthetic; the lab performs no external network or database operations.

## 9. Troubleshooting
| Symptom | Cause | Response |
|---|---|---|
| Event loop stalls | Blocking call in coroutine | Use native async I/O or bounded `to_thread` |
| Unawaited coroutine warning | Coroutine created but not scheduled | Await or schedule |
| Orphan tasks | Tasks created without ownership | Use TaskGroup |
| Timeout not respected | Blocking I/O or cancellation suppressed | Driver timeouts and cooperative cleanup |
| Memory spike | Unbounded task creation | Queue and task cap |
| Connection leak | Missing async context manager | Use `async with` and test cancellation |
| Unexpected ExceptionGroup | TaskGroup sibling failure | Inspect grouped exceptions and fix source |
| Non-deterministic report | Completion-order output | Sort results |

## 10. Production runbooks
**Event-loop stall:** inspect task stacks, blocking calls and event-loop lag; move synchronous I/O to dedicated threads or use async drivers.

**Task storm:** pause ingestion, reduce concurrency, enforce bounded queue and task budgets, monitor active tasks and memory.

**Timeout incident:** distinguish connection/read timeout from operation deadline, ensure cancellation propagates and validate resource cleanup.

**Partial failure:** fail closed on TaskGroup errors, quarantine invalid telemetry, avoid publishing partial healthy reports.

**Rollback:** restore last known-good concurrency limits and async adapter, run cancellation tests and replay synthetic fixtures.

## 11. Hands-on lab
[Chapter 057 — AsyncIO SRE/DBRE Lab](labs/057-asyncio-asynchronous-io-sre-dbre-lab.md) includes executable code, automated tests, cancellation/timeout simulations, production runbooks and a 100-point assessment.

---

[Previous · 056](056-python-multiprocessing-process-pools.md) · [Part 6 directory](../README.md#part-6) · [Next · 058](058-python-asyncio-queues-backpressure-streaming-pipelines.md)
