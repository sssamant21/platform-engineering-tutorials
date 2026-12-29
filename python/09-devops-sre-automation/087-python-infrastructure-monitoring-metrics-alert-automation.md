# Chapter 087 — Python Infrastructure Monitoring, Metrics and Alert Automation

## Local exercise

Count late library returns per day. Trigger a notice at three returns and test counts of two, three and four.

## Count late returns

```python
from collections import Counter

days = ["Mon"] * 2 + ["Tue"] * 3 + ["Wed"] * 4
counts = Counter(days)
for day in ("Mon", "Tue", "Wed"):
    print(day, counts[day], counts[day] >= 3)
```

Expected output

```text
Mon 2 False
Tue 3 True
Wed 4 True
```

Tuesday is the boundary case. Change `>=` to `>` and observe which row changes. Use actual dates for a log spanning more than one week. ([1][doc-1], [2][doc-2])

[Reference for this lesson](https://docs.python.org/3.12/library/collections.html) · [Photo planner](photo-plan/README.md)

[Course directory](../README.md) · [Extended lab](labs/087-infrastructure-monitoring-metrics-alert-automation-sre-dbre-lab.md) · [Next example](088-python-incident-response-diagnostics-automated-remediation.md)

## Optional engineering extension

**Part 09 — DevOps, SRE and Automation | Chapter 087/120 | Python 3.11+**

## Learning objectives

Design and implement a safe host monitoring pipeline with psutil, the Prometheus Python client, OpenTelemetry SDK concepts, metric exporters, threshold/hysteresis alerting, alert deduplication, SLO/error-budget calculations, automated tests and incident runbooks. Distinguish host signals from application golden signals and prevent alert storms.

**Lab:** [Chapter 087 hands-on lab](labs/087-infrastructure-monitoring-metrics-alert-automation-sre-dbre-lab.md) · [Standalone Python project](labs/087/README.md).

## 1. Monitoring architecture

```text
CPU / memory / disk / HTTP request outcomes
      -> bounded sampler + input validation
      -> metric registry (Prometheus) + OTEL instruments
      -> /metrics scrape endpoint or approved collector
      -> Prometheus / OTEL Collector -> TSDB
      -> SLO recording rules + alert evaluation
      -> dedup/group/inhibit/routing -> on-call
      -> runbook / incident / remediation approval
```

Telemetry must be observational: avoid destructive actions or automatic restart loops. Exporters are not monitoring systems by themselves. Prometheus pulls metric endpoints; OpenTelemetry supports instrumentation and export through an SDK and collector. The chapter lab demonstrates both a Prometheus exposition endpoint and OTEL metric instruments; deployment to a real collector is opt-in. ([3][doc-3], [4][doc-4])

Sources [5][doc-5]

## 2. Host metrics

`psutil.cpu_percent(interval=0.1)` measures CPU usage over an interval; a nonblocking first call may be meaningless. `psutil.virtual_memory().percent` reports memory pressure at host level, while container cgroup limits can differ. `psutil.disk_usage(path).percent` measures filesystem space, **not disk IOPS, throughput, or latency**. For production storage monitoring, add node-exporter disk I/O metrics, filesystem inode utilization, and cloud volume metrics. Avoid assuming host metrics represent a Pod's resources. ([6][doc-6])

Use `time.monotonic()` for intervals/cooldowns and wall time only for timestamps. Validate NaN, infinities, negative values and percentage bounds. Rate-limit sampling to prevent CPU-intensive collectors.

## 3. Prometheus Python client

Create `Gauge` instruments for CPU, memory and disk percent; `Counter` for sampling failures; `Histogram` for scrape/operation duration. Expose a dedicated `/metrics` endpoint via `start_http_server` only on approved interfaces, with network policy, authentication gateway if required and scrape timeout. Keep labels bounded (e.g., service, environment); **never label with user IDs, resource IDs, raw error messages, secrets or dynamic Pod names**. Multi-process Gunicorn deployments require Prometheus client multiprocess handling rather than sharing ordinary process-local gauges. ([7][doc-7])

Metric names should include units: `sre_host_cpu_usage_percent`, `sre_host_disk_usage_percent`, `sre_monitor_sample_errors_total`. Avoid exporting values from a previous failed scrape as though fresh; track last successful sample time. ([4][doc-4])

Sources [3][doc-3], [8][doc-8]

## 4. OpenTelemetry

OpenTelemetry Python uses `opentelemetry-api` for instrument interfaces and `opentelemetry-sdk` for providers/readers/exporters. A `MeterProvider` can create observable gauges or counters, with an `OTLPMetricExporter` configured through the exporter package and collector endpoint. Use resource attributes such as `service.name`, explicit histogram buckets and controlled sampling/cardinality. Do not double-count by instrumenting the same event through multiple exporters. OTEL semantic conventions evolve; pin compatible package versions. The standalone lab includes an optional SDK demonstration without remote export. ([9][doc-9], [10][doc-10])

Product documentation [11][doc-11]

## 5. Thresholds, hysteresis and deduplication

Single-sample CPU thresholds cause noisy paging. Use warning/critical thresholds, sustained windows, hysteresis, cooldown and deduplication. Example: warning at 75%, critical at 90%, clear at or below 70%. The lab's in-process alert engine sends a state-change event immediately, suppresses repeats during a cooldown, and sends a recovery event on clear. This is **not durable distributed alert routing**; production deduplication should be handled by Alertmanager or an incident-management platform with persisted state and grouping.

Correlate metrics before paging: high CPU with normal latency might be expected; elevated error rate and burn rate should generally be higher priority.

Try CPU samples of 95%, 72% and 70% in time order. The lab moves from critical to warning to OK. A fresh 72% reading from OK stays OK. The cooldown suppresses repeats only. The exporter retains its last values after a failed sample, so check the last-success timestamp and sample error counter before trusting a gauge.

Sources [12][doc-12], [13][doc-13], [5][doc-5]

## 6. SLOs and error budgets

Availability SLI: `successful_requests / eligible_requests`. For an SLO target `T`, error budget fraction is `1 - T`. Over a window of `N` requests, allowed failures `N(1-T)`; remaining budget is `(allowed - observed_failures) / allowed`. A negative result means exhausted budget. Example: 99.9% target permits about 0.1% failures. Define eligible traffic, exclusions, minimum sample sizes, rolling windows and missing-data behavior. Prefer multiwindow/multiburn alerts over instantaneous availability thresholds. ([14][doc-14], [15][doc-15])

The lab includes a bounded in-memory request window as a teaching aid, **not** a distributed production SLO evaluator.

## 7. Production SRE/DBRE examples

- **PostgreSQL:** connection saturation, replication lag, transaction age, lock waits, storage growth, checkpoints and query latency.
- **Elasticsearch/OpenSearch:** query/fetch latency, threadpool rejections, shard sizes, disk IOPS, JVM pressure and cluster health.
- **MongoDB:** WiredTiger cache eviction, replication lag, journal/checkpoint latency and disk space.
- **Kafka/MSK:** consumer lag, under-replicated partitions, request queue time and broker disk utilization.
- **Kubernetes:** Pod readiness, restart rate, CPU throttling, PVC pressure, API latency and node conditions.
- **Snowflake:** query queue time, warehouse credits, failed queries and ingestion freshness.

Host CPU/disk alone cannot diagnose these systems. Use service-level telemetry and traces alongside infrastructure signals.

Sources [3][doc-3], [5][doc-5] · Product documentation [16][doc-16], [17][doc-17], [18][doc-18], [19][doc-19], [20][doc-20], [21][doc-21], [22][doc-22]

## 8. Incident simulations

1. CPU spike; 2. memory pressure; 3. disk fullness; 4. filesystem inode exhaustion; 5. disk IOPS bottleneck; 6. exporter unavailable; 7. stale scrape; 8. NaN sample; 9. negative sample; 10. warning-to-critical escalation; 11. flapping threshold; 12. duplicate alert storm; 13. cooldown expiry; 14. recovery event; 15. alert routing outage; 16. missing Prometheus target; 17. high-cardinality label explosion; 18. OTLP exporter failure; 19. SLO budget exhaustion; 20. no-traffic SLI; 21. clock skew; 22. counter reset; 23. host/container scope mismatch; 24. production incident during deployment.

Sources [12][doc-12], [23][doc-23], [15][doc-15]

## 9. Troubleshooting

| Symptom | Investigation | Response |
|---|---|---|
| Missing metrics | scrape target, port, RBAC/network policy | Restore scrape path and exporter health |
| CPU 100% | load average, throttling, process profile | Correlate latency, saturation and workload |
| Memory >90% | RSS, cgroup limit, page cache, OOM | Review pressure and capacity |
| Disk >90% | mount path, inodes, retention, IOPS | Follow approved cleanup/expansion plan |
| Repeated pages | alert state, grouping, cooldown | Fix rule and route; do not silence blindly |
| No alerts | missing data, thresholds, pipeline | Test alert rule and notification route |
| OTEL export failure | collector, TLS, credentials, queue | Repair exporter and inspect dropped data |
| Error budget negative | SLI definition, sample volume | Freeze risky changes and mitigate impact |

Sources [3][doc-3], [24][doc-24], [13][doc-13]

## 10. Runbooks

**Exporter outage:** confirm target reachability, process health, scrape duration, TLS and metric freshness; restore telemetry before interpreting absence as health. ([23][doc-23])

**CPU/memory pressure:** correlate host and container metrics, inspect top processes, application latency, workload change and autoscaler behavior; do not restart stateful DBs without failover analysis.

**Disk pressure:** inspect mount/inodes, growth rate and I/O latency; escalate retention or capacity changes to data owner.

**Alert storm:** verify active incident, suppress duplicates through routing, apply bounded inhibition and preserve critical signal.

**SLO burn:** validate SLI and traffic eligibility, check deployments and dependencies, initiate incident response and stop risky rollouts.

Sources [5][doc-5], [13][doc-13]

## 11. Lab, tests and assessment

The [executable lab](labs/087-infrastructure-monitoring-metrics-alert-automation-sre-dbre-lab.md) includes actual Python source, offline unit tests, Prometheus and OTEL examples, incident drills and a 100-point assessment. Runtime validation is separately recorded; no production exporter is started during publication.

Sources [25][doc-25], [8][doc-8], [10][doc-10]

## Official references and further reading

Numbers in the text open the cited sources. Product links explain the tools used in examples. Sample data, thresholds and assessment rules are course choices.

1. Python 3.12 — [collections — Container datatypes][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. Prometheus — [Instrumentation][doc-3]
4. Prometheus — [Metric types][doc-4]
5. Google SRE — [Google SRE: SRE Responsibilities and Management Frameworks][doc-5]
6. psutil — [psutil: Process and System Utilities for Python][doc-6]
7. Prometheus — [Metric and label naming][doc-7]
8. Prometheus — [HTTP/HTTPS][doc-8]
9. OpenTelemetry — [Instrumentation][doc-9]
10. OpenTelemetry Python — [opentelemetry.sdk.metrics.export][doc-10]
11. OpenTelemetry — [Collector][doc-11]
12. Prometheus — [Alerting rules][doc-12]
13. Prometheus — [Alertmanager][doc-13]
14. Google SRE — [Google SRE - Continuous Improvement To Get Reliability][doc-14]
15. Google SRE — [Google SRE - Prometheus Alerting: Turn SLOs into Alerts][doc-15]
16. Elastic — [Get node statistics][doc-16]
17. MongoDB — [replSetGetStatus (database command) - Database Manual - MongoDB Docs][doc-17]
18. Apache Kafka 4.1 — [Monitoring][doc-18]
19. Redis — [INFO][doc-19]
20. Snowflake — [WAREHOUSE\_LOAD\_HISTORY][doc-20]
21. PostgreSQL current — [The Cumulative Statistics System][doc-21]
22. OpenSearch — [Cluster Health API][doc-22]
23. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-23]
24. Prometheus — [Query functions][doc-24]
25. Python 3.12 — [unittest — Unit testing framework][doc-25]

### Additional reading for the chapter and lab

26. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-26]
27. GitHub — [Secure use reference - GitHub Docs][doc-27]

[doc-1]: https://docs.python.org/3.12/library/collections.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://prometheus.io/docs/practices/instrumentation/
[doc-4]: https://prometheus.io/docs/concepts/metric_types/
[doc-5]: https://sre.google/sre-book/monitoring-distributed-systems/
[doc-6]: https://psutil.readthedocs.io/en/latest/
[doc-7]: https://prometheus.io/docs/practices/naming/
[doc-8]: https://prometheus.github.io/client_python/exporting/http/
[doc-9]: https://opentelemetry.io/docs/languages/python/instrumentation/
[doc-10]: https://opentelemetry-python.readthedocs.io/en/latest/sdk/metrics.export.html
[doc-11]: https://opentelemetry.io/docs/collector/
[doc-12]: https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/
[doc-13]: https://prometheus.io/docs/alerting/latest/alertmanager/
[doc-14]: https://sre.google/workbook/implementing-slos/
[doc-15]: https://sre.google/workbook/alerting-on-slos/
[doc-16]: https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-nodes-stats
[doc-17]: https://www.mongodb.com/docs/manual/reference/command/replSetGetStatus/
[doc-18]: https://kafka.apache.org/41/operations/monitoring/
[doc-19]: https://redis.io/docs/latest/commands/info/
[doc-20]: https://docs.snowflake.com/en/sql-reference/functions/warehouse_load_history
[doc-21]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-22]: https://docs.opensearch.org/latest/api-reference/cluster-api/cluster-health/
[doc-23]: https://sre.google/sre-book/managing-incidents/
[doc-24]: https://prometheus.io/docs/prometheus/latest/querying/functions/
[doc-25]: https://docs.python.org/3.12/library/unittest.html
[doc-26]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-27]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 086](086-python-kubernetes-container-automation.md) · [Part 9 directory](../README.md#part-9) · [Next · 088](088-python-incident-response-diagnostics-automated-remediation.md)
