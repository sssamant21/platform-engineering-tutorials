# Chapter 036 — Dataclasses, Properties and Python Object Models

## Compute a property

```python
from dataclasses import dataclass

@dataclass
class Square:
    side: int

    @property
    def area(self):
        return self.side ** 2

print(Square(5).area)
```

Expected output is `25`.

The property derives area on access. Change side after construction.

The dataclass decorator identifies fields through variable annotations. ([1][doc-1])

## Store facts and calculate a property

A dataclass generates routine methods such as an initializer. Keep pages and pages_read as stored facts. Calculate the remainder when someone asks for it.

```python
from dataclasses import dataclass, replace

@dataclass(frozen=True)
class Progress:
    pages: int
    pages_read: int = 0

    def __post_init__(self):
        if type(self.pages) is not int or type(self.pages_read) is not int:
            raise TypeError("Use integer page counts")
        if not 0 <= self.pages_read <= self.pages:
            raise ValueError("Invalid page count")

    @property
    def remaining(self):
        return self.pages - self.pages_read

before = Progress(80, 15)
after = replace(before, pages_read=20)
print(before.remaining, after.remaining)
```

```text
65 60
```

Read remaining like an attribute, without parentheses. replace constructs another instance and runs initialization checks again. Try pages_read=81 and explain why the original is unchanged.

Freezing prevents ordinary attribute assignment. A list stored inside a frozen object could still change. These fields contain integers, so that issue does not arise here.

A property can route attribute access through a getter. ([2][doc-2])

[Python reference](https://docs.python.org/3.12/library/dataclasses.html) · [Course directory](../README.md) · [Next example](../04-object-oriented-programming/037-magic-methods-dunder-protocols-operator-overloading.md)

## Optional engineering extension

**Part 04 — Object-Oriented Programming | Python 3.10+ | 3–4 hours**

## Learning outcomes

Use `@dataclass`, `field()`, `__post_init__`, `frozen=True`, `slots=True` (Python 3.10+), `default_factory`, computed properties, explicit serialization, equality, representation and defensive validation. Distinguish shallow immutability from deep immutability and model reliable SRE/DBRE telemetry and configuration.

## 1. Why object models matter

Production diagnostics pass structured data across ingestion, policy, reporting and alerting boundaries. Mutable dictionaries make it easy to change units, thresholds or labels inadvertently. Dataclasses provide concise constructors, readable representations, value equality and optional immutability while keeping validation explicit.

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class Lag:
    service: str
    seconds: float

assert Lag("pg", 2.0) == Lag("pg", 2.0)
```

Dataclasses do not automatically validate types at runtime. `Lag("pg", "slow")` can still be constructed unless you add checks.

## 2. Generated methods and field design

By default, `@dataclass` generates `__init__`, `__repr__`, and `__eq__`. Options include `order=True`, `frozen=True`, `slots=True`, `kw_only=True` and `repr=False` on sensitive fields. Generated representations must never be treated as a security boundary: explicitly exclude secrets and avoid logging raw objects.

```python
from dataclasses import dataclass, field

@dataclass(slots=True)
class ProbeState:
    observations: list[float] = field(default_factory=list)
```

Avoid `observations=[]` or other shared mutable defaults. `default_factory` creates a new list for each instance.

A default factory can create a separate mutable value for each instance. ([1][doc-1])

## 3. `__post_init__` and frozen validation

```python
from dataclasses import dataclass

@dataclass(frozen=True, slots=True)
class Thresholds:
    warning: float
    critical: float

    def __post_init__(self):
        for value in (self.warning, self.critical):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value < float("inf"):
                raise ValueError("invalid threshold")
        if not 0 < self.warning < self.critical:
            raise ValueError("thresholds must be ordered")
```

With frozen dataclasses, use `object.__setattr__` only when essential for normalized derived fields during `__post_init__`; do not use it to bypass invariants later.

The generated initializer calls `__post_init__`. If you write your own initializer, call the validation yourself. `dataclasses.replace(before, pages_read=20)` constructs a new instance through its initializer, so the example checks the range again. Try `pages_read=81` for an 80-page book and expect `ValueError`. A `default_factory=list` gives each instance a fresh list.

## 4. Shallow versus deep immutability

A frozen dataclass prevents ordinary attribute reassignment, but does not recursively freeze nested lists and dictionaries.

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class UnsafeSnapshot:
    labels: dict[str, str]  # mutable even though outer instance is frozen
```

Use tuples of immutable pairs or defensive copies. Avoid claiming that `frozen=True` protects secrets, thread safety or authorization.

Shallow copies retain references to nested objects. ([3][doc-3])

## 5. Properties and derived data

`@property` exposes computed information through an attribute-like interface. Prefer computed properties when derivation is cheap and deterministic.

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class ErrorStats:
    errors: int
    requests: int

    def __post_init__(self):
        if type(self.requests) is not int or type(self.errors) is not int:
            raise TypeError("expected integer counts")
        if self.requests <= 0 or not 0 <= self.errors <= self.requests:
            raise ValueError("invalid counts")

    @property
    def error_rate(self):
        return self.errors / self.requests
```

Validate `requests > 0` and `0 <= errors <= requests` before constructing a production-quality model. Properties with setters can enforce controlled mutation on non-frozen classes; choose immutability when a telemetry snapshot should never change.

## 6. Architecture

```text
synthetic JSON fixture
       |
       v
validated immutable MetricSnapshot
       |
       v
validated immutable ThresholdPolicy
       |
       v
HealthEvaluation (derived status property)
       |
       v
explicit allowlisted serializer
       |
       v
deterministic JSON report
```

The lab uses immutable value objects for configuration and measurements and a mutable, bounded `SnapshotBuffer` with defensive tuple exposure. No live service connections are made.

## 7. Object representation, equality and serialization

`repr` is useful for debugging but must be sanitized. `dataclasses.asdict` recursively copies dataclass fields, which can unintentionally include credentials or large payloads. Prefer an explicit `to_public_dict()` method with an allowlist and a schema version. Generated equality compares the fields marked `compare=True` in declaration order and requires identical concrete types. Two different instances can compare equal. Use `is` to check identity.

Excluding a field from the generated representation does not remove the field. ([1][doc-1]) A deep copy recursively copies nested components, subject to type-specific behavior. ([3][doc-3])

## 8. SRE/DBRE use cases

| Domain | Immutable model | Derived property |
|---|---|---|
| PostgreSQL | ReplicationLagSnapshot | Lag severity |
| Elasticsearch | SearchLatencySnapshot | Threshold status |
| Kafka | ConsumerOffsetSnapshot | Backlog health |
| Kubernetes | WorkloadHealthSnapshot | Ready fraction |
| Redis | MemorySnapshot | Utilization ratio |

Units, timestamps, freshness, ownership and environment must be explicit in real production telemetry.

PostgreSQL reports backend state and waits through pg_stat_activity. ([4][doc-4]) Additional replicas may increase search throughput depending on available resources. ([5][doc-5])

## 9. Troubleshooting

| Symptom | Cause | Remediation |
|---|---|---|
| `FrozenInstanceError` | Mutating frozen instance | Construct a new snapshot or use `replace()` |
| Unexpected nested mutation | Frozen outer object holds dict/list | Convert to immutable tuples |
| Shared observations | Mutable class/default state | Use `default_factory` |
| `ZeroDivisionError` | Invalid request count | Validate in `__post_init__` |
| `TypeError` during JSON encoding | Dataclass not serializable directly | Use allowlisted mapping |
| Sensitive data in logs | Automatic `repr` or `asdict` | Redact and serialize explicitly |
| Invalid NaN accepted | Type hints not enforced | Runtime finite validation |
| High memory use | Unbounded telemetry buffer | Bound retention and test it |

TypeError can indicate an operation on an inappropriate type. ([6][doc-6])

## 10. Production runbooks

**Schema drift:** stop report publication, compare fixture to documented schema, preserve sanitized failing example, add regression test, then deploy compatible parser.

**Unexpected mutation:** identify mutable nested references, switch to immutable normalized data and verify copy boundaries.

**Incorrect health status:** check units, threshold policy, denominator validation and inclusive boundary conditions before escalating.

**Release and rollback:** run unit tests, pin Python/runtime dependencies, stage on synthetic fixtures, validate JSON consumers and preserve previous artifact.

## 11. Hands-on and acceptance

[Chapter 036 — Immutable SRE/DBRE Telemetry Object Models Lab](labs/036-immutable-sre-dbre-telemetry-object-models-lab.md) contains full source code, CLI, synthetic fixture, **32 automated tests**, failure injection and operational runbooks.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [dataclasses — Data Classes][doc-1]
2. Python 3.12 — [Built-in Functions][doc-2]
3. Python 3.12 — [copy — Shallow and deep copy operations][doc-3]
4. PostgreSQL current — [The Cumulative Statistics System][doc-4]
5. Elastic — [Tune Elasticsearch for search speed][doc-5]
6. Python 3.12 — [Built-in Exceptions][doc-6]

### Additional reading for the chapter and lab

7. Python 3.12 — [collections — Container datatypes][doc-7]
8. Python 3.12 — [Data model][doc-8]
9. Apache Kafka 4.1 — [KafkaConsumer (clients 4.1.2 API)][doc-9]
10. Redis — [INFO][doc-10]
11. Kubernetes — [The Kubernetes API][doc-11]
12. Python 3.12 — [logging — Logging facility for Python][doc-12]
13. Python 3.12 — [unittest — Unit testing framework][doc-13]
14. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-14]
15. Python 3.12 — [json — JSON encoder and decoder][doc-15]
16. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-16]
17. Python 3.12 — [io — Core tools for working with streams][doc-17]
18. Python 3.12 — [venv — Creation of virtual environments][doc-18]
19. Python 3.12 — [py\_compile — Compile Python source files][doc-19]

[doc-1]: https://docs.python.org/3.12/library/dataclasses.html
[doc-2]: https://docs.python.org/3.12/library/functions.html
[doc-3]: https://docs.python.org/3.12/library/copy.html
[doc-4]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-5]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-6]: https://docs.python.org/3.12/library/exceptions.html
[doc-7]: https://docs.python.org/3.12/library/collections.html
[doc-8]: https://docs.python.org/3.12/reference/datamodel.html
[doc-9]: https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html
[doc-10]: https://redis.io/docs/latest/commands/info/
[doc-11]: https://kubernetes.io/docs/concepts/overview/kubernetes-api/
[doc-12]: https://docs.python.org/3.12/library/logging.html
[doc-13]: https://docs.python.org/3.12/library/unittest.html
[doc-14]: https://docs.python.org/3.12/library/argparse.html
[doc-15]: https://docs.python.org/3.12/library/json.html
[doc-16]: https://docs.python.org/3.12/library/pathlib.html
[doc-17]: https://docs.python.org/3.12/library/io.html
[doc-18]: https://docs.python.org/3.12/library/venv.html
[doc-19]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 035](035-abstract-base-classes-interfaces-composition-patterns.md) · [Part 4 directory](../README.md#part-4) · [Next · 037](037-magic-methods-dunder-protocols-operator-overloading.md)
