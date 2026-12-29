# Chapter 033 — Dynamic Provisioning and Volume Access Modes

**Track:** Kubernetes Administration · **Part 07 — Kubernetes Storage**  
**Status:** Draft — documentation and offline checks complete, live validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, platform engineers  
**Prerequisites:** Chapters 031–032; kubectl, PowerShell 7.3+ on Windows and a disposable cluster with native CSI provisioning

## 1. Production scenario

A PostgreSQL Pod uses a dynamically provisioned block disk. During a rollout, an additional Pod tries to mount the same PVC. An engineer assumes ReadWriteOnce (RWO) means only one Pod can write, but two Pods scheduled on the same node may both mount the volume. A separate RWX claim stays Pending because the selected driver does not support shared writable mounts.

The administrator must choose the right access mode, identify actual driver capabilities, prevent simultaneous database writers, and troubleshoot binding and attachment safely.

### Learning objectives

1. Trace dynamic provisioning from PVC through StorageClass to PV and backend.
2. Distinguish RWO, ROX, RWX and RWOP.
3. Understand access modes as volume capabilities, not user-level file permissions.
4. Verify binding, access-mode compatibility and topology.
5. Explain Filesystem versus Block volumeMode.
6. Diagnose multi-attach, unsatisfied PVC and shared-volume failures.
7. Complete seven labs and produce production acceptance evidence.

## 2. Dynamic provisioning architecture

A PVC can bind to existing storage or trigger provisioning. Check which happened before attributing a successful mount to the provisioner.

```mermaid
flowchart TD
  A[PVC requests a class and access mode] --> B{Binding mode}
  B -->|Immediate| C[Match or provision storage]
  B -->|WaitForFirstConsumer| D[Scheduler considers consumer placement]
  D --> C
  C --> E[Bound PV and PVC]
  E --> F[Attach if required and publish on node]
  F --> G[Pod uses filesystem or device]
```

A PVC requests storage size, access modes, volumeMode and a StorageClass. For dynamic provisioning, the external provisioner requests storage from the CSI controller and creates a PV representing that asset. The scheduler accounts for binding mode and topology. Kubelet and CSI node components handle staging and publishing. A `Bound` PVC does not guarantee a healthy attachment or filesystem.

## 3. Access modes and guarantees

| Mode | Meaning | Common fit | Caveat |
|---|---|---|---|
| ReadWriteOnce (RWO) | Read/write mount by a single node | Single-node-attached block disk | Multiple Pods on that node may mount it |
| ReadOnlyMany (ROX) | Read-only mount by many nodes | Shared reference data | Driver must support |
| ReadWriteMany (RWX) | Read/write mount by many nodes | Shared filesystems | Application must handle concurrent writes |
| ReadWriteOncePod (RWOP) | Read/write use by one Pod cluster-wide | Single-writer CSI workload | Requires CSI support and compatible sidecars |

RWOP became stable in Kubernetes 1.29. It is CSI-only and must be the sole requested mode. Check driver support and applicable sidecar minimums of csi-provisioner v3.0.0, csi-attacher v3.3.0 and csi-resizer v1.3.0. A second Pod cannot use an active RWOP claim even as a reader. Multiple containers inside the owning Pod can still share the mount. **None of these modes provides application-level transaction fencing, distributed locks, or a database consistency guarantee.**

`volumeMounts.readOnly: true` controls a container mount and is distinct from the PV/PVC access mode. Read-only mounts do not make the underlying storage immutable. RWO, ROX and RWX describe matching and mounting capabilities. ROX alone does not enforce write protection. For a reader, explicitly request a read-only mount and verify the effective mount flags. For the backend itself, also enforce the appropriate storage permissions.

On Linux a read-only mount can still contain writable submounts. The lab checks only the mount at `/data`. Recursive read-only behavior needs compatible kernel and runtime support, `readOnly: true` and the appropriate `recursiveReadOnly` setting. Inspect nested mounts separately.

## 4. Lab setup and safety

Use an isolated cluster and approved classes for 1Gi filesystem claims. Four successful exercises can allocate four separate volumes. Confirm minimum billable sizes, quotas, retention, cost and disposal ownership first. Select classes by documented backend capability. The same class need not support every mode. Standard kind local-path provisioning is insufficient evidence of CSI behavior. Mark unsupported optional exercises Skipped and record the driver documentation. A failed test on a supported platform needs investigation.

Run the blocks in order from one PowerShell session. Supply a dedicated kubeconfig containing only the approved lab context. Compare the endpoint and kube-system namespace UID against your lab inventory before continuing. Stop on an unexpected result.

```powershell
$labConfig = (Resolve-Path -LiteralPath (Read-Host 'Lab kubeconfig path') -ErrorAction Stop).Path
$ctx = Read-Host 'Exact disposable cluster context'
$contexts = @(kubectl --kubeconfig $labConfig config get-contexts -o name)
if ($LASTEXITCODE -ne 0 -or !$ctx -or $contexts.Count -ne 1 -or $contexts[0] -cne $ctx) {
    throw 'Check dedicated kubeconfig and context'
}
function Invoke-Ch033Kubectl {
    & kubectl --kubeconfig $labConfig --context $ctx @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
Invoke-Ch033Kubectl cluster-info
Invoke-Ch033Kubectl version
Invoke-Ch033Kubectl get nodes -o wide
$clusterUid = Invoke-Ch033Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
Write-Host "Cluster UID $clusterUid"
Invoke-Ch033Kubectl get storageclasses
Invoke-Ch033Kubectl get csidrivers
Invoke-Ch033Kubectl get csinodes
```

Use a new namespace and keep the generated files and UID records in the same session. Stop if an unrelated resource appears. These exercises assume Linux nodes, the default scheduler and permission to inspect cluster storage metadata.

```powershell
$folder = New-Item -ItemType Directory -Path .\k8s-ch033 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$lab = Invoke-Ch033Kubectl create namespace ch033 -o json | ConvertFrom-Json
$nsUid = $lab.metadata.uid
$claims = @{}
$consumers = @{}
function Assert-Ch033Lab {
    $id = Invoke-Ch033Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
    $ns = Invoke-Ch033Kubectl get namespace ch033 -o jsonpath='{.metadata.uid}'
    if (!$nsUid -or $ns -ne $nsUid -or !$clusterUid -or $id -ne $clusterUid) { throw 'Lab identity changed' }
}
Assert-Ch033Lab
```

## 5. Lab 1 — Dynamically provision an RWO PVC

Use this helper for each new claim. It records the pre-existing PV identities and refuses a class with an available static candidate. Review the selected class before submitting the claim. The double-quoted PowerShell here-string substitutes the selected values.

```powershell
function New-Ch033Claim {
    param([string]$Name, [string]$Mode, [string]$ClassName)
    Assert-Ch033Lab
    if ($ClassName -cnotmatch '^[a-z0-9][a-z0-9.-]*$' -or $claims.ContainsKey($Name)) { throw 'Check claim or class' }
    $sc = Invoke-Ch033Kubectl get storageclass $ClassName -o json | ConvertFrom-Json
    Invoke-Ch033Kubectl get csidriver $sc.provisioner
    $inventory = (Invoke-Ch033Kubectl get pv -o json | ConvertFrom-Json).items
    if ($inventory | Where-Object { $_.spec.storageClassName -eq $ClassName -and $_.status.phase -ne 'Bound' }) {
        throw 'Review existing volumes for this class'
    }
    $file = ".\$Name.yaml"
@"
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: $Name
  namespace: ch033
spec:
  storageClassName: "$ClassName"
  accessModes: [$Mode]
  volumeMode: Filesystem
  resources:
    requests:
      storage: 1Gi
"@ | Set-Content -Encoding ascii $file -ErrorAction Stop
    $c = Invoke-Ch033Kubectl create -f $file -o json | ConvertFrom-Json
    $claims[$Name] = @{uid=$c.metadata.uid; mode=$Mode; sc=$sc; prior=@($inventory.metadata.uid)}
    if ($sc.volumeBindingMode -eq 'Immediate') {
        Invoke-Ch033Kubectl -n ch033 wait '--for=jsonpath={.status.phase}=Bound' "pvc/$Name" --timeout=300s
    }
    Invoke-Ch033Kubectl -n ch033 describe pvc $Name
}
$rwoClass = Read-Host 'Approved RWO class'
Invoke-Ch033Kubectl get storageclass $rwoClass -o yaml
```

Check the provisioner, binding mode and reclaim policy. Run the next command only after confirming the class and cost.

```powershell
New-Ch033Claim rwo-data ReadWriteOnce $rwoClass
```

Immediate provisioning should bind without a Pod. With WaitForFirstConsumer, continue to Lab 2 even if the claim is Pending. A consumer supplies the scheduling constraints needed to choose suitable storage.

## 6. Lab 2 — First consumer and persistence

Define these helpers once. All Pods sleep until you issue an explicit probe. A node selector constrains placement without bypassing scheduling. The read-only flag applies at both the volume source and the container mount.

```powershell
function New-Ch033Pod {
    param([string]$Name, [string]$Claim, [bool]$ReadOnly, [string]$Hostname = '')
    Assert-Ch033Lab
    if ($consumers.ContainsKey($Name) -or !$claims.ContainsKey($Claim)) { throw 'Check Pod and claim names' }
    $current = Invoke-Ch033Kubectl -n ch033 get pvc $Claim -o jsonpath='{.metadata.uid}'
    if ($current -ne $claims[$Claim].uid) { throw 'Claim changed' }
    $selector = if ($Hostname) { @{ 'kubernetes.io/hostname'=$Hostname } | ConvertTo-Json -Compress } else { '{}' }
    $ro = $ReadOnly.ToString().ToLowerInvariant()
    $file = ".\$Name.yaml"
@"
apiVersion: v1
kind: Pod
metadata:
  name: $Name
  namespace: ch033
spec:
  nodeSelector: $selector
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 36000"]
      volumeMounts:
        - name: data
          mountPath: /data
          readOnly: $ro
  volumes:
    - name: data
      persistentVolumeClaim:
        claimName: $Claim
        readOnly: $ro
"@ | Set-Content -Encoding ascii $file -ErrorAction Stop
    $p = Invoke-Ch033Kubectl create -f $file -o json | ConvertFrom-Json
    $consumers[$Name] = @{uid=$p.metadata.uid; claim=$Claim; ro=$ReadOnly}
}
function Assert-Ch033Volume {
    param([string]$Claim)
    Assert-Ch033Lab
    $record = $claims[$Claim]
    $c = Invoke-Ch033Kubectl -n ch033 get pvc $Claim -o json | ConvertFrom-Json
    if ($c.metadata.deletionTimestamp -or $c.spec.volumeMode -ne 'Filesystem' -or
        !$record.uid -or $c.metadata.uid -ne $record.uid -or $c.status.phase -ne 'Bound' -or
        !$c.spec.volumeName -or $c.spec.storageClassName -ne $record.sc.metadata.name -or
        ($c.spec.accessModes -join ',') -ne $record.mode) { throw 'Unexpected claim' }
    $v = Invoke-Ch033Kubectl get pv $c.spec.volumeName -o json | ConvertFrom-Json
    if (!$v.metadata.uid -or $v.metadata.deletionTimestamp -or
        $v.spec.claimRef.namespace -ne 'ch033' -or $v.spec.claimRef.name -ne $Claim -or
        $record.prior -contains $v.metadata.uid -or $v.status.phase -ne 'Bound' -or
        $v.spec.claimRef.uid -ne $record.uid -or $v.spec.csi.driver -ne $record.sc.provisioner -or
        !$v.spec.csi.volumeHandle -or $v.spec.accessModes -notcontains $record.mode -or
        $v.spec.volumeMode -ne 'Filesystem' -or $v.spec.storageClassName -ne $c.spec.storageClassName -or
        $v.spec.persistentVolumeReclaimPolicy -ne $record.sc.reclaimPolicy) { throw 'Check PV origin and policy' }
    if (!$record.pvUid) { Invoke-Ch033Kubectl -n ch033 describe pvc $Claim | Out-Host }
    if ($record.pvUid -and ($v.metadata.uid -ne $record.pvUid -or $v.spec.csi.volumeHandle -cne $record.handle)) {
        throw 'Backing volume changed'
    }
    $record.pvUid = $v.metadata.uid
    $record.pv = $v.metadata.name
    $record.handle = $v.spec.csi.volumeHandle
    Write-Host "$Claim $($record.mode) PV=$($record.pv) reclaim=$($v.spec.persistentVolumeReclaimPolicy)"
}
function Wait-Ch033Pod {
    param([string]$Name)
    $entry = $consumers[$Name]
    Invoke-Ch033Kubectl -n ch033 wait --for=condition=Ready "pod/$Name" --timeout=300s | Out-Host
    $p = Invoke-Ch033Kubectl -n ch033 get pod $Name -o json | ConvertFrom-Json
    $data = @($p.spec.volumes | Where-Object name -eq data)
    $mount = @($p.spec.containers[0].volumeMounts | Where-Object mountPath -eq /data)
    if ($mount.Count -ne 1 -or $mount[0].name -ne 'data' -or [bool]$mount[0].readOnly -ne $entry.ro) {
        throw 'Unexpected mount'
    }
    if (!$entry.uid -or $p.metadata.uid -ne $entry.uid -or $p.metadata.deletionTimestamp -or
        $data.Count -ne 1 -or $data[0].persistentVolumeClaim.claimName -ne $entry.claim -or
        [bool]$data[0].persistentVolumeClaim.readOnly -ne $entry.ro) { throw 'Unexpected Pod' }
    Assert-Ch033Volume $entry.claim
    return $p.spec.nodeName
}
function Remove-Ch033Pod {
    param([string]$Name)
    Assert-Ch033Lab
    $id = Invoke-Ch033Kubectl -n ch033 get pod $Name -o jsonpath='{.metadata.uid}'
    if (!$id -or $id -ne $consumers[$Name].uid) { throw 'Unexpected Pod identity' }
    Invoke-Ch033Kubectl -n ch033 delete pod $Name --timeout=180s
    $consumers.Remove($Name)
}
New-Ch033Pod writer rwo-data $false
$originalNode = Wait-Ch033Pod writer
Invoke-Ch033Kubectl -n ch033 describe pvc rwo-data
Invoke-Ch033Kubectl -n ch033 get pod writer -o wide
```

Compare the new PV identity, provisioning events and driver with a provider creation record. Stop if the volume's origin is uncertain. Keep handles private. Use a fresh marker on this disposable filesystem only.

```powershell
function Write-Ch033Marker {
    param([string]$Name, [string]$File)
    $null = Wait-Ch033Pod $Name
    Invoke-Ch033Kubectl -n ch033 exec $Name '--' sh -ec 'set -C; echo "$1" > "/data/$2"' probe $token $File
}
function Test-Ch033Marker {
    param([string]$Name, [string]$File)
    $null = Wait-Ch033Pod $Name
    $value = Invoke-Ch033Kubectl -n ch033 exec $Name '--' cat "/data/$File"
    if (!$token -or @($value).Count -ne 1 -or [string]$value -cne $token) { throw 'Marker mismatch' }
}
$token = [guid]::NewGuid().ToString()
Write-Ch033Marker writer marker.txt
Test-Ch033Marker writer marker.txt
$oldUid = $consumers['writer'].uid
Remove-Ch033Pod writer
New-Ch033Pod writer rwo-data $false
$writerNode = Wait-Ch033Pod writer
if ($consumers['writer'].uid -eq $oldUid) { throw 'Expected a different Pod UID' }
Test-Ch033Marker writer marker.txt
Write-Host "Original node $originalNode, replacement node $writerNode"
```

The second Pod reads without rewriting the file. Compare the Pod UIDs and node names. This establishes persistence across Pod recreation only. It does not establish a backup, replication or safe database failover.

## 7. Lab 3 — Same-node RWO and a read-only mount

Use the replacement writer's actual hostname label. A node name and its hostname label can differ. Verify the second Pod is on the same node and the original writer remains Ready.

```powershell
function Get-Ch033Hostname {
    param([string]$Node)
    $item = Invoke-Ch033Kubectl get node $Node -o json | ConvertFrom-Json
    $label = $item.metadata.labels.'kubernetes.io/hostname'
    if (!$label) { throw 'No hostname label' }
    return $label
}
function Test-Ch033ReadOnly {
    param([string]$Name)
    $null = Wait-Ch033Pod $Name
    $mounts = Invoke-Ch033Kubectl -n ch033 exec $Name '--' cat /proc/mounts
    $dataMount = @($mounts | Where-Object { ($_ -split '\s+')[1] -eq '/data' })
    if ($dataMount.Count -ne 1 -or (($dataMount[0] -split '\s+')[3] -split ',') -notcontains 'ro') {
        throw 'Read-only mount not verified'
    }
    $dataMount | Out-Host
}
New-Ch033Pod second-reader rwo-data $true (Get-Ch033Hostname $writerNode)
$readerNode = Wait-Ch033Pod second-reader
if ($readerNode -ne $writerNode) { throw 'Node mismatch' }
Test-Ch033ReadOnly second-reader
Test-Ch033Marker second-reader marker.txt
Test-Ch033Marker writer marker.txt
Invoke-Ch033Kubectl -n ch033 get pods -o wide
Remove-Ch033Pod second-reader
```

A successful result shows two Pods using one RWO claim on the same node, with one reader explicitly read-only. It does not test simultaneous writes. If the second Pod cannot mount, inspect its events, driver capabilities and scheduling constraints. Record the limitation before removing the test Pod. A failure alone does not establish single-Pod exclusivity.

## 8. Lab 4 — RWOP exclusion and handoff

Use a separate approved RWOP class and claim. Both Pods request a writable mount but start only a sleep process. Keep their priority equal. Do not force-delete the owner or attach a production database.

```powershell
$rwopClass = Read-Host 'Approved RWOP class'
Invoke-Ch033Kubectl get storageclass $rwopClass -o yaml
New-Ch033Claim rwop-data ReadWriteOncePod $rwopClass
New-Ch033Pod rwop-owner rwop-data $false
$ownerNode = Wait-Ch033Pod rwop-owner
Invoke-Ch033Kubectl -n ch033 describe pvc rwop-data
```

Confirm fresh provisioning before writing. Constrain the contender to the same node so a cross-node attachment conflict cannot explain the result.

```powershell
Write-Ch033Marker rwop-owner owner.txt
New-Ch033Pod rwop-contender rwop-data $false (Get-Ch033Hostname $ownerNode)
Invoke-Ch033Kubectl -n ch033 describe pod rwop-contender
Invoke-Ch033Kubectl -n ch033 get events --sort-by=.metadata.creationTimestamp
Test-Ch033Marker rwop-owner owner.txt
```

Wait for reconciliation and inspect the contender's conditions and events again. Require a scheduling or mount conflict that explicitly identifies the in-use RWOP claim. A Pending phase, image pull failure or insufficient resources is inconclusive. If both Pods become Ready concurrently, stop, preserve evidence and investigate. Do not issue writes from the contender.

Run the handoff only after capturing evidence of exclusion.

```powershell
$other = Invoke-Ch033Kubectl -n ch033 get pod rwop-contender -o json | ConvertFrom-Json
$claimId = $claims['rwop-data'].uid
$owner = Get-Ch033Hostname $ownerNode
if (!$claimId -or !$consumers['rwop-contender'].uid -or $other.metadata.deletionTimestamp -or
    $other.metadata.uid -ne $consumers['rwop-contender'].uid -or $other.status.phase -ne 'Pending' -or
    $other.spec.nodeSelector.'kubernetes.io/hostname' -cne $owner -or
    $other.spec.volumes.persistentVolumeClaim.claimName -notcontains 'rwop-data') {
    throw 'Inspect the contender before handoff'
}
$events = Invoke-Ch033Kubectl -n ch033 get events --field-selector "involvedObject.uid=$($other.metadata.uid)" -o json | ConvertFrom-Json
$conflict = @($events.items | Where-Object {
    $_.involvedObject.uid -ceq $other.metadata.uid -and $_.reason -in 'FailedScheduling','FailedMount','FailedAttachVolume' -and
    $_.message -match 'ReadWriteOncePod|RWOP' -and $_.message -match 'in[- ]use|already used|conflict'
})
if (!$conflict.Count) { throw 'Capture a UID-specific RWOP conflict. Other wording requires manual diagnosis.' }
$conflict | Format-Table reason,message -Wrap
Test-Ch033Marker rwop-owner owner.txt
Remove-Ch033Pod rwop-owner
$nextNode = Wait-Ch033Pod rwop-contender
if ($nextNode -ne $ownerNode) { throw 'Unexpected handoff node' }
Test-Ch033Marker rwop-contender owner.txt
Remove-Ch033Pod rwop-contender
```

The same contender should become Ready after normal owner termination and read the original marker. This positive control helps rule out a permanently unschedulable Pod. Leave the claim for section 14.

## 9. Lab 5 — Two-node RWX and ROX tests

Each optional exercise needs two distinct eligible Linux nodes. Inspect the node list, taints, capacity and topology. Use node names from that inventory. For a delayed class, the first consumer triggers provisioning.

```powershell
Invoke-Ch033Kubectl get nodes -L 'kubernetes.io/hostname,topology.kubernetes.io/zone'
$nodeA = Read-Host 'First eligible node name'
$nodeB = Read-Host 'Second eligible node name'
$hostA = Get-Ch033Hostname $nodeA
$hostB = Get-Ch033Hostname $nodeB
if ($nodeA -eq $nodeB -or $hostA -eq $hostB) { throw 'Need two distinct hosts' }
function Assert-Ch033Pair {
    param([string]$First, [string]$Second)
    $a = Wait-Ch033Pod $First
    $b = Wait-Ch033Pod $Second
    if ($a -ne $nodeA -or $b -ne $nodeB -or $a -eq $b) { throw 'Verify placement' }
    Invoke-Ch033Kubectl -n ch033 get pods -o wide
}
```

### RWX

Use a driver supporting dynamic RWX filesystem provisioning. Verify the new claim and storage origin before the second block.

```powershell
$rwxClass = Read-Host 'Approved RWX class'
Invoke-Ch033Kubectl get storageclass $rwxClass -o yaml
New-Ch033Claim shared-data ReadWriteMany $rwxClass
New-Ch033Pod share-a shared-data $false $hostA
$null = Wait-Ch033Pod share-a
New-Ch033Pod share-b shared-data $false $hostB
Assert-Ch033Pair share-a share-b
Invoke-Ch033Kubectl -n ch033 describe pvc shared-data
```

```powershell
Write-Ch033Marker share-a from-a.txt
Test-Ch033Marker share-b from-a.txt
Write-Ch033Marker share-b from-b.txt
Test-Ch033Marker share-a from-b.txt
Assert-Ch033Pair share-a share-b
```

Separate filenames demonstrate visibility in both directions while both mounts are active. They do not exercise locking, atomic updates to the same file or database coordination. If reads lag, capture the delay and check backend cache semantics.

### ROX

Run only if the backend supports a new dynamically provisioned ROX filesystem. Some drivers require a prepopulated source or do not offer ROX at all. Record that constraint and skip this specific test. Never substitute an existing data volume.

```powershell
$roxClass = Read-Host 'Approved ROX class'
Invoke-Ch033Kubectl get storageclass $roxClass -o yaml
New-Ch033Claim readonly-data ReadOnlyMany $roxClass
New-Ch033Pod read-a readonly-data $true $hostA
$null = Wait-Ch033Pod read-a
New-Ch033Pod read-b readonly-data $true $hostB
Assert-Ch033Pair read-a read-b
Invoke-Ch033Kubectl -n ch033 describe pvc readonly-data
foreach ($reader in 'read-a','read-b') {
    Test-Ch033ReadOnly $reader
    Invoke-Ch033Kubectl -n ch033 exec $reader '--' ls -ld /data
}
```

Require two distinct nodes, one bound ROX claim and an effective read-only mount in each container. This checks mount behavior only. It cannot establish that some other client lacks write permission to the underlying storage.

## 10. Lab 6 — Filesystem versus raw Block

Filesystem volumes use `volumeMounts`. Raw block uses `volumeDevices` and gives a device-aware application a device path. Volume mode and access mode answer different questions. A block-backed disk can be presented to an application as a filesystem.

Read the following paired objects as a design example only. The class is fictitious. Do not submit them. Identify the matching claim, the volume name and the container device path.

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: raw-block-claim
  namespace: ch033
spec:
  storageClassName: example-block
  volumeMode: Block
  accessModes: [ReadWriteOnce]
  resources:
    requests:
      storage: 1Gi
---
apiVersion: v1
kind: Pod
metadata:
  name: raw-example
  namespace: ch033
spec:
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 36000"]
      volumeDevices:
        - name: raw
          devicePath: /dev/labdisk
  volumes:
    - name: raw
      persistentVolumeClaim:
        claimName: raw-block-claim
```

A filesystem PV is incompatible with this raw claim. Check vendor documentation for Block support. Do not format a device or write test bytes. Record this exercise as a design review only.

## 11. Lab 7 — Diagnose a classless Pending claim

Use a unique selector and explicitly disable default-class assignment. This avoids a large quota request and makes the mismatch independent of capacity. A nonempty PVC selector prevents dynamic provisioning.

```powershell
Assert-Ch033Lab
$nonce = [guid]::NewGuid().ToString()
if (Invoke-Ch033Kubectl get pv -l "ch033-test=$nonce" -o name) { throw 'Unexpected candidate' }
@"
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: impossible
  namespace: ch033
spec:
  storageClassName: ""
  selector:
    matchLabels:
      ch033-test: "$nonce"
  accessModes: [ReadWriteOnce]
  resources:
    requests:
      storage: 1Gi
"@ | Set-Content -Encoding ascii .\impossible.yaml -ErrorAction Stop
$bad = Invoke-Ch033Kubectl create -f .\impossible.yaml -o json | ConvertFrom-Json
Start-Sleep 10
Invoke-Ch033Kubectl -n ch033 describe pvc impossible
Invoke-Ch033Kubectl -n ch033 get events --sort-by=.metadata.creationTimestamp
Invoke-Ch033Kubectl get pv -l "ch033-test=$nonce"
```

A new claim can be briefly Pending during reconciliation. Confirm the missing candidate and capture binder events before removing only this claim. If admission rejected it, record the admission failure separately.

```powershell
Assert-Ch033Lab
$check = Invoke-Ch033Kubectl -n ch033 get pvc impossible -o json | ConvertFrom-Json
if (!$bad.metadata.uid -or $check.metadata.uid -ne $bad.metadata.uid -or
    $check.status.phase -ne 'Pending' -or $check.spec.volumeName -or
    $check.spec.storageClassName -cne '' -or $check.spec.selector.matchLabels.'ch033-test' -ne $nonce) {
    throw 'Unexpected negative control'
}
Invoke-Ch033Kubectl -n ch033 delete pvc impossible --timeout=120s
Test-Ch033Marker writer marker.txt
```

## 12. Production troubleshooting runbook

1. **Scope:** identify namespace, PVC, PV, StorageClass, CSI driver, Pod and node.
2. **Check binding:** `kubectl describe pvc`; inspect events, requested mode, capacity, class, selector and volumeMode.
3. **Check scheduling:** inspect Pod events, zone topology and binding mode.
4. **Check attachment:** inspect VolumeAttachment and CSI controller logs where applicable.
5. **Check mount:** inspect kubelet-facing Pod events, CSI node plugin, filesystem and permissions.
6. **Check concurrent use:** identify all Pods referencing the PVC; check RWOP versus RWO semantics and existing writers.
7. **Recover narrowly:** resolve the actual scheduling, attach or driver issue; do not remove PV protection finalizers or force-detach without fencing.
8. **Validate:** confirm read/write operation, application integrity, and that unauthorized concurrent access remains blocked where required.

### Useful commands

```powershell
Invoke-Ch033Kubectl -n ch033 get 'pvc,pods' -o wide
Invoke-Ch033Kubectl -n ch033 describe pvc rwo-data
Invoke-Ch033Kubectl -n ch033 describe pod writer
Invoke-Ch033Kubectl -n ch033 get events --sort-by=.metadata.creationTimestamp
Invoke-Ch033Kubectl get pv -o wide
Invoke-Ch033Kubectl get volumeattachments
Invoke-Ch033Kubectl get 'csidrivers,csinodes'
```

## 13. Production design guidance

- Use RWOP when single-Pod volume access is required **and supported**, but also implement application-level fencing for stateful failover.
- Use RWX only for workloads designed for shared filesystem concurrency.
- Do not interpret RWO as a one-writer-per-cluster guarantee.
- Select StorageClass by durability, IOPS, throughput, topology, encryption, cost and restore requirements.
- Prefer `WaitForFirstConsumer` for zonal storage when supported.
- Monitor PVC Pending duration, provisioner failures, attach/mount errors, volume capacity and storage latency.
- Establish reclaim policy, backup, snapshots, restore drills and deletion approval.
- Avoid sharing a database data directory between independently running writers.
- Audit workload controllers for accidental overlapping rollouts that could create concurrent storage users.

## 14. Cleanup

Keep the same PowerShell session. Inspect every claim, its actual reclaim policy and the provider's storage record before deletion. Delete can permanently destroy the backend. Retain can leave a billable asset. If a claim never bound, or a test stopped before identity checks completed, investigate it separately. Do not bulk-delete the namespace as a shortcut.

```powershell
Assert-Ch033Lab
Invoke-Ch033Kubectl -n ch033 get 'pods,pvc' -o wide
foreach ($claimName in $claims.Keys) {
    Assert-Ch033Volume $claimName
    Invoke-Ch033Kubectl get pv ($claims[$claimName].pv) -o wide
}
```

Save evidence first. Confirm that every tracked Pod is a disposable lab consumer. The copy of the key list lets the helper remove each entry safely during iteration.

```powershell
foreach ($podName in @($consumers.Keys)) { Remove-Ch033Pod $podName }
Invoke-Ch033Kubectl -n ch033 get 'pods,pvc'
```

Release one reviewed claim at a time. Run this block separately for each claim whose data can be discarded. Check that no controller can recreate a consumer.

```powershell
$chosen = Read-Host 'Exact disposable claim name reviewed for release'
if (!$claims.ContainsKey($chosen)) { throw 'Untracked claim' }
Assert-Ch033Volume $chosen
if (Invoke-Ch033Kubectl -n ch033 get pods -o name) { throw 'Consumers remain' }
$entry = $claims[$chosen]
$policy = $entry.sc.reclaimPolicy
if ($policy -notin 'Delete','Retain') { throw 'Review reclaim policy' }
Invoke-Ch033Kubectl -n ch033 delete pvc $chosen --timeout=180s
if ($policy -eq 'Delete') {
    Invoke-Ch033Kubectl wait --for=delete "pv/$($entry.pv)" --timeout=300s
} else {
    Invoke-Ch033Kubectl wait '--for=jsonpath={.status.phase}=Released' "pv/$($entry.pv)" --timeout=180s
    $retained = Invoke-Ch033Kubectl get pv $entry.pv -o json | ConvertFrom-Json -ErrorAction Stop
    if ($retained.metadata.deletionTimestamp -or $retained.status.phase -ne 'Released' -or
        $retained.metadata.uid -ne $entry.pvUid -or $retained.spec.claimRef.uid -ne $entry.uid -or
        $retained.spec.persistentVolumeReclaimPolicy -ne 'Retain' -or
        $retained.spec.csi.volumeHandle -cne $entry.handle) {
        throw 'Retained volume changed. Stop and reconcile the provider inventory.'
    }
}
```

Confirm Delete outcomes with the provider. For Retain, record the original PV UID, backend identity, reclamation owner and remaining cost. Never force-detach a volume or remove protection finalizers to make cleanup finish. Inspect other resource types before deleting the namespace. The final check covers only Pods and PVCs.

```powershell
Assert-Ch033Lab
if (Invoke-Ch033Kubectl -n ch033 get 'pods,pvc' -o name) { throw 'Lab resources remain' }
Invoke-Ch033Kubectl delete namespace ch033 --timeout=180s
```

## 15. Acceptance checklist

Record UTC times, cluster and driver versions, class, Pod UIDs, nodes, claim and PV UIDs, events, marker results and cleanup disposition. Redact sensitive identifiers. Use Pass, Fail, Blocked, Skipped or Not Run for each row. Attach support evidence for a skip.

| Exercise | Evidence required |
|---|---|
| Dynamic RWO | New CSI volume, claim mapping and creation evidence |
| Replacement | Changed Pod UID, unchanged claim and PV identities, matching token |
| Same-node RWO | Writer and reader simultaneously Ready on the same node, read-only reader and matching marker |
| RWOP | Explicit conflict while owner runs, then same contender succeeds and reads the token |
| RWX | Distinct nodes, simultaneous mounts and successful cross-reads in both directions |
| ROX | Distinct nodes, matching ROX claim and both mounts verified read-only |
| Raw Block | Design explanation and documented driver capability only |
| Pending control | No matching PV, binder diagnosis and healthy original writer |
| Cleanup | Reclaim policy, backend disposition, residual costs and namespace state |

### Knowledge check and answers

1. **Can a rolling update overlap database writers on RWO storage?** Yes. Two Pods on one node may share the volume. Use a safe rollout and application fencing.
2. **Does a Pending contender prove RWOP?** No. Confirm the conflict reason and successful handoff after the original owner stops.
3. **Does a read-only RWO mount demonstrate ROX support?** No. It tests one container's mount. ROX requires a compatible volume and multi-node read-only capability.
4. **Can RWX make a shared PostgreSQL data directory safe for independent servers?** No. Filesystem accessibility cannot coordinate database writers.
5. **Why avoid assigning nodeName directly?** It bypasses scheduler placement and can defeat delayed binding or invalidate a scheduling test.

**Status:** Draft. Documentation and offline checks complete. Driver-specific provisioning, concurrent access, handoff, cleanup and independent review remain pending.

## 16. References

- [Kubernetes Persistent Volumes and access modes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/#access-modes)
- [StorageClasses and delayed binding](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [Read-only mounts](https://kubernetes.io/docs/concepts/storage/volumes/#read-only-mounts)
- [Assigning Pods to nodes](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/)
- [Volume modes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/#volume-mode)

---

[← Previous · 032](032-storageclasses-and-csi-drivers.md) · [Chapter index](../README.md) · [Next · Chapter 034 — Volume Expansion, Snapshots and Storage Lifecycle →](034-volume-expansion-snapshots-and-storage-lifecycle.md)
