# Chapter 047 — Python Regular Expressions and Operational Text Parsing

## Extract references

```python
import re
print(re.findall(r"\bBK-[0-9]{3}\b", "BK-012 BK-45 BK-1234"))
```

Expected output is `['BK-012']`.

The boundary prevents a partial match on four digits. Try a trailing letter.

The findall function returns non-overlapping matches. ([1][doc-1])

## Check the whole book ID

Finding an ID inside a sentence and validating a single field are different jobs. A field must match from beginning to end.

```python
import re

for code in ["BK-012", "oldBK-012", "BK-0123", "BK-１２３"]:
    print(code, bool(re.fullmatch(r"BK-[0-9]{3}", code)))
```

Expected output

```text
BK-012 True
oldBK-012 False
BK-0123 False
BK-１２３ False
```

The last ID uses full-width digits. Replace `[0-9]` with `\d` and run again. Python accepts Unicode decimal digits with that shorthand on strings by default.

fullmatch checks the whole string. ([1][doc-1])

[Python reference · re](https://docs.python.org/3.12/library/re.html) · [Loan report project](loan-report/README.md)

[Course directory](../README.md) · [Next example](../05-files-exceptions-logging-configuration/048-python-dates-times-time-zones-scheduling-fundamentals.md)

## Optional engineering extension

**Part 05 — Files, Exceptions, Logging and Configuration | Python 3.10+ | 5–7 hours**

## Objectives

Write reliable Python `re` patterns, distinguish `match`/`search`/`fullmatch`, use compiled named groups, safely extract operational metrics from bounded log lines, reject malformed records, protect against catastrophic backtracking, produce structured incident summaries and test edge cases.

## 1. Why operational text parsing matters

SRE/DBRE engineers often receive PostgreSQL slow-query logs, Elasticsearch search warnings, Kafka lag diagnostics, Redis latency messages and Kubernetes events. Text parsing is a bridge to structured telemetry—not a substitute for structured source logging. Always prefer JSON or other structured formats when available. ()

Kafka exposes consumer lag metrics for monitoring. ([2][doc-2]) PostgreSQL reports backend state and waits through pg_stat_activity. ([3][doc-3])

## 2. Regex fundamentals

| Construct | Meaning | Example |
|---|---|---|
| `\A` and `\Z` | Absolute start and end of the string | Whole log record |
| `\d+` | One or more digits | Numeric field |
| `[A-Za-z0-9_-]+` | Allowed identifier | Service name |
| `(?P<name>...)` | Named capture | Extract field |
| `(?:...)` | Noncapturing group | Alternatives |
| `re.fullmatch` | Require entire input | Validation |
| `re.search` | Find occurrence | Diagnostic exploration |
| `re.compile` | Reuse a pattern | Hot-path parsing |

Use raw string literals `r"\d+"` so Python string escaping does not interfere with regex syntax. `re.MULTILINE` changes anchor behavior; avoid enabling flags without a reason.

In Python 3.12, `$` also matches just before a final newline. With `re.MULTILINE`, `^` and `$` can match internal line boundaries. For one field, use `fullmatch` after handling the intended line ending. The lab first checks the file size in bytes and then limits each decoded line to 512 characters excluding the line break. It keeps parsed records in memory for sorting.

## 3. Contract-first parsing

The lab accepts **synthetic** records with exactly this format:

```text
2026-10-17T12:00:00Z service=pg-replica engine=postgresql metric=replication_lag value=45 unit=seconds status=warning
```

The parser enforces timestamp syntax, an allowlisted service name, engine/metric/unit consistency, finite nonnegative numeric values, and severity consistency. A strict format prevents partial matches and silent field loss. The lab uses UTC timestamp parsing, including calendar validation.

## 4. Pattern design and safety

Avoid nested ambiguous quantifiers such as `(a+)+$` on untrusted input: catastrophic backtracking can consume excessive CPU. Limit line length before regex evaluation; use anchored patterns, bounded field widths and explicit character classes. Python's standard `re` has no built-in per-match timeout. For hostile, unbounded inputs consider a regex engine with a timeout, a simple deterministic parser, or isolation in a separate process.

## 5. Parsing pipeline

```text
synthetic log file
  -> byte and line limits
  -> strict UTF-8 decoding
  -> anchored compiled regex
  -> typed field validation
  -> engine/metric/unit contract
  -> severity classification
  -> deterministic JSON report
```

Keep bad input from becoming a successful report. Do not log entire rejected lines; they may contain sensitive data.

## 6. Severity thresholds (illustrative only)

| Engine | Metric | Unit | Warning | Critical |
|---|---|---|---:|---:|
| PostgreSQL | replication_lag | seconds | 30 | 120 |
| Elasticsearch | search_latency | milliseconds | 200 | 500 |
| Kafka | consumer_lag | messages | 1,000 | 10,000 |
| Redis | latency | milliseconds | 50 | 150 |

These are lab thresholds, not production SLOs.

Additional replicas may increase search throughput depending on available resources. ([4][doc-4])

## 7. Operational pitfalls

- `re.match` matches a prefix, not necessarily the full record.
- Greedy `.*` can swallow adjacent fields and create ambiguous captures.
- `\d` includes Unicode digits; use `[0-9]` when ASCII is required.
- Numeric syntax is not numeric validity: reject NaN, infinity and negative values.
- A timestamp pattern alone does not validate a calendar date.
- Redaction with regex is not a complete data-loss-prevention strategy.
- Even bounded regex can be expensive if repeated across large volumes; benchmark with representative fixtures.

The date.fromisoformat method parses supported ISO calendar dates. ([5][doc-5])

## 8. Troubleshooting

| Symptom | Cause | Action |
|---|---|---|
| No matches | Format or whitespace drift | Compare source contract |
| Wrong field captured | Greedy pattern | Use named bounded captures |
| CPU spikes | Ambiguous backtracking | Bound input, simplify pattern |
| Invalid timestamp | Calendar/timezone issue | Parse with datetime |
| Unexpected severity | Unit or threshold mismatch | Validate metric contract |
| Malformed UTF-8 | Incorrect source encoding | Reject and fix producer |
| Sensitive data exposure | Logging raw rejected line | Report only line number and category |
| Silent drops | Skip-on-error behavior | Fail closed or explicitly quarantine |

## 9. Production runbooks

**Log format drift:** halt automated ingestion, identify source version, update parser contract and test sanitized old/new fixtures before replay.

**Parser CPU saturation:** disable expensive pattern, cap input, inspect regex complexity, move to structured logging when possible.

**Incorrect alert severity:** validate metric units, sample freshness and thresholds against approved SLOs; do not auto-remediate.

**Data-quality incident:** preserve sanitized line numbers, count rejected records, correct upstream export and replay through change control.

**Rollback:** pin known-good parser and schema, compare deterministic output and monitor ingestion error rates.

## 10. Hands-on lab

[Chapter 047 — Regex-Based Operational Log Parser and SRE/DBRE Lab](labs/047-regex-operational-log-parser-sre-dbre-lab.md) includes complete source code, synthetic fixtures, automated tests, CLI, failure injection, troubleshooting and runbooks.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [re — Regular expression operations][doc-1]
2. Apache Kafka 4.1 — [Monitoring][doc-2]
3. PostgreSQL current — [The Cumulative Statistics System][doc-3]
4. Elastic — [Tune Elasticsearch for search speed][doc-4]
5. Python 3.12 — [datetime — Basic date and time types][doc-5]

### Additional reading for the chapter and lab

6. Redis — [INFO][doc-6]
7. Kubernetes — [Pod Lifecycle][doc-7]
8. Python 3.12 — [io — Core tools for working with streams][doc-8]
9. Python 3.12 — [Built-in Types][doc-9]
10. Python 3.12 — [math — Mathematical functions][doc-10]
11. Python 3.12 — [Built-in Exceptions][doc-11]
12. Python 3.12 — [unittest — Unit testing framework][doc-12]
13. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-13]
14. Python 3.12 — [venv — Creation of virtual environments][doc-14]
15. Python 3.12 — [py\_compile — Compile Python source files][doc-15]

[doc-1]: https://docs.python.org/3.12/library/re.html
[doc-2]: https://kafka.apache.org/41/operations/monitoring/
[doc-3]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-4]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-5]: https://docs.python.org/3.12/library/datetime.html
[doc-6]: https://redis.io/docs/latest/commands/info/
[doc-7]: https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/
[doc-8]: https://docs.python.org/3.12/library/io.html
[doc-9]: https://docs.python.org/3.12/library/stdtypes.html
[doc-10]: https://docs.python.org/3.12/library/math.html
[doc-11]: https://docs.python.org/3.12/library/exceptions.html
[doc-12]: https://docs.python.org/3.12/library/unittest.html
[doc-13]: https://docs.python.org/3.12/library/argparse.html
[doc-14]: https://docs.python.org/3.12/library/venv.html
[doc-15]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 046](046-python-command-line-arguments-argparse-operations.md) · [Part 5 directory](../README.md#part-5) · [Next · 048](048-python-dates-times-time-zones-scheduling-fundamentals.md)
