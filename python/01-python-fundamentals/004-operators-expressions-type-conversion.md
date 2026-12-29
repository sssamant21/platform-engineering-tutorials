# Chapter 004 — Operators, Expressions and Type Conversion

## Pack boxes

```python
items = int("23")
print(items // 5, items % 5)
```

Expected output is `4 3`.

The quotient counts full boxes and the remainder counts loose items. Try exactly 20 items.

Integer floor division rounds down and the remainder operator returns the corresponding remainder. ([1][doc-1]) The default line ending for print is a newline. ([2][doc-2])

## Plan the next session

How many complete 10-page sessions fit into the pages left? Keep this and later examples in separate files, or replace the contents of `reading.py` each time.

```python
length = 53
read = 20
remaining = length - read
print(remaining // 10, remaining % 10)
print(remaining / 10)
```

The first line is `3 3` because 33 pages make three full sessions with three pages left. The second line is `3.3`. Use `/` for ordinary division and `//` to round the quotient down. For example, `-3 // 2` gives `-2`. A session size of zero would cause `ZeroDivisionError`.

Try `read = 53`. Both parts of the first line should be zero. What if someone enters 54? The next lesson handles this mistake.

[Course directory](../README.md) · [Python reference](https://docs.python.org/3.12/tutorial/floatingpoint.html) · [Next chapter](005-conditional-statements-decision-making.md)

## Optional extension

**Part 01 — Python Fundamentals | Python 3.10+ | Level: Beginner**

## Learning objectives
Apply arithmetic, comparison, logical, membership, identity, bitwise and assignment operators; understand precedence and short-circuit evaluation; convert strings to numbers safely; avoid floating-point pitfalls; and implement a capacity calculation.

## 1. Expressions and operators
An expression evaluates to a value. Statements perform actions such as assignment and control flow.

```python
replicas = 3
desired = replicas + 2
print(desired)  # 5
```

### Arithmetic
| Operator | Example | Result |
|---|---|---|
| `+` | `7 + 3` | 10 |
| `-` | `7 - 3` | 4 |
| `*` | `7 * 3` | 21 |
| `/` | `7 / 2` | 3.5 |
| `//` | `7 // 2` | 3 |
| `%` | `7 % 2` | 1 |
| `**` | `2 ** 3` | 8 |

Floor division rounds toward negative infinity: `-7 // 2 == -4`. Modulo is useful for partitioning, but not a substitute for a cryptographic hash.

### Comparison and logical operators
```python
cpu = 85
memory = 72
print(cpu >= 80 and memory >= 70)  # True
print(cpu > 90 or memory > 90)     # False
print(not (cpu < 80))              # True
```

Comparisons can chain: `0 <= cpu <= 100`. `and` and `or` short-circuit and return an operand, not necessarily a Boolean:
```python
name = "" or "unknown"
print(name)  # unknown
```

### Membership and identity
```python
allowed = {"staging", "prod"}
print("prod" in allowed)
a = [1, 2]
b = [1, 2]
print(a == b)  # True: equal values
print(a is b)  # False: distinct list objects
```
Use `is None` for sentinel checks, not `is` to compare strings or numbers.

### Assignment and bitwise operators
```python
retries = 0
retries += 1
flags = 0b1010
print(flags & 0b0010)  # 2
print(flags | 0b0001)  # 11
```
Bitwise operators (`&`, `|`, `^`, `~`, `<<`, `>>`) act on integer bits. Do not confuse them with logical `and`/`or`.

Boolean conjunction and disjunction can short-circuit evaluation. ([3][doc-3]) Assignment can bind a name to a value. ([4][doc-4])

## 2. Precedence and evaluation
```python
print(2 + 3 * 4)    # 14
print((2 + 3) * 4)  # 20
```
Prefer parentheses where an expression could be misunderstood. Avoid side effects in complex conditions.

## 3. Conversion and validation
```python
replicas = int("4")
load = float("82.5")
print(replicas, load)
```
`int("4.5")` raises `ValueError`. `bool("False")` is True because the string is nonempty. For a CLI, use explicit accepted values:
```python
def parse_bool(raw: str) -> bool:
    normalized = raw.strip().lower()
    if normalized in {"true", "yes", "1"}:
        return True
    if normalized in {"false", "no", "0"}:
        return False
    raise ValueError("expected true/false, yes/no or 1/0")
```

Empty containers and numeric zero are false in a Boolean context. ([1][doc-1])

## 4. Floating-point and exact arithmetic
```python
print(0.1 + 0.2 == 0.3)  # False on typical binary floats
import math
print(math.isclose(0.1 + 0.2, 0.3))
```
Decimal constructed from text represents these inputs exactly. Arithmetic can still round according to the active precision and rounding mode.
```python
from decimal import Decimal
print(Decimal("0.1") + Decimal("0.2") == Decimal("0.3"))
```
Create `Decimal` from strings, not already-rounded float values. For byte counts use integers whenever possible.

Many decimal fractions have no exact binary floating-point representation. ([5][doc-5]) Constructing Decimal from a string avoids an intermediate binary float. ([6][doc-6])

math.isclose compares values using relative and absolute tolerances. ([7][doc-7])

## 5. Applied examples

### CPU capacity
```python
requested_millicores = 2400
allocatable_millicores = 4000
utilization_pct = requested_millicores / allocatable_millicores * 100
print(f"Requested CPU: {utilization_pct:.1f}%")
```
This is **requested-to-allocatable ratio**, not observed CPU utilization.

### Replicas and headroom
```python
current_replicas = 4
desired_replicas = 6
delta = desired_replicas - current_replicas
print(f"Additional replicas: {max(0, delta)}")
```

## 6. Common failures and recovery
| Symptom | Cause | Action |
|---|---|---|
| `ZeroDivisionError` | Total capacity zero | Reject before division |
| `ValueError` | Invalid numeric string | Validate user input |
| `TypeError` | Mixed incompatible types | Convert explicitly |
| Incorrect threshold | `>` instead of `>=` | Test boundary values |
| Unexpected truthiness | `bool("False")` | Use explicit parser |
| `nan` bypasses comparisons | Non-finite float | Check `math.isfinite` |

ValueError represents an inappropriate value of an otherwise acceptable type. ([8][doc-8])

## 7. Hands-on project
Complete [Chapter 004 — Resource Headroom Calculator Lab](labs/004-resource-headroom-calculator-lab.md). It validates CPU requests against allocatable capacity, reports headroom, and returns clear exit codes without touching Kubernetes or cloud resources. ()

## 8. Exercises
1. Explain `//` for negative operands.
2. Show the difference between `and` and `&`.
3. Add a threshold boundary test at exactly 80%.
4. Add a test rejecting `NaN`.
5. Explain why a capacity request ratio is not measured utilization.

## Extension checklist
- All examples run on Python 3.10+.
- Input validation rejects zero, negative, and non-finite capacity.
- Tests cover healthy/warning/critical boundaries.
- No cloud credentials or destructive operations are needed.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Built-in Types][doc-1]
2. Python 3.12 — [Built-in Functions][doc-2]
3. Python 3.12 — [Expressions][doc-3]
4. Python 3.12 — [Simple statements][doc-4]
5. Python 3.12 — [Floating-Point Arithmetic: Issues and Limitations][doc-5]
6. Python 3.12 — [decimal — Decimal fixed-point and floating-point arithmetic][doc-6]
7. Python 3.12 — [math — Mathematical functions][doc-7]
8. Python 3.12 — [Built-in Exceptions][doc-8]

### Additional reading for the chapter and lab

9. Python 3.12 — [Using the Python Interpreter][doc-9]
10. Python Developer’s Guide — [Status of Python versions][doc-10]
11. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-11]
12. Python 3.12 — [unittest — Unit testing framework][doc-12]
13. Kubernetes — [Resource Management for Pods and Containers][doc-13]
14. Python 3.12 — [py\_compile — Compile Python source files][doc-14]
15. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-15]

[doc-1]: https://docs.python.org/3.12/library/stdtypes.html
[doc-2]: https://docs.python.org/3.12/library/functions.html
[doc-3]: https://docs.python.org/3.12/reference/expressions.html
[doc-4]: https://docs.python.org/3.12/reference/simple_stmts.html
[doc-5]: https://docs.python.org/3.12/tutorial/floatingpoint.html
[doc-6]: https://docs.python.org/3.12/library/decimal.html
[doc-7]: https://docs.python.org/3.12/library/math.html
[doc-8]: https://docs.python.org/3.12/library/exceptions.html
[doc-9]: https://docs.python.org/3.12/tutorial/interpreter.html
[doc-10]: https://devguide.python.org/versions/
[doc-11]: https://docs.python.org/3.12/library/argparse.html
[doc-12]: https://docs.python.org/3.12/library/unittest.html
[doc-13]: https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/
[doc-14]: https://docs.python.org/3.12/library/py_compile.html
[doc-15]: https://docs.python.org/3.12/library/pathlib.html

---

[Previous · 003](003-python-syntax-variables-basic-data-types.md) · [Part 1 directory](../README.md#part-1) · [Next · 005](005-conditional-statements-decision-making.md)
