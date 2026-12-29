# Chapter 067 — Python Logging, Structured Diagnostics and Observability Testing

## Inspect diagnostics

```python
import logging, unittest
with unittest.TestCase().assertLogs("reader", level="WARNING") as captured:
    logging.getLogger("reader").warning("empty book")
print(captured.records[0].getMessage())
```

Expected output is `empty book`.

Check the severity as well as the message.

The assertLogs context captures matching log records at or above its configured level. ([1][doc-1]) Repeated getLogger calls with the same name return the same logger. ([2][doc-2])

## Test a useful log message

A warning should explain an empty list without including the reader’s name or titles. Capture the record and check its level and wording.

Save this block as `test_example.py`. Run `python -m pytest -q test_example.py` after the [one-time setup](reading-goal/README.md).

```python
import logging

def check(books):
    if not books:
        logging.getLogger("club").warning("No titles")

def test_empty_list(caplog):
    with caplog.at_level(logging.WARNING, logger="club"):
        check([])
    assert ("club", logging.WARNING, "No titles") in caplog.record_tuples
```

Expect one pass. Replace the empty list with a title. The warning disappears. Write a separate test for that case using `assert not caplog.records` in an isolated test. Avoid matching timestamps or console colors.

The caplog fixture captures log records. ([3][doc-3])

[Reference for this lesson](https://docs.pytest.org/en/stable/how-to/logging.html) · [Reading goal project](reading-goal/README.md)

[Course directory](../README.md) · [Next example](../07-testing-debugging-code-quality/068-python-static-analysis-linting-code-quality-automation.md)

## Optional engineering extension

**Part 07 — Testing, Debugging and Code Quality | Python 3.11+ | 8–10 hours**

## Learning objectives
Design secure structured JSON logs, logging handlers and propagation policies; carry correlation and trace context across async tasks and threads; prevent sensitive-data leaks; validate metric label cardinality and span semantics; and test SRE/DBRE observability end to end.

## 1. The three observability signals
Logs are discrete events; metrics are aggregated measurements and alert inputs; traces represent a request's operation sequence and duration. They complement each other: a critical Kafka consumer-lag alert should link to a request correlation ID, an error log, and a trace when available. This chapter implements **local test doubles**, not an OpenTelemetry exporter or production telemetry backend.

## 2. Structured JSON logging
Python's `logging` provides loggers, levels, filters, formatters and handlers. Use a single JSON object per line, consistent event names, UTC timestamps, stable severity and a small set of validated fields. Emit event codes rather than arbitrary exception text or untrusted payloads. The lab deliberately does **not** call `record.getMessage()`, because interpolated arguments can leak secrets.


### Logger propagation and handlers
A named logger normally propagates to its ancestors. Adding handlers to both the child and root can duplicate events. The lab creates a fresh non-propagating logger with one `StreamHandler`. In production, configure handlers centrally, prevent double emission, and use a `QueueHandler`/`QueueListener` for high-volume or latency-sensitive logging. Never share mutable handler state across tests.

QueueHandler sends log records to a queue. ([4][doc-4]) A stream handler writes log records to a stream. ([2][doc-2])

## 3. Redaction and data minimization
Do not log credentials, bearer tokens, cookies, SQL bind values, customer payloads or arbitrary exception messages. A key-name scrubber is defense-in-depth, **not** a complete secret detector. The safe approach is an allowlist of fields and event codes. Avoid logging raw request headers or free text; verify redaction with known canary secrets. Limit record sizes and retain logs only according to approved policies.

## 4. Correlation IDs and context propagation
`contextvars.ContextVar` supports request-scoped state across asynchronous tasks. Use `set()` tokens and `reset()` in `finally` to prevent context leaks. Context propagates to tasks created with `asyncio.create_task`, but **does not automatically propagate to arbitrary executor threads**: use `contextvars.copy_context().run` explicitly. `asyncio.to_thread` copies the current context for you. Trace IDs are 32 lowercase hex digits and span IDs 16 lowercase hex digits in the synthetic lab. Both must be nonzero. Use synthetic IDs only. A valid format cannot guarantee that an identifier contains no confidential data.

The create_task function schedules a coroutine to run as a task. ([5][doc-5]) ContextVar stores a value for the current context. ([6][doc-6])

## 5. Metrics engineering
The lab's in-memory `Metrics` records event counts and processing duration in nanoseconds. Production metrics should use counters, histograms and bounded label sets. Never label metrics with request IDs, user IDs or unbounded paths: this causes time-series cardinality explosions. Define stable units, exemplars where supported, recording rules and SLO-aligned alert thresholds.

## 6. Trace and span testing
A trace identifies a request; a span represents an operation. Tests should check trace/span identity, parent-child semantics when modeled, status and nonnegative duration. The lab emits a single synthetic `telemetry.process` span per request with a deterministic injected clock. This is not a full distributed tracing implementation. Production instrumentation should use an approved OpenTelemetry SDK and secure exporters, including sampling and collector backpressure controls.

An OpenTelemetry Collector pipeline receives, processes and exports telemetry. ([7][doc-7]) The tracing API defines how to create and end spans. ([8][doc-8])

## 7. SRE/DBRE architecture
```text
synthetic PostgreSQL / Elasticsearch / Kafka readings
   -> strict validation -> severity classification
   -> JSON log (UTC, event code, correlation/trace/span IDs)
   -> bounded metric labels + monotonic durations
   -> synthetic trace sink
   -> deterministic unittest acceptance gates
   -> incident simulations + runbooks
```

| Engine | Metric | Warning | Critical |
|---|---|---:|---:|
| PostgreSQL | replication_lag_seconds | 30 | 120 |
| Elasticsearch | search_latency_ms | 200 | 500 |
| Kafka | consumer_lag_messages | 1,000 | 10,000 |

Thresholds are synthetic and must not be mistaken for production SLOs.

Kafka exposes consumer lag metrics for monitoring. ([9][doc-9]) PostgreSQL reports backend state and waits through pg_stat_activity. ([10][doc-10])

Additional replicas may increase search throughput depending on available resources. ([11][doc-11])

## 8. Production reliability and failure modes
Logging must not block critical operations indefinitely; design queue bounds, drop accounting and failure handling. Ensure instrumentation errors do not silently corrupt business outcomes. Use UTC timestamps and monotonic clocks for elapsed time. Sample verbose events; keep audit logs reliable and appropriately access-controlled. Track dropped telemetry, collector saturation, exporter errors and log ingestion lag.

| Symptom | Root cause | Remediation |
|---|---|---|
| Duplicate logs | Multiple handlers/propagation | Centralize handler, disable duplicate propagation |
| Missing correlation | Context not propagated to thread | Use `copy_context()` or explicit injection |
| Leaked context | Missing token reset | Reset in `finally` |
| Sensitive value in logs | Free-text interpolation | Event allowlist, redaction tests, rotate exposed secrets |
| High metric cost | Unbounded labels | Restrict to engine and severity |
| Trace duration negative | Wall-clock measurement | Use monotonic clock |
| Missing spans | Instrumentation failure | Verify trace sink/exporter and sampling |
| High logging latency | Synchronous output or backpressure | Bounded queue, monitor drops |

RotatingFileHandler can rotate log files based on size. ([4][doc-4])

## 9. Production runbooks
**Log duplication incident:** compare handler trees and propagation, apply centralized configuration, validate counts.

**Sensitive log exposure:** restrict access immediately, identify affected sinks, rotate exposed credentials, apply retention policy and audit disclosure.

**Missing correlation:** inspect context boundaries, executor transitions and middleware, add propagation tests.

**Metric cardinality spike:** identify new labels, block unbounded dimensions, apply recording/retention remediation and verify dashboard costs.

**Trace loss:** inspect sampling, queue saturation, collector health and exporter credentials, restore last stable config.

**Rollback:** restore known-good instrumentation, rerun tests, verify alerts and record change approval.

## 10. Lab and assessment
[Chapter 067 — Structured Logging and Observability SRE/DBRE Lab](labs/067-structured-logging-observability-sre-dbre-lab.md) includes complete Python code, automated tests, failure injection, production runbooks and a 100-point assessment.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [unittest — Unit testing framework][doc-1]
2. Python 3.12 — [logging — Logging facility for Python][doc-2]
3. pytest — [How to manage logging][doc-3]
4. Python 3.12 — [logging.handlers — Logging handlers][doc-4]
5. Python 3.12 — [Coroutines and Tasks][doc-5]
6. Python 3.12 — [contextvars — Context Variables][doc-6]
7. OpenTelemetry — [Collector][doc-7]
8. OpenTelemetry — [Tracing API][doc-8]
9. Apache Kafka 4.1 — [Monitoring][doc-9]
10. PostgreSQL current — [The Cumulative Statistics System][doc-10]
11. Elastic — [Tune Elasticsearch for search speed][doc-11]

### Additional reading for the chapter and lab

12. Python 3.12 — [json — JSON encoder and decoder][doc-12]
13. Python 3.12 — [time — Time access and conversions][doc-13]
14. Python 3.12 — [logging — Logging facility for Python · logging.Handler.handleError][doc-14]
15. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-15]
16. GitHub — [Secure use reference - GitHub Docs][doc-16]

[doc-1]: https://docs.python.org/3.12/library/unittest.html
[doc-2]: https://docs.python.org/3.12/library/logging.html
[doc-3]: https://docs.pytest.org/en/stable/how-to/logging.html
[doc-4]: https://docs.python.org/3.12/library/logging.handlers.html
[doc-5]: https://docs.python.org/3.12/library/asyncio-task.html
[doc-6]: https://docs.python.org/3.12/library/contextvars.html
[doc-7]: https://opentelemetry.io/docs/collector/
[doc-8]: https://opentelemetry.io/docs/specs/otel/trace/api/
[doc-9]: https://kafka.apache.org/41/operations/monitoring/
[doc-10]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-11]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-12]: https://docs.python.org/3.12/library/json.html
[doc-13]: https://docs.python.org/3.12/library/time.html
[doc-14]: https://docs.python.org/3.12/library/logging.html#logging.Handler.handleError
[doc-15]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-16]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 066](066-python-debugging-profiling-diagnostics.md) · [Part 7 directory](../README.md#part-7) · [Next · 068](068-python-static-analysis-linting-code-quality-automation.md)
