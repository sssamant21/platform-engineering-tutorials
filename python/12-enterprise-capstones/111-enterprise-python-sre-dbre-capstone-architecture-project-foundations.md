# Chapter 111 — Enterprise Python SRE/DBRE Capstone Architecture and Project Foundations

## Local exercise

Design a community library app. Separate catalog storage from borrowing rules so a fake store can exercise the rules without disk access.

## Separate a rule from the catalog

```python
from typing import Callable

def can_borrow(title: str, lookup: Callable[[str], int]) -> bool:
    return lookup(title) > 0

stock = {"Atlas": 2, "Poems": 0}

def copies(title):
    return stock[title]

print(can_borrow("Atlas", copies))
print(can_borrow("Poems", copies))
```

Expected output

```text
True
False
```

The rule needs a function that returns a count. The dictionary supplies it here. Try an unknown title. A missing entry raises KeyError, which is different from a known book with zero copies.

Callable describes a callable’s input and result types. ([1][doc-1]) Empty containers and numeric zero are false in a Boolean context. ([2][doc-2])

[Python reference · typing](https://docs.python.org/3.12/library/typing.html) · [Community library](community-library/README.md)

[Course directory](../README.md) · [Extended lab](labs/111-enterprise-python-architecture-project-foundations-sre-dbre-lab.md) · [Next example](112-enterprise-python-api-services-contracts-data-access-integration.md)

## Optional engineering extension

**Part 12 — Enterprise Capstone Projects | Chapter 111/120 | Python 3.11+**

[Complete hands-on SRE/DBRE lab](labs/111-enterprise-python-architecture-project-foundations-sre-dbre-lab.md) · [Offline executable project](labs/111/README.md)

## Learning objectives

Design an enterprise Python API/worker platform with explicit dependency contracts, fault domains, trust boundaries, deployment architecture, testable repository structure, bounded concurrency, telemetry and operational recovery. Establish the foundation for Chapters 112–120 with real-world PostgreSQL, Elasticsearch/OpenSearch, MongoDB, Redis, Kafka and Kubernetes patterns. The executable lab is a deterministic **offline architecture evaluator**, not a running production API.

## Architecture

```text
External clients -> Ingress/WAF/TLS -> Python API replicas (stateless)
                                          |
                  +-----------------------+--------------------+
                  |                       |                    |
          PostgreSQL transactions    Elasticsearch search   MongoDB documents
                  |                       |                    |
                  +------------ Redis cache / cache-miss protection
                                          |
                                    Kafka producer
                                          |
                        Kafka partitions / consumer groups
                                          |
                      Python workers / bounded job execution
                                          |
                     PostgreSQL / MongoDB / Elasticsearch
                                          |
             Kubernetes EKS/AKS/GKE: identity, policy, HPA, PDB
                                          |
              OTel Collector / Prometheus / logs / alerting
```

Separate request paths from asynchronous workers; isolate pool budgets, secrets, service accounts and namespaces. A Kubernetes Deployment is appropriate for stateless API/worker pods; persistent data services usually have separate managed or operator-controlled lifecycles.

## 1. Requirements and architecture decisions

Define functional requirements (read/write APIs, search, document access, cache, event processing) and nonfunctional requirements (availability, p99 latency, RPO/RTO, throughput, durability, compliance, multi-tenancy, cost and recoverability). Record architecture decision records (ADRs): chosen data ownership, eventual consistency, delivery semantics, retry policy, cloud/provider, encryption, backup and rollback. Build dependency maps and failure mode analysis before implementation.

**Sample objectives (illustrative, not verified):** API p99 under 200 ms for a specified request class; availability SLO 99.9% monthly; maximum API inflight 50 per pod; Kafka lag within an agreed window; documented PostgreSQL restore RPO/RTO. Real targets require workload baselines and business approval.

AWS distinguishes recovery time from recovery point objectives. ([3][doc-3]) An SLO leaves an error budget for events that miss the target. ([4][doc-4])

## 2. Recommended project layout

```text
enterprise-python-platform/
  pyproject.toml
  README.md
  docs/
    architecture.md
    adr/0001-data-ownership.md
    threat-model.md
    slo.md
    runbooks/
  src/platform_app/
    api/
      routes.py
      schemas.py
      dependencies.py
    workers/
      consumer.py
      jobs.py
    domain/
      models.py
      services.py
    ports/
      repositories.py
      search.py
      events.py
    adapters/
      postgres.py
      elasticsearch.py
      mongodb.py
      redis.py
      kafka.py
    security/
      auth.py
      secrets.py
    telemetry/
      tracing.py
      metrics.py
    config.py
  tests/
    unit/
    contract/
    integration/
    resilience/
    performance/
  deploy/
    kubernetes/
    helm/
  ci/
```

Use ports/adapters to keep domain logic independent of cloud SDKs. Apply typed interfaces, dependency injection, strict configuration validation and environment separation. This is a **target architecture**; the executable Chapter 111 lab contains only the offline evaluator and tests.

Chart.yaml contains Helm chart metadata. ([5][doc-5])

## 3. Python API and worker design

Prefer an async-capable web framework where appropriate; do not block the event loop with synchronous database clients. Separate authentication, input validation, request correlation, domain services and persistence adapters. Use bounded async semaphores and thread/process pools. Define idempotency keys, deadlines, per-dependency connection pools, cancellation and graceful shutdown.

Kafka workers must control inflight messages, partition ordering, offset commits and rebalance handling. At-least-once delivery can repeat a message. Make effects idempotent or deduplicate them transactionally. The scope of exactly-once semantics depends on end-to-end system boundaries, not Kafka configuration alone.

## 4. PostgreSQL integration

Use PostgreSQL as authoritative transactional storage for explicitly owned entities. Define migrations, isolation levels, indexes, pool limits, statement timeouts, TLS, IAM/secret rotation, replication, PITR and connection budgets. With one pool per process, estimate peak client connections as replicas × processes per replica × maximum connections per pool. Sum across services and include surge replicas during deployments. Reserve capacity for maintenance and administrators. If a proxy multiplexes connections, calculate client and server limits separately. Monitor `pg_stat_activity`, lock waits, slow queries, WAL and replica lag.

Continuous archiving supports recovery by replaying WAL from a base backup. ([6][doc-6]) The max_connections setting limits concurrent database connections. ([7][doc-7])

## 5. Elasticsearch/OpenSearch integration

Use search indexes as derived projections, not the transactional source of truth. Define index mappings, analyzers, shard sizes, alias-based versioned rollouts, refresh strategy and reindex workflows. Protect cluster capacity with bounded fanout, `search_after` for deep pagination, query timeouts and retries with jitter for retryable rejections. Monitor search threadpool rejections, fetch latency, disk IOPS, shard growth and merge pressure.

OpenSearch can apply several alias changes atomically. ([8][doc-8]) Elastic recommends benchmarking shard sizes with representative workloads. ([9][doc-9])

## 6. MongoDB integration

Own document-centric records and enforce schema validation, index design, TTL/retention, read/write concern, driver pool caps, replica-set failover and backups. Avoid cross-database dual writes without an outbox/CDC or compensating reconciliation design. Monitor WiredTiger cache/eviction, query plans, replication lag, connection wait and oplog retention.

TTL indexes can expire documents asynchronously. ([10][doc-10]) A MongoDB write is atomic at the single-document level. ([11][doc-11])

Write concern controls the acknowledgment requested for writes. ([12][doc-12])

## 7. Redis integration

Treat Redis as a cache or explicitly designed state service, not a substitute for transactional durability. Define key namespaces, TTL, invalidation, stampede protection, cache-aside/read-through/write-through tradeoffs and fail-open/fail-closed semantics. Monitor memory pressure, evictions, latency, hot keys and source DB overload during cache misses.

Redis INFO can report memory and replication statistics. ([13][doc-13]) The eviction policy controls how Redis handles its memory limit. ([14][doc-14])

## 8. Kafka integration

Define event schemas, compatibility, partitions, consumer groups, delivery guarantees, dead-letter policy, retry topics, idempotency, backpressure, offsets and lag SLOs. Use transactional outbox or CDC where data/event atomicity is required. Distinguish producer acknowledgment from downstream business completion.

The outbox pattern stores the event and business update in one transaction. ([15][doc-15]) Kafka exposes consumer lag metrics for monitoring. ([16][doc-16])

The acks setting determines the acknowledgments the Kafka producer waits for. ([17][doc-17])

## 9. Kubernetes and cloud boundaries

Use namespace isolation, workload identity (IRSA/Pod Identity, Azure Workload Identity, GKE Workload Identity Federation), least-privilege RBAC, NetworkPolicies, secrets integration, resource requests/limits, HPA, PDBs, probes and topology spread. Separate app delivery from DB infrastructure lifecycle and apply GitOps review/approval. Define readiness that reflects the ability to serve traffic without cascading dependency checks.

Workload Identity Federation lets GKE workloads access Google Cloud services. ([18][doc-18]) AKS workload identity uses federation to access Azure resources. ([19][doc-19])

Readiness probes control whether Pods receive regular Service traffic. ([20][doc-20]) EKS Pod Identity associates a service account with an IAM role. ([21][doc-21])

Kubernetes recommends granting only the RBAC permissions needed. ([22][doc-22])

## 10. Observability and SRE reliability

Implement OTel spans across API, worker, database and messaging boundaries; structured redacted logs; Prometheus RED/USE metrics; service-level SLIs, SLOs and error budgets. Alert on sustained user impact, pool exhaustion, Kafka lag, disk latency, CPU throttling and data correctness. Use sampling and bounded labels to manage cardinality and privacy. Establish incident ownership, escalation, rollback, backup/restore drills and evidence retention.

## 11. Security and compliance

Threat-model ingress, CI/CD, identity, data stores and event pipelines. Apply TLS, encryption, secret rotation, dependency pinning, SBOM/provenance verification, audit logging and supply-chain policy gates. Handle PHI/PII according to applicable organizational controls. Fail closed when required evidence is unknown; no teaching simulator substitutes for real authentication or policy enforcement.

Secret management includes rotation and access control. ([23][doc-23])

## 12. Architecture review and operational runbooks

**PostgreSQL saturation:** inspect connection pools, locks, slow queries, total replica demand; throttle API and recover without amplifying load.

**Elasticsearch rejection/IOPS:** inspect shard fanout, search rejection counters and disk latency; reduce page size/concurrency and validate search SLO.

**MongoDB failover:** check driver retry behavior, primary election, write concern and oplog; reconcile uncertain writes.

**Redis stampede:** bound cache misses, singleflight/hot-key protections and source DB concurrency.

**Kafka lag:** inspect consumer CPU, partition skew, rebalance, batch size and commit correctness.

**Kubernetes outage:** inspect deployment rollout, probes, HPA, CPU throttling, OOM and node availability; revert immutable image if necessary.

**Telemetry outage:** mark missing evidence unknown and preserve application health; investigate Collector/exporter queue and credentials.

## 13. Lab and assessment

The [complete lab](labs/111-enterprise-python-architecture-project-foundations-sre-dbre-lab.md) and [offline Python project](labs/111/README.md) implement validated dependency topology, per-edge timeout/concurrency/retry contracts, connection budget checks, queue admission, p99/SLO analysis, identity/rotation/trace/rollback gates, synthetic failure classification and automated tests.

**Validation boundary:** The Chapter 111 project has no live API, Kafka consumer, database drivers, Kubernetes manifests, OTel exporter or production mutations. Test code is published; integration tests, architecture/security review and production acceptance remain pending.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [typing — Support for type hints][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. AWS — [REL13-BP01 Define recovery objectives for downtime and data loss - AWS Well-Architected Framework (2023-04-10)][doc-3]
4. Google SRE — [Google SRE - Continuous Improvement To Get Reliability][doc-4]
5. Helm — [Charts][doc-5]
6. PostgreSQL current — [Continuous Archiving and Point-in-Time Recovery (PITR)][doc-6]
7. PostgreSQL current — [Connections and Authentication][doc-7]
8. OpenSearch — [Manage Aliases API][doc-8]
9. Elastic — [Size your Elasticsearch shards][doc-9]
10. MongoDB — [TTL Indexes - Database Manual - MongoDB Docs][doc-10]
11. MongoDB — [Atomicity and Transactions - Database Manual - MongoDB Docs][doc-11]
12. MongoDB — [Write Concern - Database Manual - MongoDB Docs][doc-12]
13. Redis — [INFO][doc-13]
14. Redis — [Key eviction][doc-14]
15. AWS — [Transactional outbox pattern - AWS Prescriptive Guidance][doc-15]
16. Apache Kafka 4.1 — [Monitoring][doc-16]
17. Apache Kafka 4.1 — [Producer Configs][doc-17]
18. Google Cloud — [About Workload Identity Federation for GKE | GKE security | Google Cloud Documentation][doc-18]
19. Microsoft Learn — [Use a Microsoft Entra Workload ID on Azure Kubernetes Service (AKS) - Azure Kubernetes Service][doc-19]
20. Kubernetes — [Liveness, Readiness, and Startup Probes][doc-20]
21. AWS — [Learn how EKS Pod Identity grants pods access to AWS services - Amazon EKS][doc-21]
22. Kubernetes — [Role Based Access Control Good Practices][doc-22]
23. OWASP — [Secrets Management - OWASP Cheat Sheet Series][doc-23]

### Additional reading for the chapter and lab

24. Google SRE — [Google SRE: Load Balancing with Client Side Throttling][doc-24]
25. Python 3.12 — [unittest — Unit testing framework][doc-25]
26. GitHub — [Building and testing Python - GitHub Docs][doc-26]
27. Python 3.12 — [Coroutines and Tasks][doc-27]
28. AWS Builders’ Library — [Timeouts, retries, and backoff with jitter][doc-28]
29. PostgreSQL current — [Transaction Isolation][doc-29]
30. PgBouncer — [PgBouncer features][doc-30]
31. Elastic — [Bulk index or delete documents][doc-31]
32. OpenSearch — [Bulk API][doc-32]
33. Elastic — [Elasticsearch Python client][doc-33]
34. Elastic — [Aliases][doc-34]
35. MongoDB — [Replica Set Elections - Database Manual - MongoDB Docs][doc-35]
36. MongoDB — [Connection Pools - PyMongo Driver - MongoDB Docs][doc-36]
37. Redis — [EXPIRE][doc-37]
38. Redis — [Redis replication][doc-38]
39. Apache Kafka 4.1 — [KafkaConsumer (clients 4.1.2 API)][doc-39]
40. Apache Kafka 4.1 — [Design][doc-40]
41. Kubernetes — [Deployments][doc-41]
42. Kubernetes — [Disruptions][doc-42]
43. OpenTelemetry — [Instrumentation][doc-43]
44. Prometheus — [Histograms and summaries][doc-44]
45. Prometheus — [Alerting rules][doc-45]
46. OpenTelemetry — [Collector][doc-46]
47. OWASP — [Authorization - OWASP Cheat Sheet Series][doc-47]
48. OWASP — [Logging - OWASP Cheat Sheet Series][doc-48]
49. Google SRE — [Google SRE - Root Cause Analysis for Probing Incident][doc-49]
50. Google SRE — [Google SRE - Production Readiness Review: Engagement Insight][doc-50]
51. Python 3.12 — [unittest.mock — mock object library][doc-51]
52. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-52]

[doc-1]: https://docs.python.org/3.12/library/typing.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://docs.aws.amazon.com/wellarchitected/2023-04-10/framework/rel_planning_for_recovery_objective_defined_recovery.html
[doc-4]: https://sre.google/workbook/implementing-slos/
[doc-5]: https://helm.sh/docs/topics/charts/
[doc-6]: https://www.postgresql.org/docs/current/continuous-archiving.html
[doc-7]: https://www.postgresql.org/docs/current/runtime-config-connection.html
[doc-8]: https://docs.opensearch.org/latest/api-reference/alias/aliases-api/
[doc-9]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/size-shards
[doc-10]: https://www.mongodb.com/docs/manual/core/index-ttl/
[doc-11]: https://www.mongodb.com/docs/manual/core/write-operations-atomicity/
[doc-12]: https://www.mongodb.com/docs/manual/reference/write-concern/
[doc-13]: https://redis.io/docs/latest/commands/info/
[doc-14]: https://redis.io/docs/latest/develop/reference/eviction/
[doc-15]: https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html
[doc-16]: https://kafka.apache.org/41/operations/monitoring/
[doc-17]: https://kafka.apache.org/41/configuration/producer-configs/
[doc-18]: https://cloud.google.com/kubernetes-engine/docs/concepts/workload-identity
[doc-19]: https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview
[doc-20]: https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/
[doc-21]: https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html
[doc-22]: https://kubernetes.io/docs/concepts/security/rbac-good-practices/
[doc-23]: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
[doc-24]: https://sre.google/sre-book/handling-overload/
[doc-25]: https://docs.python.org/3.12/library/unittest.html
[doc-26]: https://docs.github.com/en/actions/tutorials/build-and-test-code/python
[doc-27]: https://docs.python.org/3.12/library/asyncio-task.html
[doc-28]: https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/
[doc-29]: https://www.postgresql.org/docs/current/transaction-iso.html
[doc-30]: https://www.pgbouncer.org/features.html
[doc-31]: https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-bulk
[doc-32]: https://docs.opensearch.org/latest/api-reference/document-apis/bulk/
[doc-33]: https://www.elastic.co/docs/reference/elasticsearch/clients/python
[doc-34]: https://www.elastic.co/docs/manage-data/data-store/aliases
[doc-35]: https://www.mongodb.com/docs/manual/core/replica-set-elections/
[doc-36]: https://www.mongodb.com/docs/languages/python/pymongo-driver/current/connect/connection-options/connection-pools/
[doc-37]: https://redis.io/docs/latest/commands/expire/
[doc-38]: https://redis.io/docs/latest/operate/oss_and_stack/management/replication/
[doc-39]: https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html
[doc-40]: https://kafka.apache.org/41/design/design/
[doc-41]: https://kubernetes.io/docs/concepts/workloads/controllers/deployment/
[doc-42]: https://kubernetes.io/docs/concepts/workloads/pods/disruptions/
[doc-43]: https://opentelemetry.io/docs/languages/python/instrumentation/
[doc-44]: https://prometheus.io/docs/practices/histograms/
[doc-45]: https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/
[doc-46]: https://opentelemetry.io/docs/collector/
[doc-47]: https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html
[doc-48]: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
[doc-49]: https://sre.google/workbook/incident-response/
[doc-50]: https://sre.google/sre-book/evolving-sre-engagement-model/
[doc-51]: https://docs.python.org/3.12/library/unittest.mock.html
[doc-52]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax

---

[Previous · 110](../11-production-security-performance/110-python-production-security-performance-reliability-capstone.md) · [Part 12 directory](../README.md#part-12) · [Next · 112](112-enterprise-python-api-services-contracts-data-access-integration.md)
