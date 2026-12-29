# Chapter 018 — Iterators, Generators and Lazy Data Processing

## Consume a stream

A generator expression produces values on demand. Here `range(3)` provides 0, 1 and 2. The call to `next` takes one square, then `list` collects what remains.

```python
squares = (n * n for n in range(3))
print(next(squares), list(squares))
```

Expected output is `0 [1, 4]`.

The first item has already been consumed. Call list again.

Calling next advances the iterator by one item when an item is available. ([1][doc-1])

## Read one session at a time

A generator pauses at yield and resumes when asked for another item. Watch when each line appears.

```python
# Reading club
def positive_sessions(days):
    for pages in days:
        if pages > 0:
            print("Found", pages)
            yield pages

stream = positive_sessions([0, 12, 8])
print("Ready")
print(next(stream))
print(sum(stream))
print(next(stream, "Done"))
```

```text
Ready
Found 12
12
Found 8
8
Done
```

Creating the generator does not run the loop. The first next consumes 12, so sum sees only 8. The final next returns its fallback because the generator is exhausted. Create a fresh generator to process everything again. Try [0, 0] and supply a default to the first next.

The generator keeps only its progress and current item beyond the input. The original list still occupies memory. Collecting the results with list also allocates space for every match.

The default line ending for print is a newline. ([1][doc-1])

[Python reference](https://docs.python.org/3.12/howto/functional.html) · [Course directory](../README.md) · [Next example](../02-data-types-algorithms/019-two-pointers-sliding-windows-frequency-maps.md)

## Optional engineering extension

**Part 02 — Data Types and Algorithms | Python 3.10+ | Estimated 100–140 minutes**

## Learning outcomes
- Explain iterables, iterators, `iter()`, `next()`, and `StopIteration`.
- Write generator functions using `yield`, generator expressions and `yield from`.
- Understand lazy evaluation, one-shot consumption, resource lifetimes and backpressure.
- Process large synthetic SRE JSON Lines (JSONL) logs without loading the whole file into memory.
- Design deterministic, read-only streaming aggregations with validation, line-numbered errors, tests and bounded state.

## 1. Iterable versus iterator

An **iterable** can produce an iterator. An **iterator** maintains traversal state, exposes `__next__()` and raises `StopIteration` when exhausted.

```python
services = ["api", "worker", "db"]  # iterable
cursor = iter(services)             # iterator
assert next(cursor) == "api"
assert list(cursor) == ["worker", "db"]
assert list(cursor) == []           # exhausted iterator
assert list(services) == ["api", "worker", "db"]
```

Calling `iter()` on a list creates a new iterator. Calling `iter()` on a generator returns that same one-shot generator. Reuse requires creating a new generator.

Iterable describes an interface for iteration. ([2][doc-2])

## 2. Generators and yield

A generator function returns a generator object immediately. Its body runs only when the caller advances the iterator.

```python
def health_events():
    print("started")
    yield {"service": "api", "severity": "warning"}
    yield {"service": "db", "severity": "critical"}

stream = health_events()   # nothing printed yet
first = next(stream)       # prints started
rest = list(stream)
```

The suspended function retains local variables between yields. When exhausted, it raises `StopIteration`. Do not manually raise `StopIteration` inside a generator; use `return` to end it.

An exhausted iterator must continue to raise StopIteration. ([3][doc-3])

## 3. Generator expressions and short-circuiting

```python
cpu_values = [20, 40, 91, 25]
critical = any(cpu >= 90 for cpu in cpu_values)
average = sum(cpu_values) / len(cpu_values)
```

`any()` stops at the first truthy result, and `all()` stops at the first falsy result. A generator expression avoids allocating an intermediate list, but the source list in this example still occupies memory.

A generator expression produces an iterator that evaluates its elements lazily. ([4][doc-4]) The len function returns the number of items in an object that supports it. ([1][doc-1])

## 4. yield from

```python
def all_events(groups):
    for group in groups:
        yield from group
```

`yield from` delegates iteration to a sub-iterable. It is convenient for composing streams, but does not magically limit memory if the source is already materialized.

## 5. File iteration and resource lifetime

```python
from pathlib import Path

def nonempty_lines(path: Path):
    with path.open("r", encoding="utf-8") as source:
        for number, line in enumerate(source, 1):
            if line.strip():
                yield number, line
```

The file remains open while the generator is suspended inside the `with` block. **Consume or explicitly close generators that own resources.** If a consumer stops early, use `contextlib.closing` or a context manager with a scoped file handle. Do not rely on garbage collection for timely cleanup.

A with statement uses a context manager to enter and leave a block. ([5][doc-5]) Path objects represent filesystem paths. ([6][doc-6])

## 6. JSONL versus JSON arrays

JSON Lines uses one valid JSON value per line. The lab tolerates blank lines as a convenience. Strict JSON Lines treats a blank line as invalid. The records in this exercise must be objects. Read one line at a time so you can report the line number of an invalid record.

```jsonl
{"service":"api","severity":"warning","latency_ms":220}
{"service":"db","severity":"critical","latency_ms":950}
```

A JSON array parsed using `json.load()` materializes the entire document. JSONL supports a per-record memory bound when the reader limits each line before decoding, but a full in-memory index or list of all records can still grow with the input.

Each JSON Lines record must be a valid JSON value. ([7][doc-7]) json.loads decodes a JSON document into Python values. ([8][doc-8])

## 7. Streaming transformations

```python
def slow_events(events, threshold_ms):
    for event in events:
        if event["latency_ms"] >= threshold_ms:
            yield event
```

Use a pipeline of validation, filtering and aggregation. Validate **before** trusting fields. For an aggregation by service, memory is O(k), where k is the number of distinct service keys, rather than O(n) for n events. A high-cardinality service field can still make k large, so production systems need explicit cardinality limits or external storage.

## 8. Errors and partial processing

A streaming parser may encounter a malformed record after earlier valid records. For batch audit reports, fail the entire operation and do **not** emit a partial success report. The lab writes a JSON report only after complete successful iteration. Diagnostics go to stderr through `argparse`; stdout is reserved for successful JSON.

Production ingestion pipelines require a deliberate dead-letter, retry and checkpoint policy. Silently skipping malformed logs can hide incidents.

## 9. Complexity

Assume bounded record size, short keys and constant-cost validation. A generator can still retain its source and local state. The lab also holds a line buffer, a service map and sorted output. If each record introduces a service, the map can grow linearly until the configured limit rejects the next new service.

| Operation | Time | Additional memory |
|---|---|---|
| Iterate n records | O(n) | O(1) beyond current record |
| Filter generator | O(n) | O(1) beyond current record |
| Count by k services | O(n) expected | O(k) |
| Sort k service summaries | O(k log k) | O(k) |
| Materialize `list(generator)` | O(n) | O(n) |

File iteration uses buffering and one record at a time; exceptionally long lines still consume memory. The lab CLI limits the bytes read per line before decoding and caps distinct service keys. Close a partially consumed file generator explicitly so it releases its file handle.

## 10. Operational use cases
- Stream and summarize synthetic Elasticsearch slowlog-style records.
- Count Kubernetes event severities from exported JSONL.
- Analyze simulated PostgreSQL query latency events.
- Aggregate API gateway response-time records.
- Detect high-latency samples without retaining every event.

Do not put credentials, PHI, access tokens or sensitive log payloads in training fixtures. ()

## 11. Hands-on lab
Follow [Chapter 018 — SRE Streaming Log Analyzer Lab](labs/018-sre-streaming-log-analyzer-lab.md) to build a JSONL streaming CLI, validate event schemas, summarize severities and latency by service, enforce cardinality and line-size limits, and run unit tests.

## 12. Troubleshooting

| Symptom | Likely cause | Action |
|---|---|---|
| Generator yields no values on second pass | One-shot iterator exhausted | Create a new generator |
| File remains open | Partially consumed generator | Use scoped context manager or close |
| `StopIteration` | End of stream | Use `for` loop or `next(iterator, default)` |
| Memory grows with logs | Materialized records or high-cardinality keys | Stream, cap keys, aggregate externally |
| `JSONDecodeError` | Malformed JSONL line | Report line number; reject batch |
| Incorrect report | Partial output before parse completed | Emit report only after full validation |
| Slow pipeline | Expensive per-record operations | Profile with representative fixtures |

Invalid JSON can raise JSONDecodeError. ([8][doc-8])

## 13. Acceptance criteria
- Correct iterator and generator semantics.
- Incremental file parsing, not `readlines()` or `json.load()` for the JSONL stream.
- Strict schema validation with useful errors.
- Deterministic service-level report.
- Line-size and cardinality limits.
- Automated tests and failure-injection exercises.
- No external service calls or mutations.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Built-in Functions][doc-1]
2. Python 3.12 — [collections.abc — Abstract Base Classes for Containers][doc-2]
3. Python 3.12 — [Built-in Types][doc-3]
4. Python 3.12 — [Expressions][doc-4]
5. Python 3.12 — [Compound statements][doc-5]
6. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-6]
7. JSON Lines — [JSON Lines][doc-7]
8. Python 3.12 — [json — JSON encoder and decoder][doc-8]

### Additional reading for the chapter and lab

9. Python 3.12 — [Simple statements][doc-9]
10. Python 3.12 — [Functional Programming HOWTO][doc-10]
11. Python 3.12 — [collections — Container datatypes][doc-11]
12. Python 3.12 — [Built-in Exceptions][doc-12]
13. Python 3.12 — [Sorting Techniques][doc-13]
14. Elastic — [Slow log settings][doc-14]
15. PostgreSQL current — [PostgreSQL: Documentation: 19: F.34. pg\_stat\_statements — track statistics of SQL planning and execution][doc-15]
16. Kubernetes — [Pod Lifecycle][doc-16]
17. Python 3.12 — [unittest — Unit testing framework][doc-17]
18. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-18]
19. Python 3.12 — [py\_compile — Compile Python source files][doc-19]

[doc-1]: https://docs.python.org/3.12/library/functions.html
[doc-2]: https://docs.python.org/3.12/library/collections.abc.html
[doc-3]: https://docs.python.org/3.12/library/stdtypes.html
[doc-4]: https://docs.python.org/3.12/reference/expressions.html
[doc-5]: https://docs.python.org/3.12/reference/compound_stmts.html
[doc-6]: https://docs.python.org/3.12/library/pathlib.html
[doc-7]: https://jsonlines.org/
[doc-8]: https://docs.python.org/3.12/library/json.html
[doc-9]: https://docs.python.org/3.12/reference/simple_stmts.html
[doc-10]: https://docs.python.org/3.12/howto/functional.html
[doc-11]: https://docs.python.org/3.12/library/collections.html
[doc-12]: https://docs.python.org/3.12/library/exceptions.html
[doc-13]: https://docs.python.org/3.12/howto/sorting.html
[doc-14]: https://www.elastic.co/docs/reference/elasticsearch/index-settings/slow-log
[doc-15]: https://www.postgresql.org/docs/current/pgstatstatements.html
[doc-16]: https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/
[doc-17]: https://docs.python.org/3.12/library/unittest.html
[doc-18]: https://docs.python.org/3.12/library/argparse.html
[doc-19]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 017](017-hashing-lookup-tables-deduplication.md) · [Part 2 directory](../README.md#part-2) · [Next · 019](019-two-pointers-sliding-windows-frequency-maps.md)
