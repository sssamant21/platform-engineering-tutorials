# Chapter 034 — Volume Expansion, Snapshots and Storage Lifecycle

**Track:** Kubernetes Administration · **Part 07 — Kubernetes Storage**  
**Status:** Draft — documentation and offline checks complete, live validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, platform engineers  
**Prerequisites:** Chapters 031–033; kubectl, PowerShell 7.3+ on Windows, disposable cluster, compatible CSI driver and StorageClass; snapshot controller/CRDs and CSI snapshotter for snapshot labs

## 1. Production scenario

A PostgreSQL data volume is at 90% capacity. An operator expands its PVC, but filesystem free space does not change immediately. Another team needs a point-in-time copy before a migration, but the cluster has no snapshot CRDs. Later, a cleanup removes a claim whose PV has a Delete reclaim policy.

This chapter teaches safe storage lifecycle management with measurable checkpoints, supported-driver checks, backup awareness and recovery validation.

### Learning outcomes

1. Explain capacity request, PV capacity and filesystem free space.
2. Identify expansion prerequisites and controller/node filesystem resize stages.
3. Perform safe PVC growth and verify application-visible capacity.
4. Understand VolumeSnapshotClass, VolumeSnapshot and VolumeSnapshotContent.
5. Restore a new PVC from a ready snapshot where supported.
6. Distinguish snapshots, backups, clones, and application-consistent recovery.
7. Diagnose stuck expansion, snapshot and deletion operations using seven labs.

## 2. Lifecycle architecture

Three operations can start with the same bound claim. Each has a different success criterion.

```mermaid
flowchart TD
  A[Source PVC] --> B[Increase requested capacity]
  B --> C[CSI expansion and filesystem growth]
  A --> D[VolumeSnapshot]
  D --> E[Bound VolumeSnapshotContent]
  E --> F[Backend snapshot]
  D -. dataSource .-> G[New restore PVC]
  G --> H[Separate volume and reader]
  A --> I[Delete source claim]
  I --> J[PV reclaim policy]
```

Expansion changes the existing volume. Snapshot creation records a recovery point. Restoring provisions a separate volume from that point. Deleting the source is never a restore step.

CSI volume snapshots require the snapshot CRDs and controller, the driver's snapshot capability and appropriate VolumeSnapshotClass. Merely seeing a CSI driver installed is insufficient. Volume expansion requires `allowVolumeExpansion: true`, driver support and a suitable filesystem; allocated capacity cannot be shrunk through the PVC API.

## 3. Core concepts

| Concept | Purpose | Operational caution |
|---|---|---|
| PVC `requests.storage` | Desired provisioned capacity | Not equal to filesystem free bytes |
| PVC `status.capacity.storage` | Capacity reported for the bound claim | Compare with the application mount |
| PV `spec.capacity.storage` | Capacity represented by bound PV | May update before filesystem expansion |
| StorageClass `allowVolumeExpansion` | Permits claim expansion | Driver may still impose limitations |
| VolumeSnapshotClass | CSI snapshot driver and deletion policy | Cluster-scoped; snapshot-specific |
| VolumeSnapshot | Namespaced request for a snapshot | Must reach `readyToUse: true` |
| VolumeSnapshotContent | Cluster-scoped snapshot binding | May reference backend snapshot asset |
| PVC `dataSource` | Restore from compatible snapshot | New PVC, not overwrite of existing PVC |
| PV `spec.persistentVolumeReclaimPolicy` | Backend behavior after PVC deletion | Delete may destroy data; Retain requires manual recovery |

A CSI clone uses a PVC as its data source. A snapshot restore uses a VolumeSnapshot. Both create a new PVC. A backup strategy also needs protected retention, recovery credentials, independent failure domains and a tested restore process.

A snapshot is not necessarily a backup. Snapshots may share the same account, region, storage backend or failure domain. Crash-consistent snapshots are not automatically application-consistent; coordinate database checkpoints, write quiescing, or backup tooling as required.

## 4. Prerequisites and safe boundaries

Use a dedicated disposable cluster with an existing native CSI class that supports 1Gi ReadWriteOnce filesystem claims. Budget for the expanded source, a second volume, a snapshot and possible retained assets. Confirm driver versions, provider minimums, quota and disposal ownership before creating resources. A default kind local-path class does not establish CSI capabilities.

Lab 2 requires documented online expansion. Labs 4–6 require mounted-volume snapshots, restore support, the v1 snapshot APIs and a matching snapshot class. A skipped expansion does not prevent a supported snapshot exercise on the unexpanded volume. Never proceed during an unresolved resize.

Run the blocks in order from one PowerShell session. Supply a dedicated kubeconfig containing only the approved lab context. Compare the endpoint and kube-system namespace UID against your lab inventory before continuing. Stop on an unexpected result.

```powershell
$labConfig = (Resolve-Path -LiteralPath (Read-Host 'Lab kubeconfig path') -ErrorAction Stop).Path
$ctx = Read-Host 'Exact disposable cluster context'
$contexts = @(kubectl --kubeconfig $labConfig config get-contexts -o name)
if ($LASTEXITCODE -ne 0 -or !$ctx -or $contexts.Count -ne 1 -or $contexts[0] -cne $ctx) {
    throw 'Check dedicated kubeconfig and context'
}
function Invoke-Ch034Kubectl {
    & kubectl --kubeconfig $labConfig --context $ctx @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
Invoke-Ch034Kubectl cluster-info
Invoke-Ch034Kubectl version
Invoke-Ch034Kubectl get nodes -o wide
$clusterUid = Invoke-Ch034Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
Write-Host "Cluster UID $clusterUid"
Invoke-Ch034Kubectl get storageclasses
Invoke-Ch034Kubectl get csidrivers
Invoke-Ch034Kubectl get csinodes
```

Choose an isolated class with no existing PVs. This control reduces the risk of binding a pre-existing volume. Keep the same PowerShell session for all exercises.

```powershell
$sc = Read-Host 'Approved lab StorageClass'
if ($sc -notmatch '^[a-z0-9][a-z0-9.-]*$') { throw 'Invalid choice' }
$class = Invoke-Ch034Kubectl get storageclass $sc -o json | ConvertFrom-Json
$driver = $class.provisioner
$mode = $class.volumeBindingMode
Invoke-Ch034Kubectl get storageclass $sc -o yaml
Invoke-Ch034Kubectl get csidriver $driver -o yaml
Invoke-Ch034Kubectl get csinodes -o wide
if ($mode -notin 'Immediate','WaitForFirstConsumer' -or $class.reclaimPolicy -notin 'Delete','Retain') {
    throw 'Review class defaults and effective settings'
}
$inventory = (Invoke-Ch034Kubectl get pv -o json | ConvertFrom-Json).items
$priorIds = @($inventory | ForEach-Object { $_.metadata.uid })
if ($inventory | Where-Object { $_.spec.storageClassName -eq $sc }) {
    throw 'Use an isolated class without existing volumes'
}
$folder = New-Item -ItemType Directory -Path .\k8s-ch034 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$lab = Invoke-Ch034Kubectl create namespace ch034 -o json | ConvertFrom-Json
$nsUid = $lab.metadata.uid
function Assert-Ch034Lab {
    $current = Invoke-Ch034Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
    $ns = Invoke-Ch034Kubectl get namespace ch034 -o jsonpath='{.metadata.uid}'
    $currentClass = Invoke-Ch034Kubectl get storageclass $sc -o jsonpath='{.metadata.uid}'
    if (!$nsUid -or $ns -ne $nsUid -or $current -ne $clusterUid -or $currentClass -ne $class.metadata.uid) {
        throw 'Lab identity changed'
    }
}
Assert-Ch034Lab
$snapUid = $null
$restoreUid = $null
$apiList = @(Invoke-Ch034Kubectl api-resources --api-group=snapshot.storage.k8s.io -o name)
$apiList
```

Discovery lists API resources. If incomplete, check the context, permissions, served versions and CRDs before concluding that snapshots are unavailable. Even successful discovery cannot prove that a controller is reconciling requests.

## 5. Lab 1 — Establish volume identity and a capacity baseline

Set the class explicitly. The double-quoted here-string inserts the verified class name. Quoting the value in YAML also preserves class names that resemble booleans or numbers.

```powershell
@"
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: source-data
  namespace: ch034
spec:
  accessModes: [ReadWriteOnce]
  volumeMode: Filesystem
  storageClassName: "$sc"
  resources:
    requests:
      storage: 1Gi
"@ | Set-Content -Encoding ascii .\ch034-pvc.yaml
Assert-Ch034Lab
Invoke-Ch034Kubectl create --dry-run=server -f .\ch034-pvc.yaml
$claim = Invoke-Ch034Kubectl create -f .\ch034-pvc.yaml -o json | ConvertFrom-Json
$claimUid = $claim.metadata.uid
if (!$claimUid -or $claim.spec.storageClassName -ne $sc) { throw 'Inspect admitted claim' }
if ($mode -eq 'Immediate') {
    Invoke-Ch034Kubectl -n ch034 wait '--for=jsonpath={.status.phase}=Bound' pvc/source-data --timeout=300s
}
Invoke-Ch034Kubectl -n ch034 get pvc source-data -o wide
Invoke-Ch034Kubectl -n ch034 describe pvc source-data
```

With Immediate, investigate provisioning events if binding times out. With WaitForFirstConsumer, a Pending claim without a consumer is expected. Continue to the consumer step instead of waiting for binding. A server dry run checks API admission only. It does not contact the storage backend to provision a disk.

Start a sleeping Pod. Do not write until you have checked the binding, the driver and the volume identity.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: writer
  namespace: ch034
spec:
  containers:
    - name: writer
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 36000"]
      volumeMounts:
        - name: data
          mountPath: /data
  volumes:
    - name: data
      persistentVolumeClaim:
        claimName: source-data
'@ | Set-Content -Encoding ascii .\ch034-consumer.yaml
Assert-Ch034Lab
$writer = Invoke-Ch034Kubectl create -f .\ch034-consumer.yaml -o json | ConvertFrom-Json
$writerUid = $writer.metadata.uid
Invoke-Ch034Kubectl -n ch034 wait '--for=jsonpath={.status.phase}=Bound' pvc/source-data --timeout=300s
$pvName = Invoke-Ch034Kubectl -n ch034 get pvc source-data -o jsonpath='{.spec.volumeName}'
if (!$pvName) { throw 'Missing PV' }
$pv = Invoke-Ch034Kubectl get pv $pvName -o json | ConvertFrom-Json
$pvUid = $pv.metadata.uid
$handle = $pv.spec.csi.volumeHandle
$policy = $pv.spec.persistentVolumeReclaimPolicy
function Assert-Ch034Volume {
    Assert-Ch034Lab
    $c = Invoke-Ch034Kubectl -n ch034 get pvc source-data -o json | ConvertFrom-Json
    $v = Invoke-Ch034Kubectl get pv $pvName -o json | ConvertFrom-Json
    if (!$pvUid -or !$handle -or $priorIds -contains $pvUid -or
        $c.metadata.uid -ne $claimUid -or $c.spec.volumeName -ne $pvName -or
        $c.metadata.deletionTimestamp -or $v.metadata.deletionTimestamp -or
        $c.spec.storageClassName -cne $sc -or $c.spec.volumeMode -ne 'Filesystem' -or
        $v.spec.volumeMode -ne 'Filesystem' -or $c.status.phase -ne 'Bound' -or $v.status.phase -ne 'Bound' -or
        $v.metadata.uid -ne $pvUid -or $v.spec.claimRef.uid -ne $claimUid -or
        $v.spec.claimRef.namespace -ne 'ch034' -or $v.spec.claimRef.name -ne 'source-data' -or
        $v.spec.storageClassName -ne $sc -or $v.spec.csi.driver -ne $driver -or
        $v.spec.csi.volumeHandle -cne $handle -or $policy -ne $class.reclaimPolicy -or
        $v.spec.persistentVolumeReclaimPolicy -ne $policy) { throw 'Unexpected storage identity or policy' }
}
function Assert-Ch034Writer {
    Assert-Ch034Volume
    $w = Invoke-Ch034Kubectl -n ch034 get pod writer -o json | ConvertFrom-Json
    $dataVolume = @($w.spec.volumes | Where-Object name -eq data)
    $dataMount = @($w.spec.containers[0].volumeMounts | Where-Object mountPath -eq /data)
    if (!$writerUid -or $w.metadata.uid -ne $writerUid -or $dataVolume.Count -ne 1 -or
        $dataMount.Count -ne 1 -or $dataMount[0].name -ne 'data' -or
        $dataVolume[0].persistentVolumeClaim.claimName -ne 'source-data') { throw 'Unexpected writer' }
}
Assert-Ch034Volume
Invoke-Ch034Kubectl -n ch034 describe pvc source-data
Invoke-Ch034Kubectl get pv $pvName -o yaml
Invoke-Ch034Kubectl -n ch034 wait --for=condition=Ready pod/writer --timeout=300s
Assert-Ch034Writer
```

Correlate the new PV UID and CSI handle with a successful provisioning event or provider creation record for this claim. A CSI source alone can also describe a static PV. Stop if origin or ownership is uncertain. Redact backend identifiers before sharing evidence.

```powershell
Assert-Ch034Writer
$token = [guid]::NewGuid().ToString()
Invoke-Ch034Kubectl -n ch034 exec writer '--' sh -ec 'set -C; echo "$1" > /data/probe.txt; sync' writer $token
function Test-Ch034Marker {
    $value = Invoke-Ch034Kubectl -n ch034 exec writer '--' cat /data/probe.txt
    if (!$token -or @($value).Count -ne 1 -or [string]$value -cne $token) { throw 'Marker mismatch' }
    Invoke-Ch034Kubectl -n ch034 exec writer '--' df -Pk /data | Out-Host
}
Test-Ch034Marker
```

Record the filesystem block count before expansion. A successful read establishes access to the mounted path. It does not test crash recovery or database consistency.

Measure total filesystem blocks separately from available space. A growing workload can consume new free space before the next sample.

```powershell
function Get-Ch034Blocks {
    $lines = @(Invoke-Ch034Kubectl -n ch034 exec writer '--' df -Pk /data)
    $columns = $lines[-1].Trim() -split '\s+'
    if ($columns.Count -ne 6 -or $columns[-1] -ne '/data' -or $columns[1] -notmatch '^\d+$') {
        throw 'Inspect filesystem mount and df format'
    }
    return [int64]$columns[1]
}
$beforeBlocks = Get-Ch034Blocks
Write-Host "Baseline 1024-byte blocks $beforeBlocks"
```

## 6. Lab 2 — Expand the mounted filesystem

For a directory-backed test volume, confirm that the driver can grow an independent filesystem. In the isolated lab the claim reached 2Gi while the mount still showed 6,291,456 KiB. That result leaves filesystem growth unverified. Keep the block-count check and use a suitable backend for this exercise.

Run this exercise only for a driver and filesystem documented to support **online** expansion from 1Gi to 2Gi, with approved cost and quota. If offline expansion is required, record Skipped and follow the provider's maintenance procedure separately. Do not run this patch on an offline-only driver. A class flag alone does not guarantee success.

```powershell
Assert-Ch034Writer
$liveClass = Invoke-Ch034Kubectl get storageclass $sc -o json | ConvertFrom-Json
$current = Invoke-Ch034Kubectl -n ch034 get pvc source-data -o json | ConvertFrom-Json
$currentPv = Invoke-Ch034Kubectl get pv $pvName -o json | ConvertFrom-Json
if (!$current.metadata.resourceVersion -or $current.metadata.uid -cne $claimUid -or
    $current.spec.volumeName -cne $pvName -or $currentPv.metadata.uid -cne $pvUid -or
    $currentPv.spec.claimRef.uid -cne $claimUid -or $current.metadata.deletionTimestamp -or
    $currentPv.metadata.deletionTimestamp -or $liveClass.metadata.uid -cne $class.metadata.uid) {
    throw 'Recheck the original claim, volume and class before expansion'
}
if ($liveClass.allowVolumeExpansion -ne $true -or $current.spec.resources.requests.storage -cne '1Gi' -or
    $current.status.capacity.storage -cne '1Gi' -or $currentPv.spec.capacity.storage -cne '1Gi') {
    throw 'Skip this fixed-size exercise for a different capacity or unsupported class'
}
Test-Ch034Marker
$ops = @(
    @{op='test'; path='/metadata/uid'; value=$claimUid}
    @{op='test'; path='/metadata/resourceVersion'; value=$current.metadata.resourceVersion}
    @{op='test'; path='/spec/resources/requests/storage'; value='1Gi'}
    @{op='replace'; path='/spec/resources/requests/storage'; value='2Gi'}
)
$ops | ConvertTo-Json | Set-Content -Encoding ascii .\resize.json
Invoke-Ch034Kubectl -n ch034 patch pvc source-data --type=json --patch-file .\resize.json
Invoke-Ch034Kubectl -n ch034 wait '--for=jsonpath={.status.capacity.storage}=2Gi' pvc/source-data --timeout=300s
Assert-Ch034Writer
Invoke-Ch034Kubectl -n ch034 describe pvc source-data
Invoke-Ch034Kubectl get pv $pvName -o wide
Test-Ch034Marker
$expanded = Invoke-Ch034Kubectl get pv $pvName -o json | ConvertFrom-Json
if ($expanded.metadata.uid -cne $pvUid -or $expanded.spec.claimRef.uid -cne $claimUid -or
    $expanded.metadata.deletionTimestamp -or $expanded.spec.capacity.storage -cne '2Gi') {
    throw 'Verify actual PV capacity and identity before accepting the fixed-size test'
}
$afterBlocks = Get-Ch034Blocks
if ($afterBlocks -le $beforeBlocks) { throw 'Filesystem growth not observed' }
Write-Host "Total blocks grew from $beforeBlocks to $afterBlocks"
```

A resourceVersion test can fail even on a status update. Re-read the claim and repeat the preflight before retrying. If the request already changed, inspect progress instead of resubmitting. A provider can round capacity. Record the actual quantities separately if they differ from this exact 2Gi exercise.

Compare the requested size, PV capacity, PVC status, conditions and the total block count from both filesystem readings. Require growth and an unchanged marker. Filesystem overhead means usable space can be below nominal capacity. If the provider rounds capacity, inspect the actual quantities before classifying a timeout. The fixed wait checks exactly 2Gi.

A timeout does not cancel a resize. Inspect events, resizer logs, quota and node-side filesystem progress. Never edit PV capacity to simulate completion. Kubernetes does not support shrinking an allocated volume. Where supported, a failed expansion request can be retried with a smaller target that still exceeds the current capacity. This is distinct from undoing a successful expansion.

## 7. Lab 3 — Diagnose incomplete expansion

Inspect conditions and capacity:

```powershell
Invoke-Ch034Kubectl -n ch034 get pvc source-data -o jsonpath='{.spec.resources.requests.storage}'
Invoke-Ch034Kubectl -n ch034 get pvc source-data -o jsonpath='{.status.capacity.storage}'
Invoke-Ch034Kubectl -n ch034 describe pvc source-data
Invoke-Ch034Kubectl -n ch034 describe pod writer
Invoke-Ch034Kubectl -n ch034 get events --sort-by=.metadata.creationTimestamp
Invoke-Ch034Kubectl get volumeattachments
```

**Exercise.** Suppose the PVC request and PV both show 2Gi but the mounted filesystem still reports its original block count. Which layer would you check next?

Inspect PVC conditions such as `FileSystemResizePending`, node events, the CSI node plugin and the actual mount path. If the PV itself is still 1Gi, investigate controller expansion and provider quota first. Record the observed state before taking action.

1. Check whether StorageClass expansion is enabled.
2. Confirm CSI controller/external-resizer support and health.
3. Inspect storage quota and backend volume resize status.
4. Determine whether filesystem expansion needs node-side action.
5. Confirm Pod/node remount requirements from the driver's documentation.
6. Validate application-visible free space, not only API capacity.

Do not delete and recreate a production PVC to fix a resize condition. Some recovery paths require correcting an invalid requested size according to the Kubernetes recovery procedure; do not assume a generic rollback is available.

## 8. Lab 4 — Verify snapshot support and capture a recovery point

Run Labs 4–6 only if discovery lists VolumeSnapshot, VolumeSnapshotContent and VolumeSnapshotClass, and the controller, CSI snapshotter and backend support this operation. Check the controller or managed add-on health. In an unsupported environment, record the missing prerequisite and continue to Lab 7 without these commands.

```powershell
Assert-Ch034Writer
Test-Ch034Marker
Invoke-Ch034Kubectl get volumesnapshotclasses.snapshot.storage.k8s.io
$snapClass = Read-Host 'Approved snapshot class for the source driver'
if ($snapClass -cnotmatch '^[a-z0-9][a-z0-9.-]*$') { throw 'Invalid class name' }
$vsClass = Invoke-Ch034Kubectl get volumesnapshotclass $snapClass -o json | ConvertFrom-Json
if ($vsClass.driver -cne $driver -or $vsClass.deletionPolicy -notin 'Retain','Delete') {
    throw 'Review driver and deletion policy'
}
Write-Host "Driver=$driver snapshot policy=$($vsClass.deletionPolicy)"
Invoke-Ch034Kubectl -n ch034 exec writer '--' sh -ec 'test ! -e /data/later.txt; sync'
```

The lab writer sleeps between commands. Flush the marker and keep writes stopped through snapshot readiness. For a real database, use an engine-supported backup or quiesce procedure with a defined recovery point. A filesystem sync cannot coordinate transactions across data files, logs and multiple volumes.

```powershell
@"
apiVersion: snapshot.storage.k8s.io/v1
kind: VolumeSnapshot
metadata:
  name: source-snapshot
  namespace: ch034
spec:
  volumeSnapshotClassName: "$snapClass"
  source:
    persistentVolumeClaimName: source-data
"@ | Set-Content -Encoding ascii .\snapshot.yaml -ErrorAction Stop
Assert-Ch034Writer
$created = Invoke-Ch034Kubectl create -f .\snapshot.yaml -o json | ConvertFrom-Json
$snapUid = $created.metadata.uid
Invoke-Ch034Kubectl -n ch034 wait '--for=jsonpath={.status.readyToUse}=true' volumesnapshot/source-snapshot --timeout=600s
$snapshot = Invoke-Ch034Kubectl -n ch034 get volumesnapshot source-snapshot -o json | ConvertFrom-Json
$contentName = $snapshot.status.boundVolumeSnapshotContentName
if (!$contentName) { throw 'Missing snapshot content binding' }
$content = Invoke-Ch034Kubectl get volumesnapshotcontent $contentName -o json | ConvertFrom-Json
$contentUid = $content.metadata.uid
$snapshotHandle = $content.status.snapshotHandle
$snapPolicy = $content.spec.deletionPolicy
function Assert-Ch034Snapshot {
    Assert-Ch034Volume
    $s = Invoke-Ch034Kubectl -n ch034 get volumesnapshot source-snapshot -o json | ConvertFrom-Json
    $v = Invoke-Ch034Kubectl get volumesnapshotcontent $contentName -o json | ConvertFrom-Json
    $ref = $v.spec.volumeSnapshotRef
    if (!$snapUid -or !$contentUid -or $s.metadata.uid -ne $snapUid -or
        $s.metadata.deletionTimestamp -or $s.status.readyToUse -ne $true -or $s.status.error -or
        $s.spec.source.persistentVolumeClaimName -ne 'source-data' -or
        $s.spec.volumeSnapshotClassName -ne $snapClass -or $s.status.boundVolumeSnapshotContentName -ne $contentName -or
        $v.metadata.deletionTimestamp -or $v.metadata.uid -ne $contentUid -or
        $v.status.readyToUse -ne $true -or $v.status.error -or !$v.status.snapshotHandle -or
        !$snapshotHandle -or $v.status.snapshotHandle -cne $snapshotHandle -or
        $v.spec.volumeSnapshotClassName -cne $snapClass -or
        $ref.uid -ne $snapUid -or
        $ref.name -ne 'source-snapshot' -or $ref.namespace -ne 'ch034' -or
        $v.spec.driver -cne $driver -or $v.spec.source.volumeHandle -cne $handle -or
        $v.spec.deletionPolicy -ne $snapPolicy -or $snapPolicy -ne $vsClass.deletionPolicy) {
        throw 'Unverified snapshot identity, readiness or policy'
    }
}
Assert-Ch034Snapshot
Invoke-Ch034Kubectl -n ch034 describe volumesnapshot source-snapshot
```

Ready means the storage system reports a usable snapshot. The restore test establishes whether it contains the expected data. After readiness, deliberately change the source only.

```powershell
Assert-Ch034Writer
Assert-Ch034Snapshot
$later = [guid]::NewGuid().ToString()
Invoke-Ch034Kubectl -n ch034 exec writer '--' sh -ec 'set -C; echo "$1" > /data/later.txt; sync' writer $later
$observed = Invoke-Ch034Kubectl -n ch034 exec writer '--' cat /data/later.txt
if (@($observed).Count -ne 1 -or [string]$observed -cne $later) { throw 'Later source write failed' }
```

## 9. Lab 5 — Restore and verify the point in time

Read the minimum from the namespaced snapshot's `status.restoreSize`. The example uses that exact quantity. Verify it is positive, approved and meets the driver's allocation rules. If missing, zero or incompatible, stop and obtain a supported size from the provider. Do not guess using the original expansion target.

```powershell
Assert-Ch034Snapshot
$restoreSize = $snapshot.status.restoreSize
if (!$restoreSize -or $restoreSize -cnotmatch '^[1-9][0-9]*(Ki|Mi|Gi|Ti|Pi|Ei)?$') {
    throw 'Review the reported restore quantity with the provider'
}
Write-Host "Review restore size $restoreSize for class $sc"
Invoke-Ch034Kubectl get pv -o wide
```

Require an isolated class with no other candidate PVs. Use a new claim in the snapshot's namespace and the same CSI driver and filesystem mode. Create its reader before waiting for Bound so delayed binding can proceed.

```powershell
@"
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: restored-data
  namespace: ch034
spec:
  storageClassName: "$sc"
  volumeMode: Filesystem
  accessModes: [ReadWriteOnce]
  resources:
    requests:
      storage: "$restoreSize"
  dataSource:
    name: source-snapshot
    kind: VolumeSnapshot
    apiGroup: snapshot.storage.k8s.io
"@ | Set-Content -Encoding ascii .\restore.yaml -ErrorAction Stop
@'
apiVersion: v1
kind: Pod
metadata:
  name: restore-reader
  namespace: ch034
spec:
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 36000"]
      volumeMounts:
        - name: data
          mountPath: /data
          readOnly: true
  volumes:
    - name: data
      persistentVolumeClaim:
        claimName: restored-data
'@ | Set-Content -Encoding ascii .\reader.yaml -ErrorAction Stop
Assert-Ch034Snapshot
$beforeRestore = (Invoke-Ch034Kubectl get pv -o json | ConvertFrom-Json).items
if ($beforeRestore | Where-Object { $_.spec.storageClassName -eq $sc -and $_.status.phase -ne 'Bound' }) {
    throw 'Inspect existing PVs before requesting a fresh restore'
}
$beforeRestoreIds = @($beforeRestore | ForEach-Object { $_.metadata.uid })
Assert-Ch034Snapshot
$liveSnapshot = Invoke-Ch034Kubectl -n ch034 get volumesnapshot source-snapshot -o json | ConvertFrom-Json
if ($liveSnapshot.metadata.uid -cne $snapUid -or $liveSnapshot.status.restoreSize -cne $restoreSize -or
    $liveSnapshot.metadata.deletionTimestamp -or $liveSnapshot.status.readyToUse -ne $true) { throw 'Snapshot changed' }
$restored = Invoke-Ch034Kubectl create -f .\restore.yaml -o json | ConvertFrom-Json
$restoreUid = $restored.metadata.uid
$reader = Invoke-Ch034Kubectl create -f .\reader.yaml -o json | ConvertFrom-Json
$readerUid = $reader.metadata.uid
Invoke-Ch034Kubectl -n ch034 wait '--for=jsonpath={.status.phase}=Bound' pvc/restored-data --timeout=600s
$restorePv = Invoke-Ch034Kubectl -n ch034 get pvc restored-data -o jsonpath='{.spec.volumeName}'
if (!$restorePv -or $restorePv -eq $pvName) { throw 'Expected a separate PV' }
$rv = Invoke-Ch034Kubectl get pv $restorePv -o json | ConvertFrom-Json
$restorePolicy = $rv.spec.persistentVolumeReclaimPolicy
function Assert-Ch034Restore {
    Assert-Ch034Snapshot
    $c = Invoke-Ch034Kubectl -n ch034 get pvc restored-data -o json | ConvertFrom-Json
    $v = Invoke-Ch034Kubectl get pv $restorePv -o json | ConvertFrom-Json
    if ($c.metadata.deletionTimestamp -or $v.metadata.deletionTimestamp -or
        !$v.metadata.uid -or $beforeRestoreIds -contains $v.metadata.uid -or
        $v.spec.claimRef.namespace -ne 'ch034' -or $v.spec.claimRef.name -ne 'restored-data' -or
        $v.spec.volumeMode -ne 'Filesystem' -or $v.spec.storageClassName -ne $sc -or
        !$restoreUid -or $restoreUid -eq $claimUid -or $c.metadata.uid -ne $restoreUid -or
        $c.spec.volumeMode -ne 'Filesystem' -or $c.spec.dataSource.name -ne 'source-snapshot' -or $c.spec.dataSource.kind -ne 'VolumeSnapshot' -or
        $c.spec.dataSource.apiGroup -ne 'snapshot.storage.k8s.io' -or $c.spec.storageClassName -ne $sc -or
        $c.status.phase -ne 'Bound' -or $c.spec.volumeName -ne $restorePv -or
        $v.metadata.uid -ne $rv.metadata.uid -or $v.spec.claimRef.uid -ne $restoreUid -or
        $v.spec.csi.driver -cne $driver -or $v.status.phase -ne 'Bound' -or !$v.spec.csi.volumeHandle -or
        $v.spec.csi.volumeHandle -ceq $handle -or $v.spec.csi.volumeHandle -cne $rv.spec.csi.volumeHandle -or
        $restorePolicy -ne $class.reclaimPolicy -or
        $v.spec.persistentVolumeReclaimPolicy -ne $restorePolicy -or $restorePolicy -notin 'Delete','Retain') {
        throw 'Check restored volume and source mapping'
    }
}
Assert-Ch034Restore
Invoke-Ch034Kubectl -n ch034 wait --for=condition=Ready pod/restore-reader --timeout=300s
$rp = Invoke-Ch034Kubectl -n ch034 get pod restore-reader -o json | ConvertFrom-Json
$readerMount = @($rp.spec.containers[0].volumeMounts | Where-Object mountPath -eq /data)
$readerVolume = @($rp.spec.volumes | Where-Object name -eq data)
if ($rp.metadata.deletionTimestamp -or !$readerUid -or $rp.metadata.uid -ne $readerUid -or $readerMount.Count -ne 1 -or
    $readerMount[0].name -ne 'data' -or $readerMount[0].readOnly -ne $true -or
    $readerVolume.Count -ne 1 -or $readerVolume[0].persistentVolumeClaim.claimName -ne 'restored-data') { throw 'Unexpected reader' }
$copy = Invoke-Ch034Kubectl -n ch034 exec restore-reader '--' cat /data/probe.txt
if (!$token -or @($copy).Count -ne 1 -or [string]$copy -cne $token) { throw 'Original marker did not restore' }
Invoke-Ch034Kubectl -n ch034 exec restore-reader '--' sh -ec 'test ! -e /data/later.txt'
Assert-Ch034Writer
Test-Ch034Marker
$live = Invoke-Ch034Kubectl -n ch034 exec writer '--' cat /data/later.txt
if (!$later -or @($live).Count -ne 1 -or [string]$live -cne $later) { throw 'Missing later source marker' }
```

| File | Source after capture | Restored filesystem |
|---|---|---|
| probe.txt | Original token | Same original token |
| later.txt | Later token | Absent |

If both files appear on the restore, check the mounted claim, backend handle and timing before accepting recovery. A missing original marker also fails the test. Database recovery needs further checks such as startup in isolation, log replay and application consistency validation.

## 10. Lab 6 — Diagnose snapshot problems and inspect deletion policy

```powershell
Invoke-Ch034Kubectl -n ch034 describe volumesnapshot source-snapshot
Invoke-Ch034Kubectl -n ch034 get events --sort-by=.metadata.creationTimestamp
if ($contentName) {
    Invoke-Ch034Kubectl get volumesnapshotcontent $contentName -o yaml
}
```

If Lab 4 timed out, use this read-only diagnostic block before proceeding. A timeout does not cancel the operation. Check the namespaced status for errors and the latest bound content name. Without a binding, inspect the snapshot controller, class and source claim. With a binding, compare the content reference and source handle, then check CSI snapshotter logs, permissions, quota and backend status. Redact handles and sensitive event details.

Deleting a VolumeSnapshot triggers the bound content's `spec.deletionPolicy`. Delete requests removal of both content and storage snapshot. Retain keeps both for manual management. The two PV reclaim policies are independent. For example, deleting a restored PVC with Delete can remove the restored volume while a retained snapshot continues accruing charges.

## 11. Lab 7 — Storage incident acceptance exercise

A database is nearly full, a resize is pending and a migration is planned. An operator proposes deleting the PVC to release space. Prepare a decision using this evidence.

```powershell
Assert-Ch034Writer
Invoke-Ch034Kubectl -n ch034 get 'pod,pvc' -o wide
Invoke-Ch034Kubectl -n ch034 describe pvc source-data
Invoke-Ch034Kubectl get pv $pvName -o wide
Invoke-Ch034Kubectl -n ch034 exec writer '--' df -Pk /data
Invoke-Ch034Kubectl -n ch034 get events --sort-by=.metadata.creationTimestamp
if ($snapUid) { Invoke-Ch034Kubectl -n ch034 get volumesnapshot source-snapshot -o wide }
```

**Expected decision.** Preserve the claim and postpone migration until capacity and recovery checks pass. Estimate time to exhaustion from usable bytes divided by sustained net growth. For example, 12 GiB free at 3 GiB/hour gives roughly four hours if that rate holds. Include burst risk and response lead time. Coordinate write throttling with the application owner if needed. Review inode pressure and storage limits separately.

Record the maximum acceptable data loss (RPO) and time to restore service (RTO). Compare them with the actual recovery point and elapsed time through application validation. Without CSI snapshots, identify a tested alternative such as a database-native backup plus archived transaction logs. Do not treat a storage snapshot alone as a migration rollback plan.

## 12. Production troubleshooting runbook

1. **Assess risk:** application writes, disk utilization, database health, I/O errors, available backups and recovery objectives.
2. **Identify resources:** namespace, PVC, PV, StorageClass, CSI driver, node, zone, backend volume ID.
3. **Check lifecycle state:** PVC conditions, PV reclaimPolicy, VolumeAttachment, VolumeSnapshot status.
4. **Validate capacity:** PVC request, PV capacity, filesystem capacity, inode availability and backend quotas.
5. **Inspect CSI:** controller/node logs, resizer, snapshotter and cloud API errors.
6. **Recover safely:** use supported resize/remount/restore procedures; protect the existing source until validation.
7. **Verify:** application reads/writes, restored data integrity, latency, free space and snapshot retention.
8. **Document:** incident timeline, evidence, corrective action, change approvals and prevention.

## 13. Production best practices

- Alert on both percentage and absolute free bytes/inodes, using workload-specific thresholds.
- Forecast volume growth and resize before capacity exhaustion.
- Keep filesystem, CSI driver, Kubernetes version and expansion support documented.
- Require verified backups and restore drills; snapshots alone are not a complete DR strategy.
- Use database-native consistency mechanisms for transactional snapshots.
- Test snapshot restore to a separate PVC and validate application data.
- Define retention, deletion approvals and ownership for PVs and snapshots.
- Protect critical volumes against accidental deletion with governance and change review.
- Monitor CSI resizer and snapshot controller failures, cloud quotas, API throttling and storage costs.
- Plan cross-zone/cross-region recovery separately from in-place snapshots.

## 14. Cleanup

Use only the original lab session after saving evidence. Confirm all data is disposable and no resize, snapshot or restore operation is still running. This sequence assumes the provider permits removing the restored volume, then the snapshot, then the source. If a provider requires a different order, or an exercise stopped partway through, inspect dependencies with the storage owner. Do not bypass a failed identity check.

```powershell
Assert-Ch034Writer
Invoke-Ch034Kubectl -n ch034 get 'pods,pvc' -o wide
Write-Host "Source PV $pvName policy=$policy"
if ($snapUid) {
    Assert-Ch034Snapshot
    Write-Host "Content $contentName policy=$snapPolicy"
}
if ($restoreUid) {
    Assert-Ch034Restore
    Write-Host "Restored PV $restorePv policy=$restorePolicy"
}
function Confirm-Ch034Disposition {
    param([string]$Name, [string]$Reclaim, $Original, $ClaimId)
    if ($Reclaim -eq 'Delete') {
        Invoke-Ch034Kubectl wait --for=delete "pv/$Name" --timeout=300s
    } elseif ($Reclaim -eq 'Retain') {
        Invoke-Ch034Kubectl wait '--for=jsonpath={.status.phase}=Released' "pv/$Name" --timeout=180s
        $retained = Invoke-Ch034Kubectl get pv $Name -o json | ConvertFrom-Json -ErrorAction Stop
        if ($retained.metadata.deletionTimestamp -or $retained.status.phase -ne 'Released' -or
            $retained.metadata.uid -ne $Original.metadata.uid -or $retained.spec.claimRef.uid -ne $ClaimId -or
            $retained.spec.persistentVolumeReclaimPolicy -ne 'Retain' -or
            $retained.spec.csi.volumeHandle -cne $Original.spec.csi.volumeHandle) {
            throw 'Retained volume changed. Stop and reconcile the provider inventory.'
        }
    } else { throw 'Unrecognized PV policy' }
}
```

Check the inventory for unexpected workloads or controllers. Verify deletion approval and provider retention costs separately for each asset. Only execute the following blocks after review. A skipped snapshot or restore has no corresponding UID in this session.

```powershell
if ($restoreUid) {
    Assert-Ch034Restore
    $id = Invoke-Ch034Kubectl -n ch034 get pod restore-reader -o jsonpath='{.metadata.uid}'
    if (!$readerUid -or $id -ne $readerUid) { throw 'Reader identity changed' }
    Invoke-Ch034Kubectl -n ch034 delete pod restore-reader --timeout=180s
    Assert-Ch034Restore
    $pods = (Invoke-Ch034Kubectl -n ch034 get pods -o json | ConvertFrom-Json).items
    foreach ($pod in $pods) {
        if ($pod.spec.volumes.persistentVolumeClaim.claimName -contains 'restored-data') {
            throw 'Restored claim still referenced'
        }
    }
    Invoke-Ch034Kubectl -n ch034 delete pvc restored-data --timeout=180s
    Confirm-Ch034Disposition $restorePv $restorePolicy $rv $restoreUid
}
```

Check the restored asset in the provider inventory. Confirm the snapshot is no longer needed, including for any retained restore, before deleting its namespaced object.

```powershell
if ($snapUid) {
    Assert-Ch034Snapshot
    Invoke-Ch034Kubectl -n ch034 delete volumesnapshot source-snapshot --timeout=300s
    if ($snapPolicy -eq 'Delete') {
        Invoke-Ch034Kubectl wait --for=delete "volumesnapshotcontent/$contentName" --timeout=300s
    } else {
        $kept = Invoke-Ch034Kubectl get volumesnapshotcontent $contentName -o json | ConvertFrom-Json
        if ($kept.metadata.deletionTimestamp -or $kept.metadata.uid -cne $contentUid -or
            $kept.spec.driver -cne $driver -or $kept.spec.deletionPolicy -cne 'Retain' -or
            $kept.spec.volumeSnapshotRef.uid -cne $snapUid -or $kept.status.snapshotHandle -cne $snapshotHandle) {
            throw 'Stop and reconcile retained snapshot content and backend identity'
        }
    }
}
```

Verify the expected snapshot disposition and check that the source can be discarded independently. Never force-remove finalizers to finish cleanup.

```powershell
Assert-Ch034Writer
Invoke-Ch034Kubectl -n ch034 delete pod writer --timeout=180s
Assert-Ch034Volume
if (Invoke-Ch034Kubectl -n ch034 get pods -o name) { throw 'Unexpected consumers remain' }
Invoke-Ch034Kubectl -n ch034 delete pvc source-data --timeout=180s
Confirm-Ch034Disposition $pvName $policy $pv $claimUid
```

Confirm provider-side deletion for Delete assets. Assign an owner, deadline and cost review for retained assets. Do not report full cleanup with unwanted storage outstanding. Check for other resource types in the namespace before removing it. Leave shared classes, controllers and drivers intact.

```powershell
Assert-Ch034Lab
if (Invoke-Ch034Kubectl -n ch034 get 'pods,pvc' -o name) { throw 'Unexpected storage or consumers' }
if ($snapUid -and (Invoke-Ch034Kubectl -n ch034 get volumesnapshot -o name)) { throw 'Snapshots remain' }
Invoke-Ch034Kubectl delete namespace ch034 --timeout=180s
```

## 15. Acceptance checklist

For each row record Pass, Fail, Blocked, Skipped or Not Run with UTC times, versions, sanitized evidence and remaining risks. A missing prerequisite warrants a documented skip or blocker. A supported operation that produces incorrect data fails.

| Exercise | Evidence |
|---|---|
| Source | PVC and PV identities, CSI origin, original token and total blocks |
| Expansion | Approved online capability, request, PV capacity, PVC status and increased filesystem blocks |
| Diagnosis | Evidence distinguishing backend growth from filesystem growth |
| Snapshot | Ready status, content binding, matching source handle and policy |
| Restore | Separate volume, earlier marker matches, later marker absent and both source markers intact |
| Snapshot diagnosis | Controller, driver and provider checks with retention ownership |
| Incident | Capacity forecast, RPO, RTO, recovery test and migration decision |
| Cleanup | Both PV outcomes, snapshot disposition, namespace and residual costs as applicable |

### Knowledge check and answers

1. **Does an accepted resize patch establish capacity growth?** No. Compare backend, claim and mounted filesystem readings.
2. **Why can available space stay flat after expansion?** Writes can consume the new space. Compare total blocks separately.
3. **Why write a second marker?** It distinguishes a point-in-time restore from a mount of the current source.
4. **Does PV Retain preserve the snapshot?** Snapshot deletion follows the bound content's own policy.
5. **What demonstrates database recoverability?** A tested restore with database recovery and application checks meeting the agreed objectives.

**Status:** Draft. Documentation and offline checks complete. Live expansion, CSI snapshot and restore, provider disposition and cleanup remain unverified.

## 16. References

- [Persistent volumes and expansion](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Kubernetes volume snapshots](https://kubernetes.io/docs/concepts/storage/volume-snapshots/)
- [StorageClasses](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [CSI volume cloning](https://kubernetes.io/docs/concepts/storage/volume-pvc-datasource/)
- [Snapshot API types and restore size](https://github.com/kubernetes-csi/external-snapshotter/blob/master/client/apis/volumesnapshot/v1/types.go)
- [CSI specification](https://github.com/container-storage-interface/spec)

---

[← Previous · 033](033-dynamic-provisioning-and-volume-access-modes.md) · [Chapter index](../README.md) · [Next · Chapter 035 — Storage Failure and Recovery Lab →](035-storage-failure-and-recovery-lab.md)
