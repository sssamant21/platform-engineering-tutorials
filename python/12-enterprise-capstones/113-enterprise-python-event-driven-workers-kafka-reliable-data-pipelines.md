# Chapter 113 — Enterprise Python Event-Driven Workers, Kafka Integration and Reliable Data Pipelines

## Local exercise

Replay a list of book-return events. Use event IDs so a duplicated message only increases available stock once.

## Count one return once

```python
stock = {"Atlas": 0}
seen = {}
for event, title in [("R1", "Atlas"), ("R1", "Atlas")]:
    if event in seen:
        if seen[event] != title:
            raise ValueError("Conflicting return")
        continue
    stock[title] += 1
    seen[event] = title
print(stock)
```

Expected output

```text
{'Atlas': 1}
```

The second message describes the same return. Change only its title to trigger the error. After a restart the dictionary would be empty. The final project stores IDs in SQLite and also checks the loan number. ()

The in operator checks whether an element belongs to a set. ([1][doc-1])

[Python reference · stdtypes](https://docs.python.org/3.12/library/stdtypes.html) · [Community library](community-library/README.md)

[Course directory](../README.md) · [Extended lab](labs/113-event-driven-kafka-reliable-pipelines-sre-dbre-lab.md) · [Next example](114-enterprise-python-data-pipeline-orchestration-cdc-reconciliation-recovery.md)

## Optional engineering extension

**Part 12 — Enterprise Capstone Projects | Chapter 113/120 | Python 3.11+**

[Complete SRE/DBRE lab](labs/113-event-driven-kafka-reliable-pipelines-sre-dbre-lab.md) · [Executable offline project](labs/113/README.md)

## Objectives

Design and operate reliable Python Kafka producers/consumers and event-driven workers. Cover topics, partitions, ordering, offsets, consumer groups, delivery guarantees, idempotency, transactional outbox, CDC, backpressure, retries, DLQ, schema evolution, observability, SLOs and incident response. Implement a deterministic standard-library simulator and tests, then design a separately authorized staging integration.

## Architecture

```text
Python API -> PostgreSQL transaction: business row + outbox row
                                          |
                      CDC connector / polling publisher
                                          |
                              Kafka topic partitions
                                          |
                       Python consumer group (workers)
                         |              |            |
                 idempotency store  DLQ/retry     derived stores
                         |              |      Elasticsearch/MongoDB
                         +--------------+
                              |
                OTel traces + metrics + structured logs
                              |
            lag, failures, retries, age, error budget alerts
```

**Critical guarantee:** A relational business update and its outbox entry can share one database transaction. Publishing from the outbox to Kafka is usually at least once, so downstream handlers must be idempotent. The simulator's in-memory `Outbox.commit` is a teaching model, **not a real database transaction**.

The outbox pattern stores the event and business update in one transaction. ([2][doc-2])

## 1. Kafka topics, partitions and producers

Choose partition count from throughput, consumer parallelism, ordering requirements and growth. A key-based partitioner keeps events for one aggregate together within a topic under a stable partitioning scheme; adding partitions may remap keys, so plan migration. Define replication factor, `min.insync.replicas`, `acks=all`, producer idempotence, batching, compression and delivery timeouts. Kafka producer acknowledgment is not proof that a downstream business operation completed. Secure brokers with TLS, SASL/IAM as appropriate, ACLs and secret rotation.

For production Python, use an actively maintained Kafka client (such as `confluent-kafka`) with explicit configuration, callbacks and bounded producer buffers. Do not hardcode secrets or blindly retry non-idempotent side effects.

The Confluent Python client provides producer and consumer APIs. ([3][doc-3]) The acks setting determines the acknowledgments the Kafka producer waits for. ([4][doc-4])

Kafka orders records within a partition. ([5][doc-5])

## 2. Consumers, offsets and ordering

Consumer groups divide partitions among members. Each record has an offset within its partition. Offsets can have gaps. Commit the next position to resume from. The simulator uses consecutive positions and stores 1 after completing record 0. Commit offsets **after** durable processing and idempotency evidence; avoid committing ahead of effects. Handle rebalances, cooperative assignment, graceful shutdown and in-flight work. Distinguish consumer position, committed offset, end offset and consumer lag. Kafka ordering is per partition, not global. Concurrent processing of one partition requires a careful commit frontier and ordering policy.

The offline consumer uses a single sequential loop per partition; it is not thread-safe or crash-durable. Its synthetic DLQ behavior advances past the failed record after recording an in-memory DLQ entry; **production must durably publish the DLQ record or persist failure state before advancing the offset**.

Kafka exposes consumer lag metrics for monitoring. ([6][doc-6]) The Java consumer supports synchronous offset commits. ([7][doc-7])

## 3. Delivery semantics and idempotency

At-most-once can lose events; at-least-once can duplicate; exactly-once claims are scoped to particular Kafka transactional flows and do not automatically cover external PostgreSQL, Elasticsearch, MongoDB, Redis or HTTP side effects. Use event IDs, aggregate versions, unique constraints and idempotency records with the same transaction as effects where possible. Treat uncertain outcomes as a reconciliation problem rather than automatic replay.

## 4. Transactional outbox and CDC

Write business state and outbox row in one PostgreSQL transaction. A publisher or CDC connector streams committed outbox changes into Kafka, with retries, checkpointing and replay. Debezium/Kafka Connect are examples, subject to deployment/version-specific support. Design schema, `event_id`, `aggregate_id`, aggregate version, timestamps, tenant, correlation IDs and payload version. Maintain retention, cleanup, ordering, replication slot/WAL monitoring, connector restart and backfill plans. Avoid unsafe direct dual writes (DB then Kafka) without recovery logic.

Debezium uses PostgreSQL logical replication slots to read changes. ([8][doc-8]) The Debezium outbox router maps outbox records to events. ([9][doc-9])

## 5. Python worker architecture

Separate polling, decoding, validation, domain processing, persistence and offset management. Use typed schemas, bounded concurrency, cooperative cancellation and graceful shutdown. Check the client and consumer group protocol first. With Kafka’s consumer group protocol, the broker controls heartbeat interval and session timeout. For the classic protocol configure those on the client. Review `max.poll.interval.ms`, heartbeat/session timeouts, fetch sizes and batch sizes to match processing time. Avoid CPU-bound work blocking heartbeats; isolate expensive transforms into worker pools. Use sequential processing per key or partition to preserve order. Bound queue length and message size to reduce memory pressure, and budget for in-flight work and client buffers.

Kafka bounds the interval between consumer polls with max.poll.interval.ms. ([10][doc-10]) An asyncio timeout context converts its cancellation into TimeoutError outside the context. ([11][doc-11])

## 6. Backpressure, retry and DLQ

Apply bounded in-flight messages, worker count, queue depth and retry budgets. Classify transient failures (broker unavailable, retryable DB timeout) separately from permanent errors (invalid schema, unauthorized tenant, poison message). Use exponential backoff with jitter and finite attempts; consider retry topics with delays while respecting partition-order semantics. A DLQ should include original topic/partition/offset, event ID, safe error category, attempt count and correlation ID, without secrets or sensitive payload leakage. Define DLQ ownership, retention, replay authorization and audit.

The offline lab models deterministic capped exponential delays, not real timers/jitter or Kafka retry topics. Production jitter must be added.

Jitter spreads retries over time. ([12][doc-12])

## 7. Schema governance and data consistency

Version event schemas with compatibility policy, schema registry, validation and contract tests. Plan rolling producer/consumer upgrades, unknown fields, tombstones, deletions and replay/backfill. For PostgreSQL->Kafka->Elasticsearch, index using aggregate version checks and reconciliation; protect against late events. For MongoDB and Redis projections, define eventual consistency SLOs, cache invalidation and source-of-truth recovery.

## 8. Observability and SLOs

Emit producer errors/retries, send latency, broker request throttling, consumer lag and **age of oldest unprocessed event**, rebalance frequency, batch duration, processing error rate, DLQ growth, outbox backlog/age, CDC connector lag, PostgreSQL replication-slot WAL retention and worker CPU/memory. Correlate HTTP request traces with Kafka propagation using safe headers. Define low-cardinality metrics and privacy-safe logs. Example SLI: fraction of valid events processed within 60 seconds; measure eligible events and time windows explicitly. Use burn-rate alerting and distinguish traffic spikes from stalled consumers. ()

An SLO leaves an error budget for events that miss the target. ([13][doc-13])

## 9. Security and deployment

Use separate producer/consumer identities and topic ACLs, encrypted broker connections, least-privilege database accounts, secret management, immutable image digests, Kubernetes resource requests/limits, HPA/KEDA based on justified lag signals, PDB and readiness. Limit aggregate DB connection pools as replicas scale. Review data classification before including patient/customer data in messages, traces or DLQ.

Kubernetes Secrets store sensitive data and require access controls. ([14][doc-14]) Limit access to secrets to the identities that need them. ([15][doc-15])

## 10. Incident response runbooks

**Consumer lag:** inspect end offsets vs committed offsets, partition skew, processing CPU, DB pool waits, rebalance frequency and autoscaling; throttle producers or scale carefully within partition and DB limits.

**Poison message:** classify permanent failure, preserve safe evidence, durably quarantine before committing and define controlled replay.

**Duplicate side effects:** verify idempotency keys/unique constraints and offset commit ordering; reconcile external effects before retry.

**Outbox backlog:** inspect source DB locks, polling/CDC connector state, replication slot WAL retention and Kafka producer errors; preserve ordering.

**Broker outage:** inspect ISR, leader election, network/TLS, buffer limits and retry amplification; avoid unbounded producer queues.

**Search projection drift:** compare authoritative PostgreSQL aggregate revisions to search index versions, replay safely and verify alias state.

**Kubernetes worker crash:** inspect OOM, CPU throttling, shutdown/rebalance behavior and duplicate processing; validate recovery.

Incident response roles separate coordination, communication and operations. ([16][doc-16])

## 11. Labs and acceptance

The [full lab](labs/113-event-driven-kafka-reliable-pipelines-sre-dbre-lab.md) and [executable project](labs/113/README.md) implement schema checks, deterministic partition routing, in-memory outbox, broker offsets, consumer idempotency, synthetic DLQ, lag, admission/backpressure, retry delays, SLO budget and automated tests.

**Validation boundary:** The simulator has no real Kafka broker, PostgreSQL transaction, Debezium connector, Kubernetes workload, network, durable DLQ, transactional offset commit or production mutation. Offline tests passed locally. CI, live integration, security review and operational acceptance remain pending.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Built-in Types][doc-1]
2. AWS — [Transactional outbox pattern - AWS Prescriptive Guidance][doc-2]
3. Confluent — [Python Client for Apache Kafka][doc-3]
4. Apache Kafka 4.1 — [Producer Configs][doc-4]
5. Apache Kafka 4.1 — [Design][doc-5]
6. Apache Kafka 4.1 — [Monitoring][doc-6]
7. Apache Kafka 4.1 — [KafkaConsumer (clients 4.1.2 API)][doc-7]
8. Debezium — [Debezium connector for PostgreSQL][doc-8]
9. Debezium — [Outbox Event Router][doc-9]
10. Apache Kafka 4.1 — [Consumer Configs][doc-10]
11. Python 3.12 — [Coroutines and Tasks][doc-11]
12. AWS Builders’ Library — [Timeouts, retries, and backoff with jitter][doc-12]
13. Google SRE — [Google SRE - Continuous Improvement To Get Reliability][doc-13]
14. Kubernetes — [Secrets][doc-14]
15. OWASP — [Secrets Management - OWASP Cheat Sheet Series][doc-15]
16. Google SRE — [Google SRE - Root Cause Analysis for Probing Incident][doc-16]

### Additional reading for the chapter and lab

17. Python 3.12 — [sqlite3 — DB-API 2.0 interface for SQLite databases][doc-17]
18. PostgreSQL current — [Logical Decoding Concepts][doc-18]
19. Google SRE — [Google SRE: Load Balancing with Client Side Throttling][doc-19]
20. Elastic — [Bulk index or delete documents][doc-20]
21. OpenSearch — [Bulk API][doc-21]
22. OpenTelemetry — [Instrumentation][doc-22]
23. OpenTelemetry — [Traces][doc-23]
24. Kubernetes — [Role Based Access Control Good Practices][doc-24]
25. Apache Kafka 4.1 — [Security Overview][doc-25]
26. Python 3.12 — [unittest — Unit testing framework][doc-26]
27. Google SRE — [Google SRE - Production Readiness Review: Engagement Insight][doc-27]
28. GitHub — [Building and testing Python - GitHub Docs][doc-28]
29. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-29]

[doc-1]: https://docs.python.org/3.12/library/stdtypes.html
[doc-2]: https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html
[doc-3]: https://docs.confluent.io/kafka-clients/python/current/overview.html
[doc-4]: https://kafka.apache.org/41/configuration/producer-configs/
[doc-5]: https://kafka.apache.org/41/design/design/
[doc-6]: https://kafka.apache.org/41/operations/monitoring/
[doc-7]: https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html
[doc-8]: https://debezium.io/documentation/reference/stable/connectors/postgresql.html
[doc-9]: https://debezium.io/documentation/reference/stable/transformations/outbox-event-router.html
[doc-10]: https://kafka.apache.org/41/configuration/consumer-configs/
[doc-11]: https://docs.python.org/3.12/library/asyncio-task.html
[doc-12]: https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/
[doc-13]: https://sre.google/workbook/implementing-slos/
[doc-14]: https://kubernetes.io/docs/concepts/configuration/secret/
[doc-15]: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
[doc-16]: https://sre.google/workbook/incident-response/
[doc-17]: https://docs.python.org/3.12/library/sqlite3.html
[doc-18]: https://www.postgresql.org/docs/current/logicaldecoding-explanation.html
[doc-19]: https://sre.google/sre-book/handling-overload/
[doc-20]: https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-bulk
[doc-21]: https://docs.opensearch.org/latest/api-reference/document-apis/bulk/
[doc-22]: https://opentelemetry.io/docs/languages/python/instrumentation/
[doc-23]: https://opentelemetry.io/docs/concepts/signals/traces/
[doc-24]: https://kubernetes.io/docs/concepts/security/rbac-good-practices/
[doc-25]: https://kafka.apache.org/41/security/security-overview/
[doc-26]: https://docs.python.org/3.12/library/unittest.html
[doc-27]: https://sre.google/sre-book/evolving-sre-engagement-model/
[doc-28]: https://docs.github.com/en/actions/tutorials/build-and-test-code/python
[doc-29]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax

---

[Previous · 112](112-enterprise-python-api-services-contracts-data-access-integration.md) · [Part 12 directory](../README.md#part-12) · [Next · 114](114-enterprise-python-data-pipeline-orchestration-cdc-reconciliation-recovery.md)
