# Chapter 118 — Enterprise IaC Failure Injection, Chaos Engineering and Disaster Recovery Validation

[← 117](117-enterprise-iac-production-deployment-multi-cloud-integration-platform-validation.md) · [Part 24](../README.md#part-24) · [Contents](../README.md) · [Lab 118](../labs/chapter-118/) · [119 →](119-enterprise-iac-security-compliance-cost-reliability-final-audit.md)

**Part 24 — Final Enterprise Capstone · Chapter 118/120 · Enterprise SRE/DBRE**

> **Safety boundary:** Failure injection is limited to disposable staging environments with documented blast radius, independent approvals, tested abort controls and no customer data. This chapter does not authorize production disruption or destructive experiments. The offline gate checks synthetic evidence only.

## 1. Learning objectives
Validate end-to-end resilience of multi-cloud IaC, Terraform/OpenTofu state, Kubernetes/GitOps, CI/CD, policy, telemetry, database backup/PITR and disaster recovery. Compare elapsed recovery time and recovered data with the approved recovery time objective (RTO) and recovery point objective (RPO). Verify service health and application integrity independently.

Prerequisites: Chapters 001–117, isolated staging accounts/projects/subscriptions, Kubernetes fault-domain design, state backend snapshots, incident command, observability and DBRE recovery.

## 2. Failure-domain reference architecture
Separate the people and systems that introduce a fault from those that observe and stop it. A watchdog running only in the affected region can disappear with the workload.

```mermaid
flowchart TD
  P[Approved scope] --> G{Preflight passes?}
  G -->|No| H[Hold]
  G -->|Yes| T[One staging target]
  T --> M[Independent monitoring]
  M --> B{Abort condition?}
  B -->|Yes| A[Stop and contain]
  B -->|No| R[Verify recovery]
  A --> I[Incident review]
  R --> I
```

An effective abort can demonstrate that the stop control works. Keep the interrupted resilience experiment open for investigation and a separately approved rerun.

A fault experiment must specify a hypothesis, baseline, blast radius, injection method, duration, abort threshold, recovery owner and measurable steady-state conditions.

## 3. Experiment safety contract
- Restrict fault injection to allowlisted disposable resources and tenant-scoped credentials.
- Never run against production without a separate, organization-approved process.
- Use a short time window, budget, watchdog and independent kill switch.
- Freeze unrelated changes during recovery experiments.
- Record before/after Terraform/OpenTofu state and cloud resource inventory.
- Observe Kubernetes disruption budgets, quorum, placement and readiness.
- Protect database durability; do not destroy backups or delete customer data.
- Fail closed if telemetry, policy, identity or audit is unavailable.
- Verify that recovery is complete before releasing the change freeze.

### Worked staging contract

**Hypothesis.** After simulated loss of the Orders primary route, synthetic clients recover within 300 seconds, the recoverable data gap stays within 60 seconds and the former primary cannot accept writes after promotion.

- Scope one disposable Orders deployment in team-a staging. Exclude shared infrastructure and customer traffic. Record the exact resource IDs, expected dependencies, experiment revision and budget.
- Establish a healthy ten-minute baseline using a synthetic transaction every second. Record the success rate, tail latency, committed sequence numbers and writer identity. Verify the independent observer and stop path before launch.
- Limit the injected condition to 60 seconds. Stop earlier if monitoring or audit is lost, an unexpected tenant is affected, two writers appear, the approved scope changes or the operator signals an abort. Stop immediately on any safety breach even if the recovery objective is still achievable.
- Have incident command confirm removal of the fault. Require successful synthetic transactions, one verified writer and a full minute of healthy probes before declaring recovery. Include that observation interval in the recovery clock.

The time limits are classroom assumptions. The injection deadline and the recovery deadline serve different purposes. See [AWS FIS stop conditions](https://docs.aws.amazon.com/fis/latest/userguide/stop-conditions.html), [Azure Chaos Studio](https://learn.microsoft.com/en-us/azure/chaos-studio/chaos-studio-overview) and [Google Cloud DR planning](https://docs.cloud.google.com/architecture/dr-scenarios-planning-guide).

## 4. Failure injection matrix

| Layer | Staging experiment | Validation |
|---|---|---|
| CI/CD | runner unavailable | retry cap, queue and recovery |
| Terraform/OpenTofu | backend temporarily unavailable | lock discipline and safe resumption |
| Cloud networking | isolated route/DNS failure | connectivity and rollback |
| Compute | one approved pod eviction | eviction response, replacement readiness and client impact |
| GitOps | conflicting desired-state change | convergence and reconciliation |
| Identity/policy | deny simulated privileged action | fail-closed enforcement |
| Observability | remove synthetic metric stream | stop unobservable rollout |
| Database | isolate disposable replica | lag, quorum and integrity |
| Region | simulate region outage in test topology | RTO/RPO and routing |
| Automation | duplicate event or kill switch | idempotency and stop behavior |

## 5. Multi-cloud and platform considerations
**AWS:** test isolated AZ/region dependencies, IAM/STS failure behavior, Route 53 routing, state backends and recovery evidence.

**Azure:** test zone and region dependency, Azure Policy/identity outages, Azure Monitor coverage and storage snapshots.

**GCP:** test zone and region failure domains, organization policy, workload identity, Cloud Monitoring and storage recovery.

**Kubernetes and GitOps.** Use the [Eviction API](https://kubernetes.io/docs/concepts/scheduling-eviction/api-eviction/) for a voluntary disruption rehearsal. A direct Pod deletion bypasses the disruption budget. An involuntary node failure can consume availability without being prevented by the budget. Check [PodDisruptionBudget semantics](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/), scheduler capacity, readiness and application traffic independently. Verify the controller reconciles the approved Git revision.

**IaC state.** Confirm the selected [Terraform](https://developer.hashicorp.com/terraform/language/state/locking) or [OpenTofu](https://opentofu.org/docs/language/state/locking/) backend supports locking. Preserve lock ownership during an outage. Freeze writes, restore a verified snapshot into a separate backend and compare lineage, serial and resource identifiers using restricted access. A copy may still reference the original resources. Never apply from that copy.

| Technology | Check during an isolated recovery |
|---|---|
| [PostgreSQL](https://www.postgresql.org/docs/current/continuous-archiving.html) | Validate base backup and WAL continuity, recovery timeline, committed markers and [old-primary fencing](https://www.postgresql.org/docs/current/warm-standby-failover.html). |
| [MongoDB](https://www.mongodb.com/docs/manual/replication/) | Record replica-set membership, election behavior, write concern and recovered acknowledged writes. |
| [Redis](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/) | Check persistence settings and asynchronous replication lag. Reconcile acknowledged writes after promotion. |
| [Kafka](https://kafka.apache.org/41/design/design/) | Compare acknowledgments, in-sync replicas, partition offsets and application-level consumption. |
| [Elasticsearch](https://www.elastic.co/docs/deploy-manage/tools/snapshot-and-restore) | Restore a snapshot to an isolated cluster and check shard allocation, aliases and representative queries. Shards can represent different points within the snapshot interval. |

A single-writer test applies to the Orders primary. Use the consistency and leadership model of the actual system for other services.

## 6. Lab A — Offline disaster recovery acceptance gate

Run from the repository root with Python 3.10+ and SQLite support. The [scorecard](../labs/chapter-118/recovery_gate.py) compares reports with two predefined training contracts. Both are database-backed staging cases. DR-118 models regional recovery. DR-LOCAL models a ledger worker exit with a 30-second recovery target and zero acknowledged write loss.

```bash
cd infrastructure-as-code/labs/chapter-118
python3 drill.py
```

The [timeline exercise](../labs/chapter-118/drill.py) separates preflight from post-drill review. The first checks the target, safety controls and duration. The second reconciles the submitted measurements against a simulated timeline. Neither function injects a cloud fault or grants permission. The exercise assumes trusted approvals and evidence. In a live drill, independently verify signed scope, time limits, reviewer authority and telemetry provenance.

| Event | Seconds from the drill epoch |
|---|---:|
| Latest recovered pre-disruption commit | 985 |
| Service disruption | 1,000 |
| Previous writer fenced | 1,050 |
| New writer promoted | 1,100 |
| Service verified, including healthy observation period | 1,240 |

Elapsed recovery time is 1,240 − 1,000 = **240 seconds**. The marker gap is 1,000 − 985 = **15 seconds**. Compare these observations with the 300-second RTO and 60-second RPO. The marker gap estimates exposure. Record actual missing transactions separately. A sparse marker stream can overstate loss during idle periods. Check for missing earlier commits even when the most recent marker matches. See [AWS guidance on recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel13-bp01.html).

The baseline returns REVIEW_READY. Four variants return NO_GO despite a submitted score of 100. They model late fencing, lost telemetry, an abort and unreported recovery breaches. For a zero-loss contract, require the complete acknowledged transaction set. A zero-second gap alone cannot prove this because distinct writes can share a timestamp.

## 7. Lab B — Local failure injection and regression tests

Stay in the lab directory. The [worker exercise](../labs/chapter-118/worker_drill.py) creates a fresh temporary SQLite ledger for each checkpoint. Only a child process started by the script exits abruptly. The parent checks the expected exit code, reopens the file and validates both structure and application records.

```bash
python3 worker_drill.py
```

| Worker exit | Recovered balances | Committed sequences |
|---|---|---|
| After debit, before credit | 100 and 100 | 1 |
| After both updates, before commit | 100 and 100 | 1 |
| After commit, before normal shutdown | 75 and 125 | 1 and 2 |

The final case explains why blindly retrying after a lost response can duplicate a transfer. Reconcile the original operation identifier first. The exercise tests process exit with [SQLite atomic commit](https://www.sqlite.org/atomiccommit.html) and [integrity checks](https://www.sqlite.org/pragma.html). It does not simulate power loss, storage failure, PostgreSQL recovery or regional fencing. The DR-LOCAL timing example is synthetic. The subprocess test makes no timing claim.

```bash
python3 -m unittest discover -p 'test_*.py' -v
```

Expect 20 tests across the [scorecard suite](../labs/chapter-118/test_recovery_gate.py) and [drill suite](../labs/chapter-118/test_drill.py). They exercise all 16,384 combinations of the 14 scorecard flags, preflight bounds, recovery thresholds, altered objectives, timeline conflicts and worker checkpoints. Reject malformed evidence. The examples intentionally include denied cases, so never use a successful script exit as operational approval.

## 8. Lab C — Kubernetes, IaC and GitOps fault drill (manual)
1. Provision disposable staging cloud resources and a separate test Kubernetes namespace.
2. Define steady-state SLOs, an experiment hypothesis, blast radius and rollback.
3. Capture encrypted state snapshots, Kubernetes manifests and Git revision.
4. Confirm native IAM/policy deny rules, independent approval and kill-switch ownership.
5. Request eviction of one disposable replicated pod through the Eviction API. Respect a refusal and inspect budget and capacity. For an accepted request measure replacement readiness and client latency.
6. Restore and confirm steady state. In a separately scoped run, simulate loss of a disposable CI runner or its backend access.
7. Validate Terraform/OpenTofu lock handling and reconcile state before resuming.
8. Test GitOps convergence after a reviewed staging change.
9. Exercise a stop using a simulated alarm in a separate rehearsal. Record the time to stop, verify no new fault was started and reconcile outstanding effects.
10. Restore baseline, verify metrics and preserve sanitized logs, traces and approvals.

## 9. Lab D — Database recovery and regional resilience (manual)
1. Create synthetic database data and document integrity checksums/row counts.
2. Record backup, PITR, replica state, replication lag, writer fencing and RPO/RTO.
3. Perform a separately approved isolated restore into disposable infrastructure.
4. In a separate regional rehearsal, confirm spare capacity, replication status and the independent stop path. Simulate the approved route fault. Fence the old primary and verify direct writes are denied before promoting any replacement. If authority is ambiguous, halt promotion.
5. Compare measured recovery duration and the latest recovered commit with the approved objectives. Test latest recovery separately from an intentional PITR cutoff that excludes later writes.
6. Verify the new primary accepts writes and stale clients cannot commit against the old primary. Keep the old writer isolated during resynchronization. Repeat fencing checks before any separately approved failback.
7. Confirm application transactions and data-integrity checks pass.
8. Reconcile GitOps and Terraform/OpenTofu state against recovered resources.
9. Record any RPO/RTO breach as a failed acceptance criterion.
10. Preserve independent DBRE/SRE/security sign-off and cleanup evidence.

## 10. Twenty troubleshooting scenarios

| # | Failure | Safe response |
|---|---|---|
| 1 | Pod termination exceeds budget | abort and restore workload |
| 2 | Node drain stalls | inspect PDB and scheduler |
| 3 | AZ failure exposes single point | halt and redesign topology |
| 4 | Region outage routing fails | restore safe route and inspect DNS |
| 5 | Terraform backend unavailable | freeze writes and preserve state |
| 6 | State snapshot corrupted | select verified earlier backup |
| 7 | Lock force-unlock requested | deny without owner investigation |
| 8 | GitOps reconciliation conflict | pause competing controller |
| 9 | Admission webhook outage | fail closed and restore policy |
| 10 | Cloud IAM federation outage | revoke uncertain sessions |
| 11 | Audit sink unavailable | stop privileged operations |
| 12 | Queue replay causes duplicate | enforce idempotency |
| 13 | SLO monitoring gap | abort unobservable experiment |
| 14 | Canary rollback fails | incident command and reconcile |
| 15 | Database replica lag spikes | DBRE assess durability |
| 16 | PITR target missing | NO-GO and repair backups |
| 17 | Split-brain writer detected | fence unsafe writer |
| 18 | RTO target exceeded | record failure and remediate |
| 19 | RPO target exceeded | investigate WAL/oplog/replication |
| 20 | Kill switch ineffective | isolate executor and halt drills |

## 11. Ten production runbooks

**RB-01 — Chaos preflight:** validate scope, approvals, SLO baseline and abort conditions.

**RB-02 — Experiment abort:** activate kill switch, isolate fault and notify incident command.

**RB-03 — Kubernetes recovery:** restore replicas, PDB and scheduler health.

**RB-04 — Cloud AZ/region recovery:** verify routing, capacity and fault-domain separation.

**RB-05 — Terraform state recovery:** preserve lock and restore isolated versioned snapshot.

**RB-06 — GitOps recovery:** reconcile Git authority and eliminate conflicting controllers.

**RB-07 — Policy/IAM outage:** deny privileged writes and restore trust services.

**RB-08 — Database PITR:** restore isolated copy and verify transaction/data integrity.

**RB-09 — Split-brain prevention:** fence old writer and validate single-writer safety.

**RB-10 — Acceptance and follow-up:** compare measured RTO/RPO, SLOs and signed evidence.

## 12. Enterprise 100-point DR acceptance

| Domain | Points |
|---|---:|
| Blast-radius isolation | 10 |
| Abort controls | 10 |
| Baseline SLOs | 10 |
| Failure observability | 10 |
| State restoration | 10 |
| GitOps recovery | 10 |
| Identity and policy | 10 |
| RTO achieved | 10 |
| RPO achieved | 10 |
| Data integrity | 10 |
| **Total** | **100** |

**Acceptance rule.** Retain the 90-point minimum. Both database-backed training profiles require all ten weighted controls, including GitOps recovery, so only 100 points can qualify for review. A good score cannot override a failed preflight, abort, invalid timeline, open critical exception or missing independent Security, SRE or DBRE approval. Production and development are outside the staging contract.

Use the [drill record](../labs/chapter-118/acceptance.md) to document live outcomes. The scorecard covers the full exercise portfolio. A standalone worker test cannot certify GitOps, cloud state or database disaster recovery.

## 13. Evidence, cleanup and next chapter
Preserve experiment hypothesis, fault IDs, scope, timestamps, native logs, state versions, SLO graphs, backup/restore evidence, RTO/RPO calculations, database integrity and reviewer decisions. Document all unresolved failures rather than marking a drill successful.

> **Operational check.** The Kubernetes Eviction API can return HTTP 429 when a disruption budget blocks eviction. Recheck budget and health before retrying. [Eviction API](https://kubernetes.io/docs/concepts/scheduling-eviction/api-eviction/).

[← 117](117-enterprise-iac-production-deployment-multi-cloud-integration-platform-validation.md) · [Part 24](../README.md#part-24) · [Contents](../README.md) · [Lab 118](../labs/chapter-118/) · [119 →](119-enterprise-iac-security-compliance-cost-reliability-final-audit.md)
