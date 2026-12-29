# Chapter 052 — Python Iterators, Generators and Streaming Data Pipelines

## Read a prefix

```python
from itertools import islice, count
print(list(islice(count(10), 3)))
```

Expected output is `[10, 11, 12]`.

islice bounds consumption of an infinite stream. Increase only the slice length.

islice selects elements from an iterable without first building a list. ([1][doc-1])

## Consume a list one title at a time

What happens to the first title after a preview? Trace the same generator through both calls.

```python
def titles(lines):
    for line in lines:
        if line.strip():
            yield line.strip()

books = titles([" Atlas ", "", "Poems"])
print(next(books))
print(list(books))
```

Expected output

```text
Atlas
['Poems']
```

The generator pauses at `yield`. The next request resumes after that point. Add another `print(list(books))` to see what remains. Create a fresh generator to start again.

[Python reference · itertools](https://docs.python.org/3.12/library/itertools.html) · [Reading club project](reading-lists/README.md)

[Course directory](../README.md) · [Next example](../06-advanced-python-typing-concurrency/053-python-decorators-closures-operational-instrumentation.md)

## Optional engineering extension

**Part 06 — Advanced Python, Typing and Concurrency | Python 3.10+ | 6–8 hours**

## Learning objectives
Understand the iterator protocol, lazy evaluation, generator functions and expressions, `yield`, `yield from`, batching, streaming operational log files, resource lifetime, bounded memory and failure handling. Build an executable SRE/DBRE NDJSON telemetry analyzer.

## 1. Iterable versus iterator

An *iterable* provides `iter(obj)`; an *iterator* provides `__next__()` and returns itself from `__iter__()`. A `for` loop calls `iter` then repeatedly calls `next` until `StopIteration`.

```python
values = [10, 20, 30]
it = iter(values)
assert next(it) == 10
assert list(it) == [20, 30]
assert list(it) == []  # exhausted iterators are not reusable
```

A list can be traversed repeatedly; a generator object is normally single-use. Never assume a stream can be replayed without reopening its source.

Iterable describes an interface for iteration. ([2][doc-2]) Calling next advances the iterator by one item when an item is available. ([3][doc-3])

## 2. Generator functions and lazy evaluation

```python
def critical_values(values):
    for value in values:
        if value >= 120:
            yield value
```

Calling `critical_values` returns a generator without executing its body. Execution begins when the consumer advances it. Generator expressions, e.g. `(x*x for x in range(1000000))`, avoid materializing the whole output.

A generator expression produces an iterator that evaluates its elements lazily. ([4][doc-4])

## 3. Yield from, delegation and composition

```python
def flatten(batches):
    for group in batches:
        yield from group
```

`yield from` delegates iteration and propagates generator protocol behavior. Be careful with `send`, `throw` and `close` in advanced coroutine-like generators; most operational streaming pipelines only need ordinary iteration.

## 4. Bounded batching

Use `itertools.islice` to read up to N items per batch, producing tuples of size at most N. The last batch may be shorter. A batch is not a retry or transaction boundary unless the downstream system explicitly defines it that way.

Memory usage is approximately `O(batch_size + largest_line)` for the lab's streaming summarizer, not `O(total_events)`. This does not imply an absolute constant memory guarantee for arbitrary input sources or Python runtimes.

## 5. Streaming files safely

Read NDJSON line-by-line, enforce a maximum byte length *before decoding*, validate UTF-8 and JSON schema, and stop at a bounded event count. A line-based file reader is simpler than loading an entire multi-gigabyte JSON array. The lab caps each line at 4096 bytes and total records at 100,000.

A plain loop over a binary file can allocate an entire oversized line before the check runs. The lab instead requests at most 4,097 bytes with `readline(MAX_LINE_BYTES + 1)`. Byte 4,097 triggers an error before decoding. The 4,096-byte allowance includes the line ending. Blank lines count toward line numbers but do not consume the event budget. The event limit alone cannot bound time spent reading blank lines.

## 6. File and generator lifecycle

The `with path.open(...)` inside a generator keeps the file open while the generator is suspended. Fully consume the generator, explicitly call `close()` on early termination, or use a context manager to ensure prompt cleanup. Do not retain unconsumed generators indefinitely.

## 7. Backpressure and throughput

A synchronous generator naturally produces the next item only when the consumer requests it. It does not provide distributed backpressure, Kafka offset commits, concurrency control, queue durability or exactly-once semantics. Measure producer/consumer throughput, memory, file descriptor count and processing latency.

The Java consumer supports synchronous offset commits. ([5][doc-5])

## 8. Operational architecture

```text
synthetic events.ndjson
   -> lazy bounded binary-line reader
   -> UTF-8 + strict JSON validation
   -> typed Event generator
   -> itertools.islice batches
   -> streaming counters
   -> deterministic JSON summary
```

The pipeline is **read-only**: no database writes, Kafka acknowledgments or Kubernetes mutations. ()

## 9. SRE/DBRE examples

| Engine | Metric | Warning | Critical |
|---|---|---:|---:|
| PostgreSQL | replication_lag (seconds) | 30 | 120 |
| Elasticsearch | search_latency (milliseconds) | 200 | 500 |
| Kafka | consumer_lag (messages) | 1,000 | 10,000 |

Thresholds are synthetic teaching examples and must not be reused as production SLOs.

PostgreSQL reports backend state and waits through pg_stat_activity. ([6][doc-6]) Additional replicas may increase search throughput depending on available resources. ([7][doc-7])

## 10. Troubleshooting

| Symptom | Likely cause | Response |
|---|---|---|
| No output | Generator never consumed | Iterate explicitly |
| Missing records | Iterator exhausted | Reopen input |
| High memory | `list()` or unbounded buffering | Keep lazy stages |
| Open file descriptors | Generator not closed | Use cleanup or context manager |
| Slow batches | Batch too small / I/O overhead | Benchmark size |
| Oversized record | Producer format drift | Reject/quarantine |
| Malformed JSON | Corrupt NDJSON | Fail with sanitized line number |
| Partial report | Error mid-stream | Fail closed; do not publish partial success |

Use dump to write one JSON document to a text stream. ([8][doc-8]) The count iterator produces an unbounded arithmetic sequence. ([1][doc-1])

## 11. Production runbooks

**Backlog or memory incident:** suspend downstream side effects, inspect throughput and buffering, reduce batch size or rate, profile memory and verify complete replay.

**Schema drift:** quarantine bad records with sanitized metadata, coordinate producer schema, rerun regression tests before replay.

**Resource leak:** inspect open file descriptors, close suspended generators, add lifecycle tests and redeploy.

**Rollback:** pin the known-good parser, replay immutable source files and compare deterministic counters.

**Data-quality incident:** stop automated decisions on partial data, verify counts, timestamps, units and source completeness.

## 12. Hands-on lab
[Chapter 052 — Streaming SRE/DBRE Telemetry Pipeline Lab](labs/052-streaming-sre-dbre-telemetry-pipeline-lab.md) contains complete Python source, NDJSON fixtures, automated tests, CLI commands, failure injection and a 100-point assessment.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [itertools — Functions creating iterators for efficient looping][doc-1]
2. Python 3.12 — [collections.abc — Abstract Base Classes for Containers][doc-2]
3. Python 3.12 — [Built-in Functions][doc-3]
4. Python 3.12 — [Expressions][doc-4]
5. Apache Kafka 4.1 — [KafkaConsumer (clients 4.1.2 API)][doc-5]
6. PostgreSQL current — [The Cumulative Statistics System][doc-6]
7. Elastic — [Tune Elasticsearch for search speed][doc-7]
8. Python 3.12 — [json — JSON encoder and decoder][doc-8]

### Additional reading for the chapter and lab

9. Python 3.12 — [Classes][doc-9]
10. Python 3.12 — [io — Core tools for working with streams][doc-10]
11. Python 3.12 — [contextlib — Utilities for with-statement contexts][doc-11]
12. Kubernetes — [The Kubernetes API][doc-12]
13. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-13]
14. Python 3.12 — [Built-in Exceptions][doc-14]
15. Python 3.12 — [unittest — Unit testing framework][doc-15]
16. Python 3.12 — [datetime — Basic date and time types][doc-16]
17. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-17]
18. Python 3.12 — [py\_compile — Compile Python source files][doc-18]

[doc-1]: https://docs.python.org/3.12/library/itertools.html
[doc-2]: https://docs.python.org/3.12/library/collections.abc.html
[doc-3]: https://docs.python.org/3.12/library/functions.html
[doc-4]: https://docs.python.org/3.12/reference/expressions.html
[doc-5]: https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html
[doc-6]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-7]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-8]: https://docs.python.org/3.12/library/json.html
[doc-9]: https://docs.python.org/3.12/tutorial/classes.html
[doc-10]: https://docs.python.org/3.12/library/io.html
[doc-11]: https://docs.python.org/3.12/library/contextlib.html
[doc-12]: https://kubernetes.io/docs/concepts/overview/kubernetes-api/
[doc-13]: https://docs.python.org/3.12/library/pathlib.html
[doc-14]: https://docs.python.org/3.12/library/exceptions.html
[doc-15]: https://docs.python.org/3.12/library/unittest.html
[doc-16]: https://docs.python.org/3.12/library/datetime.html
[doc-17]: https://docs.python.org/3.12/library/argparse.html
[doc-18]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 051](051-advanced-python-type-hints-protocols-static-analysis.md) · [Part 6 directory](../README.md#part-6) · [Next · 053](053-python-decorators-closures-operational-instrumentation.md)
