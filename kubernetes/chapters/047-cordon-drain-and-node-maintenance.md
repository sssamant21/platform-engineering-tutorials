# Chapter 047 — Cordon, Drain and Node Maintenance

**Track:** Kubernetes Administration · **Part 10 — Node Operations and Troubleshooting**  
**Status:** Draft — documentation and offline checks complete, live validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators and platform engineers  
**Prerequisites:** Chapters 019, 023–025, 031–035 and 046; PowerShell 7.3+, Docker Desktop, kind and kubectl

## 1. Production scenario

A worker node must be patched during an approved maintenance window. It hosts a replicated application, a database StatefulSet, and node-local monitoring agents. A direct reboot could interrupt customer traffic, bypass voluntary eviction checks, or strand a volume attachment. The SRE must inspect capacity and availability, cordon the node, drain it safely, validate service health, perform infrastructure maintenance, then return the node to service.

**Goal:** execute a controlled node-maintenance workflow without treating `--force`, `--disable-eviction`, or `--delete-emptydir-data` as routine shortcuts.

### Learning objectives

1. Distinguish cordon, drain, uncordon and node deletion.
2. Explain the Eviction API and PodDisruptionBudget protections.
3. Inventory workload owners, local data, storage topology and replacement capacity.
4. Understand DaemonSet, mirror Pod and unmanaged Pod behavior during drain.
5. Perform a safe maintenance rehearsal in an isolated cluster.
6. Diagnose blocked drains, Pending replacements and volume-attachment problems.
7. Validate application SLIs and document maintenance rollback.

## 2. Maintenance decisions

| Operation | Effect | What still needs verification |
|---|---|---|
| Cordon | Sets spec.unschedulable on the Node. Existing Pods remain. | DaemonSets and direct bindings can still place Pods there. |
| Drain | Cordons the node and tries to remove eligible Pods. | Check what was selected, which Pods remain and whether the application recovered. |
| Uncordon | Reopens ordinary scheduling. | Existing replacements do not automatically move back. |
| Delete Node | Removes the Kubernetes object. | Does not establish shutdown, isolation of a database writer or safe storage detachment. |

In production, establish workload and storage safety before cordoning. Validate replacement health before infrastructure work. Verify the repaired node before returning it to service. This lab rehearses a **selector-limited drain** on a fresh kind cluster. It never authorizes rebooting the worker.

## 3. Eviction semantics and disruption budgets

A PodDisruptionBudget (PDB) limits voluntary disruption through the Eviction API. By default kubectl drain uses eviction when supported and can fall back to deletion when unavailable. Verify the API first. Workload controllers create replacement Pods with new UIDs. Kubernetes does not move a running container between nodes.

| Situation | Maintenance implication |
|---|---|
| ReplicaSet or StatefulSet | A controller can replace an evicted Pod subject to scheduling, identity and storage constraints. |
| DaemonSet | Normally blocks drain unless ignored. The ignore flag leaves these Pods in place. |
| Static Pod | Its mirror object cannot be removed by ordinary drain. The kubelet manages the static Pod. |
| Unmanaged Pod or missing controller | Drain normally refuses. The force flag permits proceeding but cannot supply a replacement owner. |
| emptyDir | Removing the Pod destroys its scratch data. The delete-emptydir-data flag explicitly accepts that risk. |
| Healthy Pod with zero disruptions allowed | Expect eviction rejection and retry. Check current health and matching budgets. |
| Unhealthy running Pod | Check unhealthyPodEvictionPolicy. IfHealthyBudget and AlwaysAllow can produce different results. |

The force flag does not bypass a PDB. The disable-eviction flag uses deletion and bypasses the Eviction API. Neither belongs in this exercise. Respect termination grace periods. A PDB cannot prevent a machine failure or kubelet pressure eviction. A Deployment rollout follows its own strategy, though unavailable replicas count against the budget.

## 4. Lab setup and safety gates

Setup creates a cluster and namespace. Labs 2, 4, 5 and 6 change cluster state. Use only this disposable environment. The exercise does not patch a machine, disrupt a database or delete local data to overcome a drain block.

Use PowerShell on Windows with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session throughout the exercise. Keep the working folder private and outside Git. Use a disposable three-node cluster with access to `nginx:stable-alpine` and `busybox:1.36.1`. Record resolved image IDs because tags may change. Use PowerShell 7.3+ for native argument passing.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch047') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch047 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
  - role: worker
    labels:
      ch047-pool: demo
  - role: worker
    labels:
      ch047-pool: demo
'@ | Set-Content -Encoding ascii .\kind-config.yaml
kind create cluster --name k8s-admin-ch047 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch047-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch047Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch047 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch047Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch047Kubectl get nodes -o wide
Invoke-Ch047Kubectl version
$clusterUid = Invoke-Ch047Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch047`, one control plane and two workers. Use the default IPv4 kind network and cluster.local DNS domain. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$workers = @('k8s-admin-ch047-worker','k8s-admin-ch047-worker2')
$allNames = @('k8s-admin-ch047-control-plane') + $workers
$inventory = Invoke-Ch047Kubectl get nodes -o json | ConvertFrom-Json
if ($inventory.items.Count -ne 3 -or (Compare-Object $allNames $inventory.items.metadata.name)) {
    throw 'Unexpected cluster membership'
}
$workerIds = @{}
foreach ($worker in $workers) {
    $item = $inventory.items | Where-Object { $_.metadata.name -eq $worker }
    if (!$item.metadata.uid -or $item.metadata.labels.'kubernetes.io/hostname' -cne $worker -or
        $item.spec.unschedulable -or $item.metadata.labels.'ch047-pool' -ne 'demo' -or
        $item.metadata.labels.PSObject.Properties.Name -contains 'node-role.kubernetes.io/control-plane') {
        throw 'Expected two schedulable demo workers'
    }
    $workerIds[$worker] = $item.metadata.uid
}
Invoke-Ch047Kubectl create namespace ch047
$nsUid = Invoke-Ch047Kubectl get namespace ch047 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing lab namespace identity' }
$selector = 'app=maintenance-demo'
$cordonedHere = $false
```

## 5. Lab 1 — Inventory the workers and check eviction support

```powershell
Invoke-Ch047Kubectl auth can-i patch nodes
Invoke-Ch047Kubectl auth can-i create pods --subresource=eviction -n ch047
$api = Invoke-Ch047Kubectl get --raw /api/v1 | ConvertFrom-Json
if (!($api.resources | Where-Object { $_.name -eq 'pods/eviction' -and $_.verbs -contains 'create' })) {
    throw 'Eviction subresource unavailable'
}
Invoke-Ch047Kubectl get pods -A -o wide
Invoke-Ch047Kubectl get pdb -A
Invoke-Ch047Kubectl get pv
Invoke-Ch047Kubectl get storageclass
foreach ($worker in $workers) { Invoke-Ch047Kubectl describe node $worker }
```

For each worker record Ready, pressure, taints, zone, allocatable resources and existing requests. Inspect every resident Pod's owner, termination behavior and volume sources. Review storage topology and node affinity. Use monitoring for actual usage if available. The scheduler also needs room for requests. Either worker must be able to host the entire demo after the other is cordoned.

## 6. Lab 2 — Deploy a replicated Service

Save `ch047-workload.yaml`. The label selector identifies the workload and the node selector limits placement to the two workers. The initial replica count deliberately equals the minimum healthy count.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: maintenance-demo
  namespace: ch047
spec:
  replicas: 2
  selector:
    matchLabels:
      app: maintenance-demo
  template:
    metadata:
      labels:
        app: maintenance-demo
    spec:
      automountServiceAccountToken: false
      nodeSelector:
        ch047-pool: demo
      terminationGracePeriodSeconds: 20
      containers:
        - name: web
          image: nginx:stable-alpine
          ports:
            - containerPort: 80
          resources:
            requests:
              cpu: 50m
              memory: 64Mi
            limits:
              memory: 128Mi
          readinessProbe:
            httpGet:
              path: /
              port: 80
            periodSeconds: 5
---
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: maintenance-demo
  namespace: ch047
spec:
  minAvailable: 2
  selector:
    matchLabels:
      app: maintenance-demo
---
apiVersion: v1
kind: Service
metadata:
  name: maintenance-demo
  namespace: ch047
spec:
  selector:
    app: maintenance-demo
  ports:
    - port: 80
      targetPort: 80
```

```powershell
Invoke-Ch047Kubectl create --dry-run=server --validate=strict -f .\ch047-workload.yaml
Invoke-Ch047Kubectl create -f .\ch047-workload.yaml
Invoke-Ch047Kubectl -n ch047 rollout status deployment/maintenance-demo --timeout=180s
Invoke-Ch047Kubectl -n ch047 get pods -o wide
$deploymentUid = Invoke-Ch047Kubectl -n ch047 get deployment maintenance-demo -o jsonpath='{.metadata.uid}'
if (!$deploymentUid) { throw 'Missing workload identity' }
$demo = Invoke-Ch047Kubectl -n ch047 get pods -l $selector -o json | ConvertFrom-Json
$node = ($demo.items | Where-Object { $_.spec.nodeName -in $workers -and !$_.metadata.deletionTimestamp } |
    Select-Object -First 1).spec.nodeName
if (!$node -or $node -notin $workers) { throw 'No demo placement on a lab worker' }
$other = $workers | Where-Object { $_ -ne $node }
"Target $node. Destination $other."
```

Either placement is valid. Both initial replicas might share one worker. The rehearsal can cover one or two sequential evictions. Record the target and confirm the other worker can accommodate **150m CPU and 192Mi memory for the three demo replicas in total**, plus client and system overhead. Count any demo requests already on the destination toward that total. This rehearsal accepts single-worker placement temporarily and does not demonstrate high availability.

Create a separate in-cluster HTTP client on the destination. Its labels exclude it from the Service, PDB and drain selector.

```powershell
$client = @{
    apiVersion = 'v1'
    kind = 'Pod'
    metadata = @{ name = 'observer'; namespace = 'ch047' }
    spec = @{
        nodeSelector = @{ 'kubernetes.io/hostname' = $other }
        automountServiceAccountToken = $false
        restartPolicy = 'Never'
        containers = @(@{ name = 'client'; image = 'busybox:1.36.1'; command = @('sleep','10800') })
    }
}
$client | ConvertTo-Json -Depth 12 | Set-Content .\observer.json -Encoding utf8 -ErrorAction Stop
Invoke-Ch047Kubectl create -f .\observer.json
Invoke-Ch047Kubectl -n ch047 wait --for=condition=Ready pod/observer --timeout=180s
function Test-Ch047Http {
    $body = Invoke-Ch047Kubectl -n ch047 exec observer -c client '--' wget -T 5 -qO- http://maintenance-demo/
    if (($body -join ' ') -notmatch 'Welcome to nginx') { throw 'Check Service and endpoints' }
    Get-Date -AsUTC -Format o
    'Expected nginx response received'
}
Test-Ch047Http
```

The kind worker hostname label normally equals its name. If the observer stays Pending, inspect that label and scheduling events. Record the image IDs because the lab tags can change. An HTTP sample validates one request. Use time-series error rate and latency for a real service.

## 7. Lab 3 — Check budget convergence and drain scope

```powershell
$budgetUid = Invoke-Ch047Kubectl -n ch047 get pdb maintenance-demo -o jsonpath='{.metadata.uid}'
if (!$budgetUid) { throw 'Missing original PDB UID' }
function Wait-Ch047Budget([int]$healthy, [int]$allowed) {
    $limit = (Get-Date).AddSeconds(180)
    do {
        $pdb = Invoke-Ch047Kubectl -n ch047 get pdb maintenance-demo -o json | ConvertFrom-Json
        $labels = $pdb.spec.selector.matchLabels
        if (!$budgetUid -or $pdb.metadata.uid -ne $budgetUid -or $pdb.metadata.deletionTimestamp -or
            $labels.app -cne 'maintenance-demo' -or @($labels.psobject.Properties).Count -ne 1 -or
            $pdb.spec.selector.matchExpressions -or $pdb.spec.unhealthyPodEvictionPolicy -eq 'AlwaysAllow') {
            throw 'Budget identity, selector or eviction policy changed. Reassess before draining.'
        }
        $s = $pdb.status
        if ((!$s.disruptedPods -or @($s.disruptedPods.psobject.Properties).Count -eq 0) -and $pdb.spec.minAvailable -eq 2 -and $s.observedGeneration -eq $pdb.metadata.generation -and
            $s.currentHealthy -eq $healthy -and $s.desiredHealthy -eq 2 -and
            $s.expectedPods -eq $healthy -and $s.disruptionsAllowed -eq $allowed) {
            $s | Select-Object expectedPods,currentHealthy,desiredHealthy,disruptionsAllowed
            return
        }
        Start-Sleep -Seconds 3
    } while ((Get-Date) -lt $limit)
    throw 'Budget did not converge. Inspect PDB, Pod health and pending disruptions.'
}
function Get-Ch047Worker([string]$name) {
    if ($name -notin $workers) { throw 'Unexpected target' }
    $uid = Invoke-Ch047Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
    $lab = Invoke-Ch047Kubectl get namespace ch047 -o jsonpath='{.metadata.uid}'
    $n = Invoke-Ch047Kubectl get node $name -o json | ConvertFrom-Json
    if (!$workerIds[$name] -or $n.metadata.deletionTimestamp -or
        $uid -ne $clusterUid -or $lab -ne $nsUid -or $n.metadata.uid -ne $workerIds[$name] -or
        $n.metadata.labels.'kubernetes.io/hostname' -cne $name -or
        $n.metadata.labels.'ch047-pool' -ne 'demo') { throw 'Cluster, namespace or worker changed' }
    foreach ($kindName in @('Ready','MemoryPressure','DiskPressure','PIDPressure')) {
        $state = @($n.status.conditions | Where-Object { $_.type -eq $kindName })
        $expected = if ($kindName -eq 'Ready') { 'True' } else { 'False' }
        if ($state.Count -ne 1 -or $state[0].status -ne $expected) { throw "Inspect $kindName on $name" }
    }
    return $n
}
function Get-Ch047Targets {
    $pods = Invoke-Ch047Kubectl get pods -A -l $selector --field-selector "spec.nodeName=$node" -o json | ConvertFrom-Json
    $deployment = Invoke-Ch047Kubectl -n ch047 get deployment maintenance-demo -o json | ConvertFrom-Json
    $sets = Invoke-Ch047Kubectl -n ch047 get replicasets -l $selector -o json | ConvertFrom-Json
    if (!$deploymentUid -or $deployment.metadata.uid -ne $deploymentUid -or
        $deployment.metadata.deletionTimestamp) { throw 'Deployment changed during maintenance' }
    $owners = @($sets.items | Where-Object {
        $controller = @($_.metadata.ownerReferences | Where-Object controller -eq $true)
        $controller.Count -eq 1 -and $controller[0].kind -eq 'Deployment' -and
            $controller[0].uid -eq $deploymentUid -and !$_.metadata.deletionTimestamp
    } | ForEach-Object { $_.metadata.uid })
    foreach ($pod in $pods.items) {
        $owner = $pod.metadata.ownerReferences | Where-Object { $_.controller -eq $true }
        if ($pod.metadata.namespace -ne 'ch047' -or $owner.kind -ne 'ReplicaSet' -or
            $owner.uid -notin $owners -or $pod.metadata.deletionTimestamp) { throw 'Unexpected drain target' }
        $pod.metadata.uid
    }
}
Wait-Ch047Budget 2 0
$original = @(Get-Ch047Targets)
if (!$original.Count) { throw 'No eligible demo Pod on target' }
Invoke-Ch047Kubectl get pods -A --field-selector "spec.nodeName=$node" -o wide
Invoke-Ch047Kubectl -n ch047 describe pdb maintenance-demo
```

With two healthy replicas and a minimum of two, the allowance is zero. This is the intended starting condition for a **blocked** eviction drill. In ordinary maintenance, stop here until capacity or health improves. The observed allowance is a snapshot, not a reservation.

## 8. Lab 4 — Cordon and demonstrate a blocked drain

Confirm both workers are healthy and were schedulable. The lab requires exclusive use of the cluster. The selector filters the Pods considered for eviction across namespaces. Cordon always affects the entire node.

```powershell
if ((Get-Ch047Worker $node).spec.unschedulable -or (Get-Ch047Worker $other).spec.unschedulable) {
    throw 'Worker already cordoned. Stop.'
}
Invoke-Ch047Kubectl cordon $node
$cordonedHere = $true
if (!(Get-Ch047Worker $node).spec.unschedulable) { throw 'Cordon not confirmed' }
$afterCordon = @(Get-Ch047Targets)
if (!$afterCordon.Count -or (Compare-Object $original $afterCordon)) { throw 'Pod identity changed' }
Test-Ch047Http
```

The original Pod UIDs should still be present. Use a short timeout for the expected rejection. This function captures a nonzero exit separately from ordinary successful commands.

```powershell
function Test-Ch047BlockedDrain {
    $PSNativeCommandUseErrorActionPreference = $false
    Wait-Ch047Budget 2 0
    if (!$cordonedHere -or !(Get-Ch047Worker $node).spec.unschedulable) { throw 'Cordon ownership missing' }
    $targets = @(Get-Ch047Targets)
    if (!$targets.Count -or (Compare-Object $original $targets)) { throw 'Review target inventory' }
    $log = & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch047 drain $node --pod-selector=$selector --ignore-daemonsets --timeout=25s 2>&1
    $code = $LASTEXITCODE
    $detail = $log -join ' '
    $detail
    if ($code -eq 0 -or $detail -notmatch 'disruption budget') { throw 'Expected PDB block not confirmed' }
}
Test-Ch047BlockedDrain
$remaining = @(Get-Ch047Targets)
if (!$remaining.Count -or (Compare-Object $original $remaining)) { throw 'Check for partial eviction' }
Wait-Ch047Budget 2 0
Test-Ch047Http
```

Expect a refusal identifying the disruption budget, followed by timeout. A timeout or HTTP 429 alone cannot identify a PDB issue. Rate limiting can also produce 429. An unexpected result requires investigation before proceeding. Leave the worker cordoned for Lab 5. Use the recovery checks in Lab 6 if stopping early.

## 9. Lab 5 — Restore capacity and evacuate the demo Pods

Scale the disposable Deployment from two to three replicas while retaining minAvailable 2. The cordon directs the additional Pod away from the target. Scaling is appropriate for this stateless example. Adding a database replica may require data synchronization and a separate membership procedure.

```powershell
if ((Get-Ch047Worker $other).spec.unschedulable) { throw 'Destination unavailable' }
Invoke-Ch047Kubectl -n ch047 scale deployment/maintenance-demo --current-replicas=2 --replicas=3
Invoke-Ch047Kubectl -n ch047 rollout status deployment/maintenance-demo --timeout=180s
Wait-Ch047Budget 3 1
Invoke-Ch047Kubectl -n ch047 get pods -o wide
Invoke-Ch047Kubectl get pods -A --field-selector "spec.nodeName=$node" -o wide
Invoke-Ch047Kubectl get pdb -A
Test-Ch047Http
```

Confirm three healthy Pods, one allowed disruption, no unexpected owners, no conflicting budget and enough room for every replacement. If the third Pod cannot schedule, inspect its events and restore capacity before retrying. Do not lower the PDB.

```powershell
if (!$cordonedHere -or !(Get-Ch047Worker $node).spec.unschedulable -or
    (Get-Ch047Worker $other).spec.unschedulable) { throw 'Worker state changed' }
$beforeDrain = @(Get-Ch047Targets)
if (!$beforeDrain.Count -or (Compare-Object $original $beforeDrain)) { throw 'Review selected Pods' }
Wait-Ch047Budget 3 1
if (!(Get-Ch047Worker $node).spec.unschedulable -or (Get-Ch047Worker $other).spec.unschedulable) {
    throw 'Worker state changed while waiting for the budget'
}
$finalTargets = @(Get-Ch047Targets)
if (!$finalTargets.Count -or (Compare-Object $original $finalTargets)) { throw 'Drain targets changed' }
Invoke-Ch047Kubectl drain $node --pod-selector=$selector --ignore-daemonsets --timeout=5m
Invoke-Ch047Kubectl -n ch047 rollout status deployment/maintenance-demo --timeout=180s
Wait-Ch047Budget 3 1
$after = Invoke-Ch047Kubectl -n ch047 get pods -l $selector -o json | ConvertFrom-Json
if ($after.items.Count -ne 3) { throw 'Recheck after termination completes' }
foreach ($item in $after.items) {
    $ready = $item.status.conditions | Where-Object { $_.type -eq 'Ready' }
    if ($item.spec.nodeName -ne $other -or $item.metadata.uid -in $original -or
        $item.metadata.deletionTimestamp -or $ready.status -ne 'True') { throw 'Check placement and readiness' }
}
Invoke-Ch047Kubectl get pods -A --field-selector "spec.nodeName=$node" -o wide
Invoke-Ch047Kubectl -n ch047 get endpointslices -l kubernetes.io/service-name=maintenance-demo -o wide
Test-Ch047Http
```

If the target hosted two replicas, the second healthy eviction may need to wait until a replacement becomes Ready and the budget recovers. Drain can finish before replacements are healthy. Correlate endpoint addresses with the new Pods. Record remaining agents and any unselected workloads. **This is a partial drain. Do not power down this worker.** A full maintenance drain requires assessment of every workload across namespaces and removal of the lab selector from the maintenance plan.

## 10. Lab 6 — Verify and reopen scheduling

Simulate the maintenance interval without patching or rebooting. Confirm the same node is healthy, networking and storage agents are functional where deployed, no new isolation request exists and the Lease advances. A failed check means stop and investigate. A replacement Node with a different UID requires a new assessment.

```powershell
function Restore-Ch047Worker {
    if (!$cordonedHere) { throw 'This session did not cordon the worker' }
    $n = Get-Ch047Worker $node
    if (!$n.spec.unschedulable) { throw 'Unexpected scheduling state' }
    $unexpected = @($n.spec.taints | Where-Object {
        $null -ne $_ -and ($_.key -cne 'node.kubernetes.io/unschedulable' -or $_.effect -cne 'NoSchedule')
    })
    if ($unexpected.Count) { throw 'Inspect additional taints' }
    $one = Invoke-Ch047Kubectl -n kube-node-lease get lease $node -o json | ConvertFrom-Json
    Start-Sleep -Seconds 30
    $two = Invoke-Ch047Kubectl -n kube-node-lease get lease $node -o json | ConvertFrom-Json
    foreach ($lease in @($one,$two)) {
        $owners = @($lease.metadata.ownerReferences | Where-Object kind -eq Node)
        if ($lease.spec.holderIdentity -cne $node -or !$lease.metadata.uid -or $lease.metadata.deletionTimestamp -or $owners.Count -ne 1 -or
            $owners[0].uid -ne $workerIds[$node] -or $owners[0].name -cne $node) {
            throw 'Verify the Lease belongs to this kind worker before reopening it'
        }
    }
    if (!$one.spec.renewTime -or !$two.spec.renewTime -or $one.metadata.uid -ne $two.metadata.uid -or
        ([DateTimeOffset]$two.spec.renewTime) -le ([DateTimeOffset]$one.spec.renewTime)) {
        throw 'Review Lease evidence'
    }
    Test-Ch047Http
    $latest = Get-Ch047Worker $node
    $extra = @($latest.spec.taints | Where-Object {
        $null -ne $_ -and ($_.key -cne 'node.kubernetes.io/unschedulable' -or $_.effect -cne 'NoSchedule')
    })
    if (!$latest.spec.unschedulable -or $extra.Count) { throw 'Cordon or taints changed' }
    Invoke-Ch047Kubectl uncordon $node
    if ((Get-Ch047Worker $node).spec.unschedulable) { throw 'Uncordon not confirmed' }
}
Invoke-Ch047Kubectl get nodes -o wide
Invoke-Ch047Kubectl get pods -A --field-selector "spec.nodeName=$node" -o wide
```

After confirming the worker should accept new Pods, execute the following once. Run it only for a cordon created by this session.

```powershell
Restore-Ch047Worker
$cordonedHere = $false
Invoke-Ch047Kubectl -n ch047 get pods -o wide
Test-Ch047Http
```

Uncordon does not rebalance existing Pods or reverse completed evictions. If a drain timed out, inventory both nodes and the Deployment before deciding whether to resume or abort. Stop the maintenance change, preserve the current budget, and reconcile any partial movement. If a failed application check prevents reopening the worker, escalate for a reviewed recovery decision. Do not automatically uncordon an unhealthy worker from a cleanup handler.

## 11. Lab 7 — Node-maintenance tabletop

A production drain has waited ten minutes. A StatefulSet Pod is protected by a PDB. A monitoring DaemonSet remains, and a replacement is Pending because its volume requires a zone with no eligible capacity. The window is about to close.

**What should the on-call engineer do?** Pause the change and identify which eviction is blocked. The DaemonSet alone is expected when ignored. Inspect the PDB selector, current health and eviction response. Match the Pending Pod to its owner and check scheduling events, PVC, PV node affinity, attachment state and eligible workers in the required zone.

Confirm database quorum, writer placement and replication health with the database owner. If approved capacity can be added in the correct zone, wait for the replacement to become healthy and recheck the budget. Otherwise defer maintenance or obtain an approved extension. Never interpret the deadline as permission to detach a live writer's volume or bypass the PDB.

Record the remaining risk, decision owner, worker state, replacement UIDs, budget before and after recovery, endpoint evidence, service error rate and elapsed time. The scenario does not establish that service has recovered.

## 12. Special workload considerations

### StatefulSets and databases

StatefulSets preserve Pod identity and often use persistent volumes. Verify database replication, leader/follower topology, quorum, backup state, failover procedures and volume attachment behavior before eviction. For single-replica stateful workloads, drain may cause unavoidable downtime unless an application-level migration plan exists. **Never assume Kubernetes rescheduling alone guarantees safe database failover.**

### DaemonSets

Drain ignores DaemonSet-managed Pods only when `--ignore-daemonsets` is provided. It does not delete them. Monitoring, log shipping, CNI and storage agents may remain until the node is stopped or replaced. Their presence is expected and not proof that drain failed.

### Local storage

`emptyDir` contents are lost when the Pod is removed. Local PersistentVolumes can be pinned to a node and may prevent safe rescheduling. Treat local PV migration as a separate storage operation.

### PodDisruptionBudgets

Check both selector correctness and current `disruptionsAllowed`. Overlapping or misconfigured PDBs can block eviction. Do not bypass PDB protections to make a maintenance deadline without explicit incident-level authorization and risk assessment.

### Cloud-managed node groups

EKS managed node groups, AKS node pools and GKE node pools may orchestrate drains and upgrades automatically. Coordinate with the provider's upgrade settings, surge capacity, node termination behavior and maintenance windows. Avoid running conflicting manual drains during managed operations.

## 13. Troubleshooting matrix

| Symptom | Likely cause | Response |
|---|---|---|
| Drain blocked by PDB | Zero allowed disruptions | Restore replica health/add capacity |
| Drain refuses unmanaged Pod | No recognized controller owner | Identify owner and plan migration |
| Drain refuses `emptyDir` | Ephemeral data loss protection | Evaluate data loss before flag |
| DaemonSet Pod remains | Expected behavior | Use `--ignore-daemonsets` and verify agent health |
| Replacement Pending | Capacity, taints, affinity, topology | Scheduler events and node inventory |
| StatefulSet replacement stuck | PV attach/zone/quorum constraints | Storage and DB runbooks |
| Pod termination slow | Grace period, preStop, finalizer | Pod events, app shutdown behavior |
| Node still unschedulable | Cordon not reversed | Uncordon only after approval |
| Service errors after drain | Insufficient endpoints or bad readiness | App SLIs, Service endpoints |
| Node Ready but unhealthy | Kubelet/CSI/CNI or app issue | Node/Pod/infra metrics |

## 14. Production maintenance runbook

### Before change

1. Confirm change ticket, maintenance window, owner, communications and rollback authority.
2. Record cluster, node pool, zone, Kubernetes/kubelet version and node identity.
3. Inventory all Pods, owners, PDBs, PVs, local storage and critical services.
4. Check replica health, quorum, backups, topology, resource headroom and replacement capacity.
5. Define SLI thresholds, expected disruption and abort conditions.

### During change

1. Cordon the approved node.
2. Drain using Eviction API with `--ignore-daemonsets` after reviewing all workloads. Investigate blocked Pods before proceeding.
3. Validate replacements, endpoints and application health.
4. Perform approved infrastructure maintenance.
5. Verify node OS, kubelet, runtime, network, storage and Ready/Lease status.
6. Uncordon only when the node is healthy and cleared for service.

### After change

1. Confirm node conditions and no unexpected taints.
2. Verify desired/available replicas and StatefulSet health.
3. Check customer-facing SLIs, error rate, latency and capacity.
4. Record disruptions, exceptions, actual duration and remediation items.
5. Keep monitoring through the agreed observation window.

### Abort / rollback criteria

Abort if PDB protections cannot be satisfied, quorum is at risk, replacement Pods cannot schedule, persistent storage cannot attach safely, or application error budgets are being exhausted. A partially completed drain does **not** automatically reverse evictions. Recovery may require rescheduling, restoring capacity and application-level validation.

## 15. Cleanup

Save sanitized results outside the cluster. Confirm Docker context, cluster membership, Kubernetes identity and the state of both workers. Deleting this private cluster removes every workload on it. Do not reuse these steps on a shared cluster.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch047)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 3 -or (Compare-Object $allNames $nodes)) {
    throw 'Unexpected membership'
}
foreach ($worker in $workers) {
    if ((Get-Ch047Worker $worker).spec.unschedulable) { throw 'Review scheduling state' }
}
Invoke-Ch047Kubectl get pods -A
Invoke-Ch047Kubectl -n ch047 get 'deployment,pdb,service'
```

Proceed only when the inventory matches this disposable exercise.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch047-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch047 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remainingClusters = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remainingClusters -contains 'k8s-admin-ch047') { throw 'Verify removal' }
```

Keep the lab kubeconfig private. If it remains, confirm the path before removing only that file. A failed or interrupted setup requires a separate inventory check before disposal.

## 16. Acceptance checklist

- [ ] Cordon, drain, uncordon and Node deletion distinguished.
- [ ] Full node workload and storage inventory recorded.
- [ ] PDB and disruption allowance checked before drain.
- [ ] Replicated test workload deployed with readiness probe and PDB.
- [ ] Node cordoned without evicting existing Pods.
- [ ] PDB rejection observed, capacity added and selector-limited drain verified.
- [ ] DaemonSet and local-data behaviors explained.
- [ ] Replacement scheduling, endpoints and HTTP samples recorded with coverage limits.
- [ ] StatefulSet and volume-attachment risks reviewed.
- [ ] Rollback/abort criteria documented.
- [ ] Node restored to its intended scheduling state.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft. Live testing and independent technical review remain pending.

## 17. References

- [Safely Drain a Node](https://kubernetes.io/docs/tasks/administer-cluster/safely-drain-node/)
- [Disruptions and PodDisruptionBudgets](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [kubectl drain options](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_drain/)
- [API-initiated eviction](https://kubernetes.io/docs/concepts/scheduling-eviction/api-eviction/)
- [Configuring a disruption budget](https://kubernetes.io/docs/tasks/run-application/configure-pdb/)
- [kind cluster configuration](https://kind.sigs.k8s.io/docs/user/configuration/)
- [Nodes](https://kubernetes.io/docs/concepts/architecture/nodes/)
- [Taints and Tolerations](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/)
- [StatefulSets](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/)
- [Persistent Volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)

---

[← Previous · 046](046-node-architecture-kubelet-and-node-conditions.md) · [Chapter index](../README.md) · [Next · Chapter 048 — Kubernetes Version Upgrades →](048-kubernetes-version-upgrades.md)
