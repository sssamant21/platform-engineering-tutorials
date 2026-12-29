# Chapter 114 — Enterprise Python Data Pipeline Orchestration, CDC Reconciliation and Recovery

## Local exercise

Reconcile yesterday’s catalog with today’s edits. Stop halfway and resume from a checkpoint. Compare with an uninterrupted run.

## Resume a catalog update

```python
edits = [("Atlas", 2), ("Poems", 1), ("Birds", 3), ("Atlas", 4)]

def apply(catalog, start, stop):
    for index in range(start, stop):
        title, copies = edits[index]
        catalog[title] = copies
    return stop

catalog = {"Atlas": 1}
expected = catalog.copy()
apply(expected, 0, len(edits))
checkpoint = apply(catalog, 0, 2)
print(checkpoint)
apply(catalog, checkpoint, len(edits))
print(catalog == expected)
```

Expected output

```text
2
True
```

In this loop the checkpoint is the next index to read. The extended lab stores the last completed offset instead. Add one there to resume its consecutive inputs. After two edits the next index is 2. Try pausing at index 1. In the optional lab, offsets are consecutive by design. A failed write must be retried before advancing to another record.

The range type represents an integer sequence. ([1][doc-1]) A positive-step range excludes its stop value. ([2][doc-2])

[Python reference · functions](https://docs.python.org/3.12/library/functions.html) · [Community library](community-library/README.md)

[Course directory](../README.md) · [Extended lab](labs/114-data-pipeline-orchestration-cdc-reconciliation-recovery-sre-dbre-lab.md) · [Next example](115-enterprise-python-observability-slos-incident-response-reliability-operations.md)

## Optional engineering extension

**Part 12 — Enterprise Capstone Projects | Chapter 114/120 | Python 3.11+**

[Complete SRE/DBRE lab](labs/114-data-pipeline-orchestration-cdc-reconciliation-recovery-sre-dbre-lab.md) · [Executable offline project](labs/114/README.md)

## Learning objectives

Design recoverable Python data pipelines with dependency-aware orchestration, incremental extraction, PostgreSQL/MongoDB change data capture, Kafka event transport, Elasticsearch/OpenSearch search projections, Snowflake analytical loading, checkpointing, idempotency, reconciliation, backfill, observability and disaster recovery. Understand the difference between an offline teaching model and live transactional/durable systems.

## Architecture

```text
 PostgreSQL OLTP / outbox             MongoDB change streams
      | WAL logical decoding                 | resume tokens
      v                                      v
 Debezium/CDC connector               MongoDB CDC connector
      |                                      |
      +----------> Kafka topics <------------+
                         |
                Python orchestration
        plan -> extract -> validate -> transform
                         |
            idempotent projection workers
                  |                 |
       Elasticsearch/OpenSearch   Snowflake
          alias/versioning        staging/MERGE
                  |                 |
                  +---- reconciliation ----+
                            |
             alerts / checkpoints / audit
```

**Source-of-truth and boundary:** PostgreSQL and MongoDB own their respective business entities; Kafka transports events; Elasticsearch is a derived search projection; Snowflake is an analytical target. Choose source precedence explicitly when entities overlap. Do not imply that independent PostgreSQL and MongoDB commits are atomic.

The outbox pattern stores the event and business update in one transaction. ([3][doc-3])

## 1. Orchestration architecture

Represent workflows as DAGs with declared dependencies, retry policy, scheduling, idempotency, owner, SLA and rollback. Distinguish event-driven streaming from batch workflows. Use an orchestrator such as Airflow, Dagster or Argo Workflows when appropriate; avoid building an undocumented scheduler inside an API pod. Separate control plane (schedules, metadata, state) from data plane (workers, connectors, storage). Use least-privilege workload identities, bounded task queues and resource quotas. ()

DAG tasks can declare dependencies on other tasks. ([4][doc-4]) Airflow uses a DAG to organize tasks and their dependencies. ([5][doc-5])

## 2. Incremental pipelines and CDC

For PostgreSQL, use a reviewed logical decoding connector, publication/replication slot and durable offsets. Track WAL retention, slot lag, schema changes, transaction ordering and snapshot-to-stream transition. For MongoDB, use change streams and resume tokens with appropriate majority commit semantics and oplog retention. Define what happens when a resume token expires or a replication slot is lost: stop, assess the gap, perform approved snapshot/backfill and reconcile before declaring recovery.

**Important:** A monotonically increasing integer in the offline lab is an illustrative sequence. Real PostgreSQL LSNs, Kafka offsets and MongoDB resume tokens are different types and must not be conflated or advanced interchangeably.

Debezium uses PostgreSQL logical replication slots to read changes. ([6][doc-6]) A change stream can resume from a valid resume token. ([7][doc-7])

## 3. Kafka transport and ordering

Partition by stable entity key when per-entity order matters. Record topic, partition, offset, event ID, source position, schema version and event timestamp. Commit consumer offsets only after durable side effects or durable failure quarantine. Handle rebalances, duplicates, poison messages, retries and schema compatibility. Exactly-once guarantees are scoped; external Elasticsearch and Snowflake writes need idempotency/reconciliation.

A Kafka offset identifies a position within a partition. ([8][doc-8]) The Java consumer supports synchronous offset commits. ([9][doc-9])

## 4. Checkpointing and idempotency

Store checkpoints durably with ownership/lease fencing and compare-and-swap or transactional commit as needed. Advance only after verified sink completion; never advance beyond a failed event. Preserve replayability, event IDs, per-entity versions and audit evidence. A sink that succeeded before a downstream failure must tolerate replay. The offline `Pipeline` models this with a checkpoint that does not advance on simulated sink failure; it is not crash-safe and not atomic across sinks.

## 5. Elasticsearch/OpenSearch projection

Use versioned mappings, index aliases, external version or equivalent ordering guard, bounded bulk indexing, refresh policy and dead-letter handling. Compare authoritative source revisions and counts with index state. For rebuilds, create a new index, backfill, replay tail changes, validate, then atomically swap aliases where supported. Monitor shard size, merge pressure, disk IOPS, rejections and indexing lag.

An OpenSearch bulk response can contain individual operation failures. ([10][doc-10]) Elasticsearch bulk requests can report failures for individual actions. ([11][doc-11])

## 6. Snowflake analytical load

Stage events/files with immutable batch IDs and manifest checksums. Validate schema and types, then use reviewed `COPY INTO` and `MERGE` patterns for idempotent incremental application, including delete semantics and late-arriving updates. Avoid assuming that stream/task history alone provides permanent recovery. Track warehouse cost, task lag, query history, rejected rows, ingestion duplicates and table reconciliation. A `MERGE` must have a unique deterministic source key; deduplicate source batches to avoid ambiguous matches.

COPY INTO loads staged files into a Snowflake table. ([12][doc-12])

## 7. Backfills and recovery

Plan bounded time/offset ranges, batch size, rate limits, priority, snapshot consistency and dependency load. Do not overwrite newer state with older backfill data. Reconcile by entity key, version, row counts and optionally canonical content hash, accounting for legitimate schema transforms and eventual-consistency windows. For partial failure, replay from last durable checkpoint, deduplicate already applied sinks, quarantine poison events and verify convergence before resuming normal throughput.

## 8. Data quality and reconciliation

Compare missing, extra and mismatched records. Define normalization for nulls, timestamps, arrays, numeric precision and tombstones. Reconciliation should generate evidence, not silently mutate production data. Require approval for bulk repairs, record before/after snapshots, and keep an immutable audit trail. A clean count alone does not prove data equivalence.

## 9. Observability, SLO and error budgets

Track source-to-target freshness, CDC lag (LSN/resume-token progress), Kafka event age and consumer lag, task duration/retries, DLQ count, missing/mismatched record count, Elasticsearch index lag, Snowflake load latency, failed `MERGE` and storage/compute cost. Use OTel trace links between batch/event stages, redacted logs, Prometheus RED/USE metrics and low-cardinality labels. Example SLI: fraction of eligible changes visible in each target within an agreed interval. Mark telemetry gaps unknown rather than pass. ()

Kafka exposes consumer lag metrics for monitoring. ([13][doc-13]) An SLO leaves an error budget for events that miss the target. ([14][doc-14])

## 10. Security and compliance

Use TLS, cloud workload identity, narrow DB publication/change-stream permissions, Kafka ACLs, Snowflake role segregation and encrypted staging. Prevent PHI/PII leakage into logs, DLQ and tracing attributes. Protect CDC credentials and Snowflake keys with approved secret management. Retain evidence and apply access controls to replay/backfill operations.

## 11. Production runbooks

**PostgreSQL slot lag/WAL growth:** inspect replication slots, retained WAL, connector state and disk; restore connector and checkpoint safely, never drop slots without recovery analysis.

**MongoDB resume failure:** inspect change stream token age, oplog window and replica health; rebuild snapshot and resume with reconciliation.

**Kafka lag:** inspect partition skew, worker throughput, DB pool waits and rebalances; bound replay rate.

**Elasticsearch drift:** compare source revisions, reindex into new alias target, replay tail and validate before swap.

**Snowflake load failure:** inspect stage manifest, load history, rejected rows, `MERGE` duplicates and task history; retry idempotently.

**Checkpoint corruption:** stop writers, restore verified durable checkpoint, fence old workers, replay and reconcile.

**Backfill overload:** throttle workers, monitor DB IO/CPU and pause safely; preserve progress.

**Cross-region recovery:** validate source fencing, offset continuity, RPO/RTO and sink consistency before reopening writes.

Logical replication slots retain information needed by consumers. ([15][doc-15])

## 12. Executable lab and assessment

The [complete lab](labs/114-data-pipeline-orchestration-cdc-reconciliation-recovery-sre-dbre-lab.md) and [offline Python project](labs/114/README.md) implement a DAG planner, event validation, source-specific checkpoints, per-entity versioned projections, simulated sink failures, safe replay, reconciliation, bounded backfill ranges, advisory release gates and automated tests.

**Validation boundary:** No actual CDC connectors, PostgreSQL/MongoDB/Snowflake/Elasticsearch drivers, Kafka broker, production write, orchestration engine or network access are included. Test source is published; CI, live integrations and security/operational acceptance remain pending.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [Built-in Functions][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. AWS — [Transactional outbox pattern - AWS Prescriptive Guidance][doc-3]
4. Argo Workflows — [DAG - Argo Workflows - The workflow engine for Kubernetes][doc-4]
5. Apache Airflow — [Dags — Airflow 3.4.1 Documentation][doc-5]
6. Debezium — [Debezium connector for PostgreSQL][doc-6]
7. MongoDB — [MongoDB Change Streams - Database Manual - MongoDB Docs][doc-7]
8. Apache Kafka 4.1 — [Design][doc-8]
9. Apache Kafka 4.1 — [KafkaConsumer (clients 4.1.2 API)][doc-9]
10. OpenSearch — [Bulk API][doc-10]
11. Elastic — [Bulk index or delete documents][doc-11]
12. Snowflake — [COPY INTO table][doc-12]
13. Apache Kafka 4.1 — [Monitoring][doc-13]
14. Google SRE — [Google SRE - Continuous Improvement To Get Reliability][doc-14]
15. PostgreSQL current — [Logical Decoding Concepts][doc-15]

### Additional reading for the chapter and lab

16. Python 3.12 — [graphlib — Functionality to operate with graph-like structures][doc-16]
17. Google SRE — [Google SRE: Load Balancing with Client Side Throttling][doc-17]
18. Dagster — [Assets][doc-18]
19. Elastic — [Aliases][doc-19]
20. Elastic — [Reindex documents][doc-20]
21. Snowflake — [MERGE][doc-21]
22. Snowflake — [Introduction to streams][doc-22]
23. OpenTelemetry — [Instrumentation][doc-23]
24. Prometheus — [Metric and label naming][doc-24]
25. OpenTelemetry — [Traces][doc-25]
26. OWASP — [Authorization - OWASP Cheat Sheet Series][doc-26]
27. OWASP — [Logging - OWASP Cheat Sheet Series][doc-27]
28. Google SRE — [Google SRE - Root Cause Analysis for Probing Incident][doc-28]
29. Python 3.12 — [unittest — Unit testing framework][doc-29]
30. Google SRE — [Google SRE - Production Readiness Review: Engagement Insight][doc-30]
31. GitHub — [Building and testing Python - GitHub Docs][doc-31]
32. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-32]

[doc-1]: https://docs.python.org/3.12/library/functions.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html
[doc-4]: https://argo-workflows.readthedocs.io/en/latest/walk-through/dag/
[doc-5]: https://airflow.apache.org/docs/apache-airflow/stable/core-concepts/dags.html
[doc-6]: https://debezium.io/documentation/reference/stable/connectors/postgresql.html
[doc-7]: https://www.mongodb.com/docs/manual/changeStreams/
[doc-8]: https://kafka.apache.org/41/design/design/
[doc-9]: https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html
[doc-10]: https://docs.opensearch.org/latest/api-reference/document-apis/bulk/
[doc-11]: https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-bulk
[doc-12]: https://docs.snowflake.com/en/sql-reference/sql/copy-into-table
[doc-13]: https://kafka.apache.org/41/operations/monitoring/
[doc-14]: https://sre.google/workbook/implementing-slos/
[doc-15]: https://www.postgresql.org/docs/current/logicaldecoding-explanation.html
[doc-16]: https://docs.python.org/3.12/library/graphlib.html
[doc-17]: https://sre.google/sre-book/handling-overload/
[doc-18]: https://docs.dagster.io/guides/build/assets
[doc-19]: https://www.elastic.co/docs/manage-data/data-store/aliases
[doc-20]: https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-reindex
[doc-21]: https://docs.snowflake.com/en/sql-reference/sql/merge
[doc-22]: https://docs.snowflake.com/en/user-guide/streams-intro
[doc-23]: https://opentelemetry.io/docs/languages/python/instrumentation/
[doc-24]: https://prometheus.io/docs/practices/naming/
[doc-25]: https://opentelemetry.io/docs/concepts/signals/traces/
[doc-26]: https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html
[doc-27]: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
[doc-28]: https://sre.google/workbook/incident-response/
[doc-29]: https://docs.python.org/3.12/library/unittest.html
[doc-30]: https://sre.google/sre-book/evolving-sre-engagement-model/
[doc-31]: https://docs.github.com/en/actions/tutorials/build-and-test-code/python
[doc-32]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax

---

[Previous · 113](113-enterprise-python-event-driven-workers-kafka-reliable-data-pipelines.md) · [Part 12 directory](../README.md#part-12) · [Next · 115](115-enterprise-python-observability-slos-incident-response-reliability-operations.md)
