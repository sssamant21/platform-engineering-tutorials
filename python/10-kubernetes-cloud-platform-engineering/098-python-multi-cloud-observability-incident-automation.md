# Chapter 098 — Python Multi-Cloud Observability and Incident Automation

## Local exercise

Convert delivery times in seconds and milliseconds to a common unit. Show that 1.5 seconds and 1500 milliseconds give equal results.

## Compare delivery times

```python
from decimal import Decimal

def milliseconds(text, unit):
    factors = {"s": 1000, "ms": 1}
    value = Decimal(text)
    if not value.is_finite() or value < 0 or unit not in factors:
        raise ValueError("Expected a nonnegative duration in s or ms")
    return value * factors[unit]

print(milliseconds("1.5", "s") == milliseconds("1500", "ms"))
```

Expected output

```text
True
```

Convert units before comparing values. An unknown unit raises `ValueError`. Use a finite, nonnegative decimal string. Try comparing 0.25 seconds with 250 milliseconds. Equal durations alone cannot tell you why two deliveries were delayed.

Constructing Decimal from a string avoids an intermediate binary float. ([1][doc-1])

[Python reference · decimal](https://docs.python.org/3.12/library/decimal.html)

[Course directory](../README.md) · [Extended lab](labs/098-multi-cloud-observability-incident-sre-dbre-lab.md) · [Next example](099-python-cloud-platform-security-secrets-compliance-automation.md)

## Optional engineering extension

**Part 10 | Chapter 098/120 | Python 3.11+**

[Hands-on lab](labs/098-multi-cloud-observability-incident-sre-dbre-lab.md) · [Executable project](labs/098/README.md)

## Learning outcomes

Design safe cross-cloud observability and incident response using AWS CloudWatch, Azure Monitor, Google Cloud Monitoring and OpenTelemetry. Normalize metrics, traces and logs; evaluate SLIs/SLOs and error budgets; correlate alerts without falsely inferring causality; deduplicate incidents; apply approval gates, idempotency and dry-run.

## Reference architecture

```text
CloudWatch (AWS) ────────┐
Azure Monitor ───────────┼─> read-only collectors -> normalization/freshness
Cloud Monitoring (GCP) ──┤                                  |
OpenTelemetry traces ────┘                       SLI/SLO + burn-rate checks
                                                        |
                                         dedup / time-window correlation
                                                        |
                                         incident evidence + trace links
                                                        |
                                        deterministic advisory plan hash
                                                        |
                                      authenticated approval (future)
                                                        |
                                      no remediation writes in lab
```

OpenTelemetry distinguishes metrics, traces and logs. ([2][doc-2])

## 1. Cloud-native telemetry sources

**AWS CloudWatch:** Use boto3 `cloudwatch.get_metric_data` for metrics with namespace, dimensions, period and time window. CloudWatch Logs Insights and X-Ray provide related logs/traces. Use explicit account and region; STS verifies identity. Handle delayed/missing datapoints.

**Azure Monitor:** Use `azure-monitor-querymetrics` for `MetricsClient` and `azure-monitor-query` for `LogsQueryClient` with `azure-identity`. Select the resource URI, metric namespace, aggregation, time grain and scope. Monitor diagnostic settings and Log Analytics ingestion latency. Azure subscription and Entra ID identity must be checked.

**Google Cloud Monitoring:** Use `google-cloud-monitoring` MetricServiceClient.list_time_series, scoped to `projects/PROJECT`, filter and interval. Cloud Logging and Cloud Trace supply related evidence. Verify ADC project, quota project and IAM.

**OpenTelemetry:** Instrument services with trace/span context, stable service/resource attributes and semantic conventions. In W3C traceparent, use 32 lowercase hexadecimal digits for the trace ID and 16 for the parent ID. Neither may be all zeros. An empty trace ID in the lab means no trace was supplied. Propagate W3C traceparent where applicable. Traces show temporal relationships and dependencies, but **correlation is not proof of causation**.

These SDK calls are **design references**; the executable lab is offline and does not query live cloud services.

MetricServiceClient provides list_time_series. ([3][doc-3]) A time series query specifies an interval and a filter. ([4][doc-4])

The traceparent header carries distributed trace context. ([5][doc-5]) Azure Monitor Query supports log queries. ([6][doc-6])

MetricsClient supports querying metrics for multiple resources. ([7][doc-7]) A trace consists of spans describing related operations. ([8][doc-8])

## 2. Normalized telemetry model

Use `provider, scope, service, metric, value, unit, timestamp, severity, trace_id`. Preserve raw provider metadata separately and convert units explicitly (milliseconds vs seconds, bytes vs GiB, percentages vs fractions). Avoid combining different metric semantics. Reject NaN, negative values where invalid, future/stale timestamps and malformed trace IDs. Mark missing metrics as **unknown**, not healthy.

## 3. SLOs, error budgets and burn rate

Define request-based availability SLI as good requests / eligible requests. For target `T` over `N` eligible requests, allowable bad events = `N × (1−T)`; consumed budget = `N−good`; budget burn ratio = consumed/allowable. A burn ratio greater than one means the measured window exceeded its full allowed error budget, **not** a rate-of-consumption alarm across time windows. Production alerting should use multi-window burn-rate thresholds, minimum request volume, appropriate traffic weighting and SLO measurement windows.

Example: 9,980 good of 10,000 at 99.9% target yields 20 bad requests against 10 allowed; budget burn ratio 2.0.

Multiple alert windows can help detect both fast and slow budget consumption. ([9][doc-9]) An SLO leaves an error budget for events that miss the target. ([10][doc-10])

## 4. Alert deduplication and incident correlation

Use stable service identity and bounded time buckets to group related alerts. Deduplicate repeated provider/scope/metric/severity signals. Preserve original timestamps, trace IDs, provider scopes and source IDs for audit. A common incident group is a **hypothesis**, not an RCA. Do not automatically merge unrelated tenants or production and staging: production collectors must include environment/tenant in grouping keys.

Use topology, deploy events, logs and traces to investigate root cause. Keep incidents open while missing telemetry or partial collector results prevent reliable conclusions.

The fixture assumes a single environment and embeds units in its metric names. Use an environment-qualified service key in a shared system. Fixed 300-second buckets put seconds 299 and 300 in different groups. Deduplication preserves the distinct trace IDs inside a group. Two observations sharing a trace ID still need investigation.

Alertmanager groups and routes alerts. ([11][doc-11]) An incident commander coordinates the response. ([12][doc-12])

Prometheus recommends base units such as seconds. ([13][doc-13])

## 5. Retries, pagination and backpressure

Bound pagination, item counts, timeouts and concurrent calls. Retry transient 429 and 5xx with capped exponential backoff and jitter; honor Retry-After. Never retry 401/403 blindly. Account for CloudWatch API quotas, Azure Monitor throttling and Google Cloud Monitoring quota/retention limits. Persist checkpointed cursors only after complete pages and ensure deduplication across retries.

Azure Resource Manager can return HTTP 429 when throttling requests. ([14][doc-14])

## 6. Approval-gated remediation and idempotency

Separate **observe → propose → authorize → execute → verify → rollback**. A deterministic SHA-256 plan fingerprint binds incident, action and scope, but does not authenticate approval. Require a distinct approver, expiring authorization, change ticket, maintenance window, backup/rollback evidence, blast-radius checks and post-change SLO validation.

The lab deliberately supports only the advisory action `investigate`, even with simulated approval; **no restart, scale, delete or failover code exists**.

hashlib provides SHA-256 digests. ([15][doc-15])

## 7. Production incident simulations

| Scenario | Response |
|---|---|
| CloudWatch high latency and errors | Correlate request SLIs and traces |
| Azure Monitor AKS CPU pressure | Inspect node, pod and autoscaler metrics |
| GCP Cloud SQL storage saturation | Check storage, IOPS, connections and HA |
| Cross-cloud dependency timeout | Trace end-to-end request, avoid causal guess |
| Repeated alerts | Deduplicate and preserve provenance |
| Stale or missing metrics | Mark unknown and suppress false recovery |
| Invalid trace ID | Reject or quarantine telemetry |
| API throttling | Bounded retry, backoff and rate budget |
| Multi-window SLO burn | Escalate per error-budget policy |
| Elasticsearch slow queries | Correlate storage IOPS, shard pressure and workload |
| PostgreSQL connection exhaustion | Check pool saturation, locks and DB metrics |
| Unauthorized remediation | Hold and audit |
| Failed rollback | Escalate, protect data and freeze further changes |

Incident response roles separate coordination, communication and operations. ([16][doc-16]) PostgreSQL reports backend state and waits through pg_stat_activity. ([17][doc-17])

Google’s four golden signals are latency, traffic, errors and saturation. ([18][doc-18])

## 8. SRE/DBRE runbooks

**Collector failure:** verify cloud identity/scope, IAM/RBAC, rate limits, clock skew and telemetry freshness; mark coverage incomplete.

**SLO alert:** validate numerator/denominator, eligible traffic, window and deployment timeline; check burn and customer impact.

**Multi-cloud incident:** compare trace IDs, service topology, dependency health and per-provider evidence; document uncertain causality.

**Database incident:** check connections, replication, storage latency/IOPS, backups, query plans and change history before intervention.

**Approval/rollback:** verify incident ID, signed approval, expiry, resource scope, rollback rehearsal and post-change health. No automatic destructive actions.

## 9. Hands-on lab

The [Chapter 098 lab](labs/098-multi-cloud-observability-incident-sre-dbre-lab.md) includes a Python 3.11+ offline simulator, **38 local unit tests**, synthetic three-cloud telemetry, SLO/error-budget calculation, deduplication, incident correlation, advisory plan fingerprint and no-write approval gate. The project also includes a 100-point assessment.

**Validation:** The offline Python code passed 38 local unit tests and syntax compilation on Linux. Real CloudWatch/Azure Monitor/GCP Monitoring/OpenTelemetry ingestion and GitHub CI are not executed.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [decimal — Decimal fixed-point and floating-point arithmetic][doc-1]
2. OpenTelemetry — [Signals][doc-2]
3. Google Cloud — [Class MetricServiceClient (2.32.0) | Python client libraries | Google Cloud Documentation][doc-3]
4. Google Cloud — [Method: projects.timeSeries.list | Cloud Monitoring | Google Cloud Documentation][doc-4]
5. W3C — [Trace Context][doc-5]
6. Microsoft Learn — [Azure Monitor Query client library for Python][doc-6]
7. Microsoft Learn — [azure.monitor.querymetrics.MetricsClient class][doc-7]
8. OpenTelemetry — [Traces][doc-8]
9. Google SRE — [Google SRE - Prometheus Alerting: Turn SLOs into Alerts][doc-9]
10. Google SRE — [Google SRE - Continuous Improvement To Get Reliability][doc-10]
11. Prometheus — [Alertmanager][doc-11]
12. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-12]
13. Prometheus — [Metric and label naming][doc-13]
14. Microsoft Learn — [Understand how Azure Resource Manager throttles requests - Azure Resource Manager][doc-14]
15. Python 3.12 — [hashlib — Secure hashes and message digests][doc-15]
16. Google SRE — [Google SRE - Root Cause Analysis for Probing Incident][doc-16]
17. PostgreSQL current — [The Cumulative Statistics System][doc-17]
18. Google SRE — [Google SRE: SRE Responsibilities and Management Frameworks][doc-18]

### Additional reading for the chapter and lab

19. OpenTelemetry — [Cloud][doc-19]
20. OpenTelemetry — [Kubernetes][doc-20]
21. AWS — [GetMetricData - Amazon CloudWatch][doc-21]
22. OpenTelemetry — [Tracing API][doc-22]
23. AWS Boto3 — [Retries][doc-23]
24. Google SRE — [Google SRE - Google Automation For Reliability][doc-24]
25. Elastic — [Get cluster statistics][doc-25]
26. Python 3.12 — [unittest — Unit testing framework][doc-26]
27. Python 3.12 — [venv — Creation of virtual environments][doc-27]
28. Microsoft Learn — [Azure Monitor Query Metrics client library for Python][doc-28]
29. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-29]
30. GitHub — [Secure use reference - GitHub Docs][doc-30]

[doc-1]: https://docs.python.org/3.12/library/decimal.html
[doc-2]: https://opentelemetry.io/docs/concepts/signals/
[doc-3]: https://docs.cloud.google.com/python/docs/reference/monitoring/latest/google.cloud.monitoring_v3.services.metric_service.MetricServiceClient
[doc-4]: https://cloud.google.com/monitoring/api/ref_v3/rest/v3/projects.timeSeries/list
[doc-5]: https://www.w3.org/TR/trace-context/
[doc-6]: https://learn.microsoft.com/en-us/python/api/overview/azure/monitor-query-readme?view=azure-python
[doc-7]: https://learn.microsoft.com/en-us/python/api/azure-monitor-querymetrics/azure.monitor.querymetrics.metricsclient?view=azure-python
[doc-8]: https://opentelemetry.io/docs/concepts/signals/traces/
[doc-9]: https://sre.google/workbook/alerting-on-slos/
[doc-10]: https://sre.google/workbook/implementing-slos/
[doc-11]: https://prometheus.io/docs/alerting/latest/alertmanager/
[doc-12]: https://sre.google/sre-book/managing-incidents/
[doc-13]: https://prometheus.io/docs/practices/naming/
[doc-14]: https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/request-limits-and-throttling
[doc-15]: https://docs.python.org/3.12/library/hashlib.html
[doc-16]: https://sre.google/workbook/incident-response/
[doc-17]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-18]: https://sre.google/sre-book/monitoring-distributed-systems/
[doc-19]: https://opentelemetry.io/docs/specs/semconv/resource/cloud/
[doc-20]: https://opentelemetry.io/docs/specs/semconv/resource/k8s/
[doc-21]: https://docs.aws.amazon.com/AmazonCloudWatch/latest/APIReference/API_GetMetricData.html
[doc-22]: https://opentelemetry.io/docs/specs/otel/trace/api/
[doc-23]: https://boto3.amazonaws.com/v1/documentation/api/latest/guide/retries.html
[doc-24]: https://sre.google/sre-book/automation-at-google/
[doc-25]: https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-cluster-stats
[doc-26]: https://docs.python.org/3.12/library/unittest.html
[doc-27]: https://docs.python.org/3.12/library/venv.html
[doc-28]: https://learn.microsoft.com/en-us/python/api/overview/azure/monitor-querymetrics-readme?view=azure-python
[doc-29]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-30]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 097](097-python-multi-cloud-infrastructure-inventory-governance.md) · [Part 10 directory](../README.md#part-10) · [Next · 099](099-python-cloud-platform-security-secrets-compliance-automation.md)
