# Chapter 108 — Python Production Observability, Tracing and Reliability Engineering

## Local exercise

Record start and finish events for a mock checkout. Match them by order ID and report a missing finish event.

## Find an unfinished checkout

```python
events = [(1, "start"), (2, "start"), (1, "finish")]
open_orders = set()
for order, event in events:
    if event == "start":
        open_orders.add(order)
    elif event == "finish":
        open_orders.remove(order)
print(sorted(open_orders))
```

Expected output

```text
[2]
```

Each finish removes the matching start. This model assumes ordered events and unique starts. Missing evidence could mean a delayed event or an unfinished checkout. Add a finish for order 2.

The remove method of a set raises KeyError for a missing member. ([1][doc-1]) The sorted function builds a new list. ([2][doc-2])

[Python reference · sets](https://docs.python.org/3.12/library/stdtypes.html#set-types-set-frozenset)

[Course directory](../README.md) · [Extended lab](labs/108-production-observability-tracing-reliability-sre-dbre-lab.md) · [Next example](109-python-resilience-engineering-fault-injection-chaos-testing.md)

## Optional engineering extension

**Part 11 — Production Security and Performance | Chapter 108/120 | Python 3.11+**

[Complete SRE/DBRE lab](labs/108-production-observability-tracing-reliability-sre-dbre-lab.md) · [Executable offline project](labs/108/README.md)

## Objectives

Instrument Python services using OpenTelemetry (OTel) traces, structured logs and Prometheus-compatible metrics; reason about distributed trace context, RED/USE signals, SLIs/SLOs, error budgets and multi-window burn-rate alerts; correlate incidents across PostgreSQL, Elasticsearch, MongoDB, Kafka and Kubernetes. Implement safe, testable offline telemetry calculations.

## Reference architecture

```text
Python API / worker / CronJob / Kafka consumer
  |              |                |
  | OTel SDK     | JSON logs      | Prometheus metrics
  v              v                v
OTLP -> OTel Collector -> traces backend
         |               logs backend
         +-------------> metrics backend / Prometheus
                           |
                 recording rules + SLI/SLO alerts
                           |
             dashboards -> incident timeline -> runbooks
                           |
         trace_id / span_id + service + deploy version
```

Keep collection separate from export, control sampling, batch queues, retry budgets, cardinality, privacy and telemetry cost. Collector outages must not block critical business requests; instrument exporter backpressure and dropped telemetry.

The Python SDK can export data using OTLP. ([3][doc-3])

## 1. Observability versus monitoring

Monitoring tests known conditions; observability enables investigating unknown failure modes from external signals. Logs explain discrete events, metrics aggregate trends and traces reveal request paths. Correlate them using stable service identity, deployment version, trace IDs, time windows and resource attributes. Beware clock skew, sampling gaps, missing propagation and asynchronous boundaries.

OpenTelemetry distinguishes metrics, traces and logs. ([4][doc-4])

## 2. OpenTelemetry instrumentation

Use reviewed `opentelemetry-api`, `opentelemetry-sdk`, OTLP exporter and instrumentations compatible with your Python/framework versions. Set `service.name`, environment and deployment attributes through OTel resource configuration. Initialize `TracerProvider`, a batch span processor and OTLP exporter; use context managers for spans, set semantic attributes carefully and record exceptions without exposing payloads. Prefer W3C `traceparent` and `tracestate` propagation across HTTP; propagate explicit context through queues/jobs with trust and privacy checks.

```python
# Illustrative production integration (dependencies not included in offline lab)
from opentelemetry import trace
tracer = trace.get_tracer("platform.python")
with tracer.start_as_current_span("postgres.query") as span:
    span.set_attribute("db.system.name", "postgresql")
    # invoke a real, separately approved DB operation here
```

Avoid high-cardinality attributes such as raw patient IDs, emails, SQL literals or tokens. Verify semantic convention version and instrumentation behavior before production adoption.

A tracer obtained from the API alone may produce non-recording spans. Configure an SDK provider and a processor or exporter to collect telemetry. The executable span snippet sets a database attribute only. It issues no query. The offline lab uses separate synthetic records.

OpenTelemetry defines standard attributes for database spans. ([5][doc-5]) A trace consists of spans describing related operations. ([6][doc-6])

A tracer creates spans for instrumented operations. ([7][doc-7])

## 3. Distributed tracing design

A trace is a directed parent/child span graph with trace ID, span ID, timing, status and resource identity. Cross-service propagation must retain valid IDs and context, but trust incoming baggage only after validation. Distinguish server spans, client spans, messaging producer/consumer spans and span links for batch/fanout. Head sampling is cheaper; tail sampling may retain errors/slow requests but requires collector state, capacity and correct routing. Missing spans do not prove a request did not occur.

A W3C trace ID has 32 lowercase hexadecimal characters and a span ID has 16. Neither may be all zeros. The lab expects one complete tree per trace with one root. Real traces may omit a parent due to sampling, cross-service boundaries or delayed export. Investigate collection gaps before assuming the application failed. The two lab status labels simplify OpenTelemetry, which also has an unset status.

The tracing API defines how to create and end spans. ([8][doc-8]) The traceparent header carries distributed trace context. ([9][doc-9])

## 4. Structured logging

Emit consistent JSON fields: UTC timestamp, severity, service, environment, version, request/trace/span IDs, operation, outcome and bounded error classification. Apply schema validation, redaction, retention, access control and sampling. Never log credentials, auth headers, patient information or raw query parameters. Avoid duplicate stack traces and unbounded payloads. A substring key redactor is a teaching device, not sufficient production DLP.

Use fixed message templates and allowlisted scalar fields. The lab masks some keys and validates a trace ID when present. It cannot detect secrets inside an arbitrary message or an unrelated field.

A log record can include trace and span identifiers. ([10][doc-10]) OWASP recommends keeping access tokens out of logs. ([11][doc-11])

## 5. Prometheus metrics and cardinality

Use counters for requests/errors, histograms for latency/size, gauges for inflight/queue depth and appropriate process/runtime metrics. Histograms support aggregatable latency estimates when buckets and labels align. Avoid per-user, per-query, per-trace or request-ID labels; label cardinality grows multiplicatively and can overload Prometheus.

Illustrative PromQL:
Run these as three separate queries. The examples assume a classic histogram and a request counter with a consistently emitted error series.

**Requests per second**

```promql
sum(rate(http_server_requests_total{service="api"}[5m]))
```

**Error fraction for positive traffic**

```promql
sum(rate(http_server_requests_total{service="api",outcome="error"}[5m]))
/
(sum(rate(http_server_requests_total{service="api"}[5m])) > 0)
```

The comparison filters out zero traffic. A missing numerator also yields no result. Confirm whether the series is initialized before interpreting missing data.

**Fleet p99 in seconds**

```promql
histogram_quantile(0.99, sum by (le) (rate(http_server_request_duration_seconds_bucket{service="api"}[5m])))
```

Metric names and labels depend on instrumentation; validate numerator/denominator populations, histogram conventions and missing series. Do not average pod-level p99 values into fleet p99.

PromQL rate calculates the average per-second increase of a counter. ([12][doc-12]) A Prometheus counter increases or resets. ([13][doc-13])

Prometheus recommends including units in metric names. ([14][doc-14]) Histogram quantiles can be calculated from bucket counts. ([15][doc-15])

PromQL sum aggregates sample values. ([16][doc-16])

## 6. RED and USE

**RED** (request-driven): Rate, Errors, Duration. Measure throughput, error ratio and latency distribution for each critical request class.

**USE** (resource-driven): Utilization, Saturation, Errors. For CPU, disk, network, worker pools and database connections, track capacity usage, queue/wait and failures. CPU saturation may show up as cgroup throttling; storage saturation as queue depth and latency; PostgreSQL pool saturation as acquisition wait.

The RED method examines request rate, errors and duration. ([17][doc-17]) The USE method examines utilization, saturation and errors for each resource. ([18][doc-18])

## 7. SLI, SLO and error budget mathematics

Availability SLI = good events / eligible events. Define good and eligible precisely, exclude only agreed classes, and avoid sampling bias. An SLO target of 99.9% over a 30-day window permits 0.1% bad eligible events. For 1,000,000 eligible requests, the nominal budget is 1,000 failures; this is a ratio budget, not a guarantee of continuous uptime.

Error-budget burn rate compares observed bad-event fraction with allowed bad-event fraction. Multi-window multi-burn-rate alerts use both a short and a longer window to distinguish persistent, actionable breaches from transient spikes. Choose thresholds and windows based on SLO period, traffic, paging policy and organization practice; 14.4x is an **illustrative** fast-burn threshold, not universal. When there is no traffic, mark SLI/burn rate unknown or insufficient data rather than treating it as 100% success.

The lab assumes that both windows end together and the shorter one is contained in the longer one. For the same traffic, neither successes nor failures in the smaller window can exceed those in the larger one. The 14.4× threshold is one example. The simple page decision is separate from the two-window calculation and sends no notification.

Multiple alert windows can help detect both fast and slow budget consumption. ([19][doc-19]) An event-based indicator can divide good events by total events. ([20][doc-20])

## 8. Reliability incident correlation

Correlate trace spans and RED changes with USE saturation and recent deploys. For PostgreSQL, examine pool wait, query plans, locks, WAL/storage I/O and replication; for Elasticsearch, shard fanout, search rejections, oversized queries and disk latency; for MongoDB, connection wait, slow queries and WiredTiger; for Kafka, consumer lag, broker request latency and rebalance; for Kubernetes, CPU throttling, OOMs, restarts and node pressure. ()

Use a timeline: first symptom → request class → trace correlation → resource pressure → recent change → rollback/mitigation → recovery evidence. Do not infer causation from mere metric correlation.

Kafka exposes consumer lag metrics for monitoring. ([21][doc-21]) An incident commander coordinates the response. ([22][doc-22])

## 9. SLO-driven incident response

Define alert severity, ownership, service dependencies, dashboards, on-call escalation and rollback criteria. Page for user-impacting sustained burn, not every raw resource threshold. During telemetry outages, preserve last known complete evidence and explicitly flag unknown coverage. Audit dashboard and alert rule changes.

## 10. Production runbooks

**OTel Collector outage:** check receiver/exporter queue, dropped spans, retry pressure, network/auth/TLS and backend capacity; protect app traffic and restore telemetry safely.

**Trace gap:** inspect propagation headers, instrumentation, sampling policy, async queue context and clock skew.

**Cardinality explosion:** identify unbounded labels, block offending release, apply safe relabeling and restore storage capacity.

**SLO burn:** verify eligibility/error classification, correlate traces with recent deploy and downstream USE, mitigate, canary and verify burn recovery.

**PostgreSQL/Elasticsearch latency:** isolate client queue time from server processing and storage saturation before tuning pool sizes or retry rates. ()

**Missing logs:** validate sink, retention, permissions and redaction; do not disable sensitive-data controls.

Google’s four golden signals are latency, traffic, errors and saturation. ([23][doc-23])

## 11. Hands-on project

The [full lab](labs/108-production-observability-tracing-reliability-sre-dbre-lab.md) and [offline Python project](labs/108/README.md) implement trace-graph validation, synthetic RED/USE, p95/p99 interpolation, structured-log field redaction, SLI/SLO and error budgets, short/long burn calculations, coverage-aware incident classification, tests and guided incidents.

**Validation boundary:** The project does not install OpenTelemetry, export OTLP, serve Prometheus metrics, collect live traces, query production databases or create real alerts. Published test code and lab instructions require independent execution, CI and live staging integration validation.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Built-in Types][doc-1]
2. Python 3.12 — [Built-in Functions][doc-2]
3. OpenTelemetry — [Exporters][doc-3]
4. OpenTelemetry — [Signals][doc-4]
5. OpenTelemetry — [Semantic conventions for database client spans][doc-5]
6. OpenTelemetry — [Traces][doc-6]
7. OpenTelemetry — [Instrumentation][doc-7]
8. OpenTelemetry — [Tracing API][doc-8]
9. W3C — [Trace Context][doc-9]
10. OpenTelemetry — [Logs Data Model][doc-10]
11. OWASP — [Logging - OWASP Cheat Sheet Series][doc-11]
12. Prometheus — [Query functions][doc-12]
13. Prometheus — [Metric types][doc-13]
14. Prometheus — [Metric and label naming][doc-14]
15. Prometheus — [Histograms and summaries][doc-15]
16. Prometheus — [Operators][doc-16]
17. Grafana Labs — [The RED Method: How to Instrument Your Services][doc-17]
18. Brendan Gregg — [The USE Method][doc-18]
19. Google SRE — [Google SRE - Prometheus Alerting: Turn SLOs into Alerts][doc-19]
20. Google SRE — [Google SRE - Continuous Improvement To Get Reliability][doc-20]
21. Apache Kafka 4.1 — [Monitoring][doc-21]
22. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-22]
23. Google SRE — [Google SRE: SRE Responsibilities and Management Frameworks][doc-23]

### Additional reading for the chapter and lab

24. Python 3.12 — [contextvars — Context Variables][doc-24]
25. Python 3.12 — [logging — Logging facility for Python][doc-25]
26. OpenTelemetry — [Handling sensitive data][doc-26]
27. Python 3.12 — [decimal — Decimal fixed-point and floating-point arithmetic][doc-27]
28. Prometheus — [Alertmanager][doc-28]
29. Elastic — [Thread pool settings][doc-29]
30. MongoDB — [Connection Pools - PyMongo Driver - MongoDB Docs][doc-30]
31. Kubernetes — [The Kubernetes API][doc-31]
32. Google SRE — [Google SRE - Error Budget Policy for Service Reliability][doc-32]
33. PostgreSQL current — [PostgreSQL: Documentation: 19: F.34. pg\_stat\_statements — track statistics of SQL planning and execution][doc-33]
34. Python 3.12 — [unittest — Unit testing framework][doc-34]
35. Python 3.12 — [venv — Creation of virtual environments][doc-35]
36. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-36]
37. GitHub — [Secure use reference - GitHub Docs][doc-37]
38. Python 3.12 — [Built-in Types · set-types-set-frozenset][doc-38]

[doc-1]: https://docs.python.org/3.12/library/stdtypes.html
[doc-2]: https://docs.python.org/3.12/library/functions.html
[doc-3]: https://opentelemetry.io/docs/languages/python/exporters/
[doc-4]: https://opentelemetry.io/docs/concepts/signals/
[doc-5]: https://opentelemetry.io/docs/specs/semconv/db/database-spans/
[doc-6]: https://opentelemetry.io/docs/concepts/signals/traces/
[doc-7]: https://opentelemetry.io/docs/languages/python/instrumentation/
[doc-8]: https://opentelemetry.io/docs/specs/otel/trace/api/
[doc-9]: https://www.w3.org/TR/trace-context/
[doc-10]: https://opentelemetry.io/docs/specs/otel/logs/data-model/
[doc-11]: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
[doc-12]: https://prometheus.io/docs/prometheus/latest/querying/functions/
[doc-13]: https://prometheus.io/docs/concepts/metric_types/
[doc-14]: https://prometheus.io/docs/practices/naming/
[doc-15]: https://prometheus.io/docs/practices/histograms/
[doc-16]: https://prometheus.io/docs/prometheus/latest/querying/operators/
[doc-17]: https://grafana.com/blog/the-red-method-how-to-instrument-your-services/
[doc-18]: https://www.brendangregg.com/usemethod.html
[doc-19]: https://sre.google/workbook/alerting-on-slos/
[doc-20]: https://sre.google/workbook/implementing-slos/
[doc-21]: https://kafka.apache.org/41/operations/monitoring/
[doc-22]: https://sre.google/sre-book/managing-incidents/
[doc-23]: https://sre.google/sre-book/monitoring-distributed-systems/
[doc-24]: https://docs.python.org/3.12/library/contextvars.html
[doc-25]: https://docs.python.org/3.12/library/logging.html
[doc-26]: https://opentelemetry.io/docs/security/handling-sensitive-data/
[doc-27]: https://docs.python.org/3.12/library/decimal.html
[doc-28]: https://prometheus.io/docs/alerting/latest/alertmanager/
[doc-29]: https://www.elastic.co/docs/reference/elasticsearch/configuration-reference/thread-pool-settings
[doc-30]: https://www.mongodb.com/docs/languages/python/pymongo-driver/current/connect/connection-options/connection-pools/
[doc-31]: https://kubernetes.io/docs/concepts/overview/kubernetes-api/
[doc-32]: https://sre.google/workbook/error-budget-policy/
[doc-33]: https://www.postgresql.org/docs/current/pgstatstatements.html
[doc-34]: https://docs.python.org/3.12/library/unittest.html
[doc-35]: https://docs.python.org/3.12/library/venv.html
[doc-36]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-37]: https://docs.github.com/en/actions/reference/security/secure-use
[doc-38]: https://docs.python.org/3.12/library/stdtypes.html#set-types-set-frozenset

---

[Previous · 107](107-python-high-performance-concurrency-async-parallel-processing.md) · [Part 11 directory](../README.md#part-11) · [Next · 109](109-python-resilience-engineering-fault-injection-chaos-testing.md)
