# Chapter 013 — Tuples, NamedTuples, Dataclasses and Structured Records

## Describe a book

A class groups related values. The line starting with @ asks Python to generate the usual setup code for this record. The indented lines list its fields.

```python
from dataclasses import dataclass

@dataclass
class Book:
    title: str
    pages: int

print(Book("Atlas", 80).pages)
```

Expected output is `80`.

A field name explains what the number means. Add an author.

A dataclass can generate an initializer from annotated fields. ([1][doc-1])

## Describe a loan with named fields

The pair ("Atlas", 7) leaves a question open. Does 7 mean pages, days, or copies? A field name records the meaning. A class defines a type. Calling it makes one instance. The dataclass decorator supplies a constructor and other standard methods.

```python
# Reading club
from dataclasses import dataclass

@dataclass(frozen=True)
class Loan:
    title: str
    days_left: int

loan = Loan("Atlas", 7)
tomorrow = Loan(loan.title, loan.days_left - 1)
print(loan.title, loan.days_left)
print(tomorrow.title, tomorrow.days_left)
```

```text
Atlas 7
Atlas 6
```

Creating a second record leaves the first intact. A frozen record rejects ordinary field assignment. Type annotations describe the intended values. Python does not automatically check them. Try constructing a loan with "seven" and predict which line fails when you subtract 1.

The dataclass decorator identifies fields through variable annotations. ([1][doc-1])

[Python reference](https://docs.python.org/3.12/library/dataclasses.html) · [Course directory](../README.md) · [Next example](../02-data-types-algorithms/014-stacks-queues-deques-operational-workflows.md)

## Optional engineering extension

**Part 02 — Data Types and Algorithms | Python 3.10+ | 75–100 minutes**

## Learning objectives
Compare positional tuples, `typing.NamedTuple`, `dataclasses.dataclass` and dictionaries; model immutable SRE inventory records; understand equality, hashing, type annotations, default factories, validation, serialization and safe configuration handling.

## 1. Tuples and unpacking
```python
endpoint = ("api.internal", 443)
host, port = endpoint
print(host, port)
```
Tuples preserve order and cannot be resized or have elements reassigned. They may still contain mutable objects. A tuple is hashable only when all its elements are hashable.

A tuple can serve as a dictionary key if all its elements are hashable. ([2][doc-2])

## 2. NamedTuple
```python
from typing import NamedTuple

class Endpoint(NamedTuple):
    host: str
    port: int

endpoint = Endpoint("api.internal", 443)
print(endpoint.host, endpoint[1])
```
Named tuples are immutable tuple subclasses with named fields. Type annotations are documentation and static-checking inputs, not runtime validation.

Type annotations alone do not enforce argument types at runtime. ([3][doc-3])

## 3. Dataclasses
```python
from dataclasses import dataclass

@dataclass
class Node:
    name: str
    cpu: int
    region: str = "us-east-1"

node = Node("node-a", 4)
print(node.name, node)
```
By default, a dataclass generates an initializer, representation and equality comparison. Generated equality requires identical classes and compares participating fields in definition order. A named tuple follows tuple equality, so a plain tuple with the same values can compare equal. Ordinary dataclasses are mutable and generally unhashable by default.

## 4. Frozen dataclasses and validation
```python
from dataclasses import dataclass

@dataclass(frozen=True)
class Service:
    name: str
    replicas: int

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("service name cannot be empty")
        if isinstance(self.replicas, bool) or not isinstance(self.replicas, int) or self.replicas < 0:
            raise ValueError("replicas must be a nonnegative integer")
```
`frozen=True` prevents normal field reassignment but does **not** recursively freeze nested lists or dictionaries. For immutable collections, prefer tuples and frozensets or create defensive copies.

## 5. Mutable defaults
```python
from dataclasses import dataclass, field

@dataclass
class NodeLabels:
    name: str
    labels: dict[str, str] = field(default_factory=dict)
```
Use `default_factory` for mutable per-instance state. Sharing one mutable default across instances creates hard-to-debug cross-resource contamination.

A default factory can create a separate mutable value for each instance. ([1][doc-1])

## 6. Serialization
```python
from dataclasses import asdict, dataclass
import json

@dataclass
class Metric:
    service: str
    latency_ms: int

print(json.dumps(asdict(Metric("api", 120))))
```
`asdict` recursively copies nested dataclass structures; use carefully on large inventories. JSON decoding returns ordinary dict/list structures, not validated dataclass instances. Explicitly construct and validate objects after decoding.

The dumps function serializes a Python object to JSON text. ([4][doc-4])

## 7. Comparison and data modeling
| Structure | Fields | Mutable? | Best use |
|---|---|---|---|
| tuple | Positional | No (shallow) | Small fixed keys |
| NamedTuple | Named + positional | No (shallow) | Lightweight immutable records |
| dataclass | Named | Yes by default | Rich domain objects |
| frozen dataclass | Named | No normal reassignment | Records with fixed field bindings |
| dict | Dynamic keys | Yes | Raw JSON and flexible payloads |

For SRE/DBRE automation, prefer explicit schemas for infrastructure inventory. Composite identifiers such as `(environment, name)` prevent collisions across environments.

## 8. Pattern matching and unpacking
Python 3.10+ supports structural pattern matching. Use it when branches are genuinely clearer than `if/elif`, but do not assume it performs schema validation.

Pattern matching selects the first matching case whose guard, if present, succeeds. ([5][doc-5])

## 9. Operational pitfalls
- Do not assume type hints enforce runtime types.
- Reject `True` as an integer when validating replica counts.
- Avoid secrets in dataclass `repr` output; use `field(repr=False)` for sensitive fields, but this is not a security boundary.
- Keep identifiers normalized only according to an agreed resource naming policy.
- Sort report output to make CI and incident evidence deterministic.
- Do not auto-remediate inventory discrepancies without owner approval.

## 10. Troubleshooting
| Symptom | Cause | Resolution |
|---|---|---|
| `FrozenInstanceError` | Assigning frozen field | Create replacement via `dataclasses.replace` |
| `TypeError: unhashable type` | Mutable dataclass or nested field | For a value record use frozen=True with hashable comparison fields, or use an immutable identity tuple as the key |
| Shared labels unexpectedly | Mutable default aliasing | Use `default_factory` |
| Invalid type accepted | Hints only | Validate in `__post_init__` |
| JSON output fails | Custom object not serializable | Use `asdict` or explicit mapping |
| Duplicate host overwritten | Dict keyed by name | Validate composite identity |

TypeError can indicate an operation on an inappropriate type. ([6][doc-6])

## 11. Hands-on lab
Complete [Chapter 013 — Typed SRE Infrastructure Inventory Lab](labs/013-typed-infrastructure-inventory-lab.md). Build validated frozen dataclasses from local JSON, index by composite identity, filter and summarize records, and run unit tests.

## 12. Exercises
1. Add a region field and validate it.
2. Demonstrate frozen dataclass behavior.
3. Explain shallow versus deep immutability.
4. Compare `NamedTuple` and `dataclass` ergonomics.
5. Find the existing Boolean replica test. Extend it to check both True and False, then confirm that the integer 0 remains valid.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [dataclasses — Data Classes][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. Python 3.12 — [typing — Support for type hints][doc-3]
4. Python 3.12 — [json — JSON encoder and decoder][doc-4]
5. Python 3.12 — [Compound statements][doc-5]
6. Python 3.12 — [Built-in Exceptions][doc-6]

### Additional reading for the chapter and lab

7. Python 3.12 — [Data model][doc-7]
8. Python 3.12 — [unittest — Unit testing framework][doc-8]
9. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-9]
10. Python 3.12 — [py\_compile — Compile Python source files][doc-10]
11. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-11]

[doc-1]: https://docs.python.org/3.12/library/dataclasses.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://docs.python.org/3.12/library/typing.html
[doc-4]: https://docs.python.org/3.12/library/json.html
[doc-5]: https://docs.python.org/3.12/reference/compound_stmts.html
[doc-6]: https://docs.python.org/3.12/library/exceptions.html
[doc-7]: https://docs.python.org/3.12/reference/datamodel.html
[doc-8]: https://docs.python.org/3.12/library/unittest.html
[doc-9]: https://docs.python.org/3.12/library/argparse.html
[doc-10]: https://docs.python.org/3.12/library/py_compile.html
[doc-11]: https://docs.python.org/3.12/library/pathlib.html

---

[Previous · 012](012-advanced-dictionaries-sets-data-modeling.md) · [Part 2 directory](../README.md#part-2) · [Next · 014](014-stacks-queues-deques-operational-workflows.md)
