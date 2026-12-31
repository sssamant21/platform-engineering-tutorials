# Chapter 104 — IaC Disaster Recovery Automation, Chaos Engineering, Recovery Drills and Continuous Resilience Validation

[← 103](103-iac-cross-region-disaster-recovery-orchestration-failover-fencing-split-brain-prevention.md) · [Part 21](../README.md#part-21) · [Contents](../README.md) · [Lab 104](../labs/chapter-104/) · [105 →](105-enterprise-iac-disaster-recovery-multi-region-resilience-operational-acceptance-capstone.md)

**Part 21 — Disaster Recovery · Chapter 104/120 · Enterprise SRE/DBRE**

Ten seconds into a 30-second experiment, the Orders dashboard stops reporting. The API still responds and the controller says the fault is running. Should the team wait for the dashboard to recover?

**Abort the experiment.** A missing signal removes the team's ability to verify the safety boundary. Stop further injection, confirm that the fault has cleared and verify the service through an independent path. A later healthy reading cannot establish what happened during the gap.

## 1. Learning outcomes and prerequisites

Apply the recovery objectives, backup verification and fencing practices from Chapters 101–103. You will define a measurable hypothesis, bound an experiment, distinguish a preflight refusal from a runtime abort, test transaction rollback and schedule a review when evidence expires.

The [offline lab](../labs/chapter-104/README.md) replays fictional telemetry. A separate SQLite exercise interrupts a local transaction in a temporary database. No command injects a cloud or Kubernetes fault. The stop decisions are retrospective and cannot stop a live controller.

## 2. Design the exercise

**Hypothesis.** During a dependency delay affecting one disposable staging target, fewer than 2% of requests fail and p99 latency stays below 500 ms. After the fault ends, the service must return to baseline within the recovery objective. A retried order must produce exactly one charge in the local ledger.

| Phase | Evidence and decision | Owner |
|---|---|---|
| Request | Record the service, experiment revision, target, planned duration and rollback owner | Service owner |
| Preflight | Verify independent approvals, restored backup, stop mechanism, telemetry and baseline | SRE and DBRE |
| Observe | Compare actual targets with approved inventory and inspect safety signals throughout the drill | Experiment operator |
| Abort | Stop injection, confirm removal, restore service and escalate if containment fails | Incident commander |
| Verify | Test data, writer ownership, end-to-end transactions, routing and service objectives | DBRE and SRE |
| Review | Retain failure evidence, assign corrective work and request a new rehearsal | Service owner |

A chaos experiment tests a specific failure hypothesis. A disaster recovery drill demonstrates the recovery of the agreed service and its data. A successful single-Pod experiment supplies evidence about that failure only.

## 3. Fault model and safety controls

| Fault family | Isolated staging example | Required boundary |
|---|---|---|
| Compute | Delay one disposable worker | Resolve the exact Pod identity before starting |
| Network | Delay a test dependency | Verify the actual affected endpoints |
| Availability zone | Model loss of one zone | Use dedicated capacity and verify surviving capacity |
| Region | Simulate loss of a staging endpoint | Verify authority and fence the former writer before promotion |
| Storage | Simulate slow I/O on a test volume | Confirm volume identity and restore path |
| Database | Exercise an unavailable test replica | Preserve quorum, recovery logs and a known-good copy |
| DNS | Change an isolated test record | Keep production zones and clients outside the test |
| IAM and keys | Model denied access with a test identity | Preserve emergency recovery access |
| IaC backend | Model an unavailable staging state store | Leave production state and locks untouched |
| GitOps | Suspend a single test reconciliation | Verify the parent controller cannot recreate the fault |

### Training policy

The fixture targets orders-0 in the orders-dr namespace of isolated-104. The approved fault is dependency-delay. The controller must have an independent stop path and an expiry that does not depend on the operator's terminal. The thresholds below are exercise choices. Set live limits using the service's approved objectives and actual traffic.

| Check | Pass condition | Failure response |
|---|---|---|
| Baseline and final sample | At least 1,000 requests, errors at most 0.1%, p99 at most 250 ms | Block before starting or reject recovery |
| Active observation | At least 1,000 requests, errors below 2%, p99 below 500 ms | Abort at either limit |
| Coverage | Exactly one observation at 0, 10, 20 and 30 seconds | Abort on a missing, duplicated or out-of-order slot |
| Target | Exactly the approved target throughout | Abort on expansion or a different target |
| Controls | Telemetry, stop path, quorum, fencing and backup remain valid | Abort on any failure or operator stop |
| Fault lifecycle | Active at 0, 10 and 20 seconds, cleared by 30 | Abort on missing effect or residual fault |

With 1,000 requests, 19 failures pass the active error check and 20 trigger an abort. A zero-request interval cannot demonstrate availability. A live monitor needs independent deadlines for late samples and continuous stop handling. Four recorded observations cannot establish what happened between samples.

## 4. Measure recovery using the right clock

| UTC on October 19, 2026 | Event |
|---|---|
| 11:59:00 | Last verified recoverable application marker |
| 12:00:00 | Fault starts and simulated customer impact begins |
| 12:00:10 | Alert received |
| 12:00:20 | Authorized response decision |
| 12:00:30 | Fault cleared |
| 12:04:00 | End-to-end service and data validation complete |

- **Detection** takes 10 seconds from onset to alert, within the 20-second exercise limit. The decision takes another 10 seconds.
- **Recovery point gap** is impact start minus the recoverable marker, or 60 seconds against a 300-second recovery point objective (RPO).
- **Recovery duration** is validation time minus impact start, or 240 seconds against a 900-second recovery time objective (RTO). Removing the fault at 30 seconds leaves another 210 seconds before validation finishes.

If impact begins later than fault onset, use the actual impact time for both recovery measurements. The marker measures exposure in time. Identify lost transactions from the application ledger. Neither the marker nor the simulated outage is measured by the SQLite test.

## 5. Platform implementation guidance

- **AWS.** Resolve AWS Fault Injection Service targets and limit the experiment identity. Use CloudWatch alarm stop conditions. A stopped experiment cannot resume. Verify the state of each affected resource before requesting another run.
- **Azure.** Microsoft recommends Chaos Studio Workspaces for new tests. Review the scenario, targets, supported actions, identities and monitoring in a dedicated subscription. Verify the stop path for the chosen model.
- **Google Cloud.** Isolate projects and service accounts. Rehearse recovery using supported workload mechanisms, independent Cloud Monitoring signals and verified quotas.
- **Terraform and OpenTofu.** Use reviewed plans for disposable infrastructure, separate state and restricted credentials. Verify backend locking support. A state lock cannot constrain a fault controller.
- **Kubernetes.** Nodes are cluster-scoped. A namespace cannot contain node loss. PodDisruptionBudgets limit qualifying voluntary evictions and cannot prevent involuntary failures. NetworkPolicy enforcement depends on the network plugin. Verify actual target membership, service accounts and isolation.
- **GitOps.** Keep fault definitions and execution authority separate. Check automatic sync, self-healing and parent controller behavior before rollback. Confirm that reconciliation cannot recreate an expired fault.
- **Observability.** Compare request counts and errors over the same window. Inspect latency distributions and error budget burn across relevant service windows. Prometheus absent_over_time can detect an absent series. Check for missing individual targets separately because a surviving series can mask a partial outage.
- **DBRE.** Verify PostgreSQL WAL continuity, MongoDB majority and oplog coverage, Redis durability, Kafka controller and partition health, and Elasticsearch snapshot and shard recovery as applicable. Preserve independent restore proof.

## 6. Lab A — Replay and interrupt a local transaction

From the repository root, use Bash and Python 3.10+ with SQLite. Run all blocks in the same shell.

~~~bash
cd infrastructure-as-code/labs/chapter-104
python3 replay.py fixtures/safe.json
python3 transaction.py
~~~

The [replay](../labs/chapter-104/replay.py) checks the scoped record and returns REVIEW_READY when all phases pass. The [component evaluator](../labs/chapter-104/chaos_gate.py) alone cannot establish target membership, chronology or telemetry coverage.

The [transaction test](../labs/chapter-104/transaction.py) raises an exception after creating an order and before recording its charge. A new connection verifies both tables are empty. A retry commits both rows. Another submission with the same identifier is rejected. Reopening the database must show one order and one charge of 2,500 cents. This checks a local transaction. An external payment provider requires its own idempotency and reconciliation checks.

## 7. Lab B — Test aborts and schedule the next review

~~~bash
bash run-preflight.sh
~~~

The unsafe fixture deliberately loses telemetry after ten seconds. Its score of 100 cannot override NO_GO. The phase is BLOCK for a preflight refusal, ABORT for an unsafe observation or REJECT for invalid recovery evidence. The CLI exits 0 for review readiness, 1 for a denied drill and 2 for invocation or parsing errors.

~~~bash
python3 - <<'LAB'
from replay import read, review
from campaign import status
d = read("fixtures/safe.json")
d["samples"][2]["targets"].append("orders-1")
r = review(d)
assert (r["phase"], r["slot_seconds"]) == ("ABORT", 20)
d = read("fixtures/safe.json")
d["after"]["fault_removed"] = False
assert review(d)["phase"] == "REJECT"
history = [("2026-10-19T12:04:00Z", "REVIEW_READY")]
assert status(history, "2026-10-26T12:04:00Z") == "REQUEST_REVIEW"
history.append(("2026-10-26T12:05:00Z", "NO_GO"))
assert status(history, "2026-10-26T12:06:00Z") == "REMEDIATE"
LAB
~~~

The [schedule helper](../labs/chapter-104/campaign.py) assumes one service and policy revision in chronological order. A successful review expires after seven days in this example. An empty list requests review after the clock is validated. A malformed history or clock returns INVALID. Duplicate, future or unordered records invalidate the history. A recent failure takes priority over an earlier success. The helper never starts a drill.

With both CLIs installed, run the independent [design checks](../labs/chapter-104/native/main.tf).

~~~bash
bash run-plan.sh terraform
bash run-plan.sh tofu
~~~

Each engine checks 14 proposals. Two valid durations pass. Twelve invalid cases cover production or shared scope, wildcard namespaces, empty or expanded targets, node faults, an unavailable stop switch, automatic start and invalid durations. The plan permits durations from one to 30 seconds. The fixed replay models the 30-second case only.

## 8. Lab C — Isolated Kubernetes staging drill (manual)

1. Obtain an approved change and an independent observer. Confirm the staging cluster, namespace, target UID, owner and service account. Stop if the selector resolves to any other resource.
2. Establish baseline request volume, p99, errors, saturation, replica capacity, storage health and telemetry freshness. Verify backups and a recent application restore.
3. Test the stop mechanism and independent expiry before the drill. Confirm that the observer can stop the experiment if the primary dashboard or operator connection fails.
4. Rehearse only the authorized, bounded workload fault. Monitor the target and an unaffected control workload. On any abort condition, stop injection immediately and verify removal through an independent path.
5. If a fault persists, isolate the responsible controller through the approved incident procedure and escalate. Check remaining policies, taints, routes and reconciliation state. Do not grant a passing result after an abort.
6. Verify transactions, service objectives, data consistency and rollback. Archive the timeline. Assign remediation and require a new authorization for the retest.

A node or zone experiment requires its own isolated infrastructure and approval. Do not expand this single-target exercise to a shared node.

## 9. Lab D — Multi-region and DBRE recovery drill (manual)

1. Set up two isolated staging regions and synthetic stateful workloads. Preserve independent keys and backups.
2. Verify single-writer authority and an independently observable fencing mechanism.
3. Simulate loss of a staging region or primary database endpoint. Stop if fencing or quorum is ambiguous.
4. Establish independent telemetry, recover bootstrap access and verify keys, network, storage, capacity and IaC state ownership.
5. Verify the former writer is fenced. Confirm replay position and the permitted loss before a supported promotion or isolated restore. Verify a single writer and reconcile Kubernetes dependencies.
6. Re-route **staging** traffic and execute end-to-end reads/writes with integrity assertions.
7. Measure observed RPO/RTO and compare to the documented tier objectives.
8. Reconcile and fail back only after independent approval. Preserve any divergent-write evidence.

## 10. Failure scenarios and troubleshooting

| Failure | Diagnosis | Safe response |
|---|---|---|
| Fault escapes namespace | labels/RBAC | abort and isolate controller |
| Stop switch unavailable | independent controller status | block startup or invoke emergency containment |
| No SLO baseline | missing telemetry | cancel drill |
| Alert delayed | routing/paging | fix alert chain |
| Voluntary eviction blocked | disruption allowance and ready replicas | restore healthy capacity before retrying |
| HPA insufficient | saturation | revert workload change |
| Node pressure spreads | eviction events | stop and scale |
| Network partition persists | policy/routing | remove staged fault |
| Region quota exhausted | capacity errors | pre-provision |
| DNS TTL stalls cutover | resolver evidence | validate traffic path |
| GitOps undoes recovery | sync logs | pause scoped reconciliation |
| Terraform state lock held | backend owner | investigate. No forced unlock |
| KMS unavailable | grants and key policy | approved recovery identity |
| Backup corrupt | checksum/restore | select verified point |
| PostgreSQL WAL gap | archive coverage | reject PITR target |
| MongoDB loses majority | election status | restore quorum |
| Redis data-loss breach | RDB/AOF offset | classify RPO breach |
| Kafka ISR shrink | broker and ISR | recover replicas |
| Elasticsearch shard recovery fails | snapshot/cluster logs | re-restore safely |
| RTO target exceeded | event timeline | record failure and remediate |

## 11. Production runbooks

**RB-01 Experiment approval** — validate change ID, owner, safety hypothesis, blast radius, approvals and on-call coverage.

**RB-02 Preflight** — verify backups, restore, telemetry, stop switch, SLO baseline, capacity and rollback.

**RB-03 Abort** — halt fault injection, restore known-good state, verify customer-facing SLO and record incident.

**RB-04 Kubernetes recovery** — inspect PDB/HPA, events, PV, scheduling, ingress and application transactions.

**RB-05 DBRE recovery** — validate quorum, fencing, replication, PITR, checksums and write authority.

**RB-06 Regional recovery** — verify IAM/KMS, state, networking, target capacity and traffic cutover.

**RB-07 IaC reconciliation** — review plan and state drift. Use approved Git changes, never ad hoc state edits.

**RB-08 RPO/RTO verification** — collect UTC event timestamps, last recoverable write and restored transaction.

**RB-09 Evidence preservation** — archive experiment definition, approvals, metrics, logs, checksums and stop decisions.

**RB-10 Remediation** — assign action owner, deadline, acceptance criteria and next scheduled drill.

## 12. Enterprise acceptance scorecard (100 points)

| Domain | Points |
|---|---:|
| Experiment scope, ownership and authorization | 15 |
| Blast-radius constraints and stop switch | 15 |
| Baseline SLOs, alerts and telemetry | 10 |
| Backup, restore and state recovery | 15 |
| Kubernetes and cross-region recovery | 10 |
| DBRE quorum, fencing and data integrity | 15 |
| Observed RPO/RTO and rollback | 10 |
| Evidence, findings and remediation | 10 |
| **Total** | **100** |

The [acceptance checklist](../labs/chapter-104/acceptance.md) requires at least 90 points and every mandatory control including explicit authorization, limited blast radius, functioning stop switch, recovery evidence, data correctness, observed RPO/RTO within objectives and independent SRE/DBRE sign-off. Any missing gate is **NO-GO**.

## 13. Cleanup and next chapter
Remove only approved staging fault objects and disposable resources. Confirm the absence of residual network rules, taints or fault controllers. Retain audit evidence and legally required backups.

> **Operational check.** AWS FIS uses CloudWatch alarms as stop conditions. Prepare separate recovery steps for changes already made. [AWS FIS stop conditions](https://docs.aws.amazon.com/fis/latest/userguide/stop-conditions.html).

## 14. Official references

- [AWS FIS stop conditions](https://docs.aws.amazon.com/fis/latest/userguide/stop-conditions.html)
- [AWS FIS targets](https://docs.aws.amazon.com/fis/latest/userguide/targets.html)
- [Azure Chaos Studio classic experiments](https://learn.microsoft.com/en-us/azure/chaos-studio/chaos-studio-chaos-experiments)
- [Google Cloud recovery testing](https://docs.cloud.google.com/architecture/framework/reliability/perform-testing-for-recovery-from-failures)
- [Kubernetes disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Kubernetes namespaces](https://kubernetes.io/docs/concepts/overview/working-with-objects/namespaces/)
- [Kubernetes NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Google SRE alerting on SLOs](https://sre.google/workbook/alerting-on-slos/)
- [Prometheus query functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [Terraform state locking](https://developer.hashicorp.com/terraform/language/state/locking)
- [OpenTofu state locking](https://opentofu.org/docs/language/state/locking/)
- [Argo CD automatic sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Python SQLite transactions](https://docs.python.org/3/library/sqlite3.html)
- [Principles of Chaos Engineering](https://principlesofchaos.org/)
- [Azure Chaos Studio Workspaces](https://learn.microsoft.com/en-us/azure/chaos-studio/chaos-studio-workspaces-overview)

[← 103](103-iac-cross-region-disaster-recovery-orchestration-failover-fencing-split-brain-prevention.md) · [Part 21](../README.md#part-21) · [Contents](../README.md) · [Lab 104](../labs/chapter-104/) · [105 →](105-enterprise-iac-disaster-recovery-multi-region-resilience-operational-acceptance-capstone.md)
