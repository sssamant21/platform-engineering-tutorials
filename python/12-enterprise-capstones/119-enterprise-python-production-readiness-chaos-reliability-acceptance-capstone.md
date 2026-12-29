# Chapter 119 — Enterprise Python Production Readiness, Chaos Engineering and Reliability Acceptance Capstone

## Local exercise

Inject a storage failure into a mock checkout. Confirm that the original reservation survives and the error reaches the caller.

## Keep the reservation on failure

```python
from unittest.mock import Mock

def checkout(reservation, save):
    updated = {**reservation, "state": "borrowed"}
    save(updated)
    return updated

record = {"title": "Atlas", "state": "reserved"}
save = Mock(side_effect=OSError("Storage unavailable"))
try:
    record = checkout(record, save)
except OSError as error:
    print(error)
print(record["state"])
```

Expected output

```text
Storage unavailable
reserved
```

The assignment runs only after the function returns. Replace the mock with `Mock()` to see the success path. In a database, group the related writes in a transaction so a failure can roll them back together.

A mock can use successive side effects to return values or raise exceptions. ([1][doc-1])

[Python reference · unittest.mock](https://docs.python.org/3.12/library/unittest.mock.html) · [Community library](community-library/README.md)

[Course directory](../README.md) · [Extended lab](labs/119-production-readiness-chaos-reliability-acceptance-sre-dbre-lab.md) · [Next example](120-enterprise-python-final-sre-devops-dbre-capstone-operational-assessment.md)

## Optional engineering extension

**Part 12 — Enterprise Capstone Projects | Chapter 119/120 | Python 3.11+**

[Complete SRE/DBRE lab](labs/119-production-readiness-chaos-reliability-acceptance-sre-dbre-lab.md) · [Executable offline project and tests](labs/119/README.md)

## Learning objectives

Establish evidence-based production readiness reviews (PRRs) for Python API services, event workers, CDC pipelines and cloud data platforms. Validate architecture, security, delivery, observability, reliability, performance, capacity, backup/DR, on-call ownership and operational acceptance. Design safe chaos experiments and incident simulations; require measured SLOs, approvals and rollback plans before a production launch.

## 1. Enterprise readiness architecture

```text
   Product/business requirements + service ownership + data classification
                               |
               Architecture / threat / dependency review
                               |
    +-------------+------------+-------------+-------------+
    |             |            |             |             |
  CI/CD        Security      SLO/OTel      Capacity      Backup/DR
  SBOM         IAM/RBAC      RED/USE       load/soak     RPO/RTO
  signed       secrets       burn alerts   IOPS/pools    restore test
  artifacts    isolation     dashboards    FinOps        fencing
    |             |            |             |             |
    +-------------+------------+-------------+-------------+
                               |
                  Evidence + accountable owners
                               |
            100-point PRR score + mandatory critical gates
                               |
            human approval + tested rollback + canary
                               |
        progressive rollout -> monitoring -> accept/rollback
```

**Design rule:** A numerical readiness score is never a substitute for mandatory safety controls. Critical failure in deployment, security, reliability or disaster recovery blocks approval regardless of total points. Evidence must be attributable to a named owner and linked to a real artifact. The offline simulator evaluates sample metadata, not actual infrastructure.

## 2. Architecture validation and service boundaries

Document context/container/deployment diagrams, API contracts, data ownership, tenancy boundaries, authentication, message schemas, idempotency, retries, dead-letter handling, rate limits, timeout budgets, backpressure and dependency graphs. For PostgreSQL, MongoDB, Elasticsearch/OpenSearch, Redis, Kafka, Snowflake and Kubernetes, specify the system of record, read consistency, write ownership, disaster recovery tier, credential boundary and responsible team. Review synchronous fanout, cyclic dependencies, shared failure modes and blast radius. Use ADRs for tradeoffs.

## 3. Production readiness review (PRR)

Gather: architecture diagram and ADRs; threat model and access review; signed artifacts/SBOM/dependency scan; CI test evidence; runbooks; on-call rotation; SLO document and alert routes; capacity/load/soak evidence; backup restore drill and RPO/RTO; incident exercises; deployment and rollback rehearsal; cost and data retention controls. Define owners, dates, evidence links, risk acceptance and exception expiration. PRR is a repeatable process for major architectural changes, not a one-time checklist.

## 4. Deployment gates and progressive delivery

Require deterministic builds, protected branches, code review, pinned dependencies, vulnerability triage, immutable images, least-privilege CI, staging integration tests, database migration rollback compatibility, change window, canary analysis and rollback automation. Define progressive traffic stages (for example 1%, 5%, 25%, 100%) only after measuring stable cohorts and sufficient sample size; percentages are illustrative, not universal defaults. Stop on 5xx, p99, saturation, DB pool exhaustion, Kafka lag, stale CDC or security anomalies. Production promotion requires a human or approved governance process, not merely a passing script.

A canary exposes a change to a limited population for evaluation. ([2][doc-2])

## 5. Observability and SLO acceptance

Instrument OpenTelemetry traces with propagation across API -> Kafka -> CDC -> database, structured logs with secret/PII redaction, Prometheus RED metrics for request rate/errors/duration, USE metrics for CPU/memory/IOPS/queue saturation, and business freshness/availability SLIs. Define SLO windows, measurement source, low-traffic/no-data policy, error-budget ownership and burn-rate alert routing. Calculate remaining budget as allowed bad events minus observed bad events; burn rate compares current bad-event ratio to the permitted fraction. Use multiwindow confirmation and distinguish alert quality from service quality. No traffic is **unknown**, not automatic success.

Burn rate describes how quickly a service consumes its error budget. ([3][doc-3]) A for duration can keep an alert pending before it fires. ([4][doc-4])

An SLO leaves an error budget for events that miss the target. ([5][doc-5])

## 6. Security and compliance acceptance

Review workload identity federation, IAM/RBAC, tenant authorization, network policies, TLS, KMS/secret rotation, artifact signatures, SBOMs, dependency scanning, audit retention, sensitive-data access, backup encryption and break-glass. Capture security review owner, critical findings and approved mitigations. Regulatory mappings (e.g., HIPAA, SOC 2, ISO 27001) require organizational evidence and expert review; a green checklist is not a certification.

Secret management includes rotation and access control. ([6][doc-6])

## 7. Capacity and performance acceptance

Profile Python CPU/heap and async blocking; baseline throughput, p95/p99, memory RSS, disk IOPS/throughput and queue age. Budget Kubernetes replicas and node headroom, PostgreSQL connections (pods × pool), MongoDB cache, Elasticsearch shard/merge pressure, Redis hot-key load, Kafka partitions/lag and Snowflake credits. Run staging ramp/spike/soak tests with synthetic data and explicit traffic limits. Gate on latency, errors, CPU, memory and DB connection utilization; preserve N+1 failure headroom and rollback capacity.

The max_connections setting limits concurrent database connections. ([7][doc-7])

## 8. Backup, disaster recovery and data correctness

Define RPO/RTO for each service and end-to-end business workflow. Verify actual recoverability: PostgreSQL PITR/WAL, MongoDB snapshot/oplog, Elasticsearch snapshot/CCR where supported, Redis persistence or controlled cache rebuild, Kafka topic/schema/ACL/offset reconciliation, Snowflake replication/failover capabilities, Kubernetes manifests and identity/KMS prerequisites. Test isolated restores and writer fencing; avoid split-brain and double CDC ingestion. Confirm data counts/checksums and idempotent replay before reopening traffic.

Continuous archiving supports recovery by replaying WAL from a base backup. ([8][doc-8]) AWS distinguishes recovery time from recovery point objectives. ([9][doc-9])

Snowflake supports replicating selected account objects. ([10][doc-10]) Redis supports RDB snapshots and append-only persistence. ([11][doc-11])

MongoDB documents multiple backup methods. ([12][doc-12])

## 9. Chaos engineering

Begin with a falsifiable steady-state hypothesis, measurable SLI, fault scope, expected recovery, experiment owner and explicit abort trigger. Use approved staging experiments for pod kill, node loss, region outage, network partition, database latency, Kafka lag, Redis outage and telemetry gap. Limit blast radius, duration and concurrent faults; preserve evidence and stop when SLO/error-budget or safety limits are breached. Fault injection must be implemented with reviewed tooling in isolated environments; the included Python lab only **plans** faults, never injects them.

AWS FIS can stop an experiment when a CloudWatch alarm triggers. ([13][doc-13]) Chaos experiments should minimize the blast radius. ([14][doc-14])

## 10. Incident response and reliability game days

Assign incident commander, operations lead, communications and scribe. Define SEV1/SEV2/SEV3 based on impact and urgency, with escalation, status cadence, UTC timeline, hypothesis/evidence separation, mitigations, customer communication and postmortem action tracking. Run game days covering database connection exhaustion, Elasticsearch IOPS saturation, MongoDB elections, Redis stampede, Kafka lag, Snowflake pipeline freshness, Kubernetes OOM, credential compromise and multi-region failover. Validate on-call paging and service ownership; a runbook without a practiced responder is incomplete.

Incident response roles separate coordination, communication and operations. ([15][doc-15])

## 11. Reliability acceptance scoring

| Control domain | Points | Critical |
|---|---:|---|
| Architecture and dependency validation | 10 | No |
| Deployment/rollback and CI/CD | 10 | Yes |
| Observability and incident detection | 15 | No |
| Reliability, SLOs and error budgets | 15 | Yes |
| Security and compliance controls | 15 | Yes |
| Capacity and performance | 10 | No |
| Backup and disaster recovery | 15 | Yes |
| Operational ownership and runbooks | 10 | No |
| **Total** | **100** | |

Acceptance: **90+ points**, all mandatory critical domains passing, named owners and evidence for every domain, approval recorded, and rollback tested. A missing domain, stale or future evidence, critical failure, untested rollback or absent approval means HOLD. The offline exercise uses a 30-day evidence window. Real acceptance additionally requires security/DBRE/SRE sign-off and live staging evidence.

## 12. Production troubleshooting runbooks

**API regression:** inspect RED, trace critical path, p99, recent changes, DB pool and retries; throttle/rollback safely.

**PostgreSQL:** inspect `pg_stat_activity`, locks, replication lag, pool budgets and WAL; preserve admin connections.

**MongoDB:** inspect elections, replication lag, WiredTiger cache, query plans and write concern; reconcile uncertain writes.

**Elasticsearch:** inspect shard fanout, fetch latency, disk IOPS/queue, merges and threadpool rejections; reduce query pressure. ()

**Redis:** inspect hot keys, evictions and origin amplification; apply request coalescing and TTL jitter.

**Kafka/CDC:** inspect partition skew, offsets, lag, DLQ, source WAL/oplog and idempotency; replay under bounded rate. ()

**Snowflake:** inspect warehouse credits, query/task history, COPY/MERGE errors and data freshness.

**Kubernetes:** inspect events, probes, resource limits, HPA, PDBs and node allocatable; revert unsafe rollouts.

**DR invocation:** declare commander, verify backup and RPO/RTO, fence old writers, restore isolated dependencies, reconcile and approve cutover.

**Security incident:** isolate, revoke, rotate, preserve evidence, verify tenant boundaries and notify owners.

Elasticsearch thread pools can queue work before execution. ([16][doc-16]) Kafka exposes consumer lag metrics for monitoring. ([17][doc-17])

## 13. Hands-on capstone

The [full lab](labs/119-production-readiness-chaos-reliability-acceptance-sre-dbre-lab.md) and [offline project](labs/119/README.md) provide a typed evidence model, 100-point scoring, critical-domain gates, SLO/burn calculations, load-test guardrails, synthetic chaos plans, incident triage and automated regression tests. Exercise 40 production-style scenarios and document acceptance evidence.

**Validation boundary:** No real CI/CD gates, IAM validation, OTel/Prometheus integrations, cloud API calls, fault injection, live load testing or production writes. Source and tests published; staging validation, CI and production acceptance remain pending.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [unittest.mock — mock object library][doc-1]
2. Google SRE — [Google SRE - Canary Release: Deployment Safety and Efficiency][doc-2]
3. Google SRE — [Google SRE - Prometheus Alerting: Turn SLOs into Alerts][doc-3]
4. Prometheus — [Alerting rules][doc-4]
5. Google SRE — [Google SRE - Continuous Improvement To Get Reliability][doc-5]
6. OWASP — [Secrets Management - OWASP Cheat Sheet Series][doc-6]
7. PostgreSQL current — [Connections and Authentication][doc-7]
8. PostgreSQL current — [Continuous Archiving and Point-in-Time Recovery (PITR)][doc-8]
9. AWS — [REL13-BP01 Define recovery objectives for downtime and data loss - AWS Well-Architected Framework (2023-04-10)][doc-9]
10. Snowflake — [Introduction to replication and failover across multiple accounts][doc-10]
11. Redis — [Redis persistence][doc-11]
12. MongoDB — [Backup Methods for a Self-Managed Deployment - Database Manual - MongoDB Docs][doc-12]
13. AWS — [Stop conditions for AWS FIS - AWS Fault Injection Service][doc-13]
14. Principles of Chaos Engineering — [PRINCIPLES OF CHAOS ENGINEERING - Principles of chaos engineering][doc-14]
15. Google SRE — [Google SRE - Root Cause Analysis for Probing Incident][doc-15]
16. Elastic — [Thread pool settings][doc-16]
17. Apache Kafka 4.1 — [Monitoring][doc-17]

### Additional reading for the chapter and lab

18. Python 3.12 — [Built-in Types][doc-18]
19. Google SRE — [Google SRE - Production Readiness Review: Engagement Insight][doc-19]
20. OWASP — [Authorization - OWASP Cheat Sheet Series][doc-20]
21. NIST — [SP 800-218, Secure Software Development Framework (SSDF) Version 1.1: Recommendations for Mitigating the Risk of Software Vulnerabilities][doc-21]
22. Kubernetes — [Deployments][doc-22]
23. OpenTelemetry — [Instrumentation][doc-23]
24. OpenTelemetry — [Traces][doc-24]
25. Google SRE — [Google SRE: Load Balancing with Client Side Throttling][doc-25]
26. Kubernetes — [Horizontal Pod Autoscaling][doc-26]
27. Elastic — [Size your Elasticsearch shards][doc-27]
28. Kubernetes — [Resource Management for Pods and Containers][doc-28]
29. Elastic — [Snapshot and restore in Elasticsearch][doc-29]
30. OpenSearch — [Take and restore snapshots][doc-30]
31. Apache Kafka 4.1 — [Geo-Replication (Cross-Cluster Data Mirroring)][doc-31]
32. Google SRE — [Google SRE - Blameless Postmortem for System Resilience][doc-32]
33. Python 3.12 — [datetime — Basic date and time types][doc-33]
34. Python 3.12 — [unittest — Unit testing framework][doc-34]
35. GitHub — [Building and testing Python - GitHub Docs][doc-35]
36. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-36]

[doc-1]: https://docs.python.org/3.12/library/unittest.mock.html
[doc-2]: https://sre.google/workbook/canarying-releases/
[doc-3]: https://sre.google/workbook/alerting-on-slos/
[doc-4]: https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/
[doc-5]: https://sre.google/workbook/implementing-slos/
[doc-6]: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
[doc-7]: https://www.postgresql.org/docs/current/runtime-config-connection.html
[doc-8]: https://www.postgresql.org/docs/current/continuous-archiving.html
[doc-9]: https://docs.aws.amazon.com/wellarchitected/2023-04-10/framework/rel_planning_for_recovery_objective_defined_recovery.html
[doc-10]: https://docs.snowflake.com/en/user-guide/account-replication-intro
[doc-11]: https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/
[doc-12]: https://www.mongodb.com/docs/manual/core/backups/
[doc-13]: https://docs.aws.amazon.com/fis/latest/userguide/stop-conditions.html
[doc-14]: https://principlesofchaos.org/
[doc-15]: https://sre.google/workbook/incident-response/
[doc-16]: https://www.elastic.co/docs/reference/elasticsearch/configuration-reference/thread-pool-settings
[doc-17]: https://kafka.apache.org/41/operations/monitoring/
[doc-18]: https://docs.python.org/3.12/library/stdtypes.html
[doc-19]: https://sre.google/sre-book/evolving-sre-engagement-model/
[doc-20]: https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html
[doc-21]: https://csrc.nist.gov/pubs/sp/800/218/final
[doc-22]: https://kubernetes.io/docs/concepts/workloads/controllers/deployment/
[doc-23]: https://opentelemetry.io/docs/languages/python/instrumentation/
[doc-24]: https://opentelemetry.io/docs/concepts/signals/traces/
[doc-25]: https://sre.google/sre-book/handling-overload/
[doc-26]: https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/
[doc-27]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/size-shards
[doc-28]: https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/
[doc-29]: https://www.elastic.co/docs/deploy-manage/tools/snapshot-and-restore
[doc-30]: https://docs.opensearch.org/latest/tuning-your-cluster/availability-and-recovery/snapshots/snapshot-restore/
[doc-31]: https://kafka.apache.org/41/operations/geo-replication-cross-cluster-data-mirroring/
[doc-32]: https://sre.google/sre-book/postmortem-culture/
[doc-33]: https://docs.python.org/3.12/library/datetime.html
[doc-34]: https://docs.python.org/3.12/library/unittest.html
[doc-35]: https://docs.github.com/en/actions/tutorials/build-and-test-code/python
[doc-36]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax

---

[Previous · 118](118-enterprise-python-multi-region-high-availability-failover-recovery-capstone.md) · [Part 12 directory](../README.md#part-12) · [Next · 120](120-enterprise-python-final-sre-devops-dbre-capstone-operational-assessment.md)
