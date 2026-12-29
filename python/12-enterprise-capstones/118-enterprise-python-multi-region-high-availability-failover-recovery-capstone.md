# Chapter 118 — Enterprise Python Multi-Region High Availability, Failover and Recovery Capstone

## Local exercise

Simulate two branches with separate catalog copies. Reject a stale copy during a switch and accept it after synchronization.

## Check the second branch

```python
from copy import deepcopy

primary = {"version": 2, "books": {"Atlas": 1}}
standby = {"version": 1, "books": {"Atlas": 2}}

def ready(candidate):
    return candidate == primary

print(ready(standby))
standby = deepcopy(primary)
print(ready(standby))
```

Expected output

```text
False
True
```

Both the revision and the data must match. Set only the version to 2 and try again. The deep copy keeps the two dictionaries independent. Actual failover also needs a way to prevent the old branch from accepting writes.

A deep copy recursively copies nested components, subject to type-specific behavior. ([1][doc-1]) A set holds distinct hashable objects and supports membership tests. ([2][doc-2])

[Python reference · copy](https://docs.python.org/3.12/library/copy.html) · [Community library](community-library/README.md)

[Course directory](../README.md) · [Extended lab](labs/118-multi-region-ha-failover-recovery-sre-dbre-lab.md) · [Next example](119-enterprise-python-production-readiness-chaos-reliability-acceptance-capstone.md)

## Optional engineering extension

**Part 12 — Enterprise Capstone Projects | Chapter 118/120 | Python 3.11+**

[Complete SRE/DBRE lab](labs/118-multi-region-ha-failover-recovery-sre-dbre-lab.md) · [Executable offline project](labs/118/README.md)

## Outcomes

Design multi-region Python platform architectures with active-passive and active-active routing, workload identity, quorum, lease-based leadership, fencing, split-brain prevention, safe failover, PostgreSQL/MongoDB/Kafka/Elasticsearch/Redis/Snowflake recovery integration, RPO/RTO measurement, chaos experiments, observability and audit-ready runbooks.

## Reference architecture

```text
               Global DNS / health-based traffic manager
                          |
              +-----------+-----------+
              |                       |
       Region A (primary)        Region B (standby)
       API / workers / K8s       API / workers / K8s
              |                       |
       PostgreSQL primary ---> async/sync replica (design dependent)
       MongoDB replica set ---> voting/replication topology
       Kafka cluster ---------> DR replication / offset translation
       Elasticsearch ---------> snapshots / CCR where licensed
       Redis -----------------> replica/rebuild strategy
       Snowflake -------------> replication/failover groups
              |                       |
              +---- independent witness/quorum ----+
                           |
               fenced writer epoch/lease
                           |
             OTel / SLO / lag / RPO / RTO evidence
```

## 1. Availability models

**Active-passive:** a single writable primary region and warm/hot standby. Simpler write ownership but promotion incurs RTO and replication lag can cause RPO. **Active-active:** multiple regions serve traffic; for multi-writer state require explicit conflict resolution, global ordering or partitioned ownership. Active-active APIs with a single-writer datastore are not multi-master data storage. Use region-local reads only with documented staleness budgets. Plan network partitions, region isolation, DNS TTL, client caches, load balancer health checks, cloud control-plane failure and data sovereignty.

## 2. Leader election, quorum and fencing

Use a proven distributed consensus system (e.g., etcd/Raft or supported datastore leader-election mechanism) rather than inventing election logic. A majority quorum prevents conflicting decisions in a properly configured consensus group. **Fencing is mandatory:** each new leader obtains a monotonically increasing epoch/token, and the storage/write path must reject stale epochs. Merely checking an in-memory lease is not sufficient for real split-brain prevention; fencing must be enforced by the authoritative sink or infrastructure. If quorum, epoch enforcement or old-writer isolation cannot be proved, do not promote. Clock skew, network partitions and delayed writes must be considered.

The offline lab implements an illustrative lease/epoch decision and simple vote tally; it is **not** a consensus algorithm, distributed lock or production fencing implementation.

An etcd cluster needs a quorum to make progress. ([3][doc-3])

## 3. Failover state machine

Use explicit states: HEALTHY -> SUSPECT -> CONFIRMED_FAILURE -> FREEZE_WRITES -> FENCE_OLD_PRIMARY -> VERIFY_STANDBY -> APPROVAL -> PROMOTE -> ROUTE_TRAFFIC -> RECONCILE -> OBSERVE -> COMPLETE. Provide ABORT/HOLD paths at every gate. Promotion requires owner approval, data consistency evidence, validated quorum/fencing, known RPO/RTO, rollback plan and communications. Automate reversible verification before enabling mutation; production promotion should be controlled by vendor-supported mechanisms and reviewed operational tooling.

## 4. PostgreSQL cross-region

Choose synchronous vs asynchronous replication based on latency and data-loss tolerance. Inspect WAL replay position, replication slots, replication lag, timeline history, connection draining, role/extension consistency and PITR backups. Patroni or managed HA services may orchestrate supported promotion, but still require independent fencing and client routing. Prevent old-primary rejoin as writable; use `pg_rewind` or rebuild where supported, after verifying timeline divergence. RPO is based on committed transactions not present in promoted region, not merely a healthy replica flag.

Patroni distinguishes asynchronous and synchronous replication modes. ([4][doc-4]) Continuous archiving supports recovery by replaying WAL from a base backup. ([5][doc-5])

## 5. MongoDB cross-region

Design replica-set voting topology with failure domains and an odd number of votes where appropriate. Evaluate majority write concern, election timeouts, replication lag, primary stepdown, rollback windows, retryable writes and read preferences. A partitioned minority must not accept majority-committed writes. Sharded deployments add config server and shard election dependencies. Backups and oplog continuity remain necessary; a replica is not a substitute for recovery evidence.

A replica set elects a new primary when an election succeeds. ([6][doc-6]) Write concern controls the acknowledgment requested for writes. ([7][doc-7])

MongoDB documents multiple backup methods. ([8][doc-8])

## 6. Kafka multi-region

Choose independent regional clusters with MirrorMaker 2, Cluster Linking or vendor-supported replication as appropriate. Account for asynchronous replication, partition-key ordering, consumer offset translation, topic/ACL/schema replication, producer idempotency, duplicate events and connector checkpoints. External sinks require idempotency and reconciliation. Avoid blindly reusing offsets across distinct clusters; verify mapping and consumer group cutover.

MirrorMaker replicates data between Kafka clusters. ([9][doc-9]) Cluster Linking uses mirror topics for replication between clusters. ([10][doc-10])

The Java consumer supports synchronous offset commits. ([11][doc-11])

## 7. Elasticsearch/OpenSearch

Plan snapshot repositories and tested restores, or cross-cluster replication where supported by version/licensing. Understand leader/follower index limitations, mappings/templates, aliases, security configuration and index freshness. Rebuild derived indexes from authoritative stores when cheaper/safer. Protect against oversized shards, merge pressure, disk watermarks and cross-region network cost. Do not copy live data paths.

OpenSearch cross-cluster replication uses leader and follower indexes. ([12][doc-12]) Cross-cluster replication copies changes from a leader to a follower index. ([13][doc-13])

OpenSearch restores snapshots from a repository. ([14][doc-14]) Elasticsearch stores snapshots in a repository. ([15][doc-15])

## 8. Redis and Snowflake

For Redis, decide whether cache can be invalidated/rebuilt or requires persisted state. Evaluate replica promotion, asynchronous loss, Sentinel/Cluster behavior and regional client redirection; guard against cache stampede after failover. For Snowflake, validate account/region replication and failover-group features, refresh schedules, supported objects, stages/integrations, security roles and RPO/RTO. Analytics may tolerate a different recovery objective from OLTP; define per-system tiers.

Redis replication is asynchronous by default. ([16][doc-16]) Snowflake supports replicating selected account objects. ([17][doc-17])

## 9. Recovery dependencies and orchestration

Order prerequisites: cloud identity/KMS -> network/DNS -> Kubernetes control plane -> stateful primary/replica verification -> Kafka/CDC -> API/workers -> derived search/cache -> Snowflake analytics -> end-to-end reconciliation. Some dependencies can recover in parallel, but write ownership and security must be established first. Use declarative runbooks and immutable artifacts. The offline DAG validator detects cycles/missing dependencies and returns a deterministic order.

## 10. RPO, RTO and reconciliation

RPO sets the maximum acceptable interval of recent data loss. RTO sets the maximum acceptable interruption. Compare those objectives with the last verified recovery point and the elapsed time from disruption through validated service restoration. For example, restoring files in 20 minutes and spending 15 more minutes validating service misses a 30-minute RTO. Replication lag is a useful proxy but not a complete measurement. Verify backup age, source/sink offsets, entity versions, CDC checkpoints, tombstones, counts and content hashes. Reconcile divergent writes before reintroducing old primary or enabling both regions. Define acceptance thresholds and immutable audit evidence.

AWS distinguishes recovery time from recovery point objectives. ([18][doc-18])

## 11. Chaos testing and fault injection

Run approved staging experiments: region outage, network partition, stale replica, expired leader lease, storage outage and telemetry gap. Set blast-radius limits, timeboxes, abort criteria, stakeholder notification and no-production-write safeguards. Test under traffic, verify client retries/backoff, measure RPO/RTO, check split-brain fencing, and observe recovery SLOs. The offline `chaos` helper only labels synthetic faults and performs no injection.

## 12. Observability

Track region health, synthetic probes, control-plane availability, write leader epoch, quorum, replication lag, PostgreSQL WAL positions, MongoDB election/majority writes, Kafka consumer/replication lag, Elasticsearch CCR/index age, Redis cache warmup, Snowflake refresh lag, API RED metrics, p99, error budgets, DNS propagation and data divergence. Correlate logs/traces/metrics by incident and region. Unknown telemetry is not permission to promote.

Kafka exposes consumer lag metrics for monitoring. ([19][doc-19]) Elasticsearch node statistics include thread pool metrics. ([20][doc-20])

## 13. Production runbooks

**Region failure:** declare incident, confirm independent evidence, establish incident command, freeze conflicting writes and verify quorum.

**Fencing:** revoke old region's write access at authoritative datastore/network, validate epoch rejection and record evidence before promotion.

**PostgreSQL:** compare WAL/timelines, confirm promotable standby and PITR; promote using supported HA tooling, then reconcile.

**MongoDB:** inspect voting majority, election, replication lag and rollback risk; validate writes after election.

**Kafka:** inspect cross-region replication, offset translation, topic/schema/ACL parity and duplicate handling.

**Elasticsearch:** inspect CCR/snapshot freshness, aliases, mappings and search correctness; restore/rebuild as needed.

**Redis:** verify persistence or controlled cache rebuild, connection routing and origin protection.

**Snowflake:** validate failover-group refresh, objects, roles and analytical freshness before enabling dependent workloads.

**Repatriation:** fence new/old writers appropriately, rebuild former primary from authoritative timeline and test rollback.

Promoting a standby requires a plan to prevent the old primary from accepting writes. ([21][doc-21]) Incident response roles separate coordination, communication and operations. ([22][doc-22])

## 14. Lab and assessment

The [complete lab](labs/118-multi-region-ha-failover-recovery-sre-dbre-lab.md) and [offline Python project](labs/118/README.md) model regional health, leases/epochs, simple quorum decisions, recovery gates, DAG dependencies, reconciliation and synthetic chaos, with automated tests, 40 incident scenarios and 100-point assessment.

**Validation boundary:** No real consensus, distributed locks, cloud services, failover, database promotion, chaos injection or production writes. CI, staging DR drills and operational acceptance remain pending.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [copy — Shallow and deep copy operations][doc-1]
2. Python 3.12 — [Built-in Types][doc-2]
3. etcd — [FAQ][doc-3]
4. Patroni — [Replication modes][doc-4]
5. PostgreSQL current — [Continuous Archiving and Point-in-Time Recovery (PITR)][doc-5]
6. MongoDB — [Replica Set Elections - Database Manual - MongoDB Docs][doc-6]
7. MongoDB — [Write Concern - Database Manual - MongoDB Docs][doc-7]
8. MongoDB — [Backup Methods for a Self-Managed Deployment - Database Manual - MongoDB Docs][doc-8]
9. Apache Kafka 4.1 — [Geo-Replication (Cross-Cluster Data Mirroring)][doc-9]
10. Confluent — [Cluster Linking for Confluent Platform][doc-10]
11. Apache Kafka 4.1 — [KafkaConsumer (clients 4.1.2 API)][doc-11]
12. OpenSearch — [Cross-cluster replication][doc-12]
13. Elastic — [Cross-cluster replication][doc-13]
14. OpenSearch — [Take and restore snapshots][doc-14]
15. Elastic — [Snapshot and restore in Elasticsearch][doc-15]
16. Redis — [Redis replication][doc-16]
17. Snowflake — [Introduction to replication and failover across multiple accounts][doc-17]
18. AWS — [REL13-BP01 Define recovery objectives for downtime and data loss - AWS Well-Architected Framework (2023-04-10)][doc-18]
19. Apache Kafka 4.1 — [Monitoring][doc-19]
20. Elastic — [Get node statistics][doc-20]
21. PostgreSQL current — [Failover][doc-21]
22. Google SRE — [Google SRE - Root Cause Analysis for Probing Incident][doc-22]

### Additional reading for the chapter and lab

23. Kubernetes — [The Kubernetes API][doc-23]
24. Redis — [Redis persistence][doc-24]
25. Python 3.12 — [graphlib — Functionality to operate with graph-like structures][doc-25]
26. PostgreSQL current — [Logical Decoding Concepts][doc-26]
27. MongoDB — [MongoDB Change Streams - Database Manual - MongoDB Docs][doc-27]
28. AWS — [Stop conditions for AWS FIS - AWS Fault Injection Service][doc-28]
29. OpenTelemetry — [Instrumentation][doc-29]
30. Google SRE — [Google SRE - Continuous Improvement To Get Reliability][doc-30]
31. MongoDB — [replSetGetStatus (database command) - Database Manual - MongoDB Docs][doc-31]
32. Python 3.12 — [unittest — Unit testing framework][doc-32]
33. Google SRE — [Google SRE - Cascading Failures: Reducing System Outage][doc-33]
34. Google SRE — [Google SRE - Production Readiness Review: Engagement Insight][doc-34]
35. GitHub — [Building and testing Python - GitHub Docs][doc-35]
36. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-36]

[doc-1]: https://docs.python.org/3.12/library/copy.html
[doc-2]: https://docs.python.org/3.12/library/stdtypes.html
[doc-3]: https://etcd.io/docs/v3.6/faq/
[doc-4]: https://patroni.readthedocs.io/en/latest/replication_modes.html
[doc-5]: https://www.postgresql.org/docs/current/continuous-archiving.html
[doc-6]: https://www.mongodb.com/docs/manual/core/replica-set-elections/
[doc-7]: https://www.mongodb.com/docs/manual/reference/write-concern/
[doc-8]: https://www.mongodb.com/docs/manual/core/backups/
[doc-9]: https://kafka.apache.org/41/operations/geo-replication-cross-cluster-data-mirroring/
[doc-10]: https://docs.confluent.io/platform/current/multi-dc-deployments/cluster-linking/index.html
[doc-11]: https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html
[doc-12]: https://docs.opensearch.org/latest/tuning-your-cluster/replication-plugin/index/
[doc-13]: https://www.elastic.co/docs/deploy-manage/tools/cross-cluster-replication
[doc-14]: https://docs.opensearch.org/latest/tuning-your-cluster/availability-and-recovery/snapshots/snapshot-restore/
[doc-15]: https://www.elastic.co/docs/deploy-manage/tools/snapshot-and-restore
[doc-16]: https://redis.io/docs/latest/operate/oss_and_stack/management/replication/
[doc-17]: https://docs.snowflake.com/en/user-guide/account-replication-intro
[doc-18]: https://docs.aws.amazon.com/wellarchitected/2023-04-10/framework/rel_planning_for_recovery_objective_defined_recovery.html
[doc-19]: https://kafka.apache.org/41/operations/monitoring/
[doc-20]: https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-nodes-stats
[doc-21]: https://www.postgresql.org/docs/current/warm-standby-failover.html
[doc-22]: https://sre.google/workbook/incident-response/
[doc-23]: https://kubernetes.io/docs/concepts/overview/kubernetes-api/
[doc-24]: https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/
[doc-25]: https://docs.python.org/3.12/library/graphlib.html
[doc-26]: https://www.postgresql.org/docs/current/logicaldecoding-explanation.html
[doc-27]: https://www.mongodb.com/docs/manual/changeStreams/
[doc-28]: https://docs.aws.amazon.com/fis/latest/userguide/stop-conditions.html
[doc-29]: https://opentelemetry.io/docs/languages/python/instrumentation/
[doc-30]: https://sre.google/workbook/implementing-slos/
[doc-31]: https://www.mongodb.com/docs/manual/reference/command/replSetGetStatus/
[doc-32]: https://docs.python.org/3.12/library/unittest.html
[doc-33]: https://sre.google/sre-book/addressing-cascading-failures/
[doc-34]: https://sre.google/sre-book/evolving-sre-engagement-model/
[doc-35]: https://docs.github.com/en/actions/tutorials/build-and-test-code/python
[doc-36]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax

---

[Previous · 117](117-enterprise-python-capacity-planning-performance-finops-capstone.md) · [Part 12 directory](../README.md#part-12) · [Next · 119](119-enterprise-python-production-readiness-chaos-reliability-acceptance-capstone.md)
