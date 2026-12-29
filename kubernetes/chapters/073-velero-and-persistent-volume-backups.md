# Chapter 073 — Velero and Persistent Volume Backups

**Track:** Kubernetes Administration · **Part 15 — Backup, Disaster Recovery and Business Continuity**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, storage and cloud platform engineers  
**Prerequisites:** Chapters 036–040, 071–072; kubectl; Windows PowerShell; an approved isolated staging cluster; Velero 1.18 with file-system backup, Linux node agent and an approved writable backup location for the hands-on lab. CSI snapshot support is optional

## 1. Production incident scenario

A production namespace is accidentally deleted. Its Deployments and Services can be recreated from GitOps, but a StatefulSet's PVC held operational data not stored elsewhere. A Velero backup job shows `Completed`; the incident commander needs to know whether it included actual volume bytes, whether the restored volume can attach in another zone, and whether the database state is consistent.

**Mission:** establish what Velero protects, inventory the volume data path, create and inspect a bounded backup in staging, restore into an isolated namespace, validate data integrity, and design operational recovery gates.

**Safety:** All backup creation, restore and destructive tests in this chapter require explicit authorization and an isolated staging environment. Never restore over an active production namespace or database.

### Learning outcomes

1. Explain Velero resource backups, CSI snapshots and file-system backup (FSB) and CSI snapshot data movement.
2. Distinguish a backup's `Completed` status from proven application recoverability.
3. Verify BackupStorageLocation, VolumeSnapshotLocation, plugins and CSI prerequisites.
4. Back up namespace resources with explicit scope and retention.
5. Determine whether PVC data is included and how it can be restored.
6. Perform an isolated restore and compare recovered data against a known checksum.
7. Handle namespace remapping, storage classes, restore conflicts and CRD dependencies.
8. Plan cloud-specific EKS/AKS security, portability and recovery operations.
9. Protect database consistency, encryption keys and backup retention.
10. Produce an auditable recovery acceptance report.

## 2. Velero architecture and data protection paths

The Velero server reconciles Backup and Restore custom resources. A CLI or an authorized Kubernetes client can create them. The BackupStorageLocation (BSL) identifies object storage for resource archives and backup information. The bytes of a mounted volume follow a separate path. Trace that path for each claim.

For example, a preserved PVC definition can request another 1 GiB disk without recovering a single original file. An ordinary CSI snapshot can remain on the provider’s storage system even when its Kubernetes metadata is copied offsite. A file-system backup reads a mounted filesystem through the node agent. Files can change during that read, so use a quiet test dataset.

### Mechanism comparison

| Method | What is protected | Key limitation |
|---|---|---|
| Kubernetes resources | Namespace objects, RBAC, workloads, PVC definitions | Does not inherently copy volume data |
| CSI VolumeSnapshot | Storage-level volume snapshot | May be crash-consistent and location-bound |
| CSI snapshot data movement | Snapshot content copied to backup repository | Requires supported Velero/data mover configuration |
| File-system backup | Selected mounted volume file content | Requires node agent and accessible filesystem; consistency varies |
| Database-native backup | Application-consistent or PITR-capable database data | Separate procedures and retention dependencies |

The exact features, flags, plugin compatibility and CRDs depend on the installed Velero and CSI versions. Do not assume all mechanisms are enabled.

## 3. Lab 1 — Inventory workloads and persistent state

Use one Windows PowerShell session for sections 3–11. The commands use Kubernetes APIs directly. Confirm the endpoint and installation namespace with the platform owner. Execute only on a disposable staging cluster with synthetic data, no production access and no automation that populates the lab namespaces.

```powershell
kubectl config get-contexts
$lab = Read-Host 'Approved isolated staging context'
$vns = Read-Host 'Velero installation namespace'
if ([string]::IsNullOrWhiteSpace($lab) -or [string]::IsNullOrWhiteSpace($vns)) { throw 'Context and namespace required' }
[DateTime]::UtcNow.ToString('o')
kubectl --context $lab cluster-info
if ($LASTEXITCODE -ne 0) { throw 'Check context and access' }
kubectl --context $lab api-resources | Select-String -Pattern 'velero.io|snapshot.storage.k8s.io'
kubectl --context $lab get storageclasses
kubectl --context $lab get csidrivers
```

Inventory only an authorized workload. If this is a fresh cluster, complete the worksheet after section 6. Record permission gaps separately from missing APIs.

```powershell
$inventoryNs = Read-Host 'Namespace to inventory'
if (!$inventoryNs) { throw 'Namespace required' }
kubectl --context $lab -n $inventoryNs get 'statefulsets,deployments,pods,pvc'
kubectl --context $lab get pv
```

### Inventory worksheet

```text
Cluster / cloud / region:
Namespace / application:
Workload controller and replicas:
PVC / PV / StorageClass:
Volume size and access mode:
CSI driver:
Zone topology:
Data owner and classification:
Backup mechanism:
Application quiesce/PITR requirement:
Recovery RPO / RTO:
Cross-region recovery requirement:
Encryption key dependency:
```

**Expected:** every critical PVC maps to a documented protection and restore path.

## 4. Lab 2 — Verify Velero installation and health

```powershell
kubectl --context $lab -n $vns get 'deployments,pods,daemonsets' -o wide
kubectl --context $lab -n $vns get backupstoragelocations.velero.io
kubectl --context $lab -n $vns get backuprepositories.velero.io
kubectl --context $lab -n $vns get 'backups.velero.io,schedules.velero.io,restores.velero.io'
kubectl --context $lab explain backups.velero.io.spec.defaultVolumesToFsBackup
kubectl --context $lab explain restores.velero.io.spec.namespaceMapping
```

Check the installed server image and provider plugins against the release documentation. Verify a working node agent on eligible Linux nodes, a supported mounted filesystem, repository credentials and permission to run the restore helper init container. An empty repository list before the first backup can be normal. If a prerequisite is missing, use the remaining examples for a design review only. Do not relax cluster security policies to force the lab to run.

## 5. Lab 3 — Validate backup storage and CSI snapshot support

Choose a dedicated test BSL with read/write access. Inspect its validation time and check the operator's storage permissions. An Available phase alone cannot prove that recovery credentials can read the data.

```powershell
$bsl = Read-Host 'Approved writable BackupStorageLocation name'
if (!$bsl) { throw 'Storage location required' }
$location = kubectl --context $lab -n $vns get backupstoragelocations.velero.io $bsl -o json
if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect backup location' }
$location = $location | ConvertFrom-Json
if (!$location.metadata.uid -or $location.metadata.deletionTimestamp -or $location.status.phase -ne 'Available' -or
    ($location.spec.accessMode -and $location.spec.accessMode -cne 'ReadWrite')) { throw 'Check backup storage' }
$location.status.lastValidationTime
function Confirm-Ch073Store {
    $raw = kubectl --context $lab -n $vns get backupstoragelocations.velero.io $bsl -o json
    if ($LASTEXITCODE -ne 0) { throw 'Cannot recheck storage' }
    $store = $raw | ConvertFrom-Json -ErrorAction Stop
    if (!$location.metadata.generation -or $store.metadata.uid -cne $location.metadata.uid -or
        $store.metadata.generation -ne $location.metadata.generation -or $store.metadata.deletionTimestamp -or
        $store.status.phase -ne 'Available' -or ($store.spec.accessMode -and $store.spec.accessMode -cne 'ReadWrite')) {
        throw 'Backup storage changed or unavailable'
    }
}
```

Review the last validation time against the configured validation interval. A location can retain its UID when the bucket or prefix changes. Recheck the configuration generation before each submission and verify the credentials and object access separately.

The following inventory is optional. A Velero VolumeSnapshotLocation configures provider snapshot plugins. CSI integration uses Kubernetes VolumeSnapshotClass objects for the matching driver. Neither is a prerequisite for the FSB exercise.

```powershell
kubectl --context $lab -n $vns get volumesnapshotlocations.velero.io
kubectl --context $lab get volumesnapshotclasses.snapshot.storage.k8s.io
```

### Storage decision gates

1. Is object storage in a separate failure domain?
2. Is access controlled by workload identity rather than long-lived credentials?
3. Are snapshot deletion policies compatible with retention?
4. Is a snapshot portable to another zone, region or cluster?
5. Are snapshot bytes actually moved to independent backup storage?
6. Can the recovery environment access the encryption key?
7. Is the backup repository protected from deletion and ransomware?

**Expected:** document whether recovery depends on the source cluster's cloud snapshot and whether offsite copies exist.

## 6. Lab 4 — Create a disposable staging application

Use one standalone Pod to keep the volume owner unambiguous. The container only sleeps. **It never creates the test file at startup.** An empty restored disk must fail verification.

Save `ch073-app.yaml`. Replace `example-csi` with an approved dynamically provisioned filesystem StorageClass supporting distinct CSI volume handles, and replace the example BusyBox tag with an approved digest. Confirm the driver permits the test user to write using the specified group. Allow capacity for two claims and backup storage.

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: app-data
  namespace: ch073-source
spec:
  storageClassName: example-csi
  volumeMode: Filesystem
  accessModes: ["ReadWriteOnce"]
  resources:
    requests:
      storage: 1Gi
---
apiVersion: v1
kind: Pod
metadata:
  name: file-demo
  namespace: ch073-source
  annotations:
    backup.velero.io/backup-volumes: data
spec:
  automountServiceAccountToken: false
  nodeSelector:
    kubernetes.io/os: linux
  securityContext:
    fsGroup: 10001
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: demo
      image: busybox:1.36
      command: ["sleep", "86400"]
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        allowPrivilegeEscalation: false
        capabilities:
          drop: ["ALL"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits:
          cpu: 100m
          memory: 64Mi
      volumeMounts:
        - name: data
          mountPath: /data
  volumes:
    - name: data
      persistentVolumeClaim:
        claimName: app-data
```

The opt-in annotation names the Pod volume `data`, not the PVC `app-data`. Create a fresh namespace. Stop on any error. Never adopt an existing source or target.

```powershell
$src = 'ch073-source'
$dst = 'ch073-restore'
$runId = [guid]::NewGuid().ToString('N')
$backup = "ch073-b-$runId"
$restore = "ch073-r-$runId"
$sourceUid = kubectl --context $lab create namespace $src -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$sourceUid) { throw 'Fresh source namespace required' }
function Confirm-Ch073Source {
    $uid = kubectl --context $lab get namespace $src -o 'jsonpath={.metadata.uid}'
    if ($LASTEXITCODE -ne 0 -or !$sourceUid -or $uid -cne $sourceUid) { throw 'Source namespace changed' }
}
kubectl --context $lab -n $src create -f .\ch073-app.yaml
if ($LASTEXITCODE -ne 0) { throw 'Inspect partial creation' }
kubectl --context $lab -n $src wait '--for=condition=Ready' pod/file-demo '--timeout=300s'
if ($LASTEXITCODE -ne 0) { throw 'Inspect scheduling, claim binding and mounts' }
kubectl --context $lab -n $src get 'pod/file-demo' 'pvc/app-data' -o wide
```

Confirm the claim is Bound. Create a random marker **once on the source**. Keep the run ID and digest outside the cluster. The shell uses noclobber to reject a pre-existing file.

```powershell
Confirm-Ch073Source
kubectl --context $lab -n $src exec file-demo -c demo '--' sh -c "set -C && echo $runId > /data/marker.txt && sync"
if ($LASTEXITCODE -ne 0) { throw 'Marker creation failed' }
function Get-Ch073Digest([string]$Namespace) {
    $line = kubectl --context $lab -n $Namespace exec file-demo -c demo '--' sha256sum '/data/marker.txt'
    if ($LASTEXITCODE -ne 0) { throw 'Missing or unreadable marker' }
    if (@($line).Count -eq 1 -and [string]$line -match '^([0-9a-f]{64})\s') { return $Matches[1] }
    throw 'Malformed checksum'
}
$expected = Get-Ch073Digest $src
[pscustomobject]@{Run=$runId; SourceUid=$sourceUid; Sha256=$expected; Backup=$backup; Restore=$restore}
```

## 7. Lab 5 — Create a scoped Velero backup

Intermediate phases such as WaitingForPluginOperationsPartiallyFailed can still have active work. Keep monitoring through a terminal phase. The following function polls Velero objects for up to approximately 15 minutes. A timeout stops local polling only. Inspect the existing job before retrying. Do not launch another operation while its state is uncertain.

```powershell
function Wait-Ch073Job([string]$Resource, [string]$Name, [string]$ExpectedUid) {
    $timer = [Diagnostics.Stopwatch]::StartNew()
    do {
        $raw = kubectl --context $lab -n $vns '--request-timeout=15s' get $Resource $Name -o json
        if ($LASTEXITCODE -ne 0) { throw 'Cannot read job status' }
        $job = $raw | ConvertFrom-Json
        if (!$ExpectedUid -or $job.metadata.uid -cne $ExpectedUid -or $job.metadata.deletionTimestamp) {
            throw 'Velero job replaced or deleting'
        }
        $phase = $job.status.phase
        if ($phase -eq 'Completed') {
            if (!$job.status.completionTimestamp -or $job.status.errors -gt 0 -or $job.status.warnings -gt 0) { throw 'Review completion time, warnings and errors before proceeding' }
            return $job
        }
        if ($phase -match '^(FailedValidation|Failed|PartiallyFailed|Deleting|Canceled|Cancelled)$') { throw "Inspect $Name in phase $phase" }
        Start-Sleep -Seconds 10
    } while ($timer.Elapsed.TotalMinutes -lt 15)
    throw "Polling timeout for $Name"
}
```

Submit a namespace-scoped Backup in the Velero installation namespace. The source namespace is dedicated to this fixture. Check for injected resources before proceeding. The 24-hour TTL is a lab example. Complete verification before expiry. Disable snapshots and let the annotation select the single volume.

```powershell
Confirm-Ch073Source
$backupRequest = @{
    apiVersion = 'velero.io/v1'
    kind = 'Backup'
    metadata = @{name=$backup; namespace=$vns}
    spec = @{
        includedNamespaces = @($src)
        storageLocation = $bsl
        ttl = '24h0m0s'
        snapshotVolumes = $false
        defaultVolumesToFsBackup = $false
    }
}
Confirm-Ch073Store
$backupUid = $backupRequest | ConvertTo-Json -Depth 8 | kubectl --context $lab -n $vns create -f '-' -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0) { throw 'Backup submission failed' }
$backupResult = Wait-Ch073Job 'backups.velero.io' $backup $backupUid
$backupResult.status
```

## 8. Lab 6 — Verify the volume operation

A completed Backup establishes the job phase. Require a matching PodVolumeBackup for this source Pod and volume. Check backup details for the Pod, PVC and associated PV metadata. A namespace filter can still include related cluster-scoped resources.

```powershell
function Confirm-Ch073Volume([string]$Resource, [string]$Selector, [string]$Namespace, [string]$JobUid) {
    $raw = kubectl --context $lab -n $vns get $Resource -l $Selector -o json
    if ($LASTEXITCODE -ne 0) { throw 'Volume evidence unavailable' }
    $items = @(($raw | ConvertFrom-Json).items | Where-Object {
        $_.spec.pod.namespace -eq $Namespace -and $_.spec.pod.name -eq 'file-demo' -and $_.spec.volume -eq 'data'
    })
    if ($items.Count -ne 1 -or $items[0].metadata.deletionTimestamp -or $items[0].status.phase -ne 'Completed') { throw 'Missing, ambiguous or incomplete volume operation' }
    $owners = @($items[0].metadata.ownerReferences | Where-Object { $_.controller })
    $podUid = kubectl --context $lab -n $Namespace get pod file-demo -o 'jsonpath={.metadata.uid}'
    if ($LASTEXITCODE -ne 0 -or !$podUid -or $items[0].spec.pod.uid -cne $podUid -or
        !$JobUid -or $owners.Count -ne 1 -or $owners[0].uid -cne $JobUid) { throw 'Volume evidence belongs to another Pod or job' }
    Write-Host $items[0].metadata.name
    return $podUid
}
$sourcePodUid = Confirm-Ch073Volume 'podvolumebackups.velero.io' "velero.io/backup-name=$backup" $src $backupUid
kubectl --context $lab -n $vns get backuprepositories.velero.io
```

Review repository readiness. Only after completion add a **second file** to the source. This file must remain absent from the restored volume. Keep the original source intact throughout the drill.

```powershell
Confirm-Ch073Source
kubectl --context $lab -n $src exec file-demo -c demo '--' touch '/data/after-backup'
if ($LASTEXITCODE -ne 0) { throw 'Cannot create negative control' }
```

## 9. Lab 7 — Plan namespace remapping and restore isolation

The exercise uses the same staging cluster and a new namespace. Check that the target does not exist. Confirm the target storage class, CSI driver, node agent, restore helper and available quota. Velero normally skips existing objects and can merge ServiceAccount information. Avoid relying on conflict handling for isolation.

Namespace mapping cannot rewrite arbitrary URLs, secret references or cloud identities. Keep external writes blocked. Cross-cluster recovery also requires compatible APIs, recovery credentials, accessible repositories and appropriate storage mappings.

## 10. Lab 8 — Restore into a separate namespace

Use the original session and approved backup. Check for a target immediately before submission. Velero maps the source namespace during restore. FSB uses dynamic provisioning to obtain new storage and restores the file data during Pod initialization.

```powershell
$verifiedBackup = Wait-Ch073Job 'backups.velero.io' $backup $backupUid
if ($verifiedBackup.spec.storageLocation -cne $bsl -or ($verifiedBackup.spec.includedNamespaces -join ',') -cne $src) {
    throw 'Unexpected backup location or scope'
}
if (!$verifiedBackup.status.expiration -or [DateTimeOffset]$verifiedBackup.status.expiration -le [DateTimeOffset]::UtcNow) {
    throw 'Missing expiry or expired backup'
}
$existing = kubectl --context $lab get namespace $dst --ignore-not-found -o name
if ($LASTEXITCODE -ne 0 -or $existing) { throw 'Target must be absent' }
$restoreRequest = @{
    apiVersion = 'velero.io/v1'
    kind = 'Restore'
    metadata = @{name=$restore; namespace=$vns}
    spec = @{
        backupName = $backup
        includedNamespaces = @($src)
        namespaceMapping = @{'ch073-source'='ch073-restore'}
    }
}
Confirm-Ch073Store
$restoreUid = $restoreRequest | ConvertTo-Json -Depth 8 | kubectl --context $lab -n $vns create -f '-' -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0) { throw 'Restore submission failed' }
$restoreResult = Wait-Ch073Job 'restores.velero.io' $restore $restoreUid
$restoreResult.status
$restorePodUid = Confirm-Ch073Volume 'podvolumerestores.velero.io' "velero.io/restore-name=$restore" $dst $restoreUid
kubectl --context $lab -n $dst wait '--for=condition=Ready' pod/file-demo '--timeout=300s'
if ($LASTEXITCODE -ne 0) { throw 'Inspect init container and volume restore events' }
```

### Prove storage independence and point-in-time content

```powershell
function Confirm-Ch073Mount($Namespace, $ExpectedUid) {
    $raw = kubectl --context $lab -n $Namespace get pod file-demo -o json
    if ($LASTEXITCODE -ne 0) { throw 'Cannot confirm Pod' }
    $pod = $raw | ConvertFrom-Json -ErrorAction Stop
    $ready = @($pod.status.conditions | Where-Object type -eq Ready)
    $vol = @($pod.spec.volumes | Where-Object name -eq data)
    $demo = @($pod.spec.containers | Where-Object name -eq demo)
    $mount = @($demo.volumeMounts | Where-Object mountPath -eq /data)
    if (!$ExpectedUid -or $pod.metadata.uid -cne $ExpectedUid -or $pod.metadata.deletionTimestamp -or
        $ready.Count -ne 1 -or $ready[0].status -ne 'True' -or $vol.Count -ne 1 -or
        $vol[0].persistentVolumeClaim.claimName -cne 'app-data' -or $demo.Count -ne 1 -or
        $mount.Count -ne 1 -or $mount[0].name -cne 'data') { throw 'Recheck Pod identity and mount' }
}
function Get-Ch073Volume([string]$Namespace) {
    $raw = kubectl --context $lab -n $Namespace get pvc app-data -o json
    if ($LASTEXITCODE -ne 0) { throw 'Cannot read claim' }
    $claim = $raw | ConvertFrom-Json
    if (!$claim.metadata.uid -or $claim.metadata.deletionTimestamp -or $claim.status.phase -ne 'Bound' -or !$claim.spec.volumeName) { throw 'Claim not bound' }
    $pvName = $claim.spec.volumeName
    $pvRaw = kubectl --context $lab get pv $pvName -o json
    if ($LASTEXITCODE -ne 0) { throw 'Cannot verify PV' }
    $pv = $pvRaw | ConvertFrom-Json
    if (!$pv.metadata.uid -or $pv.metadata.deletionTimestamp -or $pv.status.phase -ne 'Bound' -or
        $pv.spec.claimRef.namespace -cne $Namespace -or $pv.spec.claimRef.name -cne 'app-data' -or
        !$pv.spec.csi.driver -or !$pv.spec.csi.volumeHandle -or $pv.spec.claimRef.uid -ne $claim.metadata.uid) { throw 'Check CSI identity and binding' }
    return $pv
}
Confirm-Ch073Mount $src $sourcePodUid
Confirm-Ch073Mount $dst $restorePodUid
$original = Get-Ch073Volume $src
$recovered = Get-Ch073Volume $dst
if ($original.metadata.uid -eq $recovered.metadata.uid -or $original.spec.csi.volumeHandle -eq $recovered.spec.csi.volumeHandle) { throw 'Volume isolation failed' }
if ((Get-Ch073Digest $dst) -ne $expected) { throw 'Recovered marker mismatch' }
Confirm-Ch073Source
kubectl --context $lab -n $src exec file-demo -c demo '--' test -f '/data/after-backup'
if ($LASTEXITCODE -ne 0) { throw 'Source control missing' }
kubectl --context $lab -n $dst exec file-demo -c demo '--' test '!' -e '/data/after-backup'
if ($LASTEXITCODE -ne 0) { throw 'Unexpected later file or check failed' }
Confirm-Ch073Mount $src $sourcePodUid
Confirm-Ch073Mount $dst $restorePodUid
foreach ($entry in @(@{ns=$src; pv=$original}, @{ns=$dst; pv=$recovered})) {
    $current = Get-Ch073Volume $entry.ns
    if ($current.metadata.uid -cne $entry.pv.metadata.uid -or
        $current.spec.claimRef.uid -cne $entry.pv.spec.claimRef.uid -or
        $current.spec.csi.volumeHandle -cne $entry.pv.spec.csi.volumeHandle) { throw 'Binding changed during verification' }
}
```

Verify the CSI driver and backend allocation with the storage owner, especially for shared filesystems. A pass requires distinct backing storage, both completed volume operations, the matching pre-backup digest and the source-only later file. This proves recovery of the selected fixture on this cluster. It leaves database consistency and regional recovery untested.

## 11. Lab 9 — Inspect CSI snapshot and restore portability

This is an independent review of an existing CSI-protected workload. The FSB exercise disables snapshots. Run only the queries supported by your installation.

```powershell
kubectl --context $lab get volumesnapshots.snapshot.storage.k8s.io -A
kubectl --context $lab get volumesnapshotcontents.snapshot.storage.k8s.io
kubectl --context $lab get volumesnapshotclasses.snapshot.storage.k8s.io
kubectl --context $lab -n $vns get datauploads.velero.io
kubectl --context $lab -n $vns get datadownloads.velero.io
```

Match the snapshot to its bound content, provider handle, driver and class. For CSI data movement, match the Backup and Restore to the corresponding DataUpload and DataDownload operations. Verify both reached Completed and test access from the recovery environment. Temporary snapshot objects may no longer exist after a transfer. With Velero-managed CSI snapshots, backup deletion can remove the backing snapshot even with a Retain class policy. Check the lifecycle of the specific backup before relying on retention.

### Common portability blockers

- Snapshot exists only in the original account or region.
- StorageClass names or CSI drivers differ.
- Snapshot handles are provider-specific.
- Snapshot and PVC are in incompatible availability zones.
- KMS keys are inaccessible from the recovery environment.
- Snapshot content deletion policy removed the backing snapshot.
- Cloud quotas prevent provisioning restored disks.
- Volume attachment limits or topology prevent Pod scheduling.

**Expected:** document what can be restored in the same cluster, a different cluster in the same region, and a different region.

## 12. Lab 10 — Database-consistent backups and recovery

A filesystem or CSI snapshot of a running database may capture an inconsistent point unless the database/storage combination provides a supported consistency mechanism.

### PostgreSQL

Prefer a validated base backup plus WAL archiving/PITR strategy where required. A raw PVC snapshot without coordination is not equivalent to a PostgreSQL-native backup. Verify database startup, recovery completion and transaction consistency.

### MongoDB

Use supported replica-set/sharded backup mechanisms with appropriate oplog consistency. Validate collection/index integrity and application reads after restore.

### Elasticsearch / OpenSearch

Use the platform's supported snapshot repository API for index recovery. Do not copy live data directories as a replacement for repository snapshots.

### Redis

Check RDB/AOF persistence and recovery requirements. A cache-only Redis deployment may have different RPO from an authoritative Redis datastore.

### Kafka

Replication is not a standalone backup. Protect required messages, configurations, ACLs, schemas and consumer recovery metadata using an approved design.

**Expected:** backup strategy is selected according to datastore consistency and RPO, not merely the presence of a PVC.

## 13. Lab 11 — EKS and AKS storage integration review

| Concern | EKS | AKS |
|---|---|---|
| Block volumes | EBS CSI | Azure Disk CSI |
| Shared files | EFS CSI | Azure Files CSI |
| Object storage | S3 | Azure Blob |
| Cloud identity | IAM roles / Pod Identity or IRSA | Workload identity / managed identity |
| Encryption | KMS | Azure Key Vault / managed keys |
| Portability | Region/account/snapshot copy rules | Subscription/region/disk copy rules |
| Network dependencies | VPC endpoints, IAM, subnet | Private endpoints, RBAC, VNet |

Verify actual cloud provider plugins, backup credentials and version support. **Do not assume** EBS and Azure Disk snapshots are directly interchangeable or that cloud snapshots are automatically replicated across regions.

### Security checks

- Least-privilege backup writer and restore reader.
- Separate deletion permissions.
- Encryption in transit and at rest.
- Object retention/immutability.
- Protected recovery keys and break-glass access.
- Restore test in a separately authorized namespace/account.
- No credentials or snapshot contents in GitHub.

## 14. Lab 12 — Recovery incident tabletop

**Scenario:** a production namespace is deleted at 14:00 UTC. The latest Velero resource backup is 13:50 UTC. Its CSI snapshots are still in the source region, but the region is unavailable. A second backup from 12:00 UTC contains file-system data copied to offsite object storage.

### Required decisions

1. Declare incident and confirm business RPO/RTO.
2. Inventory resource backups versus recoverable volume data.
3. Determine the latest usable recovery point for each data source.
4. Identify cross-region storage, IAM and KMS prerequisites.
5. Decide whether to recover at 12:00 UTC or use database-native logs.
6. Calculate the resulting data-loss gap and escalate RPO breach.
7. Restore CRDs/operators/storage prerequisites before workloads.
8. Restore into an isolated target; validate data and application SLIs.
9. Obtain approval before DNS/traffic cutover.
10. Record actual recovery duration, data integrity and preventive actions.

### Worked decision

The 13:50 resource backup is ten minutes old but its regional disk snapshot is inaccessible. Assume the offsite copy contains a verified, consistent 12:00 data point. Exposure is 120 minutes. With a 30-minute RPO this misses the target by 90 minutes. If 12:00 is only a job timestamp, the data point remains unproven.

Check whether the 13:50 deployment version can safely read the older schema. Prefer a tested compatible build and data pair. Independent database logs may improve the recovery point only with a valid base, an intact log sequence and successful replay. Keep writes fenced until reconciliation is complete. If service is verified at 15:20, elapsed recovery is 80 minutes. A 60-minute RTO would be missed by 20 minutes.

## 15. Backup schedule, retention and recovery cost

### Example policy worksheet

```text
Workload:
Business owner:
RPO:
RTO:
Resource backup frequency:
Volume backup frequency:
Database-native backup/log cadence:
Retention:
Immutable copy:
Cross-region copy:
Encryption key owner:
Last restore drill:
Estimated storage/transfer cost:
Backup and restore service owner:
```

Velero schedules and TTLs govern backup lifecycle within the configured system, but cloud object-lock policies, snapshot retention, backup repository rules and legal holds must be evaluated separately.

### Worked storage estimate

Assume 100 GiB of initial stored data, 29 subsequent daily increments of 4 GiB of unique retained data and no reclamation during the window. Model 100 + 29 × 4 = 216 GiB per repository, or 432 GiB for two independent copies. At an illustrative $0.02 per GiB-month, holding that full amount for a month costs $8.64. Use measured average stored bytes for an actual bill. Add snapshot, API operation, retrieval, egress and drill costs separately. A daily schedule cannot by itself meet a 30-minute data loss objective.

### Monitoring signals

- Last successful backup age.
- Backup duration, warnings and errors.
- Failed or missing volume backups.
- Snapshot ReadyToUse state and orphaned snapshots.
- Repository capacity and object availability.
- Restore test age and restore duration.
- Database WAL/oplog coverage and PITR continuity.
- Unexpected backup deletions or permission changes.

## 16. Production troubleshooting matrix

| Symptom | Likely cause | Investigation |
|---|---|---|
| BackupStorageLocation unavailable | Credentials, network, bucket permissions | BSL status and controller logs |
| Backup Completed but PVC empty | Volume data excluded | Backup details, PodVolumeBackup, CSI |
| Snapshot stuck | CSI driver/snapshot controller issue | VolumeSnapshot conditions, CSI logs |
| File-system backup fails | Node agent, mount or repository issue | Node-agent logs and repository status |
| Restore partially failed | CRD missing, RBAC, conflicts | Restore warnings/errors |
| Restored PVC Pending | StorageClass, topology, quota | PVC Events, CSI, cloud volume |
| Pod Pending after restore | Affinity, taints, attach limits | Scheduler Events |
| Data checksum mismatch | Wrong backup, overwritten data | Source and restore evidence |
| DB cannot start | Inconsistent backup or missing logs | Datastore recovery logs |
| Cross-region restore blocked | Snapshot/KMS/identity constraints | Cloud permissions and snapshot copy |
| Backup deleted unexpectedly | TTL/retention/deletion policy | Backup and cloud audit logs |

## 17. Production runbook

### Detect

1. Confirm customer impact, missing resources and affected PVCs.
2. Freeze destructive cleanup and conflicting GitOps reconciliation.
3. Identify the latest **recoverable** resource and data backups.
4. Confirm RPO/RTO and ownership.

### Diagnose

1. Inspect Velero Backup, Restore, BSL and logs.
2. Identify the actual volume data path and snapshot/repository location.
3. Validate KMS keys, cloud identity, CSI and target StorageClass.
4. Assess database consistency and available transaction logs.
5. Confirm isolated recovery environment and resource quotas.

### Restore

1. Obtain change and data owner approval.
2. Recreate prerequisites: cluster, CRDs, CSI, storage and identities.
3. Restore resources and data into isolated target.
4. Validate PVC content, checksum, application health and dependencies.
5. Compare verified data exposure and elapsed service recovery with approved RPO and RTO. Fence the original writer before cutover. If new writes have started, reconcile them before failback.
6. Re-establish schedules, alerts and backup protection.

### Prevent

- Periodic restore drills with data integrity evidence.
- Backup coverage audits after new PVCs and operators are introduced.
- Offsite immutable copies and key recovery tests.
- Alerting on missing volume backups, not only backup-job failures.
- Standardized recovery runbooks with tested cloud portability.

## 18. Cleanup

Keep both claims until the operator has reviewed the evidence. Check ownership, running transfers, reclaim policies, snapshot retention and legal holds. These inventory commands make no changes.

```powershell
kubectl --context $lab -n $src get 'pods,pvc' -o wide
kubectl --context $lab -n $dst get 'pods,pvc' -o wide
kubectl --context $lab get pv -o 'custom-columns=NAME:.metadata.name,CLAIM:.spec.claimRef.name,NAMESPACE:.spec.claimRef.namespace,RECLAIM:.spec.persistentVolumeReclaimPolicy'
```

After approval, the staging owner can remove the two demo Pods, then the recovered claim and finally the source claim if no longer needed. Verify each binding before removal. A Delete reclaim policy may remove the backing disk. With Retain, track any residual storage and charges. Remove namespaces only after reviewing all remaining objects. Preserve backup and repository evidence under the approved policy. Do not manually delete shared repository objects.

## 19. Final acceptance checklist

- [ ] Source cluster and isolated staging context verified.
- [ ] Velero version, plugins, credentials and BSL inspected.
- [ ] CSI snapshot and file-system backup mechanisms identified.
- [ ] PVC inventory and data consistency requirements recorded.
- [ ] Disposable application deployed and checksum captured.
- [ ] Scoped backup created and resource coverage inspected.
- [ ] Actual volume byte protection positively confirmed.
- [ ] Namespace-remapped restore executed or marked not run.
- [ ] Restored PVC Bound and checksum verified.
- [ ] Cloud region, topology, identity and encryption portability reviewed.
- [ ] Database-native recovery and PITR requirements assessed.
- [ ] Incident tabletop and RPO/RTO evidence completed.
- [ ] Cleanup reviewed for PV reclaim and snapshot retention.
- [ ] Independent technical review and runtime validation completed before marking Lab Validated.

**Status:** Draft — documentation reviewed, full runtime validation and independent review pending.

## 20. References

- [Velero 1.18 Backup API](https://velero.io/docs/v1.18/api-types/backup/)
- [Velero 1.18 Restore API](https://velero.io/docs/v1.18/api-types/restore/)
- [Restore behavior and conflict handling](https://velero.io/docs/v1.18/restore-reference/)
- [CSI snapshot support and lifecycle](https://velero.io/docs/v1.18/csi/)
- [Velero Backup Reference](https://velero.io/docs/v1.18/backup-reference/)
- [Velero File System Backup](https://velero.io/docs/v1.18/file-system-backup/)
- [Velero CSI Snapshot Data Movement](https://velero.io/docs/v1.18/csi-snapshot-data-movement/)
- [Kubernetes Volume Snapshots](https://kubernetes.io/docs/concepts/storage/volume-snapshots/)
- [Kubernetes Persistent Volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Kubernetes Storage Classes](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [Amazon EKS Storage](https://docs.aws.amazon.com/eks/latest/userguide/storage.html)
- [Azure AKS Storage](https://learn.microsoft.com/en-us/azure/aks/concepts-storage)

---

[← Previous · 072](072-etcd-backup-and-restore.md) · [Chapter index](../README.md) · [Next · Chapter 074 — Cross-Cluster Restore and Disaster Recovery →](074-cross-cluster-restore-and-disaster-recovery.md)
