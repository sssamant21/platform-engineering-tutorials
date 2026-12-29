# Chapter 040 — Build a Lending Library with Python Objects

## Start with a due date

A loan connects a book to a date. This example records the first day and the length of the loan. Assume a positive number of calendar days.

```python
from dataclasses import dataclass
from datetime import date, timedelta

@dataclass(frozen=True)
class Loan:
    title: str
    start: date
    days: int

    @property
    def due(self):
        return self.start + timedelta(days=self.days)

loan = Loan("Atlas", date(2026, 12, 30), 3)
print(loan.due)
```

Expected output is `2027-01-02`.

The final project moves the duration rule into a policy and stores the resulting due date on the loan. Changing the policy for future loans leaves existing due dates intact.

A timedelta represents a duration that can be added to a date. ([1][doc-1]) The dataclass decorator identifies fields through variable annotations. ([2][doc-2])

## Project — Build a lending library

Use the [finished project](library-project/README.md) or copy [library_demo.py](library-project/library_demo.py) and [test_library_demo.py](library-project/test_library_demo.py) into one folder. Use Python 3.10 or newer. No third-party packages or database are required.

The library owns two copies. One leaves the building on a three-day loan. The other stays in the reading room temporarily. Predict how many books are available at each step.

```bash
python library_demo.py
python -m unittest -v test_library_demo
```

```text
Books in catalog 2
Atlas due 2027-01-02
Reading Poems
Available inside []
Available after ['P1 - Poems']
Available at closing ['A1 - Atlas', 'P1 - Poems']
```


### Follow one loan

1. Book validates a copy code and title. Separate copies of the same title have different codes.
2. Library keeps the catalog and the active loans in separate dictionaries. Borrowing changes the loans. The catalog still contains two books.
3. ShortLoan supplies three calendar days. LoanPolicy adds them to December 30, crossing into January. Replace ShortLoan with StandardLoan in main and expect January 13.
4. The reading-room context borrows Poems. Both books are now unavailable. On exit it returns only the loan it created.
5. The available generator visits each catalog item and skips active loans. CatalogLabel controls how the remaining books appear. Returning Atlas restores the whole list.


### Match the code to the concepts

| Question | Design choice | Where to look |
|---|---|---|
| Who can change the loan records? | Encapsulation through methods | Library.borrow and return_book |
| How can two rules share date arithmetic? | Inheritance and an abstract method | LoanPolicy.due_date and days |
| How can we change the rule for one library? | Composition | Library receives a policy |
| How can a label change independently? | Structural polymorphism | Formatter and CatalogLabel |
| How does a loop visit every book? | Standard object protocols | Library.`__iter__` and `__len__` |
| What releases a temporary loan? | A context manager with finally | Library.reading_room |


### Check your work

All 16 supplied tests should pass. Read test_room_exception first. Next, inspect test_new_loan_survives_cleanup. Two loans with the same book and due date can be equal yet belong to different sessions. The cleanup uses identity (is) so that it never returns a replacement loan.

As a challenge, add a WeekendLoan policy that always grants two days. Test a start date of February 28, 2024. Expect March 1, 2024. Then add a formatter that shows only titles without modifying Library.

This is a single-user, in-memory exercise. Restarting the program resets its state. It assumes trusted date and policy objects and excludes simultaneous borrowers, persistent storage and user authentication.

The closing context manager calls close on exit. ([3][doc-3]) A class with unresolved abstract methods cannot be instantiated under ABCMeta. ([4][doc-4])

The date.fromisoformat method parses supported ISO calendar dates. ([1][doc-1])

[Python reference](https://docs.python.org/3.12/library/contextlib.html#contextlib.ExitStack) · [Course directory](../README.md) · [Next example](../05-files-exceptions-logging-configuration/041-files-paths-filesystem-operations.md)

## Optional engineering extension — Offline telemetry analyzer

**Part 04 final capstone | Python 3.10+ | Estimated 5–7 hours | Offline and read-only**

## Mission

Build a production-style, deterministic **multi-datastore reliability preflight**. A single CLI reads synthetic JSON Lines telemetry, validates each observation, classifies PostgreSQL replication lag, Elasticsearch search latency, and Kafka consumer lag, and emits a structured report. It must be extensible without rewriting orchestration, fail closed on malformed input, preserve exception context, and release resources reliably.

**Safety boundary:** This is an educational, synthetic **read-only** simulation. No database connections, network requests, Kubernetes changes, index deletion, remediation, credentials, or cloud spending.

## Learning outcomes

1. Encapsulate immutable telemetry and policy with validated frozen dataclasses.
2. Use an ABC for the controlled adapter hierarchy and a Protocol for structural report sinks.
3. Apply inheritance, `super()`, method overriding and dependency injection.
4. Use generators to stream JSONL without loading all input records into memory.
5. Use context managers and `ExitStack` for exception-safe resource ownership.
6. Expose Python object protocols for a bounded incident preview with defensive copies.
7. Exercise classification, schema drift, failures, cleanup, input ordering, and publication boundaries with automated tests.
8. Conduct a scored production-readiness assessment and incident-response game day.

## Architecture

```text
synthetic JSONL file
         |
  File context manager
         |
  JSONL generator -> schema validation -> immutable Observation
         |                                  |
         |                       Adapter ABC / subclasses
         |                       PostgreSQL / ES / Kafka
         |                                  |
         +-----------> HealthEngine <-------+
                         |
                Thresholds
                         |
                  bounded Preview
                         |
                report dictionary
                         |
                  Sink Protocol
                         |
              MemorySink / JSON CLI
```

The source reader is lazy; the aggregation stores only counters and a bounded preview. The CLI emits output **only after the entire stream has been validated**. The memory sink keeps a separate copy of each report. Reusing one sink grows its report history. A per-run preview limit does not bound that history. The preview preserves the first nonhealthy observations in input order. Its item limit applies to the number of records. The parser also bounds the length of each input line.

PostgreSQL reports backend state and waits through pg_stat_activity. ([5][doc-5]) The sort_keys option sorts dictionary keys in JSON output. ([6][doc-6])

## 1. Design contracts

### Immutable domain models

`Observation` is a frozen, slotted dataclass with a normalized finite nonnegative value, an explicit unit, and a validated service identifier. Type hints alone do not validate untrusted input. Threshold policies are immutable and enforce `0 < warning < critical`.

### Controlled inheritance and `super()`

`BaseAdapter` is an ABC that owns shared validation and classification mechanics. Concrete adapters override `kind`, `unit`, and `thresholds`; each calls `super().__init__()` to preserve the common initialization invariant. The engine uses the base interface, not concrete class branches.

### Protocol-based sink

A `ReportSink` protocol defines `publish(report)`. The engine accepts a sink via constructor injection. Protocols support structural typing; a runtime `isinstance` check is not a substitute for behavioral contract tests. The lab uses a trusted in-memory sink and tests that invalid batches never publish.


### Object protocols

A bounded `IncidentPreview` with defensive copies supports `len()`, iteration, indexing and a sanitized `repr`. Avoid overloading operators without meaningful domain semantics.

The two streaming labs use different preview formats. Chapter 038 calls the field `severity` and accepts 0–20 items. This capstone calls it `status` and accepts 0–10. Both default to five. A limit of zero still counts the whole stream. These limits and alert thresholds are exercise choices.


### Generator semantics

The JSONL parser yields one validated observation at a time. Pass the same adapter registry to the parser and engine if you add a kind. The CLI caps each read before parsing. It rejects oversized lines, unknown fields, non-finite numbers, wrong units, and malformed JSON. Exceptions surface while consuming the generator. The CLI owns the file with `with`, so errors still close it.


### Context manager lifecycle

`RunScope` is a class-based context manager. It records open/close and never suppresses exceptions. `ExitStack` owns it and any future resources. The audit scope records success on normal completion and failure for subclasses of `Exception`. Its `finally` block records the end even for `KeyboardInterrupt`, which bypasses the failure handler. On invalid input the engine never calls the sink. The inner resource closes first, then the audit manager records failure and ends. A sink that raises after writing could leave external effects. ExitStack cannot undo a partial external write.

Type annotations alone do not enforce argument types at runtime. ([7][doc-7]) A with statement uses a context manager to enter and leave a block. ([8][doc-8])

A compatible object can satisfy a protocol without explicit inheritance. ([9][doc-9]) isinstance tests whether an object belongs to a specified type or one of its subclasses. ([10][doc-10])

## 2. SRE/DBRE scenarios

| System | Synthetic metric | Unit | Warning | Critical |
|---|---|---|---:|---:|
| PostgreSQL | Replica lag | seconds | 30 | 120 |
| Elasticsearch | Search latency | milliseconds | 200 | 500 |
| Kafka | Consumer lag | messages | 1,000 | 10,000 |

These are **illustrative lab thresholds**, not recommended production alert values. Production policies require approved SLOs, sampling cadence, freshness, baselines, owner review and alert-routing configuration.

Kafka exposes consumer lag metrics for monitoring. ([11][doc-11]) Additional replicas may increase search throughput depending on available resources. ([12][doc-12])

## 3. Failure modes and defenses

| Failure | Expected response |
|---|---|
| Malformed JSON or schema drift | Raise sanitized validation error; publish nothing |
| Wrong metric unit | Reject rather than silently convert |
| NaN, infinity, bool, negative value | Reject |
| Unknown adapter | Reject against static allowlist |
| Injected adapter failure | Propagate error; audit failure and cleanup |
| Large input | Stream records; cap line length and preview |
| Partial sink publication | Publish only after full validation |
| Duplicate identity | Allowed as time-series samples; counted individually |
| Sink failure | Propagate; do not report successful publication |
| Resource scope reused | Reject invalid lifecycle |

A bare raise inside an exception handler re-raises the active exception. ([13][doc-13])

## 4. Operational runbooks

**Runbook A — Misclassification:** Verify metric kind, unit, thresholds, boundary inclusivity, and sample freshness. Reproduce with a synthetic fixture and add regression tests before changing production policy.

**Runbook B — Schema drift:** Preserve a sanitized failing line number, compare producer and consumer schema, stop report publication, deploy compatible parser and replay the fixture.

**Runbook C — Resource leak:** Inspect context manager enter/exit, exceptions and `ExitStack` registration. Inject a failure and assert the active counter returns to baseline.

**Runbook D — Report publication incident:** Treat the output as incomplete if any record fails. Do not emit a successful report until parsing and aggregation finish. Real sinks should use atomic publication and idempotency keys.

**Runbook E — Capacity pressure:** Inspect line-size caps, preview limit, eager `list()` calls and large retained collections. Benchmark against synthetic 100k-line input.

**Runbook F — Production adapter onboarding:** Review least-privilege identity, timeouts, retry budgets, secrets hygiene, metric units, provenance, observability, feature flags and rollback before enabling any real integration.

ExitStack invokes registered exit callbacks in reverse order. ([3][doc-3])

## 5. Incident simulations

1. PostgreSQL lag crosses the critical boundary.
2. Elasticsearch latency spikes while Kafka stays healthy.
3. An invalid unit arrives midway through a stream.
4. A reader returns an invalid value.
5. A custom adapter raises during evaluation.
6. A sink rejects publication.
7. The context manager closes after an exception.
8. A high-volume stream exceeds the bounded preview count.

Capture expected versus observed results, sanitized evidence, root cause, containment, and corrective actions for each.

## 6. Validation and release gates

```bash
python -m unittest -v test_capstone.py
python -m py_compile capstone.py cli.py
python cli.py --input sample.jsonl
```

No external dependencies are required. CI should additionally run a supported Python version matrix, static typing and security scanning when available. Unit tests prove local behavior, not real infrastructure readiness.

## 7. Acceptance assessment (100 points)

| Category | Points | Evidence |
|---|---:|---|
| Domain model validation and immutability | 15 | Boundary tests and frozen model |
| ABC inheritance and `super()` invariants | 10 | Adapter tests |
| Protocol injection and sink contract | 10 | Fake sink and no-partial-publish tests |
| Lazy streaming and bounded memory | 15 | Generator and 100k-line test |
| Context management and cleanup | 15 | Injected exception and active counter |
| Deterministic report and CLI | 10 | Golden-schema test |
| Incident simulation and troubleshooting | 10 | At least four game days |
| Security, audit and rollback runbooks | 10 | Review checklist |
| Reproducible documentation | 5 | Commands and evidence |

**Passing criteria:** At least 85/100, all mandatory safety checks, all published unit tests passing in the learner's environment, and no uncontrolled live infrastructure access.

## 8. Lab

[Chapter 040 — Offline telemetry analyzer lab](labs/040-object-oriented-sre-dbre-production-capstone-lab.md) provides complete Python source, synthetic fixtures, **46 unit tests**, failure injection, acceptance exercises and runbooks.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [datetime — Basic date and time types][doc-1]
2. Python 3.12 — [dataclasses — Data Classes][doc-2]
3. Python 3.12 — [contextlib — Utilities for with-statement contexts][doc-3]
4. Python 3.12 — [abc — Abstract Base Classes][doc-4]
5. PostgreSQL current — [The Cumulative Statistics System][doc-5]
6. Python 3.12 — [json — JSON encoder and decoder][doc-6]
7. Python 3.12 — [typing — Support for type hints][doc-7]
8. Python 3.12 — [Compound statements][doc-8]
9. Python typing — [Protocols][doc-9]
10. Python 3.12 — [Built-in Functions][doc-10]
11. Apache Kafka 4.1 — [Monitoring][doc-11]
12. Elastic — [Tune Elasticsearch for search speed][doc-12]
13. Python 3.12 — [Errors and Exceptions][doc-13]

### Additional reading for the chapter and lab

14. Python 3.12 — [unittest — Unit testing framework][doc-14]
15. Python 3.12 — [Expressions][doc-15]
16. Python 3.12 — [Data model][doc-16]
17. Python 3.12 — [copy — Shallow and deep copy operations][doc-17]
18. Python 3.12 — [itertools — Functions creating iterators for efficient looping][doc-18]
19. Python 3.12 — [io — Core tools for working with streams][doc-19]
20. Python 3.12 — [Built-in Exceptions][doc-20]
21. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-21]
22. JSON Lines — [JSON Lines][doc-22]
23. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-23]
24. Python 3.12 — [venv — Creation of virtual environments][doc-24]
25. Python 3.12 — [py\_compile — Compile Python source files][doc-25]
26. Python 3.12 — [contextlib — Utilities for with-statement contexts · contextlib.ExitStack][doc-26]

[doc-1]: https://docs.python.org/3.12/library/datetime.html
[doc-2]: https://docs.python.org/3.12/library/dataclasses.html
[doc-3]: https://docs.python.org/3.12/library/contextlib.html
[doc-4]: https://docs.python.org/3.12/library/abc.html
[doc-5]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-6]: https://docs.python.org/3.12/library/json.html
[doc-7]: https://docs.python.org/3.12/library/typing.html
[doc-8]: https://docs.python.org/3.12/reference/compound_stmts.html
[doc-9]: https://typing.python.org/en/latest/spec/protocol.html
[doc-10]: https://docs.python.org/3.12/library/functions.html
[doc-11]: https://kafka.apache.org/41/operations/monitoring/
[doc-12]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-13]: https://docs.python.org/3.12/tutorial/errors.html
[doc-14]: https://docs.python.org/3.12/library/unittest.html
[doc-15]: https://docs.python.org/3.12/reference/expressions.html
[doc-16]: https://docs.python.org/3.12/reference/datamodel.html
[doc-17]: https://docs.python.org/3.12/library/copy.html
[doc-18]: https://docs.python.org/3.12/library/itertools.html
[doc-19]: https://docs.python.org/3.12/library/io.html
[doc-20]: https://docs.python.org/3.12/library/exceptions.html
[doc-21]: https://docs.python.org/3.12/library/argparse.html
[doc-22]: https://jsonlines.org/
[doc-23]: https://docs.python.org/3.12/library/pathlib.html
[doc-24]: https://docs.python.org/3.12/library/venv.html
[doc-25]: https://docs.python.org/3.12/library/py_compile.html
[doc-26]: https://docs.python.org/3.12/library/contextlib.html#contextlib.ExitStack

---

[Previous · 039](039-context-managers-resource-management-exception-safe-operations.md) · [Part 4 directory](../README.md#part-4) · [Next · 041](../05-files-exceptions-logging-configuration/041-files-paths-filesystem-operations.md)
