# Chapter 102 — IaC Backup Automation, Cross-Region Replication, Immutable Recovery Points and Recovery Validation

[← 101](101-iac-disaster-recovery-foundations-rpo-rto-backup-architecture-recovery-design.md) · [Part 21](../README.md#part-21) · [Contents](../README.md) · [Lab 102](../labs/chapter-102/) · [103 →](103-iac-cross-region-disaster-recovery-orchestration-failover-fencing-split-brain-prevention.md)

**Part 21 — Disaster Recovery · Chapter 102/120 · Enterprise SRE/DBRE**

At noon the primary payments site becomes unavailable. The dashboard shows a successful copy at 11:50 UTC. Can the recovery team promise that only ten minutes of payments are at risk?

**No.** The copy contains payments through 11:45. The recovery gap is 15 minutes. The team must still demonstrate that it can decrypt the copy, recover the correct records and process a new transaction.

## 1. Learning outcomes and prerequisites

Use the recovery contract from Chapter 101 to design a schedule, reconcile backup jobs, check retention in the destination and rehearse a restore. You will compare source and destination evidence and decide whether a recovery point is ready for review.

The [lab](../labs/chapter-102/README.md) makes a local SQLite backup and restores a second copy into a temporary database. All cloud locations, protection settings, approvals and incident times are simulated. The optional IaC plans use no providers or cloud resources.

## 2. Architecture and control planes

| Responsibility | Required evidence | Failure to catch |
|---|---|---|
| Workload owner | Service, data classification, required recovery objectives and retention | A critical database missing from discovery |
| Backup scheduler | One stable job key per policy revision, resource and due UTC slot | A skipped run or duplicate retry |
| Copy worker | Source point, destination ID, copy state, completion time and integrity reference | A partial copy marked successful at the source |
| Recovery administrator | Destination identity, key access, effective retention and independent audit records | A protected file with an inaccessible key |
| DBRE and SRE | Restore record, consistent marker, missing transactions and application test | A readable database with incorrect values |

Keep the recovery role independent of the primary site's credentials. Preserve protected history because replication can propagate corruption and deletion. Monitor the destination from outside the source failure domain. Track the age of the latest eligible point and the age of the last successful restore drill separately.

### Schedule and retry behavior

Compare the due slots with the provider inventory. For a missing acknowledgement, look up the original job before resubmitting. Poll a running copy. Quarantine partial output. For a confirmed failure, use bounded retries with backoff and an escalation deadline. Keep the original job key and separately record each attempt. Verify the destination even after a completion event. On a missing or duplicate event, rebuild status from the inventory.

If the latest copy is unusable, identify the newest independently verified older point. Recompute its gap, record missing writes and escalate any breach. The exercise deliberately denies automatic approval for an incomplete schedule. An incident commander can separately assess emergency recovery options.

## 3. Backup policy and recovery contracts

| Training parameter | Value |
|---|---|
| Workload and destination | payments, app-102 in us-east-1 to vault-102 in us-west-2 |
| Recovery point objective (RPO) | At most 30 minutes of potential data loss |
| Recovery time objective (RTO) | At most 60 minutes until validated service restoration |
| Capture interval and maximum copy delay | 15 minutes and 10 minutes |
| Minimum protected period | 30 days from destination completion |
| Review gate | At least 90 points and every mandatory check |

These are training inputs. Confirm supported schedules, copy behavior, retention requirements and service quotas for the actual platform.

**Schedule calculation.** With regular captures and bounded delay, the upper bound on destination point age is (consecutive missed slots + 1) × capture interval + delay. Count all time from the consistent data point to usable destination availability, including queueing and transfer. With no missed slots, 15 + 10 = 25 minutes. Missing one slot gives 30 + 10 = 40 minutes. If delay is unbounded, the schedule alone cannot guarantee an RPO.

**Worked incident.** On October 19, 2026, the 11:30 and 11:45 captures finish copying at 11:35 and 11:50 UTC. The newest point is 15 minutes old at 12:00. The five-minute copy delay is already reflected in the available points. Do not add it again. End-to-end validation at 12:35 gives a 35-minute recovery duration. The sample destination lock must cover at least 11:50 UTC on November 18. The fixture extends it to noon on November 19.

### Cloud implementation patterns

- **AWS.** Check copy, encryption and restore-testing support for each resource. AWS Backup converts a continuous backup copied across Regions or accounts into a periodic snapshot. The copy does not retain the source point-in-time restore capability. Check the destination recovery options explicitly. Review Vault Lock mode and the compliance grace period before applying a lock. Capture validation results during the restore-testing window.
- **Azure.** For Recovery Services vaults, Cross Region Restore requires geo-redundant storage and uses a secondary paired region. Verify the workload is supported and distinguish enabled immutability from locked immutability. Check that the recovery identity can use the required keys and target network.
- **Google Cloud.** Review Backup and DR vault location, enforced minimum retention, access restrictions and workload support. An isolated vault in a region alone does not demonstrate recovery from that region's loss. Validate the destination and restore location directly.
- **Terraform and OpenTofu.** Protect state, plans and independently accessible recovery keys. Keep backend bootstrap configuration, pinned providers and versioned modules available. Test a recovered state copy against isolated credentials and check its lineage, serial and resource addresses. Never overwrite live state during this lab.
- **Kubernetes.** Inventory the snapshot controller, CSI driver, snapshot class, content object, deletion policy and backing storage. Check destination compatibility before restoring a PVC. Coordinate writes or use database-aware backup procedures when consistency requires them. Restore CRDs and controllers before dependent resources.

### DBRE-specific restore evidence

| Workload | What to validate |
|---|---|
| PostgreSQL | Base backup, required continuous WAL, timeline and version compatibility. Restore to a chosen point and verify business records. |
| MongoDB | Use a deployment-appropriate consistent backup. Check shard and config server metadata, oplog coverage when applicable, indexes and document relationships. |
| Redis | Inspect the selected RDB or AOF recovery path, durability policy, key values and tolerated write loss. |
| Kafka | Confirm recoverable records, topic settings, ACLs and consumer positions. Compare checkpoints and check downstream duplicates. |
| Elasticsearch | Restore a compatible repository snapshot and required feature states. Check shard recovery, aliases, searches and application consistency across indices. |

## 4. Lab A — Reconcile the schedule and restore a copy

Use Bash and Python 3.10+ with SQLite support. Start at the repository root and keep all commands in the same shell.

~~~bash
cd infrastructure-as-code/labs/chapter-102
python3 schedule.py
python3 drill.py fixtures/safe.json
~~~

The [schedule model](../labs/chapter-102/schedule.py) reports 25 and 40 minutes. The [restore drill](../labs/chapter-102/drill.py) checks both inventory rows and exercises the latest copy only. It creates two committed payments, backs up the database, then commits a third payment. It copies the backup to another local file, compares its bytes with the source digest and opens the copy read-only. It restores a separate database, checks integrity and payment values, writes a test payment and reopens the database to verify persistence.

Expect REVIEW_READY, destination vault-102/rp-1145, a 300-second copy delay, a 15-minute point age, 35 simulated recovery minutes and missing payment ID 3. Record that missing transaction for reconciliation even though the time objectives pass. The digest checks against the original bytes. Production requires an independently protected manifest and authenticated evidence.

## 5. Lab B — Verify rejection and retry behavior

~~~bash
bash run-preflight.sh
~~~

The preflight expects a valid review and a denial. The unsafe fixture scores 100 but has a partial copy. CLI status 0 means ready for review, 1 means policy denial and 2 means invalid invocation or unreadable input. A parser failure cannot satisfy the negative test.

~~~bash
python3 - <<'LAB'
from drill import read, review
from schedule import reconcile_slots
d = read("fixtures/safe.json")
assert review(d, damaged=True)["failed"] == ["checksum"]
assert review(d, bad_value=True)["failed"] == ["payment mismatch"]
d["jobs"][1]["locked_until"] = "2026-11-18T11:49:59Z"
assert review(d)["failed"] == ["retention"]
print(reconcile_slots(["a","b","c"], {"a":"COMPLETE","b":"COPYING"}))
LAB
~~~

The first failure catches changed bytes. The second starts with an incorrect amount before backup, so the digest still matches. Only the business check detects it. The third copy falls one second short of the lock requirement. The scheduler recommends verification, polling and a provider lookup respectively. It never submits a cloud job.

With both CLIs installed, run the optional [policy checks](../labs/chapter-102/native/main.tf).

~~~bash
bash run-plan.sh terraform
bash run-plan.sh tofu
~~~

Each engine tests three accepted designs and nine rejected designs. An interval of 20 minutes with ten minutes of copy delay just meets the recovery objective. An interval of 21 fails. These plans validate proposed inputs. The following exercises require separate live evidence.

## 6. Lab C — Backup policy as code (manual)

1. Inventory workloads and define recovery tiers, owners, retention and legal holds.
2. Author Terraform/OpenTofu resources for a **staging** backup vault/bucket, separate recovery account/project/subscription, backup schedule and cross-region copy where supported.
3. Run `terraform fmt -check`, `terraform validate` and a reviewed `terraform plan`; confirm no production deletion or privilege escalation.
4. Validate encryption-at-rest, KMS key policy, least-privilege copy identity, audit logs and immutability configuration.
5. Trigger a staging backup and record API job ID, status, size, UTC recovery point, checksums where supported and copy completion.
6. Simulate loss of production credentials and verify the recovery identity can still enumerate and restore protected copies.
7. Prove source-account deletion permissions cannot remove immutable recovery copies during the required retention window **without actually attempting destructive deletion in production**.
8. Record evidence, plan diff, approvals and cleanup ownership.

## 7. Lab D — Restore validation and DBRE acceptance (manual)

1. Select a nonproduction recovery point with known application-consistent data.
2. Restore into an isolated staging VPC/VNet/project/cluster with restricted egress.
3. Recover IaC backend configuration, providers, modules, secrets and keys through the documented bootstrap path.
4. Restore CRDs/operators before Kubernetes custom resources; remap PV storage classes and validate workloads.
5. For PostgreSQL, verify WAL/PITR continuity, consistency queries, write transactions and replication. For MongoDB, validate oplog/shard consistency. For Redis/Kafka/Elasticsearch, validate workload-specific durability and data correctness.
6. Record last recoverable write, incident start, completed end-to-end transaction and observed RPO/RTO.
7. Inject a controlled failed restore (missing key, incomplete log archive or invalid snapshot) and demonstrate **NO-GO** escalation.
8. Tear down only disposable resources after owner approval and retain evidence and legally required backups.

## 8. Troubleshooting scenarios

| Scenario | Signal | Recovery |
|---|---|---|
| Backup schedule skipped | recovery point age | verify prior job before retrying |
| Backup job partial | object count mismatch | retry and verify |
| Copy lag | source/destination timestamps | pause DR acceptance |
| Destination region unsupported | provider API error | redesign supported copy |
| Backup key inaccessible | KMS denial | approved break-glass |
| Immutable retention absent | effective lock and expiry | stop acceptance |
| Lock configured incorrectly | retention mismatch | security review |
| Restore test stale | no recent proof | schedule drill |
| Snapshot corrupted | checksum/restore error | alternate known-good point |
| PITR log gap | WAL/oplog missing | bound the gap and repair archiving |
| Terraform state missing | backend object/version absent | isolated state recovery |
| Terraform provider missing | plugin lock mismatch | retrieve pinned artifact |
| Kubernetes PV zone mismatch | PVC Pending | restore compatible volume |
| Kubernetes CRD missing | unknown resource | restore CRDs/operators |
| Secrets cannot decrypt | key dependency | restore recovery key access |
| PostgreSQL WAL divergence | recovery timeline | fence and re-restore |
| MongoDB shard inconsistency | validation failure | consistent restore set |
| Redis RDB/AOF stale | data-loss estimate | assess RPO breach |
| Kafka metadata unavailable | topic/ACL mismatch | restore metadata |
| Elasticsearch snapshot incompatible | version error | supported target version |

## 9. Production runbooks

**RB-01 Backup freshness** — validate scheduler, provider job, source and destination recovery point, alert on stale RPO.

**RB-02 Cross-region copy** — confirm account isolation, encryption, destination integrity and copy latency.

**RB-03 Immutable retention** — verify object/vault lock policy, legal holds and separation of duties.

**RB-04 Key recovery** — validate independent KMS access and audited break-glass without exposing key material.

**RB-05 IaC state recovery** — restore versioned state into isolated backend, compare drift and obtain approval.

**RB-06 Kubernetes recovery** — restore CRDs, operators, RBAC, secrets, PVCs and applications in dependency order.

**RB-07 Database PITR** — choose consistent recovery point, verify log chain and application transactions.

**RB-08 Failed restore** — declare NO-GO, isolate failed environment, select alternate recovery point and preserve evidence.

**RB-09 RPO/RTO evidence** — capture UTC timestamps and independently validate business transactions.

**RB-10 Backup compromise** — quarantine credentials, confirm isolated copies and initiate incident response.

## 10. Enterprise acceptance assessment (100 points)

| Control | Points |
|---|---:|
| Workload inventory, RPO/RTO and ownership | 10 |
| Policy-as-code and schedule coverage | 10 |
| Cross-account/region isolation | 15 |
| Immutable retention and key independence | 15 |
| IaC state and Kubernetes recoverability | 15 |
| DBRE application-consistent restore/PITR | 15 |
| Timed restore drill and observed RPO/RTO | 10 |
| Audit, incident runbooks and approvals | 10 |
| **Total** | **100** |

The [acceptance checklist](../labs/chapter-102/acceptance.md) requires 90 or more points and evidence of every mandatory control including valid recoverable point, isolation, immutability, key access, successful restore, observed RPO/RTO, owner and SRE/DBRE sign-off. Missing any mandatory gate is **NO-GO** regardless of score.

## 11. Evidence, security and cleanup

Retain sanitized backup job IDs, policy diffs, UTC timestamps, destination-copy proof, recovery hashes, restore transaction results, RPO/RTO calculations, approval records and cleanup manifest. Never delete production backups or alter production KMS policies as part of a lab.

> **Operational check.** AWS Backup Vault Lock compliance mode becomes immutable after the grace period. Test retention and recovery before that deadline. [AWS Backup Vault Lock](https://docs.aws.amazon.com/aws-backup/latest/devguide/vault-lock.html).

## 12. Official references

- [AWS Backup Vault Lock](https://docs.aws.amazon.com/aws-backup/latest/devguide/vault-lock.html)
- [Azure immutable vaults](https://learn.microsoft.com/en-us/azure/backup/backup-azure-immutable-vault-concept)
- [Google Cloud backup vaults](https://docs.cloud.google.com/backup-disaster-recovery/docs/concepts/backup-vault)
- [Terraform sensitive data and state](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [OpenTofu state and plan encryption](https://opentofu.org/docs/language/state/encryption/)
- [AWS Backup feature availability](https://docs.aws.amazon.com/aws-backup/latest/devguide/backup-feature-availability.html)
- [AWS Backup restore testing](https://docs.aws.amazon.com/aws-backup/latest/devguide/restore-testing.html)
- [Azure Cross Region Restore](https://learn.microsoft.com/en-us/azure/backup/backup-create-recovery-services-vault)
- [Kubernetes volume snapshots](https://kubernetes.io/docs/concepts/storage/volume-snapshots/)
- [PostgreSQL continuous archiving and PITR](https://www.postgresql.org/docs/current/continuous-archiving.html)
- [MongoDB backups](https://www.mongodb.com/docs/manual/core/backups/)
- [Redis persistence](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/)
- [Kafka cross-cluster mirroring](https://kafka.apache.org/41/operations/geo-replication-cross-cluster-data-mirroring/)
- [Elasticsearch snapshot and restore](https://www.elastic.co/docs/deploy-manage/tools/snapshot-and-restore)
- [Python SQLite backup API](https://docs.python.org/3/library/sqlite3.html#sqlite3.Connection.backup)

[← 101](101-iac-disaster-recovery-foundations-rpo-rto-backup-architecture-recovery-design.md) · [Part 21](../README.md#part-21) · [Contents](../README.md) · [Lab 102](../labs/chapter-102/) · [103 →](103-iac-cross-region-disaster-recovery-orchestration-failover-fencing-split-brain-prevention.md)
