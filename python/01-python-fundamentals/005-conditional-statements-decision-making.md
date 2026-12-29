# Chapter 005 — Conditional Statements and Decision Making

## Choose a ticket

```python
age = 12
if age < 12:
    print("child")
else:
    print("standard")
```

Expected output is `standard`.

At the boundary, 12 is excluded from the first branch. Which operator would include it?

An if statement runs the first suite whose condition is true. ([1][doc-1])

## Decide what to display

Indent each branch by four spaces. Python tests the conditions in order and runs the first matching branch. The final `else` handles the remaining valid counts.

```python
length = 53
read = 53
if read < 0 or read > length:
    print("Check the count")
elif read == length:
    print("Finished")
elif read == 0:
    print("Ready to start")
else:
    print("In progress")
```

Assume the book has a positive length. The program prints `Finished`. The double equals sign compares values. A single equals sign assigns a value.

| Try this count | Expected message |
|---|---|
| -1 or 54 | Check the count |
| 0 | Ready to start |
| 1 or 52 | In progress |
| 53 | Finished |

Replace the first `or` with `and` and try 54. Explain why the invalid count now reaches the last branch, then restore the rule.

An elif clause supplies another condition when earlier conditions fail. ([2][doc-2])

[Course directory](../README.md) · [Python reference](https://docs.python.org/3.12/tutorial/controlflow.html) · [Next chapter](006-loops-iteration-control-flow.md)

## Optional extension

**Part 01 — Python Fundamentals | Python 3.10+ | 60–90 minutes**

## Learning objectives
Use `if`, `elif`, and `else` correctly; understand Boolean expressions, short-circuiting, nested decisions, guard clauses, conditional expressions and `match`; design a classification rule with tested thresholds and missing-data handling.

## 1. How Python chooses a branch
An `if` statement evaluates its condition and runs an indented block only when that condition is truthy. `elif` checks another condition if earlier branches failed; `else` is the fallback.

```python
cpu_pct = 87
if cpu_pct >= 95:
    print("critical")
elif cpu_pct >= 80:
    print("warning")
else:
    print("healthy")
# warning
```

Indent with four spaces, avoid mixing tabs and spaces, and test boundary values. **Branch order matters**: check the most severe threshold first.

## 2. Comparisons and Boolean logic
```python
latency_ms = 1200
error_rate_pct = 2.5
if latency_ms > 1000 or error_rate_pct >= 5:
    print("investigate")
if latency_ms > 1000 and error_rate_pct >= 5:
    print("multiple symptoms")
```

`and` and `or` short-circuit. `and` evaluates the right operand only if the left is truthy; `or` evaluates it only if the left is falsy.

```python
total = 0
if total > 0 and 10 / total > 1:
    print("never reached")
```

Truthiness is not the same as parsing: `bool("False")` is `True`. An absent metric must not be silently interpreted as zero.

Boolean conjunction and disjunction can short-circuit evaluation. ([3][doc-3])

## 3. Nested conditions versus guard clauses
Nested logic can become difficult to maintain:
```python
def status_nested(value: float | None) -> str:
    if value is not None:
        if 0 <= value <= 100:
            if value >= 90:
                return "critical"
            return "warning" if value >= 80 else "healthy"
        return "invalid"
    return "unknown"
```

The same rule with early returns is below. Test both functions at 79, 80, 89 and 90. Both should return healthy, warning, warning and critical, respectively.
```python

def status_guarded(value: float | None) -> str:
    if value is None:
        return "unknown"
    if not 0 <= value <= 100:
        return "invalid"
    if value >= 90:
        return "critical"
    if value >= 80:
        return "warning"
    return "healthy"
```

## 4. Conditional expressions
```python
replicas = 2
message = "insufficient" if replicas < 3 else "sufficient"
```
Use for simple expressions, not multi-step incident decision trees.

A conditional expression evaluates only the selected alternative. ([3][doc-3])

## 5. Structural pattern matching (Python 3.10+)
```python
def action_for(severity: str) -> str:
    match severity:
        case "critical":
            return "page-on-call"
        case "warning":
            return "create-ticket"
        case "healthy":
            return "none"
        case _:
            return "manual-review"
```
`match` dispatches based on patterns; it does not replace threshold comparison. Avoid routing production actions directly from untrusted labels without authorization.

Pattern matching selects the first matching case whose guard, if present, succeeds. ([1][doc-1])

## 6. Alert policy: precedence and unknown states
Apply this illustrative policy in order. First check every required value. A missing or invalid value makes the result unknown even if another metric is critical.
- Critical if CPU >= 95%, memory >= 95%, or error rate >= 10%.
- Warning if CPU >= 80%, memory >= 85%, or error rate >= 5%.
- Healthy otherwise.
- Never substitute zero for missing telemetry. The lab CLI rejects invalid supplied arguments before classification. Omitted values reach the classifier.

```python

def classify(cpu: float | None, memory: float | None, errors: float | None) -> str:
    metrics = (cpu, memory, errors)
    if any(v is None for v in metrics):
        return "unknown"
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 100 for v in metrics):
        return "unknown"
    if cpu >= 95 or memory >= 95 or errors >= 10:
        return "critical"
    if cpu >= 80 or memory >= 85 or errors >= 5:
        return "warning"
    return "healthy"
```

For production alerting, use monitoring-system alert rules, evaluation windows, rate-of-change, deduplication, inhibition, ownership, and runbooks. A single sample is not enough to establish an incident.

## 7. Troubleshooting
| Problem | Cause | Resolution |
|---|---|---|
| `IndentationError` | Incorrect whitespace | Four spaces per block |
| Wrong severity | Warning branch before critical | Evaluate critical first |
| Missing metric shows healthy | Defaulted `None` to zero | Return unknown |
| `nan` bypasses thresholds | Non-finite input | Validate `math.isfinite` |
| `bool("False")` is True | Nonempty strings are truthy | Parse explicitly |
| Complex nested branches | Excessive indentation | Extract functions and use guards |
| `SyntaxError` on `match` | Python < 3.10 | Use supported Python version |

Empty containers and numeric zero are false in a Boolean context. ([4][doc-4])

## 8. Hands-on lab
[Chapter 005 — Alert Classification Engine](labs/005-alert-classification-engine-lab.md) builds a read-only CLI with JSON output, deterministic severity rules, explicit unknown states, tests and failure injection.

## 9. Exercises
1. Explain why critical rules run before warning rules.
2. Add an optional latency metric without changing existing semantics.
3. Compare `if/elif` with `match`.
4. Test values exactly at 80%, 85%, 95%, 5% and 10%.
5. Explain how missing telemetry affects alert reliability.

## Extension checklist
- Python 3.10+.
- Healthy, warning, critical, and unknown paths covered.
- Boundary and invalid-input tests pass.
- CLI emits machine-readable JSON.
- No external system is modified.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Compound statements][doc-1]
2. Python 3.12 — [More Control Flow Tools][doc-2]
3. Python 3.12 — [Expressions][doc-3]
4. Python 3.12 — [Built-in Types][doc-4]

### Additional reading for the chapter and lab

5. Python 3.12 — [Using the Python Interpreter][doc-5]
6. Python Developer’s Guide — [Status of Python versions][doc-6]
7. Python 3.12 — [Built-in Exceptions][doc-7]
8. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-8]
9. Python 3.12 — [json — JSON encoder and decoder][doc-9]
10. Python 3.12 — [unittest — Unit testing framework][doc-10]
11. Python 3.12 — [py\_compile — Compile Python source files][doc-11]
12. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-12]

[doc-1]: https://docs.python.org/3.12/reference/compound_stmts.html
[doc-2]: https://docs.python.org/3.12/tutorial/controlflow.html
[doc-3]: https://docs.python.org/3.12/reference/expressions.html
[doc-4]: https://docs.python.org/3.12/library/stdtypes.html
[doc-5]: https://docs.python.org/3.12/tutorial/interpreter.html
[doc-6]: https://devguide.python.org/versions/
[doc-7]: https://docs.python.org/3.12/library/exceptions.html
[doc-8]: https://docs.python.org/3.12/library/argparse.html
[doc-9]: https://docs.python.org/3.12/library/json.html
[doc-10]: https://docs.python.org/3.12/library/unittest.html
[doc-11]: https://docs.python.org/3.12/library/py_compile.html
[doc-12]: https://docs.python.org/3.12/library/pathlib.html

---

[Previous · 004](004-operators-expressions-type-conversion.md) · [Part 1 directory](../README.md#part-1) · [Next · 006](006-loops-iteration-control-flow.md)
