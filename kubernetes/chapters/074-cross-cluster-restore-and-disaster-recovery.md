# Chapter 074 — Cross-Cluster Restore and Disaster Recovery

**Track:** Kubernetes Administration · **Part 15 — Backup, Disaster Recovery and Business Continuity**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, cloud/platform engineers and incident commanders  
**Prerequisites:** Chapters 071–073; two approved staging Kubernetes clusters; kubectl contexts; Windows PowerShell; Velero 1.18 with file-system backup (FSB) and the Chapter 073 fixture for the live exercise; GitOps/IaC access; cloud IAM and storage knowledge

## 1. Production incident scenario

A regional outage makes the primary Kubernetes cluster unavailable. The application team has GitOps manifests and Velero backups, but the recovery cluster runs a different CSI storage class, uses different workload identities, and cannot directly attach the primary region's block volumes. PostgreSQL must be restored to a consistent point, and traffic must not be redirected until application and data integrity checks pass.

**Mission:** design and rehearse a cross-cluster restore that meets business RPO/RTO objectives, prevents split-brain writes, validates restored application state, and includes a controlled failback plan.

**Safety boundary:** all exercises must use isolated staging clusters and nonproduction data. Do not modify production DNS, cloud routes, databases, object storage, backup repositories or active GitOps controllers as part of this chapter.

### Learning outcomes

1. Compare active/passive, warm standby and active/active disaster recovery.
2. Inventory cluster and cloud dependencies required for cross-cluster restoration.
3. Determine Velero resource and volume backup portability.
4. Restore Kubernetes objects into a different cluster without conflicting identities.
5. Handle CSI drivers, StorageClasses, PV topology and snapshot location restrictions.
6. Recover application-consistent databases and avoid dual-writer split-brain.
7. Plan ingress/DNS cutover and verify service SLOs.
8. Model RPO/RTO, replication lag and critical-path recovery time.
9. Design safe failback and post-disaster reconciliation.
10. Produce a tested recovery acceptance report.

## 2. Disaster recovery architectures

| Architecture | Description | Primary tradeoff |
|---|---|---|
| Cold standby | Build recovery cluster after disaster | Lower standby cost, longer RTO |
| Warm standby | Prebuilt cluster with reduced capacity | Faster recovery, ongoing cost |
| Hot standby | Preprovisioned near-production capacity | Faster cutover, higher cost |
| Active/active | Multiple serving regions | Complex consistency, routing and failure handling |

Cold, warm and hot describe how much capacity is ready in advance. Active/passive describes traffic and write ownership. An active/active application may still require a single database writer. Replication can propagate mistakes, so retain independent recovery points.

### Two separate exercises

| Exercise | Starting conditions | Success criteria |
|---|---|---|
| Two-cluster drill | Both staging clusters available for inventory | Restore the selected files onto independent target storage without using source access during restore |
| Regional outage tabletop | Source inaccessible | Identify a usable recovery point, establish write ownership and report gaps |

Use an unexpired synthetic backup from [Chapter 073, sections 6–8](073-velero-and-persistent-volume-backups.md). Keep its name, marker SHA-256, source storage identity, completed PodVolumeBackup and evidence that the later file was created after backup. The exercise uses a 24-hour TTL. If it expired, repeat the source exercise with a new run ID. Without these prerequisites mark live checks untested.

## 3. Lab 1 — Confirm source and recovery contexts

Use one PowerShell session with trusted kubeconfig files. Compare API endpoints, certificate trust and provider cluster identifiers with approved inventory. Contexts are local aliases. Use an independently recorded target kube-system namespace UID as a second check. A cloned control plane may share the source UID, so stop on ambiguity.

```powershell
kubectl config get-contexts
$source = Read-Host 'Source staging context'
$target = Read-Host 'Recovery staging context'
$targetUid = Read-Host 'Approved target kube-system UID'
if (!$source -or !$target -or !$targetUid -or $source -eq $target) { throw 'Distinct contexts and target UID required' }
function Confirm-Ch074Target {
    $seen = kubectl --context $target get namespace kube-system -o 'jsonpath={.metadata.uid}'
    if ($LASTEXITCODE -ne 0 -or !$seen -or $seen -cne $targetUid) { throw 'Target identity mismatch' }
}
$sourceUid = kubectl --context $source get namespace kube-system -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$sourceUid -or $sourceUid -eq $targetUid) { throw 'Cannot establish distinct clusters' }
Confirm-Ch074Target
kubectl --context $source get nodes -L topology.kubernetes.io/zone -o wide
kubectl --context $target get nodes -L topology.kubernetes.io/zone -o wide
[DateTime]::UtcNow.ToString('o')
```

During an actual outage, use the last verified inventory and independent recovery credentials. The two-cluster comparison is a planned drill prerequisite only.

### Preflight gates

- Confirm both clusters are nonproduction.
- Confirm independent recovery credentials and audit logs.
- Identify regions, VPC/VNet, subnet IPs and cloud quotas.
- Check Kubernetes versions and installed APIs.
- Confirm target storage and networking prerequisites.
- Record authorized recovery owner and rollback contact.

**Expected:** source and target contexts are positively identified before any write command.

## 4. Lab 2 — Build a cross-cluster dependency map

```powershell
kubectl --context $source get namespaces
kubectl --context $source -n ch073-source get 'pods,pvc' -o wide
kubectl --context $source -n ch073-source get pvc app-data -o 'jsonpath={.spec.volumeName}'
kubectl --context $source get storageclasses
kubectl --context $source get crds
kubectl --context $source get ingress -A
kubectl --context $target get storageclasses
kubectl --context $target get crds
```

### Dependency worksheet

```text
Service and owner:
Source cluster / region:
Recovery cluster / region:
Business RPO / RTO:
GitOps/IaC source:
CRDs/operators and versions:
Container registry and image availability:
Secrets/KMS/identity dependencies:
Network/DNS/ingress dependencies:
PVCs, CSI driver and snapshot portability:
Database and queue consistency requirements:
External APIs and third-party allowlists:
Backup repository and offsite copy:
Recovery order:
Verification and rollback owner:
```

Record the source PV name, CSI driver and backing volume handle in the protected worksheet. Assign an owner to each dependency. Recover identities and keys before storage. Database and cluster recovery can overlap only if their prerequisites permit it. Keep DNS, consumers and schedules behind the cutover decision.

## 5. Lab 3 — Verify recovery cluster foundations

```powershell
kubectl --context $target get nodes -o wide
kubectl --context $target get storageclasses -o yaml
kubectl --context $target get csidrivers
kubectl --context $target get ingressclasses
kubectl --context $target get crds
kubectl --context $target get pods -A
kubectl --context $target get events -A '--sort-by=.metadata.creationTimestamp'
```

### Foundation checks

1. Kubernetes API, RBAC and admission work.
2. Nodes have sufficient allocatable CPU/memory and Pod IP capacity.
3. CNI, CoreDNS and ingress controller are healthy.
4. CSI driver and snapshot controller are compatible.
5. StorageClasses and volume topology are mapped.
6. Required CRDs/operators exist at supported versions.
7. Secrets manager, KMS and workload identity are accessible.
8. Container images and Helm charts are available.
9. External DNS and certificate management are planned.
10. Backup repository access is read-only where possible.

**Expected:** recovery cluster is capable of running the restored application before data restore begins.

## 6. Lab 4 — Verify backup availability from the target cluster

Ask the platform owner to provide a dedicated target BackupStorageLocation (BSL) for the original bucket and prefix or a tested independent copy. Use Velero ReadOnly mode on the target to prevent accidental lifecycle changes. Verify provider permissions for the actual repository operations separately. Keep a single backup writer.

Both clusters need compatible plugins and node agents. For FSB, the target must open the Kopia repository with its original password. Recover it through the protected credential process. Never replace credentials on a shared installation. Review archived images, hooks, injected resources and secrets before allowing workloads to start.

```powershell
$vns = Read-Host 'Target Velero namespace'
$bsl = Read-Host 'Target read-only backup location'
$backup = Read-Host 'Chapter 073 backup name'
$expected = Read-Host 'Original marker SHA-256'
if (!$vns -or !$bsl -or $backup -cnotmatch '^ch073-b-[0-9a-f]{32}$' -or $expected -notmatch '^[0-9a-f]{64}$') { throw 'Invalid drill evidence' }
function Get-Ch074Object([string]$Namespace, [string]$Resource, [string]$Name) {
    $raw = kubectl --context $target -n $Namespace '--request-timeout=15s' get $Resource $Name -o json
    if ($LASTEXITCODE -ne 0 -or !$raw) { throw "Cannot inspect $Resource $Name" }
    return ($raw | ConvertFrom-Json)
}
$location = Get-Ch074Object $vns 'backupstoragelocations.velero.io' $bsl
if (!$location.metadata.uid -or $location.metadata.deletionTimestamp -or $location.spec.accessMode -ne 'ReadOnly' -or $location.status.phase -ne 'Available') { throw 'Check backup location' }
kubectl --context $target -n $vns get backups.velero.io
kubectl --context $target -n $vns get 'deployments,daemonsets,pods' -o wide
```

Wait for the target controller to synchronize the backup from storage. If missing, check sync settings, prefix, permissions and expiry. Do not submit a replacement Backup with the same name.

```powershell
$copy = Get-Ch074Object $vns 'backups.velero.io' $backup
if ($copy.spec.storageLocation -ne $bsl -or $copy.status.phase -ne 'Completed') { throw 'Check backup location and completion' }
if (($copy.spec.includedNamespaces -join ',') -cne 'ch073-source') { throw 'Unexpected backup scope' }
if ($copy.status.errors -gt 0 -or $copy.status.warnings -gt 0) { throw 'Review backup problems' }
$copyUid = $copy.metadata.uid
function Confirm-Ch074Backup {
    $live = Get-Ch074Object $vns 'backups.velero.io' $backup
    $store = Get-Ch074Object $vns 'backupstoragelocations.velero.io' $bsl
    if (!$copyUid -or $live.metadata.uid -cne $copyUid -or $live.metadata.deletionTimestamp -or
        $live.spec.storageLocation -cne $bsl -or $live.status.phase -ne 'Completed' -or
        !$live.status.completionTimestamp -or $live.status.errors -gt 0 -or $live.status.warnings -gt 0 -or
        !$live.status.expiration -or [DateTimeOffset]$live.status.expiration -le [DateTimeOffset]::UtcNow -or
        ($live.spec.includedNamespaces -join ',') -cne 'ch073-source' -or
        !$location.metadata.generation -or $store.metadata.generation -ne $location.metadata.generation -or
        $store.metadata.deletionTimestamp -or $store.metadata.uid -cne $location.metadata.uid -or $store.spec.accessMode -ne 'ReadOnly' -or
        $store.status.phase -ne 'Available') { throw 'Backup or recovery location changed or expired' }
    $live.status.expiration
}
Confirm-Ch074Backup
```

Check retention covers the entire drill. Verify the original completed PodVolumeBackup for volume `data`. Catalog visibility alone cannot prove data recovery.

### Backup portability checklist

| Backup component | Cross-cluster requirement |
|---|---|
| Kubernetes objects | Compatible APIs, CRDs, admission and RBAC |
| Velero object storage | Target can access backup bucket/prefix |
| CSI snapshot | Snapshot can be copied/shared or restored by target driver |
| File-system backup | Repository accessible; node agent/data mover compatible |
| Secrets | Encryption keys and identity permissions available |
| Database PITR | Base backup and continuous logs available |
| Images | Registry reachable and images retained |

**Expected:** identify the latest backup that is actually recoverable in the target environment.

## 7. Lab 5 — StorageClass, PVC and topology migration

A PVC restored from another cluster may reference a StorageClass or CSI driver not present in the target. Cloud disk snapshots can be region-specific, and a PV may contain source-specific identifiers.

### Storage migration plan

```text
Source StorageClass:
Source CSI driver:
Source volume/snapshot:
Target StorageClass:
Target CSI driver:
Snapshot copy or file-level restore method:
Target availability zone:
Volume encryption key:
Expected capacity/IOPS/throughput:
Data consistency procedure:
Validation checksum/query:
```

### Worked StorageClass mapping

Verify the provisioner and parameters even if the class names match. For different names, have the platform owner review the example below for a dedicated target installation. The mapping affects other restores using that installation. Check for existing mappings and concurrent work. This manifest is design-only.

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: ch074-storage-map
  namespace: velero
  labels:
    velero.io/plugin-config: ""
    velero.io/change-storage-class: RestoreItemAction
data:
  source-csi: recovery-csi
```

Substitute the actual Velero namespace and source and target class names. This changes a class reference. It cannot copy regional disks or translate snapshot handles. For FSB, dynamic provisioning supplies new storage. Avoid pre-creating the claim because Velero normally skips existing resources. A class using `WaitForFirstConsumer` can delay binding until the restored Pod is scheduled.

## 8. Lab 6 — Restore into an isolated namespace

Use only the disposable Chapter 073 dataset. Confirm the target can schedule the Linux Pod and restore helper. Block production side effects and automated reconciliation. Namespace mapping cannot rewrite arbitrary URLs, identities or credentials.

This block creates one Restore on the explicit target. Velero may then create billable storage. Run it once. Stop if the target already exists.

```powershell
$dst = 'ch074-restore'
$targetClass = Read-Host 'Expected target StorageClass'
if (!$targetClass) { throw 'Target class required' }
kubectl --context $target get storageclass $targetClass
if ($LASTEXITCODE -ne 0) { throw 'Check StorageClass mapping' }
$restore = 'ch074-r-' + [guid]::NewGuid().ToString('N')
$request = @{
    apiVersion = 'velero.io/v1'
    kind = 'Restore'
    metadata = @{name=$restore; namespace=$vns}
    spec = @{
        backupName = $backup
        includedNamespaces = @('ch073-source')
        namespaceMapping = @{'ch073-source'='ch074-restore'}
    }
}
Confirm-Ch074Target
Confirm-Ch074Backup
$existing = kubectl --context $target get namespace $dst --ignore-not-found -o name
if ($LASTEXITCODE -ne 0 -or $existing) { throw 'Target namespace must be absent' }
$restoreUid = $request | ConvertTo-Json -Depth 8 | kubectl --context $target -n $vns create -f '-' -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0) { throw 'Inspect submission before retrying' }
```

A timeout stops local polling only. Record the restore name and check its current state before any retry.

```powershell
$timer = [Diagnostics.Stopwatch]::StartNew()
do {
    $job = Get-Ch074Object $vns 'restores.velero.io' $restore
    if (!$restoreUid -or $job.metadata.uid -cne $restoreUid -or $job.metadata.deletionTimestamp) { throw 'Restore changed' }
    $phase = $job.status.phase
    if ($phase -match '^(FailedValidation|Failed|PartiallyFailed|Deleting|Canceled|Cancelled)$') { throw "Inspect restore $restore in phase $phase" }
    if ($phase -eq 'Completed') { break }
    Start-Sleep -Seconds 10
} while ($timer.Elapsed.TotalMinutes -lt 20)
if ($phase -ne 'Completed' -or !$job.status.completionTimestamp -or $job.spec.backupName -cne $backup -or
    $job.spec.namespaceMapping.'ch073-source' -cne $dst -or $job.status.errors -gt 0 -or $job.status.warnings -gt 0) { throw 'Investigate restore status' }
```

## 9. Lab 7 — Validate data and application readiness

Verify the transfer belongs to the destination Pod and volume. Inspect helper container events, repository access and PVC provisioning if startup stalls.

```powershell
Confirm-Ch074Target
$raw = kubectl --context $target -n $vns get podvolumerestores.velero.io -l "velero.io/restore-name=$restore" -o json
if ($LASTEXITCODE -ne 0) { throw 'Cannot read volume restore evidence' }
$operations = @(($raw | ConvertFrom-Json).items | Where-Object {
    $_.spec.pod.namespace -eq $dst -and $_.spec.pod.name -eq 'file-demo' -and $_.spec.volume -eq 'data'
})
if ($operations.Count -ne 1 -or $operations[0].metadata.deletionTimestamp -or $operations[0].status.phase -ne 'Completed') { throw 'Missing or ambiguous volume recovery' }
$owners = @($operations[0].metadata.ownerReferences | Where-Object { $_.controller })
$restoredPodUid = $operations[0].spec.pod.uid
if (!$restoredPodUid -or $owners.Count -ne 1 -or $owners[0].uid -cne $restoreUid) { throw 'Unexpected transfer owner' }
function Confirm-Ch074Pod([switch]$AllowStarting) {
    Confirm-Ch074Target
    $pod = Get-Ch074Object $dst 'pod' 'file-demo'
    $ready = @($pod.status.conditions | Where-Object type -eq Ready)
    $volume = @($pod.spec.volumes | Where-Object name -eq data)
    $demo = @($pod.spec.containers | Where-Object name -eq demo)
    $mount = @($demo.volumeMounts | Where-Object mountPath -eq /data)
    if ($volume.Count -ne 1 -or $volume[0].persistentVolumeClaim.claimName -cne 'app-data' -or
        $demo.Count -ne 1 -or $mount.Count -ne 1 -or $mount[0].name -cne 'data' -or
        (!$AllowStarting -and ($ready.Count -ne 1 -or $ready[0].status -ne 'True')) -or
        !$restoredPodUid -or $pod.metadata.uid -cne $restoredPodUid -or $pod.metadata.deletionTimestamp) {
        throw 'Restored Pod changed'
    }
}
Confirm-Ch074Pod -AllowStarting
kubectl --context $target -n $dst wait '--for=condition=Ready' pod/file-demo '--timeout=300s'
if ($LASTEXITCODE -ne 0) { throw 'Check Pod startup' }
function Get-Ch074Binding {
    $claim = Get-Ch074Object $dst 'pvc' 'app-data'
    if (!$claim.metadata.uid -or $claim.metadata.deletionTimestamp -or $claim.status.phase -ne 'Bound' -or !$claim.spec.volumeName -or $claim.spec.storageClassName -ne $targetClass) { throw 'Check restored claim' }
    $pvName = $claim.spec.volumeName
    $pvRaw = kubectl --context $target get pv $pvName -o json
    if ($LASTEXITCODE -ne 0) { throw 'Check PV access' }
    $pv = $pvRaw | ConvertFrom-Json
    if (!$pv.metadata.uid -or $pv.metadata.deletionTimestamp -or $pv.status.phase -ne 'Bound' -or
        $pv.spec.claimRef.namespace -cne $dst -or $pv.spec.claimRef.name -cne 'app-data' -or
        !$pv.spec.csi.driver -or !$pv.spec.csi.volumeHandle -or $pv.spec.claimRef.uid -ne $claim.metadata.uid) { throw 'Unexpected CSI binding' }
    return $pv
}
$pv = Get-Ch074Binding
$pvName = $pv.metadata.name
function Confirm-Ch074Binding {
    $fresh = Get-Ch074Binding
    if ($fresh.metadata.uid -cne $pv.metadata.uid -or $fresh.spec.claimRef.uid -cne $pv.spec.claimRef.uid -or
        $fresh.spec.csi.driver -cne $pv.spec.csi.driver -or $fresh.spec.csi.volumeHandle -cne $pv.spec.csi.volumeHandle) {
        throw 'Storage changed during the drill'
    }
}
$pv.spec.csi | Select-Object -Property @('driver', 'volumeHandle')
```

Compare the driver, backend account, region and volume identity with source inventory. Stop if storage independence is uncertain. The Pod only sleeps. Never run the source marker creation command on the target.

```powershell
Confirm-Ch074Pod
Confirm-Ch074Binding
$line = kubectl --context $target -n $dst exec file-demo -c demo '--' sha256sum '/data/marker.txt'
if ($LASTEXITCODE -ne 0 -or !$line) { throw 'Marker unreadable' }
if (@($line).Count -ne 1 -or [string]$line -notmatch '^([0-9a-f]{64})\s+/data/marker\.txt$' -or
    $Matches[1] -ne $expected) { throw 'Recovered data mismatch' }
kubectl --context $target -n $dst exec file-demo -c demo '--' test '!' -e '/data/after-backup'
if ($LASTEXITCODE -ne 0) { throw 'Later file present or verification failed' }
Confirm-Ch074Pod
Confirm-Ch074Binding
[DateTime]::UtcNow.ToString('o')
```

Record backup and restore IDs, independent volume evidence, digest and absence check. This exercise covers selected files across two clusters. Regional isolation, database consistency and application service recovery still require separate tests.

## 10. Lab 8 — Stateful database and queue recovery

### PostgreSQL

Restore a validated base backup and WAL archive/PITR to the approved target. Verify recovery timeline, read/write role, replication slots and connection pooling. Fence the old primary before promotion. Verify it cannot automatically resume as a writer.

### MongoDB

Use supported replica-set/sharded-cluster recovery tooling. Verify replica set identity, oplog coverage, indexes and application consistency.

### Elasticsearch/OpenSearch

Use repository snapshots and supported restore APIs. Validate cluster version compatibility, shard allocation and recovery throughput.

### Redis

Decide whether cache rewarming or RDB/AOF recovery is required. Validate persistence, memory capacity and client routing.

### Kafka

Protect required messages, topic configs, ACLs, schemas and consumer recovery metadata. Validate replay and idempotency; broker replication alone is not a backup.

**Expected:** each stateful service has a separate data owner, consistency procedure and cutover gate.

## 11. Lab 9 — Prevent split-brain and dual writers

A network partition can make a healthy primary unreachable from the recovery team while local clients continue writing. For this single-writer design, fencing means preventing the old writer from accepting further writes even if connectivity returns.

### Fencing and cutover sequence

1. Declare the incident, identify the current write authority and pause automatic promotion and competing reconciliation.
2. Inventory every writer, including direct clients, existing sessions, queue consumers, retrying workers and scheduled jobs. Pause them through the approved control plane.
3. Use the datastore's supported fencing mechanism or independently verified infrastructure isolation. Have the database owner verify the outcome through an authoritative control plane. A timeout from one client proves only that client's reachability.
4. If fencing cannot be demonstrated, keep the target closed to writes. Offer only a separately approved read-only path with disclosed freshness if safe. Escalate the availability tradeoff.
5. Verify the recovery point, reconcile any writes acknowledged during the partition and obtain a decision on residual loss. Promote the target under its datastore runbook only after fencing.
6. Confirm a single write authority, reconnect pools and test an idempotent synthetic transaction through the private route. Reintroduce traffic and background clients in monitored steps. Keep the old site fenced through failback planning.

DNS controls discovery. Cached addresses and existing connections can outlive a DNS change. DNS is never sufficient evidence of fencing.

## 12. Lab 10 — DNS, ingress and traffic cutover

### Traffic cutover checklist

```text
Target ingress endpoint:
Certificate and TLS validation:
Health/readiness checks:
DNS TTL and propagation assumptions:
Load balancer configuration:
Firewall/allowlist dependencies:
Session affinity and client reconnect:
Queue consumers / CronJobs / background workers:
Database write ownership:
Rollback/failback decision owner:
Customer communications:
```

### Safe validation

- Test recovery endpoints through an isolated hostname.
- Verify TLS certificates and target routing.
- Run synthetic transactions with nonproduction data.
- Confirm dependencies and rate limits.
- Shift traffic gradually where supported.
- Track latency, 5xx, queue lag and database health.

**Expected:** service restoration is measured at the customer-facing endpoint, not only at the Kubernetes API.

## 13. Lab 11 — RPO/RTO and recovery cost model

### Illustrative timeline

```text
Last recoverable database point: 09:55 UTC
Customer impact begins: 10:00 UTC
Disaster declared: 10:10 UTC
Recovery cluster foundation ready: 10:25 UTC
Data restore complete: 11:05 UTC
Application verification complete: 11:20 UTC
Required service verified after cutover: 11:30 UTC

Potential data gap: 5 minutes
Elapsed service recovery: 90 minutes
```

Assume the database marker is the last verified consistent point for all required transactions. With a five-minute RPO and a 60-minute RTO, exposure meets the target exactly. Service recovery misses by 30 minutes. Starting at declaration would hide ten minutes. If late writes reached the old database, reconcile them before declaring the gap known.

### Critical path and cost exercise

The example spends 10 minutes detecting and declaring, 15 preparing the cluster, 40 restoring data, 15 validating the application and 10 completing service cutover. If an independent managed database restore can start at declaration, total time becomes 10 + max(15, 40) + 15 + 10 = **75 minutes**. This still misses the target by 15 minutes. A PVC-dependent restore cannot assume that overlap.

Suppose a warm standby requires three additional nodes at an illustrative $0.30 per node-hour for 730 hours. Compute costs $657 per month. Copying 600 GiB at an assumed $0.02 per GiB adds $12 per transfer. Model storage, monitoring and standby database charges separately. A warm cluster alone does not shorten the longer database branch of the parallel plan.

### Capacity and cost dimensions

- Recovery cluster node/Pod capacity and one-zone headroom.
- Storage copy and restore throughput.
- Object storage transfer and cross-region egress.
- Database recovery CPU/memory/IOPS requirements.
- Cloud quotas and instance availability.
- Warm standby costs versus cold rebuild RTO.
- Backup retention, immutable copies and KMS costs.

**Expected:** compare actual recoverable point and end-to-end restoration time with business-approved RPO/RTO.

## 14. Lab 12 — Controlled failback planning

Failback is **not** simply reversing DNS. The former primary may have stale data, incompatible cluster state or divergent database writes.

### Failback runbook

1. Declare the recovery region authoritative until proven otherwise.
2. Repair/rebuild the former primary cluster without exposing stale writers.
3. Establish replication or backup-based synchronization from current primary.
4. Validate schema, data integrity, offsets and replication lag.
5. Verify workload identity, storage and network compatibility.
6. Test restored applications on isolated endpoints.
7. Schedule a change window and obtain application/DBRE approval.
8. Pause new writes, drain clients, capture the final committed position and verify replay through that position on the rebuilt site. Fence the current writer before changing roles. Verify single-writer ownership and service indicators.
9. Re-enable backups and replication in the final topology.
10. Record measured failback duration and residual risks.

If final replay is incomplete, keep the rebuilt site passive. Before role transfer, resume only the confirmed authoritative writer. After the rebuilt site accepts writes, returning to the other site requires a new synchronization and fencing cycle.

## 15. Production incident tabletop

**Scenario:** primary EKS cluster is unavailable after a regional networking event. Velero resource backups are current, but EBS snapshots remain in the primary region. PostgreSQL WAL archives and a previous full backup are accessible in the recovery region. A legacy batch job continues retrying writes to the old database endpoint.

### Investigation tasks

1. Identify the last **recoverable** application/database state.
2. Determine whether CSI snapshot data is portable.
3. Restore prerequisites in the recovery region.
4. Fence legacy batch jobs and direct DB writers.
5. Restore database with PITR and validate integrity.
6. Reconcile GitOps without overwriting recovered state.
7. Verify application health through isolated endpoints.
8. Obtain approval for traffic cutover.
9. Measure RPO/RTO and communicate any breach.
10. Plan failback and long-term remediation.

### Worked response

Treat the unavailable EBS snapshots as blocked unless a usable regional copy already exists. Restoring metadata cannot create that copy. Verify the PostgreSQL base, uninterrupted WAL chain, timeline, key access and known transactions. This can recover PostgreSQL independently but leaves other snapshot-only volumes unresolved.

A retrying batch client makes the old write boundary uncertain. Pause retries, obtain fencing evidence and compare acknowledged job IDs against restored records. Replay missing operations only with duplicate protection. If either fencing or required volume recovery is unresolved, defer write cutover and report the blocked dependency.

## 16. Troubleshooting matrix

| Symptom | Likely cause | First investigation |
|---|---|---|
| Target cannot see Velero backup | BSL credentials/prefix mismatch | BSL status, object access |
| Restore fails on CRDs | Operator/API missing or incompatible | CRD inventory and versions |
| PVC remains Pending | StorageClass/CSI/topology mismatch | PVC Events and CSI logs |
| Snapshot not accessible | Region/account restrictions | Cloud snapshot copy permissions |
| Secrets unreadable | KMS/key mismatch | Key and workload identity |
| Image pull fails | Registry access/retention | ImagePullBackOff Events |
| Application Ready but data wrong | Wrong restore point/schema | Checksums and DB queries |
| DNS points to target but errors persist | TLS, routing, dependencies | Ingress and synthetic tests |
| Both regions accept writes | Incomplete fencing | DB leader and client routing |
| Failback causes data regression | Stale former primary | Replication and integrity checks |

## 17. Operational runbook

### Detect and decide

1. Confirm customer impact and disaster declaration criteria.
2. Assign incident commander, platform owner, DBRE and communications lead.
3. Establish RPO/RTO and authoritative data source.
4. Confirm recovery region access and backup portability.

### Restore

1. Build or validate recovery cluster foundations.
2. Restore CRDs/operators, identities, networking and storage.
3. Recover database and volume state in isolation with client writes blocked.
4. Restore workloads with schedulers for business jobs, consumers and integrations paused.
5. Verify integrity, fence old writers and reconcile the final recovery point before promotion.
6. Authorize one writer, validate private transactions and shift traffic under observation.

### Stabilize and fail back

1. Monitor SLIs, queue lag, DB health and cloud spend.
2. Re-establish backups and replication.
3. Rebuild former primary safely.
4. Execute separately approved failback.
5. Document actual RPO/RTO and blameless RCA.

## 18. Cross-cluster DR acceptance checklist

- [ ] Two staging contexts and owners verified.
- [ ] RPO/RTO and disaster declaration criteria approved.
- [ ] Recovery dependency map completed.
- [ ] Target cluster CNI, CSI, CRDs and identities validated.
- [ ] BackupStorageLocation and volume data portability verified.
- [ ] Target StorageClass and snapshot conversion plan documented.
- [ ] Isolated restore performed or marked not run.
- [ ] Restored data integrity and application behavior verified.
- [ ] Stateful database/queue recovery validated.
- [ ] Primary write fencing and split-brain prevention reviewed.
- [ ] DNS/ingress cutover plan and rollback gates documented.
- [ ] Measured RPO/RTO and cost model recorded.
- [ ] Controlled failback procedure reviewed.
- [ ] Incident tabletop completed.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

## 19. Cleanup and safety

Preserve recovery evidence and check that no transfer is still running. Use the original session and inspect the actual Pod, claim and PV binding.

```powershell
Confirm-Ch074Target
kubectl --context $target -n $dst get 'pods,pvc' -o wide
kubectl --context $target -n $dst get events '--sort-by=.metadata.creationTimestamp'
kubectl --context $target get pv $pvName -o 'custom-columns=NAME:.metadata.name,CLAIM:.spec.claimRef.name,NAMESPACE:.spec.claimRef.namespace,RECLAIM:.spec.persistentVolumeReclaimPolicy'
```

After staging owner approval, remove only the verified demo Pod and its target claim. A Delete reclaim policy can remove the disk. Track retained volumes and charges. Review remaining namespaced objects before considering namespace removal. Coordinate any lab-specific storage mapping removal with the Velero owner. Preserve shared repositories, source backups, snapshots and primary resources.

**Status:** Draft — documentation reviewed, full runtime validation and independent review pending.

## 20. References

- [Velero cluster migration](https://velero.io/docs/v1.18/migration-case/)
- [Velero Restore API](https://velero.io/docs/v1.18/api-types/restore/)
- [Velero file-system backup](https://velero.io/docs/v1.18/file-system-backup/)
- [PostgreSQL failover and fencing](https://www.postgresql.org/docs/current/warm-standby-failover.html)
- [Kubernetes StorageClasses](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [Amazon EBS snapshot copies](https://docs.aws.amazon.com/ebs/latest/userguide/ebs-copy-snapshot.html)
- [Velero Restore Reference](https://velero.io/docs/v1.18/restore-reference/)
- [Velero CSI Snapshot Data Movement](https://velero.io/docs/v1.18/csi-snapshot-data-movement/)
- [Kubernetes Volume Snapshots](https://kubernetes.io/docs/concepts/storage/volume-snapshots/)
- [Kubernetes Persistent Volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Kubernetes Disaster Recovery Considerations](https://kubernetes.io/docs/concepts/cluster-administration/)
- [Amazon EKS Best Practices](https://aws.github.io/aws-eks-best-practices/)
- [Azure AKS Business Continuity and DR](https://learn.microsoft.com/en-us/azure/aks/reliability-multi-region-deployment-models)

---

[← Previous · 073](073-velero-and-persistent-volume-backups.md) · [Chapter index](../README.md) · [Next · Chapter 075 — Disaster Recovery Simulation Project →](075-disaster-recovery-simulation-project.md)
