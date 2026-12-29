# Chapter 044 — Python Logging, Structured Logs and Operational Observability

## Capture a log

```python
import io, logging
buffer = io.StringIO()
logger = logging.Logger("books")
logger.addHandler(logging.StreamHandler(buffer))
logger.warning("Missing page %d", 3)
print(buffer.getvalue().strip())
```

Expected output is `Missing page 3`.

Logging can target a stream. Change the minimum level to ERROR.

A stream handler writes log records to a stream. ([1][doc-1]) StringIO provides an in-memory text stream. ([2][doc-2])

## Keep progress messages out of the report

Someone may want to load the report as JSON. Use a separate stream for progress. Here a text buffer stands in for that stream so we can inspect it.

```python
import io
import logging

progress = io.StringIO()
logger = logging.getLogger("loan_demo")
logger.setLevel(logging.INFO)
logger.propagate = False
handler = logging.StreamHandler(progress)
logger.addHandler(handler)
try:
    logger.debug("Opening file")
    logger.info("Read %d loans", 3)
finally:
    logger.removeHandler(handler)
print(progress.getvalue().strip())
```

Expected output

```text
Read 3 loans
```

Change INFO to DEBUG to see both messages. The project sends progress to standard error and the report to standard output.

Repeated getLogger calls with the same name return the same logger. ([1][doc-1])

[Python reference · logging](https://docs.python.org/3.12/library/logging.html) · [Loan report project](loan-report/README.md)

[Course directory](../README.md) · [Next example](../05-files-exceptions-logging-configuration/045-python-configuration-management-environment-variables.md)

## Optional engineering extension

**Part 05 | Python 3.10+ | SRE/DBRE | 4–6 hours**

## Objectives
Build a structured logging pipeline with Python `logging`, JSON lines, validated event metadata, `contextvars` correlation IDs, secret redaction, rotating file handlers, deterministic tests and operational runbooks.

## 1. Logging architecture
A logger creates `LogRecord` objects. Levels filter events; handlers route them; formatters serialize them. Prefer a named logger with `propagate=False` when configuring a standalone application. Reconfiguration must close old handlers to avoid duplicate records and file-descriptor leaks.

```python
import logging
logger = logging.getLogger("sre.preflight")
logger.warning("synthetic replication lag threshold exceeded")
```

| Level | Meaning | Operational use |
|---|---|---|
| DEBUG | Developer diagnostics | Usually disabled in production |
| INFO | Expected state transitions | Startup, successful preflight |
| WARNING | Degraded but functioning | Elevated replica lag |
| ERROR | Failed operation | Search request failed |
| CRITICAL | Severe service failure | Broad outage |

Logger and handler levels can each filter log records. ([1][doc-1]) Log levels distinguish event severity. ([3][doc-3])

Log propagation can deliver records to handlers on ancestor loggers. ([1][doc-1])

## 2. JSON structured logging
A stable allowlisted schema is easier to query than free-form messages. This chapter emits timestamp, level, logger, event, service, status, correlation_id and message. A JSON formatter ensures each event is one parseable line. Reject unknown event types and services instead of accepting arbitrary untrusted `extra` fields.

```json
{"timestamp":"2026-10-17T12:00:00Z","level":"WARNING","logger":"sre_ch044","event":"probe_result","service":"postgresql","status":"warning","correlation_id":"incident_001","message":"synthetic lag exceeded threshold"}
```

The timestamp is illustrative. The formatter uses `time.gmtime` before writing the UTC marker `Z`. Adding `Z` to a local clock reading would mislabel the time.

## 3. Correlation IDs and context propagation
Use `contextvars.ContextVar` to carry request identity across asynchronous task contexts. Validate IDs (length and characters) and always reset the token in `finally`. Do not use PHI, credentials or user secrets as correlation IDs. Trace IDs and span IDs remain separate distributed tracing concepts.

ContextVar stores a value for the current context. ([4][doc-4])

## 4. Sensitive-data minimization
Prefer **never logging sensitive values**. The lab demonstrates basic redaction for assignments such as `password=...`, `token:...`, `secret=...` and `api_key=...`. Regex-based redaction is incomplete for encoded, nested or unusual secrets; it is not a production guarantee. Avoid raw SQL parameters, connection URLs, patient records, bearer tokens and unreviewed exception strings.

OWASP recommends keeping access tokens out of logs. ([5][doc-5])

## 5. Rotation and retention
`RotatingFileHandler` uses `maxBytes` as a rollover threshold. A single large record can exceed it. Use positive `maxBytes` and `backupCount` values for size-based rotation. The lab keeps up to two backups plus the active file by default. It is not multiprocess-safe when multiple processes rotate the same file. Prefer stdout with centralized collection in containers. Enforce least-privilege filesystem permissions, disk alerts and retention policies.

RotatingFileHandler can rotate log files based on size. ([6][doc-6])

## 6. Logs, metrics and traces
Logs explain events; metrics quantify behavior and SLOs; traces connect operations across components. Use correlation IDs to link signals, but do not replace metrics and tracing with logs alone.

## 7. SRE/DBRE use cases
- PostgreSQL: synthetic replication-lag warning and recovery event.
- Elasticsearch: synthetic search timeout and failure classification.
- Kafka: synthetic consumer-lag event and correlation ID.
- Redis: synthetic cache health events.

The executable lab is offline and never connects to these systems.

Kafka exposes consumer lag metrics for monitoring. ([7][doc-7]) Redis INFO can report memory and replication statistics. ([8][doc-8])

PostgreSQL reports backend state and waits through pg_stat_activity. ([9][doc-9])

## 8. Failure matrix

| Symptom | Root cause | Response |
|---|---|---|
| Missing logs | Level or handler mismatch | Inspect logger/handler levels |
| Duplicate events | Multiple installed handlers | Close and remove previous handlers |
| Unparseable lines | Mixed formatters | Use a single JSON schema |
| Credential leakage | Untrusted message payload | Contain, rotate, redact at source |
| Disk full | Rotation/retention misconfiguration | Cap files and ship centrally |
| Wrong request ID | Global mutable context | ContextVar set/reset |
| Time disagreement | Local time or clock skew | UTC with explicit offset |
| Rotation errors | Multiple writers or ACLs | Single writer or stdout |

## 9. Production runbooks

**Logging outage:** inspect disk space, permissions, logger levels and collection health; restore safe logging before changing infrastructure.

**Secret exposure:** restrict access to affected logs, coordinate credential rotation, preserve incident evidence and update data-minimization controls.

**High log volume:** inspect duplicate handlers and per-service cardinality, reduce DEBUG volume, retain actionable ERROR/WARNING events.

**Correlation incident:** test concurrent request scopes and context reset; verify tracing context propagation.

**Rollback:** restore last known-good formatter/schema, replay sanitized fixtures and validate downstream dashboards and alert queries.

Multiple handlers can send log records to different destinations. ([10][doc-10])

## 10. Lab and assessment
[Chapter 044 — Structured Logging and Correlation SRE/DBRE Lab](labs/044-structured-logging-correlation-sre-dbre-lab.md) contains complete executable modules, 40 unit tests, synthetic scenarios, failure injection, troubleshooting and acceptance checklist. **All 40 tests passed in the authoring Linux sandbox.**

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [logging — Logging facility for Python][doc-1]
2. Python 3.12 — [io — Core tools for working with streams][doc-2]
3. Python 3.12 — [Logging HOWTO][doc-3]
4. Python 3.12 — [contextvars — Context Variables][doc-4]
5. OWASP — [Logging - OWASP Cheat Sheet Series][doc-5]
6. Python 3.12 — [logging.handlers — Logging handlers][doc-6]
7. Apache Kafka 4.1 — [Monitoring][doc-7]
8. Redis — [INFO][doc-8]
9. PostgreSQL current — [The Cumulative Statistics System][doc-9]
10. Python 3.12 — [Logging Cookbook][doc-10]

### Additional reading for the chapter and lab

11. Python 3.12 — [json — JSON encoder and decoder][doc-11]
12. Python 3.12 — [time — Time access and conversions][doc-12]
13. Python 3.12 — [re — Regular expression operations][doc-13]
14. Elastic — [Stack monitoring][doc-14]
15. Python 3.12 — [unittest — Unit testing framework][doc-15]
16. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-16]
17. Python 3.12 — [sys — System-specific parameters and functions][doc-17]
18. Python 3.12 — [venv — Creation of virtual environments][doc-18]
19. Python 3.12 — [py\_compile — Compile Python source files][doc-19]

[doc-1]: https://docs.python.org/3.12/library/logging.html
[doc-2]: https://docs.python.org/3.12/library/io.html
[doc-3]: https://docs.python.org/3.12/howto/logging.html
[doc-4]: https://docs.python.org/3.12/library/contextvars.html
[doc-5]: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
[doc-6]: https://docs.python.org/3.12/library/logging.handlers.html
[doc-7]: https://kafka.apache.org/41/operations/monitoring/
[doc-8]: https://redis.io/docs/latest/commands/info/
[doc-9]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-10]: https://docs.python.org/3.12/howto/logging-cookbook.html
[doc-11]: https://docs.python.org/3.12/library/json.html
[doc-12]: https://docs.python.org/3.12/library/time.html
[doc-13]: https://docs.python.org/3.12/library/re.html
[doc-14]: https://www.elastic.co/docs/deploy-manage/monitor/stack-monitoring
[doc-15]: https://docs.python.org/3.12/library/unittest.html
[doc-16]: https://docs.python.org/3.12/library/argparse.html
[doc-17]: https://docs.python.org/3.12/library/sys.html
[doc-18]: https://docs.python.org/3.12/library/venv.html
[doc-19]: https://docs.python.org/3.12/library/py_compile.html

---

[Previous · 043](043-python-exceptions-custom-errors-resilient-failure-handling.md) · [Part 5 directory](../README.md#part-5) · [Next · 045](045-python-configuration-management-environment-variables.md)
