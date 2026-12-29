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

The backup method copies a database into another open connection. ([1][doc-1]) SQLite provides an online backup API for copying a database. ([2][doc-2])

SQLite UPSERT can handle uniqueness conflicts. ([3][doc-3]) The closing context manager calls close on exit. ([4][doc-4])

## Optional engineering extension

**Part 12 — Enterprise Capstone Projects | Chapter 120/120 | Python 3.11+**

[Complete SRE/DBRE lab](labs/120-enterprise-final-platform-sre-dbre-assessment-lab.md) · [Executable offline project and tests](labs/120/README.md)

## Final mission

Architect, implement, validate and operate a secure, observable, resilient Python data platform spanning API ingress, asynchronous workers, CDC/outbox, Kafka-style messaging, PostgreSQL/MongoDB source data, Elasticsearch/OpenSearch search, Redis caching, Snowflake analytics and Kubernetes across multiple regions. Demonstrate production-readiness gates, error budgets, capacity forecasting, DR controls, incident command and audit evidence. The included **executable lab is an offline model**; real integrations are designed and tested separately in authorized staging environments.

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

The outbox pattern stores the event and business update in one transaction. ([5][doc-5])

## 2. Service and API design

Define bounded contexts, tenant isolation, API versioning, authentication/authorization, idempotency keys, request limits, timeout budgets, retry policy, pagination, correlation IDs, rate limiting and backpressure. Use Python typing, Pydantic/FastAPI or equivalent in actual implementations; offline labs deliberately use only standard library. Expose readiness separately from liveness. Never log PHI/PII or credentials. Apply migrations with backward-compatible expand/migrate/contract and staged rollouts.

FastAPI can use a Pydantic model for request body data. ([6][doc-6])

## 3. PostgreSQL and MongoDB source-of-truth integration

**PostgreSQL:** parameterized queries, transaction isolation, indexes, connection pooling, WAL/PITR, logical replication slots, transactional outbox and checkpointed CDC. Atomically commit domain row and outbox event in one DB transaction. Use `pg_stat_statements`, `pg_stat_activity`, lock/wait and WAL metrics.

**MongoDB:** document modeling, schema validation, indexes, transactions where appropriate, change streams/resume tokens, oplog window, majority write concern and replica elections. Handle invalid resume tokens by resnapshot/reconciliation; protect against replay duplicates.

The offline `Pipeline.submit` mutates in-memory source and outbox sequentially, **not atomically across failures**; it is not a production transactional outbox.

Logical replication slots retain information needed by consumers. ([7][doc-7]) Write concern controls the acknowledgment requested for writes. ([8][doc-8])

A MongoDB write is atomic at the single-document level. ([9][doc-9])

## 4. Kafka and reliable workers

Choose partition keys for ordering and load distribution, explicit schemas and compatibility rules, consumer groups, offsets, DLQ, retry budgets, exponential backoff with jitter, pause/resume, poison-message handling and bounded work queues. Delivery is normally at-least-once end to end; consumers must be idempotent. Kafka transactions do not make external PostgreSQL/Elasticsearch/Snowflake side effects exactly-once automatically. Commit offsets only after durable sink success; ensure DLQ publishing is durable before skipping poison events.

The offline broker uses deterministic SHA-256 partition mapping, in-memory lists and offsets. It does not implement Kafka protocol, replication, transactions, durable DLQ or crash-safe offset commits.

A Kafka offset identifies a position within a partition. ([10][doc-10]) The Java consumer supports synchronous offset commits. ([11][doc-11])

Kafka reports records-lag-max for the maximum lag across a consumer’s partitions. ([12][doc-12])

## 5. Elasticsearch/OpenSearch, Redis and Snowflake

**Search:** versioned upserts, aliases, mapping validation, shard sizing, replicas, refresh strategy, search-after pagination, merge throttling and disk IOPS/queue analysis. Avoid oversized shards and unbounded query sizes. ()

**Redis:** key/TTL policy, cache-aside/write-through tradeoffs, eviction, hot-key detection, stampede coalescing, fallback and source protection. Redis persistence requirements depend on whether data is authoritative.

**Snowflake:** staged ingestion, COPY/MERGE, warehouse auto-suspend, credit attribution, CDC watermark, schema drift, data quality and reconciliation. Use deterministic source IDs and version-aware MERGE to prevent replay corruption.

The offline model updates in-memory search and warehouse projections and checks missing/extra/version/hash differences; it does not connect to these products.

The Snowflake Python connector opens a connection with connect. ([13][doc-13])

## 6. Kubernetes, delivery and infrastructure

Build immutable signed containers, SBOMs, least-privilege CI/CD, protected branches, pinned dependencies and GitOps. Use workload identity, Secrets/KMS integration, network policies, resource requests/limits, probes, PDBs, HPA/KEDA, topology spread, node allocatable and rollout rollback. Design EKS/AKS/GKE adaptations without assuming uniform cloud APIs. Control image provenance and avoid embedding credentials in Git or images.

Workload Identity Federation lets GKE workloads access Google Cloud services. ([14][doc-14]) AKS workload identity uses federation to access Azure resources. ([15][doc-15])

EKS Pod Identity associates a service account with an IAM role. ([16][doc-16])

## 7. Security, compliance and data governance

Use short-lived workload identity, IAM/RBAC, tenant authorization at each adapter, TLS/mTLS as appropriate, encryption at rest with managed keys, audit trails, retention controls, privacy-safe telemetry, supply-chain scanning and incident response. Define compliance mapping and owners; a simulation or control checklist is not a certification. Never perform destructive actions on live resources without change approval.

## 8. Observability, SLOs and incident correlation

Instrument Python services with OpenTelemetry traces across ingress -> producer -> Kafka -> consumer -> datastore, Prometheus RED metrics (rate/errors/duration), USE metrics (utilization/saturation/errors), structured JSON logs and cross-service correlation IDs. Define availability, latency, CDC freshness, Kafka lag, reconciliation accuracy and data-loss SLIs. Track error-budget burn over multiple windows, explicit no-data/unknown states, on-call routing and postmortem follow-up. A healthy HTTP status alone is not evidence of data correctness.

Burn rate describes how quickly a service consumes its error budget. ([17][doc-17])

## 9. Capacity, performance and FinOps

Profile CPU via `cProfile`, memory via `tracemalloc`, and real IO via tracing. Forecast RPS, CPU ms/request, memory RSS, Kafka partition throughput, PostgreSQL connection pools, MongoDB working set, Elasticsearch disk IOPS and shard sizes, Redis memory/evictions, Snowflake credits and cloud transfer. Reserve headroom for AZ/node loss and retries. Unit economics include USD/1k requests, USD/million events, USD/GB indexed and cost per data freshness SLO. Validate rightsizing with controlled staging load/soak tests.

The eviction policy controls how Redis handles its memory limit. ([18][doc-18]) Elastic recommends benchmarking shard sizes with representative workloads. ([19][doc-19])

## 10. Disaster recovery and multi-region

Define per-system RPO/RTO, restore ordering and dependencies: identity/KMS/network -> primary databases -> Kafka/CDC -> workers -> search/cache -> Snowflake -> API validation. Validate PostgreSQL PITR/WAL, MongoDB backup/oplog, Kafka offsets/schema/ACLs, Elasticsearch snapshots, Redis persistence or rebuild, Snowflake replication/failover features and Kubernetes manifests. Fence old writers at authoritative storage before promoting standby; use vendor-supported quorum/consensus, not ad hoc in-memory leases. Reconcile divergent records before opening writes. Measure actual RPO/RTO in isolated staging drills.

Promoting a standby requires a plan to prevent the old primary from accepting writes. ([20][doc-20]) AWS distinguishes recovery time from recovery point objectives. ([21][doc-21])

Snowflake supports replicating selected account objects. ([22][doc-22]) Elasticsearch stores snapshots in a repository. ([23][doc-23])

## 11. Production incident response

Classify severity, assign incident commander and communications, capture UTC timeline, preserve evidence, stop harmful retries, throttle traffic, verify data integrity and use rollback/runbooks. Run scenarios covering: Python event-loop blocking; Kubernetes OOM; PostgreSQL connection exhaustion; MongoDB election/rollback; Elasticsearch IOPS saturation; Redis hot-key stampede; Kafka lag/duplicate replay; Snowflake freshness/cost spike; compromised identity; failed backups; region partition/split-brain; and missing telemetry. Hold unsafe deployment changes until service SLOs and data reconciliation recover.

Incident response roles separate coordination, communication and operations. ([24][doc-24])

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

## 14. Curriculum completion and validation standards

The Python curriculum covers **120 chapters across 12 parts**. Publication completeness requires each chapter's tutorial, lab and README/STATUS index entry. **Operational validation is separate:** actual local test runs, CI, security review, real infrastructure integration, staging load tests, backup/restore drills and incident game days require evidence before a real production-ready claim. A GitHub file count or green synthetic test alone does not prove production safety.

**Publication status:** Chapter 120 closes the course. The offline tests passed. Live operational acceptance remains pending.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [sqlite3 — DB-API 2.0 interface for SQLite databases][doc-1]
2. SQLite — [SQLite Backup API][doc-2]
3. SQLite — [UPSERT][doc-3]
4. Python 3.12 — [contextlib — Utilities for with-statement contexts][doc-4]
5. AWS — [Transactional outbox pattern - AWS Prescriptive Guidance][doc-5]
6. FastAPI — [Request Body - FastAPI][doc-6]
7. PostgreSQL current — [Logical Decoding Concepts][doc-7]
8. MongoDB — [Write Concern - Database Manual - MongoDB Docs][doc-8]
9. MongoDB — [Atomicity and Transactions - Database Manual - MongoDB Docs][doc-9]
10. Apache Kafka 4.1 — [Design][doc-10]
11. Apache Kafka 4.1 — [KafkaConsumer (clients 4.1.2 API)][doc-11]
12. Apache Kafka 4.1 — [Monitoring][doc-12]
13. Snowflake — [Using the Python Connector][doc-13]
14. Google Cloud — [About Workload Identity Federation for GKE | GKE security | Google Cloud Documentation][doc-14]
15. Microsoft Learn — [Use a Microsoft Entra Workload ID on Azure Kubernetes Service (AKS) - Azure Kubernetes Service][doc-15]
16. AWS — [Learn how EKS Pod Identity grants pods access to AWS services - Amazon EKS][doc-16]
17. Google SRE — [Google SRE - Prometheus Alerting: Turn SLOs into Alerts][doc-17]
18. Redis — [Key eviction][doc-18]
19. Elastic — [Size your Elasticsearch shards][doc-19]
20. PostgreSQL current — [Failover][doc-20]
21. AWS — [REL13-BP01 Define recovery objectives for downtime and data loss - AWS Well-Architected Framework (2023-04-10)][doc-21]
22. Snowflake — [Introduction to replication and failover across multiple accounts][doc-22]
23. Elastic — [Snapshot and restore in Elasticsearch][doc-23]
24. Google SRE — [Google SRE - Root Cause Analysis for Probing Incident][doc-24]

### Additional reading for the chapter and lab

25. Google SRE — [Google SRE - Production Readiness Review: Engagement Insight][doc-25]
26. Kubernetes — [Liveness, Readiness, and Startup Probes][doc-26]
27. Google SRE — [Google SRE: Load Balancing with Client Side Throttling][doc-27]
28. RFC Editor — [RFC 9110: HTTP Semantics][doc-28]
29. OWASP — [Authorization - OWASP Cheat Sheet Series][doc-29]
30. IETF — [RFC 8725 · JSON Web Token Best Current Practices][doc-30]
31. Pydantic — [Validators][doc-31]
32. PostgreSQL current — [Transaction Isolation][doc-32]
33. MongoDB — [MongoDB Change Streams - Database Manual - MongoDB Docs][doc-33]
34. PostgreSQL current — [Connections and Authentication][doc-34]
35. Apache Kafka 4.1 — [Producer Configs][doc-35]
36. Elastic — [Bulk index or delete documents][doc-36]
37. OpenSearch — [Bulk API][doc-37]
38. Redis — [EXPIRE][doc-38]
39. Snowflake — [MERGE][doc-39]
40. OpenSearch — [Manage Aliases API][doc-40]
41. Elastic — [Aliases][doc-41]
42. Kubernetes — [Deployments][doc-42]
43. Kubernetes — [Role Based Access Control Good Practices][doc-43]
44. OWASP — [Secrets Management - OWASP Cheat Sheet Series][doc-44]
45. NIST — [SP 800-218, Secure Software Development Framework (SSDF) Version 1.1: Recommendations for Mitigating the Risk of Software Vulnerabilities][doc-45]
46. OpenTelemetry — [Instrumentation][doc-46]
47. Prometheus — [Metric types][doc-47]
48. OpenTelemetry — [Traces][doc-48]
49. FinOps Foundation — [Allocation FinOps Framework Capability][doc-49]
50. Kubernetes — [Horizontal Pod Autoscaling][doc-50]
51. MongoDB — [Connection Pools - PyMongo Driver - MongoDB Docs][doc-51]
52. Snowflake — [Understanding overall cost][doc-52]
53. Apache Kafka 4.1 — [Geo-Replication (Cross-Cluster Data Mirroring)][doc-53]
54. Google SRE — [Google SRE - Blameless Postmortem for System Resilience][doc-54]
55. Python 3.12 — [unittest — Unit testing framework][doc-55]
56. Python 3.12 — [hashlib — Secure hashes and message digests][doc-56]
57. Google SRE — [Google SRE - Canary Release: Deployment Safety and Efficiency][doc-57]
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
[doc-5]: https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html
[doc-6]: https://fastapi.tiangolo.com/tutorial/body/
[doc-7]: https://www.postgresql.org/docs/current/logicaldecoding-explanation.html
[doc-8]: https://www.mongodb.com/docs/manual/reference/write-concern/
[doc-9]: https://www.mongodb.com/docs/manual/core/write-operations-atomicity/
[doc-10]: https://kafka.apache.org/41/design/design/
[doc-11]: https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html
[doc-12]: https://kafka.apache.org/41/operations/monitoring/
[doc-13]: https://docs.snowflake.com/en/user-guide/python-connector-example
[doc-14]: https://cloud.google.com/kubernetes-engine/docs/concepts/workload-identity
[doc-15]: https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview
[doc-16]: https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html
[doc-17]: https://sre.google/workbook/alerting-on-slos/
[doc-18]: https://redis.io/docs/latest/develop/reference/eviction/
[doc-19]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/size-shards
[doc-20]: https://www.postgresql.org/docs/current/warm-standby-failover.html
[doc-21]: https://docs.aws.amazon.com/wellarchitected/2023-04-10/framework/rel_planning_for_recovery_objective_defined_recovery.html
[doc-22]: https://docs.snowflake.com/en/user-guide/account-replication-intro
[doc-23]: https://www.elastic.co/docs/deploy-manage/tools/snapshot-and-restore
[doc-24]: https://sre.google/workbook/incident-response/
[doc-25]: https://sre.google/sre-book/evolving-sre-engagement-model/
[doc-26]: https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/
[doc-27]: https://sre.google/sre-book/handling-overload/
[doc-28]: https://www.rfc-editor.org/rfc/rfc9110.html
[doc-29]: https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html
[doc-30]: https://datatracker.ietf.org/doc/html/rfc8725
[doc-31]: https://docs.pydantic.dev/latest/concepts/validators/
[doc-32]: https://www.postgresql.org/docs/current/transaction-iso.html
[doc-33]: https://www.mongodb.com/docs/manual/changeStreams/
[doc-34]: https://www.postgresql.org/docs/current/runtime-config-connection.html
[doc-35]: https://kafka.apache.org/41/configuration/producer-configs/
[doc-36]: https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-bulk
[doc-37]: https://docs.opensearch.org/latest/api-reference/document-apis/bulk/
[doc-38]: https://redis.io/docs/latest/commands/expire/
[doc-39]: https://docs.snowflake.com/en/sql-reference/sql/merge
[doc-40]: https://docs.opensearch.org/latest/api-reference/alias/aliases-api/
[doc-41]: https://www.elastic.co/docs/manage-data/data-store/aliases
[doc-42]: https://kubernetes.io/docs/concepts/workloads/controllers/deployment/
[doc-43]: https://kubernetes.io/docs/concepts/security/rbac-good-practices/
[doc-44]: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
[doc-45]: https://csrc.nist.gov/pubs/sp/800/218/final
[doc-46]: https://opentelemetry.io/docs/languages/python/instrumentation/
[doc-47]: https://prometheus.io/docs/concepts/metric_types/
[doc-48]: https://opentelemetry.io/docs/concepts/signals/traces/
[doc-49]: https://www.finops.org/framework/capabilities/allocation/
[doc-50]: https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/
[doc-51]: https://www.mongodb.com/docs/languages/python/pymongo-driver/current/connect/connection-options/connection-pools/
[doc-52]: https://docs.snowflake.com/en/user-guide/cost-understanding-overall
[doc-53]: https://kafka.apache.org/41/operations/geo-replication-cross-cluster-data-mirroring/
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
