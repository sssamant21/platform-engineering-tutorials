# Chapter 031 — Kubernetes Volumes, PersistentVolumes and PersistentVolumeClaims

**Track:** Kubernetes Administration · **Part 07 — Kubernetes Storage**  
**Status:** Draft — documentation and offline checks complete, live validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, platform engineers  
**Prerequisites:** Chapters 001–030; PowerShell 7.3+ on Windows, Docker Desktop, kind and kubectl

## 1. Production scenario

A database controller creates a replacement Pod after a node disruption. The new Pod starts, but its data directory is empty—or it remains `Pending` because the PVC cannot bind. In another incident, a storage cleanup deletes a PVC and unexpectedly triggers backend volume deletion.

An SRE must distinguish ephemeral container filesystems, Pod-scoped volumes, persistent claims, underlying storage assets, scheduling topology, and reclaim behavior before making changes.

### Learning outcomes

1. Explain `emptyDir`, projected/configuration volumes, persistent volumes and claims.
2. Understand the PV/PVC binding and provisioning lifecycle.
3. Inspect StorageClasses, access modes, volumeMode, capacity and reclaim policies.
4. Demonstrate data persistence across Pod recreation with a static PV.
5. Diagnose Pending PVCs, failed mounts and node-local storage limitations.
6. Apply safe deletion and recovery procedures.
7. Complete seven hands-on labs and a storage acceptance checklist.

## 2. Storage architecture

Follow a filesystem mount from the container to its backing storage.

```mermaid
flowchart TD
  A[Container mount at /data] --> B[Named Pod volume]
  B -->|Ephemeral| C[emptyDir for this Pod UID]
  B -->|Persistent| D[PVC in Pod namespace]
  D -->|Exclusive binding| E[Cluster-scoped PV]
  E --> F[Backing storage]
  G[StorageClass] -. provisioning rules .-> E
```

A **PV** represents a cluster storage resource. A **PVC** requests storage and binds to a compatible PV or triggers dynamic provisioning through a StorageClass. The Pod refers to the PVC, not usually to a particular PV. A **StorageClass** defines provisioning behavior and often determines topology, expansion, reclaim policy and binding mode.

**Important:** PVCs are namespaced; PVs and StorageClasses are cluster-scoped. The PVC requests capacity. The PV advertises capacity. Neither measures free filesystem space, IOPS or usable database capacity. PVC binding alone does not guarantee a successful mount.

## 3. Core volume types

| Type | Lifetime / purpose | Operational concern |
|---|---|---|
| Container writable layer | Container lifetime | Lost on container recreation |
| `emptyDir` | Pod lifetime, including container restarts | Lost when Pod is removed from its node |
| `configMap`, `secret`, `projected` | Configuration/credentials | Not database persistence; updates have nuances |
| `persistentVolumeClaim` | Independent of Pod lifetime | Depends on PV, driver and reclaim behavior |
| `hostPath` | Specific node filesystem path | Security risk; not portable or production HA |
| `local` PV | Node-local persistent path | Node affinity; node loss can strand data |
| CSI-backed volume | Driver-dependent block/file storage | Attach, mount, zone, IAM and quota failures |

A memory-backed `emptyDir` charges written files to the memory budget of the writing container. Disk-backed scratch space competes for node ephemeral storage. A size limit creates no durability guarantee.

A projected volume can combine sources such as ConfigMaps, Secrets and service account tokens in one directory. Normal mounted ConfigMap and Secret updates propagate asynchronously. A `subPath` mount does not receive those updates. Plan how the process will reload configuration. Keep writable database files on a separate persistent mount.

## 4. PV/PVC lifecycle and semantics

A claim starts `Pending`. When a compatible volume is assigned, both resources become `Bound`. A previously bound claim that loses its PV can become `Lost`. A retained PV moves to `Released` when its claim is deleted. These are different failure and lifecycle states.

**Binding.** A static PV must be available to this claim, offer sufficient capacity and the requested access modes, and match the class, volume mode and any label selector. Binding is one-to-one. A 5 GiB claim bound to a 10 GiB PV reserves the whole PV. Another claim cannot take the remaining 5 GiB. Several Pods can still reference the same claim when the storage supports it.

**Provisioning.** Omitting `storageClassName` permits default class assignment. An explicit empty string requests classless storage. A nonempty PVC selector prevents dynamic provisioning. If a class supports dynamic provisioning, its provisioner can create a PV for an eligible claim when no suitable existing PV is found.

**Presentation.** The default `Filesystem` mode uses `volumeMounts` and a mount path. A supported raw `Block` volume uses `volumeDevices` and a device path. The application must understand raw devices. Never initialize or format an unfamiliar device while troubleshooting.

**Access modes:** `ReadWriteOnce` (RWO) means read/write mounting by a single **node**, not necessarily one Pod. `ReadWriteOncePod` (RWOP), with supported CSI components, is for single-Pod exclusive access. `ReadOnlyMany` (ROX) and `ReadWriteMany` (RWX) depend on the storage driver. Access modes govern binding/mount capabilities; they are not a general-purpose filesystem authorization system.

**Reclaim:** `Delete` may delete the backend storage when a claim is removed; `Retain` preserves the PV and backend for deliberate administrator recovery. Always check the actual PV reclaim policy and provisioner behavior before deleting a PVC.

**Binding mode:** `Immediate` binds/provisions early; `WaitForFirstConsumer` defers binding/provisioning until Pod scheduling context is known, useful for zonal volumes. A waiting claim can be healthy before a consumer exists. With delayed binding, let the scheduler select a node using scheduling constraints. Setting Pod `nodeName` bypasses the scheduler and can leave the claim pending. An already bound PV can still conflict with a Pod's placement requirements.

## 5. Lab prerequisites

This exercise uses a dedicated `hostPath` inside one disposable kind node container. Access to a host directory can expose node files. Use only the supplied configuration, without extra host mounts. Do not relax admission policies on a shared cluster. The path can disappear on node destruction or temporary-directory cleanup.

Use PowerShell on Windows with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session throughout the exercise. Keep the working folder private and outside Git. Use a disposable single-node cluster with access to `busybox:1.36.1`. Record resolved image IDs because tags may change. Use PowerShell 7.3+ for native argument passing.

```powershell
docker context show
docker version
kind version
kubectl version --client
```

Run one block at a time and stop on unexpected errors.

```powershell
# Use a fresh PowerShell session. Close it after cleanup to drop the provider setting.
if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Use a local Docker context without environment overrides' }
$env:KIND_EXPERIMENTAL_PROVIDER = 'docker'
$labEndpoint = docker context inspect --format '{{.Endpoints.docker.Host}}'
if ($LASTEXITCODE -ne 0 -or !$labEndpoint -or $labEndpoint -notmatch '^(npipe:////[.]/pipe/|unix:///)') {
     throw 'Check the local Docker Desktop pipe or Unix socket before creating lab resources'
}
$labEndpoint
if ((Read-Host 'Verify the displayed endpoint belongs to your local Docker Desktop. Type LOCAL to continue') -cne 'LOCAL') {
     throw 'Local engine not confirmed'
}
$engine = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine) { throw 'Check Docker context' }
$existing = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch031') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch031 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
'@ | Set-Content -Encoding ascii .\kind-config.yaml
kind create cluster --name k8s-admin-ch031 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch031-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch031Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch031 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch031Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch031Kubectl get nodes -o wide
Invoke-Ch031Kubectl version
$clusterUid = Invoke-Ch031Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch031`, one control plane and no workers. Use the default IPv4 kind network and cluster.local DNS domain. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$node = 'k8s-admin-ch031-control-plane'
$inventory = Invoke-Ch031Kubectl get nodes -o json | ConvertFrom-Json
if ($inventory.items.Count -ne 1 -or $inventory.items[0].metadata.name -ne $node) { throw 'Unexpected nodes' }
Invoke-Ch031Kubectl create namespace ch031
$nsUid = Invoke-Ch031Kubectl get namespace ch031 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing namespace identity' }
New-Item -ItemType Directory -Path .\evidence -ErrorAction Stop | Out-Null
```

Use the section 16 checklist as your report. Record UTC timestamps, image IDs, Pod UIDs and addresses at each step. Save transient failures before recovery.

Confirm the new lab contains no PVs or claims. Check the node path before allowing Kubernetes to create it.

```powershell
Invoke-Ch031Kubectl get storageclass
Invoke-Ch031Kubectl get csidrivers
$existingVolumes = @(Invoke-Ch031Kubectl get pv -o name)
$existingClaims = @(Invoke-Ch031Kubectl get pvc -A -o name)
if ($existingVolumes.Count -or $existingClaims.Count) { throw 'Expected an empty storage inventory' }
docker exec $node sh -c 'test ! -e /tmp/ch031-pv-data && test ! -L /tmp/ch031-pv-data'
if ($LASTEXITCODE -ne 0) { throw 'Inspect the node and existing path' }
```

## 6. Lab 1 — Ephemeral `emptyDir` and container restart

Predict what should happen to the file after a container restart and after Pod replacement. The Downward API supplies the Pod UID as an environment variable. The first process deliberately exits once. Run both blocks in order.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: ephemeral
  namespace: ch031
spec:
  restartPolicy: Always
  containers:
    - name: app
      image: busybox:1.36.1
      env:
        - name: POD_UID
          valueFrom:
            fieldRef:
              fieldPath: metadata.uid
      command:
        - sh
        - -ec
        - |
          if [ ! -f /scratch/check.txt ]; then
            echo "$POD_UID" > /scratch/check.txt
            echo first-start
            exit 0
          fi
          test "$(cat /scratch/check.txt)" = "$POD_UID"
          exec sleep 36000
      readinessProbe:
        exec:
          command: ["test", "-s", "/scratch/check.txt"]
        initialDelaySeconds: 3
        periodSeconds: 2
      volumeMounts:
        - name: scratch
          mountPath: /scratch
  volumes:
    - name: scratch
      emptyDir: {}
'@ | Set-Content -Encoding ascii .\ch031-emptydir.yaml
```

```powershell
function Start-Ch031Scratch {
    $created = Invoke-Ch031Kubectl create -f .\ch031-emptydir.yaml -o json | ConvertFrom-Json
    Invoke-Ch031Kubectl -n ch031 wait --for=condition=Ready pod/ephemeral --timeout=180s | Out-Host
    $pod = Invoke-Ch031Kubectl -n ch031 get pod ephemeral -o json | ConvertFrom-Json
    $count = $pod.status.containerStatuses[0].restartCount
    $marker = Invoke-Ch031Kubectl -n ch031 exec ephemeral '--' cat /scratch/check.txt
    $previous = Invoke-Ch031Kubectl -n ch031 logs ephemeral --previous
    if (!$marker -or $created.metadata.uid -ne $pod.metadata.uid -or $marker -ne $pod.metadata.uid -or
        $count -ne 1 -or $previous -ne 'first-start') { throw 'Inspect restart and scratch history' }
    Write-Host "Pod UID=$marker restartCount=$count previous=$previous"
    return $marker
}
$first = Start-Ch031Scratch
Invoke-Ch031Kubectl -n ch031 delete pod ephemeral --timeout=120s
$second = Start-Ch031Scratch
if ($first -eq $second) { throw 'Expected a different Pod UID' }
```

The first process writes its Pod UID and exits successfully. With `Always`, the kubelet restarts the container inside the same Pod. The second process can stay running only if it finds that UID in the shared directory. A replacement Pod with the same name starts with an empty directory and writes a different UID. Compare both log entries and restart counts. This demonstrates lifecycle semantics without killing a process manually.

## 7. Lab 2 — Create a static PV and PVC

Compare the labels, selectors, class and access modes before creating these objects. The PV has no namespace. The claim must be in the writer’s namespace.

```powershell
@'
apiVersion: v1
kind: PersistentVolume
metadata:
  name: ch031-static-pv
  labels:
    lab: ch031
spec:
  capacity:
    storage: 1Gi
  volumeMode: Filesystem
  accessModes:
    - ReadWriteOnce
  persistentVolumeReclaimPolicy: Retain
  storageClassName: ""
  hostPath:
    path: /tmp/ch031-pv-data
    type: DirectoryOrCreate
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: data
  namespace: ch031
spec:
  volumeMode: Filesystem
  storageClassName: ""
  selector:
    matchLabels:
      lab: ch031
  accessModes:
    - ReadWriteOnce
  resources:
    requests:
      storage: 1Gi
'@ | Set-Content -Encoding ascii .\ch031-static-storage.yaml
```

```powershell
Invoke-Ch031Kubectl create -f .\ch031-static-storage.yaml
Invoke-Ch031Kubectl -n ch031 wait '--for=jsonpath={.status.phase}=Bound' pvc/data --timeout=120s
Invoke-Ch031Kubectl wait '--for=jsonpath={.status.phase}=Bound' pv/ch031-static-pv --timeout=120s
$claimUid = Invoke-Ch031Kubectl -n ch031 get pvc data -o jsonpath='{.metadata.uid}'
$pvUid = Invoke-Ch031Kubectl get pv ch031-static-pv -o jsonpath='{.metadata.uid}'
function Assert-Ch031Binding {
    $claim = Invoke-Ch031Kubectl -n ch031 get pvc data -o json | ConvertFrom-Json
    $pv = Invoke-Ch031Kubectl get pv ch031-static-pv -o json | ConvertFrom-Json
    $ref = $pv.spec.claimRef
    if (!$claimUid -or !$pvUid -or $claim.metadata.uid -ne $claimUid -or $pv.metadata.uid -ne $pvUid -or
        $claim.metadata.deletionTimestamp -or $pv.metadata.deletionTimestamp -or
        $claim.status.phase -ne 'Bound' -or $pv.status.phase -ne 'Bound' -or
        $claim.spec.volumeName -ne 'ch031-static-pv' -or $ref.uid -ne $claimUid -or
        $ref.namespace -ne 'ch031' -or $ref.name -ne 'data' -or
        $pv.spec.persistentVolumeReclaimPolicy -ne 'Retain' -or
        $pv.spec.hostPath.path -ne '/tmp/ch031-pv-data') { throw 'Unexpected binding or reclaim policy' }
    Write-Host "PVC=$claimUid PV=$pvUid Bound Retain"
}
Assert-Ch031Binding
Invoke-Ch031Kubectl -n ch031 describe pvc data
```

The explicit empty class on both resources prevents default provisioning. The selector narrows the candidates to lab volumes. Binding reserves this PV. The backing directory is created when mounted. Advertising 1Gi on this hostPath does not impose a filesystem quota.

## 8. Lab 3 — Mount PVC and prove Pod replacement persistence

Trace the mount from `/data` to the volume named `data`, then to `claimName: data`. The first name is local to the Pod specification. The claim name resolves in `ch031`.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: storage-writer
  namespace: ch031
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
'@ | Set-Content -Encoding ascii .\ch031-pod.yaml
```

```powershell
function Start-Ch031Writer {
    Assert-Ch031Binding
    $created = Invoke-Ch031Kubectl create -f .\ch031-pod.yaml -o json | ConvertFrom-Json -ErrorAction Stop
    Invoke-Ch031Kubectl -n ch031 wait --for=condition=Ready pod/storage-writer --timeout=180s | Out-Host
    $pod = Invoke-Ch031Kubectl -n ch031 get pod storage-writer -o json | ConvertFrom-Json
    $app = @($pod.spec.containers | Where-Object name -eq app)
    $vol = @($pod.spec.volumes | Where-Object name -eq data)
    $mount = @($app.volumeMounts | Where-Object mountPath -eq /data)
    if (!$created.metadata.uid -or $pod.metadata.uid -ne $created.metadata.uid -or
        $pod.metadata.deletionTimestamp -or $pod.spec.nodeName -ne $node -or
        $app.Count -ne 1 -or $vol.Count -ne 1 -or $mount.Count -ne 1 -or
        $mount[0].name -ne 'data' -or $mount[0].readOnly -or
        $vol[0].persistentVolumeClaim.readOnly -or $vol[0].persistentVolumeClaim.claimName -ne 'data') { throw 'Check writer placement' }
    return $pod.metadata.uid
}
$oldWriter = Start-Ch031Writer
$token = [guid]::NewGuid().ToString()
Invoke-Ch031Kubectl -n ch031 exec storage-writer -c app '--' sh -ec 'test ! -e /data/persist.txt && echo "$1" > /data/persist.txt' writer $token
$before = Invoke-Ch031Kubectl -n ch031 exec storage-writer -c app '--' cat /data/persist.txt
$current = Invoke-Ch031Kubectl -n ch031 get pod storage-writer -o json | ConvertFrom-Json
if ($current.metadata.uid -ne $oldWriter -or $current.metadata.deletionTimestamp) { throw 'Writer changed' }
if (@($before).Count -ne 1 -or [string]$before -cne $token) { throw 'Initial read failed' }
Invoke-Ch031Kubectl -n ch031 delete pod storage-writer --timeout=120s
$newWriter = Start-Ch031Writer
$after = Invoke-Ch031Kubectl -n ch031 exec storage-writer -c app '--' cat /data/persist.txt
if ($newWriter -eq $oldWriter -or @($after).Count -ne 1 -or [string]$after -cne $token) { throw 'Persistence check failed' }
Write-Host "Writer $oldWriter replaced by $newWriter on $node, marker=$after"
```

The new Pod reads the original marker without writing a replacement. The PV and claim UIDs must stay constant. This result is limited to Pod replacement on the same node. It proves nothing about node loss, replication, backup recovery or transactional consistency.

## 9. Lab 4 — Reproduce a Pending PVC

Keep the existing writer and its claim intact. Predict which properties of the available storage inventory prevent the next claim from binding.

```powershell
@'
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: impossible-claim
  namespace: ch031
spec:
  storageClassName: ""
  accessModes: [ReadWriteMany]
  resources:
    requests:
      storage: 50Gi
'@ | Set-Content -Encoding ascii .\ch031-pending.yaml
```

```powershell
$bad = Invoke-Ch031Kubectl create -f .\ch031-pending.yaml -o json | ConvertFrom-Json
Invoke-Ch031Kubectl -n ch031 describe pvc impossible-claim
Invoke-Ch031Kubectl get pv -o wide
```

A newly created claim can be Pending during normal reconciliation. Inspect the inventory and repeat the description after the binder has had time to run. The only PV is already bound, advertises 1Gi and offers RWO. This classless claim asks for 50Gi and RWX. Any one of those mismatches can prevent binding. Event text varies. Record the observed events and the inventory before removal.

```powershell
Invoke-Ch031Kubectl -n ch031 describe pvc impossible-claim
$pending = Invoke-Ch031Kubectl -n ch031 get pvc impossible-claim -o json | ConvertFrom-Json
if (!$bad.metadata.uid -or $pending.metadata.uid -ne $bad.metadata.uid -or
    $pending.status.phase -ne 'Pending' -or $pending.spec.volumeName) { throw 'Unexpected claim state' }
Invoke-Ch031Kubectl -n ch031 delete pvc impossible-claim --timeout=120s
```

For dynamic provisioning, also inspect StorageClass provisioner, `WaitForFirstConsumer`, CSI controller logs, cloud quota and permissions.

## 10. Lab 5 — Storage topology, attachment and mount diagnosis

```powershell
Invoke-Ch031Kubectl -n ch031 describe pod storage-writer
Invoke-Ch031Kubectl -n ch031 describe pvc data
Invoke-Ch031Kubectl describe pv ch031-static-pv
Invoke-Ch031Kubectl -n ch031 get events --sort-by=.metadata.creationTimestamp
Invoke-Ch031Kubectl get storageclass -o yaml
Invoke-Ch031Kubectl get csinodes
Invoke-Ch031Kubectl get volumeattachments
```

The lab `hostPath` volume will not create a CSI `VolumeAttachment`; an empty result is normal. Some CSI drivers also skip controller attachment. Check the driver’s `attachRequired` setting before treating an absent VolumeAttachment as a fault. On CSI-backed platforms, diagnose the following.

- `FailedScheduling`: unbound PVC, zone/node affinity or storage topology mismatch.
- `FailedAttachVolume`: driver/controller, cloud API, attachment quota or volume already attached.
- `FailedMount`: node plugin, filesystem, device, permission or missing Secret.
- `Multi-Attach`: access mode, existing attachment or rescheduling conflict.
- `ContainerCreating`: inspect events; do not assume the image is at fault.

**Safety.** Preserve protection finalizers. A PVC referenced by a Pod can remain Terminating until it is no longer in use. Inspect remaining Pods, controllers and storage operations. Follow the storage provider’s recovery procedure and fence the previous writer before any exceptional detach. Forced detach can cause filesystem corruption.

## 11. Lab 6 — Reclaim policy and deletion safety

In this disposable cluster only, retire the writer and then the claim. Record the original UIDs first. Stop on any mismatch. In production, confirm ownership, retention requirements, a tested restore path and an approved change before deleting any claim. A Delete policy can remove the backing asset.

```powershell
Assert-Ch031Binding
$writer = Invoke-Ch031Kubectl -n ch031 get pod storage-writer -o json | ConvertFrom-Json
if (!$newWriter -or $writer.metadata.uid -ne $newWriter) { throw 'Writer changed' }
Invoke-Ch031Kubectl -n ch031 delete pod storage-writer --timeout=120s
$pods = (Invoke-Ch031Kubectl -n ch031 get pods -o json | ConvertFrom-Json).items
foreach ($item in $pods) {
    foreach ($volume in $item.spec.volumes) {
        if ($volume.persistentVolumeClaim.claimName -eq 'data') { throw 'Claim still referenced' }
    }
}
Assert-Ch031Binding
Invoke-Ch031Kubectl -n ch031 delete pvc data --timeout=120s
Invoke-Ch031Kubectl wait '--for=jsonpath={.status.phase}=Released' pv/ch031-static-pv --timeout=120s
function Assert-Ch031Released {
    $pv = Invoke-Ch031Kubectl get pv ch031-static-pv -o json | ConvertFrom-Json
    if (!$pvUid -or !$claimUid -or $pv.metadata.deletionTimestamp -or $pv.metadata.uid -ne $pvUid -or $pv.status.phase -ne 'Released' -or
        $pv.spec.claimRef.uid -ne $claimUid -or $pv.spec.persistentVolumeReclaimPolicy -ne 'Retain' -or
        $pv.spec.hostPath.path -ne '/tmp/ch031-pv-data') { throw 'Unexpected retained volume' }
}
Assert-Ch031Released
$current = docker context show
if ($LASTEXITCODE -ne 0 -or $current -ne $engine) { throw 'Docker context changed' }
$verifiedNode = docker inspect --type container --format '{{.Id}}' $node
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $verifiedNode -cne $originalControlPlane) { throw 'Check the original lab node' }
$retained = docker exec $node cat /tmp/ch031-pv-data/persist.txt
if ($LASTEXITCODE -ne 0 -or !$token -or @($retained).Count -ne 1 -or [string]$retained -cne $token) { throw 'Cannot verify retained data' }
Write-Host "Released PV $pvUid retained marker $retained"
```

The Released phase describes the binding state. The independent read checks that the lab file actually remains. The old claim reference prevents normal allocation to another claimant. A new claim with the same name has a new UID. Do not clear the reference during this exercise.

## 12. Lab 7 — Storage incident acceptance exercise

Reproduce a Pending Pod with a missing claim. This differs from Lab 4, where the claim existed but no volume matched. The Pod manifest runs only a sleep command. Do not recreate the claim or change the PV.

```powershell
Assert-Ch031Released
if (Invoke-Ch031Kubectl -n ch031 get pvc data --ignore-not-found -o name) { throw 'Claim exists' }
$incident = Invoke-Ch031Kubectl create -f .\ch031-pod.yaml -o json | ConvertFrom-Json
Invoke-Ch031Kubectl -n ch031 wait --for=condition=PodScheduled=false pod/storage-writer --timeout=120s
Invoke-Ch031Kubectl -n ch031 describe pod storage-writer
Invoke-Ch031Kubectl -n ch031 get events --sort-by=.metadata.creationTimestamp
Invoke-Ch031Kubectl -n ch031 get 'pods,pvc' -o wide
Invoke-Ch031Kubectl describe pv ch031-static-pv
$stuck = Invoke-Ch031Kubectl -n ch031 get pod storage-writer -o json | ConvertFrom-Json
if (!$incident.metadata.uid -or $stuck.metadata.uid -ne $incident.metadata.uid -or
    $stuck.status.phase -ne 'Pending' -or $stuck.spec.nodeName) { throw 'Unexpected incident state' }
```

Require a scheduling condition or event identifying the missing `data` claim. Pending alone is insufficient. Capture the evidence before removing the incident Pod.

```powershell
$victim = Invoke-Ch031Kubectl -n ch031 get pod storage-writer -o json | ConvertFrom-Json
if (!$incident.metadata.uid -or $victim.metadata.uid -cne $incident.metadata.uid -or
    $victim.metadata.deletionTimestamp -or $victim.spec.nodeName -or $victim.status.phase -ne 'Pending') {
    throw 'Recheck the original blocked Pod before deletion'
}
Invoke-Ch031Kubectl -n ch031 delete pod storage-writer --timeout=120s
Assert-Ch031Released
```

**Recovery plan.** Pause reconciliation that might start a fresh writer. Verify the original claim UID, PV, storage identity and data owner. Preserve the original asset and obtain a recovery copy where supported. Restore to an isolated target or arrange controlled rebinding with the storage administrator. Validate data consistency and the recovery point before switching traffic. Keep the original fenced until the recovery decision is complete.

| Evidence | Acceptance criterion |
|---|---|
| Scratch volume | One restart per Pod, original marker on restart and different UID on replacement |
| Binding | Both objects Bound with matching references |
| Persistent file | New writer UID reads the original token |
| Pending claim | Existing claim lacks a suitable volume |
| CSI diagnosis | Explain why this lab has no CSI attachment |
| Reclaim | Retain checked before deletion, Released verified afterward |
| Data | Read-only node check matches the token |
| Pending Pod | Scheduler identifies missing claim and retained PV remains unchanged |

## 13. Production troubleshooting matrix

| Symptom | Likely cause | Verification |
|---|---|---|
| PVC Pending | No matching PV, missing provisioner, quota, topology | PVC events, StorageClass, CSI controller |
| Pod Pending | Unbound PVC or volume node affinity | Pod scheduling events |
| Pod stuck ContainerCreating | Attach/mount issue | Pod events, CSI node logs |
| Multi-Attach error | Volume attached elsewhere | VolumeAttachment, node/pod state |
| Read-only filesystem | Storage or filesystem fault | Kernel/CSI events, volume health |
| Data missing after restart | Wrong mount, emptyDir, new claim or path | Pod spec, PVC/PV UID, mount paths |
| Volume deleted unexpectedly | Delete reclaim policy or cleanup automation | PV history, cloud audit logs |
| Permission denied | UID/GID, fsGroup, root-squash, driver behavior | Pod securityContext, mount permissions |

## 14. Production operating practices

- Use CSI-backed, supported storage drivers and version compatibility matrices.
- Choose storage class by workload IOPS, throughput, latency, topology and recovery requirements.
- Define backup, snapshot, restore testing, RPO and RTO separately from PV persistence.
- Monitor PVC capacity and filesystem usage; capacity requests do not guarantee available free space.
- Track attach/mount latency, CSI controller health, volume errors and disk saturation.
- Treat stateful application consistency carefully: storage snapshots alone may not be application-consistent.
- Document reclaim policy and deletion approval for every critical storage class.
- Prefer `WaitForFirstConsumer` for topology-aware dynamic provisioning where supported.
- Avoid `hostPath` for production database durability or multi-node high availability.
- For database failover, coordinate application fencing and volume attachment before starting a replacement writer.

## 15. Cleanup

Save the evidence before cleanup. **Deleting the kind cluster destroys the retained lab data.** Retain cannot protect a directory inside a deleted node container. Proceed only when no recovery work remains and all lab data can be discarded. If a previous step failed, inspect the actual state before cleanup. Do not bypass identity checks or run recursive filesystem deletion.

Verify the local engine, single node and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch031)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne $node) {
    throw 'Unexpected cluster membership'
}
Invoke-Ch031Kubectl get nodes
$currentUid = Invoke-Ch031Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
$currentNs = Invoke-Ch031Kubectl get namespace ch031 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace identity changed' }
Invoke-Ch031Kubectl get pods -A
Invoke-Ch031Kubectl get pv
Assert-Ch031Released
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch031-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch031 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch031') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 16. Acceptance checklist

- [ ] Explain volume lifetime differences.
- [ ] Create and bind static PV/PVC.
- [ ] Mount PVC and verify persistence after Pod replacement.
- [ ] Diagnose a Pending PVC with events and matching constraints.
- [ ] Identify CSI attachment and mount troubleshooting paths.
- [ ] Verify reclaim policy before any destructive operation.
- [ ] Demonstrate safe handling of a Released PV.
- [ ] Document production monitoring, backups, ownership and rollback.
- [ ] Execute labs and attach evidence before marking Lab Validated.

For each item record Pass, Fail, Blocked or Not Run, observed UIDs, UTC time, command output and unresolved risks. Keep sanitized evidence outside the cluster.

### Knowledge check and answers

1. **Can a new Pod with the same name reuse an emptyDir?** No. The new UID identifies a new Pod lifetime.
2. **Does RWO guarantee a single database writer?** No. Multiple Pods on one node may use the same volume. Use storage and database fencing appropriate to the workload.
3. **Can a Bound PVC coexist with a Pending Pod?** Yes. Placement constraints can keep the consumer unscheduled.
4. **Does Released prove intact data?** No. Inspect the backing asset and verify recovery independently.
5. **Why can an empty data directory be dangerous?** Automatic initialization may create a new database on the wrong volume. Stop startup and verify identity before allowing writes.

**Status:** Draft. Documentation and offline checks complete. Live Kubernetes lifecycle, scheduling, retention and cleanup remain unverified.

## 17. References

- [Kubernetes Volumes](https://kubernetes.io/docs/concepts/storage/volumes/)
- [Persistent Volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Storage Classes](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [Downward API and Pod identity](https://kubernetes.io/docs/concepts/workloads/pods/downward-api/)
- [kubectl wait conditions](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_wait/)
- [CSI Volumes](https://kubernetes.io/docs/concepts/storage/volumes/#csi)

---

[← Previous · 030](030-kubernetes-networkpolicies-and-network-security.md) · [Chapter index](../README.md) · [Next · Chapter 032 — StorageClasses and CSI Drivers →](032-storageclasses-and-csi-drivers.md)
