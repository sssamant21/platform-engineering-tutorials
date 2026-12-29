# Chapter 117 — Enterprise Python Capacity Planning, Performance Engineering and FinOps Capstone

## Local exercise

Estimate monthly storage for 1000 photos of 2 MB each. Use decimal units and compare the result with twice as many photos.

## Estimate storage growth

```python
from decimal import Decimal

def gigabytes(photos, mb_each):
    return Decimal(photos) * Decimal(mb_each) / 1000

for count in (1000, 2000):
    print(count, gigabytes(count, "2"), "GB")
```

Expected output

```text
1000 2 GB
2000 4 GB
```

One decimal GB equals 1,000 MB. At 1,000 new photos per month, six months adds 12 GB if nothing is deleted. The estimate excludes thumbnails, backups and replicas. Try a mean size of 2.5 MB.

Constructing Decimal from a string avoids an intermediate binary float. ([1][doc-1]) The default line ending for print is a newline. ([2][doc-2])

[Python reference · decimal](https://docs.python.org/3.12/library/decimal.html) · [Community library](community-library/README.md)

[Course directory](../README.md) · [Extended lab](labs/117-capacity-performance-finops-sre-dbre-lab.md) · [Next example](118-enterprise-python-multi-region-high-availability-failover-recovery-capstone.md)

## Optional engineering extension

**Part 12 — Enterprise Capstone Projects | Chapter 117/120 | Python 3.11+**

[Complete SRE/DBRE lab](labs/117-capacity-performance-finops-sre-dbre-lab.md) · [Executable offline project](labs/117/README.md)

## Objectives

Build evidence-driven enterprise capacity and cost plans across Python APIs, Kafka workers, Kubernetes, PostgreSQL, Elasticsearch/OpenSearch, MongoDB, Redis and Snowflake. Profile workloads, forecast CPU/memory/storage/IOPS, model database connection budgets, plan autoscaling and load tests, allocate cloud costs, protect SLOs and document production change gates.

## Architecture

```text
  business demand / traffic forecasts / retention / SLO
                        |
       workload characterization and baselines
                        |
          Python profiling + OTel/Prometheus
                        |
 CPU/memory/network/IOPS | DB connections/shards | queue lag
                        |
       scenario forecast + load/soak tests
                        |
 K8s HPA/Karpenter | DB sizing | storage tiers | Snowflake
                        |
      cost attribution + rightsizing + savings plan
                        |
  change review -> canary -> SLO guardrail -> rollback
```

## 1. Capacity planning fundamentals

Measure baseline p50/p95/p99, request and event throughput, payload distribution, query complexity, peak-to-average ratio, concurrency, retry amplification, batch size, storage growth and retention. Build a demand model from observed utilization and business seasonality; avoid extrapolating a single peak blindly. Separate capacity (what can be served), performance (latency/throughput under load), and resilience (survival during failures). Model headroom for node loss, maintenance, bursts and forecast error.

Forecast example: demand at day N = baseline × (1 + daily growth)^N; required provisioned capacity = forecast / (1 − reserved headroom). State assumptions, confidence interval, forecast horizon and owner. Compound growth is an illustrative scenario, not a statistically fitted prediction.

## 2. Python workload profiling

Use `cProfile`/`pstats` for CPU-bound hotspots, `tracemalloc` for allocation analysis, structured timers and OTel traces for IO wait. Profile realistic payloads and steady-state warmed services, not only microbenchmarks. Distinguish wall-clock from CPU time and thread concurrency from process-level parallelism; investigate GIL constraints for CPU-heavy code. Track worker RSS, object retention, GC, file descriptors and async event-loop blocking. Limit profiling overhead and avoid capturing sensitive payloads.

cProfile reports call counts and execution times. ([3][doc-3])

## 3. CPU, memory and throughput sizing

Estimate CPU cores from arrival rate × CPU milliseconds per request / 1000 / target utilization. Example 500 RPS × 4 ms CPU = 2 CPU-seconds/second; at 65% utilization, budget approximately 3.08 cores before per-pod overhead and failure headroom. Use queueing theory carefully: Little's Law L = λW under stable steady-state assumptions; as utilization nears saturation, queueing latency may rise nonlinearly. Estimate memory from baseline RSS + in-flight request buffers + caches + connection overhead + safety margin. Validate Kubernetes memory limits against measured p99 RSS and OOM history.

## 4. Kubernetes and autoscaling

Set measured requests/limits and appropriate HPA targets; choose KEDA/event-driven scaling for Kafka lag when applicable, subject to partition count and downstream limits. Plan node allocatable after kube/system reserved, daemonsets, disruption budgets, topology spread, zonal failure and pod startup delays. Scale APIs without exhausting PostgreSQL connection pools or Redis/Elasticsearch capacity. Consider VPA recommendations separately from HPA, and Karpenter/Cluster Autoscaler provisioning lead times. Model replica cap and saturation rather than assuming infinite scaling.

The KEDA Kafka scaler can use consumer lag to trigger scaling. ([4][doc-4]) The horizontal autoscaler adjusts replica targets using metrics. ([5][doc-5])

Disruption budgets limit certain voluntary disruptions. ([6][doc-6])

## 5. PostgreSQL and MongoDB

For PostgreSQL, measure `pg_stat_statements`, `pg_stat_activity`, lock waits, buffer cache, WAL rate, checkpoint IO, storage latency, replication lag and total pool demand (replicas × per-pod connections + admin reserve). Use PgBouncer or equivalent where appropriate and validate transaction pooling compatibility. For MongoDB, monitor WiredTiger cache/evictions, replication lag, oplog window, working set, connection checkout, query plans and shard distribution. Rightsize CPU/RAM/IOPS together; a larger instance does not fix missing indexes.

PgBouncer transaction pooling releases the server connection at the end of a transaction. ([7][doc-7]) The pg_stat_statements extension aggregates SQL execution statistics. ([8][doc-8])

PyMongo can cap connections per pool with maxPoolSize. ([9][doc-9])

## 6. Elasticsearch/OpenSearch, Redis and Kafka

For Elasticsearch/OpenSearch, forecast indexed bytes × retention × (1 + replica count) × compression/overhead, plus disk watermarks and merge headroom. Monitor shard size, segment merges, disk queue/IOPS, query fanout, heap/GC, threadpool rejections and coordinator pressure. For Redis, track memory fragmentation, hot keys, evictions, CPU saturation, connection count and origin-protection behavior. For Kafka, plan ingress/egress throughput, partitions, consumer parallelism, retention storage, broker disk/network, ISR replication and catch-up capacity. Model backpressure to avoid cascading retries.

Redis replication is asynchronous by default. ([10][doc-10]) The eviction policy controls how Redis handles its memory limit. ([11][doc-11])

## 7. Storage, IOPS and network

Translate transactions/sec into IO operations/sec and bytes/sec using observed read/write amplification, cache-hit rate, compaction/merge and checkpoint behavior. Compare both IOPS and throughput limits; provision for latency under burst, not only average bandwidth. Separate cloud disk classes, throughput quotas and queue depth. Model retention, snapshots, backup copies, cross-region replication and lifecycle tiers. Example: 600 ops/sec × 2 disk IO/op = 1,200 IOPS; a 5,000 IOPS disk is at 24% raw utilization, but actual latency and burst credits must still be measured.

## 8. Snowflake and data pipeline cost

Allocate compute, storage and data transfer by owner and workload. Account for retained data such as Time Travel and Fail-safe where applicable. Trace tasks to warehouse or serverless usage and check whether streams extend retention. Avoid counting these costs twice. Use query history and warehouse load to distinguish concurrency pressure from inefficient SQL. Compare warehouse size vs runtime, auto-suspend/resume, multi-cluster policy, materialization and pruning. For data pipelines, measure CDC freshness and cost per processed GB/event; throttling cost cannot violate agreed freshness SLOs.

Snowflake accounts for storage and compute separately. ([12][doc-12]) Snowflake resource monitors can help control warehouse credit consumption. ([13][doc-13])

Snowflake query history identifies individual executions by query ID. ([14][doc-14]) Warehouse load history includes queued work. ([15][doc-15])

Compute usage consumes Snowflake credits. ([16][doc-16])

## 9. FinOps attribution and optimization

Use cost allocation tags, namespaces, service/team owners, workload labels, account/project, environment and billing exports. Allocate shared infrastructure transparently (usage-based or agreed ratio). Track unit economics: USD/1k requests, USD/GB indexed, USD/million events, USD/query and USD/tenant with privacy-safe aggregation. Compare on-demand vs commitments, spot risk, storage tiering, reserved capacity and rightsizing. Include migration/engineering labor and availability risk when calculating savings; do not optimize only for lowest bill.

FinOps allocation associates costs with owners or organizational units. ([17][doc-17])

## 10. Load, stress, soak and chaos testing

Define workload mix, baseline, ramp-up, steady state, spike, soak, failure injection and recovery. Use k6/Locust or approved load tools in staging; apply explicit traffic caps and owner approval. Measure p95/p99, throughput, errors, queue depth, CPU, RSS, IOPS, DB connections and downstream latency. Keep synthetic test data and avoid PHI/PII. Test rollback thresholds and repeatability. The offline `loadtest` evaluates sample latency/error thresholds; it does not generate traffic.

Grafana k6 thresholds define pass or fail criteria for test metrics. ([18][doc-18])

## 11. SLO and change guardrails

Require sufficient CPU headroom, safe disk IO, database connection reserve, passing load-test latency/error thresholds, budget approval, rollback plan and accountable owner. Set canary stop conditions for 5xx, p99, saturation, Kafka lag, DB locks and cloud spend. Define error-budget policy and freeze risky changes when exhausted. Unknown telemetry should block automated promotion. The simulator's gate is advisory only.

A canary exposes a change to a limited population for evaluation. ([19][doc-19]) An SLO leaves an error budget for events that miss the target. ([20][doc-20])

## 12. Troubleshooting and operational runbooks

**API latency under load:** profile CPU vs IO wait, trace dependencies, inspect p99 and retry storms, throttle or roll back.

**Kubernetes CPU throttling/OOM:** compare requests/limits, node allocatable, RSS and HPA; revise sizing and validate with soak test.

**PostgreSQL connection exhaustion:** inspect `pg_stat_activity`, total pod pools, reserved admin slots and PgBouncer; cap replica/pool combinations.

**Elasticsearch IOPS bottleneck:** inspect disk queue, merges, fetch latency, shard size and oversized queries; reduce pressure and plan storage class upgrade.

**MongoDB cache pressure:** inspect working set, eviction, checkpoint IO and query plans; optimize index/data model before adding RAM.

**Redis hot key/stampede:** bound request amplification, add coalescing/jitter and protect the origin.

**Kafka lag:** inspect partition skew, processing time, downstream saturation and rebalance; cap catch-up throughput.

**Snowflake cost spike:** inspect query history, warehouse sizing, auto-suspend and data scans; measure savings without SLO regression.

**Budget overrun:** trace unallocated costs, anomalies, cross-region transfer and idle resources; document risk-adjusted savings.

## 13. Executable capstone and assessment

The [complete lab](labs/117-capacity-performance-finops-sre-dbre-lab.md) and [offline Python project](labs/117/README.md) implement growth forecasting, CPU sizing, replica saturation, retention/replica storage, disk IOPS, connection budgets, cost attribution, load-test SLO evaluation and advisory production gates. Automated tests and 40 incident exercises cover failure boundaries.

**Validation boundary:** No real cloud APIs, profilers, load generators, Kubernetes clusters, billing exports or production changes are included. Actual costs require current rate cards and measured utilization; simulated costs are examples. CI, live load tests and production acceptance remain pending.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [decimal — Decimal fixed-point and floating-point arithmetic][doc-1]
2. Python 3.12 — [Built-in Functions][doc-2]
3. Python 3.12 — [The Python Profilers][doc-3]
4. KEDA — [Apache Kafka][doc-4]
5. Kubernetes — [Horizontal Pod Autoscaling][doc-5]
6. Kubernetes — [Disruptions][doc-6]
7. PgBouncer — [PgBouncer features][doc-7]
8. PostgreSQL current — [PostgreSQL: Documentation: 19: F.34. pg\_stat\_statements — track statistics of SQL planning and execution][doc-8]
9. MongoDB — [Connection Pools - PyMongo Driver - MongoDB Docs][doc-9]
10. Redis — [Redis replication][doc-10]
11. Redis — [Key eviction][doc-11]
12. Snowflake — [Understanding overall cost][doc-12]
13. Snowflake — [Cost controls for warehouses][doc-13]
14. Snowflake — [QUERY\_HISTORY view][doc-14]
15. Snowflake — [WAREHOUSE\_LOAD\_HISTORY][doc-15]
16. Snowflake — [Understanding compute cost][doc-16]
17. FinOps Foundation — [Allocation FinOps Framework Capability][doc-17]
18. Grafana Labs — [Thresholds][doc-18]
19. Google SRE — [Google SRE - Canary Release: Deployment Safety and Efficiency][doc-19]
20. Google SRE — [Google SRE - Continuous Improvement To Get Reliability][doc-20]

### Additional reading for the chapter and lab

21. Google SRE — [Google SRE: Load Balancing with Client Side Throttling][doc-21]
22. Python 3.12 — [tracemalloc — Trace memory allocations][doc-22]
23. OpenTelemetry — [Traces][doc-23]
24. Kubernetes — [Deployments][doc-24]
25. Karpenter — [NodePools][doc-25]
26. Kubernetes — [Resource Management for Pods and Containers][doc-26]
27. PostgreSQL current — [Connections and Authentication][doc-27]
28. MongoDB — [Replica Set Elections - Database Manual - MongoDB Docs][doc-28]
29. PostgreSQL current — [Explicit Locking][doc-29]
30. Elastic — [Bulk index or delete documents][doc-30]
31. OpenSearch — [Bulk API][doc-31]
32. Apache Kafka 4.1 — [Design][doc-32]
33. Elastic — [Cluster-level shard allocation and routing settings][doc-33]
34. Apache Kafka 4.1 — [Topic Configs][doc-34]
35. Elastic — [Snapshot and restore in Elasticsearch][doc-35]
36. Snowflake — [Introduction to streams][doc-36]
37. AWS — [Stop conditions for AWS FIS - AWS Fault Injection Service][doc-37]
38. Locust — [Writing a locustfile][doc-38]
39. Google SRE — [Google SRE - Root Cause Analysis for Probing Incident][doc-39]
40. Python 3.12 — [unittest — Unit testing framework][doc-40]
41. Google SRE — [Google SRE - Production Readiness Review: Engagement Insight][doc-41]
42. Google SRE — [Google SRE - Cascading Failures: Reducing System Outage][doc-42]
43. GitHub — [Building and testing Python - GitHub Docs][doc-43]
44. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-44]

[doc-1]: https://docs.python.org/3.12/library/decimal.html
[doc-2]: https://docs.python.org/3.12/library/functions.html
[doc-3]: https://docs.python.org/3.12/library/profile.html
[doc-4]: https://keda.sh/docs/2.18/scalers/apache-kafka/
[doc-5]: https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/
[doc-6]: https://kubernetes.io/docs/concepts/workloads/pods/disruptions/
[doc-7]: https://www.pgbouncer.org/features.html
[doc-8]: https://www.postgresql.org/docs/current/pgstatstatements.html
[doc-9]: https://www.mongodb.com/docs/languages/python/pymongo-driver/current/connect/connection-options/connection-pools/
[doc-10]: https://redis.io/docs/latest/operate/oss_and_stack/management/replication/
[doc-11]: https://redis.io/docs/latest/develop/reference/eviction/
[doc-12]: https://docs.snowflake.com/en/user-guide/cost-understanding-overall
[doc-13]: https://docs.snowflake.com/en/user-guide/cost-controlling-controls
[doc-14]: https://docs.snowflake.com/en/sql-reference/account-usage/query_history
[doc-15]: https://docs.snowflake.com/en/sql-reference/functions/warehouse_load_history
[doc-16]: https://docs.snowflake.com/en/user-guide/cost-understanding-compute
[doc-17]: https://www.finops.org/framework/capabilities/allocation/
[doc-18]: https://grafana.com/docs/k6/latest/using-k6/thresholds/
[doc-19]: https://sre.google/workbook/canarying-releases/
[doc-20]: https://sre.google/workbook/implementing-slos/
[doc-21]: https://sre.google/sre-book/handling-overload/
[doc-22]: https://docs.python.org/3.12/library/tracemalloc.html
[doc-23]: https://opentelemetry.io/docs/concepts/signals/traces/
[doc-24]: https://kubernetes.io/docs/concepts/workloads/controllers/deployment/
[doc-25]: https://karpenter.sh/docs/concepts/nodepools/
[doc-26]: https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/
[doc-27]: https://www.postgresql.org/docs/current/runtime-config-connection.html
[doc-28]: https://www.mongodb.com/docs/manual/core/replica-set-elections/
[doc-29]: https://www.postgresql.org/docs/current/explicit-locking.html
[doc-30]: https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-bulk
[doc-31]: https://docs.opensearch.org/latest/api-reference/document-apis/bulk/
[doc-32]: https://kafka.apache.org/41/design/design/
[doc-33]: https://www.elastic.co/docs/reference/elasticsearch/configuration-reference/cluster-level-shard-allocation-routing-settings
[doc-34]: https://kafka.apache.org/41/configuration/topic-configs/
[doc-35]: https://www.elastic.co/docs/deploy-manage/tools/snapshot-and-restore
[doc-36]: https://docs.snowflake.com/en/user-guide/streams-intro
[doc-37]: https://docs.aws.amazon.com/fis/latest/userguide/stop-conditions.html
[doc-38]: https://docs.locust.io/en/stable/writing-a-locustfile.html
[doc-39]: https://sre.google/workbook/incident-response/
[doc-40]: https://docs.python.org/3.12/library/unittest.html
[doc-41]: https://sre.google/sre-book/evolving-sre-engagement-model/
[doc-42]: https://sre.google/sre-book/addressing-cascading-failures/
[doc-43]: https://docs.github.com/en/actions/tutorials/build-and-test-code/python
[doc-44]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax

---

[Previous · 116](116-enterprise-python-security-compliance-disaster-recovery-operations.md) · [Part 12 directory](../README.md#part-12) · [Next · 118](118-enterprise-python-multi-region-high-availability-failover-recovery-capstone.md)
