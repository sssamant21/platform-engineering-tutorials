# Chapter 021 — Kubernetes Scheduler Internals

**Track:** Kubernetes Administration · **Part 05:** Scheduling and Resource Management · **Status:** Draft — first content review complete, runtime acceptance pending

## 1. Objectives and operational scenario

You are the on-call SRE for a Kubernetes cluster. An application rollout stalls. Several Pods are `Pending` even though the nodes look healthy. First establish whether each Pod reached the scheduler and whether a node was assigned. Then identify the constraint, make the smallest safe change and prove recovery. The labs use standalone Pods to isolate each decision. For a Deployment, correct the owning template through its delivery process.

By the end of this chapter you should be able to:

1. Trace a Pod from creation through scheduling, binding, kubelet admission and startup.
2. Explain the scheduler's queueing, filtering, scoring, reserve/permit/pre-bind/bind/post-bind stages.
3. Interpret scheduling constraints, requests versus limits, and allocatable node resources.
4. Diagnose `FailedScheduling` events without confusing them with image-pull or container failures.
5. Describe preemption, priority classes, nominated nodes, scheduler profiles and scheduling gates.
6. Identify scheduler high-availability, performance and observability considerations.
7. Run six reproducible PowerShell/kind labs and collect incident evidence.

## 2. Scheduler architecture

A scheduling attempt has two cycles. The scheduling cycle selects a node. The binding cycle commits the assignment through the API. In the normal single-Pod path, scheduling cycles run serially within a scheduler, while binding cycles can overlap.

```mermaid
flowchart TD
    Q["Eligible queued Pod"] --> F["PreFilter and Filter"]
    F --> D{"Any feasible node?"}
    D -->|No| P["PostFilter, possible preemption"]
    P --> R["Wait for another attempt"]
    D -->|Yes| S["Rank candidates and select one"]
    S --> A["Reserve and Permit"]
    A -->|Approved| B["PreBind, Bind and PostBind"]
    A -->|Denied or timed out| U["Unreserve"]
    U --> R
    B --> K["Kubelet observes assignment"]
```

The diagram shows the main decision and selected failure paths. A Permit plugin can also ask the binding cycle to wait. A failure during reservation or a later step before successful binding can trigger cleanup through Unreserve.

The default scheduler is typically `kube-scheduler`, a control-plane component. It watches Pods without a node assignment and makes a binding decision based on the cluster's observed state. **The scheduler does not start containers**; the kubelet and runtime do that after binding.

Scheduling is not the same as autoscaling. If no node fits, a cluster autoscaler may provision capacity when configured, but the scheduler alone does not create nodes.

### Scheduling framework extension points

| Stage | Purpose | Operational relevance |
|---|---|---|
| PreEnqueue | Decide whether the Pod can enter the active queue | An intentional gate can hold a Pod before filtering |
| QueueSort | Determine Pod ordering | Priority influences order |
| PreFilter | Precompute Pod scheduling state | Constraints and resource analysis |
| Filter | Eliminate nodes that do not satisfy hard requirements | `0/N nodes available` evidence |
| PostFilter | Attempt recovery when no node is feasible | Preemption may be considered |
| PreScore / Score | Rank feasible nodes | Soft preferences and balancing |
| NormalizeScore | A scoring plugin may rescale its scores | The scheduler combines weighted plugin results |
| Reserve | Track plugin state for the selected node | Unreserve cleans up in reverse plugin order on failure |
| Permit | Approve, deny or delay binding | Plugin-controlled admission |
| PreBind | Final preparations before binding | Storage or custom plugins |
| Bind | Assign the Pod to a node | Pod gets `spec.nodeName` |
| PostBind | Notifications and bookkeeping | Scheduler extension behavior |

Plugin names and default weights vary by Kubernetes release and scheduler configuration. Treat this as a conceptual framework, not a fixed execution trace for every Kubernetes version.

## 3. Scheduling decisions: hard constraints versus preferences

A node must pass **all required Filter checks** to be feasible. Examples:

- Node has sufficient **unallocated requested CPU/memory**, relative to allocatable capacity.
- Pod's `nodeSelector` and required node affinity match labels.
- The Pod tolerates all applicable `NoSchedule` and `NoExecute` taints. `PreferNoSchedule` is a soft constraint.
- Required Pod affinity/anti-affinity and topology rules are satisfied.
- Volume topology and access constraints permit placement.
- Node schedulability and other enabled plugin checks permit placement. Inspect condition-related taints such as memory pressure.

After filtering, scoring ranks feasible nodes. Preferred affinity and soft topology preferences can influence placement but do not guarantee it.

**Important:** `kubectl top nodes` shows observed utilization, while scheduling typically uses **requests** and node allocatable capacity, not current CPU usage. A node with low observed CPU can still be unschedulable because requested CPU is already committed.

The scheduler can stop searching once it finds enough feasible nodes to score. Check the scheduler profile and `percentageOfNodesToScore` before assuming every feasible node was scored.

### Node capacity, allocatable and requests

Read `status.allocatable` from the Node object. It reflects the resources exposed for workloads after applicable reservations. Do not subtract system reservations from it a second time.

| CPU accounting example | Amount |
|---|---:|
| Node allocatable | 4000m |
| Existing effective Pod requests | 3500m |
| Remaining request capacity | 500m |
| New Pod request | 750m |
| Shortfall on this node | 250m |

Even if current consumption is only 800m, the scheduler cannot fit this request here without a change. Two nodes with 500m each cannot split a single 750m Pod between them. Evaluate each resource on each candidate node.

Use the admitted Pod spec. A limit can become the default request when no request or other default is supplied. Include relevant init peaks, concurrently running sidecars and Pod overhead. See [Chapter 017](017-init-containers-sidecars-and-probes.md) for a worked example.

This simplified model omits additional policy and plugin behavior. Requests influence placement; limits influence runtime enforcement. Memory pressure, ephemeral-storage exhaustion, PID pressure and runtime failures can still affect a Pod after it has been scheduled.

## 4. Pod lifecycle versus scheduling lifecycle

| Observation | Likely stage | Next action |
|---|---|---|
| Pod Pending, `nodeName` empty, FailedScheduling event | Scheduler cannot place | Inspect events, requests, selectors, taints, volumes |
| Pod Pending, nodeName assigned | Node assigned, possibly directly | Inspect kubelet, volume mount, sandbox, image pull |
| Pod `ContainerCreating` | Kubelet/runtime setup | Inspect events and node |
| Pod `ImagePullBackOff` | Image retrieval | Registry, image, credentials |
| Pod `CrashLoopBackOff` | Container repeatedly exits | Logs, exit codes, probes |
| Pod `Running` but unready | Application/probe readiness | Probe, app dependencies, EndpointSlices |

`Pending` is a Pod phase, not a precise diagnosis. Always check conditions, events, `spec.nodeName`, and container status.

## 5. Scheduling queues and backoff

The scheduler manages Pods awaiting scheduling in active, backoff and unschedulable states. A previously unschedulable Pod can be retried when relevant cluster changes occur, such as new node capacity, released resources, or label/taint changes. Queue mechanics and retry triggers depend on the scheduler version and enabled plugins.

**Incident implication:** A scheduling fix might not be reflected instantaneously. Observe the Pod events and node assignment after changes rather than repeatedly deleting Pods without understanding the constraint.

## 6. Priority and preemption

PriorityClasses assign integer priorities to Pods. Higher-priority Pods can be considered earlier and, under suitable conditions, may trigger preemption of lower-priority Pods to make room. Preemption is not guaranteed to resolve every scheduling constraint, especially affinity, storage, or topology conflicts.

Read this example only. It is cluster-scoped and is unnecessary for the labs. Set `preemptionPolicy: Never` when a workload should receive queue priority without evicting lower-priority Pods.

```yaml
apiVersion: scheduling.k8s.io/v1
kind: PriorityClass
metadata:
  name: application-important
value: 100000
globalDefault: false
preemptionPolicy: Never
description: "Example only; requires cluster governance approval"
```

Do **not** create production PriorityClasses without governance. Cluster-scoped priorities can displace unrelated workloads. Preemption interacts with disruption and grace periods; `nominatedNodeName` is a scheduling hint, not proof of final placement.

When preemption is allowed, the scheduler tries to respect PodDisruptionBudgets when selecting victims, but that protection is best effort. Removing lower-priority Pods cannot add a missing node label or change a volume’s zone. Victims may also need time to terminate.

## 7. Scheduler profiles and multiple schedulers

A Pod normally uses `spec.schedulerName: default-scheduler` unless a different scheduler is configured. Clusters can define scheduler profiles and custom schedulers, but misconfiguration can leave Pods unscheduled. Confirm which scheduler is responsible before debugging custom plugin behavior.

One scheduler process can serve several named profiles with different plugins or weights. They share a queue and must agree on queue sorting. A separate scheduler process can serve a different name. If no active scheduler handles the requested name, a Pod can wait with no useful scheduling events. Lab A inspects the actual scheduler name.

### Availability and performance

In a highly available control plane, replicas of the same scheduler normally use leader election. A standby can take over after leadership is lost. Existing running Pods can continue while new assignments wait. Check leader health, API connectivity and pending work before blaming capacity. This lab uses one control-plane node and does not test failover.

On large clusters the scheduler can stop searching once it finds enough feasible nodes. Scoring therefore need not include every feasible node in the cluster. Faster searches can trade off placement quality. Compare queue delay, attempt duration and placement outcomes before tuning `percentageOfNodesToScore`.

Scheduling gates (`spec.schedulingGates`) deliberately prevent scheduling until the gates are removed by an authorized controller or operator. Set gates at creation. Later edits can remove gates but cannot add new ones. Clearing the last gate makes the Pod eligible for scheduling. It still has to pass placement checks.

## 8. Lab prerequisites and safety

Use PowerShell on Windows with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session throughout the exercise. Keep the working folder private and outside Git. Use a disposable three-node cluster with access to busybox:1.36.1. Use PowerShell 7.3+ for native argument passing.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch021') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch021 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
  - role: worker
  - role: worker
'@ | Set-Content -Encoding ascii .\kind-config.yaml
kind create cluster --name k8s-admin-ch021 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch021-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch021Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch021 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch021Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch021Kubectl get nodes -o wide
Invoke-Ch021Kubectl version
$clusterUid = Invoke-Ch021Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch021`, one control plane and two workers. Use Kubernetes v1.30 or newer for stable scheduling gates. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$expected = @('k8s-admin-ch021-control-plane','k8s-admin-ch021-worker','k8s-admin-ch021-worker2')
$inventory = Invoke-Ch021Kubectl get nodes -o json | ConvertFrom-Json
if (Compare-Object $expected $inventory.items.metadata.name) { throw 'Unexpected nodes' }
$workerNodes = @($inventory.items | Where-Object {
    !$_.metadata.labels.PSObject.Properties['node-role.kubernetes.io/control-plane']
} | Sort-Object { $_.metadata.name })
$workers = @($workerNodes | ForEach-Object { $_.metadata.name })
if ($workers.Count -ne 2) { throw 'Expected two workers' }
$hostLabel = $workerNodes[1].metadata.labels.'kubernetes.io/hostname'
foreach ($node in $inventory.items) {
    if ($node.metadata.labels.PSObject.Properties['training.example.com/pool'] -or
        $node.metadata.labels.PSObject.Properties['training.example.com/nonexistent'] -or
        ($node.spec.taints | Where-Object key -eq 'training.example.com/dedicated')) { throw 'Existing training constraint' }
}
if (!$hostLabel -or @($inventory.items | Where-Object { $_.metadata.labels.'kubernetes.io/hostname' -eq $hostLabel }).Count -ne 1) {
    throw 'Expected unique hostname label'
}
Invoke-Ch021Kubectl create namespace ch021
$nsUid = Invoke-Ch021Kubectl get namespace ch021 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing namespace UID' }
$workers
```

### How to collect evidence

Keep the UTC time, Pod UID, scheduler, node name, PodScheduled condition and matching event for each exercise. These helpers wait for the expected reason so an unrelated Pending state cannot pass. Event wording and retention vary. If a check times out, inspect the full event and mark the result unverified until the cause is established.

A taint removal using a trailing minus matches key and effect even when a value is supplied. For these disposable workers the helper checks the original node UID and the exact key, value and effect in a single JSON Patch. If the list changes position, inspect the current state before retrying. Keep the lab folder private.

```powershell
# Read the original worker identity and test the live taint before removing it.
function Remove-Ch021Taint {
    param([int]$Index, [string]$Key, [string]$Value, [string]$Effect)
    $original = $workerNodes[$Index]
    $node = Invoke-Ch021Kubectl get node $workers[$Index] -o json | ConvertFrom-Json -ErrorAction Stop
    if (!$original.metadata.uid -or $node.metadata.uid -cne $original.metadata.uid) { throw 'Worker identity changed' }
    $positions = @(for ($j = 0; $j -lt $node.spec.taints.Count; $j++) {
        $item = $node.spec.taints[$j]
        if ($item.key -ceq $Key -and $item.effect -ceq $Effect) { $j }
    })
    if ($positions.Count -ne 1 -or $node.spec.taints[$positions[0]].value -cne $Value) {
        throw 'Missing or changed lab taint. Inspect the worker before cleanup.'
    }
    $path = "/spec/taints/$($positions[0])"
    $ops = @(
        @{ op='test'; path='/metadata/uid'; value=$original.metadata.uid }
        @{ op='test'; path="$path/key"; value=$Key }
        @{ op='test'; path="$path/value"; value=$Value }
        @{ op='test'; path="$path/effect"; value=$Effect }
        @{ op='remove'; path=$path }
    )
    $ops | ConvertTo-Json -Depth 5 | Set-Content -Encoding ascii -ErrorAction Stop .\remove-taint.json
    Invoke-Ch021Kubectl patch node $workers[$Index] --type=json --patch-file .\remove-taint.json
}
function Get-Ch021Pod {
    param([string]$Name)
    Invoke-Ch021Kubectl -n ch021 get pod $Name -o json | ConvertFrom-Json
}
function Assert-Ch021BlockedPod {
    param([string]$Name, [string]$ExpectedUid)
    $live = Get-Ch021Pod $Name
    if (!$ExpectedUid -or $live.metadata.uid -cne $ExpectedUid -or $live.metadata.deletionTimestamp -or
        $live.spec.nodeName -or $live.status.phase -ne 'Pending') { throw 'Target changed. Repeat diagnosis.' }
}
function Wait-Ch021Blocked {
    param([string]$Name,[string]$Pattern)
    $observedUid = $null
    $deadline = (Get-Date).AddSeconds(120)
    do {
        $p = Get-Ch021Pod $Name
        if ($p.spec.nodeName) { throw "Unexpected placement of $Name" }
        $uid = $p.metadata.uid
        if (!$uid -or $p.metadata.deletionTimestamp -or ($observedUid -and $uid -cne $observedUid)) {
            throw "Missing, deleting or replaced Pod $Name"
        }
        $observedUid = $uid
        $condition = $p.status.conditions | Where-Object type -eq PodScheduled
        $events = Invoke-Ch021Kubectl -n ch021 get events --field-selector "involvedObject.uid=$uid" -o json | ConvertFrom-Json
        $reason = $events.items | Where-Object { $_.involvedObject.uid -ceq $uid -and $_.reason -eq 'FailedScheduling' -and $_.message -match $Pattern }
        if ($p.status.phase -eq 'Pending' -and $condition.status -eq 'False' -and
            $condition.reason -eq 'Unschedulable' -and $condition.message -match $Pattern -and $reason) {
            $reason | Format-Table reason,message -Wrap | Out-Host
            return $uid
        }
        Start-Sleep 2
    } while ((Get-Date) -lt $deadline)
    throw "Inspect conditions and events for $Name"
}
```

Require the current PodScheduled message and a FailedScheduling event for the same UID to agree on the cause. If they disagree, inspect both records and leave the result open. A preflight read cannot make a later name-based delete atomic. Stop on concurrent changes.

## 9. Lab A — Observe normal scheduling and binding

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: baseline
  namespace: ch021
spec:
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 25m
          memory: 16Mi
'@ | Set-Content -Encoding ascii .\baseline.yaml

Invoke-Ch021Kubectl apply --dry-run=server -f .\baseline.yaml
Invoke-Ch021Kubectl apply -f .\baseline.yaml
Invoke-Ch021Kubectl -n ch021 wait --for=condition=Ready pod/baseline --timeout=180s
Invoke-Ch021Kubectl -n ch021 get pod baseline -o wide
$base = Get-Ch021Pod baseline
$base.metadata.uid, $base.spec.schedulerName, $base.spec.nodeName
$base.status.conditions | Format-Table type,status,reason
if (!$base.spec.nodeName -or $base.spec.schedulerName -ne 'default-scheduler') { throw 'Review scheduler profile and placement' }
Invoke-Ch021Kubectl -n ch021 get events --sort-by=.metadata.creationTimestamp
```

**Expected:** Pod has a nodeName and reaches Ready. The selected node can vary. Capture the `Scheduled` event and Pod UID.

## 10. Lab B — Required node selector prevents scheduling

### B1. Require a label absent from every node

Predict the result. Both workers can have plenty of CPU and still fail the selector. The node label added in B2 must match the key and value below exactly.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: selector-blocked
  namespace: ch021
spec:
  nodeSelector:
    training.example.com/pool: lab
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 25m
          memory: 16Mi
'@ | Set-Content -Encoding ascii .\selector-blocked.yaml

Invoke-Ch021Kubectl apply -f .\selector-blocked.yaml
$selectorUid = Wait-Ch021Blocked selector-blocked 'affinity|selector'
Invoke-Ch021Kubectl -n ch021 get pod selector-blocked -o wide
Invoke-Ch021Kubectl -n ch021 describe pod selector-blocked
```

**Expected:** Pod Pending with no assigned node; FailedScheduling event refers to node affinity/selector mismatch.

### B2. Resolve by labeling a disposable worker

```powershell
Invoke-Ch021Kubectl label node $workers[0] training.example.com/pool=lab
Invoke-Ch021Kubectl -n ch021 wait --for=condition=Ready pod/selector-blocked --timeout=180s
$placed = Get-Ch021Pod selector-blocked
if ($placed.metadata.uid -ne $selectorUid -or $placed.spec.nodeName -ne $workers[0]) { throw 'Check label and Pod identity' }
Invoke-Ch021Kubectl -n ch021 get pod selector-blocked -o wide
```

**Expected:** Pod schedules onto the labeled worker. **Do not label production nodes merely to satisfy an unreviewed application request.** Review workload policy and placement requirements first.

## 11. Lab C — Taints and tolerations

### C1. Add a NoSchedule taint to the other worker

```powershell
Invoke-Ch021Kubectl taint nodes $workers[1] training.example.com/dedicated=restricted:NoSchedule
Invoke-Ch021Kubectl describe node $workers[1]
```

Create a Pod requiring the tainted worker, but without a toleration:

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: taint-blocked
  namespace: ch021
spec:
  nodeSelector:
    kubernetes.io/hostname: "PLACEHOLDER"
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 25m
          memory: 16Mi
'@.Replace('PLACEHOLDER', $hostLabel) | Set-Content -Encoding ascii .\taint-blocked.yaml

Invoke-Ch021Kubectl apply -f .\taint-blocked.yaml
# Some scheduler events report an untolerated taint without including its key.
$targetNode = Invoke-Ch021Kubectl get node $workers[1] -o json | ConvertFrom-Json
if (!($targetNode.spec.taints | Where-Object {
    $_.key -eq 'training.example.com/dedicated' -and $_.value -eq 'restricted' -and $_.effect -eq 'NoSchedule'
})) { throw 'Expected NoSchedule taint missing on the selected worker' }
$taintUid = Wait-Ch021Blocked taint-blocked 'training\.example\.com/dedicated|untolerated taint'
Invoke-Ch021Kubectl -n ch021 describe pod taint-blocked
```

**Expected:** Pending because it targets the tainted node and lacks a matching toleration. Confirm the event rather than inferring from the Pod phase.

### C2. Recreate with explicit toleration

Kubernetes allows adding tolerations to an existing Pod. Here we deliberately recreate the disposable Pod to compare two manifests and observe a new UID. The hostname selector stays unchanged.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: taint-blocked
  namespace: ch021
spec:
  nodeSelector:
    kubernetes.io/hostname: "PLACEHOLDER"
  tolerations:
    - key: training.example.com/dedicated
      operator: Equal
      value: restricted
      effect: NoSchedule
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 25m
          memory: 16Mi
'@.Replace('PLACEHOLDER', $hostLabel) | Set-Content -Encoding ascii .\taint-tolerated.yaml

Invoke-Ch021Kubectl create --dry-run=client -f .\taint-tolerated.yaml -o yaml
Assert-Ch021BlockedPod taint-blocked $taintUid
Invoke-Ch021Kubectl -n ch021 delete pod taint-blocked --timeout=120s
Invoke-Ch021Kubectl apply -f .\taint-tolerated.yaml
Invoke-Ch021Kubectl -n ch021 wait --for=condition=Ready pod/taint-blocked --timeout=180s
$tolerated = Get-Ch021Pod taint-blocked
if ($tolerated.metadata.uid -eq $taintUid -or $tolerated.spec.nodeName -ne $workers[1]) { throw 'Unexpected replacement or node' }
Invoke-Ch021Kubectl -n ch021 get pod taint-blocked -o wide
Remove-Ch021Taint 1 'training.example.com/dedicated' 'restricted' 'NoSchedule'
```

**Expected:** Pod schedules on the tainted worker. Tolerations **permit** scheduling but do not by themselves **attract** Pods; the nodeSelector supplies the required placement. Before removal, verify the taint still belongs to the lab. kubectl matches the key and effect for removal even when you include the value. Stop if ownership or the value changed. NoSchedule does not evict existing Pods.

## 12. Lab D — Resource requests exceed node allocatable

The value `"1000"` requests **1,000 CPU cores**. By contrast, `1000m` requests one core. Check allocatable CPU first. This exercise assumes ordinary kind nodes and a namespace that admits the oversized request.

```powershell
foreach ($node in $inventory.items) {
    $cpu = $node.status.allocatable.cpu
    $node.metadata.name, $cpu
    if ($cpu -notmatch '^[0-9]+m?$') { throw 'Inspect CPU quantity manually' }
    $cores = if ($cpu.EndsWith('m')) { [double]$cpu.TrimEnd('m') / 1000 } else { [double]$cpu }
    if ($cores -ge 1000) { throw 'Oversized request is not guaranteed to fail' }
}
```

Submit the deliberately oversized request.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: resource-blocked
  namespace: ch021
spec:
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: "1000"
          memory: 16Mi
'@ | Set-Content -Encoding ascii .\resource-blocked.yaml

Invoke-Ch021Kubectl apply -f .\resource-blocked.yaml
$resourceUid = Wait-Ch021Blocked resource-blocked 'Insufficient cpu'
Invoke-Ch021Kubectl -n ch021 describe pod resource-blocked
Invoke-Ch021Kubectl describe node $workers[0]
```

**Expected:** Pending with `Insufficient cpu` (assuming kind nodes have fewer than 1000 allocatable CPU cores). This request reserves no actual CPU because the Pod never schedules.

**Recovery:** Delete the disposable Pod and recreate with a realistic request:

```powershell
(Get-Content .\resource-blocked.yaml -Raw).Replace('cpu: "1000"','cpu: 25m') | Set-Content -Encoding ascii .\resource-fixed.yaml
$corrected = Invoke-Ch021Kubectl create --dry-run=client -f .\resource-fixed.yaml -o json | ConvertFrom-Json
if ($corrected.spec.containers[0].resources.requests.cpu -ne '25m') { throw 'Request was not corrected' }
Assert-Ch021BlockedPod resource-blocked $resourceUid
Invoke-Ch021Kubectl -n ch021 delete pod resource-blocked --timeout=120s
Invoke-Ch021Kubectl apply --dry-run=server -f .\resource-fixed.yaml
Invoke-Ch021Kubectl apply -f .\resource-fixed.yaml
Invoke-Ch021Kubectl -n ch021 wait --for=condition=Ready pod/resource-blocked --timeout=180s
$small = Get-Ch021Pod resource-blocked
if ($small.metadata.uid -eq $resourceUid -or !$small.spec.nodeName -or
    $small.spec.containers[0].resources.requests.cpu -ne '25m') { throw 'Check admitted request and placement' }
Invoke-Ch021Kubectl -n ch021 get pod resource-blocked -o wide
```

**Expected:** Pod schedules and becomes Ready. The change demonstrates resource fit. Size production requests from measured demand and service objectives.

## 13. Lab E — Preferred node affinity versus required affinity

Create two Pods that differ only in affinity semantics:

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: preferred-affinity
  namespace: ch021
spec:
  affinity:
    nodeAffinity:
      preferredDuringSchedulingIgnoredDuringExecution:
        - weight: 100
          preference:
            matchExpressions:
              - key: training.example.com/nonexistent
                operator: In
                values: ["yes"]
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 25m
          memory: 16Mi
---
apiVersion: v1
kind: Pod
metadata:
  name: required-affinity
  namespace: ch021
spec:
  affinity:
    nodeAffinity:
      requiredDuringSchedulingIgnoredDuringExecution:
        nodeSelectorTerms:
          - matchExpressions:
              - key: training.example.com/nonexistent
                operator: In
                values: ["yes"]
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 25m
          memory: 16Mi
'@ | Set-Content -Encoding ascii .\affinity.yaml

Invoke-Ch021Kubectl apply -f .\affinity.yaml
Invoke-Ch021Kubectl -n ch021 wait --for=condition=Ready pod/preferred-affinity --timeout=180s
$requiredUid = Wait-Ch021Blocked required-affinity 'affinity|selector'
Invoke-Ch021Kubectl -n ch021 get pods preferred-affinity required-affinity -o wide
Invoke-Ch021Kubectl -n ch021 describe pod required-affinity
```

**Expected:** preferred-affinity schedules despite no matching preference; required-affinity remains Pending. This demonstrates soft versus hard placement, not a deterministic node ranking.

## 14. Lab F — Scheduling gates and intentional delay

A scheduling gate deliberately holds a Pod before scheduler placement:

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: gated
  namespace: ch021
spec:
  schedulingGates:
    - name: training.example.com/approval
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 25m
          memory: 16Mi
'@ | Set-Content -Encoding ascii .\gated.yaml

Invoke-Ch021Kubectl apply --dry-run=server -f .\gated.yaml
Invoke-Ch021Kubectl apply -f .\gated.yaml
$gatePod = Get-Ch021Pod gated
$gates = @($gatePod.spec.schedulingGates)
if ($gatePod.spec.nodeName -or !$gatePod.metadata.uid -or $gates.Count -ne 1 -or
    $gates[0].name -ne 'training.example.com/approval') { throw 'Inspect unexpected gate state' }
Invoke-Ch021Kubectl -n ch021 get pod gated -o wide
Invoke-Ch021Kubectl -n ch021 describe pod gated
```

**Expected:** Pod remains unscheduled with a scheduling-gated condition/message, not necessarily a FailedScheduling event. To approve scheduling in this **disposable** lab:

```powershell
$patch = @(
    @{op='test'; path='/metadata/uid'; value=$gatePod.metadata.uid}
    @{op='test'; path='/spec/schedulingGates'; value=$gates}
    @{op='remove'; path='/spec/schedulingGates/0'}
)
ConvertTo-Json -InputObject $patch -Depth 6 | Set-Content -Encoding ascii .\approve.json
Invoke-Ch021Kubectl -n ch021 patch pod gated --type=json --patch-file .\approve.json
Invoke-Ch021Kubectl -n ch021 wait --for=condition=Ready pod/gated --timeout=180s
$approved = Get-Ch021Pod gated
if ($approved.metadata.uid -ne $gatePod.metadata.uid -or $approved.spec.schedulingGates -or
    !$approved.spec.nodeName) { throw 'Check gate removal and binding' }
Invoke-Ch021Kubectl -n ch021 get pod gated -o wide
```

**Expected:** after removing the gate, the Pod can be scheduled. If validation fails, check the API version, permissions and admission policy. A failed JSON Patch test means the object changed. Inspect it again before continuing.

## 15. Scheduler observability and diagnostics

### Essential read-only commands

```powershell
Invoke-Ch021Kubectl -n ch021 get pods -o wide
Invoke-Ch021Kubectl -n ch021 get events --sort-by=.metadata.creationTimestamp
Invoke-Ch021Kubectl -n ch021 describe pod required-affinity
Invoke-Ch021Kubectl get nodes -o wide
Invoke-Ch021Kubectl describe nodes
Invoke-Ch021Kubectl get priorityclasses
```

For self-managed control planes, scheduler logs and metrics may be available from `kube-scheduler` static Pods or component endpoints, subject to access controls. Managed Kubernetes platforms may not expose control-plane logs directly; use provider-specific logging, audit trails and metrics.

### Useful metrics and signals

- Scheduling attempts, successes, failures and unschedulable Pods.
- Scheduling duration distributions (including queue and framework plugin latency where exposed).
- Pending Pod age and event reasons.
- Node allocatable versus sum of Pod requests.
- Autoscaler decisions, provisioning latency and scale-up failures.
- Node conditions, taints, volume topology and resource fragmentation.

Do not assume metric names remain identical across Kubernetes versions. Confirm the actual scheduler metrics endpoint and label schema before writing alerts.

## 16. Incident investigation decision tree

1. **Is there a Pod object?** If a controller cannot create one, inspect its events for admission or ResourceQuota rejection. A rejected create request never reaches scheduler filtering.
2. **Is a node assigned?** With `spec.nodeName` set, inspect kubelet admission, image, sandbox and volume events. Direct assignment can bypass the scheduler.
3. **Is scheduling intentionally delayed?** Inspect gates and scheduler name. Check scheduler health if several unrelated workloads are waiting.
4. **Which checks failed?** Group reasons by node. Compare resource requests to allocatable, selectors to labels, tolerations to taints and volume topology to eligible zones. Resolving one constraint can expose another.
5. **Did recovery reach the user?** Check assignment and readiness first. For a service, verify eligible endpoints and a real request. For a batch task, verify completion and output.

### Evidence table

| Evidence | What it tells you | Pitfall |
|---|---|---|
| Pod events | Scheduler rejection reasons | Events expire; capture promptly |
| `spec.nodeName` | Whether a node was assigned | Node assignment does not mean container started |
| Node allocatable | Scheduling resource budget | Not the same as capacity or live utilization |
| Pod requests | Resources reserved for scheduling | Limits and real usage differ |
| Node labels/taints | Placement eligibility | Changing labels can affect many workloads |
| Pod affinity rules | Required vs preferred placement | Soft preference is not a guarantee |
| PVC/volume topology | Storage feasibility | Requires CSI/storage context |
| Scheduler metrics/logs | Queue/plugin behavior | Access varies by platform |

## 17. Production remediation runbook

1. **Scope and safety:** Confirm cluster, namespace, workload owner, business impact, and recent change.
2. **Classify:** Is the Pod unscheduled or already assigned to a node? Inspect `spec.nodeName`.
3. **Capture:** Pod YAML (without secrets), events, requests, node allocatable, selectors, affinity, taints, PVC status.
4. **Determine constraint:** Resource shortage, placement mismatch, volume topology, gate, priority, or scheduler/plugin issue.
5. **Review change:** Prefer correcting incorrect Pod templates, adjusting planned capacity, or fixing authorized node labels/taints. Do not indiscriminately remove security/isolation constraints.
6. **Execute safely:** Apply approved change through the source of truth; account for GitOps and HPA/autoscaler ownership.
7. **Validate:** New Pod binds, starts, becomes Ready, enters expected Service endpoints and meets application SLOs.
8. **Prevent:** Add capacity forecasting, placement policy checks, admission tests, Pending-age alerts and operational runbooks.

### SRE/DBRE considerations

Stateful workloads can be blocked by PVC zone affinity, `ReadWriteOnce` attachment constraints, anti-affinity, and quorum-aware placement. For Elasticsearch/OpenSearch, Kafka and databases, reducing hard anti-affinity to force scheduling can undermine failure-domain isolation. Review data safety and topology before relaxing rules.

## 18. Cleanup and rollback

Save the evidence before cleanup. Verify the local engine, three nodes and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch021)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 3 -or (Compare-Object $expected $nodes)) {
    throw 'Unexpected cluster membership'
}
Invoke-Ch021Kubectl get nodes
$currentUid = Invoke-Ch021Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
$currentNs = Invoke-Ch021Kubectl get namespace ch021 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace identity changed' }
Invoke-Ch021Kubectl get pods -A
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch021-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
Invoke-Ch021Kubectl delete namespace ch021 --timeout=180s
$first = Invoke-Ch021Kubectl get node $workers[0] -o json | ConvertFrom-Json
$second = Invoke-Ch021Kubectl get node $workers[1] -o json | ConvertFrom-Json
if ($first.metadata.uid -ne $workerNodes[0].metadata.uid -or $second.metadata.uid -ne $workerNodes[1].metadata.uid) { throw 'Worker identity changed' }
if ($first.metadata.labels.'training.example.com/pool' -eq 'lab') {
    Invoke-Ch021Kubectl label node $workers[0] training.example.com/pool-
}
if ($second.spec.taints | Where-Object {
    $_.key -eq 'training.example.com/dedicated' -and $_.value -eq 'restricted' -and $_.effect -eq 'NoSchedule'
}) {
    Remove-Ch021Taint 1 'training.example.com/dedicated' 'restricted' 'NoSchedule'
}
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch021-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch021 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch021') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 19. Acceptance checklist

- [ ] Created and verified isolated three-node kind cluster.
- [ ] Observed successful Pod scheduling and node binding.
- [ ] Reproduced nodeSelector mismatch and fixed it with a disposable node label.
- [ ] Reproduced untolerated NoSchedule taint and recovered with explicit toleration.
- [ ] Demonstrated impossible CPU request and corrected the Pod specification.
- [ ] Compared preferred and required node affinity outcomes.
- [ ] Confirmed gate removal and binding on the same Pod UID. Leave open if blocked.
- [ ] Distinguished scheduler rejection from kubelet/container startup failure.
- [ ] Collected sanitized events, node allocatable and Pod placement evidence.
- [ ] Removed disposable node mutations, namespace and cluster.

## 20. Knowledge check

1. Which component binds a Pod to a node, and which starts its containers?
2. What is the difference between Filter and Score?
3. Why can a node with low observed CPU still reject a Pod for insufficient CPU?
4. What is the difference between required and preferred node affinity?
5. Why does a toleration not force a Pod onto a tainted node?
6. What does a scheduling gate do?
7. When might preemption fail to resolve an unschedulable Pod?
8. Why is `spec.nodeName` useful in incident triage?
9. How can PVC topology make a Pod Pending?
10. What should be validated beyond a successful scheduling event?

### Answer key

1. The scheduler normally submits the binding. The kubelet directs the container runtime on the assigned node.
2. Filter excludes incompatible nodes. Score ranks feasible candidates when a choice remains.
3. Resource fit compares effective requests with allocatable capacity. Idle workloads can already account for most of that capacity.
4. Required affinity restricts eligibility. Preferred affinity contributes to ranking without requiring a match.
5. Tolerating a taint removes that exclusion. Other filters and scores still apply.
6. A gate defers scheduling until all gates have been removed. It reserves no node.
7. Preemption cannot fix a missing label, incompatible storage zone or a request larger than every node.
8. A populated node name points triage toward node-side startup. It does not establish readiness or identify who assigned the node.
9. A bound volume can restrict the Pod to a zone where no node satisfies the other filters. Inspect the claim, PV node affinity and StorageClass binding mode.
10. Verify the intended placement, working containers, readiness, applicable endpoints and user-visible results.

## 21. Status and next chapter

### Primary references

- [Scheduling framework](https://kubernetes.io/docs/concepts/scheduling-eviction/scheduling-framework/)
- [Kubernetes scheduler](https://kubernetes.io/docs/concepts/scheduling-eviction/kube-scheduler/)
- [Assigning Pods to nodes](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/)
- [Taints and tolerations](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/)
- [Pod scheduling readiness](https://kubernetes.io/docs/concepts/scheduling-eviction/pod-scheduling-readiness/)
- [Priority and preemption](https://kubernetes.io/docs/concepts/scheduling-eviction/pod-priority-preemption/)
- [Requests and limits](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Scheduler profiles](https://kubernetes.io/docs/reference/scheduling/config/)
- [Resource quotas](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [Scheduler leader election](https://kubernetes.io/docs/reference/command-line-tools-reference/kube-scheduler/)
- [Pod updates](https://kubernetes.io/docs/concepts/workloads/pods/)
- [Scheduler performance tuning](https://kubernetes.io/docs/concepts/scheduling-eviction/scheduler-perf-tuning/)

### Validation status

**Draft.** Record actual observations for Labs A–F and cleanup. Runtime acceptance remains pending. Leader failover and large-cluster performance are conceptual topics only.

---

[← Previous · 020](020-workload-administration-and-recovery-lab.md) · [Chapter index](../README.md) · [Next · Chapter 022 — Node Selectors and Affinity Rules →](022-node-selectors-and-affinity-rules.md)
