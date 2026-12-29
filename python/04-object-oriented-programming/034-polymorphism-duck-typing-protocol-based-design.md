# Chapter 034 — Polymorphism, Duck Typing and Protocol-Based Design

## Use a shared behavior

```python
def size(value):
    return len(value)

print(size("cat"), size([1, 2]))
```

Expected output is `3 2`.

Both objects support len. Try an integer and explain the exception.

The len function returns the number of items in an object that supports it. ([1][doc-1])

## Send the same request to different objects

Polymorphism lets the same function work with different objects. Here the caller asks for a label. Each object decides how to produce it.

```python
from typing import Protocol

class Label(Protocol):
    def text(self) -> str: ...

class Shelf:
    def text(self) -> str:
        return "Shelf A"

class Desk:
    def text(self) -> str:
        return "Returns desk"

def display(label: Label):
    print(label.text())

for place in (Shelf(), Desk()):
    display(place)
```

```text
Shelf A
Returns desk
```

Neither class inherits from Label. They both provide the required method. Calling the method directly relies on duck typing. The protocol documents the required shape for readers and static type checkers. Python does not automatically check the annotation at the call.

Add a ReadingRoom class that returns "Quiet area". You can use it without changing display.

[Python reference](https://docs.python.org/3.12/library/typing.html#typing.Protocol) · [Course directory](../README.md) · [Next example](../04-object-oriented-programming/035-abstract-base-classes-interfaces-composition-patterns.md)

## Optional engineering extension

**Part 04 — Object-Oriented Programming | Python 3.10+ | 3–4 hours**

## Learning outcomes

Design interchangeable SRE/DBRE adapters using structural polymorphism, duck typing, `typing.Protocol`, `@runtime_checkable`, and dependency injection. Separate metric collection from policy and reporting; test against fakes; understand runtime versus static type checking; build a deterministic, offline, read-only health reporter.

## 1. What is polymorphism?

Polymorphism lets one consumer use objects with different concrete types through the same behavioral interface. Python naturally supports **duck typing**: if an object provides the required methods, callers can use it without inheritance.

```python
def summarize(adapter):
    return adapter.read_metric()

class PostgreSQLAdapter:
    def read_metric(self):
        return 42.0

class ElasticsearchAdapter:
    def read_metric(self):
        return 180.0
```

The consumer does not need `isinstance(adapter, BaseAdapter)`. Unlike inheritance-based designs, this approach permits independent adapters to implement the same contract.

A subclass can override an inherited method. ([2][doc-2])

## 2. Structural typing with Protocol

```python
from typing import Protocol

class MetricReader(Protocol):
    def read_metric(self) -> float: ...

def collect(reader: MetricReader) -> float:
    return reader.read_metric()
```

Static type checkers can verify structural conformance without explicit subclassing. Python does **not** enforce Protocol annotations at runtime. `@runtime_checkable` supports limited presence-based `isinstance` checks but does **not** validate method signatures, return types, exception safety, read-only permissions, or semantic behavior. Explicit input validation and contract tests remain essential.

For example, a reader with `read_metric(self, path)` can pass a runtime presence check for a method named `read_metric`, yet `reader.read_metric()` raises `TypeError`. On Python 3.12 runtime protocol checks use static attribute lookup and freeze the set of required members when the protocol class is created. Use `@runtime_checkable` before trying `isinstance` with a protocol.

A runtime-checkable protocol checks attribute presence without enforcing method signatures. ([3][doc-3]) Protocols support structural subtyping. ([4][doc-4])

## 3. Dependency injection

Instead of constructing a database client inside a reporter, inject a reader:

```python
from typing import Protocol

class MetricReader(Protocol):
    def read_metric(self) -> float: ...

class Reporter:
    def __init__(self, reader: MetricReader):
        self._reader = reader

    def report(self):
        return self._reader.read_metric()
```

The production adapter could later use approved read-only APIs, while a test passes an in-memory fake. Constructor injection is simple, explicit, and avoids global state. Factories can select adapters from an **allowlist**, not arbitrary module names from untrusted input.

## 4. Architecture

```text
            synthetic JSON fixture
                     |
               adapter factory
                     |
        +------------+------------+
        |            |            |
    PG lag       ES latency     Kafka lag
        |            |            |
        +------------+------------+
                     |
              MetricReader
                Protocol
                     |
              HealthReporter
           validated policy/units
                     |
           deterministic JSON output
```

The reader contract returns a finite nonnegative numeric metric. A reporter applies threshold policy; adapters never perform remediation. This lab makes **no network calls**.

## 5. Contracts and operational safety

A protocol documents the shape of an interface, but production correctness requires semantic constraints: unit identity, timeout budget, freshness, authentication scope, retries, and failure handling. Distinguish “reader exists” from “reader is safe.” Never pass untrusted configuration directly to a dynamic import or unrestricted plugin loader.

Use strict threshold validation: `0 < warning < critical`; warning/critical comparisons are inclusive. Reject `bool`, NaN, infinity and negative values. Report a stable JSON schema with service, adapter kind, unit, value and status.

A protocol can describe a structural interface. ([3][doc-3])

## 6. Choosing an abstraction

| Technique | Best use | Caution |
|---|---|---|
| Duck typing | Small, flexible APIs | Contract discoverability |
| `Protocol` | Structural static typing | No runtime validation by default |
| `ABC` | Shared base invariants | Tight inheritance coupling |
| Composition | Swap policy, reader, logger | Requires explicit wiring |
| Adapter factory | Approved implementation selection | Allowlist and validation required |

Use a Protocol for the reader boundary, composition for the reporter, and a factory for reviewed adapter selection.

A compatible object can satisfy a protocol without explicit inheritance. ([5][doc-5])

## 7. Production SRE/DBRE applications

- PostgreSQL: read-only replication-lag query adapter with statement timeout and scoped identity.
- Elasticsearch: search-latency metrics adapter with request timeout and index-safe permissions.
- Kafka: consumer-lag adapter using approved metrics endpoints.
- Kubernetes: status reader scoped to a namespace with RBAC `get/list` only.
- Snowflake: query-duration metrics adapter with minimum required role and query tagging.

These are future integration patterns; the executable lab intentionally uses synthetic fixtures rather than real infrastructure.

Kafka exposes consumer lag metrics for monitoring. ([6][doc-6]) A RoleBinding grants permissions within a namespace. ([7][doc-7])

PostgreSQL reports backend state and waits through pg_stat_activity. ([8][doc-8]) Additional replicas may increase search throughput depending on available resources. ([9][doc-9])

## 8. Troubleshooting

| Symptom | Likely cause | Response |
|---|---|---|
| `AttributeError: read_metric` | Adapter misses protocol method | Add method / static check |
| Runtime `isinstance` passes but method fails | Signature/return not checked | Validate values and contract-test |
| Wrong units | Adapter and policy disagree | Enforce unit metadata |
| Unexpected real API call in test | Hidden dependency | Inject fake reader |
| Invalid metric accepted | Missing finite check | Validate at boundary |
| Different JSON schemas | Reporter coupled to adapter | Centralize reporting |
| Unknown adapter selected | Unsafe dynamic dispatch | Use explicit allowlist |
| Slow tests | External dependencies | Use deterministic in-memory fakes |
| False green health | Stale sample | Add freshness checks to production adapters |

Type annotations alone do not enforce argument types at runtime. ([3][doc-3])

## 9. Operational runbooks

**Adapter contract failure:** halt report generation, record sanitized adapter kind and exception, compare with protocol and contract tests, revert incompatible adapter.

**Wrong classification:** confirm unit, metric freshness and threshold policy; reproduce with synthetic boundary fixtures and review SLOs.

**Unexpected network activity:** stop execution, inspect dependency construction and import-time side effects, replace with offline fake for tests, require explicit authorization for live adapters.

**Release:** run unit and integration tests, static type checking in CI if available, scan dependencies, pin artifacts, review least privilege and preserve rollback.

## 10. Lab and acceptance

[Chapter 034 — Protocol-Based SRE/DBRE Adapter Lab](labs/034-protocol-based-sre-dbre-adapters-lab.md) includes full runnable source, a synthetic fixture, 32 unit tests, failure injection, runbooks and acceptance checklist.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Built-in Functions][doc-1]
2. Python 3.12 — [Classes][doc-2]
3. Python 3.12 — [typing — Support for type hints][doc-3]
4. Python PEPs — [PEP 544 – Protocols: Structural subtyping (static duck typing)][doc-4]
5. Python typing — [Protocols][doc-5]
6. Apache Kafka 4.1 — [Monitoring][doc-6]
7. Kubernetes — [Using RBAC Authorization][doc-7]
8. PostgreSQL current — [The Cumulative Statistics System][doc-8]
9. Elastic — [Tune Elasticsearch for search speed][doc-9]

### Additional reading for the chapter and lab

10. Python 3.12 — [collections.abc — Abstract Base Classes for Containers][doc-10]
11. Python 3.12 — [unittest — Unit testing framework][doc-11]
12. Python 3.12 — [abc — Abstract Base Classes][doc-12]
13. Snowflake — [QUERY\_HISTORY view][doc-13]
14. Python 3.12 — [Built-in Exceptions][doc-14]
15. Python 3.12 — [dataclasses — Data Classes][doc-15]
16. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-16]
17. Python 3.12 — [json — JSON encoder and decoder][doc-17]
18. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-18]
19. Python 3.12 — [io — Core tools for working with streams][doc-19]
20. Python 3.12 — [venv — Creation of virtual environments][doc-20]
21. Python 3.12 — [py\_compile — Compile Python source files][doc-21]
22. Python 3.12 — [typing — Support for type hints · typing.Protocol][doc-22]

[doc-1]: https://docs.python.org/3.12/library/functions.html
[doc-2]: https://docs.python.org/3.12/tutorial/classes.html
[doc-3]: https://docs.python.org/3.12/library/typing.html
[doc-4]: https://peps.python.org/pep-0544/
[doc-5]: https://typing.python.org/en/latest/spec/protocol.html
[doc-6]: https://kafka.apache.org/41/operations/monitoring/
[doc-7]: https://kubernetes.io/docs/reference/access-authn-authz/rbac/
[doc-8]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-9]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-10]: https://docs.python.org/3.12/library/collections.abc.html
[doc-11]: https://docs.python.org/3.12/library/unittest.html
[doc-12]: https://docs.python.org/3.12/library/abc.html
[doc-13]: https://docs.snowflake.com/en/sql-reference/account-usage/query_history
[doc-14]: https://docs.python.org/3.12/library/exceptions.html
[doc-15]: https://docs.python.org/3.12/library/dataclasses.html
[doc-16]: https://docs.python.org/3.12/library/argparse.html
[doc-17]: https://docs.python.org/3.12/library/json.html
[doc-18]: https://docs.python.org/3.12/library/pathlib.html
[doc-19]: https://docs.python.org/3.12/library/io.html
[doc-20]: https://docs.python.org/3.12/library/venv.html
[doc-21]: https://docs.python.org/3.12/library/py_compile.html
[doc-22]: https://docs.python.org/3.12/library/typing.html#typing.Protocol

---

[Previous · 033](033-inheritance-method-overriding-super.md) · [Part 4 directory](../README.md#part-4) · [Next · 035](035-abstract-base-classes-interfaces-composition-patterns.md)
