# Chapter 038 — Iterators, Generators and Lazy Object-Oriented Pipelines

## Repeat an iteration

```python
class Countdown:
    def __iter__(self):
        yield from range(3, 0, -1)

c = Countdown()
print(list(c), list(c))
```

Expected output is `[3, 2, 1] [3, 2, 1]`.

Each call creates a new generator. Compare reusing a single iterator.

A container’s iterator method should return an iterator over its items. ([1][doc-1])

## Visit available titles one at a time

An iterable supplies an iterator. An iterator remembers where it stopped. A generator function uses yield to produce an item and pause. This catalog creates a fresh generator for each traversal.

```python
class Catalog:
    def __init__(self, titles):
        self._titles = tuple(titles)

    def __iter__(self):
        yield from self._titles

    def matching(self, prefix):
        for title in self:
            if title.startswith(prefix):
                yield title

catalog = Catalog(["Atlas", "Poems", "Art"])
matches = catalog.matching("A")
print(next(matches))
print(list(matches))
print(list(matches))
print(list(catalog.matching("A")))
```

```text
Atlas
['Art']
[]
['Atlas', 'Art']
```

The second list call sees an exhausted generator. The last line requests a new one. Try next(matches, "No more books") after exhaustion.

Filtering is lazy. The catalog itself stores all the titles in a tuple. For a large input file you would also need to read incrementally at the source.

A tuple is an immutable sequence that can still refer to mutable objects. ([2][doc-2])

[Python reference](https://docs.python.org/3.12/library/stdtypes.html#iterator-types) · [Course directory](../README.md) · [Next example](../04-object-oriented-programming/039-context-managers-resource-management-exception-safe-operations.md)

## Optional engineering extension

**Part 04 — Object-Oriented Programming | Python 3.10+ | 3–4 hours**

## Learning outcomes

Implement the iterator protocol (`__iter__`, `__next__`), generator functions and expressions, `yield from`, lazy filtering and aggregation, single-pass stream semantics, bounded-memory telemetry processing, and safe cleanup. Build a deterministic SRE/DBRE streaming pipeline with validation, synthetic JSON Lines input, alert classification and automated tests.

## 1. Why streaming matters to SRE and DBRE

Log exports, PostgreSQL replication samples, Elasticsearch query metrics and Kafka consumer lag can produce millions of records. Loading an entire file with `readlines()` or `json.load()` creates unnecessary memory pressure. Lazy pipelines process records incrementally and permit early termination, provided downstream stages do not materialize the stream.

```python
def valid_lines(lines):
    for line in lines:
        if line.strip():
            yield line

from io import StringIO

with StringIO("first\n\nsecond\n") as source:
    print([line.strip() for line in valid_lines(source)])
```

This short demonstration stores both the input string and the output list. The lab reads a file incrementally and counts results without collecting every row. Its reader limits the size of each line.

StringIO provides an in-memory text stream. ([3][doc-3])

## 2. Iterator protocol

An **iterable** works with `iter()`, usually through `__iter__()` or through indexed sequence access. An **iterator** supplies `__next__()` and returns itself from `__iter__()`. `next(iterator)` raises `StopIteration` when exhausted.

```python
class Counter:
    def __init__(self, limit):
        self.current = 0
        self.limit = limit

    def __iter__(self):
        return self

    def __next__(self):
        if self.current >= self.limit:
            raise StopIteration
        self.current += 1
        return self.current
```

This iterator is **single-use**. A reusable iterable can create a fresh iterator each time. Document whether a consumer may iterate twice.

An exhausted iterator must continue to raise StopIteration. ([2][doc-2]) Iterable describes an interface for iteration. ([4][doc-4])

Calling next advances the iterator by one item when an item is available. ([5][doc-5])

## 3. Generator functions

A regular `def` containing `yield` in its own body creates a generator object when called; its body runs when advanced. Local variables persist between yields. Generator expressions are concise for simple transforms:

```python
squared = (x * x for x in range(1000))
first = next(squared)
```

`yield from other_iterable` delegates iteration to another iterable and propagates values. Errors in a generator function body appear when it advances. In a generator expression, Python evaluates the leftmost iterable expression and obtains its iterator immediately. For example, `(x for x in None)` raises `TypeError` immediately. End a generator with `return`. An escaping `StopIteration` becomes `RuntimeError`.

A StopIteration escaping a generator becomes RuntimeError. ([6][doc-6]) A generator expression produces an iterator that evaluates its elements lazily. ([7][doc-7])

## 4. Lazy composition

```python
def warnings(records):
    for record in records:
        if record["severity"] != "healthy":
            yield record

def services(records):
    for record in records:
        yield record["service"]

source = [{"service": "api", "severity": "warning"}]
pipeline = services(warnings(source))
assert list(pipeline) == ["api"]
```

Avoid `list(pipeline)` on unbounded sources. For a bounded summary, retain counters and a capped preview. A lazy pipeline is only as memory efficient as its most eager stage.

## 5. Backpressure, early termination and cleanup

Synchronous pull-based iteration naturally advances upstream only when downstream requests another item. It does **not** provide distributed queue backpressure, retries, delivery guarantees or checkpointing. Real Kafka consumers require explicit offset/commit semantics and replay strategy.

File handles should be owned by a `with` block. Closing a suspended generator raises `GeneratorExit` at its yield point so active `finally` blocks can run. Closing a generator before its first iteration never enters its body. A loop that breaks early does not automatically call `close()`, but do not rely on garbage collection timing. If a consumer exits early, close generators that own resources or keep resources scoped to the outer context.

The closing context manager calls close on exit. ([8][doc-8])

## 6. Validation and security boundaries

The telemetry contract in this lab requires the reader to reject malformed JSON, oversized lines, unknown fields, invalid units, negative metrics, NaN/infinity and booleans. Treat incoming records as untrusted. Do not evaluate expressions from input or dynamically import arbitrary handlers. Include line numbers in sanitized errors without echoing secrets.

Invalid JSON can raise JSONDecodeError. ([9][doc-9])

## 7. Architecture

```text
synthetic .jsonl fixture
       |
   line iterator (bounded size)
       |
  JSON parser + schema validator
       |
  lazy severity classifier
       |
  optional filter / take
       |
  bounded accumulator
       |
  deterministic JSON report
```

The executable lab uses only the standard library and never contacts live services.

## 8. Production SRE/DBRE applications

| Domain | Stream | Operational concern |
|---|---|---|
| PostgreSQL | Replication lag observations | Correct units and sampling gaps |
| Elasticsearch | Query latency samples | Large slow-log volume |
| Kafka | Consumer lag measurements | Offset checkpoint and replay |
| Kubernetes | Pod events | Watch reconnect and resource versions |
| Snowflake | Query-history exports | Pagination and credit budgets |

Synthetic thresholds in the lab are examples, not universal SLOs. Production integrations need reviewed alert policies, read-only identities, bounded timeouts and retention limits.

Kafka exposes consumer lag metrics for monitoring. ([10][doc-10]) Slow log thresholds select slow operations for logging. ([11][doc-11])

PostgreSQL reports backend state and waits through pg_stat_activity. ([12][doc-12]) Snowflake query history identifies individual executions by query ID. ([13][doc-13])

## 9. Common mistakes

| Problem | Cause | Mitigation |
|---|---|---|
| Generator appears empty | Already consumed | Recreate source or document single-pass |
| Memory still grows | `list()` or unbounded grouping | Keep bounded summaries |
| File left open | Resource ownership unclear | Use `with` and explicit close |
| Error appears late | Lazy execution | Exercise full stream in tests |
| `StopIteration` surprise | Manual iterator exhaustion | Prefer `for` loops |
| Incorrect totals | Stream consumed twice | Aggregate in one pass |
| Partial report published | Error midstream | Finish validation before output |
| One enormous JSONL line | No size cap | Enforce per-line byte/character limit |
| False healthy state | Exception swallowed | Fail closed and alert |

Exception is the base class for most application errors. ([14][doc-14])

## 10. Production runbooks

**Malformed telemetry:** stop report publication, record line number and safe error category, preserve sanitized fixture, correct upstream schema, replay through tests.

**Memory growth:** inspect eager transforms, retained references, preview limits and line-size caps; benchmark with synthetic high-volume fixtures.

**Truncated stream:** compare expected and observed counts, verify source completeness, avoid silent partial success and implement checkpointing for live adapters.

**Release:** run unit tests and performance checks, verify no live connections in CI, stage on synthetic data and preserve rollback.

## 11. Hands-on lab

[Chapter 038 — Streaming SRE/DBRE Telemetry Pipeline Lab](labs/038-streaming-sre-dbre-telemetry-pipeline-lab.md) includes executable source, synthetic JSONL fixture, **32 unit tests**, failure injection and runbooks.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Data model][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. Python 3.12 — [io — Core tools for working with streams][doc-3]
4. Python 3.12 — [collections.abc — Abstract Base Classes for Containers][doc-4]
5. Python 3.12 — [Built-in Functions][doc-5]
6. Python PEPs — [PEP 479 – Change StopIteration handling inside generators][doc-6]
7. Python 3.12 — [Expressions][doc-7]
8. Python 3.12 — [contextlib — Utilities for with-statement contexts][doc-8]
9. Python 3.12 — [json — JSON encoder and decoder][doc-9]
10. Apache Kafka 4.1 — [Monitoring][doc-10]
11. Elastic — [Slow log settings][doc-11]
12. PostgreSQL current — [The Cumulative Statistics System][doc-12]
13. Snowflake — [QUERY\_HISTORY view][doc-13]
14. Python 3.12 — [Built-in Exceptions][doc-14]

### Additional reading for the chapter and lab

15. Python 3.12 — [Classes][doc-15]
16. Python 3.12 — [itertools — Functions creating iterators for efficient looping][doc-16]
17. Python 3.12 — [collections — Container datatypes][doc-17]
18. Kubernetes — [Pod Lifecycle][doc-18]
19. Python 3.12 — [unittest — Unit testing framework][doc-19]
20. JSON Lines — [JSON Lines][doc-20]
21. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-21]
22. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-22]
23. Python 3.12 — [venv — Creation of virtual environments][doc-23]
24. Python 3.12 — [py\_compile — Compile Python source files][doc-24]
25. Python 3.12 — [Built-in Types · iterator-types][doc-25]

[doc-1]: https://docs.python.org/3.12/reference/datamodel.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://docs.python.org/3.12/library/io.html
[doc-4]: https://docs.python.org/3.12/library/collections.abc.html
[doc-5]: https://docs.python.org/3.12/library/functions.html
[doc-6]: https://peps.python.org/pep-0479/
[doc-7]: https://docs.python.org/3.12/reference/expressions.html
[doc-8]: https://docs.python.org/3.12/library/contextlib.html
[doc-9]: https://docs.python.org/3.12/library/json.html
[doc-10]: https://kafka.apache.org/41/operations/monitoring/
[doc-11]: https://www.elastic.co/docs/reference/elasticsearch/index-settings/slow-log
[doc-12]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-13]: https://docs.snowflake.com/en/sql-reference/account-usage/query_history
[doc-14]: https://docs.python.org/3.12/library/exceptions.html
[doc-15]: https://docs.python.org/3.12/tutorial/classes.html
[doc-16]: https://docs.python.org/3.12/library/itertools.html
[doc-17]: https://docs.python.org/3.12/library/collections.html
[doc-18]: https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/
[doc-19]: https://docs.python.org/3.12/library/unittest.html
[doc-20]: https://jsonlines.org/
[doc-21]: https://docs.python.org/3.12/library/argparse.html
[doc-22]: https://docs.python.org/3.12/library/pathlib.html
[doc-23]: https://docs.python.org/3.12/library/venv.html
[doc-24]: https://docs.python.org/3.12/library/py_compile.html
[doc-25]: https://docs.python.org/3.12/library/stdtypes.html#iterator-types

---

[Previous · 037](037-magic-methods-dunder-protocols-operator-overloading.md) · [Part 4 directory](../README.md#part-4) · [Next · 039](039-context-managers-resource-management-exception-safe-operations.md)
