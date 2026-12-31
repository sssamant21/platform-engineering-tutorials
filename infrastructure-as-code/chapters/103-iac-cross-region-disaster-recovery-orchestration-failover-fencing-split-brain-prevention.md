# Chapter 103 — IaC Cross-Region Disaster Recovery Orchestration, Failover, Fencing and Split-Brain Prevention

[← 102](102-iac-backup-automation-cross-region-replication-immutable-recovery-points-recovery-validation.md) · [Part 21](../README.md#part-21) · [Contents](../README.md) · [Lab 103](../labs/chapter-103/) · [104 →](104-iac-disaster-recovery-automation-chaos-engineering-recovery-drills-continuous-resilience-validation.md)

**Part 21 — Disaster Recovery · Chapter 103/120 · Enterprise SRE/DBRE**

The Orders API in East stops responding. West has a healthy replica. A monitoring probe cannot reach East, but a batch worker there may still have an open database connection. Should West accept writes?

**Block promotion until the team can establish exclusive write authority.** A network partition can isolate the observer while the old writer continues to accept orders. Changing DNS can leave existing connections and cached routes intact.

## 1. Learning objectives

Explain how a planned switchover differs from an emergency failover. Identify the system that enforces write ownership, demonstrate rejection of stale writes and measure recovery against the service contract. Apply the backup and restore checks from Chapters 101 and 102 before rehearsing a return to the original site.

This chapter covers a single-writer service. The [offline exercise](../labs/chapter-103/README.md) runs concurrent SQLite clients on one machine. It uses fictional regions, timestamps, quorum evidence and approvals. It makes no cloud changes.

## 2. Reference architecture

| Layer | Decision | Evidence |
|---|---|---|
| Detection | Is there customer impact? | Independent client probes, failed requests and the impact start time |
| Authority | Which system can grant writes? | Current membership, writer generation and the supported fencing mechanism |
| Recovery | Is West ready? | Replay position, verified records, backup, identity, keys and capacity |
| Delivery | Can another controller reverse the change? | IaC ownership, GitOps reconciliation scope and approved plan |
| Routing | Can clients use the new writer? | New and existing sessions, business transaction, latency and errors |
| Return | Can East resume safely? | Reconciled writes, synchronized replica and a new handoff decision |

The SQLite exercise uses signed 64-bit generations. Promotion can finish at the largest generation. The next fence must fail before incrementing beyond that limit. Stop handoffs before exhaustion and arrange a controlled migration without reusing an old generation.

An **epoch** is a generation number for write authority. In this exercise the store verifies both the region and epoch on every write. A client checking a lease and then writing to a store that ignores the lease can resume after a pause and write with expired authority.

## 3. Cross-region design patterns

| Pattern | Recovery posture | Main risk |
|---|---|---|
| Cold restore | Rebuild and restore isolated backups | Longer RTO |
| Pilot light | Data/services partly warm | Bootstrap dependencies |
| Warm standby | Replicated data and ready compute | Lag and cost |
| Active/active | Both regions serve traffic | Conflict resolution and split brain |
| Active/passive database | One authoritative writer | Promotion and fencing |
| Multi-region object backup | Protected copies under configured retention | Key and access dependencies |

Document consistency semantics, replication mode, regional quotas, encryption keys, identity, certificates, container images, observability and third-party dependencies. The selected pattern does not guarantee RPO/RTO without observed drills.

## 4. Fencing and split-brain prevention

**Fencing** prevents a former writer from committing changes. **Split brain** occurs when conflicting authorities can accept changes independently. Choose a mechanism enforced by the actual platform, such as a managed role transition, storage write denial or verified isolation of the former host. Check every path including background workers, direct clients and scheduled jobs.

| Phase | East | West | Condition for advancing |
|---|---|---|---|
| Normal | Writer, epoch 1 | Standby | Approved decision and verified target |
| Frozen | Denied | Denied | Independent confirmation of the old writer fence |
| Recovery | Denied | Writer, epoch 2 | Transaction, integrity and service checks |
| Failback freeze | Denied | Denied | West fenced and all acknowledged changes reconciled |
| Returned | Writer, epoch 3 | Denied | Old East epoch 1 and West epoch 2 requests both fail |

The table models the local exercise. Some managed platforms combine fencing and promotion in one supported operation. Follow that platform's documented authority protocol. Maintain the fence until the previous writer has been safely rebuilt or rejoined. A timeout or failed ping alone cannot establish the fence.

### Choose the correct operation

- **Planned switchover.** Coordinate a write drain, capture the last acknowledged commit and wait for the target to apply it. If the positions cannot be reconciled, postpone the switch. Use the documented synchronized handoff.
- **Emergency failover.** Declare impact, protect evidence, establish authority and identify the last consistent recoverable point. If the source is unreachable, compare the replica with independently recorded acknowledgements. Escalate unknown or excessive loss. The lab blocks when evidence is missing.
- **Failback.** Treat the recovery writer as authoritative after it accepts new transactions. Preserve both histories, resolve divergence and resynchronize the return site. Hand back ownership only after a new approval and fence. A DNS reversal by itself can strand new orders.

### Platform-specific authority

| Platform | Check before directing writes |
|---|---|
| PostgreSQL | Verify the HA manager's decision, fence the former primary, compare WAL positions on the correct timeline and plan how the old node will rejoin. A lag interval alone cannot prove the last acknowledged transaction is present. |
| MongoDB | Check the replica set's voting majority, elected primary and write concern. Preserve evidence of writes that may roll back. Avoid forcing a new membership during an ambiguous partition. |
| Redis Sentinel | Distinguish quorum for objective-down detection from majority authorization for failover. Asynchronous replication can lose acknowledged writes. Check client discovery and old-primary exposure. |
| Kafka | Check KRaft controller quorum separately from partition leadership, in-sync replicas and producer acknowledgement settings. Cross-cluster recovery also requires producer ownership and consumer offset reconciliation. |

## 5. Cloud, IaC and Kubernetes orchestration

| Service | Design question |
|---|---|
| AWS Aurora Global Database | Can a planned switchover synchronize the secondary, or does the outage require a failover with potential loss? Verify the new writer endpoint and client reconnection. |
| Azure SQL failover groups | Which databases and listener endpoints move together? Check replication state and the data-loss implications of forced failover. |
| Google Cloud SQL for PostgreSQL | Which cross-region replica operation does the deployment support? Confirm asynchronous replay, client routing and how protection will be re-established. |

Before changing infrastructure, verify recovery-region quotas, credentials, key access, certificates, registry access, network reachability and independent telemetry. Use one authorized IaC workflow per resource. Backends differ in locking support. A Terraform or OpenTofu state lock protects operations on that state. It cannot stop a database client or a second workflow using another state file.

For Kubernetes, inspect storage topology, secret recovery, operators, network policy and ingress. A Lease in one cluster cannot by itself coordinate two independent control planes. Assign one controller to each singleton resource. If reconciliation could restore the old writer, scope or suspend the conflicting automation through its owning configuration. Check parent controllers such as ApplicationSets. Reconcile the approved Git revision before resuming automation.

## 6. Lab A — Rehearse the writer handoff

Start at the repository root with Bash and Python 3.10+ including SQLite. Keep the same shell throughout.

~~~bash
cd infrastructure-as-code/labs/chapter-103
python3 rehearsal.py fixtures/safe.json
~~~

The [evidence review](../labs/chapter-103/rehearsal.py) checks a completed synthetic drill. Its result is retrospective. The [authority model](../labs/chapter-103/authority.py) then replays the handoff in a temporary database. The condition on the current owner and epoch is part of the same SQL statement that records the write. Fencing clears the owner, advances the epoch and reserves the target. Promotion requires the pending target and exact new epoch. A unique request ID suppresses duplicate inserts in this one ledger.

| UTC on October 19, 2026 | Milestone |
|---|---|
| 11:59:50 | Last verified consistent application marker |
| 12:00:00 | Customer impact starts |
| 12:02:00 | Failure detected |
| 12:09:30 | Old writer fenced |
| 12:09:45 | Independent observer confirms the fence |
| 12:09:55 | Replica lag sampled at four seconds |
| 12:10:00 | West promoted |
| 12:15:00 | Staging route moves |
| 12:25:00 | Business transaction and service checks complete |

The **recovery point gap is 10 seconds**, measured from the application marker to impact. The **recovery duration is 25 minutes**, measured from impact through validation. The sample meets a 30-second RPO and 60-minute RTO. The four-second replication metric is a separate operational signal. It cannot replace the application marker.

The exercise limits lag to 15 seconds and requires a sample taken after fence observation or at the same instant, no more than ten seconds before promotion. Fence confirmation must precede promotion by at most 30 seconds. These training rules do not guarantee that a real fence persists. Recheck live authority if conditions change.

Expect REHEARSAL_READY and exactly three records, one each from East epoch 1, West epoch 2 and East epoch 3. The shared ledger stands in for completed data reconciliation. The simulated marker and timestamps are independent of SQLite execution time.

## 7. Lab B — Challenge the decision

~~~bash
bash run-preflight.sh
~~~

The deliberately unsafe example scores 100 and reports the source as unreachable. It must return BLOCK for fencing and fence_receipt. The CLI uses status 0 for rehearsal readiness, 1 for a block and 2 for invalid invocation or unreadable input.

~~~bash
python3 - <<'LAB'
from rehearsal import read, review
d = read("fixtures/safe.json")
d["lag_sampled"] = "2026-10-19T12:09:49Z"
assert "stale_lag" in review(d)["failed"]
d = read("fixtures/safe.json")
d["marker"] = "2026-10-19T11:59:29Z"
assert "rpo" in review(d)["failed"]
d = read("fixtures/safe.json")
d["controls"]["gitops_scoped"] = False
assert review(d)["decision"] == "BLOCK"
LAB
~~~

The concurrency test starts eight separate clients at a barrier. Across four handoffs, exactly one competing fence and one promotion per round must succeed. It also races duplicate order submissions. SQLite serializes writes to a single store. This test cannot establish distributed consensus, network partition tolerance or real cross-region durability.

With both CLIs installed, run the optional [plan checks](../labs/chapter-103/native/main.tf).

~~~bash
bash run-plan.sh terraform
bash run-plan.sh tofu
~~~

Each engine accepts three static configurations and rejects nine unsafe or invalid ones. The valid states are East only, no writer with no route, and West only. A valid end state says nothing about the order in which infrastructure would change. The plans create no resources and grant no write authority.

## 8. Lab C — Isolated planned switchover

1. Obtain approval for a disposable staging topology with synthetic records and isolated credentials. Verify account, cluster, backend, target capacity, backups and independent access.
2. Establish a baseline of acknowledged request IDs, checksums, current writer, replication position, routes and service objectives. Review the exact recovery plan and prevent conflicting reconciliation.
3. Drain all writers including batch processes. Record the final commit and confirm the replica has applied it. Stop if the platform cannot prove synchronization.
4. Follow the supported handoff procedure. Verify the old role cannot commit, the target is the sole writer and all expected records are present. Stop if authority is ambiguous.
5. Direct a limited set of staging clients to the target. Test an existing session, a fresh connection and a retried request. Check persistence, latency, errors and any missing or duplicate records.
6. Before failback, resynchronize the original site and compare all writes accepted by the recovery site. Obtain approval, repeat the controlled handoff and verify restored redundancy. Remove temporary access and preserve evidence.

## 9. Lab D — Failure matrix

Use authorized disposable environments. For each case record impact, UTC timeline, decision, containment, measured recovery and independent reviewer.

| Injected condition | Expected decision and next check |
|---|---|
| Primary site unavailable | Identify the authority service and confirm a supported fence |
| Network partition | Withhold promotion while ownership is ambiguous |
| Stale DNS or pooled connection | Confirm the former writer rejects requests and measure reconnect time |
| Recovery key inaccessible | Block restore and test the approved independent access path |
| Lag spike or missing telemetry | Hold promotion and compare durable application markers |
| IaC backend unavailable | Prevent parallel state writers and validate isolated bootstrap |
| Competing GitOps reconciliation | Stop the conflicting controller and verify desired state ownership |
| Registry unavailable | Verify a trusted mirrored image by digest |
| Corrupt recovery point | Quarantine it and reassess the gap using a verified alternate |
| Target capacity exhausted | Hold traffic expansion until the recovery site passes load checks |

## 10. Troubleshooting scenarios

| Scenario | Evidence | Safe action |
|---|---|---|
| Old writer can still commit | controlled staging write proof | block promotion and verify fencing |
| Lost quorum | membership/lease logs | withhold manual promotion and recover voting majority |
| Replica lag exceeds policy | replay position and sample age | pause and reconcile committed writes |
| DNS cutover delayed | resolver traces | verify TTL and routing |
| Two GitOps controllers conflict | reconciliation events | suspend conflicting sync |
| Terraform state lock held | backend lock owner | verify ownership before any unlock |
| Recovery KMS denied | key grants | audited break-glass |
| DR region quota exceeded | capacity errors | reserve approved capacity |
| PostgreSQL split-brain risk | leader epoch, writes | fence old primary |
| MongoDB minority partition | replica majority | restore quorum |
| Redis stale replica | offsets/AOF | assess lost writes |
| Kafka ISR shrink | broker lag, ISR | restore replicas |
| PVC in wrong zone | CSI events | validate a compatible restore target |
| Ingress routes to old region | edge logs | correct staged routing |
| Restore checksum mismatch | data validation | quarantine restore |
| Secret version mismatch | auth errors | reconcile approved secret |
| Certificate invalid in DR | TLS checks | renew/recover trust chain |
| Backup copy inaccessible | account permissions | recover independent identity |
| RTO breached | timeline | document breach and remediation |
| Failback duplicates writes | reconciliation ledger | stop writes and repair |

## 11. Production runbooks

**RB-01 Declare regional incident** — incident commander, blast radius, communication, SLO and RPO/RTO decision.

**RB-02 Establish authority** — inspect quorum/lease and verify independent old-primary fencing.

**RB-03 Prepare recovery region** — validate IAM, KMS, network, DNS, IaC state, quotas and registry.

**RB-04 Recover DBRE writer** — verify replay point, backups and single-writer promotion.

**RB-05 Restore Kubernetes** — apply dependency ordering, protect singleton operators and validate PVs.

**RB-06 Switch traffic** — stage routing, monitor TTL, validate business transactions and error budget.

**RB-07 Roll back unsafe cutover** — stop new writes, preserve logs, choose consistent writer and recover.

**RB-08 Controlled failback** — reconcile divergent data, validate target, fence old writer and approve switch.

**RB-09 RPO/RTO evidence** — record UTC event times, last acknowledged write and verified service restoration.

**RB-10 Post-incident acceptance** — archive plans, approvals, audit logs, checksums, remediation owners and drill results.

## 12. Enterprise reliability acceptance (100 points)

| Control | Points |
|---|---:|
| BIA, service inventory and RPO/RTO | 10 |
| Fencing, quorum and single-writer proof | 20 |
| Replication and DBRE data integrity | 15 |
| IaC state and recovery bootstrap | 10 |
| Cloud/Kubernetes regional readiness | 10 |
| Traffic cutover and SLO verification | 10 |
| Rollback and failback | 10 |
| Observed recovery objectives and evidence | 10 |
| Independent approvals and security | 5 |
| **Total** | **100** |

The [acceptance record](../labs/chapter-103/acceptance.md) requires at least 90 points, verified fencing, quorum, DB consistency, observed RPO/RTO, rollback, security and SRE/DBRE approvals. Missing any mandatory control is **NO-GO** regardless of score.

## 13. Cleanup and evidence
Preserve sanitized change records, leadership evidence, replication offsets, plan hashes, UTC recovery timeline, application transaction proof, approvals and failback logs. Clean up only disposable staging resources after explicit owner approval. Never perform destructive production fencing in a tutorial lab.

> **Operational check.** Fence the former PostgreSQL primary before allowing the promoted node to accept writes. Prevent an isolated former writer from rejoining as primary. [PostgreSQL failover](https://www.postgresql.org/docs/current/warm-standby-failover.html).

## 14. Official references

- [SQLite integer storage](https://www.sqlite.org/datatype3.html)
- [PostgreSQL failover](https://www.postgresql.org/docs/current/warm-standby-failover.html)
- [PostgreSQL replication statistics](https://www.postgresql.org/docs/current/monitoring-stats.html)
- [MongoDB replica set elections](https://www.mongodb.com/docs/manual/core/replica-set-elections/)
- [Redis Sentinel](https://redis.io/docs/latest/operate/oss_and_stack/management/sentinel/)
- [Kafka KRaft](https://kafka.apache.org/41/operations/kraft/)
- [Aurora Global Database switchover and failover](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-global-database-disaster-recovery.html)
- [Azure SQL failover groups](https://learn.microsoft.com/en-us/azure/azure-sql/database/failover-group-sql-db?view=azuresql)
- [Cloud SQL for PostgreSQL cross-region replicas](https://docs.cloud.google.com/sql/docs/postgres/replication/cross-region-replicas)
- [Terraform state locking](https://developer.hashicorp.com/terraform/language/state/locking)
- [OpenTofu state locking](https://opentofu.org/docs/language/state/locking/)
- [Kubernetes Leases](https://kubernetes.io/docs/concepts/architecture/leases/)
- [Argo CD automated sync](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [SQLite transaction semantics](https://www.sqlite.org/lang_transaction.html)
- [Amazon Route 53 record TTL](https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/resource-record-sets-values-basic.html)

[← 102](102-iac-backup-automation-cross-region-replication-immutable-recovery-points-recovery-validation.md) · [Part 21](../README.md#part-21) · [Contents](../README.md) · [Lab 103](../labs/chapter-103/) · [104 →](104-iac-disaster-recovery-automation-chaos-engineering-recovery-drills-continuous-resilience-validation.md)
