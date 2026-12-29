# Chapter 022 — Function Scope, Closures and Higher-Order Functions

## Remember a setting

```python
def multiplier(factor):
    return lambda x: x * factor

double = multiplier(2)
print(double(6))
```

Expected output is `12`.

The returned function retains access to factor. Create a second function for tripling.

A free variable can resolve to a binding in the enclosing function. ([1][doc-1])

## Make a reusable goal checker

A closure is a function that retains access to names from the surrounding function. Here each call to make_checker creates a separate target. A callback is a function another function receives and calls.

```python
def make_checker(target):
    def reached(pages):
        return pages >= target
    return reached

def count_days(page_counts, check):
    return sum(1 for pages in page_counts if check(pages))

regular = make_checker(10)
stretch = make_checker(20)
days = [8, 10, 22]
print(count_days(days, regular))
print(count_days(days, stretch))
```

```text
2
1
```

The line return reached hands back the function itself. Inside count_days, check(pages) calls it. The inner function reads target from its enclosing scope. It needs no global variable. Change 10 to 11 in the first call. Only the first result changes.

A closure keeps access to a binding. If the enclosing code changes that binding, the inner function can see the change. Use nonlocal when the inner function must reassign an existing name in its enclosing function.

Binding a name inside a function normally makes it local to that block. ([1][doc-1])

[Python reference](https://docs.python.org/3.12/reference/executionmodel.html) · [Course directory](../README.md) · [Next example](../03-functions-modules-packages/023-lambda-map-filter-reduce-functional-composition.md)

## Optional engineering extension

**Part 03 — Functions, Modules and Packages | Python 3.10+ | 90–120 minutes**

## Learning outcomes
Understand LEGB name resolution, local/global/nonlocal scope, lexical closures, late binding, function factories, callbacks, decorators, higher-order functions, and testable SRE policy composition. Build an offline telemetry filter with injectable policies and isolated per-instance state.

## 1. Why scope matters in SRE automation
A script that relies on mutable module-level state can mix results between environments or incident investigations. Hidden state makes concurrency, testing and retries difficult. Explicit parameters and function-local state keep operational tools predictable.

## 2. LEGB: local, enclosing, global, built-in
For ordinary nested functions, the LEGB mnemonic describes how Python looks up names. Class scopes have special rules and methods do not automatically capture class attributes. For the example below, search **L**ocal, **E**nclosing, **G**lobal and **B**uilt-in scopes, in that order.

```python
label = "global"

def outer():
    label = "enclosing"
    def inner():
        label = "local"
        return label
    return inner()

assert outer() == "local"
```

Assignments within a function create local bindings unless declared `global` or `nonlocal`. A local read before assignment can raise `UnboundLocalError`.

## 3. global versus nonlocal
```python
def counter_factory():
    count = 0
    def increment():
        nonlocal count
        count += 1
        return count
    return increment

a = counter_factory()
b = counter_factory()
assert (a(), a(), b()) == (1, 2, 1)
```

`nonlocal count` directs assignments to the nearest enclosing function scope that already binds `count`. It can skip an intermediate function. Without such a binding the declaration raises `SyntaxError`, even if a module variable exists. `global count` directs assignment to the module namespace. Calling `items.append(value)` changes a list without rebinding `items`, so that call alone needs neither declaration. Prefer explicit dependency injection or isolated closures over mutable globals in operational tooling.

A nonlocal declaration refers to a previously bound name in an enclosing function. ([2][doc-2])

## 4. Closures and function factories
A closure retains references to values from its lexical environment after the outer function returns.

```python
def threshold_policy(threshold_ms):
    def is_slow(latency_ms):
        return latency_ms >= threshold_ms
    return is_slow

slow_prod = threshold_policy(250)
slow_lab = threshold_policy(500)
assert slow_prod(300) is True
assert slow_lab(300) is False
```

A closure captures a **binding**, not an immutable snapshot of an object. If it captures a mutable dictionary, later mutations can change behavior. Prefer immutable configuration values for policies.

## 5. Late binding trap
```python
# Incorrect: all lambdas use the final loop variable.
bad = [lambda: index for index in range(3)]
assert [fn() for fn in bad] == [2, 2, 2]

# Capture the current value as a default argument.
good = [lambda index=index: index for index in range(3)]
assert [fn() for fn in good] == [0, 1, 2]
```

A default argument supplies a value when the caller omits that argument. ([3][doc-3])

## 6. Higher-order functions
A higher-order function accepts or returns another function. Python functions are first-class objects.

```python
def count_matching(events, predicate):
    return sum(1 for event in events if predicate(event))

events = [{"latency_ms": 100}, {"latency_ms": 500}]
slow = lambda event: event["latency_ms"] >= 250
assert count_matching(events, slow) == 1
```

Use named functions for nontrivial logic; anonymous lambdas are best for short expressions. Validate data before invoking callbacks, and never execute arbitrary callback code from untrusted sources.

A lambda expression creates an anonymous function. ([4][doc-4])

## 7. Decorators
Decorators wrap callable behavior. `functools.wraps` preserves metadata such as `__name__` and `__doc__`.

```python
from functools import wraps

def count_calls(function):
    calls = 0
    @wraps(function)
    def wrapper(*args, **kwargs):
        nonlocal calls
        calls += 1
        return function(*args, **kwargs)
    wrapper.get_calls = lambda: calls
    return wrapper

@count_calls
def classify(value):
    return value >= 250

assert classify(300)
assert classify.get_calls() == 1
assert classify.__name__ == "classify"
```

The counter is for a single-process educational example, **not** thread-safe or a production metric. In production use a metrics client with proper synchronization and cardinality controls. Decorators must not accidentally swallow exceptions or expose secrets in logs.

The wraps decorator copies metadata from the wrapped callable. ([5][doc-5]) A decorator is applied when the function is defined. ([6][doc-6])

## 8. Callbacks and dependency injection
Pass a policy function as an argument rather than hardcoding alert rules:

```python
def evaluate(records, predicate):
    return [record for record in records if predicate(record)]
```

This makes a dry-run policy, testing stub and approved production policy interchangeable without embedding network I/O in the decision function. Keep callbacks pure and avoid passing sensitive data to unknown plugins.

## 9. Scope, state and concurrency
Closures are useful for encapsulation, but mutable closure state is not automatically thread-safe. In multiworker Kubernetes jobs, each process has separate memory; a closure cannot provide global deduplication or distributed rate limits. Use an external, durable state store when cross-process coordination is required.

## 10. Complexity
For n events, a predicate-based filter evaluates each event once: O(n) time. Streaming counts require O(1) additional memory if the predicate and iterator are constant-space. Materializing selected events requires O(m) memory for m matches.

A generator expression produces an iterator that evaluates its elements lazily. ([4][doc-4])

## 11. SRE/DBRE scenarios
- Environment-specific Elasticsearch slow-query thresholds.
- PostgreSQL replication-lag classification policies.
- Kafka consumer-lag callback selection.
- Kubernetes pod restart severity rules.
- Synthetic Redis memory-pressure event filters.
- Unit-testable dry-run incident triage.

Kafka exposes consumer lag metrics for monitoring. ([7][doc-7]) Redis INFO can report memory and replication statistics. ([8][doc-8])

PostgreSQL reports backend state and waits through pg_stat_activity. ([9][doc-9]) Additional replicas may increase search throughput depending on available resources. ([10][doc-10])

## 12. Troubleshooting

| Symptom | Root cause | Fix |
|---|---|---|
| `UnboundLocalError` | Local assigned after attempted read | Pass argument or use `nonlocal` when appropriate |
| All callbacks use last loop value | Late binding | Capture with default argument or factory |
| Test state leaks between cases | Shared global or mutable closure | Create fresh function factory per test |
| Decorator hides function metadata | Missing `functools.wraps` | Apply `@wraps` |
| Unexpected side effects | Callback performs I/O | Keep policy pure |
| Incorrect distributed counts | Per-process closure state | Use shared durable store |
| Hard-to-debug wrapper | Exceptions swallowed | Propagate failures with context |

## 13. Hands-on lab
[Chapter 022 — SRE Policy Factory and Callback Lab](labs/022-sre-policy-factory-callback-lab.md) implements a policy factory, higher-order streaming evaluator, per-instance closure counters, and an offline JSON CLI with unit tests.

## 14. Exercises
1. Explain how two calls to the same factory isolate state.
2. Reproduce and fix the loop-lambda late binding bug.
3. Write a decorator that preserves function metadata.
4. Describe when `nonlocal` is appropriate and when a dataclass is clearer.
5. Explain why a closure cannot coordinate incident counts across replicas.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Execution model][doc-1]
2. Python 3.12 — [Simple statements][doc-2]
3. Python 3.12 — [More Control Flow Tools][doc-3]
4. Python 3.12 — [Expressions][doc-4]
5. Python 3.12 — [functools — Higher-order functions and operations on callable objects][doc-5]
6. Python 3.12 — [Compound statements][doc-6]
7. Apache Kafka 4.1 — [Monitoring][doc-7]
8. Redis — [INFO][doc-8]
9. PostgreSQL current — [The Cumulative Statistics System][doc-9]
10. Elastic — [Tune Elasticsearch for search speed][doc-10]

### Additional reading for the chapter and lab

11. Python 3.12 — [Built-in Exceptions][doc-11]
12. Python 3.12 — [typing — Support for type hints][doc-12]
13. Kubernetes — [Pod Lifecycle][doc-13]
14. Python 3.12 — [unittest — Unit testing framework][doc-14]
15. Python 3.12 — [json — JSON encoder and decoder][doc-15]
16. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-16]
17. Python 3.12 — [venv — Creation of virtual environments][doc-17]
18. pip — [pip install - pip documentation v26.3.1][doc-18]

[doc-1]: https://docs.python.org/3.12/reference/executionmodel.html
[doc-2]: https://docs.python.org/3.12/reference/simple_stmts.html
[doc-3]: https://docs.python.org/3.12/tutorial/controlflow.html
[doc-4]: https://docs.python.org/3.12/reference/expressions.html
[doc-5]: https://docs.python.org/3.12/library/functools.html
[doc-6]: https://docs.python.org/3.12/reference/compound_stmts.html
[doc-7]: https://kafka.apache.org/41/operations/monitoring/
[doc-8]: https://redis.io/docs/latest/commands/info/
[doc-9]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-10]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-11]: https://docs.python.org/3.12/library/exceptions.html
[doc-12]: https://docs.python.org/3.12/library/typing.html
[doc-13]: https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/
[doc-14]: https://docs.python.org/3.12/library/unittest.html
[doc-15]: https://docs.python.org/3.12/library/json.html
[doc-16]: https://docs.python.org/3.12/library/argparse.html
[doc-17]: https://docs.python.org/3.12/library/venv.html
[doc-18]: https://pip.pypa.io/en/stable/cli/pip_install/

---

[Previous · 021](021-functions-reusable-interfaces-parameters-returns-contracts.md) · [Part 3 directory](../README.md#part-3) · [Next · 023](023-lambda-map-filter-reduce-functional-composition.md)
