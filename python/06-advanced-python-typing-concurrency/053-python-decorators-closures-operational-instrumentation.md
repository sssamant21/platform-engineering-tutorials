# Chapter 053 — Python Decorators, Closures and Operational Instrumentation

## Reuse calculated values

```python
from functools import lru_cache

@lru_cache(maxsize=4)
def square(n):
    return n * n

square(3)
print(square(3), square.cache_info().hits)
```

Expected output is `9 1`.

The second call reuses the first result. Change one argument.

An LRU cache can reuse earlier function results. ([1][doc-1])

## Remember a label with a closure

A decorator can add a label while leaving the original counting function focused on one job.

```python
from functools import wraps

def label(name):
    def decorate(function):
        @wraps(function)
        def wrapper(books):
            return f"{name} read {function(books)} books"
        return wrapper
    return decorate

@label("Ada")
def count(books):
    return len(books)

print(count(["Atlas", "Poems"]))
print(count.__name__)
```

Expected output

```text
Ada read 2 books
count
```

Read the decoration as `count = label("Ada")(count)`. The wrapper remembers the name and the original function. Remove `@wraps(function)` and check which name prints.

[Python reference · functools](https://docs.python.org/3.12/library/functools.html) · [Reading club project](reading-lists/README.md)

[Course directory](../README.md) · [Next example](../06-advanced-python-typing-concurrency/054-python-context-managers-resource-lifecycle-management.md)

## Optional engineering extension

For the examples below, copy `decorator_ops.py` from the linked lab into the directory where you run the scripts.

**Part 06 — Advanced Python, Typing and Concurrency | Python 3.10+ | 6–8 hours**

## Learning outcomes

Explain first-class functions, lexical closures, decorators, decorator factories, @functools.wraps, ParamSpec/TypeVar, decorator ordering, instrumentation and read-only retries. Build a fully offline SRE/DBRE telemetry application with deterministic tests and explicit safety boundaries.

## 1. First-class functions and closures

Python functions can be passed as values, returned from other functions and assigned to variables. A closure retains references to variables from its enclosing lexical scope after the outer function returns.

```python
def threshold_checker(limit: float):
    def check(value: float) -> bool:
        return value >= limit
    return check

critical_lag = threshold_checker(120.0)
assert critical_lag(125.0)
```

The captured `limit` persists without global state. Avoid accidentally capturing mutable state in loops; use default arguments or a factory when binding the current iteration value.

Binding a name inside a function normally makes it local to that block. ([2][doc-2])

## 2. Basic decorators

```python
from functools import wraps

def announce(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        return fn(*args, **kwargs)
    return wrapper

@announce
def read_status():
    """Read-only status operation."""
    return "ok"
```

`@announce` is equivalent to `read_status = announce(read_status)`. The wrapper can add behavior before and after the call. `@wraps` preserves `__name__`, `__doc__`, `__wrapped__` and other metadata used by introspection and tooling.

## 3. Decorator factories and lexical configuration

```python
from functools import wraps

def tagged(name):
    def decorate(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            print(name)
            return fn(*args, **kwargs)
        return wrapper
    return decorate
```

A decorator factory captures a validated operation name and dependency references such as a metrics recorder or monotonic clock. This makes instrumentation testable without changing production logic.

## 4. Type-preserving wrappers

Use `ParamSpec` to preserve positional and keyword parameter types, and `TypeVar` for the return type:

```python
from functools import wraps
from typing import Callable, ParamSpec, TypeVar
P = ParamSpec("P")
R = TypeVar("R")

def identity(fn: Callable[P, R]) -> Callable[P, R]:
    @wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        return fn(*args, **kwargs)
    return wrapper
```

This is preferable to returning `Callable[..., Any]`, which loses type information. For asynchronous functions, a synchronous wrapper is not sufficient: use an async-aware decorator that awaits the wrapped coroutine.

The wraps decorator copies metadata from the wrapped callable. ([1][doc-1]) A type variable can express a relationship between parameter and result types. ([3][doc-3])

## 5. Timing and metrics

Use `time.perf_counter()` or another monotonic clock for durations; do not subtract wall-clock timestamps to measure latency. Record one logical invocation, its failure status, and elapsed milliseconds in a `finally` block so exceptions are included.

Never record raw function arguments, return values, connection strings or credentials as metric labels. Cardinality must be bounded: an operation name should be a fixed allowlisted label, not a user ID, SQL statement or URL with parameters. Histograms or fixed-size aggregates are preferable to keeping every duration in memory. The lab stores duration samples for demonstration; production should replace this with bounded histograms or a metrics backend.

A monotonic clock cannot go backwards. ([4][doc-4])

## 6. Retry decorators and operational safety

Retries can amplify an outage or repeat side effects. The lab retries only a dedicated `TransientReadError` from explicitly **read-only** operations. Permanent and unexpected exceptions are propagated immediately. It validates a 1–4 attempt budget, applies capped exponential delays, and injects `sleep` for deterministic tests.

Production adapters should additionally enforce network timeouts, overall deadlines, jitter, retry budgets and cancellation. Never apply the teaching retry decorator to destructive actions, writes, payments, failovers or remediation without a separate idempotency and authorization design.

## 7. Decorator ordering

```python
from decorator_ops import Metrics, TransientReadError, instrument, read_only_retry

metrics = Metrics()
outcomes = iter(["busy", "busy", "ok"])
delays = []

@instrument(metrics, "read")
@read_only_retry(metrics, "read", base_delay=0.01, sleep=delays.append)
def read():
    if next(outcomes) == "busy":
        raise TransientReadError("try again")
    return "ok"

assert read() == "ok"
assert metrics.calls["read"] == 1
assert metrics.attempts["read"] == 3
assert delays == [0.01, 0.02]
```

Decorators apply bottom-up. Here retry wraps the underlying function, while timing wraps the entire logical operation. Thus three attempts count as **one logical call** and **three attempts**. Reversing them records timing for each attempt instead.

The list records the two proposed waits without sleeping. The outer timer measures the whole call, including any time actually spent waiting. This example retains one duration per call. For a long-running program, aggregate the measurements and bound the number of operation names.

A decorator is applied when the function is defined. ([5][doc-5])

## 8. SRE/DBRE architecture

```text
synthetic PostgreSQL / Elasticsearch / Kafka telemetry
   -> validated operation name
   -> timing + outcome decorator
   -> bounded read-only retry decorator
   -> read-only fixture adapter
   -> metric/unit validation and severity classification
   -> sanitized deterministic JSON operational report
```

| Engine | Metric | Warning | Critical |
|---|---|---:|---:|
| PostgreSQL | replication_lag (seconds) | 30 | 120 |
| Elasticsearch | search_latency (milliseconds) | 200 | 500 |
| Kafka | consumer_lag (messages) | 1,000 | 10,000 |

These are synthetic thresholds, not production alert policy.

Kafka exposes consumer lag metrics for monitoring. ([6][doc-6]) PostgreSQL reports backend state and waits through pg_stat_activity. ([7][doc-7])

Additional replicas may increase search throughput depending on available resources. ([8][doc-8])

## 9. Failure modes and troubleshooting

| Symptom | Likely cause | Remedy |
|---|---|---|
| Function metadata missing | No `@wraps` | Apply `@wraps(fn)` |
| Incorrect call count | Decorator ordering | Distinguish logical calls and attempts |
| Retry storm | Unbounded attempts | Enforce budget and deadline |
| Permanent errors retried | Broad exception catch | Catch only transient read failures |
| Negative elapsed duration | Wrong clock | Use monotonic clock |
| Secret leaked in labels | Dynamic arguments as labels | Fixed operation names |
| Memory growth | Unlimited duration samples | Bounded histograms |
| Unexpected async behavior | Sync wrapper around coroutine | Implement async-aware decorator |

Exception is the base class for most application errors. ([9][doc-9])

## 10. Production runbooks

**Latency regression:** check per-operation duration distribution and retry amplification, compare baseline, isolate downstream dependency, roll back instrumentation if overhead is material.

**Retry storm:** disable retry policy, check upstream rate limits and timeouts, restore a safe attempt budget and verify read-only semantics.

**Metric cardinality incident:** remove dynamic labels, apply allowlisted operation names, inspect metrics backend series growth and enforce limits.

**Secret exposure:** restrict affected telemetry, rotate compromised credentials and remove unsafe argument logging.

**Rollback:** revert decorator configuration, replay offline fixtures, confirm metadata and operational outputs, then resume deployment.

## 11. Hands-on lab

[Chapter 053 — Decorators and Instrumentation SRE/DBRE Lab](labs/053-decorators-closures-instrumentation-sre-dbre-lab.md) includes complete Python source, an automated test suite, retry incident simulations, troubleshooting, runbooks and a 100-point assessment.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [functools — Higher-order functions and operations on callable objects][doc-1]
2. Python 3.12 — [Execution model][doc-2]
3. Python 3.12 — [typing — Support for type hints][doc-3]
4. Python 3.12 — [time — Time access and conversions][doc-4]
5. Python 3.12 — [Compound statements][doc-5]
6. Apache Kafka 4.1 — [Monitoring][doc-6]
7. PostgreSQL current — [The Cumulative Statistics System][doc-7]
8. Elastic — [Tune Elasticsearch for search speed][doc-8]
9. Python 3.12 — [Built-in Exceptions][doc-9]

### Additional reading for the chapter and lab

10. Python 3.12 — [logging — Logging facility for Python][doc-10]
11. Python 3.12 — [unittest — Unit testing framework][doc-11]
12. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-12]
13. Python 3.12 — [py\_compile — Compile Python source files][doc-13]

[doc-1]: https://docs.python.org/3.12/library/functools.html
[doc-2]: https://docs.python.org/3.12/reference/executionmodel.html
[doc-3]: https://docs.python.org/3.12/library/typing.html
[doc-4]: https://docs.python.org/3.12/library/time.html
[doc-5]: https://docs.python.org/3.12/reference/compound_stmts.html
[doc-6]: https://kafka.apache.org/41/operations/monitoring/
[doc-7]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-8]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-9]: https://docs.python.org/3.12/library/exceptions.html
[doc-10]: https://docs.python.org/3.12/library/logging.html
[doc-11]: https://docs.python.org/3.12/library/unittest.html
[doc-12]: https://docs.python.org/3.12/library/argparse.html
[doc-13]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 052](052-python-iterators-generators-streaming-data-pipelines.md) · [Part 6 directory](../README.md#part-6) · [Next · 054](054-python-context-managers-resource-lifecycle-management.md)
