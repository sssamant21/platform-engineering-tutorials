# Chapter 009 — User Input, Output and Formatting

## Format a receipt

```python
quantity = int("3")
price = 2.5
print(f"Total {quantity * price:.2f}")
```

Expected output is `Total 7.50`.

Replace "3" with input("Quantity? ") and enter 3. What happens with an empty answer? ([1][doc-1], [2][doc-2])

## Ask for a page count

`input()` returns text after removing the trailing newline. Conversion can fail, so handle the specific error and print a useful message. Save as `entry.py` and run `python entry.py`.

```python
raw = input("Pages read? ").strip()
try:
    pages = int(raw)
except ValueError:
    print("Enter a whole number")
else:
    if pages < 0:
        print("Pages cannot be negative")
    else:
        print(f"Recorded {pages} pages")
```

The `else` attached to `try` runs only when conversion succeeds. The second `else` belongs to the inner `if`. An f-string evaluates the expression inside braces.

Try `12`, `0`, `-1`, `2.5` and a blank line. The first two produce a record, the third gives the negative-count message and the last two request a whole number. This example prints a result. Saving it across runs requires a file or database.

[Course directory](../README.md) · [Python reference](https://docs.python.org/3.12/tutorial/inputoutput.html) · [Next chapter](010-python-fundamentals-system-health-checker-capstone.md)

Sources [2][doc-2], [3][doc-3]

## Optional extension

**Part 01 — Python Fundamentals | Python 3.10+ | 75–100 minutes**

Sources [4][doc-4], [5][doc-5]

## Learning objectives
Build safe command-line tools using `input()`, `print()`, `argparse`, `sys.stdin`, `sys.stdout`, `sys.stderr`, formatted strings, JSON, CSV and exit codes. Validate inputs, separate data output from diagnostics, and test CLI behavior.

## 1. Interactive input
```python
# For a successful example, enter dev.
environment = input("Environment (dev/staging/prod): ").strip().lower()
if environment not in {"dev", "staging", "prod"}:
    raise ValueError("unsupported environment")
print(f"Selected: {environment}")
```
`input()` returns a string and raises `EOFError` when input is unavailable. Avoid interactive prompts in unattended CI jobs. Never use `eval()` on user input. Avoid prompting for secrets in plain text; use approved secret-management tools. ([2][doc-2], [6][doc-6])

## 2. Output and formatting
```python
service, latency = "api", 123.456
print(f"{service:<16} {latency:>10.1f} ms")
print("literal", "columns", sep=" | ", end="\n")
```
F-strings support alignment, precision and interpolation. Format numbers for display, but preserve their original precision in machine-readable data. ([1][doc-1], [2][doc-2])

## 3. Command-line arguments with argparse
```python
import argparse
parser = argparse.ArgumentParser(description="Read-only health summary")
parser.add_argument("--environment", choices=("dev", "staging", "prod"), required=True)
parser.add_argument("--limit", type=int, default=10)
# Run this script with --environment dev --limit 5
args = parser.parse_args()
if args.limit <= 0:
    parser.error("--limit must be positive")
print(args.environment, args.limit)
```
Use `argparse` for help, defaults, choices and validation. Do not treat CLI arguments as shell code. ([7][doc-7])

## 4. Standard streams and exit codes
```python
import sys
print("INFO: starting", file=sys.stderr)
print('{"status":"healthy"}', file=sys.stdout)
raise SystemExit(0)
```
Keep machine-readable JSON on stdout and human-readable diagnostics on stderr. Common conventions: 0 success, nonzero errors; define and document any alert-specific codes. Note that `argparse` uses exit 2 for usage errors, so do not reuse 2 for a different meaning without a reliable output contract. ([8][doc-8], [7][doc-7])

## 5. JSON input and output
```python
import json
payload = '{"service":"api","latency_ms":120}'
data = json.loads(payload)
print(json.dumps(data, sort_keys=True, indent=2, allow_nan=False))
```
JSON is suitable for automation. Reject non-finite numbers and validate schema and types after parsing. `bool` is a subclass of `int` in Python: reject it explicitly when a numeric field should not accept it. ([9][doc-9])

## 6. CSV input and output
```python
import csv
import io
source = io.StringIO("service,latency_ms\napi,120\nworker,450\n")
for row in csv.DictReader(source):
    print(row["service"], int(row["latency_ms"]))
```
CSV has no native type system. Validate each field. For spreadsheet-bound exports, beware of formula injection when a cell begins with `=`, `+`, `-` or `@`; choose a documented neutralization strategy if spreadsheet opening is in scope. ([10][doc-10], [11][doc-11])

## 7. File encodings and newlines
```python
from pathlib import Path
from tempfile import TemporaryDirectory
with TemporaryDirectory() as folder:
    path = Path(folder) / "report.json"
    path.write_text('{"status":"healthy"}\n', encoding="utf-8")
    print(path.read_text(encoding="utf-8"))
```
Specify UTF-8. When writing CSV files use `open(..., newline="", encoding="utf-8")`. Avoid overwriting production files without an approved change and backup plan. ([12][doc-12], [13][doc-13])

## 8. Validation and failure handling
```python
import math
def percent(raw: str) -> float:
    value = float(raw)
    if not math.isfinite(value) or not 0 <= value <= 100:
        raise ValueError("percentage must be finite and in [0, 100]")
    return value
```
Differentiate missing, malformed and out-of-range values. Do not silently substitute zero for missing telemetry. Report errors without echoing secrets or sensitive input. ([14][doc-14], [6][doc-6])

## 9. Reporting contract
An operational CLI should define inputs, outputs, exit statuses, ordering, failure semantics and a stable JSON schema. It should be read-only by default, deterministic on the same input, and testable without cloud credentials. ([8][doc-8], [9][doc-9])

## 10. Troubleshooting
| Symptom | Cause | Resolution |
|---|---|---|
| `EOFError` | No interactive stdin | Use CLI flags |
| `ValueError` | Invalid number | Validate and show help |
| `UnicodeDecodeError` | Wrong encoding | Use known UTF-8 source |
| `JSONDecodeError` | Invalid JSON | Validate input format |
| Broken downstream parser | Logs mixed into stdout | Send diagnostics to stderr |
| Incorrect CSV fields | Embedded commas/newlines | Use `csv` module |
| Misleading exit code | Collision with parser errors | Document separate error contract |

Sources [6][doc-6], [10][doc-10]

## 11. Lab
Complete [Chapter 009 — SRE CLI Report Generator Lab](labs/009-sre-cli-report-generator-lab.md). It reads local JSON telemetry and emits JSON, CSV or text summaries with validation and tests. ([7][doc-7], [15][doc-15])

## 12. Exercises
1. Test the existing `--environment prod` filter. Confirm that it returns two services and that an unsupported choice produces a usage error.
2. Explain why machine-readable stdout must be clean.
3. Add malformed JSON and missing file failure tests.
4. Explain how `input()` differs from `argparse`.
5. Document your CLI exit-code contract.

## Official references and further reading

Numbers in the text open the cited sources. Product links explain the tools used in examples. Sample data, thresholds and assessment rules are course choices.

1. Python 3.12 — [Input and Output][doc-1]
2. Python 3.12 — [Built-in Functions][doc-2]
3. Python 3.12 — [Errors and Exceptions][doc-3]
4. Python 3.12 — [Using the Python Interpreter][doc-4]
5. Python Developer’s Guide — [Status of Python versions][doc-5]
6. Python 3.12 — [Built-in Exceptions][doc-6]
7. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-7]
8. Python 3.12 — [sys — System-specific parameters and functions][doc-8]
9. Python 3.12 — [json — JSON encoder and decoder][doc-9]
10. Python 3.12 — [csv — CSV File Reading and Writing][doc-10]
11. Python 3.12 — [io — Core tools for working with streams][doc-11]
12. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-12]
13. Python 3.12 — [tempfile — Generate temporary files and directories][doc-13]
14. Python 3.12 — [math — Mathematical functions][doc-14]
15. Python 3.12 — [unittest — Unit testing framework][doc-15]

### Additional reading for the chapter and lab

16. OWASP — [CSV Injection][doc-16]
17. Python 3.12 — [py\_compile — Compile Python source files][doc-17]

[doc-1]: https://docs.python.org/3.12/tutorial/inputoutput.html
[doc-2]: https://docs.python.org/3.12/library/functions.html
[doc-3]: https://docs.python.org/3.12/tutorial/errors.html
[doc-4]: https://docs.python.org/3.12/tutorial/interpreter.html
[doc-5]: https://devguide.python.org/versions/
[doc-6]: https://docs.python.org/3.12/library/exceptions.html
[doc-7]: https://docs.python.org/3.12/library/argparse.html
[doc-8]: https://docs.python.org/3.12/library/sys.html
[doc-9]: https://docs.python.org/3.12/library/json.html
[doc-10]: https://docs.python.org/3.12/library/csv.html
[doc-11]: https://docs.python.org/3.12/library/io.html
[doc-12]: https://docs.python.org/3.12/library/pathlib.html
[doc-13]: https://docs.python.org/3.12/library/tempfile.html
[doc-14]: https://docs.python.org/3.12/library/math.html
[doc-15]: https://docs.python.org/3.12/library/unittest.html
[doc-16]: https://owasp.org/www-community/attacks/CSV_Injection
[doc-17]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 008](008-lists-tuples-sets-dictionaries.md) · [Part 1 directory](../README.md#part-1) · [Next · 010](010-python-fundamentals-system-health-checker-capstone.md)
