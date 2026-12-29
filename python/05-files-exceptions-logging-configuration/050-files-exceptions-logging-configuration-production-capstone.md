# Chapter 050 — Files, Exceptions, Logging and Configuration Production Capstone

## Convert a reading list

```python
import csv, json
rows = csv.DictReader(["book,pages", "Atlas,20", "Poems,15"])
print(json.dumps({row["book"]: int(row["pages"]) for row in rows}))
```

Expected output is `{"Atlas": 20, "Poems": 15}`.

Duplicate titles overwrite an earlier count. Detect duplicates and report the row before exporting.

DictReader uses the first row for field names when none are supplied. ([1][doc-1]) The dumps function serializes a Python object to JSON text. ([2][doc-2])

## Build an overdue report

Start with one decision. A book becomes overdue the day after its due date. Subtracting two dates gives a duration.

```python
from datetime import date

today = date(2024, 3, 1)
for title, text in [("Birds", "2024-02-28"), ("Poems", "2024-03-01")]:
    due = date.fromisoformat(text)
    if due < today:
        print(title, (today - due).days)
```

Expected output

```text
Birds 2
```

Change the report date to March 2. Both books should appear. Now [run the complete project](loan-report/README.md) with a real CSV file. It tracks copies by ID so two books can share a title.

The date.fromisoformat method parses supported ISO calendar dates. ([3][doc-3])

[Python reference · datetime](https://docs.python.org/3.12/library/datetime.html) · [Loan report project](loan-report/README.md)

[Course directory](../README.md) · [Next example](../06-advanced-python-typing-concurrency/051-advanced-python-type-hints-protocols-static-analysis.md)

## Optional engineering extension

**Part 05 final capstone | Python 3.10+ | 8–12 hours**

## Mission and acceptance criteria
Build an **offline** SRE/DBRE pipeline that reads synthetic inputs and writes a local report using lessons from Chapters 041–049: safe filesystem access, strict JSON serialization, exception classification and chaining, bounded retries, structured JSON logs, configuration validation, CLI contracts, and deterministic operational reporting. Complete the linked lab, run automated tests and demonstrate incident simulations. No live infrastructure or destructive operations.

## Architecture
```text
CLI arguments
   -> config.json -> bounded UTF-8 JSON parser -> strict configuration contract
   -> events.json -> bounded UTF-8 JSON parser -> read-only retry boundary
   -> typed PostgreSQL / Elasticsearch / Kafka metric validation
   -> deterministic severity summary -> canonical JSON + SHA-256 fingerprint
   -> temporary file + fsync + atomic os.replace -> report.json
   -> sanitized structured logging / error exit code
```

A successful replace operation is atomic, but crossing filesystems can fail. ([4][doc-4])

## 1. Operational data contract
Config v1 requires `schema_version`, `environment`, `max_attempts`, and `secret_ref`. Secret references are validated but **never included in the report**; only `secret_configured` is exposed. No secrets are resolved.

Each event requires `service`, `engine`, `metric`, `unit`, `value`, and a UTC timestamp. Unknown fields, wrong units, NaN/Infinity, negative metrics, invalid calendar dates, duplicate JSON keys and symlinks are rejected.

| Engine | Metric | Unit | Warning | Critical |
|---|---|---|---:|---:|
| PostgreSQL | replication_lag | seconds | 30 | 120 |
| Elasticsearch | search_latency | milliseconds | 200 | 500 |
| Kafka | consumer_lag | messages | 1,000 | 10,000 |

Thresholds are synthetic teaching examples, not approved production alert rules.

Kafka exposes consumer lag metrics for monitoring. ([5][doc-5]) PostgreSQL reports backend state and waits through pg_stat_activity. ([6][doc-6])

Invalid JSON can raise JSONDecodeError. ([2][doc-2]) Additional replicas may increase search throughput depending on available resources. ([7][doc-7])

## 2. Safe filesystem boundaries
The input reader caps each file at 64 KiB and accepts UTF-8 with or without an initial byte order mark. Use separate input and output paths. The lab refuses to replace an existing `report.json` that is also an input. Output is restricted to `report.json` in a trusted, existing directory. The writer creates a temporary file in the same directory, flushes and `fsync`s it, then calls `os.replace` for atomic replacement on a supported local filesystem.

**Security limitations:** This is an educational implementation for a private, trusted directory. It is not hardened against hostile multiuser path races, symlink swaps between validation and open, or cross-filesystem behavior. Directory fsync, cross-platform ACL hardening and durability guarantees beyond the file fsync are not implemented. Production code should use hardened dirfd/openat patterns where available and platform-specific ACLs.

Path objects represent filesystem paths. ([8][doc-8])

## 3. Exceptions and resilience
Use a small hierarchy: `OpsError`, `InputFailure`, `TransientFailure`, `PermanentFailure`. Only explicitly transient, **read-only** operations may be retried. The retry helper calculates capped exponential delays and stops after at most four attempts. Its default sleeper does nothing. Inject a recording function to check the delays without waiting. The current file reader does not translate ordinary filesystem failures into transient exceptions; it therefore **does not retry arbitrary I/O errors**. Real HTTP/DB clients need connect/read timeouts, overall deadlines, jitter, Retry-After support and retry budgets. A synchronous Python loop cannot forcibly interrupt a blocked network call.

Preserve exception causes with `raise ... from exc`, but return sanitized public error messages. Never emit secret-bearing config or raw rejected records in logs.

Exception is the base class for most application errors. ([9][doc-9])

## 4. Structured logging
Use `logging` and `JsonFormatter` with a fixed event vocabulary. The optional `RotatingFileHandler` uses a 32 KiB rollover threshold and two backups. Reconfiguration removes and closes the previous handlers owned by this lab. This capstone uses a `NullHandler` by default to avoid unexpected log writes. For production, supply a managed sink, correlation IDs, trace context, rotation retention, access controls and central ingestion.

RotatingFileHandler can rotate log files based on size. ([10][doc-10])

## 5. Deterministic reports
Canonical JSON uses sorted keys and compact separators. A SHA-256 digest supports change detection; it does **not** prove authenticity or replace a digital signature. Output status is in the report's `counts` object. CLI exit code 0 means processing succeeded, **not** that the synthetic datastores are healthy. Exit code 3 indicates a handled execution failure; `argparse` uses code 2 for invalid CLI syntax.

JSON canonicalization produces a deterministic representation. ([11][doc-11]) hashlib provides SHA-256 digests. ([12][doc-12])

## 6. SRE/DBRE use cases
- PostgreSQL replica lag pre-maintenance assessment.
- Elasticsearch query latency investigation.
- Kafka consumer lag trend snapshots.
- Read-only change-control evidence collection.
- CI schema validation and operational reporting.

## 7. Troubleshooting
| Symptom | Root cause | Action |
|---|---|---|
| Invalid JSON | Duplicate keys, truncation or NaN | Regenerate trusted export |
| Schema failure | Missing/unknown fields | Coordinate producer contract |
| Wrong severity | Incorrect metric unit | Verify source units and thresholds |
| Retry storm | Transient classification too broad | Disable retries, enforce budget |
| Report not written | Directory permissions | Check process identity and ACL |
| Sensitive output | Unsafe serialization | Contain artifact, rotate if exposed |
| Non-atomic output | Unsupported filesystem semantics | Use approved local filesystem |
| Stale telemetry | Export not refreshed | Check timestamp and producer freshness |

## 8. Production incident runbooks
**Schema drift:** stop scheduled ingestion, retain sanitized error category, pin compatible producer/consumer versions, replay synthetic and real approved fixtures.

**Transient service outage:** check timeout/deadline policy, reduce concurrency, use jitter and error budgets, avoid retries of mutations.

**Output integrity incident:** compare report fingerprints and source snapshots; do not assume a hash alone proves authenticity.

**Secret exposure:** revoke affected access, rotate exposed credentials and audit logging/reporting paths.

**Rollback:** disable scheduled invocation, restore known-good CLI and schema, rerun acceptance tests, verify output schema before resuming.

**Change approval:** the capstone is strictly read-only with respect to infrastructure; adding remediation requires separate explicit authorization and rollback design.

## 9. Capstone lab
[Chapter 050 — Integrated Production Operations SRE/DBRE Lab](labs/050-integrated-files-exceptions-logging-configuration-sre-dbre-capstone-lab.md) contains complete runnable code, synthetic fixtures, **65 unit tests**, incident simulations and a 100-point assessment. Test execution is a separate validation step; publication alone is not proof of a passing suite.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [csv — CSV File Reading and Writing][doc-1]
2. Python 3.12 — [json — JSON encoder and decoder][doc-2]
3. Python 3.12 — [datetime — Basic date and time types][doc-3]
4. Python 3.12 — [os — Miscellaneous operating system interfaces][doc-4]
5. Apache Kafka 4.1 — [Monitoring][doc-5]
6. PostgreSQL current — [The Cumulative Statistics System][doc-6]
7. Elastic — [Tune Elasticsearch for search speed][doc-7]
8. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-8]
9. Python 3.12 — [Built-in Exceptions][doc-9]
10. Python 3.12 — [logging.handlers — Logging handlers][doc-10]
11. RFC Editor — [RFC 8785: JSON Canonicalization Scheme (JCS)][doc-11]
12. Python 3.12 — [hashlib — Secure hashes and message digests][doc-12]

### Additional reading for the chapter and lab

13. Python 3.12 — [logging — Logging facility for Python][doc-13]
14. Python 3.12 — [tempfile — Generate temporary files and directories][doc-14]
15. Python 3.12 — [Simple statements][doc-15]
16. Python 3.12 — [time — Time access and conversions][doc-16]
17. Python 3.12 — [unittest — Unit testing framework][doc-17]
18. Python 3.12 — [Expressions][doc-18]
19. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-19]
20. Python 3.12 — [venv — Creation of virtual environments][doc-20]
21. Python 3.12 — [py\_compile — Compile Python source files][doc-21]

[doc-1]: https://docs.python.org/3.12/library/csv.html
[doc-2]: https://docs.python.org/3.12/library/json.html
[doc-3]: https://docs.python.org/3.12/library/datetime.html
[doc-4]: https://docs.python.org/3.12/library/os.html
[doc-5]: https://kafka.apache.org/41/operations/monitoring/
[doc-6]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-7]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-8]: https://docs.python.org/3.12/library/pathlib.html
[doc-9]: https://docs.python.org/3.12/library/exceptions.html
[doc-10]: https://docs.python.org/3.12/library/logging.handlers.html
[doc-11]: https://www.rfc-editor.org/rfc/rfc8785
[doc-12]: https://docs.python.org/3.12/library/hashlib.html
[doc-13]: https://docs.python.org/3.12/library/logging.html
[doc-14]: https://docs.python.org/3.12/library/tempfile.html
[doc-15]: https://docs.python.org/3.12/reference/simple_stmts.html
[doc-16]: https://docs.python.org/3.12/library/time.html
[doc-17]: https://docs.python.org/3.12/library/unittest.html
[doc-18]: https://docs.python.org/3.12/reference/expressions.html
[doc-19]: https://docs.python.org/3.12/library/argparse.html
[doc-20]: https://docs.python.org/3.12/library/venv.html
[doc-21]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 049](049-python-serialization-data-validation-configuration-integration.md) · [Part 5 directory](../README.md#part-5) · [Next · 051](../06-advanced-python-typing-concurrency/051-advanced-python-type-hints-protocols-static-analysis.md)
