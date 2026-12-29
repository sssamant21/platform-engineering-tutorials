# Chapter 090 — Python DevOps/SRE Automation Production Capstone

## Local exercise

Build a dry-run organizer for a list of photos. Group by month, reject missing dates and prove that a second run plans no duplicate moves.

## Group photos by month

```python
from datetime import date

def destination(name, taken):
    day = date.fromisoformat(taken)
    if day.isoformat() != taken or not name or name in (".","..") or "/" in name or "\\" in name:
        raise ValueError("Use a simple filename and YYYY-MM-DD")
    return f"{taken[:7]}/{name}"

print(destination("lake.jpg", "2024-02-29"))
```

Expected output

```text
2024-02/lake.jpg
```

Start with a single bare filename. Try an impossible date. Then [run the photo planner](photo-plan/README.md) to detect naming collisions, simulate the moves in memory and check that a second pass has nothing left to do. ([1][doc-1], [2][doc-2])

[Reference for this lesson](https://docs.python.org/3.12/library/datetime.html) · [Photo planner](photo-plan/README.md)

[Course directory](../README.md) · [Extended lab](labs/090-devops-sre-automation-production-capstone-lab.md) · [Next example](../10-kubernetes-cloud-platform-engineering/091-python-kubernetes-api-cloud-native-platform-engineering.md)

In this lab the release check blocks when no error budget remains. One failure in 100 requests meets a 99% target exactly and consumes the entire budget. The lab treats zero remaining budget as a reason to pause changes. This is a policy choice.

## Optional engineering extension

**Part 09 — DevOps, SRE and Automation | Chapter 090 of 120 | Part 09 final capstone | Python 3.11+**

[Executable lab](labs/090-devops-sre-automation-production-capstone-lab.md) · [Standalone source and tests](labs/090/README.md)

## Learning outcomes

Integrate infrastructure inventory, synthetic monitoring, SLI/SLO and error-budget evaluation, incident correlation, an approval-gated automation plan, dry-run by default, idempotency, audit logging, bounded failure handling and operational readiness into a single executable SRE/DevOps/DBRE workflow. Distinguish educational local safeguards from production-grade controls.

## 1. Architecture and trust boundaries

```text
synthetic inventory + metrics + request events
      | schema validation, freshness, provenance
      v
  SLI/SLO and burn-rate calculation
      |       incident signal correlation
      +------------+
                   v
        incident assessment and immutable plan
                   |
         dry-run (default, no writes)
                   |
       authenticated approval REQUIRED in production
                   |
         lab approval simulation only
                   |
        exact digest + expiry + allowlist
                   |
        sandbox marker (atomic exclusive create)
                   |
      append-only local JSONL audit (educational)
                   |
       verification and readiness report
```

The code uses **only synthetic telemetry and inventory**. It does not access AWS, Azure, GCP, Kubernetes, Docker, databases, ticket systems, production metrics, or external incident managers. The sole apply action creates a marker file inside a user-created disposable sandbox. It cannot restart a Pod, delete an index, fail over a database, or modify infrastructure.

Sources [3][doc-3], [4][doc-4], [5][doc-5]

### Component contracts

| Component | Input | Output | Safety |
|---|---|---|---|
| Inventory | Synthetic resource records | Health and ownership summary | Bounded, read-only |
| Monitoring | CPU, memory, disk samples | Pressure classification | Percent validation |
| Reliability | Eligible request outcomes | Availability, error budget, burn | No-traffic = unknown |
| Incident correlation | SLI + infrastructure evidence | Candidate incident and rationale | Hypothesis, not causality |
| Planner | Service, incident, candidate | Canonical plan + SHA-256 digest | Action allowlist |
| Gate | Plan, simulated approval, expiry | Permit/deny | Fail closed |
| Executor | Approved plan + sandbox | Exclusive local marker | Idempotent local side effect |
| Audit | Plan digest, event, actor reference | JSONL evidence | No credentials |
| Readiness | Monitoring, budget, backups, owner, rollback | Go/no-go advisory | Missing evidence blocks |

Sources [6][doc-6], [7][doc-7], [5][doc-5]

## 2. Inventory and monitoring

Inventory must be scoped by environment and namespace, validated against an allowlist and bounded by resource count. A resource marked unhealthy does not itself authorize remediation. Host CPU, memory and disk-space utilization are useful symptoms but do not measure query latency, filesystem IOPS or data integrity. Real Kubernetes inventories require least-privilege list/watch and correct pagination. Real Docker socket access is privileged. The capstone deliberately avoids those access paths. ([8][doc-8], [9][doc-9])

Sources [10][doc-10] · Product documentation [11][doc-11]

## 3. SLI, SLO and error budget

Availability SLI = successful eligible requests / all eligible requests. For target `T`, allowed failures = `N × (1-T)`; remaining = allowed - observed bad requests. Burn rate = observed failure fraction / allowed failure fraction. A negative remaining budget means overspend. Unknown telemetry and zero eligible traffic must **not** be interpreted as perfect reliability. ([7][doc-7])

For production, implement durable windows, late-event reconciliation, deduplication by event ID, minimum sample sizes and multiwindow/multiburn alert rules. This lab uses a single synthetic window with explicit minimum-event checks and a demonstration burn threshold.

Sources [12][doc-12], [13][doc-13]

## 4. Incident correlation

The capstone combines SLI degradation, high CPU/disk, and inventory health to produce a *candidate* incident. Correlation is not proof of root cause. An Elasticsearch search regression with high disk utilization could be caused by IOPS saturation, excessive query concurrency, or an unrelated dependency. Database restart, force merge, index deletion, replica-set reconfiguration and cloud scaling remain manual, separately authorized workflows. ([4][doc-4])

Use an existing private sandbox with trusted parent directories and one writer. Approval must still be valid at the check, with at most one hour left. A matching digest binds the plan fields only. Anyone can supply the simulated approver name. A crash can leave an incomplete marker or a missing audit record. Stop and reconcile both before any retry.

Sources [3][doc-3] · Product documentation [14][doc-14]

## 5. Approval, idempotency and audit

An action is represented by a canonical JSON plan and SHA-256 digest. Dry-run prints the digest and performs zero writes. Apply requires a matching digest, simulated approver and unexpired approval, and targets only a local sandbox. The marker is created using `O_CREAT|O_EXCL`; retrying the same plan returns `already-applied`, while a conflicting plan is rejected. The JSONL audit records applied and duplicate events with incident ID and digest. ([4][doc-4])

**Production gaps:** a CLI approver string is not authenticated authorization; JSONL is not tamper-evident, durable distributed audit; a local exclusive marker does not guarantee exactly-once cloud or database writes; a filesystem path check is not a security boundary against a malicious local actor. Production implementation requires signed approvals, separation of duties, a transactional idempotency ledger, fencing/reconciliation, immutable audit, policy-as-code, rate limiting, bounded retries, and postcondition SLO verification.

Sources [15][doc-15], [16][doc-16], [5][doc-5]

## 6. Reliability release gate

Require fresh monitoring, sufficient request samples, no active high-severity incident, nonexhausted error budget, tested rollback, owner assignment, paging route, backup/restore evidence and capacity review. Missing or invalid evidence blocks the release. The result is **advisory**: do not wire it directly to production deploy permissions without authenticated inputs and governance. ([7][doc-7], [17][doc-17])

## 7. Production incident simulations

1. Healthy inventory; 2. missing owner; 3. unhealthy workload; 4. CPU saturation; 5. memory pressure; 6. disk full; 7. NaN metric; 8. stale sample; 9. no traffic; 10. low traffic; 11. error budget exhausted; 12. high burn; 13. incorrect SLI denominator; 14. 5xx spike; 15. false-positive correlation; 16. missing rollback; 17. backup restore untested; 18. paging route broken; 19. active Sev1; 20. unauthorized action; 21. missing approval; 22. mismatched plan digest; 23. expired approval; 24. duplicate apply; 25. conflicting plan; 26. tampered marker; 27. audit write failure; 28. sandbox missing; 29. concurrent workers; 30. external side effect ambiguous; 31. PostgreSQL replication incident; 32. Elasticsearch storage IOPS bottleneck; 33. MongoDB election; 34. Kafka lag; 35. Kubernetes rollout; 36. Snowflake pipeline freshness.

Sources [4][doc-4], [18][doc-18] · Product documentation [19][doc-19], [20][doc-20], [21][doc-21], [22][doc-22], [23][doc-23]

## 8. Troubleshooting matrix

| Symptom | Validate | Response |
|---|---|---|
| Readiness blocked | evidence freshness, budget, owner, rollback | Repair evidence or halt change |
| High burn | SLI denominator, window, deployment history | Page owner, pause risky rollout |
| Metrics healthy but users impacted | telemetry completeness, app SLI, dependencies | Investigate blind spots |
| Approval rejected | exact digest, actor, expiry, scope | Reapprove through proper authority |
| Duplicate apply | marker and digest | Treat same plan as idempotent; reject conflict |
| Unknown execution result | downstream state, durable ledger | Stop retries and reconcile |
| Database/storage pressure | replication, IOPS, locks, backup | Use owner-approved DBRE runbook |

Sources [3][doc-3], [13][doc-13]

## 9. Production runbooks

**Triage:** establish impact, UTC timeline, incident commander and owner; collect redacted evidence; verify telemetry freshness and recent changes. ([4][doc-4])

**SLO burn:** validate eligible traffic, compare short and long windows, stop risky deployments, assess rollback and verify recovery.

**Approval gate:** verify independently authenticated approver, exact plan digest, expiry and separation of duties. Never use the lab's CLI approval as production authentication.

**Idempotency conflict:** halt, compare operation intent and downstream state, escalate; do not overwrite a prior marker.

**DBRE escalation:** preserve backups, replication quorum and RPO/RTO; do not blindly restart primaries or delete indices.

**Post-incident:** document cause vs correlation, corrective actions, alert quality, evidence gaps, and SLO/error-budget policy changes. ([17][doc-17])

## 10. Capstone acceptance

[Hands-on lab](labs/090-devops-sre-automation-production-capstone-lab.md) includes real standalone Python source and offline unit tests, incident drills, a CI template and a 100-point acceptance rubric. Production readiness is **not** conferred by passing the offline lab.

Sources [24][doc-24], [17][doc-17], [5][doc-5]

## Official references and further reading

Numbers in the text open the cited sources. Product links explain the tools used in examples. Sample data, thresholds and assessment rules are course choices.

1. Python 3.12 — [datetime — Basic date and time types][doc-1]
2. Python 3.12 — [pathlib — Object-oriented filesystem paths][doc-2]
3. Google SRE — [Google SRE: SRE Responsibilities and Management Frameworks][doc-3]
4. Google SRE — [Google SRE - Incident Management: Key to Restore Operations][doc-4]
5. Google SRE — [Google SRE - Google Automation For Reliability][doc-5]
6. Python 3.12 — [dataclasses — Data Classes][doc-6]
7. Google SRE — [Google SRE - Continuous Improvement To Get Reliability][doc-7]
8. Kubernetes — [Kubernetes API Concepts][doc-8]
9. Kubernetes — [Pod Lifecycle][doc-9]
10. Prometheus — [Instrumentation][doc-10]
11. Docker — [Running containers][doc-11]
12. Python 3.12 — [decimal — Decimal fixed-point and floating-point arithmetic][doc-12]
13. Google SRE — [Google SRE - Prometheus Alerting: Turn SLOs into Alerts][doc-13]
14. Elastic — [Tune Elasticsearch for search speed][doc-14]
15. Python 3.12 — [os — Miscellaneous operating system interfaces][doc-15]
16. Python 3.12 — [hashlib — Secure hashes and message digests][doc-16]
17. Google SRE — [Google SRE - Error Budget Policy for Service Reliability][doc-17]
18. Google SRE — [Google SRE - Root Cause Analysis for Probing Incident][doc-18]
19. PostgreSQL current — [The Cumulative Statistics System][doc-19]
20. Apache Kafka 4.1 — [Monitoring][doc-20]
21. MongoDB — [Replica Set Elections - Database Manual - MongoDB Docs][doc-21]
22. Snowflake — [Overview of warehouses][doc-22]
23. Kubernetes — [Deployments][doc-23]
24. Python 3.12 — [unittest — Unit testing framework][doc-24]

### Additional reading for the chapter and lab

25. Python 3.12 — [argparse — Parser for command-line options, arguments and subcommands][doc-25]
26. Python 3.12 — [json — JSON encoder and decoder][doc-26]
27. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-27]
28. GitHub — [Secure use reference - GitHub Docs][doc-28]

[doc-1]: https://docs.python.org/3.12/library/datetime.html
[doc-2]: https://docs.python.org/3.12/library/pathlib.html
[doc-3]: https://sre.google/sre-book/monitoring-distributed-systems/
[doc-4]: https://sre.google/sre-book/managing-incidents/
[doc-5]: https://sre.google/sre-book/automation-at-google/
[doc-6]: https://docs.python.org/3.12/library/dataclasses.html
[doc-7]: https://sre.google/workbook/implementing-slos/
[doc-8]: https://kubernetes.io/docs/reference/using-api/api-concepts/
[doc-9]: https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/
[doc-10]: https://prometheus.io/docs/practices/instrumentation/
[doc-11]: https://docs.docker.com/engine/containers/run/
[doc-12]: https://docs.python.org/3.12/library/decimal.html
[doc-13]: https://sre.google/workbook/alerting-on-slos/
[doc-14]: https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/search-speed
[doc-15]: https://docs.python.org/3.12/library/os.html
[doc-16]: https://docs.python.org/3.12/library/hashlib.html
[doc-17]: https://sre.google/workbook/error-budget-policy/
[doc-18]: https://sre.google/workbook/incident-response/
[doc-19]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-20]: https://kafka.apache.org/41/operations/monitoring/
[doc-21]: https://www.mongodb.com/docs/manual/core/replica-set-elections/
[doc-22]: https://docs.snowflake.com/en/user-guide/warehouses-overview
[doc-23]: https://kubernetes.io/docs/concepts/workloads/controllers/deployment/
[doc-24]: https://docs.python.org/3.12/library/unittest.html
[doc-25]: https://docs.python.org/3.12/library/argparse.html
[doc-26]: https://docs.python.org/3.12/library/json.html
[doc-27]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-28]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 089](089-python-reliability-engineering-slo-automation-operational-readiness.md) · [Part 9 directory](../README.md#part-9) · [Next · 091](../10-kubernetes-cloud-platform-engineering/091-python-kubernetes-api-cloud-native-platform-engineering.md)
