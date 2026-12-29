# Chapter 120 — Enterprise Python Final SRE/DevOps/DBRE Capstone, Operational Assessment and Curriculum Completion

## Local exercise

Demonstrate the complete library app. Borrow, return, replay a duplicate event and restore a backup. Compare final stock against the starting inventory.

## Recover a return history

```python
import sqlite3
from contextlib import closing

with closing(sqlite3.connect(":memory:")) as source, closing(sqlite3.connect(":memory:")) as restored:
    source.execute("CREATE TABLE returns(event TEXT PRIMARY KEY NOT NULL)")
    with source:
        source.execute("INSERT INTO returns VALUES ('R1')")
    source.backup(restored)
    with restored:
        restored.execute("INSERT INTO returns VALUES ('R1') ON CONFLICT(event) DO NOTHING")
    print(restored.execute("SELECT COUNT(*) FROM returns").fetchone()[0])
```

Expected output

```text
1
```

The example uses SQLite 3.24.0 or later for UPSERT. The primary key still protects the restored table. This miniature version records only event IDs. [Run the full community library](community-library/README.md) to check out a copy, return it, replay the event and verify every table after a restore.

[Python reference · sqlite3](https://docs.python.org/3.12/library/sqlite3.html) · [Community library](community-library/README.md)

[Course directory](../README.md) · [Extended lab](labs/120-enterprise-final-platform-sre-dbre-assessment-lab.md) · [Review your project](community-library/README.md)

In the platform simulator, pass the caller’s tenant independently of the event. A missing tenant is rejected. The offline score is advisory. Every mandatory check must pass.

Sources [1][doc-1], [2][doc-2], [3][doc-3], [4][doc-4]

## Optional engineering extension

**Part 12 — Enterprise Capstone Projects | Chapter 120/120 | Python 3.11+**

[Complete SRE/DBRE lab](labs/120-enterprise-final-platform-sre-dbre-assessment-lab.md) · [Executable offline project and tests](labs/120/README.md)

## Final mission

Architect, implement, validate and operate a secure, observable, resilient Python data platform spanning API ingress, asynchronous workers, CDC/outbox, Kafka-style messaging, PostgreSQL/MongoDB source data, Elasticsearch/OpenSearch search, Redis caching, Snowflake analytics and Kubernetes across multiple regions. Demonstrate production-readiness gates, error budgets, capacity forecasting, DR controls, incident command and audit evidence. The included **executable lab is an offline model**; real integrations are designed and tested separately in authorized staging environments.

Sources [5][doc-5], [6][doc-6]

## 1. Enterprise architecture

```text
              Users / applications / identity provider
                              |
              WAF / ingress / API gateway / rate limits
                              |
              Python FastAPI-style API pods (Kubernetes)
                |             |              |
        PostgreSQL OLTP   MongoDB docs    Redis cache
                |             |              |
          transactional outbox / CDC / change streams
                              |
                  Kafka topics / schemas / DLQ
                              |
          Python idempotent consumers / worker pools
                  |                       |
        Elasticsearch/OpenSearch       Snowflake
         search projections            analytics
                  |                       |
                  +---- reconciliation ---+
                              |
      OpenTelemetry / Prometheus / logs / traces / SLOs
                              |
        GitOps / CI security gates / FinOps / incident command
                              |
         backups + offsite DR + fencing + restore drills
```

**System of record:** PostgreSQL or MongoDB, chosen per business domain. Kafka is a durable event transport, not a substitute for source transaction recovery. Elasticsearch, Redis and Snowflake are usually derived/read-optimized stores and require replay/reconciliation strategy. Define ownership and schema for every event.

Sources [7][doc-7], [8][doc-8], [9][doc-9]

## 2. Service and API design

Define bounded contexts, tenant isolation, API versioning, authentication/authorization, idempotency keys, request limits, timeout budgets, retry policy, pagination, correlation IDs, rate limiting and backpressure. Use Python typing, Pydantic/FastAPI or equivalent in actual implementations; offline labs deliberately use only standard library. Expose readiness separately from liveness. Never log PHI/PII or credentials. Apply migrations with backward-compatible expand/migrate/contract and staged rollouts.

Sources [10][doc-10], [11][doc-11], [12][doc-12] · Product documentation [13][doc-13], [14][doc-14]

## 3. PostgreSQL and MongoDB source-of-truth integration

**PostgreSQL:** parameterized queries, transaction isolation, indexes, connection pooling, WAL/PITR, logical replication slots, transactional outbox and checkpointed CDC. Atomically commit domain row and outbox event in one DB transaction. Use `pg_stat_statements`, `pg_stat_activity`, lock/wait and WAL metrics. ([15][doc-15], [17][doc-17])

**MongoDB:** document modeling, schema validation, indexes, transactions where appropriate, change streams/resume tokens, oplog window, majority write concern and replica elections. Handle invalid resume tokens by resnapshot/reconciliation; protect against replay duplicates. ([16][doc-16], [18][doc-18])

The offline `Pipeline.submit` mutates in-memory source and outbox sequentially, **not atomically across failures**; it is not a production transactional outbox.

Product documentation [19][doc-19], [20][doc-20]

## 4. Kafka and reliable workers

Choose partition keys for ordering and load distribution, explicit schemas and compatibility rules, consumer groups, offsets, DLQ, retry budgets, exponential backoff with jitter, pause/resume, poison-message handling and bounded work queues. Delivery is normally at-least-once end to end; consumers must be idempotent. Kafka transactions do not make external PostgreSQL/Elasticsearch/Snowflake side effects exactly-once automatically. Commit offsets only after durable sink success; ensure DLQ publishing is durable before skipping poison events. ([21][doc-21], [22][doc-22])

The offline broker uses deterministic SHA-256 partition mapping, in-memory lists and offsets. It does not implement Kafka protocol, replication, transactions, durable DLQ or crash-safe offset commits.

Sources [7][doc-7] · Product documentation [23][doc-23], [24][doc-24]

## 5. Elasticsearch/OpenSearch, Redis and Snowflake

**Search:** versioned upserts, aliases, mapping validation, shard sizing, replicas, refresh strategy, search-after pagination, merge throttling and disk IOPS/queue analysis. Avoid oversized shards and unbounded query sizes. ()

**Redis:** key/TTL policy, cache-aside/write-through tradeoffs, eviction, hot-key detection, stampede coalescing, fallback and source protection. Redis persistence requirements depend on whether data is authoritative. ([27][doc-27])

**Snowflake:** staged ingestion, COPY/MERGE, warehouse auto-suspend, credit attribution, CDC watermark, schema drift, data quality and reconciliation. Use deterministic source IDs and version-aware MERGE to prevent replay corruption. ([28][doc-28])

The offline model updates in-memory search and warehouse projections and checks missing/extra/version/hash differences; it does not connect to these products.

Sources [25][doc-25], [26][doc-26] · Product documentation [29][doc-29], [30][doc-30], [31][doc-31]

## 6. Kubernetes, delivery and infrastructure

Build immutable signed containers, SBOMs, least-privilege CI/CD, protected branches, pinned dependencies and GitOps. Use workload identity, Secrets/KMS integration, network policies, resource requests/limits, probes, PDBs, HPA/KEDA, topology spread, node allocatable and rollout rollback. Design EKS/AKS/GKE adaptations without assuming uniform cloud APIs. Control image provenance and avoid embedding credentials in Git or images. ([33][doc-33], [8][doc-8])

Sources [32][doc-32] · Product documentation [34][doc-34], [35][doc-35], [36][doc-36]

## 7. Security, compliance and data governance

Use short-lived workload identity, IAM/RBAC, tenant authorization at each adapter, TLS/mTLS as appropriate, encryption at rest with managed keys, audit trails, retention controls, privacy-safe telemetry, supply-chain scanning and incident response. Define compliance mapping and owners; a simulation or control checklist is not a certification. Never perform destructive actions on live resources without change approval. ([11][doc-11])

Sources [37][doc-37], [38][doc-38]

## 8. Observability, SLOs and incident correlation

Instrument Python services with OpenTelemetry traces across ingress -> producer -> Kafka -> consumer -> datastore, Prometheus RED metrics (rate/errors/duration), USE metrics (utilization/saturation/errors), structured JSON logs and cross-service correlation IDs. Define availability, latency, CDC freshness, Kafka lag, reconciliation accuracy and data-loss SLIs. Track error-budget burn over multiple windows, explicit no-data/unknown states, on-call routing and postmortem follow-up. A healthy HTTP status alone is not evidence of data correctness. ([39][doc-39], [40][doc-40])

Sources [41][doc-41] · Product documentation [42][doc-42], [43][doc-43]

## 9. Capacity, performance and FinOps

Profile CPU via `cProfile`, memory via `tracemalloc`, and real IO via tracing. Forecast RPS, CPU ms/request, memory RSS, Kafka partition throughput, PostgreSQL connection pools, MongoDB working set, Elasticsearch disk IOPS and shard sizes, Redis memory/evictions, Snowflake credits and cloud transfer. Reserve headroom for AZ/node loss and retries. Unit economics include USD/1k requests, USD/million events, USD/GB indexed and cost per data freshness SLO. Validate rightsizing with controlled staging load/soak tests. ([9][doc-9])

Sources [44][doc-44], [45][doc-45] · Product documentation [46][doc-46], [47][doc-47], [48][doc-48], [49][doc-49]

## 10. Disaster recovery and multi-region

Define per-system RPO/RTO, restore ordering and dependencies: identity/KMS/network -> primary databases -> Kafka/CDC -> workers -> search/cache -> Snowflake -> API validation. Validate PostgreSQL PITR/WAL, MongoDB backup/oplog, Kafka offsets/schema/ACLs, Elasticsearch snapshots, Redis persistence or rebuild, Snowflake replication/failover features and Kubernetes manifests. Fence old writers at authoritative storage before promoting standby; use vendor-supported quorum/consensus, not ad hoc in-memory leases. Reconcile divergent records before opening writes. Measure actual RPO/RTO in isolated staging drills. ([6][doc-6], [50][doc-50], [51][doc-51])

Sources [52][doc-52], [53][doc-53]

## 11. Production incident response

Classify severity, assign incident commander and communications, capture UTC timeline, preserve evidence, stop harmful retries, throttle traffic, verify data integrity and use rollback/runbooks. Run scenarios covering: Python event-loop blocking; Kubernetes OOM; PostgreSQL connection exhaustion; MongoDB election/rollback; Elasticsearch IOPS saturation; Redis hot-key stampede; Kafka lag/duplicate replay; Snowflake freshness/cost spike; compromised identity; failed backups; region partition/split-brain; and missing telemetry. Hold unsafe deployment changes until service SLOs and data reconciliation recover. ([41][doc-41], [54][doc-54])

## 12. Offline executable capstone

[Project guide](labs/120/README.md) and [full lab](labs/120-enterprise-final-platform-sre-dbre-assessment-lab.md) implement:
- typed, tenant-scoped event envelopes with version/hash;
- illustrative API authorization, bounded outbox and backpressure;
- deterministic partitioned in-memory Kafka-like log;
- version-aware idempotent search/Snowflake-like projections;
- offsets and failure-before-commit behavior;
- source-to-projection reconciliation and lag;
- CPU/replica capacity, SLO/error budget and DR RPO/RTO/fencing gates;
- final 100-point advisory acceptance with explicit security/observability/test/rollback/approval flags;
- normal/failure CLI demos and automated `unittest` suite.

No external services, network, cloud credentials, live failure injection, or production writes.

Sources [55][doc-55], [7][doc-7], [56][doc-56]

## 13. Final 100-point enterprise assessment

| Domain | Points |
|---|---:|
| End-to-end API/event/CDC correctness and reconciliation | 15 |
| Capacity and performance | 10 |
| SLOs and reliability | 15 |
| Disaster recovery and fencing | 15 |
| Security and tenant isolation | 15 |
| Observability and incident detection | 10 |
| Automated tests and repeatability | 10 |
| Tested rollback and change plan | 5 |
| Owner approval and audit evidence | 5 |
| **Total** | **100** |

**Acceptance** requires 100/100 with **all nine domain gates passing**, zero unresolved reconciliation errors/lag, security/DR approval, executed test evidence, demonstrated rollback and production owner sign-off. The offline simulator cannot provide production acceptance. A passing offline report is only a rehearsal.

Sources [5][doc-5], [57][doc-57]

## 14. Curriculum completion and validation standards

The Python curriculum covers **120 chapters across 12 parts**. Publication completeness requires each chapter's tutorial, lab and README/STATUS index entry. **Operational validation is separate:** actual local test runs, CI, security review, real infrastructure integration, staging load tests, backup/restore drills and incident game days require evidence before a real production-ready claim. A GitHub file count or green synthetic test alone does not prove production safety.

**Publication status:** Chapter 120 closes the course. The offline tests passed. Live operational acceptance remains pending.

Sources [55][doc-55], [5][doc-5]

## Official references and further reading

Numbers in the text open the cited sources. Product links explain the tools used in examples. Sample data, thresholds and assessment rules are course choices.

1. Python 3.12 — [sqlite3 — DB-API 2.0 interface for SQLite databases][doc-1]
2. SQLite — [SQLite Backup API][doc-2]
3. SQLite — [UPSERT][doc-3]
4. Python 3.12 — [contextlib — Utilities for with-statement contexts][doc-4]
5. Google SRE — [Google SRE - Production Readiness Review: Engagement Insight][doc-5]
6. AWS — [REL13-BP01 Define recovery objectives for downtime and data loss - AWS Well-Architected Framework (2023-04-10)][doc-6]
7. AWS — [Transactional outbox pattern - AWS Prescriptive Guidance][doc-7]
8. Kubernetes — [Liveness, Readiness, and Startup Probes][doc-8]
9. Google SRE — [Google SRE: Load Balancing with Client Side Throttling][doc-9]
10. RFC Editor — [RFC 9110: HTTP Semantics][doc-10]
11. OWASP — [Authorization - OWASP Cheat Sheet Series][doc-11]
12. IETF — [RFC 8725 · JSON Web Token Best Current Practices][doc-12]
13. FastAPI — [Request Body - FastAPI][doc-13]
14. Pydantic — [Validators][doc-14]
15. PostgreSQL current — [Transaction Isolation][doc-15]
16. MongoDB — [Atomicity and Transactions - Database Manual - MongoDB Docs][doc-16]
17. PostgreSQL current — [Logical Decoding Concepts][doc-17]
18. MongoDB — [MongoDB Change Streams - Database Manual - MongoDB Docs][doc-18]
19. PostgreSQL current — [Connections and Authentication][doc-19]
20. MongoDB — [Write Concern - Database Manual - MongoDB Docs][doc-20]
21. Apache Kafka 4.1 — [KafkaConsumer (clients 4.1.2 API)][doc-21]
22. Apache Kafka 4.1 — [Design][doc-22]
23. Apache Kafka 4.1 — [Monitoring][doc-23]
24. Apache Kafka 4.1 — [Producer Configs][doc-24]
25. Elastic — [Bulk index or delete documents][doc-25]
26. OpenSearch — [Bulk API][doc-26]
27. Redis — [EXPIRE][doc-27]
28. Snowflake — [MERGE][doc-28]
29. OpenSearch — [Manage Aliases API][doc-29]
30. Elastic — [Aliases][doc-30]
31. Snowflake — [Using the Python Connector][doc-31]
32. Kubernetes — [Deployments][doc-32]
33. Kubernetes — [Role Based Access Control Good Practices][doc-33]
34. AWS — [Learn how EKS Pod Identity grants pods access to AWS services - Amazon EKS][doc-34]
35. Microsoft Learn — [Use a Microsoft Entra Workload ID on Azure Kubernetes Service (AKS) - Azure Kubernetes Service][doc-35]
36. Google Cloud — [About Workload Identity Federation for GKE | GKE security | Google Cloud Documentation][doc-36]
37. OWASP — [Secrets Management - OWASP Cheat Sheet Series][doc-37]
38. NIST — [SP 800-218, Secure Software Development Framework (SSDF) Version 1.1: Recommendations for Mitigating the Risk of Software Vulnerabilities][doc-38]
39. OpenTelemetry — [Instrumentation][doc-39]
40. Google SRE — [Google SRE - Prometheus Alerting: Turn SLOs into Alerts][doc-40]
41. Google SRE — [Google SRE - Root Cause Analysis for Probing Incident][doc-41]
42. Prometheus — [Metric types][doc-42]
43. OpenTelemetry — [Traces][doc-43]
44. FinOps Foundation — [Allocation FinOps Framework Capability][doc-44]
45. Kubernetes — [Horizontal Pod Autoscaling][doc-45]
46. Elastic — [Size your Elasticsearch shards][doc-46]
47. Redis — [Key eviction][doc-47]
48. MongoDB — [Connection Pools - PyMongo Driver - MongoDB Docs][doc-48]
49. Snowflake — [Understanding overall cost][doc-49]
50. PostgreSQL current — [Failover][doc-50]
51. Apache Kafka 4.1 — [Geo-Replication (Cross-Cluster Data Mirroring)][doc-51]
52. Snowflake — [Introduction to replication and failover across multiple accounts][doc-52]
53. Elastic — [Snapshot and restore in Elasticsearch][doc-53]
54. Google SRE — [Google SRE - Blameless Postmortem for System Resilience][doc-54]
55. Python 3.12 — [unittest — Unit testing framework][doc-55]
56. Python 3.12 — [hashlib — Secure hashes and message digests][doc-56]
57. Google SRE — [Google SRE - Canary Release: Deployment Safety and Efficiency][doc-57]

### Additional reading for the chapter and lab

58. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-58]
59. Google SRE — [Google SRE - Continuous Improvement To Get Reliability][doc-59]
60. GitHub — [Building and testing Python - GitHub Docs][doc-60]
61. SQLite — [SQLite Foreign Key Support][doc-61]
62. SQLite — [Built-in Aggregate Functions][doc-62]
63. SQLite — [Pragma statements supported by SQLite][doc-63]
64. Python 3.12 — [tempfile — Generate temporary files and directories][doc-64]

[doc-1]: https://docs.python.org/3.12/library/sqlite3.html
[doc-2]: https://www.sqlite.org/backup.html
[doc-3]: https://www.sqlite.org/lang_upsert.html
[doc-4]: https://docs.python.org/3.12/library/contextlib.html
[doc-5]: https://sre.google/sre-book/evolving-sre-engagement-model/
[doc-6]: https://docs.aws.amazon.com/wellarchitected/2023-04-10/framework/rel_planning_for_recovery_objective_defined_recovery.html
[doc-7]: https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html
[doc-8]: https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/
[doc-9]: https://sre.google/sre-book/handling-overload/
[doc-10]: https://www.rfc-editor.org/rfc/rfc9110.html
[doc-11]: https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html
[doc-12]: https://datatracker.ietf.org/doc/html/rfc8725
[doc-13]: https://fastapi.tiangolo.com/tutorial/body/
[doc-14]: https://docs.pydantic.dev/latest/concepts/validators/
[doc-15]: https://www.postgresql.org/docs/current/transaction-iso.html
[doc-16]: https://www.mongodb.com/docs/manual/core/write-operations-atomicity/
[doc-17]: https://www.postgresql.org/docs/current/logicaldecoding-explanation.html
[doc-18]: https://www.mongodb.com/docs/manual/changeStreams/
[doc-19]: https://www.postgresql.org/docs/current/runtime-config-connection.html
[doc-20]: https://www.mongodb.com/docs/manual/reference/write-concern/
[doc-21]: https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html
[doc-22]: https://kafka.apache.org/41/design/design/
[doc-23]: https://kafka.apache.org/41/operations/monitoring/
[doc-24]: https://kafka.apache.org/41/configuration/producer-configs/
[doc-25]: https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-bulk
[doc-26]: https://docs.opensearch.org/latest/api-reference/document-apis/bulk/
[doc-27]: https://redis.io/docs/latest/commands/expire/
[doc-28]: https://docs.snowflake.com/en/sql-reference/sql/merge
[doc-29]: https://docs.opensearch.org/latest/api-reference/alias/aliases-api/
[doc-30]: https://www.elastic.co/docs/manage-data/data-store/aliases
[doc-31]: https://docs.snowflake.com/en/user-guide/python-connector-example
[doc-32]: https://kubernetes.io/docs/concepts/workloads/controllers/deployment/
[doc-33]: https://kubernetes.io/docs/concepts/security/rbac-good-practices/
[doc-34]: https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html
[doc-35]: https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview
[doc-36]: https://cloud.google.com/kubernetes-engine/docs/concepts/workload-identity
[doc-37]: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
[doc-38]: https://csrc.nist.gov/pubs/sp/800/218/final
[doc-39]: https://opentelemetry.io/docs/languages/python/instrumentation/
[doc-40]: https://sre.google/workbook/alerting-on-slos/
[doc-41]: https://sre.google/workbook/incident-response/
[doc-42]: https://prometheus.io/docs/concepts/metric_types/
[doc-43]: https://opentelemetry.io/docs/concepts/signals/traces/
[doc-44]: https://www.finops.org/framework/capabilities/allocation/
[doc-45]: https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/
[doc-46]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/size-shards
[doc-47]: https://redis.io/docs/latest/develop/reference/eviction/
[doc-48]: https://www.mongodb.com/docs/languages/python/pymongo-driver/current/connect/connection-options/connection-pools/
[doc-49]: https://docs.snowflake.com/en/user-guide/cost-understanding-overall
[doc-50]: https://www.postgresql.org/docs/current/warm-standby-failover.html
[doc-51]: https://kafka.apache.org/41/operations/geo-replication-cross-cluster-data-mirroring/
[doc-52]: https://docs.snowflake.com/en/user-guide/account-replication-intro
[doc-53]: https://www.elastic.co/docs/deploy-manage/tools/snapshot-and-restore
[doc-54]: https://sre.google/sre-book/postmortem-culture/
[doc-55]: https://docs.python.org/3.12/library/unittest.html
[doc-56]: https://docs.python.org/3.12/library/hashlib.html
[doc-57]: https://sre.google/workbook/canarying-releases/
[doc-58]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-59]: https://sre.google/workbook/implementing-slos/
[doc-60]: https://docs.github.com/en/actions/tutorials/build-and-test-code/python
[doc-61]: https://www.sqlite.org/foreignkeys.html
[doc-62]: https://www.sqlite.org/lang_aggfunc.html
[doc-63]: https://www.sqlite.org/pragma.html
[doc-64]: https://docs.python.org/3.12/library/tempfile.html

---

[Previous · 119](119-enterprise-python-production-readiness-chaos-reliability-acceptance-capstone.md) · [Part 12 directory](../README.md#part-12) · [Complete the community library](community-library/README.md)
