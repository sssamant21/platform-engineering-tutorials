# Chapter 035 — Abstract Base Classes, Interfaces and Composition Patterns

## Compose a report

```python
class Report:
    def __init__(self, formatter):
        self.formatter = formatter

print(Report(str.upper).formatter("draft"))
```

Expected output is `DRAFT`.

Swap in str.title without changing Report. ([1][doc-1], [2][doc-2])

## Give a library a loan policy

Abstraction lets the library ask for a loan length without knowing how it is chosen. Composition lets us supply a separate object that chooses the length. The library needs a duration. It can leave the choice of duration to a policy object.

```python
from abc import ABC, abstractmethod

class LoanPolicy(ABC):
    @abstractmethod
    def days(self) -> int:
        pass

class Standard(LoanPolicy):
    def days(self):
        return 14

class Short(LoanPolicy):
    def days(self):
        return 3

class Library:
    def __init__(self, policy):
        self.policy = policy

    def loan_days(self):
        return self.policy.days()

print(Library(Standard()).loan_days())
print(Library(Short()).loan_days())
```

```text
14
3
```

Standard is a kind of LoanPolicy. Library has a policy. Keeping these relationships separate avoids creating one library subclass for every lending rule. Try constructing LoanPolicy() directly. Python raises TypeError because days is abstract. ([3][doc-3])

A subclass can still implement days incorrectly. In the final project the shared due-date calculation also checks the returned value.

[Python reference](https://docs.python.org/3.12/library/abc.html) · [Course directory](../README.md) · [Next example](../04-object-oriented-programming/036-dataclasses-properties-python-object-models.md)

## Optional engineering extension

**Part 04 — Object-Oriented Programming | Python 3.10+ | 3–4 hours**

## Learning objectives

Design explicit interfaces with `abc.ABC` and `@abstractmethod`; distinguish abstract contracts from `typing.Protocol`; apply composition over inheritance; inject metrics sources, policies and sinks; implement an allowlisted plugin registry; validate read-only behavior and stable JSON output; build unit and contract tests.

## 1. Why interfaces matter in SRE and DBRE

A health checker should not need to know whether its metric originates from PostgreSQL, Elasticsearch, Kafka or a synthetic fixture. Separating collection, classification and output prevents a large inheritance hierarchy from accumulating network calls, policy rules, secrets and presentation logic.

An abstract base class (ABC) is useful when an explicit implementation contract and nominal registration are desirable. Python prevents instantiation while abstract methods remain unimplemented, but it does not enforce the semantic correctness of overrides. ([3][doc-3])

```python
from abc import ABC, abstractmethod

class MetricSource(ABC):
    @abstractmethod
    def read(self) -> float:
        """Return a finite, nonnegative metric."""
```

A subclass can remain abstract. To instantiate it, supply a concrete implementation of `read` directly or inherit one. The base class can also provide shared concrete methods. This ABC uses explicit inheritance. An ABC can also recognize virtual subclasses through registration or a custom subclass hook. Registration alone does not install methods or enforce the abstract method checks.

## 2. Interfaces versus structural protocols

| Concern | ABC | Protocol |
|---|---|---|
| Type relationship | Nominal | Structural |
| Requires explicit inheritance | Usually yes | No |
| Runtime abstract-method enforcement | Yes | No |
| Static typing | Yes | Yes |
| Shared implementation | Supported | Possible, but use deliberately |
| Semantic contract verification | Requires tests | Requires tests |

Choose a Protocol for independently implemented third-party readers; choose an ABC when you own a controlled hierarchy and need runtime abstract-method enforcement. ([3][doc-3], [4][doc-4])

## 3. Composition over inheritance

Prefer a `HealthService` that **has a** metric source, policy and sink to a single base class that both fetches metrics, classifies them and writes files. ([3][doc-3])

```text
             HealthService
           /       |       \
     MetricSource  Policy  ResultSink
       /   |   \     |         |
      PG   ES  Kafka  Threshold  JSON memory
            (synthetic lab implementations)
```

Each component has one responsibility and can be replaced independently. Constructor injection makes tests deterministic, prevents implicit production connections, and clarifies resource ownership.

The lab checks `isinstance(source, MetricSource)`. A plain object with a matching `read` method alone fails this check. Chapter 034 demonstrates structural typing instead. The library example uses composition to change loan rules without changing how the library stores books.

Sources [1][doc-1]

## 4. Strategy and adapter patterns

A **strategy** encapsulates interchangeable policy behavior (threshold classification). An **adapter** maps a domain-specific data source to the common `MetricSource.read()` contract. A **sink** accepts a validated report and stores or emits it. The orchestration service coordinates these without implementing their internals. ([3][doc-3])

Keep plugins on an explicit allowlist. Never import arbitrary user-provided module names or execute dynamic code based on a configuration file. The lab's plugin registry maps reviewed names to synthetic classes only.

## 5. Safety contracts

- All metric values must be finite, numeric, nonnegative and not booleans.
- Thresholds must satisfy `0 < warning < critical`.
- Reader methods must not perform writes, remediation or unexpected network calls.
- A sink receives sanitized, schema-stable reports, not credentials.
- Duplicate `(kind, service)` records fail closed.
- A failing reader must not produce a false `healthy` result.
- The synthetic lab uses no network, secrets or infrastructure changes.

Sources [5][doc-5], [3][doc-3]

## 6. Resource ownership and failure behavior

Production readers need bounded timeouts, cancellation, retry budgets and explicit connection ownership. Keep construction side-effect free where possible. Do not retry destructive operations. A failing source should surface a typed error and preserve the incident context without leaking connection strings. ([6][doc-6], [7][doc-7])

## 7. SRE/DBRE architecture examples

| System | Source adapter | Policy | Safe sink |
|---|---|---|---|
| PostgreSQL | Replica lag in seconds | Approved lag thresholds | Structured report |
| Elasticsearch | Query latency in ms | Approved latency thresholds | Structured report |
| Kafka | Consumer lag messages | Approved backlog thresholds | Structured report |
| Kubernetes | Pod readiness summary | Availability policy | Audit report |
| Redis | Memory utilization | Capacity policy | Alert evaluation |

Thresholds in this lab are illustrative; production SLOs require workload-specific baselines and service-owner approval.

Sources [3][doc-3] · Product documentation [8][doc-8], [9][doc-9], [10][doc-10], [11][doc-11], [12][doc-12]

## 8. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Abstract class instantiation fails | Missing implementation | Implement required method |
| Reader returns a string | Violated interface semantics | Validate at orchestration boundary |
| Fake cannot replace production adapter | Hidden dependency | Inject interface |
| Wrong threshold applied | Policy/source coupling | Inject reviewed policy |
| Unknown plugin accepted | Unsafe dynamic loading | Enforce allowlist |
| JSON varies by adapter | Reporting scattered across subclasses | Centralize report construction |
| Sink publishes partial results | Writes during validation | Validate full batch first |
| Silent healthy result after failure | Exception swallowed | Fail closed and surface error |

Sources [3][doc-3], [13][doc-13]

## 9. Production runbooks

**Plugin incident:** disable unreviewed adapter, capture sanitized error, verify registry and package provenance, restore approved implementation.

**Misclassification:** verify units, thresholds, metric freshness and boundary conditions; reproduce with synthetic tests before change.

**Partial report risk:** validate all entries and construct the complete result before calling a sink. For real sinks, use transactional or atomic publication where available.

**Release and rollback:** test contract and integration behavior, review least privilege, pin versions, stage deployment, monitor error rates and retain rollback artifact.

Sources [7][doc-7]

## 10. Hands-on lab and acceptance

[Chapter 035 — Composable SRE/DBRE Health Service Lab](labs/035-composable-sre-dbre-health-service-lab.md) contains complete source, CLI, synthetic fixtures, **32 unit tests**, failure injection and acceptance criteria.

Sources [14][doc-14]

## Official references and further reading

Numbers in the text open the cited sources. Product links explain the tools used in examples. Sample data, thresholds and assessment rules are course choices.

1. Python 3.12 — [Classes][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. Python 3.12 — [abc — Abstract Base Classes][doc-3]
4. Python typing — [Protocols][doc-4]
5. Python 3.12 — [typing — Support for type hints][doc-5]
6. Python 3.12 — [contextlib — Utilities for with-statement contexts][doc-6]
7. Python 3.12 — [Errors and Exceptions][doc-7]
8. Elastic — [Tune Elasticsearch for search speed][doc-8]
9. PostgreSQL current — [The Cumulative Statistics System][doc-9]
10. Apache Kafka 4.1 — [Monitoring][doc-10]
11. Redis — [INFO][doc-11]
12. Kubernetes — [Liveness, Readiness, and Startup Probes][doc-12]
13. Python 3.12 — [Built-in Exceptions][doc-13]
14. Python 3.12 — [unittest — Unit testing framework][doc-14]

### Additional reading for the chapter and lab

15. Python 3.12 — [copy — Shallow and deep copy operations][doc-15]
16. Python 3.12 — [dataclasses — Data Classes][doc-16]
17. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-17]
18. Python 3.12 — [json — JSON encoder and decoder][doc-18]
19. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-19]
20. Python 3.12 — [io — Core tools for working with streams][doc-20]
21. Python 3.12 — [venv — Creation of virtual environments][doc-21]
22. Python 3.12 — [py\_compile — Compile Python source files][doc-22]

[doc-1]: https://docs.python.org/3.12/tutorial/classes.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://docs.python.org/3.12/library/abc.html
[doc-4]: https://typing.python.org/en/latest/spec/protocol.html
[doc-5]: https://docs.python.org/3.12/library/typing.html
[doc-6]: https://docs.python.org/3.12/library/contextlib.html
[doc-7]: https://docs.python.org/3.12/tutorial/errors.html
[doc-8]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-9]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-10]: https://kafka.apache.org/41/operations/monitoring/
[doc-11]: https://redis.io/docs/latest/commands/info/
[doc-12]: https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/
[doc-13]: https://docs.python.org/3.12/library/exceptions.html
[doc-14]: https://docs.python.org/3.12/library/unittest.html
[doc-15]: https://docs.python.org/3.12/library/copy.html
[doc-16]: https://docs.python.org/3.12/library/dataclasses.html
[doc-17]: https://docs.python.org/3.12/library/argparse.html
[doc-18]: https://docs.python.org/3.12/library/json.html
[doc-19]: https://docs.python.org/3.12/library/pathlib.html
[doc-20]: https://docs.python.org/3.12/library/io.html
[doc-21]: https://docs.python.org/3.12/library/venv.html
[doc-22]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 034](034-polymorphism-duck-typing-protocol-based-design.md) · [Part 4 directory](../README.md#part-4) · [Next · 036](036-dataclasses-properties-python-object-models.md)
