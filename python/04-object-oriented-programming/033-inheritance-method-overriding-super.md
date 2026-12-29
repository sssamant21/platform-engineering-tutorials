# Chapter 033 — Inheritance, Method Overriding and `super()`

## Extend a message

```python
class Card:
    def text(self):
        return "Welcome"

class PartyCard(Card):
    def text(self):
        return super().text() + "!"

print(PartyCard().text())
```

Expected output is `Welcome!`.

super() delegates to the next implementation. Change the base message.

The super proxy follows the method resolution order. ([1][doc-1])

## Extend a loan with inheritance

A standard loan lasts fourteen days. A member with an extension gets seven more. The subclass overrides one method and reuses the date calculation.

```python
from datetime import date, timedelta

class StandardLoan:
    def days(self):
        return 14

    def due_date(self, start):
        return start + timedelta(days=self.days())

class ExtendedLoan(StandardLoan):
    def days(self):
        return super().days() + 7

start = date(2026, 5, 1)
print(StandardLoan().due_date(start))
print(ExtendedLoan().due_date(start))
```

```text
2026-05-15
2026-05-22
```

Both objects use the inherited due_date method. Inside it, self.days() selects the implementation on the current object. In ExtendedLoan, super() continues method lookup after ExtendedLoan in the method resolution order. In this example that finds StandardLoan.

Try changing fourteen to ten in StandardLoan. Both dates move. Would you want that coupling for a fixed three-day loan?

A timedelta represents a duration that can be added to a date. ([2][doc-2])

[Python reference](https://docs.python.org/3.12/library/functions.html#super) · [Course directory](../README.md) · [Next example](../04-object-oriented-programming/034-polymorphism-duck-typing-protocol-based-design.md)

## Optional engineering extension

**Part 04 — Object-Oriented Programming | Python 3.10+ | 3–4 hours**

## Objectives

Explain base and derived classes, inherited state and behavior, method overriding, `super()`, method resolution order (MRO), cooperative multiple inheritance, substitutability, and composition tradeoffs. Build safe read-only SRE/DBRE diagnostic adapters and verify behavior with automated tests.

## 1. Why inheritance matters in operational tooling

An SRE fleet may share a validation/reporting contract while applying different health policies for PostgreSQL replication lag, Elasticsearch search latency and Kafka consumer lag. A base class can own shared invariants; subclasses can implement domain-specific classification. Inheritance is appropriate only when subclasses truly satisfy the base contract. Otherwise use composition and explicit strategy objects. ()

```text
                   BaseHealthCheck
                   /      |      \
                  /       |       \
       PostgreSQLLag  Elasticsearch  KafkaLag
          Check          Check       Check
```

The lab uses **synthetic metrics only**; no database or cluster is contacted.

Kafka exposes consumer lag metrics for monitoring. ([3][doc-3]) PostgreSQL reports backend state and waits through pg_stat_activity. ([4][doc-4])

Additional replicas may increase search throughput depending on available resources. ([5][doc-5])

## 2. Base and derived classes

```python
class BaseCheck:
    def __init__(self, service):
        self.service = service

    def describe(self):
        return {"service": self.service}

class PostgreSQLCheck(BaseCheck):
    def describe(self):
        result = super().describe()
        return {**result, "engine": "postgresql"}
```

The subclass inherits the base constructor unless it overrides it. `super()` delegates to the next implementation in the class's MRO; it is **not always equivalent to calling the direct parent by name**.

If a subclass defines its own `__init__`, Python does not automatically call the base initializer. In a cooperative hierarchy, each participating initializer passes the remaining arguments to `super()`. By the time the chain reaches `object.__init__`, there should be no extra arguments.

## 3. Method overriding and contracts

An override replaces inherited behavior for instances of the subclass. Preserve input and output contracts, exception behavior, safety guarantees and the base class's documented invariants. Do not make a subclass require unexpected credentials, perform mutations, or change JSON field types.

**Liskov substitution principle:** code that expects a base check should be able to use a derived check without breaking assumptions. Keep all adapters read-only, deterministic, and bounded.

A subclass can override an inherited method. ([6][doc-6])

## 4. Abstract base classes

`abc.ABC` and `@abstractmethod` can enforce implementation of a required method:

```python
from abc import ABC, abstractmethod

class BaseCheck(ABC):
    @abstractmethod
    def classify(self, value):
        raise NotImplementedError
```

Instantiating an abstract class before implementing required methods raises `TypeError`. Python tracks unresolved abstract names. Replacing an abstract method with a noncallable value can make the class instantiable even though calling the method then fails. Check the signature with a type checker and exercise each override with contract tests. Tests must validate behavioral contracts.

A class with unresolved abstract methods cannot be instantiated under ABCMeta. ([7][doc-7])

## 5. `super()` and method resolution order

Python uses C3 linearization to determine MRO. Inspect `SomeClass.__mro__` or `SomeClass.mro()`. Cooperative mixins should call `super()` when their chain is designed for it, and avoid directly invoking a named parent, which can skip or duplicate work in diamond inheritance.

```python
class Root:
    def tags(self):
        return ["root"]

class AuditMixin(Root):
    def tags(self):
        return ["audit", *super().tags()]

class RetryMixin(Root):
    def tags(self):
        return ["retry", *super().tags()]

class Tool(AuditMixin, RetryMixin):
    pass

assert Tool().tags() == ["audit", "retry", "root"]
```

MRO for `Tool`: `Tool → AuditMixin → RetryMixin → Root → object`. Be cautious with multiple inheritance and incompatible constructor signatures.

Python uses C3 linearization for method resolution. ([8][doc-8])

## 6. Architecture and safety

```text
JSON fixture → strict input validation → BaseHealthCheck contract
                                          |
                              +-----------+-----------+
                              |           |           |
                            PG lag       ES query     Kafka lag
                              |           |           |
                              +-----------+-----------+
                                          |
                                 Fleet report + JSON
```

Base class owns service identity, threshold validation, sanitized report schema and severity ordering. Derived classes supply domain names and units; overriding classification is permitted only within a documented contract. Do not allow subclasses to bypass validation.

## 7. Production SRE/DBRE scenarios

| Adapter | Synthetic metric | Example operational policy |
|---|---|---|
| PostgreSQL | replication lag seconds | warning 30 s, critical 120 s |
| Elasticsearch | query latency milliseconds | warning 200 ms, critical 500 ms |
| Kafka | consumer lag messages | warning 1,000, critical 10,000 |

These thresholds are **illustrative**, not universal production SLOs. Actual values require workload-specific baselines and service-owner approval.

## 8. Troubleshooting

| Symptom | Cause | Response |
|---|---|---|
| `TypeError: abstract class` | Required method not implemented | Implement override |
| Unexpected method selected | MRO misunderstanding | Inspect `__mro__` |
| Base initialization skipped | Missing `super().__init__` | Call cooperative constructor |
| Duplicate initialization | Explicit parent calls in diamond | Use consistent `super()` chain |
| Derived class breaks JSON | Incompatible override | Add contract tests |
| Unsafe subclass mutation | Inheritance used as privilege boundary | Enforce auth at adapter boundary |
| Class explosion | Overusing inheritance | Prefer composition/strategy |
| Shared mutable class state | Mutable class attribute | Use per-instance state |
| Wrong severity at boundary | Inclusive threshold mismatch | Test exact warning/critical limits |

## 9. Runbooks

**Preflight:** confirm adapter type, approved thresholds, source schema, read-only mode, Python version and test results.

**Incorrect classification:** reproduce with synthetic boundary values, inspect MRO and override, compare base contract, revert unsafe subclass changes.

**Unexpected initialization error:** inspect constructor chain and verify every required base invariant was initialized.

**Incident response:** stop automated action on schema drift, preserve sanitized JSON and package version, roll back the adapter, and escalate to service owners. Never infer production health from a synthetic fixture.

## 10. Hands-on lab and assessment

[Chapter 033 — Inheritance and Health Adapter Lab](labs/033-inheritance-sre-dbre-health-adapters-lab.md) includes complete code, executable synthetic fixtures, 32 unit tests, failure injection, operational runbooks and acceptance criteria.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Built-in Functions][doc-1]
2. Python 3.12 — [datetime — Basic date and time types][doc-2]
3. Apache Kafka 4.1 — [Monitoring][doc-3]
4. PostgreSQL current — [The Cumulative Statistics System][doc-4]
5. Elastic — [Tune Elasticsearch for search speed][doc-5]
6. Python 3.12 — [Classes][doc-6]
7. Python 3.12 — [abc — Abstract Base Classes][doc-7]
8. Python 3.12 — [The Python 2.3 Method Resolution Order][doc-8]

### Additional reading for the chapter and lab

9. Python 3.12 — [typing — Support for type hints][doc-9]
10. Python 3.12 — [Errors and Exceptions][doc-10]
11. Python 3.12 — [unittest — Unit testing framework][doc-11]
12. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-12]
13. Python 3.12 — [json — JSON encoder and decoder][doc-13]
14. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-14]
15. Python 3.12 — [io — Core tools for working with streams][doc-15]
16. Python 3.12 — [venv — Creation of virtual environments][doc-16]
17. Python 3.12 — [py\_compile — Compile Python source files][doc-17]
18. Python 3.12 — [Built-in Functions · super][doc-18]

[doc-1]: https://docs.python.org/3.12/library/functions.html
[doc-2]: https://docs.python.org/3.12/library/datetime.html
[doc-3]: https://kafka.apache.org/41/operations/monitoring/
[doc-4]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-5]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-6]: https://docs.python.org/3.12/tutorial/classes.html
[doc-7]: https://docs.python.org/3.12/library/abc.html
[doc-8]: https://docs.python.org/3.12/howto/mro.html
[doc-9]: https://docs.python.org/3.12/library/typing.html
[doc-10]: https://docs.python.org/3.12/tutorial/errors.html
[doc-11]: https://docs.python.org/3.12/library/unittest.html
[doc-12]: https://docs.python.org/3.12/library/argparse.html
[doc-13]: https://docs.python.org/3.12/library/json.html
[doc-14]: https://docs.python.org/3.12/library/pathlib.html
[doc-15]: https://docs.python.org/3.12/library/io.html
[doc-16]: https://docs.python.org/3.12/library/venv.html
[doc-17]: https://docs.python.org/3.12/library/py_compile.html
[doc-18]: https://docs.python.org/3.12/library/functions.html#super

---

[Previous · 032](032-instance-class-static-methods-object-lifecycle.md) · [Part 4 directory](../README.md#part-4) · [Next · 034](034-polymorphism-duck-typing-protocol-based-design.md)
