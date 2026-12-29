# Chapter 003 — Python Syntax, Variables and Basic Data Types

## Count pages

```python
pages = 12
copies = 3
print(pages * copies)
```

Expected output is `36`.

The names refer to integers. Change 12 to "12" and predict why the result repeats text.

Assignment can bind a name to a value. ([1][doc-1]) Multiplying a sequence by an integer repeats its elements. ([2][doc-2])

## Record a reading session

A variable is a name you give a value. Python evaluates the right side of `=` before binding the name on the left. Replace the contents of `reading.py` with this example.

```python
title = "Atlas"
pages = 12
pages = pages + 3
print(title, pages)
print(type(pages).__name__)
```

Expect `Atlas 15` followed by `int`. The second assignment uses the previous value of `pages`. An integer is a whole number. Quoted digits such as `"12"` are text, so adding the integer 3 to that text raises `TypeError`. Use `int("12")` to convert it first.

Try a session with zero pages. Zero is a known count. Use `None` for a count you have not recorded yet, and check for it before doing arithmetic.

The int constructor converts a valid integer string to a number. ([3][doc-3])

[Course directory](../README.md) · [Python reference](https://docs.python.org/3.12/tutorial/introduction.html) · [Next chapter](004-operators-expressions-type-conversion.md)

## Optional extension

**Part 01: Python Fundamentals | Difficulty: Beginner | Estimated lab: 60 minutes**

## Objectives
By the end of this chapter you can write correctly indented Python, use comments and identifiers, distinguish rebinding a name from mutating an object, work with int/float/str/bool/None, perform safe conversions, and validate input in a capacity calculator.

## 1. Python syntax and indentation
Python uses indentation to define blocks, conventionally four spaces. It is case-sensitive. Comments start with `#`; docstrings document modules, classes, and functions.

```python
def classify_cpu(usage: float) -> str:
    """Classify CPU utilization in percent."""
    if usage >= 90:
        return "critical"
    if usage >= 75:
        return "warning"
    return "healthy"

print(classify_cpu(82.5))  # warning
```

Never mix tabs and spaces within a block. Use meaningful `snake_case` names for variables/functions and `UPPER_CASE` for constants by convention.

PEP 8 recommends four spaces per indentation level. ([4][doc-4]) Leading whitespace determines indentation levels. ([5][doc-5])

## 2. Variables, assignment and object identity
Assignment binds a name to an object; it does not declare a fixed storage type. `type(value)` inspects the runtime type, `id(value)` identifies an object during its lifetime and may be reused afterward, and `is` checks identity (not value equality).

```python
node_count = 4
node_count = "four"  # allowed, but generally avoid changing meaning/type
print(type(node_count).__name__)  # str

a = [1, 2]
b = a
b.append(3)
assert a == [1, 2, 3]  # same mutable list object
```

Use `==` for value equality; use `is None` for checking the None singleton. Do not depend on object IDs being stable across processes.

The default line ending for print is a newline. ([3][doc-3])

## 3. Core types
| Type | Example | Operational application |
|---|---|---|
| `int` | `replicas = 3` | Counts, ports, byte totals |
| `float` | `cpu_pct = 82.5` | Measurements, percentages |
| `str` | `namespace = "staging"` | Names, IDs, log messages |
| `bool` | `healthy = True` | Health flags |
| `NoneType` | `last_error = None` | Missing/unknown values |

Python integers have arbitrary precision, subject to available memory. Binary floating-point cannot represent every decimal fraction exactly; use `decimal.Decimal` for financial quantities when exact decimal arithmetic is required.

```python
replicas: int = 3
cpu_pct: float = 82.5
environment: str = "staging"
healthy: bool = cpu_pct < 90
last_error: str | None = None  # union syntax requires Python 3.10+
print(replicas, cpu_pct, environment, healthy, last_error)
```

Annotations improve tooling and static checks; they do not automatically enforce types at runtime.

A vertical bar can express a union of types. ([6][doc-6]) Empty containers and numeric zero are false in a Boolean context. ([2][doc-2])

## 4. Strings and formatting
```python
service = "book-club"
namespace = "staging"
print(f"service={service} namespace={namespace}")
print(service.upper())
print(service.startswith("book"))
```

Strings are immutable. Avoid placing credentials or personal data into logs. Prefer structured logging over interpolated free-form messages in production.

## 5. Operators and comparisons
```python
used_gib = 82
capacity_gib = 100
percent = used_gib / capacity_gib * 100
print(percent >= 80)    # True
print(used_gib // 10)   # 8 (floor division)
print(used_gib % 10)    # 2 (remainder)
```

Use parentheses to clarify operator precedence. Avoid comparing measurements in different units.

Integer floor division rounds down and the remainder operator returns the corresponding remainder. ([2][doc-2]) Python supports chained comparisons. ([7][doc-7])

## 6. Explicit type conversion
```python
raw_replicas = "5"
replicas = int(raw_replicas)
print(replicas + 1)  # 6
```

`int("five")` raises `ValueError`; `int(None)` raises `TypeError`. `bool("False")` is **True** because any nonempty string is truthy. Parse booleans explicitly instead of casting arbitrary text with `bool()`.

ValueError represents an inappropriate value of an otherwise acceptable type. ([8][doc-8])

## 7. Input validation and defensive programming
Never trust external command-line input. Reject invalid numbers, non-finite floats (`nan`, `inf`), negative capacities, and percentages outside 0–100. Fail clearly instead of silently substituting values.

```python
import math

def validate_percentage(value: str) -> float:
    number = float(value)
    if not math.isfinite(number) or not 0 <= number <= 100:
        raise ValueError("percentage must be finite and between 0 and 100")
    return number
```

The input function reads a line and strips the trailing newline. ([3][doc-3])

## 8. Capacity warning
```python
def disk_status(used_bytes: int, total_bytes: int) -> str:
    if type(used_bytes) is not int or type(total_bytes) is not int:
        raise ValueError("use integer byte counts")
    if total_bytes <= 0 or used_bytes < 0 or used_bytes > total_bytes:
        raise ValueError("invalid disk capacity")
    if 100 * used_bytes >= 90 * total_bytes:
        return "critical"
    return "warning" if 100 * used_bytes >= 80 * total_bytes else "healthy"

print(disk_status(85, 100))  # warning
```

These fixed thresholds compare integer products to avoid rounding at the boundary. The lab makes both thresholds configurable. A single measurement cannot establish a trend.

## 9. Troubleshooting
| Error | Cause | Recovery |
|---|---|---|
| `IndentationError` | Misaligned block | Use four spaces consistently |
| `NameError` | Undefined/misspelled variable | Check name and scope |
| `TypeError` | Incompatible operation | Inspect types, convert deliberately |
| `ValueError` | Invalid numeric text | Validate and report input error |
| `ZeroDivisionError` | Zero denominator | Validate total capacity first |
| Unexpected `bool("False")` | Truthiness, not parsing | Use explicit parser |

## 10. Exercises
1. Change the warning threshold to 75%.
2. Explain why `0.1 + 0.2 == 0.3` may be false.
3. Compare `is` versus `==` with two separate lists.
4. Run the accompanying [Chapter 003 hands-on lab](labs/003-python-types-capacity-check-lab.md).

## Extension checklist
- All sample code runs under Python 3.10+.
- Learner identifies types and explains assignment/identity.
- Invalid and non-finite inputs are rejected.
- Lab tests pass and CLI exit codes are checked.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Simple statements][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. Python 3.12 — [Built-in Functions][doc-3]
4. Python PEPs — [PEP 8 – Style Guide for Python Code][doc-4]
5. Python 3.12 — [Lexical analysis][doc-5]
6. Python 3.12 — [Built-in Types · types-union][doc-6]
7. Python 3.12 — [Expressions][doc-7]
8. Python 3.12 — [Built-in Exceptions][doc-8]

### Additional reading for the chapter and lab

9. Python 3.12 — [An Informal Introduction to Python][doc-9]
10. Python 3.12 — [Using the Python Interpreter][doc-10]
11. Python Developer’s Guide — [Status of Python versions][doc-11]
12. Python 3.12 — [Data model][doc-12]
13. Python 3.12 — [Input and Output][doc-13]
14. Python 3.12 — [math — Mathematical functions][doc-14]
15. Python 3.12 — [Floating-Point Arithmetic: Issues and Limitations][doc-15]
16. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-16]
17. Python 3.12 — [unittest — Unit testing framework][doc-17]
18. Python 3.12 — [json — JSON encoder and decoder][doc-18]
19. Python 3.12 — [py\_compile — Compile Python source files][doc-19]
20. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-20]

[doc-1]: https://docs.python.org/3.12/reference/simple_stmts.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://docs.python.org/3.12/library/functions.html
[doc-4]: https://peps.python.org/pep-0008/
[doc-5]: https://docs.python.org/3.12/reference/lexical_analysis.html
[doc-6]: https://docs.python.org/3.12/library/stdtypes.html#types-union
[doc-7]: https://docs.python.org/3.12/reference/expressions.html
[doc-8]: https://docs.python.org/3.12/library/exceptions.html
[doc-9]: https://docs.python.org/3.12/tutorial/introduction.html
[doc-10]: https://docs.python.org/3.12/tutorial/interpreter.html
[doc-11]: https://devguide.python.org/versions/
[doc-12]: https://docs.python.org/3.12/reference/datamodel.html
[doc-13]: https://docs.python.org/3.12/tutorial/inputoutput.html
[doc-14]: https://docs.python.org/3.12/library/math.html
[doc-15]: https://docs.python.org/3.12/tutorial/floatingpoint.html
[doc-16]: https://docs.python.org/3.12/library/argparse.html
[doc-17]: https://docs.python.org/3.12/library/unittest.html
[doc-18]: https://docs.python.org/3.12/library/json.html
[doc-19]: https://docs.python.org/3.12/library/py_compile.html
[doc-20]: https://docs.python.org/3.12/library/pathlib.html

---

[Previous · 002](002-python-installation-vscode-git-virtual-environments.md) · [Part 1 directory](../README.md#part-1) · [Next · 004](004-operators-expressions-type-conversion.md)
