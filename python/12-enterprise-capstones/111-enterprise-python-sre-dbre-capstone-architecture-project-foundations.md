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

The rule needs a function that returns a count. The dictionary supplies it here. Try an unknown title. A missing entry raises KeyError, which is different from a known book with zero copies. ([1][doc-1], [2][doc-2])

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

Separate request paths from asynchronous workers; isolate pool budgets, secrets, service accounts and namespaces. A Kubernetes Deployment is appropriate for stateless API/worker pods; persistent data services usually have separate managed or operator-controlled lifecycles. ([5][doc-5])

Sources [3][doc-3], [4][doc-4]

## 1. Requirements and architecture decisions

Define functional requirements (read/write APIs, search, document access, cache, event processing) and nonfunctional requirements (availability, p99 latency, RPO/RTO, throughput, durability, compliance, multi-tenancy, cost and recoverability). Record architecture decision records (ADRs): chosen data ownership, eventual consistency, delivery semantics, retry policy, cloud/provider, encryption, backup and rollback. Build dependency maps and failure mode analysis before implementation. ([7][doc-7])

**Sample objectives (illustrative, not verified):** API p99 under 200 ms for a specified request class; availability SLO 99.9% monthly; maximum API inflight 50 per pod; Kafka lag within an agreed window; documented PostgreSQL restore RPO/RTO. Real targets require workload baselines and business approval.

Sources [6][doc-6]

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

Sources [8][doc-8], [9][doc-9] · Product documentation [10][doc-10]

## 3. Python API and worker design

Prefer an async-capable web framework where appropriate; do not block the event loop with synchronous database clients. Separate authentication, input validation, request correlation, domain services and persistence adapters. Use bounded async semaphores and thread/process pools. Define idempotency keys, deadlines, per-dependency connection pools, cancellation and graceful shutdown.

Kafka workers must control inflight messages, partition ordering, offset commits and rebalance handling. At-least-once delivery can repeat a message. Make effects idempotent or deduplicate them transactionally. The scope of exactly-once semantics depends on end-to-end system boundaries, not Kafka configuration alone.

Sources [11][doc-11], [12][doc-12], [4][doc-4]

## 4. PostgreSQL integration

Use PostgreSQL as authoritative transactional storage for explicitly owned entities. Define migrations, isolation levels, indexes, pool limits, statement timeouts, TLS, IAM/secret rotation, replication, PITR and connection budgets. With one pool per process, estimate peak client connections as replicas × processes per replica × maximum connections per pool. Sum across services and include surge replicas during deployments. Reserve capacity for maintenance and administrators. If a proxy multiplexes connections, calculate client and server limits separately. Monitor `pg_stat_activity`, lock waits, slow queries, WAL and replica lag. ([13][doc-13], [14][doc-14])

Sources [15][doc-15] · Product documentation [16][doc-16]

## 5. Elasticsearch/OpenSearch integration

Use search indexes as derived projections, not the transactional source of truth. Define index mappings, analyzers, shard sizes, alias-based versioned rollouts, refresh strategy and reindex workflows. Protect cluster capacity with bounded fanout, `search_after` for deep pagination, query timeouts and retries with jitter for retryable rejections. Monitor search threadpool rejections, fetch latency, disk IOPS, shard growth and merge pressure. ([17][doc-17])

Sources [18][doc-18] · Product documentation [19][doc-19], [20][doc-20], [21][doc-21], [22][doc-22]

## 6. MongoDB integration

Own document-centric records and enforce schema validation, index design, TTL/retention, read/write concern, driver pool caps, replica-set failover and backups. Avoid cross-database dual writes without an outbox/CDC or compensating reconciliation design. Monitor WiredTiger cache/eviction, query plans, replication lag, connection wait and oplog retention. ([23][doc-23], [24][doc-24])

Product documentation [25][doc-25], [26][doc-26], [27][doc-27]

## 7. Redis integration

Treat Redis as a cache or explicitly designed state service, not a substitute for transactional durability. Define key namespaces, TTL, invalidation, stampede protection, cache-aside/read-through/write-through tradeoffs and fail-open/fail-closed semantics. Monitor memory pressure, evictions, latency, hot keys and source DB overload during cache misses. ([28][doc-28], [29][doc-29])

Product documentation [30][doc-30], [31][doc-31]

## 8. Kafka integration

Define event schemas, compatibility, partitions, consumer groups, delivery guarantees, dead-letter policy, retry topics, idempotency, backpressure, offsets and lag SLOs. Use transactional outbox or CDC where data/event atomicity is required. Distinguish producer acknowledgment from downstream business completion. ([3][doc-3])

Sources [32][doc-32], [33][doc-33] · Product documentation [34][doc-34], [35][doc-35]

## 9. Kubernetes and cloud boundaries

Use namespace isolation, workload identity (IRSA/Pod Identity, Azure Workload Identity, GKE Workload Identity Federation), least-privilege RBAC, NetworkPolicies, secrets integration, resource requests/limits, HPA, PDBs, probes and topology spread. Separate app delivery from DB infrastructure lifecycle and apply GitOps review/approval. Define readiness that reflects the ability to serve traffic without cascading dependency checks. ([5][doc-5])

Sources [36][doc-36], [37][doc-37] · Product documentation [38][doc-38], [39][doc-39], [40][doc-40], [41][doc-41]

## 10. Observability and SRE reliability

Implement OTel spans across API, worker, database and messaging boundaries; structured redacted logs; Prometheus RED/USE metrics; service-level SLIs, SLOs and error budgets. Alert on sustained user impact, pool exhaustion, Kafka lag, disk latency, CPU throttling and data correctness. Use sampling and bounded labels to manage cardinality and privacy. Establish incident ownership, escalation, rollback, backup/restore drills and evidence retention.

Sources [42][doc-42], [43][doc-43], [6][doc-6] · Product documentation [44][doc-44], [45][doc-45]

## 11. Security and compliance

Threat-model ingress, CI/CD, identity, data stores and event pipelines. Apply TLS, encryption, secret rotation, dependency pinning, SBOM/provenance verification, audit logging and supply-chain policy gates. Handle PHI/PII according to applicable organizational controls. Fail closed when required evidence is unknown; no teaching simulator substitutes for real authentication or policy enforcement.

Sources [46][doc-46], [47][doc-47], [48][doc-48]

## 12. Architecture review and operational runbooks

**PostgreSQL saturation:** inspect connection pools, locks, slow queries, total replica demand; throttle API and recover without amplifying load.

**Elasticsearch rejection/IOPS:** inspect shard fanout, search rejection counters and disk latency; reduce page size/concurrency and validate search SLO.

**MongoDB failover:** check driver retry behavior, primary election, write concern and oplog; reconcile uncertain writes.

**Redis stampede:** bound cache misses, singleflight/hot-key protections and source DB concurrency.

**Kafka lag:** inspect consumer CPU, partition skew, rebalance, batch size and commit correctness.

**Kubernetes outage:** inspect deployment rollout, probes, HPA, CPU throttling, OOM and node availability; revert immutable image if necessary.

**Telemetry outage:** mark missing evidence unknown and preserve application health; investigate Collector/exporter queue and credentials.

Sources [49][doc-49], [50][doc-50]

## 13. Lab and assessment

The [complete lab](labs/111-enterprise-python-architecture-project-foundations-sre-dbre-lab.md) and [offline Python project](labs/111/README.md) implement validated dependency topology, per-edge timeout/concurrency/retry contracts, connection budget checks, queue admission, p99/SLO analysis, identity/rotation/trace/rollback gates, synthetic failure classification and automated tests.

**Validation boundary:** The Chapter 111 project has no live API, Kafka consumer, database drivers, Kubernetes manifests, OTel exporter or production mutations. Test code is published; integration tests, architecture/security review and production acceptance remain pending.

Sources [8][doc-8], [50][doc-50]

## Official references and further reading

Numbers in the text open the cited sources. Product links explain the tools used in examples. Sample data, thresholds and assessment rules are course choices.

1. Python 3.12 — [typing — Support for type hints][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. AWS — [Transactional outbox pattern - AWS Prescriptive Guidance][doc-3]
4. Google SRE — [Google SRE: Load Balancing with Client Side Throttling][doc-4]
5. Kubernetes — [Liveness, Readiness, and Startup Probes][doc-5]
6. Google SRE — [Google SRE - Continuous Improvement To Get Reliability][doc-6]
7. AWS — [REL13-BP01 Define recovery objectives for downtime and data loss - AWS Well-Architected Framework (2023-04-10)][doc-7]
8. Python 3.12 — [unittest — Unit testing framework][doc-8]
9. GitHub — [Building and testing Python - GitHub Docs][doc-9]
10. Helm — [Charts][doc-10]
11. Python 3.12 — [Coroutines and Tasks][doc-11]
12. AWS Builders’ Library — [Timeouts, retries, and backoff with jitter][doc-12]
13. PostgreSQL current — [Connections and Authentication][doc-13]
14. PostgreSQL current — [Transaction Isolation][doc-14]
15. PgBouncer — [PgBouncer features][doc-15]
16. PostgreSQL current — [Continuous Archiving and Point-in-Time Recovery (PITR)][doc-16]
17. Elastic — [Bulk index or delete documents][doc-17]
18. OpenSearch — [Bulk API][doc-18]
19. Elastic — [Elasticsearch Python client][doc-19]
20. Elastic — [Aliases][doc-20]
21. Elastic — [Size your Elasticsearch shards][doc-21]
22. OpenSearch — [Manage Aliases API][doc-22]
23. MongoDB — [Atomicity and Transactions - Database Manual - MongoDB Docs][doc-23]
24. MongoDB — [Replica Set Elections - Database Manual - MongoDB Docs][doc-24]
25. MongoDB — [TTL Indexes - Database Manual - MongoDB Docs][doc-25]
26. MongoDB — [Write Concern - Database Manual - MongoDB Docs][doc-26]
27. MongoDB — [Connection Pools - PyMongo Driver - MongoDB Docs][doc-27]
28. Redis — [EXPIRE][doc-28]
29. Redis — [Redis replication][doc-29]
30. Redis — [Key eviction][doc-30]
31. Redis — [INFO][doc-31]
32. Apache Kafka 4.1 — [KafkaConsumer (clients 4.1.2 API)][doc-32]
33. Apache Kafka 4.1 — [Design][doc-33]
34. Apache Kafka 4.1 — [Producer Configs][doc-34]
35. Apache Kafka 4.1 — [Monitoring][doc-35]
36. Kubernetes — [Role Based Access Control Good Practices][doc-36]
37. Kubernetes — [Deployments][doc-37]
38. Kubernetes — [Disruptions][doc-38]
39. AWS — [Learn how EKS Pod Identity grants pods access to AWS services - Amazon EKS][doc-39]
40. Microsoft Learn — [Use a Microsoft Entra Workload ID on Azure Kubernetes Service (AKS) - Azure Kubernetes Service][doc-40]
41. Google Cloud — [About Workload Identity Federation for GKE | GKE security | Google Cloud Documentation][doc-41]
42. OpenTelemetry — [Instrumentation][doc-42]
43. Prometheus — [Histograms and summaries][doc-43]
44. Prometheus — [Alerting rules][doc-44]
45. OpenTelemetry — [Collector][doc-45]
46. OWASP — [Authorization - OWASP Cheat Sheet Series][doc-46]
47. OWASP — [Logging - OWASP Cheat Sheet Series][doc-47]
48. OWASP — [Secrets Management - OWASP Cheat Sheet Series][doc-48]
49. Google SRE — [Google SRE - Root Cause Analysis for Probing Incident][doc-49]
50. Google SRE — [Google SRE - Production Readiness Review: Engagement Insight][doc-50]

### Additional reading for the chapter and lab

51. Python 3.12 — [unittest.mock — mock object library][doc-51]
52. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-52]

[doc-1]: https://docs.python.org/3.12/library/typing.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html
[doc-4]: https://sre.google/sre-book/handling-overload/
[doc-5]: https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/
[doc-6]: https://sre.google/workbook/implementing-slos/
[doc-7]: https://docs.aws.amazon.com/wellarchitected/2023-04-10/framework/rel_planning_for_recovery_objective_defined_recovery.html
[doc-8]: https://docs.python.org/3.12/library/unittest.html
[doc-9]: https://docs.github.com/en/actions/tutorials/build-and-test-code/python
[doc-10]: https://helm.sh/docs/topics/charts/
[doc-11]: https://docs.python.org/3.12/library/asyncio-task.html
[doc-12]: https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/
[doc-13]: https://www.postgresql.org/docs/current/runtime-config-connection.html
[doc-14]: https://www.postgresql.org/docs/current/transaction-iso.html
[doc-15]: https://www.pgbouncer.org/features.html
[doc-16]: https://www.postgresql.org/docs/current/continuous-archiving.html
[doc-17]: https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-bulk
[doc-18]: https://docs.opensearch.org/latest/api-reference/document-apis/bulk/
[doc-19]: https://www.elastic.co/docs/reference/elasticsearch/clients/python
[doc-20]: https://www.elastic.co/docs/manage-data/data-store/aliases
[doc-21]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/size-shards
[doc-22]: https://docs.opensearch.org/latest/api-reference/alias/aliases-api/
[doc-23]: https://www.mongodb.com/docs/manual/core/write-operations-atomicity/
[doc-24]: https://www.mongodb.com/docs/manual/core/replica-set-elections/
[doc-25]: https://www.mongodb.com/docs/manual/core/index-ttl/
[doc-26]: https://www.mongodb.com/docs/manual/reference/write-concern/
[doc-27]: https://www.mongodb.com/docs/languages/python/pymongo-driver/current/connect/connection-options/connection-pools/
[doc-28]: https://redis.io/docs/latest/commands/expire/
[doc-29]: https://redis.io/docs/latest/operate/oss_and_stack/management/replication/
[doc-30]: https://redis.io/docs/latest/develop/reference/eviction/
[doc-31]: https://redis.io/docs/latest/commands/info/
[doc-32]: https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html
[doc-33]: https://kafka.apache.org/41/design/design/
[doc-34]: https://kafka.apache.org/41/configuration/producer-configs/
[doc-35]: https://kafka.apache.org/41/operations/monitoring/
[doc-36]: https://kubernetes.io/docs/concepts/security/rbac-good-practices/
[doc-37]: https://kubernetes.io/docs/concepts/workloads/controllers/deployment/
[doc-38]: https://kubernetes.io/docs/concepts/workloads/pods/disruptions/
[doc-39]: https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html
[doc-40]: https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview
[doc-41]: https://cloud.google.com/kubernetes-engine/docs/concepts/workload-identity
[doc-42]: https://opentelemetry.io/docs/languages/python/instrumentation/
[doc-43]: https://prometheus.io/docs/practices/histograms/
[doc-44]: https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/
[doc-45]: https://opentelemetry.io/docs/collector/
[doc-46]: https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html
[doc-47]: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
[doc-48]: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
[doc-49]: https://sre.google/workbook/incident-response/
[doc-50]: https://sre.google/sre-book/evolving-sre-engagement-model/
[doc-51]: https://docs.python.org/3.12/library/unittest.mock.html
[doc-52]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax

---

[Previous · 110](../11-production-security-performance/110-python-production-security-performance-reliability-capstone.md) · [Part 12 directory](../README.md#part-12) · [Next · 112](112-enterprise-python-api-services-contracts-data-access-integration.md)
