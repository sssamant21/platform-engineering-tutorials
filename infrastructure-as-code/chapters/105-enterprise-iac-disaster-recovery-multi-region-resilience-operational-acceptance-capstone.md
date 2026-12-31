# Chapter 105 — Enterprise IaC Disaster Recovery, Multi-Region Resilience and Operational Acceptance Capstone

[← 104](104-iac-disaster-recovery-automation-chaos-engineering-recovery-drills-continuous-resilience-validation.md) · [Part 21](../README.md#part-21) · [Contents](../README.md) · [Lab 105](../labs/chapter-105/) · [106 →](106-enterprise-iac-platform-architecture-multi-team-operating-models-golden-paths.md)

**Part 21 — Disaster Recovery · Chapter 105/120 · Enterprise SRE/DBRE**

The payments API is down during a regional outage. The recovery database opens successfully, but one acknowledged payment is missing and a downstream consumer has already processed an earlier event. Can the team restore service without losing or duplicating a payment?

**Acceptance requires three separate decisions.** Establish who may write, reconcile the payment ledger before routing customers, then review whether the full exercise met the recovery contract. A fast restore alone cannot answer any of these questions.

## 1. Capstone outcomes

Combine Chapter 101's recovery measurements, Chapter 102's destination-copy verification, Chapter 103's single-writer handoff and Chapter 104's abort rules. Produce an evidence record, a reproducible recovery test and a decision with named reviewers.

The [standalone lab](../labs/chapter-105/README.md) uses one synthetic incident. It restores a local SQLite database and simulates repeated event delivery. Cloud resources, Kubernetes, PostgreSQL, Kafka, approvals and UTC incident times are represented by training data. The four preceding labs have independent scenarios. Do not merge their timestamps or scores into this incident.

## 2. Enterprise scenario and recovery contract

The Tier-1 service uses Kubernetes, PostgreSQL, Kafka and GitOps. Its infrastructure is managed in code. East normally handles writes. West must recover without relying on East's identity service, state backend, registry, network or encryption key access.

| Service | Recovery point objective | Recovery time objective | Scope |
|---|---:|---:|---|
| Payments API | 15 minutes | 60 minutes | This exercise |
| Analytics | 4 hours | 24 hours | Illustrative separate tier |

The RPO limits potential data loss measured in time. The RTO limits interruption of the agreed business capability. Obtain business approval for real targets. For payments, account for every acknowledged transaction even when the time gap is within the objective. If an external charge is uncertain, withhold automated retry until the payment processor and internal ledger agree.

## 3. Recovery control plane

| Layer | Recovery task | Stop condition |
|---|---|---|
| Incident command | Authorize the staging drill, assign owners and verify independent monitoring | Scope expands or the stop path fails |
| Identity and backups | Prove independent decryption, protected retention and a usable destination point | Key unavailable, incomplete copy or broken recovery chain |
| IaC and GitOps | Recover the backend, inspect the plan and establish one controller per resource | Unknown lock owner, unexpected replacement or conflicting reconciliation |
| Kubernetes | Recover network, storage, RBAC, secrets, operators and ingress | Wrong volume, missing dependencies or insufficient capacity |
| Database | Confirm authority, fence East, verify quorum and recover West | Ambiguous writer ownership or inconsistent data |
| Payments and events | Reconcile IDs, amounts and consumer effects before user traffic | Missing event, conflicting amount or unresolved external effect |
| Return and review | Resynchronize East, fence West, validate the return and obtain independent reviews | Divergent histories, missing rollback proof or changed evidence |

### Provider-specific checks

- **AWS.** Verify support for the exact resource, account and Region combination. An AWS Backup copy of a continuous backup across accounts or Regions becomes a snapshot. Verify that the destination supports the intended recovery point.
- **Azure.** Confirm target service availability, quota, identity, key access and tested recovery paths. Record the selected secondary region and dependencies requiring manual recovery.
- **Google Cloud.** Check project isolation, regional placement, quotas and the ability to restore without the primary site's control path. Exercise the complete application dependency chain.

Terraform and OpenTofu state locks depend on backend support. They govern operations on the associated state. Database fencing and GitOps controller ownership need independent controls. A volume snapshot also requires a compatible restore path and workload-level consistency checks.

## 4. Required artifacts

1. **Before the drill**, preserve the business impact analysis, approved service objectives, target inventory, change record, rollback procedure and tested emergency stop.
2. **During recovery**, capture UTC milestones, the manifest and destination copy ID, key-access evidence, state lineage, reviewed plan, replica positions, writer generation and quorum evidence.
3. **Before routing**, compare the source acknowledgement journal with restored IDs and amounts. Check outbox rows, consumer positions and downstream results. Preserve any unresolved conflicts.
4. **After recovery**, record service-level objective measurements, read/write probes, rollback and return evidence, cleanup, reviewer identities and remediation owners. Keep secrets, payment details and raw state out of Git.

## 5. Work the incident

| UTC on October 19, 2026 | Event | Decision |
|---|---|---|
| 11:55 | Recovery point includes p1 and p2 | Preserve the exact application marker |
| 11:58 | Copy completes and p3 is acknowledged separately | The copied snapshot still ends at 11:55 |
| 12:00 | Customer impact begins | Start the recovery clock |
| 12:02 | Alert received | Include detection time in the outage |
| 12:08–12:10 | East fenced, independent confirmation received, West promoted | Keep customer routing closed |
| 12:16 | Missing p3 reconciled from the training journal | Verify matching amounts and events |
| 12:18 | Staging traffic directed to West | Check existing and new sessions |
| 12:24–12:25 | Synthetic payment succeeds and service validation finishes | Stop the recovery clock |
| 13:30–13:45 | Return data reconciled, West fenced and East restored as sole writer | Reject stale generations |
| 14:00–14:10 | Drill closes and two reviewers record decisions | Check that both reviewed the same evidence |

**Recovery point gap** = 12:00 − 11:55 = **5 minutes**. The copy completion time would incorrectly give two minutes. Preserve the original gap even after later journal repair. Report the remaining unreconciled payments separately.

**Recovery duration** = 12:25 − 12:00 = **25 minutes**. Promotion occurred after ten minutes, while business validation required another fifteen. Record any separate disruption during failback independently.

The local scenario checks a writer sequence of East generation 1, no writer, West generation 2, no writer, East generation 3. It compares a supplied record with that sequence. A live drill must demonstrate that both stale sessions and obsolete writers are actually denied.

## 6. Lab A — Restore and reconcile payments

Use Bash and Python 3.10+ with SQLite. Begin at the repository root and keep the same shell for all exercises.

~~~bash
cd infrastructure-as-code/labs/chapter-105
python3 payments.py
python3 capstone.py fixtures/safe.json
~~~

[payments.py](../labs/chapter-105/payments.py) commits the payment and its pending event in one transaction. This is a transactional outbox. It restores a copied backup to a separate database, checks integrity, compares the recovered rows with the training journal and replays the one missing payment.

| Payment | Amount | In initial restore | Final result |
|---|---:|---|---|
| p1 | $10.00 | Yes | Previously delivered effect retained once |
| p2 | $25.00 | Yes | One effect |
| p3 | $7.00 | No | Recovered and delivered once |
| Synthetic probe | $0.01 | No | Separate test effect |

The three payments total **$42.00**. The consumer starts with p1, then receives the four events twice. The final ledger must contain four effects including the probe. A repeated ID with a different amount must fail. The exercise assumes an available authoritative journal and permission to repair synthetic data. Real payments require an independent processor reconciliation. Kafka offsets alone cannot verify an external charge.

The [integrated review](../labs/chapter-105/capstone.py) expects 100 points, REVIEW_READY, a 300-second gap and 1,500 seconds to validated recovery. It compares canonical evidence digests with two simulated review records. A matching digest detects a changed record relative to the supplied reference. It cannot authenticate either reviewer.

## 7. Lab B — Reject unsafe recovery

~~~bash
bash run-preflight.sh
~~~

The unsafe fixture includes both reviewer records and a failed rollback. It must produce **95 points and NO_GO**. The CLI returns 0 for review readiness, 1 for denial and 2 for input parsing or invocation errors. The preflight expects that precise denial.

~~~bash
python3 - <<'LAB'
from capstone import read, review
from payments import exercise
d = read("fixtures/safe.json")
d["timeline"]["detected"] = "2026-10-19T12:03:00Z"
assert set(review(d)["failed"]) == {"sre_signoff", "dbre_signoff"}
for fault in ("corrupt", "omit_event", "conflict", "skip_repair"):
    try:
        exercise(**{fault: True})
    except ValueError as error:
        print(fault, error)
    else:
        raise RuntimeError("Unsafe recovery accepted")
LAB
~~~

The four cases cover a damaged destination copy, a missing event in an otherwise readable database, an amount conflict at the consumer and an unrepaired payment. A parsing or local restore failure leaves the score unverified. The test suite also checks every combination of the 12 binary fields in the [component scorecard](../labs/chapter-105/acceptance_gate.py).

With Terraform and OpenTofu available, test the [provider-free design](../labs/chapter-105/native/main.tf).

~~~bash
bash run-plan.sh terraform
bash run-plan.sh tofu
~~~

Both engines check 14 cases. The boundary design assumes captures every ten minutes and up to five minutes of copy delay. A missed run invalidates the 15-minute bound. The sequential recovery estimate allows ten minutes for detection and fencing, ten for bootstrap, 25 for restore and 15 for validation. These sum to 60 minutes and leave no retry margin. These estimates describe a proposed design. The incident record uses measured intervals from a synthetic timeline.

## 8. Lab C — Isolated multi-region drill (manual)

1. Authorize a disposable staging topology. Confirm targets, budget, service objectives, alert delivery, stop mechanism and recovery capacity.
2. Seed synthetic transactions and events. Retain independent acknowledgement and consumer records. Validate the backup, protected copy, decryption keys and recently tested restore procedure.
3. Record the baseline, simulate the approved outage and start an independent clock. Abort on missing monitoring, uncontrolled scope, integrity failure or ambiguous authority.
4. Recover bootstrap identity, backend and network. Inspect state lineage and the exact plan before any application. Restore Kubernetes dependencies with traffic closed and conflicting controllers scoped.
5. Verify fencing and quorum before granting any new write authority. Use the platform's supported promotion or isolated restore procedure. For PostgreSQL PITR, prove base backup compatibility and uninterrupted required WAL. Verify the target timeline.
6. Compare acknowledged payments, outbox rows, Kafka records, consumer positions and downstream effects. Resolve discrepancies under DBRE and business-owner direction. Validate sole-writer enforcement before opening the staging route.
7. Run an idempotent transaction, check authentication, latency and errors, then calculate both recovery intervals. If rollback is required after West accepted writes, preserve and reconcile those writes before changing ownership.
8. Rebuild East as a synchronized return target. Obtain separate failback approval, fence West, return traffic under the tested procedure and verify redundancy. Archive the signed decision and assign follow-up actions.

For additional stores, validate consistent shard metadata and recovery coverage for MongoDB, persistence and acceptable write loss for Redis, and compatible repository snapshots, shard health and representative queries for Elasticsearch.

## 9. Failure injection and troubleshooting matrix

| Failure | Key signal | Safe action |
|---|---|---|
| Regional outage | failed regional probes | declare DR, verify recovery dependencies |
| Split-brain risk | two writable primaries | stop promotion, fence |
| Quorum loss | election/member state | restore majority |
| Stale replica | stale replay position | compare acknowledged records and verify a usable point |
| WAL/PITR gap | missing archive segment | reject target point |
| MongoDB inconsistent shard restore | integrity mismatch | restore consistent set |
| Redis stale AOF/RDB | persistence age | classify lost writes |
| Kafka ISR shrink | partition and broker health | verify in-sync replicas and safe write policy |
| Elasticsearch snapshot error | restore failure | choose compatible snapshot |
| IaC backend unavailable | state API errors | isolated state recovery |
| Terraform state conflict | unexpected plan drift | halt apply and review |
| GitOps overwrites DR change | reconciliation events | scope/pause controller |
| KMS key inaccessible | decrypt denial | audited break-glass |
| Registry unavailable | image pull errors | verified image mirror |
| Kubernetes PV mismatch | PVC Pending | restore supported class |
| DNS cutover delayed | resolver cache | verify traffic routing |
| Immutable backup missing | retention policy absent | NO-GO |
| Restore succeeds but writes fail | business transaction error | recover application dependencies |
| RTO exceeded | incident timeline | record breach, remediate |
| Rollback cannot complete | divergence or missing plan | preserve writer and escalate |

## 10. Production runbooks

**RB-01 DR declaration** — establish incident command, communications, service tiers, freeze and change authority.

**RB-02 Backup recovery** — validate isolated immutable copies, recovery point, key access and restore integrity.

**RB-03 IaC state bootstrap** — recover state into separate backend, pin artifacts and review plan.

**RB-04 Kubernetes recovery** — restore cluster services, CRDs/operators, secrets, PVs, workloads and ingress.

**RB-05 DBRE PITR** — choose consistent point, validate replay/log chain and transaction correctness.

**RB-06 Writer fencing** — verify authoritative lease/quorum, disable old writer and record evidence.

**RB-07 Regional traffic cutover** — switch approved routes, validate authentication, SLO and transactions.

**RB-08 Emergency rollback** — stop unsafe writes, preserve logs, restore known-good single writer.

**RB-09 Failback** — reconcile divergence, obtain separate approval and validate recovery after return.

**RB-10 Enterprise acceptance** — calculate RPO/RTO, score controls, archive audit trail and sign decision.

## 11. 100-point acceptance and hard gates

| Domain | Points |
|---|---:|
| Observed RPO within approved objective | 10 |
| Observed RTO within approved objective | 10 |
| Immutable isolated recovery copy | 10 |
| Independent encryption key access | 5 |
| Terraform/OpenTofu state restore | 10 |
| Kubernetes application restore | 10 |
| Database data integrity | 15 |
| Old-primary fencing | 10 |
| Quorum verification | 5 |
| Verified business transaction | 5 |
| Rollback proof | 5 |
| Complete audit evidence | 3 |
| SRE and DBRE sign-off | 2 |
| **Total** | **100** |

The original minimum score is 90. **Every scored control is mandatory for this Kubernetes payments exercise**, so only 100 points can reach REVIEW_READY. The score shows where evidence is missing. A failed Kubernetes restore earns at most 90 points, a failed rollback at most 95 and one missing reviewer at most 99. All three outcomes are NO_GO. The integrated review also withholds evidence credit for any missing supporting control or incorrect writer sequence.

The scorecard uses whole minutes. The integrated review retains exact seconds and rounds each observed duration up when passing it to the whole-minute comparison. A one-second overrun fails. Never round a breach down.

## 12. Security, cleanup and final acceptance

Review the [live evidence checklist](../labs/chapter-105/acceptance.md). Preserve sanitized references and protected originals according to the approved retention policy. Remove only authorized disposable staging resources. Verify that no fault, temporary access, route or conflicting controller remains. Do not delete production backups, overwrite live state or force a database election in this exercise.

The local tests cannot grant production acceptance. Live multi-region recovery, failback, security review and independent operational sign-off require separate evidence.

> **Operational check.** A Terraform state lock serializes supported state writes. It cannot fence an application database writer. [Terraform state locking](https://developer.hashicorp.com/terraform/language/state/locking).

## 13. Official references

- [AWS disaster recovery testing](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_planning_for_recovery_dr_tested.html)
- [Azure disaster recovery design](https://learn.microsoft.com/en-us/azure/well-architected/reliability/disaster-recovery)
- [Google Cloud disaster recovery planning](https://docs.cloud.google.com/architecture/dr-scenarios-planning-guide)
- [Terraform state locking](https://developer.hashicorp.com/terraform/language/state/locking)
- [OpenTofu state locking](https://opentofu.org/docs/language/state/locking/)
- [Kubernetes volume snapshots](https://kubernetes.io/docs/concepts/storage/volume-snapshots/)
- [PostgreSQL continuous archiving and PITR](https://www.postgresql.org/docs/current/continuous-archiving.html)
- [PostgreSQL failover](https://www.postgresql.org/docs/current/warm-standby-failover.html)
- [Apache Kafka delivery semantics](https://kafka.apache.org/41/design/design/)
- [AWS transactional outbox pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html)
- [Python SQLite backup and transactions](https://docs.python.org/3/library/sqlite3.html)
- [AWS Backup feature availability](https://docs.aws.amazon.com/aws-backup/latest/devguide/backup-feature-availability.html)
- [MongoDB backups](https://www.mongodb.com/docs/manual/core/backups/)
- [Redis persistence](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/)
- [Elasticsearch snapshot and restore](https://www.elastic.co/docs/deploy-manage/tools/snapshot-and-restore)

[← 104](104-iac-disaster-recovery-automation-chaos-engineering-recovery-drills-continuous-resilience-validation.md) · [Part 21](../README.md#part-21) · [Contents](../README.md) · [Lab 105](../labs/chapter-105/) · [106 →](106-enterprise-iac-platform-architecture-multi-team-operating-models-golden-paths.md)
