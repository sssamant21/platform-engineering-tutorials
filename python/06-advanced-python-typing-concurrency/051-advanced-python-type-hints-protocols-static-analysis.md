# Chapter 051 — Advanced Python Type Hints, Protocols and Static Analysis

## Annotate a function

```python
def initials(names: list[str]) -> list[str]:
    return [name[0] for name in names if name]

print(initials(["Ada", "", "Bo"]))
```

Expected output is `['A', 'B']`.

Annotations help tools check calls. Try passing a nonempty integer list and observe when it fails.

Type annotations alone do not enforce argument types at runtime. ([1][doc-1])

## Describe a reader by what it can do

A reading club receives titles from different places. A protocol tells a type checker which method every source must provide.

```python
from typing import Protocol

class Source(Protocol):
    def titles(self) -> list[str]: ...

class Shelf:
    def titles(self) -> list[str]:
        return ["Atlas", "Poems"]

def count(source: Source) -> int:
    return len(source.titles())

print(count(Shelf()))
```

Expected output

```text
2
```

Shelf meets the protocol without inheriting from it. Rename its method to `books` and run a type checker. At runtime Python only discovers the missing method when `count` calls it.

[Python reference · typing](https://docs.python.org/3.12/library/typing.html) · [Reading club project](reading-lists/README.md)

[Course directory](../README.md) · [Next example](../06-advanced-python-typing-concurrency/052-python-iterators-generators-streaming-data-pipelines.md)

## Optional engineering extension

For the examples below, copy `typed_ops.py` from the linked lab into the directory where you run the scripts.

**Part 06 — Advanced Python, Typing and Concurrency | Python 3.10+ | 5–7 hours**

## Learning objectives

Use function and variable annotations, `Literal`, `TypedDict`, generics, `TypeVar`, structural `Protocol`, frozen dataclasses, runtime schema validation and static analyzers to build maintainable SRE/DBRE tools.

## 1. Static types are contracts, not runtime enforcement

```python
def lag_seconds(service: str, value: float) -> float:
    return value

lag_seconds("replica", "not a number")  # Python permits this at runtime!
```

Python annotations are normally not enforced by the interpreter. Static analyzers such as mypy and pyright can flag invalid calls, but untrusted JSON, environment variables and network responses **still require runtime validation**.

## 2. Fundamental annotation vocabulary

| Feature | Purpose | Example |
|---|---|---|
| `str`, `int`, `float`, `bool` | Primitive contracts | `timeout: float` |
| `list[T]`, `dict[K,V]` | Typed collections | `list[str]` |
| `T \| None` | Value may be None | `str \| None` |
| `Literal` | Restricted string values | `Literal["dev","prod"]` |
| `TypedDict` | JSON-like record shape | `class Event(TypedDict)` |
| `Protocol` | Structural interface | `read_events()` |
| `TypeVar`, `Generic` | Reusable generic containers | `Batch[T]` |
| `@dataclass(frozen=True)` | Immutable records | `Event` |

Avoid `Any` when the value's shape can be represented accurately. Prefer `object` for unknown inputs and validate before narrowing. Use `Mapping` for read-only inputs and `Iterable` when iteration is sufficient.

Allowing `None` does not make an argument optional at the call site. With `def find(name: str | None): ...` the caller must still pass a value. Use `name: str | None = None` to allow omission. The union syntax used here requires Python 3.10 or later in ordinary evaluated annotations.

A protocol can describe a structural interface. ([1][doc-1]) Strings are immutable sequences of Unicode code points. ([2][doc-2])

## 3. TypedDict for external payloads

```python
from typing import Literal, TypedDict
Engine = Literal["postgresql", "elasticsearch", "kafka"]
class RawEvent(TypedDict):
    service: str
    engine: Engine
    value: float
```

A `TypedDict` provides static shape information; it does **not** validate a JSON object at runtime. Use explicit key checks, numeric validation and allowlisted engine names at the I/O boundary.

TypedDict describes expected dictionary keys and their value types. ([3][doc-3])

## 4. Protocols and dependency inversion

```python
from typing import Iterable, Protocol
from typed_ops import Event  # Save the lab module beside this script.
class EventSource(Protocol):
    def read_events(self) -> Iterable["Event"]: ...
```

A concrete object with a compatible `read_events` method satisfies the interface without inheritance. This is useful for replacing a production telemetry adapter with an offline fixture. `@runtime_checkable` can check that a method exists but does not deeply verify its annotations or semantics.

In the lab, `cast(Engine, engine)` tells a checker what the preceding membership test has established. It returns the original object without converting or validating it. Similarly, `@runtime_checkable` checks for protocol members without verifying their signatures. Keep the runtime checks for data supplied by a caller.

A runtime-checkable protocol checks attribute presence without enforcing method signatures. ([1][doc-1]) A compatible object can satisfy a protocol without explicit inheritance. ([4][doc-4])

## 5. Generics and immutable operational data

```python
from dataclasses import dataclass
from typing import Generic, TypeVar
T = TypeVar("T")
@dataclass(frozen=True)
class Batch(Generic[T]):
    items: tuple[T, ...]
    def count(self) -> int:
        return len(self.items)
```

`Batch[Event]` preserves item-type information for static analysis. The frozen dataclass prevents attribute reassignment, but it does not recursively freeze arbitrary nested mutable objects.

A function that accepts `list[object]` could append an integer, so a checker cannot safely accept a `list[str]` there. A reader that needs only indexing and length can accept `Sequence[object]`. Chapters 058 and 060 use this read-only interface for their input batches.

The dataclass decorator identifies fields through variable annotations. ([5][doc-5]) A type variable can express a relationship between parameter and result types. ([1][doc-1])

## 6. Static analysis workflows

Run these commands from the lab directory with a virtual environment activated. The lab also shows equivalent commands using the environment’s full interpreter path.

```bash
python -m pip install mypy pyright
python -m mypy --strict typed_ops.py
python -m pyright typed_ops.py
```

Use a pinned virtual environment and CI dependency lockfile for repeatable production builds. An example `mypy.ini`:

```ini
[mypy]
python_version = 3.10
strict = True
warn_unused_ignores = True
```

A minimal `pyrightconfig.json`:

```json
{"pythonVersion":"3.10","typeCheckingMode":"strict","include":["typed_ops.py"]}
```

These tools have different inference rules and may require different refinements. **Do not treat a green unit test run as proof that both static analyzers pass.** Avoid suppressing type errors with `# type: ignore` without documented justification.

Calling a virtual environment’s interpreter by path works without activation. ([6][doc-6]) Pyright supports a configurable type checking mode. ([7][doc-7])

pip install can read a requirements file. ([8][doc-8])

## 7. Architecture for SRE/DBRE

```text
untrusted JSON
   -> size / syntax / schema validation
   -> typed immutable Event
   -> Protocol-based EventSource
   -> generic Batch[Event]
   -> deterministic severity report
   -> CI: unittest + mypy + pyright
```

Synthetic metric thresholds:

| System | Warning | Critical | Unit |
|---|---:|---:|---|
| PostgreSQL replica lag | 30 | 120 | seconds |
| Elasticsearch search latency | 200 | 500 | milliseconds |
| Kafka consumer lag | 1,000 | 10,000 | messages |

These thresholds are illustrative only.

Kafka exposes consumer lag metrics for monitoring. ([9][doc-9]) PostgreSQL reports backend state and waits through pg_stat_activity. ([10][doc-10])

Additional replicas may increase search throughput depending on available resources. ([11][doc-11])

## 8. Common mistakes and troubleshooting

- **Runtime TypeError despite annotations:** add runtime validation at ingress.
- **`TypedDict` rejects a value in mypy:** ensure all required keys exist and use appropriate narrowing.
- **`Protocol` implementation fails:** compare signatures, return types and variance.
- **Generic container becomes `Any`:** explicitly annotate public boundaries.
- **`bool` accepted as `int`:** use `type(value) is int` when booleans are forbidden.
- **`float('nan')` passes a numeric check:** require `math.isfinite`.
- **mypy/pyright disagree:** inspect configuration and inferred types; test both in CI.
- **Suppression masks a regression:** remove unnecessary `type: ignore` and document unavoidable exceptions.

## 9. Production runbooks

**Type regression during deployment:** stop rollout, identify changed public API, run strict analysis and contract tests, roll back incompatible adapter.

**Malformed telemetry payload:** quarantine input, log only sanitized error categories, correct producer schema and replay safe fixtures.

**Static analyzer upgrade:** pin tool version, inspect new diagnostics, stage remediation and compare CI results before rollout.

**Protocol adapter outage:** switch to a tested read-only adapter, verify equivalent output, restore the production adapter after remediation.

## 10. Hands-on lab and acceptance

[Chapter 051 — Typed SRE/DBRE Telemetry Analyzer Lab](labs/051-typed-sre-dbre-telemetry-analyzer-lab.md) contains a complete offline project, 40 unit tests, negative cases, static-analysis configuration, incident simulations, troubleshooting and a 100-point rubric.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [typing — Support for type hints][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. Python typing — [Typed dictionaries][doc-3]
4. Python typing — [Protocols][doc-4]
5. Python 3.12 — [dataclasses — Data Classes][doc-5]
6. Python 3.12 — [venv — Creation of virtual environments][doc-6]
7. microsoft/pyright — [Configuration options][doc-7]
8. pip — [pip install - pip documentation v26.3.1][doc-8]
9. Apache Kafka 4.1 — [Monitoring][doc-9]
10. PostgreSQL current — [The Cumulative Statistics System][doc-10]
11. Elastic — [Tune Elasticsearch for search speed][doc-11]

### Additional reading for the chapter and lab

12. Python 3.12 — [json — JSON encoder and decoder][doc-12]
13. mypy — [The mypy configuration file][doc-13]
14. Python 3.12 — [unittest — Unit testing framework][doc-14]
15. Python 3.12 — [Built-in Exceptions][doc-15]

[doc-1]: https://docs.python.org/3.12/library/typing.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://typing.python.org/en/latest/spec/typeddict.html
[doc-4]: https://typing.python.org/en/latest/spec/protocol.html
[doc-5]: https://docs.python.org/3.12/library/dataclasses.html
[doc-6]: https://docs.python.org/3.12/library/venv.html
[doc-7]: https://github.com/microsoft/pyright/blob/main/docs/configuration.md
[doc-8]: https://pip.pypa.io/en/stable/cli/pip_install/
[doc-9]: https://kafka.apache.org/41/operations/monitoring/
[doc-10]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-11]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-12]: https://docs.python.org/3.12/library/json.html
[doc-13]: https://mypy.readthedocs.io/en/stable/config_file.html
[doc-14]: https://docs.python.org/3.12/library/unittest.html
[doc-15]: https://docs.python.org/3.12/library/exceptions.html

---

[Previous · 050](../05-files-exceptions-logging-configuration/050-files-exceptions-logging-configuration-production-capstone.md) · [Part 6 directory](../README.md#part-6) · [Next · 052](052-python-iterators-generators-streaming-data-pipelines.md)
