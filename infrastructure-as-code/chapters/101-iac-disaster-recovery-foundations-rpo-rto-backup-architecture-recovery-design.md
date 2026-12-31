# Chapter 101 — IaC Disaster Recovery Foundations, RPO/RTO, Backup Architecture and Recovery Design

[← 100](100-enterprise-iac-finops-reliability-acceptance-capstone.md) · [Part 21](../README.md#part-21) · [Contents](../README.md) · [Lab 101](../labs/chapter-101/) · [102 →](102-iac-backup-automation-cross-region-replication-immutable-recovery-points-recovery-validation.md)

**Part 21 — Disaster Recovery · Chapter 101/120 · Enterprise SRE/DBRE**

An orders service loses its primary site at 12:00 UTC. The database starts at 12:20, but customers cannot complete a validated order until 12:35. A manager asks whether the team met its 15-minute data-loss objective and 60-minute service recovery objective. What evidence would justify saying yes?

## 1. Learning objectives

By the end of this chapter you can set a service recovery contract, identify dependencies that could prevent a restore, calculate the two recovery intervals and withhold approval when evidence is missing. Review the state, Kubernetes, security and SLO chapters before attempting a live rehearsal.

The [local lab](../labs/chapter-101/README.md) creates and restores a real temporary SQLite database with fictional orders. Its incident times, cloud protections and reviewer identities are simulated. The separate Terraform and OpenTofu plans contain no provider resources.

## 2. Recovery theory and terminology

Set two separate [recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_planning_for_recovery_objective_defined_recovery.html). The **recovery point objective (RPO)** answers how far back the team can afford to go when restoring data. The **recovery time objective (RTO)** sets the longest the business can wait for the agreed capability to return. Business and service owners set both before an incident. Use a common clock and retain the source of each timestamp.

| UTC on October 19, 2026 | Evidence | Meaning |
|---|---|---|
| 11:50 | Last verified recovered commit | Order 2 is present |
| 11:57 | Later commit in the source ledger | Order 3 is absent from the restored copy |
| 12:00 | Customer impact and write interruption begin | Both clocks use this event in the exercise |
| 12:05 | Alert acknowledged | Five minutes of interruption have already elapsed |
| 12:20 | Database opens | Routing and application validation remain |
| 12:34 | Test write persists across a new connection | The write path works locally |
| 12:35 | End-to-end validation completes | The agreed service has returned |

- **Recovery point gap** = interruption time − latest verified consistent recovery point = 12:00 − 11:50 = **10 minutes**. This meets the 15-minute objective. One known order is missing. The time gap alone cannot tell you how many transactions were lost.
- **Recovery duration** = validated service restoration time − business-impact start = 12:35 − 12:00 = **35 minutes**. This meets the 60-minute objective. Starting at detection would understate the outage by five minutes.
- **Unverified evidence** means the result is unknown. Never substitute zero for a missing commit marker or an untested endpoint. For a quiet system, use a verified recovery watermark or a periodic committed marker to distinguish inactivity from data loss.

The lab reports these measurements as observed_rpo_minutes and observed_rto_minutes. Compare unrounded intervals against the objectives. In a corruption incident, preserve separate times for the first bad write, detection and customer impact. Select the last consistent point before corruption and reconcile later valid writes separately.

High availability (HA) keeps a service operating through specified faults. Disaster recovery (DR) restores operations after a disruptive event. Their scope can overlap. Mean time to recovery summarizes historical incidents and cannot guarantee a future RTO. Replication can propagate mistakes and deletion. Preserve independently restorable history and validate it.

## 3. Recovery architecture

| Recovery layer | What must survive | Proof to collect |
|---|---|---|
| Bootstrap | Emergency access, key service, network and DNS | A recovery operator can authenticate and decrypt a test artifact without the primary site |
| Infrastructure | Git revision, providers, modules, registry, backend and state | A separate backend opens and a reviewed plan matches inventory |
| Data | Protected baseline, transaction history, integrity evidence | A consistent recovery point and application records are readable |
| Service | Cluster capacity, certificates, secrets, routing and identity | A representative transaction succeeds and meets the service objective |
| Return path | Fencing, replay, reconciliation and audit | One authorized writer remains and the failback plan preserves new writes |

Map dependencies before a drill. If the only credentials for the state backend are stored in the cluster being rebuilt, provision a separately controlled recovery path. Keep emergency access auditable. Separate production administration, backup administration and recovery approval.

## 4. Select a recovery strategy

| Strategy | Typical fit | Major limitation |
|---|---|---|
| Backup and restore | Cost-sensitive workloads with longer RTO | Rebuild, data transfer and restore duration |
| Pilot light | Critical data with minimal warm compute | Scaling, bootstrap and dependency readiness |
| Warm standby | Shorter RTO with reduced duplicate capacity | Continuous replication and operating expense |
| Active/active | Very low service interruption targets | Split-brain, conflict resolution, consistency |
| Cross-region replica | Regional loss | Corruption/deletion may replicate |
| Immutable cross-account backup | Ransomware/credential compromise | Requires tested key and identity recovery |

Do not assign numeric RPO/RTO guarantees to a pattern without timed drills under realistic load and failure scope.

## 5. Cloud and IaC design controls

### Protect recovery copies

| Platform | Design review | Evidence to request |
|---|---|---|
| AWS | Check AWS Backup Vault Lock mode, compliance grace period, workload copy support and destination key permissions | Restore a supported recovery point in the intended account and Region |
| Azure | Verify vault type, workload support and whether immutability is enabled or locked | Demonstrate restore access, target capacity and key availability in the selected location |
| Google Cloud | Check Backup and DR vault location, minimum enforced retention and lock status | Prove that the recovery project can use the copy, identity and key |

Location separation protects against site loss. Administrative separation limits what a compromised identity can alter. Retention controls protect historical versions. None alone guarantees recovery. Review irreversible lock settings with security and retention owners before implementation. This exercise changes no locks.

### Terraform and OpenTofu

Treat state and plan files as sensitive. Restrict and log access, encrypt stored copies and retain protected versions. Preserve backend bootstrap configuration, the exact code revision, provider locks and versioned module sources. Store recovery key access separately. Test a copied state against isolated credentials and infrastructure. A copied state may still reference production objects. Inspect identity, lineage, serial and resource addresses before any reconciliation. Never push an old state into production as a routine rollback.

### Kubernetes

For a self-managed control plane, an etcd backup protects Kubernetes API state. Persistent volume contents and external database records need separate protection. Check the provider recovery interface for managed clusters. Rebuild network and storage integrations, identity, CRDs and controllers in dependency order. Verify admission webhooks are reachable before restoring objects they govern. Check RBAC, secrets, volume attachments, certificates and ingress before admitting traffic.

### Database and messaging checks

| Workload | Restore requirement | Acceptance probe |
|---|---|---|
| PostgreSQL | Compatible base backup and a continuous required WAL sequence for point-in-time recovery (PITR) | Confirm the intended timeline, recovery target, committed markers and extension availability |
| MongoDB | A deployment-appropriate consistent backup including sharded metadata where applicable | Verify cross-shard application invariants, replica health and read/write behavior |
| Redis | Persistence files that match the configured RDB or AOF durability policy | Check key values, expiry behavior and the ability to rebuild disposable cache data |
| Kafka | Recoverable records, topic settings, permissions and consumer positions | Compare offsets with application checkpoints and detect gaps or duplicate processing |
| Elasticsearch | Supported repository snapshot with compatible indices and required feature state | Validate shard recovery, aliases, representative searches and document counts |

Fencing prevents the former primary from accepting conflicting writes. Establish it before a replacement takes ownership in a single-writer design. Use an isolated endpoint for write probes. Reconcile missing transactions with the business owner even when the time objective passes.

## 6. Lab A — Restore a disposable database

Start in the repository root using Bash and Python 3.10+ with SQLite support. Run all blocks in one shell.

~~~bash
cd infrastructure-as-code/labs/chapter-101
python3 restore.py
python3 rehearsal.py fixtures/safe.json
~~~

[restore.py](../labs/chapter-101/restore.py) commits two orders, creates an online backup and commits a third order to the source. It closes the source, verifies the backup digest and restores into a separate file. It checks database integrity, compares order values with expected records, commits a test write and verifies that write through another connection. All temporary databases are removed on exit.

Expect recovered IDs 1 and 2, missing ID 3 and a successful write probe. The digest detects a changed file against the local reference. It cannot prove authenticity or immutability. The negative test with an incorrect amount shows why a valid SQLite file can still contain the wrong business data.

The [integrated review](../labs/chapter-101/rehearsal.py) binds this proof to the orders-db tier-1 exercise and its fixed objectives. It checks the timeline, approvals and controls and returns REVIEW_READY for the safe fixture. This status allows a reviewer to inspect the evidence. The component function in [dr_gate.py](../labs/chapter-101/dr_gate.py) only evaluates supplied values.

## 7. Lab B — Reproduce failures and estimate the recovery path

~~~bash
bash run-preflight.sh
~~~

The preflight expects both a passing case and a deliberate NO_GO. The unsafe example scores 100 but has no fencing and finishes at 13:00:01, one second late. The CLI returns 0 for review readiness, 1 for a policy denial and 2 for usage or parsing errors. Missing evidence must withhold approval. Malformed input cannot count as a successful negative test.

~~~bash
python3 - <<'LAB'
from rehearsal import read, review
from restore import restore
for fault in ("corrupt", "wrong_amount"):
    try:
        restore(**{fault: True})
    except ValueError as exc:
        print(fault, exc)
    else:
        raise RuntimeError("Unsafe restore accepted")
d = read("fixtures/safe.json")
d["evidence"]["service_restored"] = d["database_ready"]
assert review(d)["decision"] == "NO_GO"
LAB
~~~

With Terraform and OpenTofu installed, run the optional [design checks](../labs/chapter-101/native/main.tf).

~~~bash
bash run-plan.sh terraform
bash run-plan.sh tofu
~~~

Each engine exercises 12 cases. The model assumes an on-time recovery point every ten minutes and up to five minutes of additional copy delay. The estimated gap is 15 minutes if no run is missed. Bootstrap consumes ten minutes, then platform recovery and data restoration take 20 and 35 minutes in parallel, followed by 15 minutes of validation. The critical path is **10 + max(20, 35) + 15 = 60 minutes**. If data recovery depends on the platform being ready, the sequential estimate becomes **80 minutes** and fails. Include detection and coordination in the initial phase. Measure actual dependency durations before relying on concurrency. Neither estimate includes spare time for a retry.

## 8. Hands-on lab C — Recovery dependency inventory (manual)

1. Inventory service tier, owner, customer impact, regulatory retention, data stores, RPO/RTO targets and recovery region.
2. Map Git, Terraform state backend, object storage, IAM/SSO, KMS, DNS, CI/CD, container registry, secrets, network and observability dependencies.
3. Identify circular bootstrap dependencies: for example, restoring KMS access cannot depend on a Kubernetes service that itself requires that KMS key.
4. Capture backup policy, immutable retention, restore point timestamps, replica lag, encryption key access and regional separation.
5. Use an authorized isolated recovery account, project or subscription and staging namespace. Keep production resources outside the drill.
6. Restore an approved nonproduction snapshot, rebuild IaC using a separate backend and compare against expected configuration.
7. Verify data checksums, read/write transactions, user authentication, service routing, p99 latency and error budget.
8. Record start/end timestamps, observed RPO/RTO, incident commander, DBRE owner, SRE reviewer and evidence hashes.

**Acceptance:** A successful API response without restored data correctness or dependency validation is insufficient.

## 9. Hands-on lab D — Failure injection and rollback (manual)

Run authorized drills for (a) a single node/AZ outage, (b) loss of the primary database, (c) a corrupted backup, (d) inaccessible KMS key, (e) unavailable Terraform backend, (f) DNS propagation delay and (g) compromised production credentials. Test with synthetic or isolated staging data. Use a documented stop condition, business owner approval and clean rollback. For each scenario, measure recovery milestones and record whether objectives were met.

For each drill record the incident scope, injected condition, expected stop signal, last consistent commit, customer-impact start, validation end and evidence owner. Stop on any unexpected production access, unknown writer ownership, integrity mismatch or missing telemetry. Keep recovery traffic isolated until the incident commander and DBRE resolve the issue. If the recovery site accepted writes, reconcile them before switching back.

## 10. Troubleshooting scenarios

| Failure | Investigation | Safe recovery |
|---|---|---|
| Backup exists but restore fails | format, permissions, encryption, integrity | restore known-good point |
| RPO breach | log archive gap, lag, snapshot age | stop promotion, repair pipeline |
| RTO breach | bootstrap bottleneck, restore throughput | increase tested recovery capacity |
| Terraform state unavailable | backend region, IAM, locks | isolated versioned state recovery |
| Recovery key inaccessible | KMS/IAM grants | break-glass key procedure |
| DNS switch ineffective | TTL, resolver caches | validated traffic steering |
| Split-brain after failover | fencing and leader ownership | fence old primary |
| PostgreSQL WAL missing | archive continuity | select valid PITR boundary |
| MongoDB inconsistent restore | shard/replica consistency | restore consistent set |
| Redis stale persistence | RDB/AOF timestamp | assess tolerated loss |
| Kafka ISR collapse | replicas, disk, network | restore quorum/replicas |
| Kubernetes PV unavailable | CSI, zone, class | restore to compatible storage |
| CRD restoration blocked | operator ordering | restore CRDs first |
| Container registry down | image availability | use verified mirrored images |
| Backup deletion attempt | immutable policy | isolate credentials, audit |
| Observability blind spot | telemetry independence | use out-of-band probes |
| App writes fail after DR | secrets, permissions, routing | repair dependencies |
| Data checksum mismatch | restore consistency | quarantine and re-restore |
| Recovery site underprovisioned | quotas and capacity | pre-reserve resources |
| Recovery drill no evidence | missing timestamps/owner | classify as unverified |

## 11. Production runbooks

**RB-01 Declare disaster** — confirm scope, customer impact, incident commander, change freeze, communication and recovery objectives.

**RB-02 Restore IaC state** — validate immutable/versioned state, restore to isolated backend, compare plans, approve controlled reconciliation.

**RB-03 Recover encryption and identity** — use audited break-glass, validate least privilege and revoke emergency credentials after recovery.

**RB-04 Restore Kubernetes platform** — validate cluster, CNI/CSI, CRDs, operators, RBAC, workloads, ingress and external dependencies.

**RB-05 Restore database** — select verified recovery point, run application-consistent restore, validate checksums and replication, obtain DBRE approval.

**RB-06 Regional failover** — verify fencing, activate recovery region, switch traffic, confirm end-to-end transactions and SLO.

**RB-07 RPO/RTO evidence** — record UTC outage start, latest recoverable commit, restored business transaction, gaps and reviewer.

**RB-08 Failback** — assess data divergence, reconcile, schedule reversible migration and preserve audit evidence.

**RB-09 Compromised backup identity** — quarantine credentials, verify immutable copies and independently accessible keys.

**RB-10 Post-incident** — reconcile lost writes, document impact, create remediation owners and schedule a new recovery drill.

## 12. Enterprise DR acceptance (100 points)

| Domain | Points |
|---|---:|
| Business impact and RPO/RTO contracts | 10 |
| Backup integrity, immutability and isolation | 15 |
| IaC state and bootstrap recovery | 15 |
| Cloud and Kubernetes dependency recovery | 10 |
| DBRE consistent restore and PITR | 20 |
| Regional failover, fencing and failback | 10 |
| Observed RPO/RTO and service SLO evidence | 10 |
| Runbooks, approval, audit and security | 10 |
| **Total** | **100** |

**Production acceptance** requires at least 90/100 and verification of all mandatory controls including recoverable state, successful application-consistent restore, observed RPO/RTO within target, verified fencing, accessible independent recovery credentials and signed owner, SRE and DBRE approval. See the [evidence checklist](../labs/chapter-101/acceptance.md). A failed mandatory gate is **NO-GO** regardless of score.

## 13. Cleanup and evidence

Preserve sanitized test reports, state/backup hashes, UTC timeline, restore validation, approval records, incident notes and RPO/RTO calculations. Delete only explicitly authorized disposable staging resources. Do not delete production backups, rotate live KMS keys or alter production state during this exercise.

> **Operational check.** RPO concerns tolerated data loss over time. RTO concerns the delay before service recovery. Measure each independently. [AWS recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_planning_for_recovery_objective_defined_recovery.html).

## 14. Official references

- [AWS recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_planning_for_recovery_objective_defined_recovery.html)
- [AWS recovery strategies](https://docs.aws.amazon.com/whitepapers/latest/disaster-recovery-workloads-on-aws/disaster-recovery-options-in-the-cloud.html)
- [AWS Backup Vault Lock](https://docs.aws.amazon.com/aws-backup/latest/devguide/vault-lock.html)
- [Azure immutable vaults](https://learn.microsoft.com/en-us/azure/backup/backup-azure-immutable-vault-concept)
- [Google Cloud backup vaults](https://docs.cloud.google.com/backup-disaster-recovery/docs/concepts/backup-vault)
- [Terraform sensitive data and state](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [OpenTofu state and plan encryption](https://opentofu.org/docs/language/state/encryption/)
- [Kubernetes etcd operations](https://kubernetes.io/docs/tasks/administer-cluster/configure-upgrade-etcd/)
- [PostgreSQL continuous archiving and point-in-time recovery](https://www.postgresql.org/docs/current/continuous-archiving.html)
- [MongoDB self-managed backups](https://www.mongodb.com/docs/manual/core/backups/)
- [Redis persistence](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/)
- [Apache Kafka cross-cluster mirroring](https://kafka.apache.org/41/operations/geo-replication-cross-cluster-data-mirroring/)
- [Elasticsearch snapshots and restore](https://www.elastic.co/docs/deploy-manage/tools/snapshot-and-restore)
- [Python SQLite backup API](https://docs.python.org/3/library/sqlite3.html#sqlite3.Connection.backup)
- [SQLite integrity checks](https://www.sqlite.org/pragma.html#pragma_integrity_check)

[← 100](100-enterprise-iac-finops-reliability-acceptance-capstone.md) · [Part 21](../README.md#part-21) · [Contents](../README.md) · [Lab 101](../labs/chapter-101/) · [102 →](102-iac-backup-automation-cross-region-replication-immutable-recovery-points-recovery-validation.md)
