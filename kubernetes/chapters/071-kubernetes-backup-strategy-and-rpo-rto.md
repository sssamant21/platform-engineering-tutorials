# Chapter 071 — Kubernetes Backup Strategy and RPO/RTO

**Track:** Kubernetes Administration · **Part 15 — Backup, Disaster Recovery and Business Continuity**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, security and cloud platform engineers  
**Prerequisites:** Chapters 019, 036–040, 066–070; kubectl; Windows PowerShell; approved read-only access; a dedicated staging recovery environment

## 1. Production scenario

An EKS or AKS cluster runs customer-facing APIs, PostgreSQL, MongoDB, Redis and Kafka integrations. A failed infrastructure change renders one cluster unavailable. GitOps can recreate many Deployments, but several workloads depend on PVCs, database transaction logs, Secrets, external identity configuration, DNS, certificates and cloud resources. The business requires a clear answer: **how much data can be lost, how quickly can service be restored, and has the recovery process actually been tested?**

**Goal:** design a layered Kubernetes backup and disaster recovery strategy with measurable recovery point objectives (RPO), recovery time objectives (RTO), immutable/offsite protection, workload-specific consistency, and repeatable restore validation.

### Learning objectives

1. Distinguish backups, snapshots, replication, high availability and disaster recovery.
2. Define RPO/RTO per application and dependency.
3. Inventory Kubernetes configuration, persistent state and external infrastructure.
4. Compare GitOps/IaC, Velero, CSI snapshots and datastore-native backups.
5. Understand EKS/AKS control-plane backup responsibility boundaries.
6. Design backup retention, encryption, access controls and restore isolation.
7. Validate application-consistent recovery and point-in-time restore.
8. Produce a recovery dependency map, runbook and acceptance report.

## 2. RPO and RTO fundamentals

**Recovery Point Objective (RPO)** is the maximum acceptable data loss measured in time. **Recovery Time Objective (RTO)** is the maximum acceptable time to restore service after a disruption.

Keep the approved targets separate from drill results. Agree on clock boundaries and the minimum usable service before testing. For this chapter the clock starts when service is disrupted. It includes detection, declaration, approvals, restoration, validation and traffic recovery.

| UTC event | Time | What it establishes |
|---|---|---|
| Latest consistent state verified in the restored service | 10:55 | End of verified data coverage |
| Service interruption | 11:00 | End of the exposure window and start of downtime |
| Incident declared | 11:10 | Ten minutes have already elapsed |
| Required operations and customer traffic validated | 11:45 | End of service downtime |

The recovery point gap is 11:00 − 10:55 = **5 minutes**. The elapsed recovery time is 11:45 − 11:00 = **45 minutes**. Both meet the first tier below. Measuring from declaration would hide ten minutes. Five minutes of exposure does not tell you how many acknowledged writes were lost. Compare transaction identifiers against an independently retained record.

For delayed discovery of corruption, also record the first known bad change, detection time and last clean state. A recent replica may already contain the corruption. Account for legitimate later writes that must be reconciled before reopening service.

### Service tier examples

| Tier | Illustrative target RPO | Illustrative target RTO | Strategy |
|---|---|---|---|
| Critical transactional | 5 min | 60 min | Continuous logs/PITR, tested failover |
| Important operational | 1 hour | 4 hours | Frequent backup plus replication |
| Internal tooling | 24 hours | 24 hours | Daily backup and IaC restore |

These are example objectives, not universal recommendations. Business owners must approve actual objectives, regulatory requirements and cost tradeoffs.

## 3. What must be recoverable?

| Protection layer | What to retain | Evidence after recovery |
|---|---|---|
| Cloud foundation | Infrastructure definitions, DNS, networks, identity, keys and quotas | Recovery identity can provision and decrypt without the primary cluster |
| Kubernetes platform | Supported versions, node pools, CNI, CSI, ingress, CRDs and admission dependencies | A test workload schedules and mounts storage |
| Application configuration | Git revisions, chart versions, image digests, runtime objects and RBAC | Desired build starts with least-privilege access |
| Secrets and certificates | Protected source, versions, trust roots and rotation procedure | Authentication and TLS work with recovery credentials |
| Persistent data | Volume copies, database-native backups, log chains and external objects | Known records and business invariants reconcile |
| Messaging and integrations | Schemas, offsets, durable events and replay rules | No missing or duplicated business effects |
| Observability | Independent incident timeline, alerts and recovery evidence | Recovery team can measure the service even during a primary outage |

High availability keeps service running through selected failures. Replication maintains additional copies and can propagate mistakes. A snapshot captures state at a storage boundary. A backup preserves a recoverable version under a retention policy. Disaster recovery combines these controls with people, infrastructure and tested procedures to resume service.

## 4. Lab 1 — Build the recovery inventory

Use an approved read-only context. Confirm the endpoint and namespace before collecting data. Keep inventory in a protected location. Never export credentials or Secret values into the worksheet.

```powershell
kubectl config get-contexts
$lab = Read-Host 'Approved read-only cluster context'
$ns = Read-Host 'Application namespace'
if ([string]::IsNullOrWhiteSpace($lab) -or [string]::IsNullOrWhiteSpace($ns)) { throw 'Context and namespace required' }
kubectl --context $lab cluster-info
if ($LASTEXITCODE -ne 0) { throw 'Check cluster access' }
[DateTime]::UtcNow.ToString('o')
kubectl --context $lab -n $ns get 'deployments,statefulsets,daemonsets,cronjobs'
kubectl --context $lab -n $ns get 'pvc,services,ingress,serviceaccounts'
kubectl --context $lab api-resources | Select-String -Pattern 'snapshot.storage.k8s.io|velero.io'
```

Where authorized, check cluster-scoped dependencies separately.

```powershell
kubectl --context $lab get pv
kubectl --context $lab get storageclasses
kubectl --context $lab get crds
```

Map each claim to its volume, driver, backup mechanism and recovery location. Add operator custom resources and external services from the application owner’s inventory. A discovery failure or RBAC denial leaves coverage unknown. A missing snapshot API rules out that Kubernetes path but says little about external backups.

### Recovery inventory worksheet

```text
Application / namespace:
Business owner:
Technical owner:
Criticality tier:
Desired RPO / RTO:
Kubernetes objects / Helm release:
Container image registry:
Secrets source and KMS dependencies:
PVCs and storage classes:
Database / queue dependencies:
External DNS and certificates:
Cloud IAM/network dependencies:
Backup mechanism:
Backup location / retention:
Last verified restore:
Recovery runbook:
```

**Expected:** every critical service has named dependencies and a recovery owner.

## 5. Lab 2 — Map backup and restore dependencies

Recovery order matters. Restoring application Pods before storage, identities or DNS may result in CrashLoopBackOff, missing credentials or data corruption.

### Illustrative dependency sequence

1. Establish independent recovery access to identities, keys, source artifacts, backups and audit logs. Verify that the selected copy predates any corruption.
2. Prepare an isolated network and recovery cluster. Block production writes, live queue consumption, email, payment calls and public DNS changes. Check isolation outside the cluster too.
3. Install networking and storage drivers. Prepare namespaces, RBAC, policies, secrets and trust roots. Install compatible CRDs before custom resources. Verify controller and webhook dependencies before admission requests need them.
4. Pause automatic reconciliation, schedules and writers that could initialize empty storage or overwrite recovered state. Follow the operator's restore procedure if its controller must run.
5. Restore data into new destinations. Validate the database, volumes and message replay boundaries together. Rehearse GitOps reconciliation against the recovery configuration.
6. Start applications behind a private endpoint. Exercise synthetic reads and writes and check downstream effects. For drills, use test routing only.
7. For real cutover, fence the old writer and verify it cannot resume. Authorize one writer, shift traffic gradually, observe the agreed service indicators and then resume scheduled work.

Draw a dependency map for your service. Identify which tasks can overlap and which must wait. Section 10 shows how those choices affect elapsed time.

## 6. Lab 3 — Evaluate Kubernetes resource backups

### GitOps and IaC

Git repositories and IaC can recreate many desired-state resources, but may omit runtime-generated resources, PVC contents, dynamic certificates and external provider state.

### Velero

Velero can back up Kubernetes resources and, depending on configured plugins and data movers, persistent volume data. Its capabilities depend on installation, cloud provider and version.

Run these read-only queries only if the APIs were discovered. Confirm the installation namespace with the operator. Select a backup covering the application from section 4.

```powershell
$veleroNs = Read-Host 'Velero installation namespace'
if (!$veleroNs) { throw 'Velero namespace required' }
kubectl --context $lab -n $veleroNs get backupstoragelocations.velero.io
kubectl --context $lab -n $veleroNs get schedules.velero.io
kubectl --context $lab -n $veleroNs get backups.velero.io
$backup = Read-Host 'Backup name from the inventory'
if (!$backup) { throw 'Backup name required' }
$raw = kubectl --context $lab -n $veleroNs get backups.velero.io $backup -o json
if ($LASTEXITCODE -ne 0) { throw 'Cannot read Backup' }
$job = $raw | ConvertFrom-Json -ErrorAction Stop
$backupUid = $job.metadata.uid
if (!$backupUid -or $job.metadata.deletionTimestamp) { throw 'Verify Backup identity and retention' }
$job.status | Select-Object phase,startTimestamp,completionTimestamp,errors,warnings,expiration
if ($job.status.phase -ne 'Completed' -or !$job.status.completionTimestamp -or
    $job.status.errors -gt 0 -or $job.status.warnings -gt 0 -or !$job.status.expiration -or
    [DateTimeOffset]$job.status.expiration -le [DateTimeOffset]::UtcNow) {
    throw 'Review completion, warnings and remaining retention before selecting a recovery candidate'
}
$backupUid
```

Compare schedule scope, included namespaces, exclusions, selectors and cluster-scoped resources with the inventory. Inspect warnings and partial failures. A healthy backup location proves neither complete volume coverage nor access from a different region.

Record the UID and status from this single read. This exercise requires a clean, unexpired candidate. Recheck retention against the planned end of the drill. For CSI snapshot data movement, check the related uploads on the original backup cluster. Velero 1.18 labels these with the Backup UID. Long names can be transformed for labels, and synchronized backup objects on another cluster can have different UIDs.

```powershell
kubectl --context $lab -n $veleroNs get datauploads.velero.io -l "velero.io/backup-uid=$backupUid"
if ($LASTEXITCODE -ne 0) { throw 'Upload inventory unavailable' }
```

Match each expected volume to its backup method and evidence. For data movement, verify completed transfers and repository access. For provider snapshots, verify the provider snapshot identifiers and failure domain. For file-system backup, check the corresponding PodVolumeBackup records. Missing upload rows alone cannot establish success or failure across all methods. Record a restore result for every required path.

## 7. Lab 4 — CSI snapshots and persistent volume protection

CSI VolumeSnapshot resources provide storage snapshots when supported by the CSI driver, snapshot controller and VolumeSnapshotClass.

A namespaced `VolumeSnapshot` references a claim for dynamic creation. Its cluster-scoped `VolumeSnapshotContent` represents the backing snapshot. The class supplies the driver and creation policy. Check these resources only when available and authorized.

```powershell
kubectl --context $lab get volumesnapshotclasses.snapshot.storage.k8s.io
kubectl --context $lab -n $ns get volumesnapshots.snapshot.storage.k8s.io -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,CLAIM:.spec.source.persistentVolumeClaimName,READY:.status.readyToUse,CONTENT:.status.boundVolumeSnapshotContentName,SIZE:.status.restoreSize'
kubectl --context $lab get volumesnapshotcontents.snapshot.storage.k8s.io -o 'custom-columns=NAME:.metadata.name,DRIVER:.spec.driver,POLICY:.spec.deletionPolicy,NS:.spec.volumeSnapshotRef.namespace,SNAPSHOT:.spec.volumeSnapshotRef.name,UID:.spec.volumeSnapshotRef.uid'
```

For a bound candidate, match the content name in snapshot status to the content object. Check that its snapshot reference points back to the same namespace, name and UID. Reject missing or conflicting bindings even if the name looks familiar. Verify readiness, driver, restore size and deletion policy before selecting a recovery point. With `Delete`, deleting the snapshot can remove both content and backing storage snapshot. With `Retain`, the content and backing snapshot remain for separate management. Neither policy guarantees immutability.

### Important limitations

- A CSI snapshot is often crash-consistent, not application-consistent.
- Snapshots may reside in the same region/account/failure domain.
- Snapshot deletion policy, encryption and retention require review.
- Snapshot creation success does not prove PVC restoration or application integrity.
- Some storage backends need specific drivers and credentials.
- Snapshots do not automatically protect data outside the volume.

### Design-only VolumeSnapshot example

```yaml
apiVersion: snapshot.storage.k8s.io/v1
kind: VolumeSnapshot
metadata:
  name: app-data-snapshot
  namespace: staging-recovery
spec:
  volumeSnapshotClassName: example-csi-snapshots
  source:
    persistentVolumeClaimName: app-data
```

### Design-only restore into a new claim

Read both manifests as a pair. The example names are fictional. Do not apply them in this read-only exercise.

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: app-data-recovered
  namespace: staging-recovery
spec:
  storageClassName: example-csi-storage
  accessModes: ["ReadWriteOnce"]
  volumeMode: Filesystem
  resources:
    requests:
      storage: 20Gi
  dataSource:
    name: app-data-snapshot
    kind: VolumeSnapshot
    apiGroup: snapshot.storage.k8s.io
```

Assume an original 20 GiB filesystem claim and a ready snapshot already available in the isolated namespace. Verify the actual restore size, compatible driver, volume mode, access mode, topology, key permissions and storage class. Request at least the required restore size. A snapshot name alone cannot move data between clusters. For a separate recovery cluster, first use the supported copy or import process.

In an authorized drill, bind and mount the new claim with an isolated consumer. A class using `WaitForFirstConsumer` may defer binding until that consumer is scheduled. Compare a known file checksum and then run application checks. Snapshot readiness alone says nothing about transaction consistency across multiple volumes.

## 8. Lab 5 — Application-consistent database backups

### PostgreSQL

- Base backups plus WAL archiving enable point-in-time recovery when correctly configured.
- Confirm WAL retention, archive health, timeline handling and restore targets.
- Verify consistency by starting the restored instance and querying known records.
- Coordinate backup ownership if PostgreSQL is managed outside Kubernetes.

### MongoDB

- Use supported backup tooling and replica set/sharded cluster procedures.
- Confirm oplog coverage, snapshot consistency and replica set topology.
- Validate restore of collections, indexes and application reads.

### Elasticsearch / OpenSearch

- Use the product's supported repository snapshot and restore APIs. Check version compatibility, index selection, cluster state and security dependencies.
- An Elasticsearch snapshot captures individual shards at times between its start and end. Reconcile cross-index business state or rebuild derived indexes from the authoritative source.
- Do not treat raw filesystem copies of live data directories as reliable backups.
- Validate snapshot repository access, index restore and shard recovery.

### Redis

- Determine whether RDB, AOF, managed backups or a combination meets RPO.
- Validate persistence settings, replication and restore compatibility.
- A disposable cache can be rebuilt from an authoritative store. Test cold-cache load before routing traffic. Where Redis holds authoritative data, protect independent copies and measure the persistence loss window.

### Kafka

- Broker replication is not an independent backup.
- Protect topic configurations, ACLs, schemas, offsets and required retained messages using an approved recovery design.
- Validate consumer replay, duplicate handling and offset restoration.

### Cross-system consistency exercise

Suppose the restored orders database contains order 420, but the recovered consumer checkpoint would skip its shipping event. Compare the order ID with the durable event or outbox and the shipment ledger. In an isolated environment, replay only from a verified position using an idempotency key. Verify one shipment effect per order. If evidence is missing, keep fulfillment paused and escalate reconciliation. Restoring each system successfully does not establish a consistent business state.

## 9. Lab 6 — RPO and backup frequency modeling

A PostgreSQL base backup completed at 00:00 UTC. The service stops at 15:00 UTC. The archive reports a successful WAL upload at 14:58 UTC. **The recoverable timestamp is still unknown.** Upload time records transport. A completed segment can contain much older commits. A one-minute `archive_timeout` encourages segment switches during activity but cannot guarantee successful transfer or replay within a minute.

For point-in-time recovery (PITR), verify the base backup, the uninterrupted write-ahead log (WAL) sequence from the required starting location, the correct timeline and any required timeline history. A missing segment blocks replay past that gap from this base. Check for another independently complete recovery chain.

### Worked restore evidence

Use a controlled stream of synthetic transactions with independently recorded commit times and IDs. Assume synchronized UTC clocks, ordered commits and no concurrent writers in this fixture.

| ID | Acknowledged commit | Found after restore |
|---|---|---|
| 901 | 14:56 | Yes |
| 902 | 14:57 | Yes |
| 903 | 14:58 | Yes |
| 904 | 14:59 | No |

The latest verified marker precedes disruption by two minutes. This bounds exposure in the fixture and meets a five-minute target if earlier required transactions are intact. One acknowledged marker is missing. The exact replay endpoint between markers remains unresolved. If 902 is missing while 903 exists, stop and investigate integrity before claiming a pass. Sparse markers can leave an objective unproven.

Use this offline calculation after checking continuity. Enter full timestamps with offsets, including the correct date when crossing midnight. Compare unrounded durations with targets.

```powershell
$point = [DateTimeOffset]::Parse('2026-12-20T14:58:00Z')
$impact = [DateTimeOffset]::Parse('2026-12-20T15:00:00Z')
$restored = [DateTimeOffset]::Parse('2026-12-20T17:00:00Z')
if ($point -gt $impact -or $restored -lt $impact) { throw 'Check timeline order' }
$gap = ($impact - $point).TotalMinutes
$elapsed = ($restored - $impact).TotalMinutes
[pscustomobject]@{
    GapMinutes = $gap
    WithinRpo = ($gap -le 5)
    RecoveryMinutes = $elapsed
    WithinRto = ($elapsed -le 60)
}
```

Expected for this fixture: 2 minutes of exposure and 120 minutes to recover. The time objective fails even though the recovery point meets its target. Do not substitute a guessed timestamp for missing evidence.

### RPO verification

1. Identify last successful recoverable point, not last backup start time.
2. Confirm incremental/log continuity.
3. Verify backup object availability and checksums.
4. Check replication lag where replication is part of recovery.
5. Restore to a controlled timestamp and validate records.
6. Compare observed gap with approved RPO.

Record the target, verified gap, marker resolution, missing transaction IDs and supporting backup identifiers. If a copy is inaccessible, report its recoverability as unknown.

## 10. Lab 7 — RTO and recovery critical path

### Example recovery timeline

| Phase | Illustrative duration |
|---|---:|
| Incident declaration and authorization | 10 min |
| Cloud/cluster foundation | 25 min |
| Identity, CNI, CSI and operators | 15 min |
| Database/PVC restore | 40 min |
| Private application rollout and route preparation | 15 min |
| Integrity checks, approved traffic shift and service verification | 15 min |

The sequential plan takes 120 minutes. With impact at 15:00 UTC, service returns at 17:00 UTC, missing a 60-minute target by an hour.

Suppose a managed database restore can start immediately after authorization using an existing, isolated network and accessible keys. Its 40 minutes can overlap the 25 + 15 minutes of cluster preparation. The critical path becomes 10 + max(40, 40) + 15 + 15 = **80 minutes**. This still misses the objective by 20 minutes. A database on a PVC needing the new cluster and CSI driver cannot assume that overlap.

Check the duration estimate against physical throughput. Copying 600 GiB at a sustained 200 MiB/s takes 600 × 1024 / 200 = 3072 seconds, or 51 minutes 12 seconds, before replay and validation. A full copy in 40 minutes would need at least 256 MiB/s. Test a warm standby or pre-positioned copy and measure the entire path again.

### RTO test requirements

- Start timer at the agreed incident point.
- Capture restore step timestamps.
- Measure data volume and transfer throughput.
- Include validation and traffic restoration.
- Record human approvals and credential retrieval delays.
- Compare elapsed restoration time with the approved RTO.

**Expected:** recovery time is measured end-to-end, not merely until Pods become Running.

## 11. Lab 8 — EKS and AKS responsibility boundaries

### EKS

- AWS operates the managed control plane. Use supported recovery interfaces. AWS Backup for EKS can create a composite recovery point for cluster state and supported persistent volumes. Check the child recovery points and investigate any completed-with-issues result.
- Protect workload state, manifests, GitOps, EBS/EFS data, external databases and AWS configuration separately.
- Review EBS snapshot, S3 backup storage, IAM/KMS and cross-region protection.
- Verify VPC, subnet, security group, node role and CNI recovery prerequisites.

### AKS

- Azure operates the managed control plane. Check the AKS backup support matrix for storage driver, protocol, region and backup tier. For example, supported Azure Files SMB volumes use the Operational Tier. The Vault Tier supports Azure Disk volumes. Verify an independent recovery path for each required share.
- Protect workload resources, managed disks/files, identities, Key Vault and Azure networking.
- Review Azure Backup/CSI capabilities appropriate to the deployment.
- Verify managed identities, Azure CNI, node pools and storage recovery prerequisites.

For self-managed Kubernetes, recovering etcd restores stored API state and can expose sensitive resources. Protect the snapshot and any external encryption configuration and keys. Volume bytes and external databases require their own recovery paths. Chapter 072 covers the self-managed procedure.

## 12. Lab 9 — Backup security, retention and immutability

### Security controls

- Encrypt backups in transit and at rest.
- Restrict read, write, delete and restore permissions.
- Separate production admin access from backup deletion authority.
- Protect KMS keys, secret-manager credentials and recovery break-glass access.
- Use immutable/WORM retention where supported and required.
- Keep a protected offsite or cross-region copy for disaster recovery.
- Monitor backup deletion, policy changes and unusual access.
- Avoid embedding secrets in runbooks, logs or exported manifests.

### Test a retention policy

For a hypothetical 14-day PITR window, a target at the oldest boundary may require a base backup older than 14 days plus all required logs through the target. Keep that dependency chain until a newer verified base can cover the boundary. Test the oldest promised point as well as the latest. Align key retention, repository lifecycle, snapshot policy and backup expiry. A locked backup with an irrecoverable key is unusable.

### Retention worksheet

```text
Data classification:
Legal/compliance requirements:
Operational retention:
Long-term retention:
Cross-region copy:
Immutability period:
Encryption key owner:
Backup deletion approver:
Restore access approver:
Periodic access review:
```

**Expected:** backups remain accessible after the primary cluster or region is unavailable, without creating unrestricted data access.

## 13. Lab 10 — Backup observability and alerting

### Minimum signals

| Signal | Alert condition |
|---|---|
| Last successful backup | Older than policy |
| Backup job status | Failed or incomplete |
| Backup duration | Exceeds expected window |
| Repository free space / quota | Below safety threshold |
| WAL/oplog continuity | Gap threatens RPO |
| Replication lag | Exceeds recovery assumption |
| Snapshot errors | Repeated failures |
| Restore drill age | Older than test cadence |
| Key access | Recovery key unavailable or expired |

For a five-minute target, a warning at three minutes of estimated recovery-point age leaves two minutes for detection and response. Include scrape and notification delays. Alert separately on missing telemetry and archive gaps. Keep monitoring outside the failure domain. Label continuously estimated coverage and the last demonstrated restore separately.

## 14. Lab 11 — Isolated staging recovery tabletop

**Scenario:** the primary Kubernetes cluster is unavailable. GitOps repositories and backup storage remain accessible, but one database's latest backup is incomplete and an encryption key is unavailable.

### Tasks

1. Declare disaster severity and confirm RPO/RTO targets.
2. Select the last verified recoverable backup.
3. Identify cloud, IAM, KMS and DNS prerequisites.
4. Choose a recovery cluster/region and validate quota.
5. Restore CRDs/operators before custom resources.
6. Restore database/PVC state with integrity checks.
7. Reconcile GitOps without overwriting restored state.
8. Verify application reads/writes and dependent queues.
9. Record actual recoverable timestamp and recovery duration.
10. Escalate the key and backup gaps without inventing success.

### Worked decision

| Finding | Response | Release condition |
|---|---|---|
| Latest copy incomplete | Inspect missing components and find an earlier complete chain | Required state is present and independently validated |
| Key unavailable | Escalate to the recovery identity and key owner. Check independently decryptable copies | Authorized restore identity reads and decrypts the selected copy |
| Earlier verified point is 14:40 for a 15:00 disruption | Report 20 minutes exposed, 15 beyond a five-minute target | Document the breach, reconciliation and authorized business decision |
| Critical state cannot be recovered | Keep dependent writes fenced. Consider a separately verified read-only service | Publish its freshness and limitations. Keep full recovery open |

If every usable chain depends on the unavailable key, record recovery as blocked. Do not stop the recovery clock at infrastructure readiness. Capture the next decision time and escalation owner.

## 15. Lab 12 — Disaster recovery readiness assessment

### Evidence record for an isolated drill

Capture the service owner, scenario, approved objectives, source and recovery regions, backup IDs, versions, UTC event times, marker IDs, restore logs, reconciliation queries, traffic checks and reviewer. For each observation record its source and whether it was measured, simulated or estimated. Redact sensitive details.

### Assessment matrix

| Control | Pass evidence |
|---|---|
| RPO/RTO ownership | Approved service objectives |
| Backup inventory | All critical dependencies mapped |
| Configuration recovery | GitOps/IaC and runtime objects covered |
| Persistent data | PVC and database-native backups covered |
| Cross-failure-domain storage | Offsite copy and access verified |
| Encryption | Keys and break-glass recovery tested |
| Restore test | Isolated restore with data validation |
| Automation | Repeatable runbook and owners |
| Monitoring | Backup failures and age alerting |
| Cost | Backup/restore storage and transfer budget |
| Compliance | Retention and deletion policy approved |
| Review | Independent technical sign-off |

Mark each control Pass, Fail, Not run or Not applicable. A tabletop is not equivalent to a real restore test.

## 16. Production backup and recovery runbook

### Before an incident

1. Maintain an up-to-date recovery inventory.
2. Test backup creation, repository access and restore permissions.
3. Verify datastore-specific consistency and log continuity.
4. Keep infrastructure definitions and image artifacts available.
5. Test cross-zone/cross-region recovery within approved windows.

### During an incident

1. Declare severity and assign incident commander, platform lead and DBRE.
2. Freeze destructive operations and preserve evidence.
3. Identify last recoverable point and data integrity risk.
4. Select recovery target and obtain change authorization.
5. Restore foundation, stateful dependencies and applications in dependency order.
6. Verify customer SLIs and data consistency before traffic cutover.
7. Confirm the previous writer is fenced. Shift traffic in stages and verify real service indicators. Record the verified gap and elapsed recovery time against each objective.
8. If validation fails before writes resume, keep traffic isolated. After new writes are accepted, reconcile divergent state before any failback. Reversing DNS alone can lose transactions.

### After recovery

1. Re-establish backup schedules and replication.
2. Verify recovery copies and access controls.
3. Conduct blameless RCA and update runbooks.
4. Track remediation owners, dates and acceptance tests.

## 17. Common failure patterns

| Failure | Why it matters | Prevention |
|---|---|---|
| Backups only in primary region | Regional outage removes copies | Cross-region/offsite strategy |
| Only Kubernetes manifests backed up | Persistent data missing | Volume/datastore-native backups |
| Only PVC snapshots | DB may be inconsistent | App-consistent backup/PITR |
| Backup job reports success but objects missing | False recovery confidence | Repository verification |
| WAL archive gap | PITR target unavailable | Continuity alerts |
| Missing KMS key | Encrypted backup unreadable | Key recovery drill |
| Restore requires unavailable identity | Circular dependency | Break-glass access |
| Unverified image/Helm version | Rebuilt cluster incompatible | Artifact retention |
| Restore never tested | RTO unknown | Scheduled isolated drills |
| DNS switched before validation | Customer impact/data divergence | Gated cutover |

## 18. Chapter acceptance checklist

- [ ] RPO and RTO defined for critical services.
- [ ] Cluster, cloud, storage and dependency inventory completed.
- [ ] GitOps/IaC and Kubernetes resource recovery strategy documented.
- [ ] CSI/Velero capabilities and limitations assessed.
- [ ] Database-native backup and PITR requirements documented.
- [ ] Last recoverable point calculation completed.
- [ ] Recovery critical path and RTO estimate completed.
- [ ] EKS/AKS responsibility boundaries reviewed.
- [ ] Backup encryption, retention and offsite protection assessed.
- [ ] Backup monitoring and alerting designed.
- [ ] Recovery tabletop completed.
- [ ] Real isolated restore drill scheduled or executed with evidence.
- [ ] Independent technical review and runtime validation completed before marking Lab Validated.

## 19. Cleanup and safety

This chapter's diagnostics are read-only and do not create resources. If a separate approved recovery lab creates test clusters, namespaces, snapshots or storage copies, remove them only after data validation, evidence retention and owner approval. Never delete production backups, KMS keys or recovery repositories as training cleanup.

**Status:** Draft — documentation reviewed, full runtime validation and independent review pending.

## 20. References

Use the documentation matching the deployed versions and verify cloud support at drill time.

- [AWS Well-Architected recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/disaster-recovery-dr-objectives.html)
- [Kubernetes volume snapshots](https://kubernetes.io/docs/concepts/storage/volume-snapshots/) and [PVC data sources](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [StorageClass binding modes](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [Operating etcd clusters for Kubernetes](https://kubernetes.io/docs/tasks/administer-cluster/configure-upgrade-etcd/)
- [Velero CSI snapshot support](https://velero.io/docs/main/csi/) and [snapshot data movement](https://velero.io/docs/main/csi-snapshot-data-movement/)
- [AWS Backup for EKS](https://docs.aws.amazon.com/aws-backup/latest/devguide/eks-backups.html)
- [Azure Backup for AKS support matrix](https://learn.microsoft.com/en-us/azure/backup/azure-kubernetes-service-cluster-backup-support-matrix)
- [PostgreSQL continuous archiving and PITR](https://www.postgresql.org/docs/current/continuous-archiving.html) and [WAL configuration](https://www.postgresql.org/docs/current/runtime-config-wal.html)
- [MongoDB backup methods](https://www.mongodb.com/docs/manual/core/backups/)
- [Elasticsearch snapshot consistency](https://www.elastic.co/docs/deploy-manage/tools/snapshot-and-restore) and [OpenSearch snapshots](https://docs.opensearch.org/latest/tuning-your-cluster/availability-and-recovery/snapshots/snapshot-restore/)
- [Redis persistence](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/)
- [Kafka cross-cluster replication](https://kafka.apache.org/41/operations/geo-replication-cross-cluster-data-mirroring/)

---

[← Previous · 070](070-kubernetes-performance-and-scaling-project.md) · [Chapter index](../README.md) · [Next · Chapter 072 — etcd Backup and Restore →](072-etcd-backup-and-restore.md)
