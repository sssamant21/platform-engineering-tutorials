# Chapter 032 — Instance Methods, Class Methods, Static Methods and Object Lifecycle

## Construct from text

```python
class Ticket:
    def __init__(self, seat):
        self.seat = seat

    @classmethod
    def parse(cls, text):
        return cls(int(text))

print(Ticket.parse("07").seat)
```

Expected output is `7`.

The class method calls the receiving class. Try an invalid seat.

A class method receives the class as its implicit first argument. ([1][doc-1])

## Choose the right kind of method

A new library card needs a name. Sometimes you receive the name directly and sometimes it arrives as a line of text. Keep the rule for valid names in one place.

```python
class Card:
    def __init__(self, name):
        if not self.valid(name):
            raise ValueError("Name required")
        self.name = name.strip()

    @staticmethod
    def valid(name):
        return isinstance(name, str) and bool(name.strip())

    @classmethod
    def from_line(cls, line):
        return cls(line)

    def greeting(self):
        return f"Welcome, {self.name}"

card = Card.from_line("  Ana  ")
print(Card.valid(" "))
print(card.greeting())
```

```text
False
Welcome, Ana
```

| Method | Python supplies | Use it when |
|---|---|---|
| greeting | The card instance as self | You need this object's name |
| from_line | The receiving class as cls | You want a named way to create an instance |
| valid | No implicit argument | The helper only needs its input |

Try Card.from_line(" "). Validation still runs because cls(line) calls the constructor. When a class owns an open file, use an explicit lifetime as shown in Chapter 039.

[Python reference](https://docs.python.org/3.12/library/functions.html) · [Course directory](../README.md) · [Next example](../04-object-oriented-programming/033-inheritance-method-overriding-super.md)

## Optional engineering extension

**Part 04 — Object-Oriented Programming | Python 3.10+ | 3–4 hours**

## Objectives

Distinguish bound instance methods, class methods, and static methods; use alternative constructors for validated SRE/DBRE configurations; understand `__new__`, `__init__`, object references, and garbage collection; design explicit resource lifecycle with context managers; ensure idempotent cleanup; implement a safe read-only adapter; test failure paths.

## 1. The three method types

| Method | First argument | Primary purpose | Example |
|---|---|---|---|
| Instance method | `self` | Work with one object's state | `probe.describe()` |
| Class method | `cls` | Alternate constructors and polymorphic factories | `Probe.from_mapping(data)` |
| Static method | None injected | Pure helper logically grouped with class | `Probe.is_valid_name(name)` |

```python
class Probe:
    def __init__(self, service):
        self.service = service

    def describe(self):  # instance method
        return self.service

    @classmethod
    def from_mapping(cls, mapping):  # alternative constructor
        return cls(mapping["service"])

    @staticmethod
    def is_valid_name(name):  # utility
        return isinstance(name, str) and bool(name.strip())
```

A function stored on the class acts as a descriptor. Reading `obj.describe` produces a bound method that supplies `obj` as `self`. A class method receives the class used for lookup. An inherited factory that calls `cls(...)` constructs the subclass if its constructor accepts those arguments. Hard-coding `Probe(...)` would always construct a Probe. A static method receives no automatic first argument and can still have side effects.

A static method receives no implicit first argument. ([1][doc-1]) Descriptors can customize attribute access. ([2][doc-2])

## 2. Factory methods and validation

Factories provide named construction paths such as `from_mapping`, `from_json`, and `for_staging`. Validate inputs before opening a resource; fail with safe error messages that never echo credentials. A class method calling `cls(...)` respects subclasses better than hard-coding the base class.

```python
class ProbeConfig:
    def __init__(self, service, environment):
        self.service = service
        self.environment = environment

    @classmethod
    def for_staging(cls, service):
        return cls(service=service, environment="staging")

assert ProbeConfig.for_staging("api").environment == "staging"
```

Factories are not dependency injection by themselves: pass a transport, clock, or data source explicitly when external interactions are introduced.

A dataclass can generate an initializer from annotated fields. ([3][doc-3])

## 3. Object lifecycle

```text
__new__ allocates object → __init__ validates and initializes
  → object used through methods
  → close() releases owned resources
  → references may be collected later
```

Do **not** depend on `__del__` for timely cleanup. Reference cycles, interpreter shutdown, and implementation-specific garbage collection make finalizers unreliable. For files, connections, sessions and locks, use explicit `close()` plus `with` (context manager) or `contextlib.closing`. An object may be reused only if its lifecycle contract permits it.

## 4. Context managers

```python
from io import StringIO

resource = StringIO("example")
with resource as handle:
    assert handle.read() == "example"
assert resource.closed
# __exit__ runs even if body raises
```

`__enter__` supplies the value bound by `as`, which can differ from the manager itself. After a successful entry, `__exit__` performs cleanup. Returning `False` (or `None`) does not suppress exceptions. Cleanup should be idempotent, including repeated `close()`. If resource acquisition fails before entering the context, the factory/acquisition method must clean up partial state.

The suppress context manager suppresses only the specified exception types. ([4][doc-4]) A with statement uses a context manager to enter and leave a block. ([5][doc-5])

## 5. SRE/DBRE architecture

```text
reviewed synthetic fixture
      |
      v
ProbeConfig.from_mapping()  [classmethod]
      |
      v
ProbeSession(config, source) [instance state]
      |
      +-- ProbeConfig.valid_service() [staticmethod]
      +-- sample()           [instance method]
      +-- __enter__/__exit__ [lifecycle]
      |
      v
sanitized JSON summary
```

The lab's source is an in-memory sequence; it never contacts PostgreSQL, Elasticsearch, Kafka, Kubernetes, or cloud APIs. Production adapters should be separately authorized, read-only, bounded by timeouts, and observable.

## 6. Production reliability patterns

- **Ownership:** the creator of a connection should have an explicit contract for who closes it.
- **Retries:** never retry non-idempotent actions automatically; this lab has no mutations.
- **Cancellation:** cleanup must run on ordinary exceptions; test the context-manager path.
- **Concurrency:** do not share a mutable session across threads without synchronization.
- **Leak prevention:** track active resources, ensure no hidden allocation in imports or constructors.
- **Secrets:** use references/identity, not passwords in object representations or exceptions.
- **Error taxonomy:** distinguish bad configuration, closed-session use, and source failures.
- **Observability:** emit sanitized lifecycle state and durations without raw payloads.

## 7. Common mistakes

| Mistake | Result | Better design |
|---|---|---|
| Missing `self` | `TypeError` | Define instance method correctly |
| Calling instance method on class | Missing argument | Use instance or explicit classmethod |
| Hard-coded base class in factory | Subclass not preserved | Return `cls(...)` |
| Static method needs mutable state | Hidden globals | Make it instance method |
| I/O inside `__init__` | Hard-to-test partial failures | Separate `open()` / context manager |
| Relying on `__del__` | Leaked resources | Explicit close + `with` |
| Returning `True` from `__exit__` | Exception suppressed | Return `False` |
| Reusing closed session | Stale state | Raise clear lifecycle error |
| Repeated close crashes | Fragile cleanup | Make close idempotent |

Python calls `__init__` after creating an instance of the class. ([6][doc-6])

## 8. Incident and change runbooks

**Resource leak:** inspect active session count, compare opens/closes, reproduce exception path, and add a regression test before release.

**Unexpected closed-session error:** verify the session's ownership boundary and whether it escaped a `with` block; create a new session rather than bypassing the state check.

**Factory mismatch:** inspect input schema and version; reject unknown fields, correct the reviewed configuration and retest.

**Production rollout:** validate in staging, use read-only identity, monitor errors and resource counts, pin the package version, and keep a rollback artifact.

A bare raise inside an exception handler re-raises the active exception. ([7][doc-7])

## 9. Hands-on lab

[Chapter 032 — SRE/DBRE Probe Factories and Lifecycle Lab](labs/032-sre-dbre-probe-factories-lifecycle-lab.md) includes offline Python scripts, sample data, 32 automated unit tests, exception-injection exercises, troubleshooting and acceptance.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Built-in Functions][doc-1]
2. Python 3.12 — [Descriptor Guide][doc-2]
3. Python 3.12 — [dataclasses — Data Classes][doc-3]
4. Python 3.12 — [contextlib — Utilities for with-statement contexts][doc-4]
5. Python 3.12 — [Compound statements][doc-5]
6. Python 3.12 — [Data model][doc-6]
7. Python 3.12 — [Errors and Exceptions][doc-7]

### Additional reading for the chapter and lab

8. Python 3.12 — [Built-in Exceptions][doc-8]
9. Python 3.12 — [unittest — Unit testing framework][doc-9]
10. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-10]
11. Python 3.12 — [json — JSON encoder and decoder][doc-11]
12. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-12]
13. Python 3.12 — [io — Core tools for working with streams][doc-13]
14. Python 3.12 — [venv — Creation of virtual environments][doc-14]
15. Python 3.12 — [py\_compile — Compile Python source files][doc-15]

[doc-1]: https://docs.python.org/3.12/library/functions.html
[doc-2]: https://docs.python.org/3.12/howto/descriptor.html
[doc-3]: https://docs.python.org/3.12/library/dataclasses.html
[doc-4]: https://docs.python.org/3.12/library/contextlib.html
[doc-5]: https://docs.python.org/3.12/reference/compound_stmts.html
[doc-6]: https://docs.python.org/3.12/reference/datamodel.html
[doc-7]: https://docs.python.org/3.12/tutorial/errors.html
[doc-8]: https://docs.python.org/3.12/library/exceptions.html
[doc-9]: https://docs.python.org/3.12/library/unittest.html
[doc-10]: https://docs.python.org/3.12/library/argparse.html
[doc-11]: https://docs.python.org/3.12/library/json.html
[doc-12]: https://docs.python.org/3.12/library/pathlib.html
[doc-13]: https://docs.python.org/3.12/library/io.html
[doc-14]: https://docs.python.org/3.12/library/venv.html
[doc-15]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 031](031-python-classes-objects-encapsulation.md) · [Part 4 directory](../README.md#part-4) · [Next · 033](033-inheritance-method-overriding-super.md)
