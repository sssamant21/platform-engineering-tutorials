# Chapter 037 — Magic Methods, Dunder Protocols and Operator Overloading

## Support len

```python
class Playlist:
    def __init__(self, songs):
        self.songs = songs

    def __len__(self):
        return len(self.songs)

print(len(Playlist(["A", "B"])))
```

Expected output is `2`.

Python calls `__len__` for len. Try an empty playlist.

The length protocol requires a nonnegative integer. ([1][doc-1]) The default line ending for print is a newline. ([2][doc-2])

## Make a shelf work with Python built-ins

Names surrounded by double underscores are special methods. Python calls them for familiar operations such as len, indexing and iteration.

```python
class Shelf:
    def __init__(self, titles):
        self._titles = tuple(titles)

    def __len__(self):
        return len(self._titles)

    def __getitem__(self, index):
        return self._titles[index]

    def __iter__(self):
        return iter(self._titles)

    def __add__(self, other):
        if not isinstance(other, Shelf):
            return NotImplemented
        return Shelf(self._titles + other._titles)

left = Shelf(["Atlas"])
right = Shelf(["Poems"])
both = left + right
print(len(both), both[0])
print(list(both), len(left))
```

```text
2 Atlas
['Atlas', 'Poems'] 1
```

The plus sign combines shelves in order and leaves the original shelves unchanged. Returning NotImplemented lets Python try the other operand's reflected method. If neither side supports the operation, Python raises TypeError. Try left + 3. Do not raise NotImplemented, which is a value, not an exception.

Python calls `__init__` after creating an instance of the class. ([1][doc-1]) A tuple is an immutable sequence that can still refer to mutable objects. ([3][doc-3])

[Python reference](https://docs.python.org/3.12/reference/datamodel.html) · [Course directory](../README.md) · [Next example](../04-object-oriented-programming/038-iterators-generators-lazy-object-oriented-pipelines.md)

## Optional engineering extension

**Part 04 — Object-Oriented Programming | Python 3.10+ | 3–4 hours**

## Objectives

Understand Python's data model and special-method dispatch; implement safe `__repr__`, `__str__`, `__eq__`, `__lt__`, `__hash__`, `__len__`, `__iter__`, `__getitem__`, `__add__`, `__enter__`, and `__exit__`; handle `NotImplemented` correctly; preserve immutability, unit safety, resource ownership and predictable SRE/DBRE behavior.

## 1. Python's object protocols

Python operators and built-ins call special methods defined on an object's type. `len(x)` uses `__len__`, iteration uses `__iter__`, `x + y` uses `__add__`, and `with x:` uses context-manager hooks. These methods should honor familiar Python expectations and avoid surprising network calls or destructive operations.

```python
class Samples:
    def __init__(self, values):
        self._values = tuple(values)

    def __len__(self):
        return len(self._values)

    def __iter__(self):
        return iter(self._values)
```

Avoid implementing a special method simply because it is possible; an operational abstraction must remain understandable during an incident.

## 2. Safe representations

`__repr__` targets debugging, `__str__` targets human-readable display. Neither should reveal credentials, connection strings, query text, patient information or raw telemetry payloads. Do not assume `repr` is safe to log automatically.

```python
class Series:
    def __init__(self, values):
        self._values = tuple(values)

    def __repr__(self):
        return f"Series(count={len(self._values)})"

assert repr(Series([5, 8])) == "Series(count=2)"
```

Explicitly allowlist safe fields. Prefer structured, sanitized JSON for machine consumers.

## 3. Equality, ordering and hashing

`__eq__` should compare meaningful values and return `NotImplemented` for unrelated types. Ordering must be clearly defined; for operational metrics, comparison is only meaningful if units and metric kinds match. An immutable value object may implement `__hash__` consistently with equality. Never hash mutable objects by fields that can change.

```python
from dataclasses import dataclass

@dataclass(frozen=True, eq=False)
class MetricValue:
    kind: str
    unit: str
    value: float

    def __eq__(self, other):
        if type(other) is not type(self):
            return NotImplemented
        return (self.kind, self.unit, self.value) == (other.kind, other.unit, other.value)

    def __hash__(self):
        return hash((self.kind, self.unit, self.value))

a = MetricValue("latency", "ms", 2)
b = MetricValue("latency", "ms", 2)
assert a == b and hash(a) == hash(b)
```

Do not compare milliseconds with seconds without an explicit conversion policy. Equality compares all three fields. The lab rejects ordering across different kinds or units.

Equal hashable objects must have equal hashes. Unequal objects may share a hash. A class that defines `__eq__` without defining `__hash__` normally becomes unhashable. When both equality methods return `NotImplemented`, `==` falls back to identity. Unsupported ordering such as `<` raises `TypeError` if both sides decline.

Objects that compare equal must have the same hash if they are hashable. ([1][doc-1])

## 4. Operator overloading

For this and the session example, save the lab’s `protocols.py` next to your script.

Use `__add__` only when addition is domain-meaningful. Combining two series with tuple-backed storage with identical service, kind and unit is reasonable; adding unrelated database metrics is not. For unsupported types, return `NotImplemented` so Python can try reflected operations or raise a clear `TypeError`.

```python
from protocols import MetricSeries

first = MetricSeries("api", "elasticsearch_latency", [100])
second = MetricSeries("api", "elasticsearch_latency", [200])
series = first + second
assert [item.value for item in series] == [100, 200]
```

## 5. Collection protocols

`__len__` returns a nonnegative integer, `__iter__` returns an iterator, and `__getitem__` receives the index or a `slice` object. The lab delegates to a tuple, which handles negative indices and slicing. A custom method must implement the operations it promises. A tuple prevents replacement of its entries. A list stored inside a tuple can still change. Store immutable values or make appropriate copies when you need a stable snapshot. Implement `__bool__` only when domain-specific truthiness is unambiguous; otherwise rely on `__len__`.

## 6. Context manager lifecycle

```python
from protocols import MetricSeries, SyntheticSession

series = MetricSeries("api", "elasticsearch_latency", [100])
with SyntheticSession(series) as session:
    print([metric.value for metric in session])
assert session.state == "closed"
```

`__enter__` acquires or validates a resource; `__exit__` releases it even on ordinary exceptions. Return `False` to propagate exceptions. Do not depend on `__del__` for cleanup, and do not silently suppress incident errors. Explicit close should be idempotent.

A with statement uses a context manager to enter and leave a block. ([4][doc-4])

## 7. Architecture

```text
reviewed synthetic JSON
          |
    MetricValue (frozen, unit-aware)
          |
    MetricSeries (tuple-backed sequence)
       /       \
  __iter__    __add__
       \       /
    SyntheticSession (context manager)
          |
    deterministic sanitized JSON report
```

The lab models PostgreSQL replication lag, Elasticsearch query latency and Kafka consumer lag without live service access.

Kafka exposes consumer lag metrics for monitoring. ([5][doc-5]) PostgreSQL reports backend state and waits through pg_stat_activity. ([6][doc-6])

A container’s iterator method should return an iterator over its items. ([1][doc-1]) Additional replicas may increase search throughput depending on available resources. ([7][doc-7])

## 8. SRE/DBRE operational concerns

- **Correctness:** unit-aware comparison and addition prevent silent metric corruption.
- **Safety:** no I/O in comparison, hashing, representation or iteration.
- **Reliability:** context managers clean up on errors; repeated close is safe.
- **Memory:** series are bounded by reviewed input limits; large production streams should use iterators with backpressure instead.
- **Observability:** expose service, metric kind, unit, count and status—not raw credentials.
- **Concurrency:** immutable values simplify sharing; session lifecycle remains single-owner unless explicitly synchronized.

## 9. Troubleshooting

| Symptom | Root cause | Resolution |
|---|---|---|
| `TypeError` comparing values | Unsupported operand | Check kind/unit or `NotImplemented` |
| Wrong equality results | Identity/value contract inconsistent | Align `__eq__` and `__hash__` |
| Hash changes unexpectedly | Mutable fields hashed | Use frozen immutable value |
| Iteration consumes hidden state | Stateful `__iter__` | Return a fresh iterator |
| `len()` fails | Invalid `__len__` return | Return nonnegative integer |
| `with` suppresses error | `__exit__` returned `True` | Return `False` |
| Session reused after close | Lifecycle contract bypassed | Create new session |
| Secrets appear in logs | Unsafe `repr` | Allowlist metadata only |
| Series grows without bound | Missing input cap | Enforce maximum sample count |

TypeError can indicate an operation on an inappropriate type. ([8][doc-8]) Strings are immutable sequences of Unicode code points. ([3][doc-3])

## 10. Production runbooks

**Unit mismatch:** halt aggregation, inspect metric identity and units, convert only through an approved explicit transform, add boundary regression tests.

**Lifecycle leak:** inspect opens/closes and exception paths; ensure `with` ownership and idempotent `close()`.

**Serialization incident:** preserve sanitized fixture, compare stable schema, remove sensitive fields, redeploy pinned artifact.

**Release:** run automated tests, validate Python version, review operator semantics and audit all I/O boundaries before enabling real adapters.

## 11. Hands-on lab

[Chapter 037 — Python Object Protocols for SRE/DBRE Metrics Lab](labs/037-python-object-protocols-sre-dbre-metrics-lab.md) provides complete executable source, fixture, **32 unit tests**, failure injection and acceptance criteria.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Data model][doc-1]
2. Python 3.12 — [Built-in Functions][doc-2]
3. Python 3.12 — [Built-in Types][doc-3]
4. Python 3.12 — [Compound statements][doc-4]
5. Apache Kafka 4.1 — [Monitoring][doc-5]
6. PostgreSQL current — [The Cumulative Statistics System][doc-6]
7. Elastic — [Tune Elasticsearch for search speed][doc-7]
8. Python 3.12 — [Built-in Exceptions][doc-8]

### Additional reading for the chapter and lab

9. Python 3.12 — [collections.abc — Abstract Base Classes for Containers][doc-9]
10. Python 3.12 — [logging — Logging facility for Python][doc-10]
11. Python 3.12 — [Errors and Exceptions][doc-11]
12. Python 3.12 — [unittest — Unit testing framework][doc-12]
13. Python 3.12 — [functools — Higher-order functions and operations on callable objects][doc-13]
14. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-14]
15. Python 3.12 — [json — JSON encoder and decoder][doc-15]
16. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-16]
17. Python 3.12 — [io — Core tools for working with streams][doc-17]
18. Python 3.12 — [venv — Creation of virtual environments][doc-18]
19. Python 3.12 — [py\_compile — Compile Python source files][doc-19]

[doc-1]: https://docs.python.org/3.12/reference/datamodel.html
[doc-2]: https://docs.python.org/3.12/library/functions.html
[doc-3]: https://docs.python.org/3.12/library/stdtypes.html
[doc-4]: https://docs.python.org/3.12/reference/compound_stmts.html
[doc-5]: https://kafka.apache.org/41/operations/monitoring/
[doc-6]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-7]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-8]: https://docs.python.org/3.12/library/exceptions.html
[doc-9]: https://docs.python.org/3.12/library/collections.abc.html
[doc-10]: https://docs.python.org/3.12/library/logging.html
[doc-11]: https://docs.python.org/3.12/tutorial/errors.html
[doc-12]: https://docs.python.org/3.12/library/unittest.html
[doc-13]: https://docs.python.org/3.12/library/functools.html
[doc-14]: https://docs.python.org/3.12/library/argparse.html
[doc-15]: https://docs.python.org/3.12/library/json.html
[doc-16]: https://docs.python.org/3.12/library/pathlib.html
[doc-17]: https://docs.python.org/3.12/library/io.html
[doc-18]: https://docs.python.org/3.12/library/venv.html
[doc-19]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 036](036-dataclasses-properties-python-object-models.md) · [Part 4 directory](../README.md#part-4) · [Next · 038](038-iterators-generators-lazy-object-oriented-pipelines.md)
