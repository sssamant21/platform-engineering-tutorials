# Chapter 031 — Python Classes, Objects and Encapsulation

## Track a score

```python
class Score:
    def __init__(self):
        self.points = 0

a, b = Score(), Score()
a.points += 1
print(a.points, b.points)
```

Expected output is `1 0`.

Each instance owns its score. Add a method that awards points.

Instance attributes can hold data unique to each object. ([1][doc-1])

## Give each book its own state

A class describes a kind of object. Each call to Book creates an instance. Python calls `__init__` to give it a starting state. The name self refers to the particular book receiving the method call.

```python
class Book:
    def __init__(self, title):
        self.title = title
        self._borrowed = False

    @property
    def available(self):
        return not self._borrowed

    def borrow(self):
        if self._borrowed:
            raise ValueError("Already borrowed")
        self._borrowed = True

atlas = Book("Atlas")
poems = Book("Poems")
alias = atlas
alias.borrow()
print(atlas.available, poems.available)
```

```text
False True
```

Draw two books on paper. Both atlas and alias point to the same book. The other book has its own state. The property lets a caller ask about availability without assigning it directly. The underscore marks an internal detail by convention. The borrow method enforces the rule against a second loan. This is encapsulation.

Try calling atlas.borrow() again. Why does that fail even though you borrowed through alias?

[Python reference](https://docs.python.org/3.12/tutorial/classes.html) · [Course directory](../README.md) · [Next example](../04-object-oriented-programming/032-instance-class-static-methods-object-lifecycle.md)

## Optional engineering extension

**Part 04 — Object-Oriented Programming | Python 3.10+ | 3–4 hours**

## Learning objectives
Explain classes, instances, attributes, methods, constructors, identity and encapsulation; distinguish class attributes from instance state; enforce invariants with properties and validated methods; design immutable snapshots and mutable aggregates; apply composition and dependency injection; test a read-only SRE/DBRE domain model; diagnose operational failures.

## 1. Why object-oriented design matters to SRE/DBRE

A health probe combines a target, thresholds, measurements and a reporting policy. Plain functions are excellent for stateless transformations, but classes can keep related state and invariants together. Poorly designed classes introduce shared mutable state, hidden network calls and surprising behavior during incidents.

An object is an instance of a class. Its **identity** distinguishes it from other instances, **state** represents its data, and **behavior** is exposed through methods. Python uses reference semantics: assigning an object to another variable does not copy it.

```python
class Target:
    def __init__(self, name: str):
        self.name = name

first = Target("postgres")
alias = first
assert alias is first
```

PostgreSQL reports backend state and waits through pg_stat_activity. ([2][doc-2]) Class variables can be shared by multiple instances. ([1][doc-1])

## 2. Constructor and instance attributes

`__init__` initializes an already-created instance; it does not allocate it. Use it to validate required invariants and establish a complete usable object. Avoid I/O, credentials retrieval, or production connections in constructors.

```python
class Endpoint:
    def __init__(self, name: str, timeout: float = 5.0):
        if not isinstance(name, str) or not name.strip():
            raise ValueError("invalid name")
        if type(timeout) not in (int, float) or not 0 < timeout < float("inf"):
            raise ValueError("invalid endpoint")
        self.name = name
        self.timeout = timeout
```

**Class attributes** are shared through the class, whereas **instance attributes** belong to an instance. Avoid class-level mutable lists and dictionaries:

```python
# Anti-pattern: all instances share this list
class BadMonitor:
    observations = []

# Prefer:
class Monitor:
    def __init__(self):
        self.observations = []
```

In the earlier book example, `Book("Atlas")` creates another book even if its title matches. For the ordinary classes here, `__new__` creates the instance and `__init__` must return `None`. Put a fresh list in `__init__` when each instance needs its own history.

Python calls `__init__` after creating an instance of the class. ([3][doc-3])

## 3. Encapsulation and properties

Python convention uses `_attribute` for nonpublic implementation details. Double-underscore name mangling reduces accidental subclass collisions; it is **not** a security boundary. Expose safe behavior through methods and read-only `@property` values.

```python
class Threshold:
    def __init__(self, warning: float, critical: float):
        if type(warning) not in (int, float) or type(critical) not in (int, float):
            raise TypeError("numeric thresholds required")
        if not 0 < warning < critical < float("inf"):
            raise ValueError("invalid thresholds")
        self._warning = warning
        self._critical = critical

    @property
    def warning(self):
        return self._warning
```

A property with no setter blocks ordinary assignment but does not make an object fully immutable. `dataclass(frozen=True)` helps model immutable snapshots, yet nested mutable members still require care.

A property can route attribute access through a getter. ([4][doc-4])

## 4. Architecture for operational monitoring

```text
Synthetic JSON input
       |
       v
MetricSnapshot (frozen value object)
       |
       v
ThresholdPolicy (validated, read-only properties)
       |
       v
ServiceMonitor (private bounded history)
       |
       v
MonitoringFleet (composition and unique service IDs)
       |
       v
Deterministic JSON report (no credentials)
```

**Separation of concerns:** snapshots validate data, policy decides severity, monitor owns per-service history, fleet coordinates monitors, CLI performs input/output. The lab does not create any cloud client.

## 5. Composition vs inheritance

Prefer composition when a fleet **has** monitors, or a monitor **has** a policy. Use inheritance when a true substitutable “is-a” relationship exists and the abstraction is stable. Avoid giant base classes that mix transport, retry, configuration, metrics and business logic. Later chapters will cover inheritance, protocols and polymorphism.

A subclass can override an inherited method. ([1][doc-1])

## 6. State lifecycle and invariants

A monitor must reject nonfinite latency, negative counts, duplicate/invalid services, and invalid thresholds. Its history is bounded to prevent unbounded memory growth. Return tuples or copies of internal collections rather than exposing mutable lists. Never store live secrets in report objects or `repr` output.

## 7. Production considerations

- **Concurrency:** a private list is not automatically safe for cross-thread concurrent updates; use synchronization or immutable event streams.
- **Memory:** bounded history prevents an operational diagnostic process from growing indefinitely.
- **Failure isolation:** invalid input should fail before state mutation.
- **Observability:** log stable identifiers and sanitized summaries; avoid raw connection URLs.
- **Testing:** use synthetic data and deterministic policies; isolate I/O at boundaries.
- **Security:** encapsulation is API discipline, not authentication or authorization.

## 8. SRE/DBRE applications

| Domain | Model | Operational invariant |
|---|---|---|
| PostgreSQL | ReplicationLagSnapshot / Monitor | Lag nonnegative, time bounded |
| Elasticsearch | SearchLatencySnapshot / Policy | Thresholds ordered |
| Kafka | ConsumerGroupHealth / Fleet | Unique group identity |
| Kubernetes | WorkloadState / Monitor | Cluster context explicit |
| Snowflake | QueryLatencySnapshot / Report | No query text or credentials in output |

Additional replicas may increase search throughput depending on available resources. ([5][doc-5])

## 9. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| State leaks across objects | Mutable class attribute | Initialize per-instance state |
| Unexpected mutation | Internal list returned directly | Return immutable tuple or copy |
| Invalid thresholds accepted | No constructor validation | Enforce invariants on creation |
| Property assignment fails | No setter | Use supported method/new instance |
| `AttributeError` on instance | `__init__` skipped field | Initialize all required state |
| `TypeError` on method | Missing `self` | Declare instance method correctly |
| Stale status | Cached report not updated | Derive status from latest snapshot |
| Memory pressure | Unbounded history | Set and test retention bound |
| Data races | Shared object updated concurrently | Add explicit synchronization |
| Sensitive data in logs | Dumping `__dict__` | Use allowlisted summary |

TypeError can indicate an operation on an inappropriate type. ([6][doc-6])

## 10. Runbooks

**Preflight:** verify Python version, input schema, policy thresholds, retention limit, read-only mode and expected service names.

**Validation failure:** stop ingestion, preserve sanitized failing fixture and error class, correct source data; do not bypass invariants.

**Unexpected classification:** compare latest immutable snapshot with policy boundaries and expected severity; reproduce in unit tests.

**Memory growth:** inspect history length and object count, verify retention bounds, restart only after collecting evidence.

**Change control:** require review for threshold changes, test boundary cases, document rollback to previous policy.

## 11. Hands-on and assessment

[Chapter 031 — Object-Oriented SRE/DBRE Monitoring Lab](labs/031-object-oriented-sre-dbre-monitoring-lab.md) provides complete code, a synthetic fixture, 30 automated tests, failure injection and an operational checklist.

**Acceptance:** all tests run locally, independent monitor state, immutable snapshots, bounded history, validated thresholds, deterministic output, and no network or destructive actions. Repeat the tests in your environment.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Classes][doc-1]
2. PostgreSQL current — [The Cumulative Statistics System][doc-2]
3. Python 3.12 — [Data model][doc-3]
4. Python 3.12 — [Built-in Functions][doc-4]
5. Elastic — [Tune Elasticsearch for search speed][doc-5]
6. Python 3.12 — [Built-in Exceptions][doc-6]

### Additional reading for the chapter and lab

7. Python 3.12 — [Descriptor Guide][doc-7]
8. Python 3.12 — [dataclasses — Data Classes][doc-8]
9. Python 3.12 — [collections — Container datatypes][doc-9]
10. Python 3.12 — [Built-in Types][doc-10]
11. Python 3.12 — [copy — Shallow and deep copy operations][doc-11]
12. Python 3.12 — [logging — Logging facility for Python][doc-12]
13. Apache Kafka 4.1 — [Design][doc-13]
14. Snowflake — [QUERY\_HISTORY view][doc-14]
15. Kubernetes — [The Kubernetes API][doc-15]
16. Python 3.12 — [Errors and Exceptions][doc-16]
17. Python 3.12 — [unittest — Unit testing framework][doc-17]
18. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-18]
19. Python 3.12 — [json — JSON encoder and decoder][doc-19]
20. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-20]
21. Python 3.12 — [io — Core tools for working with streams][doc-21]
22. Python 3.12 — [venv — Creation of virtual environments][doc-22]
23. Python 3.12 — [py\_compile — Compile Python source files][doc-23]

[doc-1]: https://docs.python.org/3.12/tutorial/classes.html
[doc-2]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-3]: https://docs.python.org/3.12/reference/datamodel.html
[doc-4]: https://docs.python.org/3.12/library/functions.html
[doc-5]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-6]: https://docs.python.org/3.12/library/exceptions.html
[doc-7]: https://docs.python.org/3.12/howto/descriptor.html
[doc-8]: https://docs.python.org/3.12/library/dataclasses.html
[doc-9]: https://docs.python.org/3.12/library/collections.html
[doc-10]: https://docs.python.org/3.12/library/stdtypes.html
[doc-11]: https://docs.python.org/3.12/library/copy.html
[doc-12]: https://docs.python.org/3.12/library/logging.html
[doc-13]: https://kafka.apache.org/41/design/design/
[doc-14]: https://docs.snowflake.com/en/sql-reference/account-usage/query_history
[doc-15]: https://kubernetes.io/docs/concepts/overview/kubernetes-api/
[doc-16]: https://docs.python.org/3.12/tutorial/errors.html
[doc-17]: https://docs.python.org/3.12/library/unittest.html
[doc-18]: https://docs.python.org/3.12/library/argparse.html
[doc-19]: https://docs.python.org/3.12/library/json.html
[doc-20]: https://docs.python.org/3.12/library/pathlib.html
[doc-21]: https://docs.python.org/3.12/library/io.html
[doc-22]: https://docs.python.org/3.12/library/venv.html
[doc-23]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 030](../03-functions-modules-packages/030-functions-modules-packaging-production-ready-sre-cli-capstone.md) · [Part 4 directory](../README.md#part-4) · [Next · 032](032-instance-class-static-methods-object-lifecycle.md)
