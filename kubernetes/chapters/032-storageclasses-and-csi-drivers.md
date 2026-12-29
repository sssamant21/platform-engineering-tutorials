# Chapter 032 — StorageClasses and CSI Drivers

**Track:** Kubernetes Administration · **Part 07 — Kubernetes Storage**  
**Status:** Draft — documentation and offline checks complete, live validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, platform engineers  
**Prerequisites:** Chapter 031, kubectl, PowerShell 7.3+, disposable Kubernetes cluster with an installed CSI provisioner for dynamic provisioning labs

## 1. Production scenario

A database Pod managed by a StatefulSet remains Pending because its PVC cannot be provisioned. Another Pod has a bound claim but shows ContainerCreating with FailedAttachVolume events. An administrator must isolate whether the failure is in the StorageClass, external provisioner, cloud API permissions, topology constraints, CSI controller, CSI node plugin, or backend storage.

### Learning objectives

1. Explain StorageClass and CSI architecture.
2. Inspect provisioner, reclaimPolicy, volumeBindingMode, allowVolumeExpansion, mountOptions and parameters.
3. Understand CSI controller versus node responsibilities and sidecars.
4. Provision a PVC dynamically and verify its backing PV.
5. Compare Immediate and WaitForFirstConsumer binding.
6. Diagnose provisioning, attachment, mounting and expansion problems.
7. Complete seven labs, including failure injection, safe rollback and acceptance evidence.

## 2. Architecture

Follow a dynamically provisioned filesystem volume through two stages. The first creates and binds storage. The second makes it usable by a specific Pod.

```mermaid
flowchart TD
  C[PVC and StorageClass] --> P[External provisioner]
  S[Scheduler selects a candidate node] -. delayed binding .-> P
  P --> D[CSI controller creates volume]
  D --> V[PV bound to PVC]
  V --> A{Attachment required?}
  A -->|Yes| H[Controller publishes to node]
  H --> N[Kubelet and CSI node plugin]
  A -->|No| N
  N --> M[Filesystem mounted for Pod]
```

The controller returns a volume identifier. The external provisioner creates a PV describing that storage and Kubernetes completes binding. Once the node plugin publishes the volume, the application reads and writes through the mounted filesystem. Its I/O does not pass through the provisioner.

A StorageClass is cluster-scoped and defines **how** dynamically requested storage is provisioned. A PVC is namespaced and requests storage. A PV is cluster-scoped and represents the provisioned volume.

CSI separates Kubernetes from storage vendors. The following components cooperate during that lifecycle.

- **CSI controller plugin:** creates/deletes volumes and may attach/detach or expand them.
- **CSI node plugin:** reports node information and handles NodePublishVolume for the workload. Drivers supporting staging also use NodeStageVolume before publishing.
- **external-provisioner:** watches PVC/PV operations and calls CSI CreateVolume/DeleteVolume.
- **external-attacher:** watches VolumeAttachment objects and requests ControllerPublishVolume or ControllerUnpublishVolume for drivers requiring attachment.
- **external-resizer:** handles controller-side expansion when supported.
- **external-snapshotter:** supports snapshot APIs when installed; snapshots are covered later.
- **node-driver-registrar:** registers CSI node plugin with kubelet.

Not every driver implements every capability or uses every sidecar. Inspect actual driver deployments rather than assuming a standard topology.

## 3. StorageClass design

Example only; replace provisioner and parameters with those supported by your CSI driver:

```yaml
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata:
  name: example-csi
provisioner: example.csi.invalid
reclaimPolicy: Delete
volumeBindingMode: WaitForFirstConsumer
allowVolumeExpansion: true
parameters: {}
```

**Do not apply this example.** `example.csi.invalid` is deliberately nonfunctional.

| Field | Meaning | Production implication |
|---|---|---|
| provisioner | Driver/provisioner identity | Must match installed controller |
| reclaimPolicy | Delete or Retain for new PVs | Controls backend deletion behavior |
| volumeBindingMode | Immediate or WaitForFirstConsumer | Determines when topology is selected |
| allowVolumeExpansion | Enables PVC request increase | Driver/filesystem must support expansion |
| parameters | Driver-specific options | May control performance, encryption, tier |
| mountOptions | Filesystem mount options | Invalid options may cause mount failures |

A default StorageClass is indicated by `storageclass.kubernetes.io/is-default-class: "true"`. If multiple defaults exist, Kubernetes uses the most recently created default for claims that need defaulting. Keep one intentional default. `storageClassName: ""` explicitly requests no class, whereas omitting the field can trigger default-class assignment.

When omitted, the StorageClass reclaim policy defaults to Delete and the binding mode defaults to Immediate. Review the actual bound PV before cleanup. Changing a default affects class selection for eligible claims and does not migrate existing storage. Kubernetes does not validate individual mount options for the driver. An unsupported option can surface only at mount time.

## 4. Lab environment and prerequisites

Use a dedicated disposable cluster with a working native CSI driver, its supported StorageClass, and permission to create a test namespace and one temporary cluster-scoped StorageClass. A default kind local-path class does not establish CSI behavior. The hostPath PV from Chapter 031 cannot satisfy this lab. If no compatible CSI lab exists, perform the conceptual review and mark execution blocked.

Use a class supporting 1Gi ReadWriteOnce filesystem claims. Confirm the minimum billable size, quotas, encryption, approved cost and disposal procedure before provisioning. Managed drivers can hide controller Pods. Record the provider's driver version and health evidence in that case. Never install or modify a shared driver for this exercise.

Run the blocks in order from one PowerShell session. Supply a dedicated kubeconfig containing only the approved lab context. Compare the endpoint and kube-system namespace UID against your lab inventory before continuing. Stop on an unexpected result.

```powershell
$labConfig = (Resolve-Path -LiteralPath (Read-Host 'Lab kubeconfig path') -ErrorAction Stop).Path
$ctx = Read-Host 'Exact disposable cluster context'
$contexts = @(kubectl --kubeconfig $labConfig config get-contexts -o name)
if ($LASTEXITCODE -ne 0 -or !$ctx -or $contexts.Count -ne 1 -or $contexts[0] -cne $ctx) {
    throw 'Check dedicated kubeconfig and context'
}
function Invoke-Ch032Kubectl {
    & kubectl --kubeconfig $labConfig --context $ctx @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
Invoke-Ch032Kubectl cluster-info
Invoke-Ch032Kubectl version
Invoke-Ch032Kubectl get nodes -o wide
$clusterUid = Invoke-Ch032Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
Write-Host "Cluster UID $clusterUid"
Invoke-Ch032Kubectl get storageclasses
Invoke-Ch032Kubectl get csidrivers
Invoke-Ch032Kubectl get csinodes
```

## 5. Lab 1 — Inspect CSI and StorageClass capabilities

Choose an existing native CSI class. Record its parameters, published driver support for expansion and topology, and whether its controller requires attachment. A CSIDriver object describes integration settings. A CSINode entry shows registration on that node. Neither alone demonstrates a working provisioner.

```powershell
$sc = Read-Host 'Approved lab StorageClass'
if ($sc -notmatch '^[a-z0-9][a-z0-9.-]*$' -or $sc -eq 'ch032-broken') { throw 'Invalid choice' }
$class = Invoke-Ch032Kubectl get storageclass $sc -o json | ConvertFrom-Json
$driver = $class.provisioner
$mode = $class.volumeBindingMode
Invoke-Ch032Kubectl get storageclass $sc -o yaml
Invoke-Ch032Kubectl get csidriver $driver -o yaml
Invoke-Ch032Kubectl get csinodes -o wide
if ($mode -notin 'Immediate','WaitForFirstConsumer' -or $class.reclaimPolicy -notin 'Delete','Retain') {
    throw 'Review class defaults and effective settings'
}
$inventory = (Invoke-Ch032Kubectl get pv -o json | ConvertFrom-Json).items
$priorIds = @($inventory | ForEach-Object { $_.metadata.uid })
if ($inventory | Where-Object { $_.spec.storageClassName -in $sc,'ch032-broken' }) {
    throw 'Use an isolated class without existing volumes'
}
$folder = New-Item -ItemType Directory -Path .\k8s-ch032 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$lab = Invoke-Ch032Kubectl create namespace ch032 -o json | ConvertFrom-Json
$nsUid = $lab.metadata.uid
function Assert-Ch032Lab {
    $current = Invoke-Ch032Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
    $ns = Invoke-Ch032Kubectl get namespace ch032 -o jsonpath='{.metadata.uid}'
    $currentClass = Invoke-Ch032Kubectl get storageclass $sc -o jsonpath='{.metadata.uid}'
    if (!$nsUid -or $ns -ne $nsUid -or $current -ne $clusterUid -or $currentClass -ne $class.metadata.uid) {
        throw 'Lab identity changed'
    }
}
Assert-Ch032Lab
```

The empty inventory for the selected class is a lab control. A pre-existing matching PV could otherwise satisfy a claim without creating a volume. Record the inventory time. Keep the working directory private.

## 6. Lab 2 — Dynamic PVC provisioning

Set the class explicitly. The double-quoted here-string inserts the verified class name. Quoting the value in YAML also preserves class names that resemble booleans or numbers.

```powershell
@"
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: dynamic-data
  namespace: ch032
spec:
  accessModes: [ReadWriteOnce]
  volumeMode: Filesystem
  storageClassName: "$sc"
  resources:
    requests:
      storage: 1Gi
"@ | Set-Content -Encoding ascii .\ch032-pvc.yaml
Assert-Ch032Lab
Invoke-Ch032Kubectl create --dry-run=server -f .\ch032-pvc.yaml
$claim = Invoke-Ch032Kubectl create -f .\ch032-pvc.yaml -o json | ConvertFrom-Json
$claimUid = $claim.metadata.uid
if (!$claimUid -or $claim.spec.storageClassName -ne $sc) { throw 'Inspect admitted claim' }
if ($mode -eq 'Immediate') {
    Invoke-Ch032Kubectl -n ch032 wait '--for=jsonpath={.status.phase}=Bound' pvc/dynamic-data --timeout=300s
}
Invoke-Ch032Kubectl -n ch032 get pvc dynamic-data -o wide
Invoke-Ch032Kubectl -n ch032 describe pvc dynamic-data
```

With Immediate, investigate provisioning events if binding times out. With WaitForFirstConsumer, a Pending claim without a consumer is expected. Continue to Lab 3 instead of waiting for binding. A server dry run checks API admission only. It does not contact the storage backend to provision a disk.

## 7. Lab 3 — Schedule a consumer and verify the mount

Start a sleeping Pod. Do not write until you have checked the binding, the driver and the volume identity.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: writer
  namespace: ch032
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
        claimName: dynamic-data
'@ | Set-Content -Encoding ascii .\ch032-consumer.yaml
Assert-Ch032Lab
$writer = Invoke-Ch032Kubectl create -f .\ch032-consumer.yaml -o json | ConvertFrom-Json
$writerUid = $writer.metadata.uid
Invoke-Ch032Kubectl -n ch032 wait '--for=jsonpath={.status.phase}=Bound' pvc/dynamic-data --timeout=300s
$pvName = Invoke-Ch032Kubectl -n ch032 get pvc dynamic-data -o jsonpath='{.spec.volumeName}'
if (!$pvName) { throw 'Missing PV' }
$pv = Invoke-Ch032Kubectl get pv $pvName -o json | ConvertFrom-Json
$pvUid = $pv.metadata.uid
$handle = $pv.spec.csi.volumeHandle
$policy = $pv.spec.persistentVolumeReclaimPolicy
function Assert-Ch032Volume {
    Assert-Ch032Lab
    $c = Invoke-Ch032Kubectl -n ch032 get pvc dynamic-data -o json | ConvertFrom-Json
    $v = Invoke-Ch032Kubectl get pv $pvName -o json | ConvertFrom-Json
    if (!$pvUid -or !$handle -or $priorIds -contains $pvUid -or
        $c.metadata.uid -ne $claimUid -or $c.spec.volumeName -ne $pvName -or
        $c.metadata.deletionTimestamp -or $v.metadata.deletionTimestamp -or
        $c.spec.storageClassName -cne $sc -or $c.spec.volumeMode -ne 'Filesystem' -or
        $v.spec.volumeMode -ne 'Filesystem' -or $c.status.phase -ne 'Bound' -or $v.status.phase -ne 'Bound' -or
        $v.metadata.uid -ne $pvUid -or $v.spec.claimRef.uid -ne $claimUid -or
        $v.spec.claimRef.namespace -ne 'ch032' -or $v.spec.claimRef.name -ne 'dynamic-data' -or
        $v.spec.storageClassName -ne $sc -or $v.spec.csi.driver -ne $driver -or
        $v.spec.csi.volumeHandle -cne $handle -or $policy -ne $class.reclaimPolicy -or
        $v.spec.persistentVolumeReclaimPolicy -ne $policy) { throw 'Unexpected storage identity or policy' }
}
function Assert-Ch032Writer {
    Assert-Ch032Volume
    $w = Invoke-Ch032Kubectl -n ch032 get pod writer -o json | ConvertFrom-Json
    $dataVolume = @($w.spec.volumes | Where-Object name -eq data)
    $app = @($w.spec.containers | Where-Object name -eq writer)
    $dataMount = @($app.volumeMounts | Where-Object mountPath -eq /data)
    if ($w.metadata.deletionTimestamp -or $app.Count -ne 1 -or
        $dataMount[0].readOnly -or $dataVolume[0].persistentVolumeClaim.readOnly -or
        !$writerUid -or $w.metadata.uid -ne $writerUid -or $dataVolume.Count -ne 1 -or
        $dataMount.Count -ne 1 -or $dataMount[0].name -ne 'data' -or
        $dataVolume[0].persistentVolumeClaim.claimName -ne 'dynamic-data') { throw 'Unexpected writer' }
}
Assert-Ch032Volume
Invoke-Ch032Kubectl -n ch032 describe pvc dynamic-data
Invoke-Ch032Kubectl get pv $pvName -o yaml
Invoke-Ch032Kubectl -n ch032 wait --for=condition=Ready pod/writer --timeout=300s
Assert-Ch032Writer
```

Correlate the new PV UID and CSI handle with a successful provisioning event or provider creation record for this claim. A CSI source alone can also describe a static PV. Stop if origin or ownership is uncertain. Redact backend identifiers before sharing evidence.

```powershell
Assert-Ch032Writer
$token = [guid]::NewGuid().ToString()
Invoke-Ch032Kubectl -n ch032 exec writer -c writer '--' sh -ec 'test ! -e /data/probe.txt && echo "$1" > /data/probe.txt' writer $token
function Test-Ch032Marker {
    $value = Invoke-Ch032Kubectl -n ch032 exec writer -c writer '--' cat /data/probe.txt
    if (!$token -or @($value).Count -ne 1 -or [string]$value -cne $token) { throw 'Marker mismatch' }
    Invoke-Ch032Kubectl -n ch032 exec writer -c writer '--' df -Pk /data
}
Test-Ch032Marker
```

Record the filesystem block count before expansion. A successful read establishes access to the mounted path. It does not test crash recovery or database consistency.

## 8. Lab 4 — Binding mode and topology

```powershell
$node = Invoke-Ch032Kubectl -n ch032 get pod writer -o jsonpath='{.spec.nodeName}'
Invoke-Ch032Kubectl get node $node --show-labels
$registration = Invoke-Ch032Kubectl get csinode $node -o json | ConvertFrom-Json
$registration.spec.drivers | Where-Object name -eq $driver | Format-List name,topologyKeys,allocatable
$pv.spec.nodeAffinity | ConvertTo-Json -Depth 15
$attachments = (Invoke-Ch032Kubectl get volumeattachments -o json | ConvertFrom-Json).items
$attachments | Where-Object { $_.spec.source.persistentVolumeName -eq $pvName } |
    Select-Object -ExpandProperty status
```

Compare the driver's topology keys, node label values and PV affinity. A zonal disk provisioned immediately in zone A can strand a Pod constrained to zone B. With delayed binding, the scheduler considers the consumer's constraints before provisioning. Setting Pod `nodeName` bypasses the scheduler and can leave the claim pending. Use a node selector or affinity for deliberate placement.

If the driver sets `attachRequired: false`, no VolumeAttachment is expected. A network filesystem may have no zonal affinity. Record the mode you observed. To claim a live comparison, repeat the exercise on a fresh lab with a compatible class using the other mode.

## 9. Lab 5 — Diagnose an unserved provisioner

Create a separate class with an intentionally nonexistent provisioner. It is never marked default. Use create so an existing class cannot be overwritten. If cluster policy disallows this experiment, record it as Blocked.

```powershell
@'
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata:
  name: ch032-broken
provisioner: ch032.example.invalid
reclaimPolicy: Retain
volumeBindingMode: Immediate
'@ | Set-Content -Encoding ascii .\broken-class.yaml
@'
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: broken-data
  namespace: ch032
spec:
  storageClassName: ch032-broken
  accessModes: [ReadWriteOnce]
  resources:
    requests:
      storage: 1Gi
'@ | Set-Content -Encoding ascii .\broken-claim.yaml
Assert-Ch032Writer
$brokenClass = Invoke-Ch032Kubectl create -f .\broken-class.yaml -o json | ConvertFrom-Json
if ($brokenClass.metadata.annotations.'storageclass.kubernetes.io/is-default-class' -eq 'true' -or
    $brokenClass.provisioner -ne 'ch032.example.invalid') { throw 'Unexpected class admission' }
$broken = Invoke-Ch032Kubectl create -f .\broken-claim.yaml -o json | ConvertFrom-Json
foreach ($attempt in 1..3) {
    Start-Sleep 5
    Invoke-Ch032Kubectl -n ch032 get pvc broken-data -o wide
}
Invoke-Ch032Kubectl -n ch032 describe pvc broken-data
Invoke-Ch032Kubectl get storageclass ch032-broken -o yaml
Test-Ch032Marker
```

Compare the class provisioner with the installed controllers. Unlike a delayed claim, this Immediate claim needs no consumer. A short Pending observation by itself is inconclusive. Record the event text, absent provisioner and successful original marker read. Remove only the two objects created for this test.

```powershell
Assert-Ch032Lab
$b = Invoke-Ch032Kubectl -n ch032 get pvc broken-data -o json | ConvertFrom-Json
$bc = Invoke-Ch032Kubectl get storageclass ch032-broken -o json | ConvertFrom-Json
if (!$broken.metadata.uid -or $b.metadata.uid -ne $broken.metadata.uid -or
    !$brokenClass.metadata.uid -or $bc.metadata.uid -ne $brokenClass.metadata.uid -or
    $b.spec.storageClassName -ne 'ch032-broken' -or $b.status.phase -ne 'Pending' -or
    $b.spec.volumeName -or $bc.provisioner -ne 'ch032.example.invalid') { throw 'Stop and investigate' }
Invoke-Ch032Kubectl -n ch032 delete pvc broken-data --timeout=120s
Invoke-Ch032Kubectl delete storageclass ch032-broken --timeout=120s
Assert-Ch032Writer
Test-Ch032Marker
```

## 10. Lab 6 — Optional online expansion

Check the backing filesystem before patching. A directory on a shared filesystem can report the same total block count for both a 1Gi and a 2Gi claim. If the driver only changes the reported capacity, skip the online growth test and record why.

Run this exercise only for a driver and filesystem documented to support **online** expansion from 1Gi to 2Gi, with approved cost and quota. If offline expansion is required, record Skipped and follow the provider's maintenance procedure separately. Do not run this patch on an offline-only driver. A class flag alone does not guarantee success.

```powershell
Assert-Ch032Writer
$liveClass = Invoke-Ch032Kubectl get storageclass $sc -o json | ConvertFrom-Json
$current = Invoke-Ch032Kubectl -n ch032 get pvc dynamic-data -o json | ConvertFrom-Json
$currentPv = Invoke-Ch032Kubectl get pv $pvName -o json | ConvertFrom-Json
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
function Get-Ch032Blocks {
    $lines = @(Invoke-Ch032Kubectl -n ch032 exec writer -c writer '--' df -Pk /data)
    $columns = $lines[-1].Trim() -split '\s+'
    if ($columns.Count -ne 6 -or $columns[-1] -ne '/data' -or $columns[1] -notmatch '^\d+$') {
        throw 'Inspect filesystem mount and df format'
    }
    return [int64]$columns[1]
}
$beforeBlocks = Get-Ch032Blocks
Test-Ch032Marker
$ops = @(
    @{op='test'; path='/metadata/uid'; value=$claimUid}
    @{op='test'; path='/metadata/resourceVersion'; value=$current.metadata.resourceVersion}
    @{op='test'; path='/spec/resources/requests/storage'; value='1Gi'}
    @{op='replace'; path='/spec/resources/requests/storage'; value='2Gi'}
)
$ops | ConvertTo-Json | Set-Content -Encoding ascii .\resize.json
Invoke-Ch032Kubectl -n ch032 patch pvc dynamic-data --type=json --patch-file .\resize.json
Invoke-Ch032Kubectl -n ch032 wait '--for=jsonpath={.status.capacity.storage}=2Gi' pvc/dynamic-data --timeout=300s
Assert-Ch032Writer
Invoke-Ch032Kubectl -n ch032 describe pvc dynamic-data
Invoke-Ch032Kubectl get pv $pvName -o wide
Test-Ch032Marker
$expanded = Invoke-Ch032Kubectl get pv $pvName -o json | ConvertFrom-Json
if ($expanded.metadata.uid -cne $pvUid -or $expanded.spec.claimRef.uid -cne $claimUid -or
    $expanded.metadata.deletionTimestamp -or $expanded.spec.capacity.storage -cne '2Gi') {
    throw 'Verify actual PV capacity and identity before accepting the fixed-size test'
}
$afterBlocks = Get-Ch032Blocks
if ($afterBlocks -le $beforeBlocks) { throw 'Filesystem growth not observed' }
Write-Host "Total blocks grew from $beforeBlocks to $afterBlocks"
```

A resourceVersion test can fail even on a status update. Re-read the claim and repeat the preflight before retrying. If the request already changed, inspect progress instead of resubmitting. A provider can round capacity. Record the actual quantities separately if they differ from this exact 2Gi exercise.

Compare the requested size, PV capacity, PVC status, conditions and the total block count from both filesystem readings. Require growth and an unchanged marker. Filesystem overhead means usable space can be below nominal capacity. If the provider rounds capacity, inspect the actual quantities before classifying a timeout. The fixed wait checks exactly 2Gi.

A timeout does not cancel a resize. Inspect events, resizer logs, quota and node-side filesystem progress. Never edit PV capacity to simulate completion. Kubernetes does not support shrinking an allocated volume. Where supported, a failed expansion request can be retried with a smaller target that still exceeds the current capacity. This is distinct from undoing a successful expansion.

## 11. Lab 7 — CSI incident investigation and recovery acceptance

Use the Lab 5 evidence to explain the Pending claim. Then work through a second case on paper. A PVC is Bound, a node is assigned and the Pod reports FailedAttachVolume. Which components have already succeeded, and where should you look next?

```powershell
Assert-Ch032Writer
Invoke-Ch032Kubectl -n ch032 get 'pod,pvc' -o wide
Invoke-Ch032Kubectl -n ch032 describe pod writer
Invoke-Ch032Kubectl -n ch032 describe pvc dynamic-data
Invoke-Ch032Kubectl -n ch032 get events --sort-by=.metadata.creationTimestamp
Invoke-Ch032Kubectl describe pv $pvName
Invoke-Ch032Kubectl get csidriver $driver -o yaml
Invoke-Ch032Kubectl get csinode $node -o yaml
Invoke-Ch032Kubectl get volumeattachments -o wide
Test-Ch032Marker
```

For a self-managed driver, identify the controller and the node plugin on the writer's node. Use the following optional read-only block for one relevant container at a time. For a managed controller, use provider diagnostics if direct access is unavailable.

```powershell
$driverNs = Read-Host 'Verified driver namespace'
Invoke-Ch032Kubectl -n $driverNs get pods -o wide
$driverPod = Read-Host 'Driver Pod from inventory'
Invoke-Ch032Kubectl -n $driverNs get pod $driverPod -o jsonpath='{.spec.containers[*].name}'
$container = Read-Host 'Relevant container name'
Invoke-Ch032Kubectl -n $driverNs logs $driverPod -c $container --since=15m --tail=100
```

Binding and scheduling have completed in the second case. Check the specific VolumeAttachment, controller events, attachment limits and backend attachment state before investigating filesystem permissions. Preserve timestamps and redact credentials, tenant identifiers and volume handles.

### Recovery guardrails

- Confirm the old writer is fenced before any exceptional detach. Follow the provider's recovery procedure.
- Preserve claims, PVs and protection finalizers while diagnosing the failure.
- Verify backup and restore evidence before storage cleanup.
- Recheck application consistency after recovery. A marker read tests only that file.

## 12. Production troubleshooting matrix

| Symptom | Suspect | First evidence |
|---|---|---|
| PVC Pending with Immediate | Provisioner, class, quota, parameters | PVC events, controller logs |
| PVC Pending with WaitForFirstConsumer | No schedulable consumer, topology | Pod events, scheduler, PV affinity |
| FailedAttachVolume | Driver/cloud API, node conflict | VolumeAttachment, controller logs |
| FailedMount | Node plugin, filesystem, permissions | Pod events, node plugin logs |
| Expansion stuck | Resizer, quota, filesystem | PVC conditions, controller/node logs |
| Unexpected volume deletion | Delete reclaim policy, automation | PV spec, audit and cloud logs |
| Bound PVC, app fails | Mount path, app ownership, I/O errors | Pod mount, app logs, node storage metrics |

## 13. Production design and observability

- Choose CSI driver versions compatible with Kubernetes and provider releases.
- Define StorageClasses by workload needs: latency, IOPS, throughput, replication, topology, encryption and cost.
- Prefer `WaitForFirstConsumer` for topology-sensitive storage where supported.
- Choose `Retain` or `Delete` deliberately; record deletion ownership and approval.
- Monitor CSI controller and node plugin availability, provisioning latency, attach/mount failures, expansion failures, PVC capacity and backend I/O saturation.
- Track cloud API throttling, volume attachment limits, storage quota and zone outages.
- Maintain tested backup/restore, fencing, disaster recovery and rollback procedures.
- Treat encryption, key management and storage access permissions as separate controls.
- Do not change an existing StorageClass and assume already provisioned PVs inherit new settings.

## 14. Cleanup

Only proceed for disposable data after saving evidence and confirming no resize is outstanding. Keep any required data under the owner's retention procedure. Check the actual PV policy and backend handle before stopping the writer.

```powershell
Assert-Ch032Writer
Test-Ch032Marker
Invoke-Ch032Kubectl -n ch032 describe pvc dynamic-data
Invoke-Ch032Kubectl get pv $pvName -o yaml
Write-Host "PV=$pvName policy=$policy"
```

For Delete, removing this claim can permanently destroy the underlying volume. For Retain, the asset usually remains billable. Record the responsible owner and the provider-side cleanup procedure before proceeding.

```powershell
Assert-Ch032Writer
Invoke-Ch032Kubectl -n ch032 delete pod writer --timeout=180s
Assert-Ch032Volume
$remaining = @(Invoke-Ch032Kubectl -n ch032 get pods -o name)
$claims = @(Invoke-Ch032Kubectl -n ch032 get pvc -o name)
if ($remaining.Count -or $claims.Count -ne 1 -or $claims[0] -ne 'persistentvolumeclaim/dynamic-data') {
    throw 'Unexpected workloads or claims'
}
Invoke-Ch032Kubectl -n ch032 delete pvc dynamic-data --timeout=180s
if ($policy -eq 'Delete') {
    Invoke-Ch032Kubectl wait --for=delete "pv/$pvName" --timeout=300s
} elseif ($policy -eq 'Retain') {
    Invoke-Ch032Kubectl wait '--for=jsonpath={.status.phase}=Released' "pv/$pvName" --timeout=180s
    $retained = Invoke-Ch032Kubectl get pv $pvName -o json | ConvertFrom-Json -ErrorAction Stop
    if ($retained.metadata.deletionTimestamp -or $retained.status.phase -ne 'Released' -or
        $retained.metadata.uid -ne $pvUid -or $retained.spec.claimRef.uid -ne $claimUid -or
        $retained.spec.persistentVolumeReclaimPolicy -ne 'Retain' -or
        $retained.spec.csi.volumeHandle -cne $handle) {
        throw 'Retained volume changed. Stop and reconcile the provider inventory.'
    }
    Invoke-Ch032Kubectl get pv $pvName -o wide
}
Assert-Ch032Lab
Invoke-Ch032Kubectl -n ch032 get 'all,pvc'
```

For Delete, independently verify removal in the storage provider's inventory. For Retain, confirm the Released PV and backing asset, then complete or track approved manual reclamation. Do not mark cleanup complete while an unwanted volume is outstanding. On timeout, inspect finalizers and provider state without forcing deletion.

Delete the namespace only if it still belongs exclusively to this exercise. The inventory above is partial. Check for other resource types and active controllers first. Never remove the working StorageClass or CSI driver.

```powershell
Assert-Ch032Lab
Invoke-Ch032Kubectl delete namespace ch032 --timeout=180s
```

## 15. Acceptance checklist

Record Pass, Fail, Blocked, Skipped or Not Run for each row with UTC timestamps, versions, actual outputs and any unresolved costs.

| Lab | Required evidence |
|---|---|
| 1 | Cluster and class identity, driver version, capabilities and initial PV inventory |
| 2 | Claim UID, class and pre-consumer phase with events |
| 3 | Provisioning evidence, new PV UID, matching claim reference and driver, Ready writer and marker read |
| 4 | Observed mode, node registration, topology and attachment interpretation |
| 5 | Pending negative control, cause, targeted removal and healthy original writer |
| 6 | Before and after sizes, conditions and marker, or explicit reason for skipping |
| 7 | Incident diagnosis, recovery plan and remaining uncertainty |
| Cleanup | Actual PV policy, backend disposition, namespace state and remaining owner actions |

### Knowledge check and answers

1. **Can an existing volume satisfy a new claim?** Yes. Confirm the PV identity and creation evidence before attributing binding to dynamic provisioning.
2. **When can waiting for Bound cause a lab to stall?** A delayed class needs a schedulable consumer first.
3. **Why can a mounted volume have no VolumeAttachment?** Some drivers skip the controller attachment stage.
4. **Does an increased PVC request prove the filesystem grew?** No. Check status capacity, events and the filesystem inside the consumer.
5. **What survives a retained claim's deletion?** Normally the Released PV and backing asset. Neither establishes data integrity or backup coverage.

**Status:** Draft. Documentation and offline checks complete. PowerShell execution, live provisioner behavior, expansion and backend cleanup remain unverified.

## 16. References

- [Kubernetes StorageClasses](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [PersistentVolumes and expansion](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [CSIDriver API](https://kubernetes.io/docs/reference/kubernetes-api/storage/csi-driver-v1/)
- [CSINode API](https://kubernetes.io/docs/reference/kubernetes-api/storage/csi-node-v1/)
- [CSI external provisioner](https://github.com/kubernetes-csi/external-provisioner)
- [CSI specification](https://github.com/container-storage-interface/spec/blob/master/spec.md)

---

[← Previous · 031](031-kubernetes-volumes-pvs-and-pvcs.md) · [Chapter index](../README.md) · [Next · Chapter 033 — Dynamic Provisioning and Volume Access Modes →](033-dynamic-provisioning-and-volume-access-modes.md)
