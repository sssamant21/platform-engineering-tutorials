# Chapter 010 — Python Fundamentals Project — A Reading Report

## Build a reading report

```python
books = {"Poems": 20, "Atlas": 0, "Stories": 35}
total = 0
for title, pages in books.items():
    if pages > 0:
        total += pages
print(f"Pages read = {total}")
```

Expected output is `Pages read = 55`.

Add a count of books started. Expect 2 for this sample and 0 for an empty dictionary. Extend the program to flag negative counts.

The items view exposes key and value pairs. ([1][doc-1]) An if statement runs the first suite whose condition is true. ([2][doc-2])

## Finish the reading log

The opening example assumes clean data. Its `if` skips a negative number without explaining the mistake. Build a version that validates each session before counting it. Keep a list of sessions so one book can appear more than once.

Save this as `reading.py`. Each pair contains a title and the pages read in that session. Each entry must unpack into two values. Reject a non-text title, a blank title or a page count that is negative or not an integer. Exclude Booleans even though `bool` is a subclass of `int`.

```python
sessions = [
    (" Poems ", 12),
    ("Atlas", 0),
    ("Stories", 35),
    ("Poems", 8),
    ("Draft", -2),
    ("   ", 9),
]

books = {}
rejected = 0
for raw_title, pages in sessions:
    if not isinstance(raw_title, str) or type(pages) is not int:
        rejected += 1
        continue
    title = " ".join(raw_title.split())
    if not title or pages < 0:
        rejected += 1
        continue
    books[title] = books.get(title, 0) + pages

total = 0
started = 0
for title, pages in books.items():
    print(f"{title} = {pages}")
    total += pages
    if pages > 0:
        started += 1

print(f"Pages read = {total}")
print(f"Books started = {started}")
print(f"Rejected sessions = {rejected}")
```

Run `python reading.py`. Compare all six lines.

```text
Poems = 20
Atlas = 0
Stories = 35
Pages read = 55
Books started = 2
Rejected sessions = 2
```

The first loop cleans each title and adds the session to its book. `continue` skips the rest of the current iteration. The second loop visits each book once, so two sessions for Poems count as one book started. Dictionary order follows the first accepted appearance of each title. Capitalization still matters.


### Check your solution

Replace only the `sessions` list for each test. Predict the summary before running it.

| Sessions | Pages | Started | Rejected |
|---|---:|---:|---:|
| `[]` | 0 | 0 | 0 |
| `[("Atlas", 0)]` | 0 | 0 | 0 |
| `[("A", 4), (" A ", 6)]` | 10 | 1 | 0 |
| `[("", 3), ("B", -1)]` | 0 | 0 | 2 |
| `[("A", 1), ("a", 2)]` | 3 | 2 | 0 |

You have completed the general project when the five summaries match and you can explain why repeated titles and zero counts behave differently. For an extra challenge, combine titles without regard to case while keeping the first spelling for display.

The word boundaries used by str.title can produce unexpected capitalization after an apostrophe. ([1][doc-1])

[Course directory](../README.md) · [Python reference](https://docs.python.org/3.12/library/json.html) · [Next chapter](../02-data-types-algorithms/011-advanced-list-operations-comprehensions.md)

## Optional extension — System health checker

**Part 01 — Python Fundamentals | Python 3.10+ | Capstone | 2–3 hours**

## Mission
Combine Python fundamentals from Chapters 001–009 into a **read-only, cross-platform SRE health checker** that validates a local JSON fixture, evaluates CPU, memory and disk thresholds, reports health in JSON and returns meaningful exit codes. No production API, cloud credential, or privileged access is required.

json.loads decodes a JSON document into Python values. ([3][doc-3])

## Learning outcomes
- Apply variables, types, operators, conditions, loops, strings and collections.
- Build a command-line interface with `argparse`.
- Parse and validate JSON without silently treating missing data as healthy.
- Produce deterministic, machine-readable reports.
- Test threshold boundaries, invalid inputs, duplicates and failure behavior.
- Distinguish a simulated capacity report from live system observability.

## 1. Program flow

```text
local fixture (JSON)
        |
        v
CLI + UTF-8 file reader
        |
        v
schema and range validation
        |
        v
per-host health classification
        |
        v
fleet aggregation and JSON output
        |
        v
documented process exit code
```

The design separates validation, classification and presentation so each component can be tested independently. The fixture contains synthetic telemetry; the program does not query actual host metrics.

## 2. Data contract
Use a small, trusted UTF-8 JSON file containing a nonempty list. Names are trimmed before duplicate checks and are case-sensitive. Extra fields are ignored. The default JSON decoder keeps the last occurrence of a repeated field name within one object. Each host has a unique `name` and numeric `cpu_pct`, `memory_pct`, `disk_pct` values in the closed interval [0, 100]. All fields are required. Booleans, nulls, non-finite values, negative values and percentages above 100 are invalid.

Example:
```json
[
  {"name":"node-a","cpu_pct":45,"memory_pct":60,"disk_pct":50},
  {"name":"node-b","cpu_pct":81,"memory_pct":70,"disk_pct":65},
  {"name":"node-c","cpu_pct":92,"memory_pct":91,"disk_pct":96}
]
```

Setting allow_nan to false rejects non-finite floats during serialization. ([3][doc-3])

## 3. Threshold policy
| Metric | Warning threshold | Critical threshold |
|---|---:|---:|
| CPU | >= 75% | >= 90% |
| Memory | >= 80% | >= 95% |
| Disk | >= 80% | >= 95% |

Any critical metric makes a host critical; otherwise any warning metric makes it warning; otherwise healthy. Fleet severity uses critical > warning > healthy. Invalid telemetry is a **validation failure**, not a healthy measurement.

These are educational thresholds. Production alert policies require workload-specific baselines, sustained evaluation windows, telemetry freshness, SLOs and owner approval.

## 4. Implementation strategy
The [companion lab](labs/010-system-health-checker-capstone-lab.md) contains the complete executable `health_checker.py`, a JSON fixture, a `unittest` suite, CLI commands and negative tests. Build it incrementally:

1. Parse CLI arguments and read UTF-8 JSON.
2. Validate the root list, each record, unique names and metric types.
3. Evaluate severity using ordered comparisons.
4. Loop through records and construct deterministic summaries.
5. Emit JSON on stdout, diagnostics on stderr and documented exit codes.
6. Execute tests and inspect boundary behavior.

By default, invalid command-line arguments cause the parser to exit with status 2. ([4][doc-4])

## 5. CLI contract
```bash
python health_checker.py --input hosts.json
python -m unittest -v test_health_checker.py
python -m py_compile health_checker.py
```

Successful report generation returns 0 for healthy, 1 for warning, 2 for critical. Argument and input validation errors use argparse's exit code 2 and **do not emit a report**. Because critical and invalid input both use exit 2, callers must distinguish them by checking for a valid JSON report on stdout; before production integration, consider a separate error code such as 4.

## 6. Reliability and security
- Never execute commands from untrusted fixture content.
- Never auto-remediate or delete infrastructure.
- Do not put secrets, credentials or personal information in fixtures.
- Reject duplicates and missing telemetry.
- Use stable sorting for reproducible incident evidence.
- Do not confuse a single sampled percentage with a sustained service incident.
- Avoid reading arbitrarily large input files in a production implementation; impose an explicit file-size bound.

## 7. Troubleshooting
| Failure | Likely cause | Resolution |
|---|---|---|
| `FileNotFoundError` | Wrong fixture path | Use the correct relative/absolute path |
| `JSONDecodeError` | Malformed JSON | Validate syntax and remove trailing commas |
| `ValueError` | Missing/out-of-range metric | Correct the fixture |
| `TypeError` | Unexpected type | Validate booleans, strings and nulls |
| Unexpected critical | Critical branch evaluated | Check exact thresholds |
| Output parsing fails | Logs mixed into stdout | Keep JSON stdout-only |
| Tests not discovered | Wrong working directory | Run beside source and tests |

FileNotFoundError indicates that a requested file or directory is missing. ([5][doc-5])

## 8. Capstone acceptance rubric (100 points)
| Area | Points |
|---|---:|
| Input schema and type validation | 25 |
| Correct boundary/severity classification | 25 |
| CLI and JSON report contract | 15 |
| Automated tests and negative scenarios | 20 |
| Operational safety and troubleshooting | 15 |

**Pass recommendation:** 85+ points and all critical validation tests passing.

## 9. Extensions
Add a `--format text` output, explicit telemetry timestamps with freshness checks, configuration-driven thresholds, and a read-only live metrics adapter in a later advanced chapter. Keep the capstone's core validation logic independent of data sources.

## Part 01 completion
This capstone concludes **Chapters 001–010 — Python Fundamentals**. Next, Part 02 deepens collection and algorithmic skills.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Built-in Types][doc-1]
2. Python 3.12 — [Compound statements][doc-2]
3. Python 3.12 — [json — JSON encoder and decoder][doc-3]
4. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-4]
5. Python 3.12 — [Built-in Exceptions][doc-5]

### Additional reading for the chapter and lab

6. Python 3.12 — [Built-in Types · mapping-types-dict][doc-6]
7. Python 3.12 — [Using the Python Interpreter][doc-7]
8. Python Developer’s Guide — [Status of Python versions][doc-8]
9. Python 3.12 — [Expressions][doc-9]
10. Python 3.12 — [unittest — Unit testing framework][doc-10]
11. Python 3.12 — [sys — System-specific parameters and functions][doc-11]
12. OWASP — [Logging - OWASP Cheat Sheet Series][doc-12]
13. Python 3.12 — [py\_compile — Compile Python source files][doc-13]
14. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-14]

[doc-1]: https://docs.python.org/3.12/library/stdtypes.html
[doc-2]: https://docs.python.org/3.12/reference/compound_stmts.html
[doc-3]: https://docs.python.org/3.12/library/json.html
[doc-4]: https://docs.python.org/3.12/library/argparse.html
[doc-5]: https://docs.python.org/3.12/library/exceptions.html
[doc-6]: https://docs.python.org/3.12/library/stdtypes.html#mapping-types-dict
[doc-7]: https://docs.python.org/3.12/tutorial/interpreter.html
[doc-8]: https://devguide.python.org/versions/
[doc-9]: https://docs.python.org/3.12/reference/expressions.html
[doc-10]: https://docs.python.org/3.12/library/unittest.html
[doc-11]: https://docs.python.org/3.12/library/sys.html
[doc-12]: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
[doc-13]: https://docs.python.org/3.12/library/py_compile.html
[doc-14]: https://docs.python.org/3.12/library/pathlib.html

---

[Previous · 009](009-user-input-output-formatting.md) · [Part 1 directory](../README.md#part-1) · [Next · 011](../02-data-types-algorithms/011-advanced-list-operations-comprehensions.md)
