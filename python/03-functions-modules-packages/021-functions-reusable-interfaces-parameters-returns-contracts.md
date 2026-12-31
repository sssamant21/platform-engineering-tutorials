# Chapter 021 — Functions as Reusable Interfaces: Parameters, Return Values and Contracts

## Define a contract

```python
def area(width, height=1):
    return width * height

print(area(4, height=3))
```

Expected output is `12`.

Omit height to use the default. Decide how to handle negative lengths.

A default argument supplies a value when the caller omits that argument. ([1][doc-1])

## Plan a week of reading

A function gives a calculation a name. The names in its definition are parameters. The values supplied when calling it are arguments. Keep the calculation separate from printing so another part of the program can reuse the result.

```python
def daily_goal(pages, *, days=7):
    if type(pages) is not int or type(days) is not int:
        raise TypeError("Use whole numbers")
    if pages < 0 or days < 1:
        raise ValueError("Check pages and days")
    return (pages + days - 1) // days

print(daily_goal(31))
print(daily_goal(31, days=5))
```

```text
5
7
```

Reading four pages for seven days covers only 28 pages. The formula rounds the daily target up using integer arithmetic. The star requires you to name days. Try daily_goal(31, 5) to see why that matters. A call with zero pages returns zero. A call with zero days raises ValueError before division.

The exact type checks deliberately reject True and False, which Python otherwise accepts as integers. The project uses plain whole numbers throughout.

[Python reference](https://docs.python.org/3.12/tutorial/controlflow.html) · [Course directory](../README.md) · [Next example](../03-functions-modules-packages/022-function-scope-closures-higher-order-functions.md)

## Optional engineering extension

**Part 03 — Functions, Modules and Packages | Python 3.10+ | 90–120 minutes**

## Learning objectives
Design reusable functions with explicit contracts, choose positional and keyword parameters, understand positional-only and keyword-only arguments, avoid mutable defaults, use type hints and return values consistently, separate pure logic from I/O, and build a testable SRE alert-classification library.

## 1. Why functions matter to SREs
Operational scripts often begin as command sequences. As workflows grow, unstructured code increases risk: validation gets duplicated, threshold definitions drift, and testing requires production access. Functions establish a stable boundary between data, decision logic and side effects.

A reliable function answers:
- What inputs are accepted?
- What does it return?
- What errors can it raise?
- Does it mutate input or external systems?
- Are boundary conditions defined?
- Can it be tested without cloud credentials?

## 2. Function anatomy
```python
def is_slow(latency_ms: float, threshold_ms: float = 250.0) -> bool:
    """Return whether a sample meets or exceeds a latency threshold."""
    return latency_ms >= threshold_ms
```
The function name describes intent, parameters carry inputs, and `return` produces a value. The annotation `-> bool` documents expected output; Python does **not** enforce annotations at runtime. Validation remains necessary for untrusted data.

Type annotations alone do not enforce argument types at runtime. ([2][doc-2])

## 3. Parameters and arguments
```python
def classify_latency(latency_ms: float, *, warning_ms: float, critical_ms: float) -> str:
    # This short example assumes validated measurements and ordered thresholds.
    if latency_ms >= critical_ms:
        return "critical"
    if latency_ms >= warning_ms:
        return "warning"
    return "healthy"

assert classify_latency(300, warning_ms=200, critical_ms=500) == "warning"
```
The `*` makes threshold arguments keyword-only. This forces callers to name each threshold. A caller can still supply the values in the wrong order, so check that warning is below critical. A `/` marker can declare positional-only parameters, useful for APIs that do not want to commit to parameter names.

```python
def ratio(numerator: float, denominator: float, /) -> float:
    if denominator == 0:
        raise ValueError("denominator must not be zero")
    return numerator / denominator
```

Read a function signature from left to right. Parameters between `/` and `*` accept either style. A bare `*` collects nothing. In contrast, `*args` collects extra positional arguments in a tuple and `**kwargs` collects unmatched keyword arguments in a dictionary. Passing the same ordinary parameter twice, once by position and once by name, raises `TypeError`.

Python evaluates expressions from left to right, subject to the rules of each expression. ([3][doc-3])

## 4. Return values and error signaling
Prefer explicit return types and a single predictable output shape. For invalid input, raise `ValueError` or `TypeError` rather than returning a misleading default such as `0` or `"healthy"`. Catch exceptions at application boundaries, where a CLI can print an actionable error without masking the underlying problem.

```python
def error_rate(errors: int, total: int) -> float:
    if isinstance(errors, bool) or isinstance(total, bool):
        raise TypeError("counts must be integers")
    if not isinstance(errors, int) or not isinstance(total, int):
        raise TypeError("counts must be integers")
    if total <= 0 or not 0 <= errors <= total:
        raise ValueError("invalid counts")
    return errors / total
```

A bare raise inside an exception handler re-raises the active exception. ([4][doc-4])

## 5. Function contracts: preconditions and postconditions
A **precondition** specifies valid inputs. A **postcondition** describes guarantees after success. For `error_rate`:
- Preconditions: both inputs are integers, `total > 0`, `0 <= errors <= total`.
- Postcondition: result is a finite float between 0 and 1.
- Side effects: none.

Avoid using `assert` to validate untrusted inputs: assertions can be disabled with `python -O`. Use explicit exceptions.

## 6. Mutable default arguments
Two on-call shifts each receive their first checkout alert. Predict the two counts before running the example. Which function lets the caller choose when to share state?

```python
def count_alert(service, counts={}):  # Intentional bug for this exercise
    counts[service] = counts.get(service, 0) + 1
    return counts[service]


print(count_alert("checkout"))  # 1
print(count_alert("checkout"))  # 2, even though we supplied no prior counts


def count_for_shift(service, counts=None):
    current = {} if counts is None else counts
    current[service] = current.get(service, 0) + 1
    return current[service]


print(count_for_shift("checkout"))  # 1
print(count_for_shift("checkout"))  # 1
night_shift = {}
print(count_for_shift("checkout", night_shift))  # 1
print(count_for_shift("checkout", night_shift))  # 2
```

Python creates the default dictionary when it defines the function. Every call that omits the argument can change that same dictionary. The second function creates a fresh dictionary inside the call unless the caller supplies one. Passing an empty dictionary deliberately starts a shared tally. See [Python 3.12 on default argument values](https://docs.python.org/3.12/tutorial/controlflow.html#default-argument-values).

## 7. Scope, purity and dependency boundaries
Local variables belong to a function invocation. Avoid global mutable counters and hidden configuration. A **pure** decision function returns the same result for the same inputs and does not perform external I/O. Keep reading JSON, printing, sending notifications and writing databases in separate adapters.

```python
def should_escalate(error_rate_value: float, *, minimum_rate: float = 0.05) -> bool:
    return error_rate_value >= minimum_rate
```
In production, escalation requires traffic floors, freshness, error budgets and multiwindow checks. This example illustrates a reusable predicate, not a complete paging policy.

## 8. Type hints and documentation
Use Python 3.10+ unions (`float | int`), typed dictionaries or dataclasses when a contract grows. Write docstrings that describe units, inclusivity, error conditions and side effects. Static type checking can detect many interface mismatches but cannot replace runtime validation or unit tests.

## 9. Composition
Small functions are easier to reason about:
```python
# Run the classify_latency definition above first.
def describe_latency(latency_ms: float, warning_ms: float, critical_ms: float) -> dict:
    return {
        "latency_ms": latency_ms,
        "classification": classify_latency(
            latency_ms, warning_ms=warning_ms, critical_ms=critical_ms
        ),
    }
```
Prefer explicit composition over deeply nested branches.

## 10. Complexity and performance
A scalar threshold function is O(1) time and space. Applying it to n events is O(n). Avoid repeatedly parsing configuration or making network calls inside pure classification functions. Benchmark only when there is a demonstrated performance problem.

## 11. Operational use cases
- Elasticsearch query-latency classification.
- PostgreSQL replication lag threshold checks.
- Kubernetes pod restart severity classification.
- Kafka consumer lag classification.
- Redis memory pressure signals.
- Snowflake warehouse credit-usage categorization.

Units and policy thresholds vary by system. Keep them configurable, versioned and reviewed by the owning team. ()

Kafka exposes consumer lag metrics for monitoring. ([6][doc-6]) PostgreSQL reports backend state and waits through pg_stat_activity. ([7][doc-7])

The eviction policy controls how Redis handles its memory limit. ([8][doc-8]) Additional replicas may increase search throughput depending on available resources. ([9][doc-9])

## 12. Troubleshooting

| Symptom | Cause | Resolution |
|---|---|---|
| `TypeError: missing argument` | Required keyword not supplied | Pass named argument |
| Thresholds silently swapped | Positional arguments | Use keyword-only parameters |
| Inconsistent results across calls | Shared mutable default | Use `None` sentinel |
| Invalid value labeled healthy | Missing validation | Reject invalid inputs |
| Hard-to-test code | Network I/O embedded in decision function | Separate pure core from adapters |
| `None` returned unexpectedly | Missing `return` branch | Define explicit return contract |
| Boolean accepted as numeric | `bool` subclasses `int` | Reject boolean explicitly |

TypeError can indicate an operation on an inappropriate type. ([10][doc-10])

## 13. Hands-on lab
[Chapter 021 — SRE Alert Classification Functions Lab](labs/021-sre-alert-classification-functions-lab.md) implements a reusable, validated library and CLI for latency/error-rate classification, with deterministic JSON reports, strict function contracts, unit tests and failure injection.

## 14. Exercises
1. Refactor a script that reads JSON and prints decisions into pure functions plus CLI.
2. Explain the difference between `return`, `yield`, and `print`.
3. Add a keyword-only threshold and test swapped values.
4. Write preconditions/postconditions for a disk-usage percentage function.
5. Explain why runtime validation is required even with type hints.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [More Control Flow Tools][doc-1]
2. Python 3.12 — [typing — Support for type hints][doc-2]
3. Python 3.12 — [Expressions][doc-3]
4. Python 3.12 — [Errors and Exceptions][doc-4]
5. Python 3.12 — [Compound statements][doc-5]
6. Apache Kafka 4.1 — [Monitoring][doc-6]
7. PostgreSQL current — [The Cumulative Statistics System][doc-7]
8. Redis — [Key eviction][doc-8]
9. Elastic — [Tune Elasticsearch for search speed][doc-9]
10. Python 3.12 — [Built-in Exceptions][doc-10]

### Additional reading for the chapter and lab

11. Python 3.12 — [Simple statements][doc-11]
12. Python 3.12 — [Execution model][doc-12]
13. Python 3.12 — [Built-in Functions][doc-13]
14. Snowflake — [Understanding overall cost][doc-14]
15. Kubernetes — [Pod Lifecycle][doc-15]
16. Python 3.12 — [unittest — Unit testing framework][doc-16]
17. Python 3.12 — [json — JSON encoder and decoder][doc-17]
18. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-18]
19. Python 3.12 — [venv — Creation of virtual environments][doc-19]
20. pip — [pip install - pip documentation v26.3.1][doc-20]

[doc-1]: https://docs.python.org/3.12/tutorial/controlflow.html
[doc-2]: https://docs.python.org/3.12/library/typing.html
[doc-3]: https://docs.python.org/3.12/reference/expressions.html
[doc-4]: https://docs.python.org/3.12/tutorial/errors.html
[doc-5]: https://docs.python.org/3.12/reference/compound_stmts.html
[doc-6]: https://kafka.apache.org/41/operations/monitoring/
[doc-7]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-8]: https://redis.io/docs/latest/develop/reference/eviction/
[doc-9]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-10]: https://docs.python.org/3.12/library/exceptions.html
[doc-11]: https://docs.python.org/3.12/reference/simple_stmts.html
[doc-12]: https://docs.python.org/3.12/reference/executionmodel.html
[doc-13]: https://docs.python.org/3.12/library/functions.html
[doc-14]: https://docs.snowflake.com/en/user-guide/cost-understanding-overall
[doc-15]: https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/
[doc-16]: https://docs.python.org/3.12/library/unittest.html
[doc-17]: https://docs.python.org/3.12/library/json.html
[doc-18]: https://docs.python.org/3.12/library/argparse.html
[doc-19]: https://docs.python.org/3.12/library/venv.html
[doc-20]: https://pip.pypa.io/en/stable/cli/pip_install/

---

[Previous · 020](../02-data-types-algorithms/020-sre-telemetry-analyzer-capstone.md) · [Part 3 directory](../README.md#part-3) · [Next · 022](022-function-scope-closures-higher-order-functions.md)
