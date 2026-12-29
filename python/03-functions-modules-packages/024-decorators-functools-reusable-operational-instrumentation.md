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

The wraps decorator copies metadata from the wrapped callable. ([1][doc-1])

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

An if statement runs the first suite whose condition is true. ([2][doc-2])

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

inspect.signature describes a callable’s parameters. ([3][doc-3]) A decorator is applied when the function is defined. ([2][doc-2])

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

Exception is the base class for most application errors. ([4][doc-4])

## 4. Timing with monotonic clocks
Use `time.perf_counter()` for elapsed duration, not wall-clock `datetime.now()`. Clock changes can invalidate wall-clock elapsed measurements. Inject the clock in tests for deterministic assertions.

A monotonic clock cannot go backwards. ([5][doc-5])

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

An LRU cache can reuse earlier function results. ([1][doc-1])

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

PostgreSQL reports backend state and waits through pg_stat_activity. ([6][doc-6]) The API server exposes Kubernetes resources over HTTP. ([7][doc-7])

Additional replicas may increase search throughput depending on available resources. ([8][doc-8])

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

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [functools — Higher-order functions and operations on callable objects][doc-1]
2. Python 3.12 — [Compound statements][doc-2]
3. Python 3.12 — [inspect — Inspect live objects][doc-3]
4. Python 3.12 — [Built-in Exceptions][doc-4]
5. Python 3.12 — [time — Time access and conversions][doc-5]
6. PostgreSQL current — [The Cumulative Statistics System][doc-6]
7. Kubernetes — [The Kubernetes API][doc-7]
8. Elastic — [Tune Elasticsearch for search speed][doc-8]

### Additional reading for the chapter and lab

9. Python 3.12 — [logging — Logging facility for Python][doc-9]
10. Apache Kafka 4.1 — [Design][doc-10]
11. Snowflake — [Overview of warehouses][doc-11]
12. OWASP — [Logging - OWASP Cheat Sheet Series][doc-12]
13. Python 3.12 — [unittest — Unit testing framework][doc-13]
14. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-14]
15. Python 3.12 — [json — JSON encoder and decoder][doc-15]
16. Python 3.12 — [venv — Creation of virtual environments][doc-16]
17. pip — [pip install - pip documentation v26.3.1][doc-17]

[doc-1]: https://docs.python.org/3.12/library/functools.html
[doc-2]: https://docs.python.org/3.12/reference/compound_stmts.html
[doc-3]: https://docs.python.org/3.12/library/inspect.html
[doc-4]: https://docs.python.org/3.12/library/exceptions.html
[doc-5]: https://docs.python.org/3.12/library/time.html
[doc-6]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-7]: https://kubernetes.io/docs/concepts/overview/kubernetes-api/
[doc-8]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-9]: https://docs.python.org/3.12/library/logging.html
[doc-10]: https://kafka.apache.org/41/design/design/
[doc-11]: https://docs.snowflake.com/en/user-guide/warehouses-overview
[doc-12]: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
[doc-13]: https://docs.python.org/3.12/library/unittest.html
[doc-14]: https://docs.python.org/3.12/library/argparse.html
[doc-15]: https://docs.python.org/3.12/library/json.html
[doc-16]: https://docs.python.org/3.12/library/venv.html
[doc-17]: https://pip.pypa.io/en/stable/cli/pip_install/

---

[Previous · 023](023-lambda-map-filter-reduce-functional-composition.md) · [Part 3 directory](../README.md#part-3) · [Next · 025](025-python-modules-imports-package-organization.md)
