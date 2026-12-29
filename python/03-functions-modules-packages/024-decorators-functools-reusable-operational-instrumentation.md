# Chapter 024 — Decorators and functools

## Decorate a greeting

```python
from functools import wraps

def loud(fn):
    @wraps(fn)
    def wrapper():
        return fn().upper()
    return wrapper

@loud
def greet():
    return "hello"

print(greet(), greet.__name__)
```

Expected output is `HELLO greet`.

The wrapper transforms the return value. Remove wraps and inspect the function name.

## Add a title without changing the calculation

A decorator receives a function and returns a replacement. This wrapper calls the original function once, then formats its result. The original calculation remains useful on its own.

```python
from functools import wraps

def with_heading(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        result = function(*args, **kwargs)
        return f"Pages read = {result}"
    return wrapper

@with_heading
def total(pages, *, bonus=0):
    return sum(pages) + bonus

print(total([4, 6], bonus=2))
print(total.__name__)
print(total.__wrapped__([4, 6]))
```

```text
Pages read = 12
total
10
```

The decorator runs when the function is defined. The wrapper runs on each call. The star collects positional arguments and the double star collects keyword arguments. The same syntax in the call forwards them. wraps keeps the original name and a reference to the original function.

Notice the change from a number to text. Keep formatting at the display step if you need the number for another calculation.

[Python reference](https://docs.python.org/3.12/library/functools.html) · [Course directory](../README.md) · [Next example](../03-functions-modules-packages/025-python-modules-imports-package-organization.md)

## Optional engineering extension

**Part 03 — Functions, Modules and Packages | Python 3.10+ | 120 minutes**

## Objectives
Implement function decorators, parameterized decorator factories, `functools.wraps`, `partial`, `lru_cache`, safe retry policies, monotonic timing, and injectable observability. Build and test an offline SRE reliability wrapper without external dependencies.

## 1. Why decorators?
SRE scripts repeat cross-cutting concerns: timing, logging, retries, metrics and input validation. A decorator wraps a callable without changing its core business logic. Keep behavior explicit: excessive stacked decorators hide execution order and complicate debugging.

```python
from functools import wraps

def instrument(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        return fn(*args, **kwargs)
    return wrapper

@instrument
def health_status(): return "healthy"
assert health_status.__name__ == "health_status"
```

The decorator expression runs at **definition/import time**; the wrapper runs on each call. `@wraps` copies metadata such as `__name__` and `__doc__` and sets `__wrapped__` to the wrapped callable. `inspect.signature` normally follows that link. The wrapper itself still receives `*args, **kwargs`.

## 2. Parameterized decorator factories
```python
from functools import wraps

def label(name):
    def decorate(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            return {"label": name, "result": fn(*args, **kwargs)}
        return wrapper
    return decorate
```
`@label("read-only")` is evaluated once to create the decorator, then applied to the function.

## 3. Retry semantics: only transient and safe operations
Retry **only** classified transient failures, with finite attempts, exponential backoff, jitter and a deadline. Never automatically retry non-idempotent writes without a verified idempotency key and owner-approved policy. The lab uses a fixed delay that defaults to zero and counts the initial call as attempt one. The separate calculation below gives the capped delay after failure number three. Neither demonstration adds random jitter or enforces a deadline.

```python
base_delay, max_delay, attempt = 0.5, 4.0, 3
delay = min(max_delay, base_delay * (2 ** (attempt - 1)))
assert delay == 2.0
```

Bound both `max_attempts` and total elapsed time in real production clients. Jitter reduces synchronized retry storms. Avoid catching `BaseException`, `KeyboardInterrupt` or every `Exception`; catch only an approved transient exception type.

## 4. Timing with monotonic clocks
Use `time.perf_counter()` for elapsed duration, not wall-clock `datetime.now()`. Clock changes can invalidate wall-clock elapsed measurements. Inject the clock in tests for deterministic assertions.

## 5. Metrics and cardinality
Instrument duration, success and failure with controlled labels such as operation name and outcome. Do **not** label metrics by request ID, patient ID, full URL, raw SQL, exception message or tenant identifier unless cardinality and privacy are explicitly managed. Metrics in this lab are in-memory snapshots, not distributed counters.

## 6. functools.partial
```python
from functools import partial
def is_slow(latency_ms, *, threshold_ms): return latency_ms >= threshold_ms
prod_slow = partial(is_slow, threshold_ms=250)
assert prod_slow(300)
```
`partial` binds arguments and creates a reusable callable. It does not validate values or make the function thread-safe.

## 7. functools.lru_cache
```python
from functools import lru_cache
@lru_cache(maxsize=128)
def normalize_status(code: int) -> str:
    return "server-error" if 500 <= code < 600 else "other"
```
Cache only functions whose results are stable for their arguments. Do not cache mutable objects, live credentials, unbounded user identifiers, or time-sensitive health checks. Cache operations may execute more than once under concurrent first access, even though cache bookkeeping is synchronized. Review TTL/invalidation requirements; `lru_cache` has no TTL.

## 8. Decorator stacking
```python
from functools import wraps

def trace(name):
    def decorate(fn):
        @wraps(fn)
        def wrapper():
            print(name)
            return fn()
        return wrapper
    return decorate

outer, inner = trace("outer"), trace("inner")

@outer
@inner
def operation():
    print("work")

operation()
```
The decorated definition is equivalent to `operation = outer(inner(operation))`. Calls enter `outer` first, then `inner`; returns unwind in reverse order. An outer retry wrapper calls the timer once per attempt. An outer timer measures the entire retry sequence, including waits. Explicitly choose what the metric represents.

## 9. Operational use cases
- Read-only Elasticsearch query probes with bounded transient retries.
- PostgreSQL health checks with monotonic timing.
- Kubernetes API discovery with safe 429/503 handling.
- Kafka metadata inspection and controlled backoff.
- Snowflake metadata retrieval with a cache policy and freshness contract.

## 10. Complexity and resource tradeoffs
A wrapper adds O(1) overhead per invocation apart from its delegated work. With at most a attempts, retry work is O(a × operation cost) plus backoff. An LRU cache with capacity k holds at most k entries. It retains references to arguments and results until eviction or clearing, so actual bytes depend on their sizes. Arguments must be hashable. Instrumentation buffers must be bounded or exported asynchronously by a vetted metrics backend.

## 11. Security and failure analysis
| Symptom | Root cause | Action |
|---|---|---|
| Lost function metadata | Missing `@wraps` | Apply wraps |
| Retry storm | Unbounded attempts/backoff | Cap attempts and delay, add jitter |
| Duplicate writes | Retrying unsafe side effects | Require idempotency guarantees |
| Wrong duration | Wall clock used | Use monotonic clock |
| Sensitive metric labels | Raw identifiers logged | Use allowlisted low-cardinality labels |
| Stale health state | Cached live checks | Disable cache or define invalidation |
| Silent failures | Broad exception suppression | Propagate nontransient failures |
| Test sleeps | Real `time.sleep` | Inject sleeper and clock |
| Decorator order confusion | Wrapper nesting | Document order and test it |

## 12. Hands-on
[Chapter 024 — Instrumented SRE Probe Lab](labs/024-instrumented-sre-probe-lab.md) contains executable source, synthetic CLI, deterministic tests, failure injection and runbooks.

## 13. Production runbook
1. Confirm operation is read-only or explicitly idempotent.
2. Define retryable exception types and finite attempts.
3. Set deadline, backoff cap, jitter and rate limits at caller boundary.
4. Instrument attempt counts, terminal outcome and monotonic latency with safe labels.
5. Exercise persistent/transient failures in staging.
6. Confirm telemetry cardinality and privacy; review cache freshness.
7. Disable retry or rollback wrapper configuration if load amplification occurs.

---

[Previous · 023](023-lambda-map-filter-reduce-functional-composition.md) · [Part 3 directory](../README.md#part-3) · [Next · 025](025-python-modules-imports-package-organization.md)
