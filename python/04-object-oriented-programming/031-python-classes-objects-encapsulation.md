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

## 10. Runbooks

**Preflight:** verify Python version, input schema, policy thresholds, retention limit, read-only mode and expected service names.

**Validation failure:** stop ingestion, preserve sanitized failing fixture and error class, correct source data; do not bypass invariants.

**Unexpected classification:** compare latest immutable snapshot with policy boundaries and expected severity; reproduce in unit tests.

**Memory growth:** inspect history length and object count, verify retention bounds, restart only after collecting evidence.

**Change control:** require review for threshold changes, test boundary cases, document rollback to previous policy.

## 11. Hands-on and assessment

[Chapter 031 — Object-Oriented SRE/DBRE Monitoring Lab](labs/031-object-oriented-sre-dbre-monitoring-lab.md) provides complete code, a synthetic fixture, 30 automated tests, failure injection and an operational checklist.

**Acceptance:** all tests run locally, independent monitor state, immutable snapshots, bounded history, validated thresholds, deterministic output, and no network or destructive actions. Repeat the tests in your environment.

---

[Previous · 030](../03-functions-modules-packages/030-functions-modules-packaging-production-ready-sre-cli-capstone.md) · [Part 4 directory](../README.md#part-4) · [Next · 032](032-instance-class-static-methods-object-lifecycle.md)
