# Chapter 115 — Enterprise Python Observability, SLOs, Incident Response and Reliability Operations

## Local exercise

Measure reservation success over 100 fake attempts. Report 98% for two failures and list only the failure categories.

## Measure successful reservations

```python
from collections import Counter

outcomes = ["ok"] * 98 + ["no copies", "timeout"]
counts = Counter(outcomes)
if outcomes:
    print(f"{counts['ok'] / len(outcomes):.0%}")
    print(sorted(set(counts) - {"ok"}))
else:
    print("No attempts")
```

Expected output

```text
98%
['no copies', 'timeout']
```

The denominator includes every attempt. No copies is a valid business outcome and a timeout may need investigation. Decide which categories belong in a service reliability measure. Try an empty list.

Counter stores elements as keys and their counts as values. ([1][doc-1])

[Python reference · collections](https://docs.python.org/3.12/library/collections.html) · [Community library](community-library/README.md)

[Course directory](../README.md) · [Extended lab](labs/115-enterprise-observability-slo-incident-response-sre-dbre-lab.md) · [Next example](116-enterprise-python-security-compliance-disaster-recovery-operations.md)

## Optional engineering extension

**Part 12 — Enterprise Capstone Projects | Chapter 115/120 | Python 3.11+**

[Complete SRE/DBRE lab](labs/115-enterprise-observability-slo-incident-response-sre-dbre-lab.md) · [Executable offline project](labs/115/README.md)

## Outcomes

Design production telemetry for Python APIs, workers and CDC pipelines spanning Kubernetes, PostgreSQL, Elasticsearch/OpenSearch, MongoDB, Redis, Kafka and Snowflake. Implement OpenTelemetry traces, Prometheus metrics, structured logs, RED/USE, SLI/SLO and error-budget governance, multiwindow burn-rate alerts, incident correlation, on-call escalation, postmortems and runbooks. Validate principles with a deterministic offline Python simulator.

## Architecture

```text
HTTP API -> PostgreSQL / Redis / Elasticsearch
   |                    |
Kafka producer -> consumer workers -> MongoDB / Snowflake
   |                    |
 OTel SDK spans + W3C trace context + safe structured logs
   |                    |
 OTLP -> Collector -> trace backend / log backend
                    -> Prometheus scrape/remote write
   |
Grafana dashboards -> SLO/burn-rate alerts -> on-call
   |
incident timeline -> mitigation -> rollback -> postmortem
```

Use explicit resource attributes (service.name, deployment.environment.name, service.version), propagate context over HTTP and Kafka headers, and link asynchronous batch spans to source events. Treat tracing, metrics and logs as complementary evidence; missing telemetry is unknown, not healthy.

The deployment environment can be recorded as a resource attribute. ([2][doc-2]) Grafana dashboards group visualizations into panels. ([3][doc-3])

## 1. OpenTelemetry implementation

Instrument Python HTTP server/client, DB drivers and Kafka with supported OpenTelemetry SDK/instrumentation versions. Configure exporters to an OTel Collector using OTLP/gRPC or HTTP, with TLS, bounded queues, sampling and resource controls. Use W3C traceparent/tracestate where supported, preserve baggage only for approved low-risk fields and avoid PHI/PII, secrets or full SQL literals in span attributes. Monitor exporter failures and dropped spans. Use trace IDs to pivot from API 5xx to PostgreSQL pool wait, Elasticsearch search, MongoDB election, Redis miss and Kafka lag.

**Offline distinction:** The bundled `validate_trace` verifies a synthetic span graph. It does not install OTel, export spans, or verify live propagation.

An OpenTelemetry Collector pipeline receives, processes and exports telemetry. ([4][doc-4])

## 2. Structured logging

Use JSON logs with timestamp, severity, service, environment, trace/span IDs, error class, retryable flag and operation. Avoid raw request bodies, credentials, patient identifiers, bearer tokens, high-cardinality labels and uncontrolled exception details. Set retention, RBAC, integrity and incident evidence preservation. The offline redactor allows a few fixed field and value pairs. It assumes trusted field names. In production, real privacy controls require schema-aware filtering and testing.

OWASP recommends keeping access tokens out of logs. ([5][doc-5])

## 3. Prometheus and RED/USE

RED for services: **Rate** (requests/second), **Errors** (eligible failure ratio) and **Duration** (histogram distributions, not average alone). USE for resources: **Utilization**, **Saturation** and **Errors**. Instrument `http_server_request_duration_seconds_bucket`, request totals, pool acquisition wait, PostgreSQL locks, Elasticsearch threadpool rejections, MongoDB connection checkout, Redis evictions, Kafka consumer lag and event age, Snowflake load latency and Kubernetes CPU throttling. Use bounded label cardinality; never label with request IDs, patient IDs or SQL strings. ()

Run each expression separately. These examples assume a classic histogram, a status label and a service label. Inspect your exported series before using them.

Requests per second

```promql
sum(rate(http_server_request_duration_seconds_count{service_name="python-api"}[5m]))
```

Fraction of requests returning 5xx responses

```promql
sum(rate(http_server_request_duration_seconds_count{service_name="python-api",http_response_status_code=~"5.."}[5m]))
/
(sum(rate(http_server_request_duration_seconds_count{service_name="python-api"}[5m])) > 0)
```

The comparison filters out a zero denominator and preserves a positive rate. For example, 0.02 failures per second divided by 0.1 requests per second is 20%. A missing 5xx series can also produce no result. Check instrumentation and target health before treating an absent series as zero errors.

Estimated p99 in seconds

```promql
histogram_quantile(0.99, sum by (le) (rate(http_server_request_duration_seconds_bucket{service_name="python-api"}[5m])))
```

PromQL rate calculates the average per-second increase of a counter. ([6][doc-6]) Kafka exposes consumer lag metrics for monitoring. ([7][doc-7])

Histogram quantiles can be calculated from bucket counts. ([8][doc-8]) PromQL sum aggregates sample values. ([9][doc-9])

## 4. SLI/SLO and error budgets

Define service ownership, eligible events, measurement windows, target, exclusions and no-traffic policy. Availability SLI = successful eligible requests / total eligible requests. For a 99.9% SLO, the allowed bad-event fraction is 0.1%; over 1,000 eligible requests, a single failure consumes the full fractional budget. Define separate latency and pipeline freshness SLIs; avoid mixing API requests with CDC events. Budget remaining = total × (1 − target) − bad. A zero-event window must be unknown rather than a fabricated 100% pass.

An SLO leaves an error budget for events that miss the target. ([10][doc-10])

## 5. Burn-rate alerting

Burn rate = observed bad fraction / permitted bad fraction. A multiwindow, multi-burn policy pages only when both a short and a longer window breach a threshold, reducing false positives. For a 30-day budget, a sustained 14.4× burn for an hour consumes 2% of the budget under uniform traffic. For a 99.9% objective that rate means 1.44% bad requests. The example pages only above the threshold in both windows. Equality alone does not page. Check both five minutes and one hour for a fast page, then design a separate rule for slower burns. Real alert windows, budget consumption and page severity should follow an approved SLO policy. The offline `multiwindow` computes the simplified two-window decision and does not implement alert routing.

Multiple alert windows can help detect both fast and slow budget consumption. ([11][doc-11]) Burn rate describes how quickly a service consumes its error budget. ([11][doc-11])

## 6. Incident correlation and triage

Correlate by incident ID, trace ID, deployment version, environment, dependency, timestamp and error class. Distinguish causation from co-occurrence. For example, API p99 + PostgreSQL pool wait + Kubernetes HPA scaling suggests connection amplification; Elasticsearch fetch latency + disk queueing suggests IOPS pressure; Kafka lag + MongoDB election suggests downstream retry backlog. Verify evidence, blast radius, and whether a recent change is involved before declaring root cause.

## 7. On-call workflows

Severity model: SEV1 for critical customer/data impact; SEV2 for significant degradation; SEV3 for limited impact (calibrate to organizational policy). Assign incident commander, communications lead and technical responders; start a timeline, establish customer impact, protect data integrity, mitigate first and preserve evidence. Escalate to DBRE/Infra/Security as appropriate. Announce status at agreed intervals, document commands, change IDs, rollback criteria and handoff. Do not automatically page or mutate production from the offline lab.

## 8. Reliability operations and release gates

Require service SLO health, minimum trace coverage, tested rollback, named owner and human approval before advisory promotion. Track error-budget policy, alert fatigue, runbook freshness, backup/restore drills and change windows. Use progressive rollout with canary comparisons and a reversible immutable artifact. Unknown telemetry or SLO state blocks release rather than silently passing.

A canary exposes a change to a limited population for evaluation. ([12][doc-12])

## 9. Postmortems and continuous improvement

Capture timeline (UTC), impact and duration, detection gap, contributing factors, what helped/hindered, remediation, owners, due dates and verification evidence. Separate trigger from systemic causes; avoid blame. Example action: reduce API replica connection pool, add aggregate connection budget alert, add HPA scaling guardrail and run a staging saturation test. Close actions only with measured evidence.

## 10. Production runbooks

**API latency/5xx:** inspect RED dashboard, trace critical path, p99, pool waits, error class and recent deploy; roll back when regression is confirmed.

**PostgreSQL pool saturation:** inspect `pg_stat_activity`, locks, pool checkout and replicas × pool size; throttle traffic and reserve admin capacity.

**Elasticsearch search degradation:** inspect shard fanout, threadpool rejections, fetch latency, merges, IOPS and oversized pages; reduce load and verify recovery.

**MongoDB failover:** inspect elections, driver retries, write concern and uncertain commits; reconcile before replay.

**Redis stampede:** cap origin load, singleflight misses, TTL jitter and invalidation; avoid overwhelming PostgreSQL.

**Kafka lag/CDC freshness:** inspect end/committed offsets, event age, rebalances, connector lag, WAL/oplog retention and DLQ; bound catch-up.

**Snowflake load failures:** inspect stage manifests, `COPY INTO`, `MERGE`, rejected rows and warehouse availability; replay idempotently.

**Telemetry outage:** inspect Collector queues, credentials, exporter failures and sampling; flag SLI evidence unknown and protect application throughput.

## 11. Labs and final assessment

The [full lab](labs/115-enterprise-observability-slo-incident-response-sre-dbre-lab.md) and [offline project](labs/115/README.md) cover trace graph validation, privacy-aware sample redaction, RED/USE, percentile latency, availability SLI/error budget, multiwindow burn rate, signal correlation and advisory release gates, with automated tests and 40 guided incident scenarios.

**Validation boundary:** No real OTel SDK/Collector, Prometheus server, Grafana, PagerDuty, cloud connection, database or production mutation is included. CI, live telemetry integration and production acceptance remain pending.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [collections — Container datatypes][doc-1]
2. OpenTelemetry — [Deployment][doc-2]
3. Grafana Labs — [Dashboards][doc-3]
4. OpenTelemetry — [Collector][doc-4]
5. OWASP — [Logging - OWASP Cheat Sheet Series][doc-5]
6. Prometheus — [Query functions][doc-6]
7. Apache Kafka 4.1 — [Monitoring][doc-7]
8. Prometheus — [Histograms and summaries][doc-8]
9. Prometheus — [Operators][doc-9]
10. Google SRE — [Google SRE - Continuous Improvement To Get Reliability][doc-10]
11. Google SRE — [Google SRE - Prometheus Alerting: Turn SLOs into Alerts][doc-11]
12. Google SRE — [Google SRE - Canary Release: Deployment Safety and Efficiency][doc-12]

### Additional reading for the chapter and lab

13. OpenTelemetry — [Instrumentation][doc-13]
14. Elastic — [Thread pool settings][doc-14]
15. PostgreSQL current — [PostgreSQL: Documentation: 19: F.34. pg\_stat\_statements — track statistics of SQL planning and execution][doc-15]
16. MongoDB — [Connection Pools - PyMongo Driver - MongoDB Docs][doc-16]
17. Redis — [Key eviction][doc-17]
18. Snowflake — [WAREHOUSE\_LOAD\_HISTORY][doc-18]
19. Kubernetes — [Resource Management for Pods and Containers][doc-19]
20. Google SRE — [Google SRE - Root Cause Analysis for Probing Incident][doc-20]
21. PagerDuty — [Incidents Overview][doc-21]
22. Google SRE — [Google SRE - Blameless Postmortem for System Resilience][doc-22]
23. Python 3.12 — [unittest — Unit testing framework][doc-23]
24. Google SRE — [Google SRE - Production Readiness Review: Engagement Insight][doc-24]
25. GitHub — [Building and testing Python - GitHub Docs][doc-25]
26. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-26]

[doc-1]: https://docs.python.org/3.12/library/collections.html
[doc-2]: https://opentelemetry.io/docs/specs/semconv/resource/deployment-environment/
[doc-3]: https://grafana.com/docs/grafana/latest/dashboards/
[doc-4]: https://opentelemetry.io/docs/collector/
[doc-5]: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
[doc-6]: https://prometheus.io/docs/prometheus/latest/querying/functions/
[doc-7]: https://kafka.apache.org/41/operations/monitoring/
[doc-8]: https://prometheus.io/docs/practices/histograms/
[doc-9]: https://prometheus.io/docs/prometheus/latest/querying/operators/
[doc-10]: https://sre.google/workbook/implementing-slos/
[doc-11]: https://sre.google/workbook/alerting-on-slos/
[doc-12]: https://sre.google/workbook/canarying-releases/
[doc-13]: https://opentelemetry.io/docs/languages/python/instrumentation/
[doc-14]: https://www.elastic.co/docs/reference/elasticsearch/configuration-reference/thread-pool-settings
[doc-15]: https://www.postgresql.org/docs/current/pgstatstatements.html
[doc-16]: https://www.mongodb.com/docs/languages/python/pymongo-driver/current/connect/connection-options/connection-pools/
[doc-17]: https://redis.io/docs/latest/develop/reference/eviction/
[doc-18]: https://docs.snowflake.com/en/sql-reference/functions/warehouse_load_history
[doc-19]: https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/
[doc-20]: https://sre.google/workbook/incident-response/
[doc-21]: https://support.pagerduty.com/main/docs/incidents
[doc-22]: https://sre.google/sre-book/postmortem-culture/
[doc-23]: https://docs.python.org/3.12/library/unittest.html
[doc-24]: https://sre.google/sre-book/evolving-sre-engagement-model/
[doc-25]: https://docs.github.com/en/actions/tutorials/build-and-test-code/python
[doc-26]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax

---

[Previous · 114](114-enterprise-python-data-pipeline-orchestration-cdc-reconciliation-recovery.md) · [Part 12 directory](../README.md#part-12) · [Next · 116](116-enterprise-python-security-compliance-disaster-recovery-operations.md)
