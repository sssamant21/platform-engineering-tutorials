# Chapter 014 — Resource Lifecycle, Finalizers and Garbage Collection

**Track:** Kubernetes Administration · **Part:** 03 — Kubernetes API and Resource Administration · **Level:** Intermediate–Advanced · **Status:** Draft — lab execution pending

## 1. Learning objectives

After completing this chapter, you should be able to:

1. Trace a Kubernetes object's lifecycle from creation through reconciliation and deletion.
2. Explain `metadata.uid`, `resourceVersion`, `generation`, `deletionTimestamp`, owner references, and finalizers.
3. Compare foreground, background, and orphan deletion propagation.
4. Distinguish garbage collection from controller reconciliation and namespace cleanup.
5. Investigate resources stuck in `Terminating` without bypassing safeguards.
6. Practice owner-reference and finalizer behavior safely in a disposable kind cluster.
7. Produce an SRE deletion-incident runbook, evidence record, rollback decision, and acceptance report.

## 2. Lifecycle architecture

A deletion incident usually begins with one question. Is the original object still present, or did a controller create a replacement? Compare UIDs before taking action.

| Observation | Interpretation | Next check |
|---|---|---|
| Same UID with a deletion timestamp | The original object is terminating. | Inspect grace period, finalizers and blocking dependents. |
| Same name or labels with a different UID | A different object now exists. | Identify the controller or deployment process that created it. |
| Owner absent but dependents remain | Cleanup may still be running, or dependents may have been orphaned. | Compare owner UIDs and the requested propagation policy. |
| No API object remains | The API no longer serves that object. | Verify external storage and provider resources separately. |

The API can accept deletion before cleanup finishes. By default, kubectl waits for the requested object to disappear. A timeout stops the client from waiting and does not cancel the deletion.

### Key metadata

| Field | Meaning | Operational use |
|---|---|---|
| `metadata.uid` | Unique identity of this object instance | Detect delete/recreate, correlate owners |
| `metadata.resourceVersion` | Concurrency and watch token (see Chapter 011 section 4) | Detect conflicting updates |
| `metadata.generation` | Desired-state generation where supported | Compare with controller observed generation |
| `metadata.ownerReferences` | References to owning objects | Dependency and garbage-collection analysis |
| `metadata.finalizers` | Cleanup gates before deletion completes | Diagnose terminating objects |
| `metadata.deletionTimestamp` | Deletion has been requested | Determine whether deletion is in progress |
| `metadata.deletionGracePeriodSeconds` | Grace period for supported deletions | Understand shutdown timing |

**Do not interpret resourceVersion as a clock or monotonically comparable number across arbitrary objects.**

## 3. Controller reconciliation versus garbage collection

A Deployment controller creates ReplicaSets, and ReplicaSets create Pods. When a Pod disappears while the ReplicaSet still desires replicas, the ReplicaSet creates a replacement. This is **reconciliation**, not garbage collection.

The Kubernetes garbage collector handles dependents of deleted owners according to owner references and deletion propagation. A replacement Pod always receives a new UID even if its logical application role is unchanged.

### Owner-reference rules

- Namespaced dependents may reference namespaced owners in the **same namespace**, or cluster-scoped owners.
- Cluster-scoped dependents cannot validly reference namespaced owners.
- An owner reference contains `apiVersion`, `kind`, `name`, and `uid`; the UID prevents accidental association with a recreated object of the same name.
- `controller: true` identifies the managing owner; a dependent can have at most one controlling owner.
- `blockOwnerDeletion: true` is relevant to foreground deletion and subject to admission/RBAC controls.

Avoid manually changing owner references on production resources without understanding controller behavior and the garbage collector.

## 4. Deletion propagation policies

| Policy | Expected behavior | Operational risk |
|---|---|---|
| Background | Owner removed first; dependents cleaned up asynchronously | Temporary orphan-looking dependents |
| Foreground | Owner stays in deletion until blocking dependents are deleted | Owner can remain Terminating |
| Orphan | Owner removed; dependents remain and owner references are adjusted | Unmanaged objects may continue consuming resources |

Foreground deletion uses the `foregroundDeletion` finalizer. A dependent blocks the owner only if its owner reference sets `blockOwnerDeletion: true` and the garbage collector knows about it through its cache. Discovery failures can affect that visibility. For background deletion, independent finalizers on the owner can still delay removal. A dependent with another valid owner can survive removal of one owner.

**Important:** `--wait=false` only changes whether kubectl waits; it does not change the API's deletion propagation or guarantee that deletion completed.

## 5. Finalizers: purpose and safety

Finalizers are strings in `metadata.finalizers`. On deletion, the API server records a deletion timestamp and retains the object until finalizers are removed. A controller responsible for a finalizer performs cleanup, then removes its finalizer entry.

Common examples include storage protection and operator-specific cloud teardown. After deletion starts, controllers can remove existing finalizer entries but cannot add new ones or clear the deletion timestamp to cancel the request. Finalizer order is not guaranteed. Namespace termination also has a special `spec.finalizers` field. Inspect that field and `status.conditions` separately from finalizers on the remaining namespaced objects.

**Finalizers are not a retry counter, lock timeout, or permission bypass.** Manually removing a finalizer may leave cloud resources, persistent volumes, external identities, or other dependencies behind.

### Safe finalizer triage

1. Confirm exact context, namespace, kind, name, UID, and deletion timestamp.
2. Inspect finalizers, owner references, events, and controller logs.
3. Identify the controller responsible for each finalizer.
4. Determine whether cleanup is progressing, blocked, or already completed.
5. Restore the responsible controller or dependency when possible.
6. Escalate any manual finalizer removal through documented change control, backup, and owner approval.

Never clear an entire finalizer list to silence an alert. A missing controller can leave a legitimate cleanup obligation outstanding.

## 6. Lab prerequisites and safety gate

Use **Windows PowerShell**, Docker Desktop, kind, and kubectl. All mutations target a disposable cluster named `k8s-admin-ch014`.

Use a local Docker engine in Linux container mode. Keep one session open in a private working directory outside Git. Run each block separately and stop on unexpected errors.

```powershell
docker context show
docker version
kind version
kubectl version --client
```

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch014') { throw 'Check existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch014 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
kind create cluster --name k8s-admin-ch014 --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Check kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch014-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch014Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch014 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch014Kubectl wait --for=condition=Ready node/k8s-admin-ch014-control-plane --timeout=180s
Invoke-Ch014Kubectl get nodes
```

Confirm context `kind-k8s-admin-ch014` and exactly one Ready control-plane node. The helper pins the file and context for each request. Never substitute a shared cluster.

## 7. Lab A — Inspect the ownership chain

### Step A1 — Create a namespace and Deployment

```powershell
@'
apiVersion: v1
kind: Namespace
metadata:
  name: ch014
  labels:
    training: resource-lifecycle
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\ch014-namespace.yaml
Invoke-Ch014Kubectl apply -f .\ch014-namespace.yaml
Invoke-Ch014Kubectl wait '--for=jsonpath={.status.phase}=Active' namespace/ch014 --timeout=60s
$namespaceIds = @{}
$namespaceIds['ch014'] = Invoke-Ch014Kubectl get namespace ch014 -o jsonpath='{.metadata.uid}'
if (!$namespaceIds['ch014']) { throw 'Missing namespace identity' }

@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch014
spec:
  replicas: 2
  selector:
    matchLabels:
      app: web
  template:
    metadata:
      labels:
        app: web
    spec:
      terminationGracePeriodSeconds: 10
      containers:
        - name: nginx
          image: nginx:stable
          resources:
            requests:
              cpu: 25m
              memory: 32Mi
            limits:
              memory: 128Mi
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\ch014-deployment.yaml

Invoke-Ch014Kubectl apply --dry-run=server -f .\ch014-deployment.yaml
Invoke-Ch014Kubectl apply -f .\ch014-deployment.yaml
Invoke-Ch014Kubectl -n ch014 rollout status deployment/web --timeout=180s
```

Expect two Ready Pods. The namespace must exist before the server can validate the namespaced Deployment. A dry run alone cannot create that dependency.

### Step A2 — Inspect Deployment, ReplicaSet, and Pod owner references

```powershell
Invoke-Ch014Kubectl -n ch014 get deployment web -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,DESIRED:.spec.replicas,READY:.status.readyReplicas'
Invoke-Ch014Kubectl -n ch014 get replicasets -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,OWNER:.metadata.ownerReferences[0].uid'
Invoke-Ch014Kubectl -n ch014 get pods -l app=web -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,OWNER:.metadata.ownerReferences[0].uid'
```

Match the ReplicaSet owner UID to the Deployment and both Pod owner UIDs to the ReplicaSet. These new objects have one owner each. With multiple references inspect the entry marked `controller: true`.

### Step A3 — Observe reconciliation

```powershell
$before = (Invoke-Ch014Kubectl -n ch014 get pods -l app=web -o json | ConvertFrom-Json -ErrorAction Stop).items
$stable = @($before | Where-Object {
    $_.metadata.uid -and !$_.metadata.deletionTimestamp -and
    @($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }).Count -eq 1
})
if ($before.Count -ne 2 -or $stable.Count -ne 2) { throw 'Repeat the baseline with two Ready Pods and no pending deletion' }
$pod = $before[0].metadata.name
Invoke-Ch014Kubectl -n ch014 delete pod $pod --timeout=90s
for ($i = 0; $i -lt 36; $i++) {
    $after = (Invoke-Ch014Kubectl -n ch014 get pods -l app=web -o json | ConvertFrom-Json -ErrorAction Stop).items
    $new = @($after | Where-Object { $_.metadata.uid -notin $before.metadata.uid })
    $ready = @($after | Where-Object {
        !$_.metadata.deletionTimestamp -and ($_.status.conditions | Where-Object {
            $_.type -eq 'Ready' -and $_.status -eq 'True'
        })
    })
    if ($before[0].metadata.uid -notin $after.metadata.uid -and
        $after.Count -eq 2 -and $new.Count -eq 1 -and $ready.Count -eq 2) { break }
    Start-Sleep -Seconds 5
}
if ($before[0].metadata.uid -in $after.metadata.uid -or $after.Count -ne 2 -or $new.Count -ne 1 -or $ready.Count -ne 2) { throw 'Inspect ReplicaSet and events' }
Invoke-Ch014Kubectl -n ch014 wait --for=condition=Ready pod -l app=web --timeout=180s
$after.metadata | Select-Object name,uid
```

One original UID survives. The ReplicaSet restores its requested count by creating a Pod with a new UID. In the next lab, deleting the owner instead removes the reason to create replacements.

## 8. Lab B — Background deletion propagation

Use a standalone training Deployment to avoid affecting the web workload.

### Step B1 — Create a disposable Deployment

```powershell
Invoke-Ch014Kubectl -n ch014 create deployment background-demo --image=nginx:stable --replicas=1
Invoke-Ch014Kubectl -n ch014 rollout status deployment/background-demo --timeout=180s
Invoke-Ch014Kubectl -n ch014 get 'replicasets,pods' -l app=background-demo
```

### Step B2 — Delete with background propagation

```powershell
Invoke-Ch014Kubectl -n ch014 delete deployment background-demo --cascade=background --wait=false
Invoke-Ch014Kubectl -n ch014 get 'deployments,replicasets,pods' -l app=background-demo
function Wait-Ch014Cleanup([string]$app) {
    for ($i = 0; $i -lt 30; $i++) {
        $left = @(Invoke-Ch014Kubectl --request-timeout=10s -n ch014 get 'deployments,replicasets,pods' -l "app=$app" -o name)
        if ($left.Count -eq 0) { return }
        Start-Sleep -Seconds 3
    }
    throw "Still present: $left"
}
Wait-Ch014Cleanup background-demo
```

**Expected:** Deployment deletion is requested without waiting; ReplicaSet/Pod cleanup proceeds asynchronously. They may already be gone by the time you inspect them. Do not depend on observing a transient state.

## 9. Lab C — Orphan dependents intentionally

### Step C1 — Create a Deployment and record ownership

```powershell
Invoke-Ch014Kubectl -n ch014 create deployment orphan-demo --image=nginx:stable --replicas=1
Invoke-Ch014Kubectl -n ch014 rollout status deployment/orphan-demo --timeout=180s
Invoke-Ch014Kubectl -n ch014 get 'replicasets,pods' -l app=orphan-demo -o wide
```

Capture the original owner and ReplicaSet identities before orphaning.

```powershell
$ownerUid = Invoke-Ch014Kubectl -n ch014 get deployment orphan-demo -o jsonpath='{.metadata.uid}'
$rs = (Invoke-Ch014Kubectl -n ch014 get replicasets -l app=orphan-demo -o json | ConvertFrom-Json -ErrorAction Stop).items
$controllers = @($rs.metadata.ownerReferences | Where-Object controller)
if ($rs.Count -ne 1 -or !$ownerUid -or $controllers.Count -ne 1 -or
    $controllers[0].kind -ne 'Deployment' -or $controllers[0].uid -cne $ownerUid) { throw 'Check ownership' }
$rsName = $rs[0].metadata.name
```

### Step C2 — Delete the owner but retain dependents

```powershell
Invoke-Ch014Kubectl -n ch014 delete deployment orphan-demo --cascade=orphan --wait=true --timeout=120s
Invoke-Ch014Kubectl -n ch014 get 'replicasets,pods' -l app=orphan-demo -o wide
```

**Expected:** Deployment disappears; ReplicaSet and Pod remain. The orphaned ReplicaSet's owner reference to the Deployment is removed by garbage-collection processing.

### Step C3 — Inspect orphaned ReplicaSet

```powershell
$orphan = Invoke-Ch014Kubectl -n ch014 get replicaset $rsName -o json | ConvertFrom-Json -ErrorAction Stop
if ($orphan.metadata.uid -ne $rs[0].metadata.uid -or $orphan.metadata.ownerReferences) { throw 'Unexpected ownership or UID' }
Invoke-Ch014Kubectl -n ch014 get pods -l app=orphan-demo -o 'custom-columns=NAME:.metadata.name,OWNER:.metadata.ownerReferences[0].uid'
$orphan.metadata.uid
```

The same ReplicaSet survives without its Deployment owner. Its Pod still references the ReplicaSet UID, so the ReplicaSet continues reconciling. **Do not create another Deployment with matching selectors while the orphan exists**; controllers can adopt matching resources under some conditions.

### Step C4 — Clean up orphaned resources

```powershell
$currentRs = Invoke-Ch014Kubectl -n ch014 get replicaset $rsName -o json | ConvertFrom-Json -ErrorAction Stop
if (!$orphan.metadata.uid -or $currentRs.metadata.uid -cne $orphan.metadata.uid -or
    $currentRs.metadata.ownerReferences -or $currentRs.metadata.deletionTimestamp) { throw 'ReplicaSet changed or was adopted' }
Invoke-Ch014Kubectl -n ch014 delete replicaset $rsName --cascade=background --timeout=90s
Wait-Ch014Cleanup orphan-demo
Invoke-Ch014Kubectl -n ch014 get pods -l app=orphan-demo
```

**Expected:** the orphaned ReplicaSet and its dependent Pod are removed. Recheck after asynchronous garbage collection.

## 10. Lab D — Safe finalizer demonstration

This lab uses a **ConfigMap created only for training**, with a synthetic finalizer. No external cleanup is required.

### Step D1 — Create a ConfigMap with a training finalizer

```powershell
@'
apiVersion: v1
kind: ConfigMap
metadata:
  name: finalizer-demo
  namespace: ch014
  finalizers:
    - training.example.com/cleanup
data:
  purpose: finalizer-lab
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\ch014-finalizer.yaml

$created = Invoke-Ch014Kubectl create -f .\ch014-finalizer.yaml -o json | ConvertFrom-Json -ErrorAction Stop
$demoUid = $created.metadata.uid
if (!$demoUid -or $created.data.purpose -ne 'finalizer-lab' -or
    $created.metadata.finalizers.Count -ne 1 -or
    $created.metadata.finalizers[0] -cne 'training.example.com/cleanup') { throw 'Unexpected training object' }
$demoUid
```

**Expected:** ConfigMap exists with `training.example.com/cleanup` finalizer.

### Step D2 — Request deletion without waiting

```powershell
Invoke-Ch014Kubectl -n ch014 delete configmap finalizer-demo --wait=false
Invoke-Ch014Kubectl -n ch014 get configmap finalizer-demo -o jsonpath='{.metadata.deletionTimestamp}'
Invoke-Ch014Kubectl -n ch014 get configmap finalizer-demo -o jsonpath='{.metadata.finalizers}'
```

Expect a timestamp and the original finalizer. No controller handles this training key, so waiting longer cannot finish the cleanup.

**Diagnostic checkpoint.** Run section 12 now, while the object still exists, then return to D3. Save the evidence before the patch.

### Step D3 — Resolve the synthetic finalizer

The exercise created a marker with no external cleanup obligation. Use the UID returned by D1. Stop if you lost the original session or see any unexpected state. Never substitute a different object or use this procedure on real finalizers.

```powershell
$demo = Invoke-Ch014Kubectl -n ch014 get configmap finalizer-demo -o json | ConvertFrom-Json -ErrorAction Stop
$m = $demo.metadata
if (!$demoUid -or $m.uid -cne $demoUid -or !$m.resourceVersion -or !$m.deletionTimestamp -or
    $m.name -cne 'finalizer-demo' -or $m.namespace -cne 'ch014' -or
    $demo.data.purpose -cne 'finalizer-lab' -or $m.finalizers.Count -ne 1 -or
    $m.finalizers[0] -cne 'training.example.com/cleanup') {
    throw 'Stop and inspect the original training object'
}
$operations = @(
    @{ op='test'; path='/metadata/uid'; value=$demoUid }
    @{ op='test'; path='/metadata/resourceVersion'; value=$m.resourceVersion }
    @{ op='test'; path='/metadata/finalizers'; value=@('training.example.com/cleanup') }
    @{ op='remove'; path='/metadata/finalizers/0' }
)
ConvertTo-Json -InputObject $operations -Depth 6 | Set-Content -Encoding ascii -ErrorAction Stop .\release-training.json
Invoke-Ch014Kubectl -n ch014 patch configmap finalizer-demo --type=json --patch-file .\release-training.json
Invoke-Ch014Kubectl -n ch014 wait --for=delete configmap/finalizer-demo --timeout=60s
Invoke-Ch014Kubectl -n ch014 get configmap finalizer-demo --ignore-not-found -o name
```

The API evaluates all three tests before removal in one JSON Patch request. A replacement object, concurrent update or different finalizer list causes the patch to fail. If that happens, inspect the changes and stop. Do not drop the tests or retry blindly. Expect the final lookup to print no name. Repeat the inventory in section 12 to compare results.

## 11. Lab E — Foreground deletion and dependent blocking

Foreground deletion may complete too quickly to observe with a simple Deployment. Instead, inspect the concept with a disposable Deployment and capture metadata/events without relying on timing.

```powershell
Invoke-Ch014Kubectl -n ch014 create deployment foreground-demo --image=nginx:stable --replicas=1
Invoke-Ch014Kubectl -n ch014 rollout status deployment/foreground-demo --timeout=180s
Invoke-Ch014Kubectl -n ch014 get replicasets -l app=foreground-demo -o 'custom-columns=OWNER:.metadata.ownerReferences[0].uid,BLOCKS:.metadata.ownerReferences[0].blockOwnerDeletion'
Invoke-Ch014Kubectl -n ch014 delete deployment foreground-demo --cascade=foreground --wait=false
Invoke-Ch014Kubectl -n ch014 get deployment foreground-demo --ignore-not-found -o yaml
Invoke-Ch014Kubectl -n ch014 get 'replicasets,pods' -l app=foreground-demo
Wait-Ch014Cleanup foreground-demo
```

**Expected:** foreground deletion is requested. If the owner is still present, inspect `deletionTimestamp` and `foregroundDeletion` finalizer. It is also valid for the Deployment and dependents to have already disappeared by the time commands run. The optional read tolerates an already absent Deployment. Record the blocking flag before deletion and final absence afterward. A fast deletion alone cannot establish the exact order of intermediate events.

## 12. Lab F — Diagnose a terminating resource

Run this section between D2 and D3 and repeat it after D3. The ConfigMap should move from terminating to absent. The namespace should remain Active throughout.

### Step F1 — Inspect resource and namespace status

```powershell
Invoke-Ch014Kubectl -n ch014 get configmaps -o wide
Invoke-Ch014Kubectl get namespace ch014 -o yaml
Invoke-Ch014Kubectl -n ch014 get events --sort-by=.metadata.creationTimestamp
```

### Step F2 — Inspect API discovery health

```powershell
Invoke-Ch014Kubectl get apiservices
Invoke-Ch014Kubectl api-resources --namespaced=true
```

### Step F3 — Read-only finalizer inventory

```powershell
$objects = Invoke-Ch014Kubectl -n ch014 get configmaps -o json | ConvertFrom-Json
$objects.items | Where-Object { $_.metadata.finalizers -and $_.metadata.finalizers.Count -gt 0 } |
  Select-Object @{Name='Name';Expression={$_.metadata.name}},
                @{Name='Finalizers';Expression={$_.metadata.finalizers -join ','}},
                @{Name='DeletionTimestamp';Expression={$_.metadata.deletionTimestamp}}
```

**Expected:** a table of ConfigMaps with finalizers, if any remain. This example inventories ConfigMaps only; an actual namespace incident requires checking **all** namespaced resource types and CRDs, including unavailable API groups.

## 13. Production incident runbook: stuck Terminating

### Step 1 — Scope and impact

Record cluster, namespace, resource type, name, UID, deletion timestamp, finalizers, owner references, and business impact. Determine whether the object is a PVC/PV, Namespace, CRD, custom resource, or controller-managed workload.

### Step 2 — Identify blocking cleanup

```powershell
Invoke-Ch014Kubectl -n ch014 get configmap finalizer-demo --ignore-not-found -o yaml
Invoke-Ch014Kubectl get apiservices
Invoke-Ch014Kubectl get crds
```

The ConfigMap command prints no object after Lab D. These commands use the disposable cluster. During an incident, use an authorized read-only session for the affected system. A partial discovery result cannot rule out remaining objects.

### Step 3 — Investigate responsible controller

Inspect its Deployment/Pod health, logs, RBAC, API errors, cloud provider permissions, and external dependencies. For PVC/PV cases, inspect CSI controller/node plugin health, VolumeAttachments, and workload usage.

### Step 4 — Restore normal cleanup

Prefer restoring a broken controller, webhook, APIService, or external dependency so cleanup can finish normally.

### Step 5 — Escalate manual intervention

If finalizer removal is the only remaining option, require documented owner approval, confirmation of external cleanup or orphan acceptance, evidence capture, and an explicit rollback/remediation plan. Some deletions cannot be rolled back; recreation may create a new UID and different semantics.

### Evidence and recovery decision

| Record | Include |
|---|---|
| Target and time | Context, resource path, UID, observation time and deletion timestamp |
| Blocker | Finalizer keys, owner UIDs, blocking flags, namespace conditions and relevant controller errors |
| Impact | Affected users, external dependencies and risk of orphaning data |
| Recovery | Responsible team, approved action, evidence of cleanup, restoration options and remaining risks |
| Outcome | Pass, fail or inconclusive for each lab, with evidence and reviewer |

Once deletion starts, plan for restoration from an approved source if the resource is needed again. A new manifest cannot reverse an in-progress deletion or restore external data by itself.

## 14. Failure patterns and decision matrix

| Symptom | First evidence | Likely investigation |
|---|---|---|
| Pod reappears after deletion | Owner references, ReplicaSet desired count | Controller reconciliation |
| Deployment deleted but Pods remain briefly | Propagation policy, owner references | Asynchronous background GC |
| Deployment deleted but ReplicaSet persists | Owner refs, orphan policy | Intentional orphaning or adoption |
| Object stuck Terminating | deletionTimestamp, finalizers | Controller cleanup failure |
| Namespace stuck Terminating | Namespace conditions, remaining resources | Discovery failures, finalizers, APIService |
| PVC/PV cannot be deleted | Protection finalizers, mounts, attachments | Storage use or CSI issues |
| CRD deletion blocked | CRD finalizers, custom resources | Custom resource cleanup |
| 409 conflict on update | resourceVersion/managed fields | Concurrent writes |
| Unexpected deletion blast radius | ownerReferences, cascade policy | Ownership or propagation misunderstanding |

## 15. Safety and operational best practices

- Prefer GitOps-managed lifecycle and approved maintenance windows.
- Inspect owner references before deleting a resource with dependents.
- Use explicit `--cascade` where behavior matters.
- Do not confuse `--wait=false` with successful cleanup.
- Capture UID and owner references to distinguish replacement from resurrection.
- Monitor controllers responsible for cleanup finalizers.
- Keep CRD/operator upgrade plans compatible with resource finalizers.
- Avoid force deletion, direct etcd edits, or finalizer stripping as generic troubleshooting shortcuts.
- Validate that storage, cloud, and security cleanup actually completed before closing incidents.

## 16. Cleanup

Verify the Docker engine, single lab node and namespace. The final check stops if the demo remains. Return to D2 and inspect its status before considering cleanup.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch014)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne 'k8s-admin-ch014-control-plane') {
    throw 'Unexpected cluster membership'
}
Invoke-Ch014Kubectl get nodes
Invoke-Ch014Kubectl get namespace ch014 --show-labels
$remainingDemo = Invoke-Ch014Kubectl -n ch014 get configmap finalizer-demo --ignore-not-found -o name
if ($remainingDemo) { throw 'Training ConfigMap still exists. Inspect before cleanup.' }
```

Continue only if the namespace has `training=resource-lifecycle` and this entire cluster belongs to your exercise. Save the report first. Deletion removes all cluster-local workloads.

```powershell
if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT -or $env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker') { throw 'Check the lab provider' }
$plane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch014-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $plane -cne $originalControlPlane) { throw 'Original control plane not confirmed' }
foreach ($name in @('ch014')) {
    $currentId = Invoke-Ch014Kubectl get namespace $name -o jsonpath='{.metadata.uid}'
    if (!$namespaceIds[$name] -or $currentId -cne $namespaceIds[$name]) { throw 'Namespace changed. Stop cleanup.' }
}
Invoke-Ch014Kubectl delete namespace ch014 --timeout=180s
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch014-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch014 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch014') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

If namespace cleanup times out, inspect its conditions and discovery health. Leave unknown finalizers intact. If the private kubeconfig remains after cluster removal, verify its lab path before removing only that file with `Remove-Item -LiteralPath $labConfig`.

## 17. Acceptance checklist

- [ ] Created and verified the disposable kind cluster.
- [ ] Deployed a workload and traced Deployment → ReplicaSet → Pod ownership.
- [ ] Inspected UID, owner references, and desired/observed state.
- [ ] Deleted a Pod and observed controller reconciliation.
- [ ] Tested background deletion and observed asynchronous cleanup.
- [ ] Orphaned a ReplicaSet and then removed its dependent resources.
- [ ] Created a synthetic finalizer on a disposable ConfigMap.
- [ ] Observed deletionTimestamp and blocked deletion.
- [ ] Cleared only the known synthetic finalizer and verified removal.
- [ ] Tested foreground deletion without relying on transient timing.
- [ ] Reviewed namespace/API discovery and stuck-deletion diagnostics.
- [ ] Documented production finalizer-removal risks and incident evidence.
- [ ] Cleaned up all disposable resources.

## 18. Knowledge check

1. How is controller reconciliation different from garbage collection?
2. Why does an owner reference include a UID?
3. What happens when a Deployment is deleted with `--cascade=orphan`?
4. How do foreground and background propagation differ?
5. Why can `kubectl delete` return while an object remains visible?
6. What does a deletionTimestamp tell you?
7. Why is removing a real finalizer without cleanup dangerous?
8. What can cause a namespace to remain Terminating?
9. Why might a Pod with the same application label reappear with a different UID?
10. What evidence must be captured before manual deletion intervention?

### Answer guide

1. Reconciliation restores a desired count. Garbage collection follows owner relationships to clean up dependents.
2. A UID distinguishes the original owner from a later object with the same name.
3. Orphaning the Deployment detaches its ReplicaSet. That ReplicaSet still manages its Pods.
4. Foreground deletion waits for known blocking dependents. Background deletion permits the owner to disappear before dependent cleanup finishes.
5. With `--wait=false`, kubectl can return after acceptance. A client timeout can also leave cleanup running.
6. The timestamp signals that deletion has started. It does not certify completion or explain the blocker.
7. Real finalizers can represent unfinished storage, identity or cloud cleanup. Removing the marker can lose the controller’s chance to finish.
8. Check discovery failures, remaining namespaced content, outstanding finalizers and controller health.
9. Labels describe membership. A ReplicaSet can create a different Pod with the same labels and a new UID.
10. Record target identity, dependencies, timestamps, owner and finalizer state, external evidence, approvals and recovery options.

### Official references

- [Finalizer behavior](https://kubernetes.io/docs/concepts/overview/working-with-objects/finalizers/)
- [Garbage collection and blocking references](https://kubernetes.io/docs/concepts/architecture/garbage-collection/)
- [Owners and dependents](https://kubernetes.io/docs/concepts/overview/working-with-objects/owners-dependents/)
- [Delete options and waiting](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_delete/)
- [Patch types and files](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_patch/)
- [API concurrency and patch operations](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [ReplicaSet reconciliation](https://kubernetes.io/docs/concepts/workloads/controllers/replicaset/)
- [Namespace API](https://kubernetes.io/docs/reference/kubernetes-api/core/namespace-v1/)
- [Cascading deletion](https://kubernetes.io/docs/tasks/administer-cluster/use-cascading-deletion/)
- [kind configuration](https://kind.sigs.k8s.io/docs/user/quick-start/)
- [RFC 6902 JSON Patch tests](https://www.rfc-editor.org/info/rfc6902/)

## 19. Chapter status and next chapter

**Draft written; hands-on execution has not been independently verified.** Promote to **Lab Validated** after completing acceptance tests and to **Complete** after technical review.

---

[← Previous · 013](013-kubectl-advanced-administration.md) · [Chapter index](../README.md) · [Next · Chapter 015 — Resource Management and Administration Lab →](015-resource-management-and-administration-lab.md)
