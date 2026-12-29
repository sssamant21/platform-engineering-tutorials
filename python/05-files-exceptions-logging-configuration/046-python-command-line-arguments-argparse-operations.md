# Chapter 046 — Python Command-Line Arguments and argparse for Operations

## Offer a switch

```python
import argparse
p = argparse.ArgumentParser()
p.add_argument("--reverse", action="store_true")
print(sorted([2, 1, 3], reverse=p.parse_args(["--reverse"]).reverse))
```

Expected output is `[3, 2, 1]`.

Pass an empty list to see the default ordering.

A store_true option sets a Boolean flag without consuming a value. ([1][doc-1]) The sorted function builds a new list. ([2][doc-2])

## Accept a filename and a date

A positional argument identifies the file. A named option makes the meaning of the date visible.

```python
import argparse

parser = argparse.ArgumentParser()
parser.add_argument("file")
parser.add_argument("--as-of", required=True)
args = parser.parse_args(["loans.csv", "--as-of", "2024-03-01"])
print(args.file, args.as_of)
```

Expected output

```text
loans.csv 2024-03-01
```

The hyphen becomes an underscore in `args.as_of`. Remove the date option and its value to see the usage error. In a script, `parse_args()` reads the actual command line.

ArgumentParser parses command-line arguments with parse_args. ([1][doc-1])

[Python reference · argparse](https://docs.python.org/3.12/library/argparse.html) · [Loan report project](loan-report/README.md)

[Course directory](../README.md) · [Next example](../05-files-exceptions-logging-configuration/047-python-regular-expressions-operational-text-parsing.md)

## Optional engineering extension

**Part 05 — Files, Exceptions, Logging and Configuration | Python 3.10+ | 5–7 hours**

## Learning outcomes
Build production-style SRE/DBRE command-line tools using `argparse`, typed options, subcommands, strict input validation, machine-readable JSON/CSV output, predictable exit codes, read-only dry-run behavior and automated acceptance tests.

## Architecture
```text
operator/CI -> argparse -> strict local JSON inventory -> validated records
 -> synthetic datastore severity classifier -> validate/check/plan
 -> JSON or CSV stdout + deterministic exit status
```

The chapter uses synthetic PostgreSQL replication lag, Elasticsearch query latency and Kafka consumer lag. No credentials, cloud calls or infrastructure changes.

Kafka exposes consumer lag metrics for monitoring. ([3][doc-3]) PostgreSQL reports backend state and waits through pg_stat_activity. ([4][doc-4])

Additional replicas may increase search throughput depending on available resources. ([5][doc-5])

## 1. CLI contracts
A CLI is an API for humans and automation. Treat option names, help, subcommand semantics, stdout/stderr, exit status and output schema as versioned contracts. Use `ArgumentParser` and `add_subparsers(required=True)`. Global flags appear before subcommands; command-specific flags appear afterward.

```python
import argparse
parser=argparse.ArgumentParser(prog="sre-cli")
parser.add_argument("--inventory", required=True)
sub=parser.add_subparsers(dest="command", required=True)
sub.add_parser("validate")
sub.add_parser("check")
sub.add_parser("plan")
```

The lab supports:
- `validate`: validate a local fixture, report record count.
- `check`: classify metrics, optionally filter by datastore engine.
- `plan`: output advisory recommendations **without executing changes**.

The add_argument method defines how an argument is parsed. ([1][doc-1])

## 2. Input validation
JSON parsing should reject duplicate keys and nonfinite numbers. Validate expected fields, value types, service names, record counts and size limits. Avoid treating boolean as a number: `isinstance(True,int)` is true in Python. Limit input to 1 MiB and 1,000 records. Reject symlinks and malformed UTF-8. This lab assumes a trusted local directory, not a hostile multiuser filesystem.

## 3. Synthetic thresholds
| Engine | Unit | Warning | Critical |
|---|---|---:|---:|
| PostgreSQL | replication lag seconds | 30 | 120 |
| Elasticsearch | query latency milliseconds | 200 | 500 |
| Kafka | consumer lag messages | 1,000 | 10,000 |

These are **teaching thresholds**, not production alerting recommendations.

## 4. Exit codes
| Code | Meaning |
|---|---|
| 0 | healthy or valid input |
| 1 | warning |
| 2 | critical |
| 3 | invalid inventory / I/O failure |

**Design caveat:** standard `argparse` also exits with 2 for command-line usage errors, so code 2 is ambiguous. This lab exposes that limitation intentionally. In production, reserve distinct codes (for example 64 for usage errors using a custom parser) or place health status in a structured result and reserve exit codes for execution success/failure. CI consumers must inspect stderr and the output schema rather than assuming code 2 always means critical health.

## 5. Output contracts
`validate` returns JSON with `valid` and `records`. The JSON for `check` and `plan` contains `total`, severity `counts` and sorted `results`. The plan adds `advisory`. All three JSON outputs include `schema_version` and `dry_run`. Only `check` supports `--format csv`. The other commands reject that option with a usage error to avoid dropping information. Spell out option names in the lab. Write intended output to stdout and errors to stderr. Restrict service names to alphanumeric/dash/underscore to reduce spreadsheet formula injection; broader CSV exporters need explicit cell escaping.

Spreadsheet software can interpret CSV cells as formulas. ([6][doc-6])

## 6. Safety and idempotency
All three commands are read-only. A `plan` operation produces advice only. Do not introduce an `--execute` switch that silently turns inspection into deletion, failover or restarts. Future mutation tools require separate approval, RBAC, target confirmation, idempotency, auditing and rollback.

## 7. Troubleshooting
| Symptom | Cause | Response |
|---|---|---|
| Unrecognized arguments | Global option placed after subcommand | Move it before the command |
| Exit code 2 | Usage error or critical metric | Inspect stderr and JSON; fix ambiguous contract |
| Invalid JSON | Truncated file or duplicate keys | Re-export and validate |
| Wrong severity | Unit mismatch | Verify source metric and thresholds |
| CSV parser failure | Changed schema | Version and regression-test output |
| Access denied | Permissions/ACL | Inspect process identity and parent directory |
| Automation false positive | Synthetic thresholds used in production | Calibrate against SLOs |
| Unexpected writes | Unreviewed feature | Disable and audit command implementation |

By default, invalid command-line arguments cause the parser to exit with status 2. ([1][doc-1])

## 8. Production runbooks
**Invalid inventory:** halt automation, preserve sanitized metadata, correct export schema and replay known-good fixtures.

**Critical classification:** corroborate with authoritative telemetry, check freshness and user impact, escalate per SLO policy; do not auto-remediate.

**CLI compatibility incident:** pin previous CLI version, compare JSON schema and exit codes, run contract tests before resuming CI jobs.

**Security review:** prohibit secret-bearing command-line flags, validate filesystem access and audit imports/dependencies.

## 9. Lab and assessment
[Chapter 046 — Production-Style SRE/DBRE argparse CLI Lab](labs/046-production-style-sre-dbre-argparse-cli-lab.md) contains executable source, a synthetic fixture, unit tests, failure injection, runbooks and a 100-point assessment. An authoring implementation passed 50 unit tests in Linux; learners must run the published lab independently.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-1]
2. Python 3.12 — [Built-in Functions][doc-2]
3. Apache Kafka 4.1 — [Monitoring][doc-3]
4. PostgreSQL current — [The Cumulative Statistics System][doc-4]
5. Elastic — [Tune Elasticsearch for search speed][doc-5]
6. OWASP — [CSV Injection][doc-6]

### Additional reading for the chapter and lab

7. Python 3.12 — [json — JSON encoder and decoder][doc-7]
8. Python 3.12 — [Built-in Types][doc-8]
9. Python 3.12 — [sys — System-specific parameters and functions][doc-9]
10. Python 3.12 — [csv — CSV File Reading and Writing][doc-10]
11. Python 3.12 — [Built-in Exceptions][doc-11]
12. Python 3.12 — [unittest — Unit testing framework][doc-12]
13. Python 3.12 — [venv — Creation of virtual environments][doc-13]
14. Python 3.12 — [py\_compile — Compile Python source files][doc-14]

[doc-1]: https://docs.python.org/3.12/library/argparse.html
[doc-2]: https://docs.python.org/3.12/library/functions.html
[doc-3]: https://kafka.apache.org/41/operations/monitoring/
[doc-4]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-5]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-6]: https://owasp.org/www-community/attacks/CSV_Injection
[doc-7]: https://docs.python.org/3.12/library/json.html
[doc-8]: https://docs.python.org/3.12/library/stdtypes.html
[doc-9]: https://docs.python.org/3.12/library/sys.html
[doc-10]: https://docs.python.org/3.12/library/csv.html
[doc-11]: https://docs.python.org/3.12/library/exceptions.html
[doc-12]: https://docs.python.org/3.12/library/unittest.html
[doc-13]: https://docs.python.org/3.12/library/venv.html
[doc-14]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 045](045-python-configuration-management-environment-variables.md) · [Part 5 directory](../README.md#part-5) · [Next · 047](047-python-regular-expressions-operational-text-parsing.md)
