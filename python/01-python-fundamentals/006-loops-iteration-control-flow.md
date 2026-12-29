# Chapter 006 — Loops, Iteration and Control Flow

## Total reading time

```python
total = 0
for minutes in [15, 10, 25]:
    total += minutes
print(total)
```

Expected output is `50`.

The total survives each iteration. Predict the result for an empty list.

A for loop visits the items of its iterable in iteration order. ([1][doc-1])

## Trace a running total

A list stores items in order. A `for` loop takes one item at a time. This list records three days for a single book.

```python
daily_pages = [12, 0, 8]
total = 0
for pages in daily_pages:
    total += pages
    print(pages, total)
print("Total", total)
```

| Current item | Total before | Total after |
|---|---:|---:|
| 12 | 0 | 12 |
| 0 | 12 | 12 |
| 8 | 12 | 20 |

The final line is `Total 20`. Here `total += pages` adds the current count to the running total. The last print is outside the loop, so it runs once even for an empty list. Try `[]`. Move the initialization inside the loop and explain why that loses earlier days.

[Course directory](../README.md) · [Python reference](https://docs.python.org/3.12/library/functions.html) · [Next chapter](007-strings-text-processing.md)

## Optional extension

**Part 01 — Python Fundamentals | Python 3.10+ | Estimated time: 75–100 minutes**

## Learning objectives
Use `for` and `while` loops, `range()`, `enumerate()`, `zip()`, `break`, `continue`, and loop `else`; distinguish iterables from iterators; avoid infinite loops; and implement bounded, testable checks across a collection.

## 1. Why use loops?
A loop can process every book in a collection or every line in a file. Loops enable consistent checks without duplicating code. Avoid unbounded retries and accidental API overload.

## 2. The `for` loop
```python
nodes = ["node-a", "node-b", "node-c"]
for node in nodes:
    print(f"Checking {node}")
```
A `for` loop asks an iterable for an iterator and consumes items until exhaustion. Dictionaries iterate over keys by default; use `.items()` for key-value pairs.

```python
metrics = {"node-a": 45, "node-b": 92}
for node, cpu_pct in metrics.items():
    print(node, cpu_pct)
```

## 3. `range()`, `enumerate()` and `zip()`
```python
for attempt in range(1, 4):
    print("attempt", attempt)

for position, node in enumerate(["a", "b"], start=1):
    print(position, node)

for node, latency in zip(["a", "b"], [30, 70], strict=True):
    print(node, latency)
```
`range(1, 4)` yields 1, 2, 3. `enumerate` gives index/item pairs. `zip(..., strict=True)` (Python 3.10+) raises ValueError when iteration reaches a length mismatch. Stopping early can leave the mismatch undetected.

The start argument of enumerate sets its initial count. ([2][doc-2]) A positive-step range excludes its stop value. ([3][doc-3])

## 4. `while` loops and bounded retries
```python
attempt = 0
max_attempts = 3
while attempt < max_attempts:
    attempt += 1
    print(f"Attempt {attempt}/{max_attempts}")
```
In real network retries, also enforce per-request timeouts, total deadlines, exponential backoff with jitter, and idempotency; never retry every error indefinitely.

A while loop repeats while its condition remains true. ([4][doc-4])

## 5. `break`, `continue`, and loop `else`
```python
for code in [503, 200, 200]:
    if code == 503:
        continue  # skip this iteration
    if code == 200:
        print("first success")
        break
else:
    print("no success found")
```
Loop `else` runs only if the loop finishes normally, without `break`. It is not the same as `if/else`.

An if statement runs the first suite whose condition is true. ([4][doc-4])

## 6. Nested loops and complexity
```python
namespaces = ["staging", "prod"]
services = ["api", "worker"]
for namespace in namespaces:
    for service in services:
        print(namespace, service)
```
Two nested loops may process the product of their input sizes. For large fleets, use pagination, rate limiting, bounded concurrency, and backpressure.

## 7. Iterators and generators
```python
def batches(items: list[str], size: int):
    if size <= 0:
        raise ValueError("size must be positive")
    for start in range(0, len(items), size):
        yield items[start:start + size]

for batch in batches(["a", "b", "c"], 2):
    print(batch)
```
Calling this generator function creates an iterator. The size check runs when you start consuming it. Generators yield results incrementally. They help avoid materializing every intermediate item, though the input list above is already in memory.

A generator expression produces an iterator that evaluates its elements lazily. ([5][doc-5])

## 8. Classify a fleet with prevalidated data
```python
def status(cpu_pct: float) -> str:
    if cpu_pct >= 90:
        return "critical"
    if cpu_pct >= 75:
        return "warning"
    return "healthy"

fleet = {"node-a": 40, "node-b": 80, "node-c": 95}
for name, cpu in fleet.items():
    print(f"{name}: {status(cpu)}")
```
Validate data before classification; missing or non-finite telemetry should not be reported healthy.

## 9. Troubleshooting
| Symptom | Cause | Fix |
|---|---|---|
| Infinite loop | No progress or bound | Increment counter, add deadline |
| Off-by-one | Exclusive range end | Check `range` endpoints |
| Missing items | `zip` truncation | Use `strict=True` |
| `RuntimeError` on dict iteration | Mutating dictionary size | Iterate over snapshot or build new dict |
| Wrong loop `else` behavior | Misunderstood `break` | Test normal completion vs break |
| Slow fleet scan | Serial network calls | Add timeouts, batching and controlled concurrency |
| Empty input ignored | No validation | Handle empty fleet explicitly |

The default zip iterator stops at the shortest input. ([2][doc-2])

## 10. Lab and acceptance
Complete [Chapter 006 — Multi-Node Health Check Lab](labs/006-multi-node-health-check-lab.md). The lab processes a local JSON fixture, handles invalid/missing metrics, emits a summary and has unit tests. It makes no live network calls.

Acceptance: 11 unit tests pass; invalid metrics are unknown; nodes are processed in deterministic order; exit codes reflect fleet health.

By default, invalid command-line arguments cause the parser to exit with status 2. ([6][doc-6])

## 11. Exercises
1. Change thresholds to 70/90 and update tests.
2. Use `enumerate` to number report rows.
3. Use `zip(strict=True)` to combine two equal-length input lists.
4. Explain why infinite retry loops are unsafe.
5. Implement a generator yielding critical nodes.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [More Control Flow Tools][doc-1]
2. Python 3.12 — [Built-in Functions][doc-2]
3. Python 3.12 — [Built-in Types][doc-3]
4. Python 3.12 — [Compound statements][doc-4]
5. Python 3.12 — [Expressions][doc-5]
6. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-6]

### Additional reading for the chapter and lab

7. Python 3.12 — [Simple statements][doc-7]
8. Python 3.12 — [Using the Python Interpreter][doc-8]
9. Python Developer’s Guide — [Status of Python versions][doc-9]
10. Python 3.12 — [Built-in Types · mapping-types-dict][doc-10]
11. Python 3.12 — [Built-in Exceptions][doc-11]
12. Python 3.12 — [unittest — Unit testing framework][doc-12]
13. Python 3.12 — [json — JSON encoder and decoder][doc-13]
14. Python 3.12 — [py\_compile — Compile Python source files][doc-14]
15. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-15]

[doc-1]: https://docs.python.org/3.12/tutorial/controlflow.html
[doc-2]: https://docs.python.org/3.12/library/functions.html
[doc-3]: https://docs.python.org/3.12/library/stdtypes.html
[doc-4]: https://docs.python.org/3.12/reference/compound_stmts.html
[doc-5]: https://docs.python.org/3.12/reference/expressions.html
[doc-6]: https://docs.python.org/3.12/library/argparse.html
[doc-7]: https://docs.python.org/3.12/reference/simple_stmts.html
[doc-8]: https://docs.python.org/3.12/tutorial/interpreter.html
[doc-9]: https://devguide.python.org/versions/
[doc-10]: https://docs.python.org/3.12/library/stdtypes.html#mapping-types-dict
[doc-11]: https://docs.python.org/3.12/library/exceptions.html
[doc-12]: https://docs.python.org/3.12/library/unittest.html
[doc-13]: https://docs.python.org/3.12/library/json.html
[doc-14]: https://docs.python.org/3.12/library/py_compile.html
[doc-15]: https://docs.python.org/3.12/library/pathlib.html

---

[Previous · 005](005-conditional-statements-decision-making.md) · [Part 1 directory](../README.md#part-1) · [Next · 007](007-strings-text-processing.md)
