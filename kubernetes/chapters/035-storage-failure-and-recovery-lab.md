# Chapter 035 — Storage Failure and Recovery Lab

**Track:** Kubernetes Administration · **Part 07 — Kubernetes Storage (final capstone)**  
**Status:** Draft — documentation and offline checks complete, live validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, platform engineers  
**Prerequisites:** Chapters 031–034; PowerShell 7.3+ on Windows, kubectl; isolated Kubernetes cluster with a functioning dynamic provisioner; optional CSI snapshot capability

## 1. Production incident scenario

A stateful service becomes unavailable during a maintenance window. The application reports a missing data file, another claim is Pending, and the team is considering deleting its PVC to recover. Disk usage is rising. The incident commander must recover service without deleting data or allowing two writers to access the same database files.

**Goal:** execute a reproducible storage incident, identify distinct failure domains, preserve a known-good marker, recover safely, and deliver evidence for an SRE acceptance review.

### Learning objectives

1. Establish a known-good dynamically provisioned persistent volume.
2. Verify data survives Pod replacement.
3. Reproduce and diagnose an unsatisfiable PVC.
4. Diagnose mount and attachment symptoms without destructive shortcuts.
5. Reproduce a storage configuration fault and restore service.
6. Assess capacity pressure, expansion, backup and snapshot options.
7. Validate data integrity, reclaim policy and recovery objectives.

## 2. Architecture and fault domains

Use the Pod's actual claim reference to decide which events matter. A second Pending claim in the same namespace can be unrelated.

```mermaid
flowchart TD
  A[Unavailable workload] --> B{Referenced claim Bound?}
  B -->|No| C[Inspect provisioning and consumer placement]
  B -->|Yes| D{Pod assigned a node?}
  D -->|No| E[Check scheduling and PV affinity]
  D -->|Yes| F{Application process started?}
  F -->|No| G[Check attach, mount and image events]
  F -->|Yes| H[Check paths, permissions, capacity and logs]
```

Pod Pending includes scheduling and container setup. ContainerCreating is a waiting reason. Neither identifies the root cause. A process that starts and reads the expected bytes at a different path gives stronger evidence of a configuration error than an application message saying a file is missing.

## 3. Safety boundaries and prerequisites

Use one new namespace on a disposable cluster. Choose a provisioner that supports 1Gi ReadWriteOnce filesystem volumes. Confirm billing minimums, quota, driver versions, recovery options and reclaim policy. Basic tests can use non-CSI dynamic provisioning. Only claim CSI results when the bound PV and driver establish that path. Do not inject faults into a real database.

Run the blocks in order from one PowerShell session. Supply a dedicated kubeconfig containing only the approved lab context. Compare the endpoint and kube-system namespace UID against your lab inventory before continuing. Stop on an unexpected result.

```powershell
$labConfig = (Resolve-Path -LiteralPath (Read-Host 'Lab kubeconfig path') -ErrorAction Stop).Path
$ctx = Read-Host 'Exact disposable cluster context'
$contexts = @(kubectl --kubeconfig $labConfig config get-contexts -o name)
if ($LASTEXITCODE -ne 0 -or !$ctx -or $contexts.Count -ne 1 -or $contexts[0] -cne $ctx) {
    throw 'Check dedicated kubeconfig and context'
}
function Invoke-Ch035Kubectl {
    & kubectl --kubeconfig $labConfig --context $ctx @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
Invoke-Ch035Kubectl cluster-info
Invoke-Ch035Kubectl version
Invoke-Ch035Kubectl get nodes -o wide
$clusterUid = Invoke-Ch035Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
Write-Host "Cluster UID $clusterUid"
Invoke-Ch035Kubectl get storageclasses
Invoke-Ch035Kubectl get csidrivers
Invoke-Ch035Kubectl get csinodes
```

Choose an isolated class with no existing PVs. This control reduces the risk of binding a pre-existing volume. Keep the same PowerShell session for all exercises.

```powershell
$sc = Read-Host 'Approved lab StorageClass'
if ($sc -notmatch '^[a-z0-9][a-z0-9.-]*$') { throw 'Invalid choice' }
$class = Invoke-Ch035Kubectl get storageclass $sc -o json | ConvertFrom-Json
$driver = $class.provisioner
$mode = $class.volumeBindingMode
Invoke-Ch035Kubectl get storageclass $sc -o yaml
Invoke-Ch035Kubectl get csinodes -o wide
if ($mode -notin 'Immediate','WaitForFirstConsumer' -or $class.reclaimPolicy -notin 'Delete','Retain') {
    throw 'Review class defaults and effective settings'
}
$inventory = (Invoke-Ch035Kubectl get pv -o json | ConvertFrom-Json).items
$priorIds = @($inventory | ForEach-Object { $_.metadata.uid })
if ($inventory | Where-Object { $_.spec.storageClassName -eq $sc }) {
    throw 'Use an isolated class without existing volumes'
}
$folder = New-Item -ItemType Directory -Path .\k8s-ch035 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$lab = Invoke-Ch035Kubectl create namespace ch035 -o json | ConvertFrom-Json
$nsUid = $lab.metadata.uid
function Assert-Ch035Lab {
    $current = Invoke-Ch035Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
    $ns = Invoke-Ch035Kubectl get namespace ch035 -o jsonpath='{.metadata.uid}'
    $currentClass = Invoke-Ch035Kubectl get storageclass $sc -o jsonpath='{.metadata.uid}'
    if (!$nsUid -or $ns -ne $nsUid -or $current -ne $clusterUid -or $currentClass -ne $class.metadata.uid) {
        throw 'Lab identity changed'
    }
}
Assert-Ch035Lab
$apiList = @(Invoke-Ch035Kubectl api-resources --api-group=snapshot.storage.k8s.io -o name)
$apiList
```

Discovery lists API resources. If incomplete, check the context, permissions, served versions and CRDs before concluding that snapshots are unavailable. Even successful discovery cannot prove that a controller is reconciling requests.

Before running the incident, set a **recovery time objective (RTO)** in seconds and a **recovery point objective (RPO)** as a maximum tolerable data-loss interval. These are targets. The lab measures elapsed time from the start of deliberate interruption through a successful checksum comparison. One previously saved marker can establish file preservation but cannot measure lost transactions or establish a zero RPO.

```powershell
$rtoSeconds = [int](Read-Host 'Exercise RTO in seconds')
if ($rtoSeconds -le 0) { throw 'Choose a positive time budget' }
$rpoTarget = Read-Host 'Exercise RPO and units'
if (!$rpoTarget) { throw 'Record the recovery point objective' }
```

## 4. Lab 1 — Establish baseline, recovery marker and SLI

The double-quoted here-string inserts the verified class name. Quoting the value in YAML also preserves class names that resemble booleans or numbers.

```powershell
@"
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: data
  namespace: ch035
spec:
  accessModes: [ReadWriteOnce]
  volumeMode: Filesystem
  storageClassName: "$sc"
  resources:
    requests:
      storage: 1Gi
"@ | Set-Content -Encoding ascii .\ch035-pvc.yaml
Assert-Ch035Lab
Invoke-Ch035Kubectl create --dry-run=server -f .\ch035-pvc.yaml
$claim = Invoke-Ch035Kubectl create -f .\ch035-pvc.yaml -o json | ConvertFrom-Json
$claimUid = $claim.metadata.uid
if (!$claimUid -or $claim.spec.storageClassName -ne $sc) { throw 'Inspect admitted claim' }
if ($mode -eq 'Immediate') {
    Invoke-Ch035Kubectl -n ch035 wait '--for=jsonpath={.status.phase}=Bound' pvc/data --timeout=300s
}
Invoke-Ch035Kubectl -n ch035 get pvc data -o wide
Invoke-Ch035Kubectl -n ch035 describe pvc data
```

With Immediate, investigate provisioning events if binding times out. With WaitForFirstConsumer, a Pending claim without a consumer is expected. Create the consumer below instead of waiting for binding. A server dry run checks API admission only. It does not contact the storage backend to provision a disk.

Start a sleeping Pod. Do not write until you have checked the binding, the driver and the volume identity.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: database-sim
  namespace: ch035
spec:
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 36000"]
      volumeMounts:
        - name: data
          mountPath: /data
  volumes:
    - name: data
      persistentVolumeClaim:
        claimName: data
'@ | Set-Content -Encoding ascii .\ch035-pod.yaml
$podFile = '.\ch035-pod.yaml'
Assert-Ch035Lab
$instance = Invoke-Ch035Kubectl create -f $podFile -o json | ConvertFrom-Json
$podUid = $instance.metadata.uid
Invoke-Ch035Kubectl -n ch035 wait '--for=jsonpath={.status.phase}=Bound' pvc/data --timeout=300s
Invoke-Ch035Kubectl -n ch035 wait --for=condition=Ready pod/database-sim --timeout=300s
$pvName = Invoke-Ch035Kubectl -n ch035 get pvc data -o jsonpath='{.spec.volumeName}'
if (!$pvName) { throw 'No bound volume' }
$pv = Invoke-Ch035Kubectl get pv $pvName -o json | ConvertFrom-Json
$pvUid = $pv.metadata.uid
$policy = $pv.spec.persistentVolumeReclaimPolicy
$handle = $pv.spec.csi.volumeHandle
$csiDriver = $pv.spec.csi.driver
if ($pv.spec.csi -and (!$handle -or !$csiDriver -or $csiDriver -cne $driver)) {
    throw 'Verify CSI driver and handle against the approved class before continuing'
}
function Assert-Ch035Volume {
    Assert-Ch035Lab
    $c = Invoke-Ch035Kubectl -n ch035 get pvc data -o json | ConvertFrom-Json
    $v = Invoke-Ch035Kubectl get pv $pvName -o json | ConvertFrom-Json
    if (!$pvUid -or !$claimUid -or $priorIds -contains $pvUid -or
        $c.metadata.uid -ne $claimUid -or $c.spec.volumeName -ne $pvName -or
        $c.metadata.deletionTimestamp -or $v.metadata.deletionTimestamp -or
        $c.spec.storageClassName -cne $sc -or $c.spec.volumeMode -ne 'Filesystem' -or
        $v.spec.volumeMode -ne 'Filesystem' -or $c.status.phase -ne 'Bound' -or $v.status.phase -ne 'Bound' -or
        $v.metadata.uid -ne $pvUid -or $v.spec.claimRef.uid -ne $claimUid -or
        $v.spec.claimRef.namespace -ne 'ch035' -or $v.spec.claimRef.name -ne 'data' -or
        $v.spec.storageClassName -ne $sc -or $v.spec.csi.driver -cne $csiDriver -or
        $v.spec.csi.volumeHandle -cne $handle -or
        $policy -ne $class.reclaimPolicy -or $v.spec.persistentVolumeReclaimPolicy -ne $policy) {
        throw 'Unexpected storage mapping or reclaim policy'
    }
}
function Assert-Ch035Pod {
    param([string]$ExpectedUid, [string]$Path)
    Assert-Ch035Volume
    $p = Invoke-Ch035Kubectl -n ch035 get pod database-sim -o json | ConvertFrom-Json
    $vol = @($p.spec.volumes | Where-Object name -eq data)
    $mount = @($p.spec.containers[0].volumeMounts | Where-Object name -eq data)
    if (!$ExpectedUid -or $p.metadata.uid -ne $ExpectedUid -or $p.metadata.deletionTimestamp -or
        $vol.Count -ne 1 -or $vol[0].persistentVolumeClaim.claimName -ne 'data' -or
        $mount.Count -ne 1 -or $mount[0].mountPath -cne $Path) { throw 'Unexpected Pod or mount' }
}
Assert-Ch035Pod $podUid /data
Invoke-Ch035Kubectl -n ch035 describe pvc data
Invoke-Ch035Kubectl get pv $pvName -o yaml
Invoke-Ch035Kubectl -n ch035 get pods -o wide
```

Confirm a new volume was provisioned for this claim from events or provider records. Record the node, Pod UID, PVC UID, PV UID and backend identity. Stop if ownership is uncertain. Keep the working folder private and redact infrastructure identifiers before sharing.

```powershell
Assert-Ch035Pod $podUid /data
$token = [guid]::NewGuid().ToString()
Invoke-Ch035Kubectl -n ch035 exec database-sim '--' sh -ec 'set -C; echo "$1" > /data/marker.txt; sync' probe $token
function Get-Ch035Digest {
    $line = Invoke-Ch035Kubectl -n ch035 exec database-sim '--' sha256sum /data/marker.txt
    if (@($line).Count -ne 1 -or [string]$line -cnotmatch '^([0-9a-f]{64})\s+/data/marker\.txt$') { throw 'Unexpected checksum output' }
    return $Matches[1]
}
$baseline = Get-Ch035Digest
Assert-Ch035Pod $podUid /data
$baseline | Set-Content -Encoding ascii .\baseline.sha256 -ErrorAction Stop
function Test-Ch035Marker {
    Assert-Ch035Pod $podUid /data
    $currentDigest = Get-Ch035Digest
    Assert-Ch035Pod $podUid /data
    if (!$baseline -or $currentDigest -cne $baseline) { throw 'Stop and preserve evidence. Checksum mismatch.' }
    Write-Host "Verified Pod $podUid PVC $claimUid PV $pvUid checksum $currentDigest"
}
Test-Ch035Marker
Invoke-Ch035Kubectl -n ch035 exec database-sim '--' df -Pk /data
```

The lab service indicator is a successful read with a matching checksum. The sleeping BusyBox Pod is a storage client. It does not expose a database service. Never rewrite a missing marker during recovery.

## 5. Lab 2 — Replace the Pod and preserve its claim

Keep the claim manifest separate. Reapplying a combined manifest could silently create a new claim if the original disappeared. These helpers replace only the standalone lab Pod.

```powershell
function Remove-Ch035Pod {
    param([string]$ExpectedUid, [string]$Path)
    Assert-Ch035Pod $ExpectedUid $Path
    Invoke-Ch035Kubectl -n ch035 delete pod database-sim --timeout=180s
}
function Start-Ch035Healthy {
    Assert-Ch035Volume
    $created = Invoke-Ch035Kubectl create -f $podFile -o json | ConvertFrom-Json
    Invoke-Ch035Kubectl -n ch035 wait --for=condition=Ready pod/database-sim --timeout=300s | Out-Host
    Assert-Ch035Pod $created.metadata.uid /data
    return $created.metadata.uid
}
$firstUid = $podUid
Remove-Ch035Pod $firstUid /data
$podUid = Start-Ch035Healthy
if ($podUid -eq $firstUid) { throw 'Expected replacement Pod' }
Test-Ch035Marker
Invoke-Ch035Kubectl -n ch035 get pod database-sim -o wide
```

Compare both node assignments. A successful read after replacement demonstrates persistence for this path. It says nothing about node-loss durability or backup recoverability.

## 6. Lab 3 — Isolate an unrelated Pending claim

Create an intentionally unmatched classless claim. A unique selector isolates the binding failure without requesting 100 TiB or depending on an unsupported access mode. Keep this claim through Lab 4.

```powershell
Assert-Ch035Volume
$nonce = [guid]::NewGuid().ToString()
if (Invoke-Ch035Kubectl get pv -l "ch035-test=$nonce" -o name) { throw 'Unexpected candidate' }
@"
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: broken-claim
  namespace: ch035
spec:
  storageClassName: ""
  selector:
    matchLabels:
      ch035-test: "$nonce"
  accessModes: [ReadWriteOnce]
  resources:
    requests:
      storage: 1Gi
"@ | Set-Content -Encoding ascii .\broken.yaml -ErrorAction Stop
$bad = Invoke-Ch035Kubectl create -f .\broken.yaml -o json | ConvertFrom-Json
function Assert-Ch035Pending {
    Assert-Ch035Volume
    $c = Invoke-Ch035Kubectl -n ch035 get pvc broken-claim -o json | ConvertFrom-Json
    if (!$bad.metadata.uid -or $c.metadata.uid -ne $bad.metadata.uid -or
        $c.status.phase -ne 'Pending' -or $c.spec.volumeName -or
        $c.spec.storageClassName -cne '' -or $c.spec.selector.matchLabels.'ch035-test' -ne $nonce) {
        throw 'Unexpected negative control'
    }
}
Start-Sleep 10
Assert-Ch035Pending
Invoke-Ch035Kubectl -n ch035 describe pvc broken-claim
Invoke-Ch035Kubectl get pv -l "ch035-test=$nonce"
Test-Ch035Marker
```

Check the absence of a matching PV and capture binder events. Initial Pending alone is inconclusive. If quota or admission rejects the object, record a blocked exercise. The healthy read while this claim remains Pending is your first control.

## 7. Lab 4 — Reproduce the wrong mount path and recover

Predict the outcome before running the fault. The application expects `/data/marker.txt`, but Kubernetes mounts the same claim at `/wrong-path`. The probe checks the real marker through that alternate mount, then exits with a distinct code. A one-shot Pod with `restartPolicy: Never` preserves ordinary logs without a restart race. It should reach Failed, not CrashLoopBackOff.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: database-sim
  namespace: ch035
spec:
  restartPolicy: Never
  containers:
    - name: app
      image: busybox:1.36.1
      command:
        - sh
        - -ec
        - |
          if test -e /data/marker.txt; then exit 41; fi
          sha256sum /wrong-path/marker.txt
          echo missing-expected-file
          exit 42
      volumeMounts:
        - name: data
          mountPath: /wrong-path
          readOnly: true
  volumes:
    - name: data
      persistentVolumeClaim:
        claimName: data
'@ | Set-Content -Encoding ascii .\wrong-path.yaml -ErrorAction Stop
Assert-Ch035Pending
Test-Ch035Marker
```

Read the full block first. The timer includes deliberate Pod replacement, evidence collection and recovery. The cleanup path restores only a recognized test Pod and requires the original storage binding. A timeout or unrelated error still needs investigation.

```powershell
$previousUid = $podUid
$faultUid = $null
$faultVerified = $false
$recoveryVerified = $false
$interruptedAt = [DateTime]::UtcNow
$clock = [Diagnostics.Stopwatch]::StartNew()
Remove-Ch035Pod $previousUid /data
try {
    Assert-Ch035Volume
    $fault = Invoke-Ch035Kubectl create -f .\wrong-path.yaml -o json | ConvertFrom-Json
    $faultUid = $fault.metadata.uid
    Invoke-Ch035Kubectl -n ch035 wait '--for=jsonpath={.status.phase}=Failed' pod/database-sim --timeout=300s
    Assert-Ch035Pod $faultUid /wrong-path
    Assert-Ch035Pending
    Invoke-Ch035Kubectl -n ch035 get 'pods,pvc' -o wide | Tee-Object -FilePath .\fault-state.txt
    Invoke-Ch035Kubectl -n ch035 describe pod database-sim | Tee-Object -FilePath .\fault-pod.txt
    Invoke-Ch035Kubectl -n ch035 describe pvc broken-claim | Tee-Object -FilePath .\fault-claim.txt
    Invoke-Ch035Kubectl -n ch035 get events --sort-by=.metadata.creationTimestamp | Tee-Object -FilePath .\events.txt
    $lines = Invoke-Ch035Kubectl -n ch035 logs database-sim -c app
    $lines | Tee-Object -FilePath .\fault-log.txt
    $failed = Invoke-Ch035Kubectl -n ch035 get pod database-sim -o json | ConvertFrom-Json
    $app = @($failed.status.containerStatuses | Where-Object name -eq app)
    if ($failed.metadata.uid -ne $faultUid -or $app.Count -ne 1 -or $app[0].state.terminated.exitCode -ne 42 -or
        !($lines -match '^missing-expected-file$') -or
        !($lines -match ("^" + $baseline + "\s+/wrong-path/marker\.txt$"))) {
        throw 'Wrong-path failure was not established'
    }
    $faultVerified = $true
} finally {
    if ($faultUid) { Remove-Ch035Pod $faultUid /wrong-path }
    if (Invoke-Ch035Kubectl -n ch035 get pod database-sim --ignore-not-found -o name) {
        throw 'Unrecognized Pod remains. Inspect before recovery.'
    }
    $podUid = Start-Ch035Healthy
    if ($podUid -eq $previousUid -or $podUid -eq $faultUid) { throw 'Recovery UID mismatch' }
    Test-Ch035Marker
    $recoveryVerified = $true
    $clock.Stop()
    $verifiedAt = [DateTime]::UtcNow
}
Assert-Ch035Pending
if (!$faultVerified -or !$recoveryVerified) { throw 'Incomplete exercise. Preserve the evidence.' }
$seconds = $clock.Elapsed.TotalSeconds
[pscustomobject]@{
    InterruptedUTC = $interruptedAt.ToString('o')
    VerifiedUTC = $verifiedAt.ToString('o')
    MeasuredSeconds = $seconds
    TargetSeconds = $rtoSeconds
    WithinTarget = ($seconds -le $rtoSeconds)
    RecoveryPointTarget = $rpoTarget
    MarkerPreserved = $recoveryVerified
    OldPod = $previousUid
    FaultPod = $faultUid
    RecoveredPod = $podUid
    Claim = $claimUid
    Volume = $pvUid
} | ConvertTo-Json | Tee-Object -FilePath .\recovery.json
```

The alternate-path checksum proves the container could read the original file during the failure. The same PVC remains Bound throughout. A second successful read after recovery while `broken-claim` is still Pending rules out that claim as a necessary cause of this outage.

If the block fails, do not mark recovery passed. Inspect Pod identity, storage references and logs. If no Pod remains and the original binding is intact, run `$podUid = Start-Ch035Healthy` and `Test-Ch035Marker`. If a different writer might exist, stop and establish fencing before recovery. Preserve failed timing observations separately.

After saving both the incident and recovery observations, remove only the unsatisfied claim.

```powershell
Assert-Ch035Pending
Test-Ch035Marker
Invoke-Ch035Kubectl -n ch035 delete pvc broken-claim --timeout=120s
```

## 8. Lab 5 — Distinguish attachment, mounting and application errors

This is read-only triage. Do not deliberately detach storage or interrupt nodes.

```powershell
Assert-Ch035Pod $podUid /data
Invoke-Ch035Kubectl -n ch035 describe pod database-sim
Invoke-Ch035Kubectl -n ch035 describe pvc data
Invoke-Ch035Kubectl -n ch035 get events --sort-by=.metadata.creationTimestamp
Invoke-Ch035Kubectl get pv $pvName -o yaml
if ($handle) {
    $node = Invoke-Ch035Kubectl -n ch035 get pod database-sim -o jsonpath='{.spec.nodeName}'
    Invoke-Ch035Kubectl get csidriver $pv.spec.csi.driver -o yaml
    Invoke-Ch035Kubectl get csinode $node -o yaml
    $attachments = (Invoke-Ch035Kubectl get volumeattachments -o json | ConvertFrom-Json).items
    $attachments | Where-Object { $_.spec.source.persistentVolumeName -eq $pvName } |
        Select-Object -ExpandProperty status
}
```

| Observation | First question | Evidence |
|---|---|---|
| FailedScheduling | Can the scheduler place the consumer? | Requested claim, binding mode, topology, node affinity and resources |
| FailedAttachVolume | Can the backend publish to this node? | Controller events, attachment limits and driver errors |
| Multi-Attach | Is another node still using the disk? | Old Pod, node reachability, backend attachment and fencing |
| FailedMount | Can the node prepare or publish the volume? | Kubelet events, CSI node plugin logs, filesystem, credentials |
| Container exits | Did the process start and find its expected files? | Mount paths, UID/GID, termination code and application logs |

A driver with `attachRequired: false` can have no VolumeAttachment. A non-CSI provisioner needs its own diagnostics. For a self-managed CSI driver, locate the responsible controller and node plugin using the driver deployment inventory. Use the optional block for one relevant container at a time. Prefer provider diagnostics when the control plane is managed.

```powershell
$driverNs = Read-Host 'Verified driver namespace'
Invoke-Ch035Kubectl -n $driverNs get pods -o wide
$driverPod = Read-Host 'Verified controller or node plugin Pod'
Invoke-Ch035Kubectl -n $driverNs get pod $driverPod -o jsonpath='{.spec.containers[*].name}'
$container = Read-Host 'Relevant container name'
Invoke-Ch035Kubectl -n $driverNs logs $driverPod -c $container --since=15m --tail=100
```

**Safety.** Preserve protection finalizers. Never delete VolumeAttachment objects or force-detach as a generic recovery action. An unreachable node can still be writing.

## 9. Lab 6 — Capacity, expansion and recovery options

Record marker recovery and capacity growth separately. A restored checksum establishes recovery of that marker even if the test driver exposes a shared filesystem where the block count stays constant. In that case, skip the resize mutation and retain the recovery evidence.

```powershell
Test-Ch035Marker
Invoke-Ch035Kubectl -n ch035 exec database-sim '--' df -Pk /data
Invoke-Ch035Kubectl -n ch035 exec database-sim '--' df -i /data
Invoke-Ch035Kubectl -n ch035 get pvc data -o yaml
Invoke-Ch035Kubectl get storageclass $sc -o yaml
if ($apiList -contains 'volumesnapshotclasses.snapshot.storage.k8s.io') {
    Invoke-Ch035Kubectl get volumesnapshotclasses.snapshot.storage.k8s.io
}
```

If the filesystem or client does not report inode counts, use node or provider metrics and record the limitation. Free blocks cannot resolve inode exhaustion. Estimate runway from available bytes divided by sustained net growth. With 18 GiB available and 3 GiB/hour net growth, the estimate is six hours. Compare with resize lead time, burst load and recovery headroom.

Review whether the class allows expansion, the driver supports it, a remount is needed and a tested recovery point exists. Snapshot API discovery alone cannot establish restore capability. Use [Chapter 034](034-volume-expansion-snapshots-and-storage-lifecycle.md) in its own environment for the separate restore exercise. Do not delete or shrink this claim as a rollback.

### Optional online expansion

Only run this block for a supported CSI volume with a documented online 1Gi to 2Gi filesystem resize, approved cost and sufficient quota. Otherwise record the capability assessment and skip the mutation.

```powershell
function Get-Ch035Blocks {
    $lines = @(Invoke-Ch035Kubectl -n ch035 exec database-sim '--' df -Pk /data)
    $columns = $lines[-1].Trim() -split '\s+'
    if ($columns.Count -ne 6 -or $columns[-1] -ne '/data' -or $columns[1] -notmatch '^\d+$') {
        throw 'Inspect filesystem mount and df format'
    }
    return [int64]$columns[1]
}
$beforeBlocks = Get-Ch035Blocks
Write-Host "Baseline 1024-byte blocks $beforeBlocks"
Assert-Ch035Pod $podUid /data
$liveClass = Invoke-Ch035Kubectl get storageclass $sc -o json | ConvertFrom-Json
$current = Invoke-Ch035Kubectl -n ch035 get pvc data -o json | ConvertFrom-Json
$currentPv = Invoke-Ch035Kubectl get pv $pvName -o json | ConvertFrom-Json
if (!$current.metadata.resourceVersion -or $current.metadata.uid -cne $claimUid -or
    $current.spec.volumeName -cne $pvName -or $currentPv.metadata.uid -cne $pvUid -or
    $currentPv.spec.claimRef.uid -cne $claimUid -or $current.metadata.deletionTimestamp -or
    $currentPv.metadata.deletionTimestamp -or $liveClass.metadata.uid -cne $class.metadata.uid) {
    throw 'Recheck the original claim, volume and class before expansion'
}
if (!$handle -or $liveClass.allowVolumeExpansion -ne $true -or $current.spec.resources.requests.storage -cne '1Gi' -or
    $current.status.capacity.storage -cne '1Gi' -or $currentPv.spec.capacity.storage -cne '1Gi') {
    throw 'Skip this fixed-size exercise for a different capacity or unsupported class'
}
Test-Ch035Marker
$ops = @(
    @{op='test'; path='/metadata/uid'; value=$claimUid}
    @{op='test'; path='/metadata/resourceVersion'; value=$current.metadata.resourceVersion}
    @{op='test'; path='/spec/resources/requests/storage'; value='1Gi'}
    @{op='replace'; path='/spec/resources/requests/storage'; value='2Gi'}
)
$ops | ConvertTo-Json | Set-Content -Encoding ascii .\resize.json
Invoke-Ch035Kubectl -n ch035 patch pvc data --type=json --patch-file .\resize.json
Invoke-Ch035Kubectl -n ch035 wait '--for=jsonpath={.status.capacity.storage}=2Gi' pvc/data --timeout=300s
Assert-Ch035Pod $podUid /data
Invoke-Ch035Kubectl -n ch035 describe pvc data
Invoke-Ch035Kubectl get pv $pvName -o wide
Test-Ch035Marker
$expanded = Invoke-Ch035Kubectl get pv $pvName -o json | ConvertFrom-Json
if ($expanded.metadata.uid -cne $pvUid -or $expanded.spec.claimRef.uid -cne $claimUid -or
    $expanded.metadata.deletionTimestamp -or $expanded.spec.capacity.storage -cne '2Gi') {
    throw 'Verify actual PV capacity and identity before accepting the fixed-size test'
}
$afterBlocks = Get-Ch035Blocks
if ($afterBlocks -le $beforeBlocks) { throw 'Filesystem growth not observed' }
Write-Host "Total blocks grew from $beforeBlocks to $afterBlocks"
```

A resourceVersion test can fail even on a status update. Re-read the claim and repeat the preflight before retrying. If the request already changed, inspect progress instead of resubmitting. A provider can round capacity. Record the actual quantities separately if they differ from this exact 2Gi exercise.

Compare the requested size, PV capacity, PVC status, conditions and the total block count from both filesystem readings. Require growth and an unchanged marker. Filesystem overhead means usable space can be below nominal capacity. If the provider rounds capacity, inspect the actual quantities before classifying a timeout. The fixed wait checks exactly 2Gi.

A timeout does not cancel a resize. Inspect events, resizer logs, quota and node-side filesystem progress. Never edit PV capacity to simulate completion. Kubernetes does not support shrinking an allocated volume. Where supported, a failed expansion request can be retried with a smaller target that still exceeds the current capacity. This is distinct from undoing a successful expansion.

## 10. Lab 7 — Incident acceptance and recovery report

> During maintenance the storage client stopped reading its marker. One claim was Pending. An operator proposed deleting all claims. Determine which resource failed and whether stored data was lost.

Use the captured failure logs and state from Lab 4 alongside current evidence. A healthy Pod description after recovery cannot reconstruct the previous Pod's termination state.

```powershell
Get-Content .\fault-state.txt, .\fault-log.txt, .\recovery.json
Invoke-Ch035Kubectl -n ch035 get 'pod,pvc' -o wide
Test-Ch035Marker
```

### Incident report template

| Field | What to record |
|---|---|
| Scope | Cluster, namespace, owners, affected clients and UTC window |
| Baseline | Class, binding mode, Pod, claim and PV UIDs, original marker checksum |
| Failed state | Fault Pod UID, termination code, expected path, actual path and checksum |
| Unrelated symptom | Pending claim selector, zero candidates, healthy claim reference |
| Recovery | Corrected Pod UID, unchanged storage identity and checksum |
| Timing | Target RTO, observed interruption-to-verified-read duration and margin |
| Data loss | Target RPO, observed marker status and limits of evidence |
| Capacity | Available bytes, inodes, growth assumption and response lead time |
| Protection | Backup owner, last tested restore, fencing and reclaim policies |
| Follow-up | Corrective action, accountable owner, due date and cleanup disposition |

**Example interpretation.** If a 300-second target is set and verified access returns after 240 seconds, the exercise finishes 60 seconds inside its target. These are illustrative figures. A matching checksum says the measured marker survived. It cannot tell you how many seconds of database writes could be lost. To assess an RPO, compare the incident time with the latest recoverable committed transaction in an application restore test.

**Acceptance decision.** Reject bulk claim deletion. The observed fault is the incorrect application mount path only if the correct checksum is visible at the alternate location, exit 42 is captured and restoring the intended path recovers the read with the same binding. Otherwise leave the cause unconfirmed and investigate.

## 11. Production incident runbook

1. **Declare impact:** affected workload, namespace, cluster, customers, read/write symptoms, first error and recovery objectives.
2. **Freeze risky changes:** pause automated rollouts or cleanup only through approved procedures; protect backup and volume assets.
3. **Map storage chain:** Pod → PVC → PV → StorageClass → CSI → backend volume; capture resource UIDs and timestamps.
4. **Classify failure:** provisioning, scheduling, attachment, mounting, filesystem, permission or application configuration.
5. **Preserve data:** inspect reclaim policy and backup/snapshot status; identify existing writer and node fencing state.
6. **Choose narrow fix:** correct wrong mount path, provisioner permissions, quota or topology; use supported detach/resize steps only when justified.
7. **Validate:** application readiness, file/database integrity, latency, capacity, expected read/write path and no concurrent writer.
8. **Close:** record timeline, cause, contributing factors, corrective actions, prevention, RTO/RPO and owner.

### Escalation checklist

- **CSI/controller:** provisioner errors, attach failures, cloud API/IAM/quota.
- **Node team:** kubelet mount failures, filesystem health, node connectivity.
- **DBRE:** database recovery, consistency, replication and WAL/redo status.
- **Security/cloud:** encryption keys, IAM, backend deletion and audit events.
- **Incident commander:** rollback approval, customer communication and data-loss risk.

## 12. Preventive controls and observability

- Alert on PVC Pending age, failed attach/mount events and CSI controller/node availability.
- Monitor disk bytes, inode usage, storage latency, IOPS, throughput and backend errors.
- Use workload-specific free-space thresholds and growth forecasts.
- Review StorageClass reclaim policies and expansion behavior before adoption.
- Use GitOps/admission controls for storage configuration changes and critical claim deletion.
- Maintain backups with restore drills; snapshots alone are insufficient for cross-region DR.
- Define single-writer fencing for database failover; RWO alone is not exclusive to one Pod.
- Include volume topology, driver versions, cloud limits and quota in runbooks.
- Track storage incident SLI/SLO, RTO/RPO and change failure rate.

## 13. Cleanup

First preserve sanitized evidence. Confirm all lab data is disposable, any expansion has finished and the cluster and namespace belong to this exercise. Check for additional workloads or controllers that might recreate the Pod. Do not use namespace deletion to sidestep an unexpected claim.

```powershell
Test-Ch035Marker
Invoke-Ch035Kubectl -n ch035 get 'pods,pvc' -o wide
Invoke-Ch035Kubectl -n ch035 describe pvc data
Invoke-Ch035Kubectl get pv $pvName -o yaml
Write-Host "PV=$pvName policy=$policy"
```

With Delete, removing the claim can permanently destroy the backing asset. With Retain, the asset can remain billable. Confirm disposal approval and the responsible storage owner before continuing.

```powershell
Remove-Ch035Pod $podUid /data
Assert-Ch035Volume
$pods = @(Invoke-Ch035Kubectl -n ch035 get pods -o name)
$claims = @(Invoke-Ch035Kubectl -n ch035 get pvc -o name)
if ($pods.Count -or $claims.Count -ne 1 -or $claims[0] -ne 'persistentvolumeclaim/data') {
    throw 'Unexpected lab inventory'
}
Invoke-Ch035Kubectl -n ch035 delete pvc data --timeout=180s
if ($policy -eq 'Delete') {
    Invoke-Ch035Kubectl wait --for=delete "pv/$pvName" --timeout=300s
} elseif ($policy -eq 'Retain') {
    Invoke-Ch035Kubectl wait '--for=jsonpath={.status.phase}=Released' "pv/$pvName" --timeout=180s
    $retained = Invoke-Ch035Kubectl get pv $pvName -o json | ConvertFrom-Json -ErrorAction Stop
    if ($retained.metadata.deletionTimestamp -or $retained.status.phase -ne 'Released' -or
        $retained.metadata.uid -ne $pvUid -or $retained.spec.claimRef.uid -ne $claimUid -or
        $retained.spec.persistentVolumeReclaimPolicy -ne 'Retain' -or
        $retained.spec.csi.volumeHandle -cne $handle) {
        throw 'Retained volume changed. Stop and reconcile the provider inventory.'
    }
    Invoke-Ch035Kubectl get pv $pvName -o wide
}
```

Check the storage provider inventory separately. For Retain, record the asset, owner, cost and approved manual reclamation plan. A Released PV is not proof of deletion. Check all resource types in the namespace and then remove it only if dedicated to this exercise.

```powershell
Assert-Ch035Lab
if (Invoke-Ch035Kubectl -n ch035 get 'pods,pvc' -o name) { throw 'Unexpected resources remain' }
Invoke-Ch035Kubectl delete namespace ch035 --timeout=180s
```

## 14. Part 07 acceptance checklist

For each row record Pass, Fail, Blocked, Skipped or Not Run. Include timestamps, tested versions and links to sanitized evidence. Explicitly identify unsupported capabilities and unresolved costs.

| Area | Evidence |
|---|---|
| [031 — Volume lifecycle](031-kubernetes-volumes-pvs-and-pvcs.md) | Container restart versus Pod recreation, static binding and retained data |
| [032 — StorageClasses and CSI](032-storageclasses-and-csi-drivers.md) | Provisioning evidence, topology and controller versus node responsibilities |
| [033 — Access modes](033-dynamic-provisioning-and-volume-access-modes.md) | Observed concurrency, placement, exclusion and handoff where supported |
| [034 — Expansion and snapshots](034-volume-expansion-snapshots-and-storage-lifecycle.md) | Filesystem growth and independent restore evidence where supported |
| 035 — Incident controls | Baseline and replacement checksums, unrelated Pending claim, isolated path error and verified recovery |
| 035 — Operations | Actual elapsed time against target, RPO limitation, attachment assessment, recovery plan and asset disposition |

### Knowledge check and answers

1. **Why leave the broken claim in place during recovery?** Successful reads before and after the fault demonstrate that this Pending claim did not prevent access to the original claim.
2. **What distinguishes a path error from a failed mount?** The process read the expected marker at the actual mount location.
3. **Why does the fault use ordinary logs?** The container exits once under Never. No prior container instance is needed.
4. **Does RWO prevent overlapping database writers?** Multiple Pods on one node may use that volume. Keep application fencing in place.
5. **Did the exercise establish a production RPO?** No. It verified a single file without a transaction stream.

### Recovery decisions

1. **Which claim should you inspect first during an outage?** Follow the affected Pod’s volume reference to the claim and its bound volume. Then correlate events using the object UIDs.
2. **Why require both exit code 42 and the original checksum?** The application can report a missing path even when the alternate file is wrong. Comparing the checksum detects that case.
3. **What if the recovered Pod is Ready but its checksum differs?** Stop the exercise, preserve both copies and investigate storage identity and the recovery point. Do not recreate the marker.
4. **Does meeting the exercise RTO establish production readiness?** No. Database startup, log replay, traffic routing and application-level health need separate timing and validation.

**Part 07 checkpoint.** Chapters 031–035 received documentation and offline checks. All remain Draft pending hands-on validation and independent review.

## 15. References

- [Kubernetes Persistent Volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Kubernetes StorageClasses](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [Kubernetes Volume Snapshots](https://kubernetes.io/docs/concepts/storage/volume-snapshots/)
- [Kubernetes Volumes](https://kubernetes.io/docs/concepts/storage/volumes/)
- [Pod lifecycle and restart policies](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)
- [Defining recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_planning_for_recovery_objective_defined_recovery.html)

---

[← Previous · 034](034-volume-expansion-snapshots-and-storage-lifecycle.md) · [Chapter index](../README.md) · [Next · Chapter 036 — ConfigMaps and Secrets →](036-configmaps-and-secrets.md)
