# Chapter 025 — Scheduling and Resource Pressure Troubleshooting Lab

**Track:** Kubernetes Administration · **Part 05 — Scheduling and Resource Management**  
**Type:** Integrated production-operations capstone · **Status:** Draft — first content review complete, runtime acceptance pending  
**Prerequisites:** Chapters 021–024, Docker Desktop, kind, kubectl, PowerShell 7.3+ on Windows

## 1. Mission: recover a degraded application safely

You are the on-call SRE. The API is healthy at baseline, but several proposed workload changes fail. Reproduce six incidents one at a time so you can identify the cause of each failure.

- A selector matches no worker.
- A dedicated worker rejects a Pod without a toleration.
- A CPU request exceeds every node’s allocatable capacity.
- A hard spread rule cannot place a second replica.
- A disposable container attempts an allocation larger than its memory limit.
- A namespace quota denies a second Pod.

Keep the API available while you troubleshoot. The standalone Pods isolate scheduler decisions from controller retries. For a managed workload, correct its owning template through the approved delivery process.

This chapter integrates **021 Scheduler Internals**, **022 Node Selectors and Affinity Rules**, **023 Taints, Tolerations and Topology Spread**, and **024 Resource Requests, Limits, QoS and Quotas**.

**Safety:** Run only against the dedicated disposable kind cluster. Do not inject node pressure, force-delete stateful Pods, or change production taints, quotas or priority policies.

## 2. Learning outcomes

By the end of this capstone you should be able to:

1. Triage a Pod through admission, scheduling, binding, kubelet startup and readiness.
2. Interpret `FailedScheduling` reasons and correlate them with node allocatable capacity.
3. Diagnose node selectors, required affinity, taints and tolerations together.
4. Explain how topology spread changes eligible placement and why replicas can remain Pending.
5. Distinguish CPU scheduling reservation from CPU usage and throttling.
6. Differentiate `OOMKilled` from node-pressure `Evicted`.
7. Verify LimitRange defaults and diagnose ResourceQuota admission failures.
8. Validate recovery using Pod placement, Ready replicas, Service endpoints and application HTTP.
9. Write an incident timeline, root-cause summary, rollback and prevention plan.

## 3. Architecture and fault domains

| Checkpoint | Question | Evidence |
|---|---|---|
| Admission | Was the Pod stored? | API response or a controller’s FailedCreate event |
| Scheduling | Can any node satisfy all hard requirements? | PodScheduled condition, scheduler event and node labels |
| Startup | Can the assigned node start the container? | Pull, mount and sandbox events |
| Runtime | Did a process terminate or did the kubelet evict the Pod? | Container termination reason, Pod status and node health |
| Service | Does the application answer? | Ready target UIDs, DNS resolution and an HTTP response |

**Key diagnostic rule:** Do not investigate a quota-denied object as a Pending Pod; it may not exist. Do not investigate an already-bound Pod's `OOMKilled` state as a scheduler failure.

## 4. Lab SLOs and acceptance criteria

These are **training targets**, not real production service-level guarantees.

| ID | Test | Expected evidence |
|---|---|---|
| A01 | Isolation | Correct kind context, three Ready nodes |
| A02 | Baseline | 2/2 API replicas Ready, HTTP response |
| A03 | Placement failure | Pending Pod, empty nodeName, selector event |
| A04 | Placement recovery | Corrected Pod Ready on eligible node |
| A05 | Taint failure | Untolerated NoSchedule event |
| A06 | Taint recovery | Narrow toleration plus selector works |
| A07 | Resource request failure | Insufficient CPU event |
| A08 | Resource recovery | Realistic request leads to Ready Pod |
| A09 | Topology failure | Hard spread prevents some replicas |
| A10 | Topology recovery | Eligible domains restored, desired Ready |
| A11 | OOM | OOMKilled termination reason with zero restarts |
| A12 | Quota rejection | API denial and quota usage evidence |
| A13 | Quota recovery | Object admitted after controlled capacity release |
| A14 | Final health | API HTTP, Ready Pods, expected endpoints |
| A15 | Evidence/cleanup | Sanitized incident report and cluster deletion |

**Mandatory for the training score:** A01–A10 and A12–A15. Full validation requires all 15 items. A11 may be Blocked if the disposable environment cannot reproduce the bounded OOM test; full validation requires a compatible environment later. Never mark a test Passed without observed output.

## 5. Phase 0 — Build a disposable environment

Use PowerShell on Windows with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session throughout the exercise. Keep the working folder private and outside Git. Use a disposable three-node cluster with access to `busybox:1.36.1`, `nginx:stable` and `python:3.12-alpine`. Record resolved image IDs because tags may change. Use PowerShell 7.3+ for native argument passing.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch025') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch025 -ErrorAction Stop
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
kind create cluster --name k8s-admin-ch025 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch025-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch025Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch025 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch025Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch025Kubectl get nodes -o wide
Invoke-Ch025Kubectl version
$clusterUid = Invoke-Ch025Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch025`, one control plane and two workers. Use Kubernetes v1.33 or newer for the stable node inclusion policies in this lab. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$expected = @('k8s-admin-ch025-control-plane','k8s-admin-ch025-worker','k8s-admin-ch025-worker2')
$inventory = Invoke-Ch025Kubectl get nodes -o json | ConvertFrom-Json
if (Compare-Object $expected $inventory.items.metadata.name) { throw 'Unexpected nodes' }
$workerNodes = @($inventory.items | Where-Object {
    !$_.metadata.labels.PSObject.Properties['node-role.kubernetes.io/control-plane']
} | Sort-Object { $_.metadata.name })
$workers = @($workerNodes | ForEach-Object { $_.metadata.name })
if ($workers.Count -ne 2) { throw 'Expected two workers' }
$hostnames = @($workerNodes | ForEach-Object { $_.metadata.labels.'kubernetes.io/hostname' })
$hostLabels = @($workerNodes | ForEach-Object { $_.metadata.labels.'kubernetes.io/hostname' } | Where-Object { $_ } | Sort-Object -Unique)
if ($hostLabels.Count -ne 2) { throw 'Expected two distinct hostname domains' }
foreach ($node in $inventory.items) {
    if ($node.metadata.labels.PSObject.Properties['workload.example.com/pool'] -or
        ($node.spec.taints | Where-Object { $_.key -like 'workload.example.com/*' })) { throw 'Existing lab key' }
    if ($node.metadata.name -in $workers -and $node.spec.taints) { throw 'Inspect unexpected worker taints' }
}
Invoke-Ch025Kubectl create namespace ch025
$nsUid = Invoke-Ch025Kubectl get namespace ch025 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing namespace UID' }
Invoke-Ch025Kubectl create namespace ch025-policy
$policyUid = Invoke-Ch025Kubectl get namespace ch025-policy -o jsonpath='{.metadata.uid}'
if (!$policyUid) { throw 'Missing policy namespace identity' }
New-Item -ItemType Directory -Path .\evidence -ErrorAction Stop | Out-Null
foreach ($node in $workers) {
    Invoke-Ch025Kubectl label node $node workload.example.com/pool=training
}
Invoke-Ch025Kubectl get nodes -L 'workload.example.com/pool,kubernetes.io/hostname'
$workers
```

### How to collect evidence

Keep the UTC time, Pod UID, scheduler, node name, PodScheduled condition and matching event for each exercise. These helpers wait for the expected reason so an unrelated Pending state cannot pass. Event wording and retention vary. If a check times out, inspect the full event and mark the result unverified until the cause is established.

A taint removal using a trailing minus matches key and effect even when a value is supplied. For these disposable workers the helper checks the original node UID and the exact key, value and effect in a single JSON Patch. If the list changes position, inspect the current state before retrying. Keep the lab folder private.

```powershell
# Read the original worker identity and test the live taint before removing it.
function Remove-Ch025Taint {
    param([int]$Index, [string]$Key, [string]$Value, [string]$Effect)
    $original = $workerNodes[$Index]
    $node = Invoke-Ch025Kubectl get node $workers[$Index] -o json | ConvertFrom-Json -ErrorAction Stop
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
    Invoke-Ch025Kubectl patch node $workers[$Index] --type=json --patch-file .\remove-taint.json
}
function Get-Ch025Pod {
    param([string]$Name)
    Invoke-Ch025Kubectl -n ch025 get pod $Name -o json | ConvertFrom-Json
}
function Assert-Ch025BlockedPod {
    param([string]$Name, [string]$ExpectedUid)
    $live = Get-Ch025Pod $Name
    if (!$ExpectedUid -or $live.metadata.uid -cne $ExpectedUid -or $live.metadata.deletionTimestamp -or
        $live.spec.nodeName -or $live.status.phase -ne 'Pending') { throw 'Target changed. Repeat diagnosis.' }
}
function Wait-Ch025Blocked {
    param([string]$Name,[string]$Pattern)
    $observedUid = $null
    $deadline = (Get-Date).AddSeconds(120)
    do {
        $p = Get-Ch025Pod $Name
        if ($p.spec.nodeName) { throw "Unexpected placement of $Name" }
        $uid = $p.metadata.uid
        if (!$uid -or $p.metadata.deletionTimestamp -or ($observedUid -and $uid -cne $observedUid)) {
            throw "Missing, deleting or replaced Pod $Name"
        }
        $observedUid = $uid
        $condition = $p.status.conditions | Where-Object type -eq PodScheduled
        $events = Invoke-Ch025Kubectl -n ch025 get events --field-selector "involvedObject.uid=$uid" -o json | ConvertFrom-Json
        $reason = $events.items | Where-Object { $_.involvedObject.uid -ceq $uid -and $_.reason -eq 'FailedScheduling' -and $_.message -match $Pattern }
        if ($p.status.phase -eq 'Pending' -and $condition.status -eq 'False' -and
            $condition.reason -eq 'Unschedulable' -and $condition.message -match $Pattern -and $reason) {
            $reason | ConvertTo-Json -Depth 12 | Set-Content ".\evidence\$Name-$uid.json"
            $reason | Format-Table reason,message -Wrap | Out-Host
            return $uid
        }
        Start-Sleep 2
    } while ((Get-Date) -lt $deadline)
    throw "Inspect conditions and events for $Name"
}
```

Require the current PodScheduled message and a FailedScheduling event for the same UID to agree on the cause. If they disagree, inspect both records and leave the result open. A preflight read cannot make a later name-based delete atomic. Stop on concurrent changes.

## 6. Phase 1 — Healthy application baseline

Create an application Deployment and ClusterIP Service with two replicas:

```powershell
@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: api
  namespace: ch025
spec:
  replicas: 2
  minReadySeconds: 3
  progressDeadlineSeconds: 120
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
  selector:
    matchLabels:
      app: api
  template:
    metadata:
      labels:
        app: api
    spec:
      nodeSelector:
        workload.example.com/pool: training
      topologySpreadConstraints:
        - maxSkew: 1
          topologyKey: kubernetes.io/hostname
          nodeAffinityPolicy: Honor
          nodeTaintsPolicy: Honor
          whenUnsatisfiable: DoNotSchedule
          labelSelector:
            matchLabels:
              app: api
      containers:
        - name: nginx
          image: nginx:stable
          ports:
            - containerPort: 80
              name: http
          readinessProbe:
            httpGet:
              path: /
              port: http
            periodSeconds: 3
          resources:
            requests:
              cpu: 50m
              memory: 64Mi
            limits:
              memory: 128Mi
---
apiVersion: v1
kind: Service
metadata:
  name: api
  namespace: ch025
spec:
  selector:
    app: api
  ports:
    - port: 80
      targetPort: http
'@ | Set-Content -Encoding ascii .\baseline.yaml

Invoke-Ch025Kubectl apply --dry-run=server -f .\baseline.yaml
Invoke-Ch025Kubectl apply -f .\baseline.yaml
Invoke-Ch025Kubectl -n ch025 rollout status deployment/api --timeout=180s
Invoke-Ch025Kubectl -n ch025 get 'deployment,replicaset,pod,service' -o wide
Invoke-Ch025Kubectl -n ch025 get endpointslices -l kubernetes.io/service-name=api
```

Create a client for in-cluster DNS/HTTP verification:

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: client
  namespace: ch025
spec:
  containers:
    - name: toolbox
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
'@ | Set-Content -Encoding ascii .\client.yaml

Invoke-Ch025Kubectl apply -f .\client.yaml
Invoke-Ch025Kubectl -n ch025 wait --for=condition=Ready pod/client --timeout=180s
Invoke-Ch025Kubectl -n ch025 exec client '--' nslookup api.ch025.svc.cluster.local
$apiUid = Invoke-Ch025Kubectl -n ch025 get deployment api -o jsonpath='{.metadata.uid}'
if (!$apiUid) { throw 'Missing baseline Deployment UID' }
function Test-Ch025Api {
    $deadline = (Get-Date).AddSeconds(120)
    do {
        $deployment = Invoke-Ch025Kubectl -n ch025 get deployment api -o json | ConvertFrom-Json
        $pods = Invoke-Ch025Kubectl -n ch025 get pods -l app=api -o json | ConvertFrom-Json
        $slices = Invoke-Ch025Kubectl -n ch025 get endpointslices -l kubernetes.io/service-name=api -o json | ConvertFrom-Json
        $ready = @($pods.items | Where-Object {
            !$_.metadata.deletionTimestamp -and ($_.status.conditions | Where-Object {
                $_.type -eq 'Ready' -and $_.status -eq 'True'
            })
        })
        $pairs = @($ready | ForEach-Object { "$($_.metadata.uid)/$($_.status.podIP)" })
        if ($deployment.metadata.uid -cne $apiUid -or $deployment.metadata.deletionTimestamp) {
            throw 'API Deployment changed'
        }
        $targets = @($slices.items | ForEach-Object { $_.endpoints } | Where-Object {
            $_.conditions.ready -eq $true -and !$_.conditions.terminating
        } | ForEach-Object {
            if ($_.targetRef.kind -ne 'Pod' -or !$_.targetRef.uid) { throw 'Unexpected ready API target' }
            "$($_.targetRef.uid)/$($_.addresses[0])"
        } | Sort-Object -Unique)
        if ($deployment.status.observedGeneration -eq $deployment.metadata.generation -and
            $deployment.spec.replicas -eq 2 -and $deployment.status.availableReplicas -eq 2 -and
            $deployment.status.updatedReplicas -eq 2 -and $deployment.status.readyReplicas -eq 2 -and
            $ready.Count -eq 2 -and $targets.Count -eq 2 -and
            !(Compare-Object $workers $ready.spec.nodeName) -and !(Compare-Object $pairs $targets)) {
            $ready.metadata | Format-Table name,uid
            Invoke-Ch025Kubectl -n ch025 exec client '--' wget -T 5 -t 1 -qO- http://api.ch025.svc.cluster.local
            return
        }
        Start-Sleep 2
    } while ((Get-Date) -lt $deadline)
    throw 'Inspect placement, available replicas and EndpointSlice targets'
}
Test-Ch025Api
```

**Expected:** 2/2 Ready replicas and a successful NGINX HTTP response. Record the two distinct target UIDs and the HTTP response before fault injection. A single request samples one route. These checks cannot establish continuous availability.

## 7. Phase 2 — Incident A: incorrect required placement

### Inject the fault

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: placement-blocked
  namespace: ch025
spec:
  nodeSelector:
    workload.example.com/pool: nonexistent
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 25m
          memory: 16Mi
'@ | Set-Content -Encoding ascii .\placement-blocked.yaml

Invoke-Ch025Kubectl apply -f .\placement-blocked.yaml
Invoke-Ch025Kubectl -n ch025 get pod placement-blocked -o wide
$oldUid = Wait-Ch025Blocked placement-blocked 'affinity|selector'
Invoke-Ch025Kubectl -n ch025 describe pod placement-blocked
```

**Expected:** Pending Pod with no node assignment and a `FailedScheduling` event mentioning node affinity/selector mismatch.

### Diagnose and recover

```powershell
Invoke-Ch025Kubectl get nodes --show-labels
(Get-Content .\placement-blocked.yaml -Raw).Replace('pool: nonexistent','pool: training') | Set-Content -Encoding ascii .\placement-fixed.yaml
$fix = Invoke-Ch025Kubectl create --dry-run=client -f .\placement-fixed.yaml -o json | ConvertFrom-Json
if ($fix.metadata.name -ne 'placement-blocked' -or $fix.spec.nodeSelector.'workload.example.com/pool' -ne 'training') { throw 'Review replacement manifest' }
Assert-Ch025BlockedPod placement-blocked $oldUid
Invoke-Ch025Kubectl -n ch025 delete pod placement-blocked --timeout=120s
Invoke-Ch025Kubectl apply --dry-run=server -f .\placement-fixed.yaml
Invoke-Ch025Kubectl apply -f .\placement-fixed.yaml
Invoke-Ch025Kubectl -n ch025 wait --for=condition=Ready pod/placement-blocked --timeout=180s
$new = Get-Ch025Pod placement-blocked
if (!$new.spec.nodeName -or $new.metadata.uid -eq $oldUid -or $new.spec.nodeName -notin $workers) { throw 'Check recovered Pod' }
$oldUid, $new.metadata.uid, $new.spec.nodeName
Invoke-Ch025Kubectl -n ch025 get pod placement-blocked -o wide
```

**Expected:** Pod becomes Ready. The root cause was an impossible hard selector, not a node outage.

## 8. Phase 3 — Incident B: taint without toleration

### Inject

```powershell
Invoke-Ch025Kubectl taint node $workers[0] workload.example.com/dedicated=training:NoSchedule
@'
apiVersion: v1
kind: Pod
metadata:
  name: taint-blocked
  namespace: ch025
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
'@.Replace('PLACEHOLDER', $hostnames[0]) | Set-Content -Encoding ascii .\taint-blocked.yaml

Invoke-Ch025Kubectl apply -f .\taint-blocked.yaml
# Some scheduler events report an untolerated taint without including its key.
$targetNode = Invoke-Ch025Kubectl get node $workers[0] -o json | ConvertFrom-Json
if (!($targetNode.spec.taints | Where-Object {
    $_.key -eq 'workload.example.com/dedicated' -and $_.value -eq 'training' -and $_.effect -eq 'NoSchedule'
})) { throw 'Expected NoSchedule taint missing on the selected worker' }
$oldUid = Wait-Ch025Blocked taint-blocked 'workload\.example\.com/dedicated|untolerated taint'
Invoke-Ch025Kubectl -n ch025 describe pod taint-blocked
```

**Expected:** Pod Pending due to untolerated taint. The hostname selector excludes other nodes.

### Recover with narrow toleration

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: taint-blocked
  namespace: ch025
spec:
  nodeSelector:
    kubernetes.io/hostname: "PLACEHOLDER"
  tolerations:
    - key: workload.example.com/dedicated
      operator: Equal
      value: training
      effect: NoSchedule
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 25m
          memory: 16Mi
'@.Replace('PLACEHOLDER', $hostnames[0]) | Set-Content -Encoding ascii .\taint-fixed.yaml

$fix = Invoke-Ch025Kubectl create --dry-run=client -f .\taint-fixed.yaml -o json | ConvertFrom-Json
if ($fix.metadata.name -ne 'taint-blocked' -or $fix.spec.nodeSelector.'kubernetes.io/hostname' -ne $hostnames[0]) { throw 'Review replacement manifest' }
Assert-Ch025BlockedPod taint-blocked $oldUid
Invoke-Ch025Kubectl -n ch025 delete pod taint-blocked --timeout=120s
Invoke-Ch025Kubectl apply --dry-run=server -f .\taint-fixed.yaml
Invoke-Ch025Kubectl apply -f .\taint-fixed.yaml
Invoke-Ch025Kubectl -n ch025 wait --for=condition=Ready pod/taint-blocked --timeout=180s
$new = Get-Ch025Pod taint-blocked
if (!$new.spec.nodeName -or $new.metadata.uid -eq $oldUid -or $new.spec.nodeName -ne $workers[0]) { throw 'Check recovered Pod' }
$oldUid, $new.metadata.uid, $new.spec.nodeName
Invoke-Ch025Kubectl -n ch025 get pod taint-blocked -o wide
```

**Expected:** Pod Ready on `$workers[0]`. The toleration permits the tainted node; the hostname selector enforces the target.

**Restore node policy after the test:**

```powershell
Remove-Ch025Taint 0 'workload.example.com/dedicated' 'training' 'NoSchedule'
```

## 9. Phase 4 — Incident C: unrealistic CPU request

Check `status.allocatable.cpu` in the node inventory. Proceed only if each node exposes fewer than 1,000 CPUs. The value `"1000"` means 1,000 cores. `1000m` would mean one core.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: request-blocked
  namespace: ch025
spec:
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: "1000"
          memory: 16Mi
'@ | Set-Content -Encoding ascii .\request-blocked.yaml

Invoke-Ch025Kubectl apply -f .\request-blocked.yaml
$oldUid = Wait-Ch025Blocked request-blocked 'Insufficient cpu'
Invoke-Ch025Kubectl -n ch025 describe pod request-blocked
Invoke-Ch025Kubectl describe node $workers[0]
```

**Expected:** `Insufficient cpu` scheduling event. The Pod has not consumed 1000 cores; it is rejected because its request cannot fit allocatable resources.

```powershell
(Get-Content .\request-blocked.yaml -Raw).Replace('cpu: "1000"','cpu: 25m') | Set-Content -Encoding ascii .\request-fixed.yaml
$fix = Invoke-Ch025Kubectl create --dry-run=client -f .\request-fixed.yaml -o json | ConvertFrom-Json
if ($fix.metadata.name -ne 'request-blocked' -or $fix.spec.containers[0].resources.requests.cpu -ne '25m') { throw 'Review replacement manifest' }
Assert-Ch025BlockedPod request-blocked $oldUid
Invoke-Ch025Kubectl -n ch025 delete pod request-blocked --timeout=120s
Invoke-Ch025Kubectl apply --dry-run=server -f .\request-fixed.yaml
Invoke-Ch025Kubectl apply -f .\request-fixed.yaml
Invoke-Ch025Kubectl -n ch025 wait --for=condition=Ready pod/request-blocked --timeout=180s
$new = Get-Ch025Pod request-blocked
if (!$new.spec.nodeName -or $new.metadata.uid -eq $oldUid -or $new.spec.containers[0].resources.requests.cpu -ne '25m') { throw 'Check recovered Pod' }
$oldUid, $new.metadata.uid, $new.spec.nodeName
```

**Expected:** Pod Ready with corrected request. The change is intentionally made in the Pod spec rather than hiding capacity pressure.

## 10. Phase 5 — Incident D: topology spread versus eligible domains

### Baseline placement

The `api` Deployment already uses hard hostname spread with `maxSkew: 1` and only worker-pool nodes are eligible. Verify:

```powershell
Invoke-Ch025Kubectl -n ch025 get pods -l app=api -o wide
Invoke-Ch025Kubectl get nodes --show-labels
```

**Expected:** two API replicas on separate workers under normal capacity.

### Predict the fault

Keep the API at two replicas. A separate Deployment uses a different label, so the API Pods do not count toward its spread. The control plane lacks the training label. Temporarily removing that label from worker two leaves only one eligible hostname for new placements. Already bound Pods normally remain on the relabeled node.

| Eligible hostnames | Minimum domains | Existing counts | Global minimum | Candidate calculation |
|---|---:|---|---:|---|
| One | 1 (default) | 1 | 1 | 2 − 1 = 1, allowed |
| One | 2 | 1 | 0 | 2 − 0 = 2, blocked |
| Two | 2 | 1 and 0 | 0 | 1 − 0 = 1 on the restored worker, allowed |

The first Pod fits even with only one domain. The second exceeds `maxSkew: 1` because `minDomains: 2` forces a zero minimum. Validate the manifest before changing node labels.

```powershell
@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: strict-spread
  namespace: ch025
spec:
  replicas: 2
  selector:
    matchLabels:
      app: strict-spread
  template:
    metadata:
      labels:
        app: strict-spread
    spec:
      nodeSelector:
        workload.example.com/pool: training
      topologySpreadConstraints:
        - maxSkew: 1
          minDomains: 2
          topologyKey: kubernetes.io/hostname
          nodeAffinityPolicy: Honor
          nodeTaintsPolicy: Honor
          whenUnsatisfiable: DoNotSchedule
          labelSelector:
            matchLabels:
              app: strict-spread
      containers:
        - name: nginx
          image: nginx:stable
          readinessProbe:
            httpGet: {path: /, port: 80}
            periodSeconds: 3
          resources:
            requests:
              cpu: 25m
              memory: 32Mi
'@ | Set-Content -Encoding ascii .\strict-spread.yaml

Invoke-Ch025Kubectl apply --dry-run=server -f .\strict-spread.yaml
```

If validation fails, inspect the actual admission response and API compatibility. Leave A09 and A10 open. Otherwise run the block together so the label is restored even if the test fails.

```powershell
$heldUid = $null
Invoke-Ch025Kubectl label node $workers[1] workload.example.com/pool-
try {
    Invoke-Ch025Kubectl apply -f .\strict-spread.yaml
    $deadline = (Get-Date).AddSeconds(180)
    do {
        $list = Invoke-Ch025Kubectl -n ch025 get pods -l app=strict-spread -o json | ConvertFrom-Json
        $waiting = @($list.items | Where-Object { !$_.spec.nodeName -and !$_.metadata.deletionTimestamp })
        $running = @($list.items | Where-Object {
            !$_.metadata.deletionTimestamp -and $_.spec.nodeName -eq $workers[0] -and ($_.status.conditions | Where-Object {
                $_.type -eq 'Ready' -and $_.status -eq 'True'
            })
        })
        if ($waiting.Count -eq 1 -and $running.Count -eq 1) { break }
        if ((Get-Date) -ge $deadline) { throw 'Inspect replica creation, scheduling and readiness' }
        Start-Sleep 2
    } while ($true)
    $heldName = $waiting[0].metadata.name
    $heldUid = Wait-Ch025Blocked $heldName 'topology spread'
    Invoke-Ch025Kubectl -n ch025 get pods -l app=strict-spread -o wide
    Test-Ch025Api
} finally {
    Invoke-Ch025Kubectl label node $workers[1] workload.example.com/pool=training
}
```

### Verify recovery

```powershell
if (!$heldUid) { throw 'No verified topology rejection' }
Invoke-Ch025Kubectl -n ch025 rollout status deployment/strict-spread --timeout=180s
$released = Get-Ch025Pod $heldName
if ($released.metadata.uid -ne $heldUid -or $released.spec.nodeName -ne $workers[1]) { throw 'Check recovered Pod identity' }
$heldUid, $released.spec.nodeName
Invoke-Ch025Kubectl -n ch025 get pods -l app=strict-spread -o wide
Test-Ch025Api
```

**Expected.** The same Pod binds to the restored worker. Both Deployments reach 2/2 availability. If interrupted, verify the worker label before continuing. Never use a production label change to bypass a placement constraint without reviewing its purpose.

## 11. Phase 6 — Incident E: bounded OOM fault injection

This exercise deliberately exceeds a **small 32Mi container memory limit**. It does not attempt to exhaust the host or kind node.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: oom-demo
  namespace: ch025
spec:
  restartPolicy: Never
  containers:
    - name: app
      image: python:3.12-alpine
      command:
        - python
        - -c
        - "x = bytearray(96 * 1024 * 1024); print(len(x)); import time; time.sleep(10)"
      resources:
        requests:
          cpu: 20m
          memory: 16Mi
        limits:
          memory: 32Mi
'@ | Set-Content -Encoding ascii .\oom-demo.yaml

$oomUid = Invoke-Ch025Kubectl create -f .\oom-demo.yaml -o jsonpath='{.metadata.uid}'
if (!$oomUid) { throw 'Missing new experiment UID' }
Invoke-Ch025Kubectl -n ch025 wait --for=jsonpath='{.status.containerStatuses[0].state.terminated.reason}' pod/oom-demo --timeout=180s
$oom = Get-Ch025Pod oom-demo
if ($oom.metadata.uid -cne $oomUid -or $oom.metadata.deletionTimestamp -or
    $oom.spec.restartPolicy -ne 'Never' -or $oom.spec.containers.Count -ne 1 -or
    $oom.spec.containers[0].resources.limits.memory -cne '32Mi') {
    throw 'Verify the new Pod identity and admitted memory limit'
}
$end = $oom.status.containerStatuses[0].state.terminated
$oom.status | ConvertTo-Json -Depth 12 | Set-Content .\evidence\oom-status.json
$end | Format-List reason,exitCode,startedAt,finishedAt
if ($end.reason -ne 'OOMKilled' -or $oom.status.containerStatuses[0].restartCount -ne 0) {
    Write-Warning 'Record the actual result. A11 is not verified.'
}
Invoke-Ch025Kubectl -n ch025 describe pod oom-demo
Invoke-Ch025Kubectl -n ch025 get pod oom-demo -o jsonpath='{.status.containerStatuses[0].state.terminated.reason}'
```

**Expected on a typical Linux cgroup kind cluster:** terminated reason `OOMKilled`. The Pod may transition to Failed because restartPolicy is Never. If the image cannot be pulled or the runtime reports another reason, document the actual result.

**Root-cause distinction.** The 96Mi allocation exceeds the 32Mi limit. Check node health and Pod reason as well. Exit code 137 alone cannot prove a container-limit OOM. An evicted Pod typically reports `status.reason: Evicted` with an explanation. This lab never deliberately exhausts node memory. In production, investigate heap, off-heap allocations, page cache and application memory spikes before changing limits.

```powershell
Invoke-Ch025Kubectl -n ch025 delete pod oom-demo --ignore-not-found
```

## 12. Phase 7 — Incident F: quota rejection and recovery

Use a separate policy namespace so the application baseline remains unaffected.

```powershell
@'
apiVersion: v1
kind: LimitRange
metadata:
  name: defaults
  namespace: ch025-policy
spec:
  limits:
    - type: Container
      defaultRequest:
        cpu: 50m
        memory: 32Mi
      default:
        cpu: 250m
        memory: 128Mi
---
apiVersion: v1
kind: ResourceQuota
metadata:
  name: budget
  namespace: ch025-policy
spec:
  hard:
    pods: "1"
    requests.cpu: 100m
    requests.memory: 64Mi
    limits.cpu: 500m
    limits.memory: 256Mi
'@ | Set-Content -Encoding ascii .\policy.yaml

Invoke-Ch025Kubectl apply -f .\policy.yaml
Invoke-Ch025Kubectl -n ch025-policy describe limitrange defaults
Invoke-Ch025Kubectl -n ch025-policy describe resourcequota budget
@'
apiVersion: v1
kind: Pod
metadata:
  name: policy-first
  namespace: ch025-policy
spec:
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
'@ | Set-Content -Encoding ascii .\policy-first.yaml

function Test-Ch025Defaults {
    param($Pod)
    $r = $Pod.spec.containers[0].resources
    return ($r.requests.cpu -eq '50m' -and $r.requests.memory -eq '32Mi' -and
            $r.limits.cpu -eq '250m' -and $r.limits.memory -eq '128Mi')
}
function Wait-Ch025Budget {
    param([int]$Count)
    $deadline = (Get-Date).AddSeconds(120)
    do {
        $q = Invoke-Ch025Kubectl -n ch025-policy get resourcequota budget -o json | ConvertFrom-Json
        $used = $q.status.used
        if ($Count -eq 0 -and $q.status.hard.pods -eq '1' -and $used.pods -eq '0' -and
            $used.'requests.cpu' -eq '0' -and $used.'requests.memory' -eq '0' -and
            $used.'limits.cpu' -eq '0' -and $used.'limits.memory' -eq '0') { return }
        if ($q.status.hard.pods -eq '1' -and $used.pods -eq "$Count" -and
            $used.'requests.cpu' -eq "$($Count * 50)m" -and $used.'requests.memory' -eq "$($Count * 32)Mi" -and
            $used.'limits.cpu' -eq "$($Count * 250)m" -and $used.'limits.memory' -eq "$($Count * 128)Mi") {
            $used | ConvertTo-Json
            return
        }
        Start-Sleep 2
    } while ((Get-Date) -lt $deadline)
    throw 'Review quota status, non-terminal Pods and admitted resources'
}
Wait-Ch025Budget 0
$preview = Invoke-Ch025Kubectl create --dry-run=server -f .\policy-first.yaml -o json | ConvertFrom-Json
if (!(Test-Ch025Defaults $preview)) { throw 'Check LimitRange propagation and admitted defaults' }
$budgetUid = Invoke-Ch025Kubectl create -f .\policy-first.yaml -o jsonpath='{.metadata.uid}'
if (!$budgetUid) { throw 'Missing new experiment UID' }
Wait-Ch025Budget 1
Invoke-Ch025Kubectl -n ch025-policy wait --for=condition=Ready pod/policy-first --timeout=180s
Invoke-Ch025Kubectl -n ch025-policy get pod policy-first -o jsonpath='{.spec.containers[0].resources}'
```

**Expected:** LimitRange defaults the resources, and the first Pod is admitted.

Each Pod requests 50m CPU and 32Mi memory, with limits of 250m and 128Mi. Two would total 100m, 64Mi, 500m and 256Mi respectively. Each compute total exactly fits its quota. Only the projected count of two exceeds the single non-terminal Pod slot.

Use a server dry run to exercise admission before persisting a second Pod. Record the response. A generic permission failure cannot pass A12.

```powershell
(Get-Content .\policy-first.yaml -Raw).Replace('name: policy-first','name: policy-second') | Set-Content -Encoding ascii .\policy-second.yaml
function Assert-Ch025Denied {
    param([string]$Path,[string]$Name,[string]$Pattern)
    $PSNativeCommandUseErrorActionPreference = $false
    $message = & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch025 -n ch025-policy create --dry-run=server -f $Path 2>&1
    $code = $LASTEXITCODE
    $detail = $message -join ' '
    $detail
    if ($code -eq 0 -or $detail -notmatch $Pattern) { throw "Unexpected admission result for $Name" }
    if (Invoke-Ch025Kubectl -n ch025-policy get pod $Name --ignore-not-found -o name) { throw 'Unexpected existing Pod' }
}
Assert-Ch025Denied .\policy-second.yaml policy-second 'exceeded quota: budget.*requested: pods=1.*used: pods=1.*limited: pods=1' |
    Tee-Object -FilePath .\evidence\quota-denial.txt
Wait-Ch025Budget 1
Invoke-Ch025Kubectl -n ch025-policy describe resourcequota budget
```

**Expected:** the API rejects the second Pod because the namespace quota allows only one Pod. This object is not Pending; it was denied before scheduling.

Recover by removing the disposable first Pod, then retry:

```powershell
$control = Invoke-Ch025Kubectl -n ch025-policy get pod policy-first -o json | ConvertFrom-Json
if (!$budgetUid -or $control.metadata.uid -cne $budgetUid -or $control.metadata.deletionTimestamp) {
    throw 'Quota control Pod changed. Inspect the namespace before deletion.'
}
Invoke-Ch025Kubectl -n ch025-policy delete pod policy-first --timeout=120s
Wait-Ch025Budget 0
Invoke-Ch025Kubectl create -f .\policy-second.yaml
Invoke-Ch025Kubectl -n ch025-policy wait --for=condition=Ready pod/policy-second --timeout=180s
Wait-Ch025Budget 1
Invoke-Ch025Kubectl -n ch025-policy describe resourcequota budget
```

**Expected:** the second Pod is admitted after the first Pod's quota usage is released. If quota accounting is delayed, inspect `used` and retry after reconciliation.

## 13. Phase 8 — Final application recovery verification

```powershell
Invoke-Ch025Kubectl -n ch025 rollout status deployment/api --timeout=180s
Invoke-Ch025Kubectl -n ch025 get deployment api
Invoke-Ch025Kubectl -n ch025 get pods -l app=api -o wide
Invoke-Ch025Kubectl -n ch025 get endpointslices -l kubernetes.io/service-name=api
Test-Ch025Api
foreach ($worker in $workers) {
    $currentNode = Invoke-Ch025Kubectl get node $worker -o json | ConvertFrom-Json
    if ($currentNode.metadata.labels.'workload.example.com/pool' -ne 'training' -or
        ($currentNode.spec.taints | Where-Object key -eq 'workload.example.com/dedicated')) { throw 'Worker policy drift' }
}
Invoke-Ch025Kubectl get nodes --show-labels
Invoke-Ch025Kubectl -n ch025 get events --sort-by=.metadata.creationTimestamp
```

**Expected:** API 2/2 Ready, two healthy Service endpoints, HTTP success, and training pool labels restored on both workers. Confirm there are no lingering taints from the test.

**Application health is more than Pod readiness.** In a real incident, also verify p95/p99 latency, error rate, throughput, data integrity and downstream dependencies.

## 14. Incident decision tree

1. **No Pod exists.** Check the create response and controller events. For example, an accepted Deployment can have a ReplicaSet that cannot create Pods under quota.
2. **The Pod has no assigned node.** Check scheduling gates and scheduler name. For FailedScheduling, compare the request, selector, tolerations, spread rule and storage constraints with each node.
3. **The Pod has an assigned node.** Inspect kubelet events, image pulls, volume mounts and container states. Check both current and previous termination details.
4. **The Pod is Ready.** Inspect Service selectors and EndpointSlices, exercise the request path and verify the production service objectives.

## 15. Production troubleshooting matrix

| Symptom | Evidence | Likely cause | First safe action |
|---|---|---|---|
| Pending, nodeName empty | FailedScheduling, node labels | Required selector mismatch | Compare labels to Pod template |
| Pending, untolerated taint | Pod events, node taints | Dedicated node without toleration | Review pool policy |
| Pending, Insufficient cpu | Requests and allocatable | Overcommitted request budget | Right-size or provision capacity |
| Pending, topology skew | Pod events, topology labels | Too few eligible domains | Restore capacity/domain |
| Pod OOMKilled | Container termination reason | Memory limit exceeded | Profile memory, inspect limit |
| Pod Evicted | Pod status and node events | Node resource pressure | Remediate node pressure |
| API quota denial | kubectl apply error, quota used/hard | Namespace admission budget | Free approved budget or review quota |
| High latency, low CPU | Throttling counters and traces | CPU limit contention | Review limit and application profile |
| New replicas blocked during rollout | ReplicaSet FailedCreate events, quota | Surge Pods exceed quota | Reserve rollout headroom |

## 16. Evidence capture and incident handover

Add the final snapshots to the evidence directory created in Phase 0. Keep the earlier UID-specific events because transient failures can disappear after recovery.

```powershell
New-Item -ItemType Directory -Force .\evidence | Out-Null
(Get-Date).ToUniversalTime().ToString("o") | Set-Content .\evidence\capture-time-utc.txt
Invoke-Ch025Kubectl get nodes -o wide > .\evidence\nodes.txt
Invoke-Ch025Kubectl -n ch025 get pods -o wide > .\evidence\pods.txt
Invoke-Ch025Kubectl -n ch025 get events --sort-by=.metadata.creationTimestamp > .\evidence\events.txt
Invoke-Ch025Kubectl -n ch025 get deployments -o wide > .\evidence\deployments.txt
Invoke-Ch025Kubectl -n ch025 get endpointslices > .\evidence\endpointslices.txt
Invoke-Ch025Kubectl -n ch025-policy describe resourcequota budget > .\evidence\quota.txt
```

These are **read-only** snapshots. Review and sanitize names, internal IPs and metadata before sharing. Do not export Secret contents or customer data.

### Incident report template

```markdown
# Chapter 025 — Scheduling and Resource Pressure Acceptance

Operator:
Reviewer:
Date/time:
Context: kind-k8s-admin-ch025
Namespace(s): ch025, ch025-policy
Kubernetes version:

## Timeline
| UTC time | Symptom | Evidence | Action | Outcome |
|---|---|---|---|---|
| | Healthy baseline | | | |
| | Placement failure | | | |
| | Taint failure | | | |
| | CPU request failure | | | |
| | Topology failure | | | |
| | OOM | | | |
| | Quota denial | | | |
| | Recovery verification | | | |

## Acceptance
| ID | Pass / Fail / Blocked / Not Run | Evidence |
|---|---|---|
| A01 | | |
| A02 | | |
| A03 | | |
| A04 | | |
| A05 | | |
| A06 | | |
| A07 | | |
| A08 | | |
| A09 | | |
| A10 | | |
| A11 | | |
| A12 | | |
| A13 | | |
| A14 | | |
| A15 | | |

Root causes:
Contributing factors:
Customer impact (simulated):
Actions and rollback:
Detection gaps:
Preventive controls:
Cleanup confirmation:
Reviewer decision:
```

## 17. Capstone scoring rubric

| Area | Points |
|---|---:|
| Safety, context verification and baseline | 15 |
| Selector/taint diagnosis and recovery | 20 |
| Resource requests and scheduler reasoning | 15 |
| Topology spread diagnosis and recovery | 15 |
| OOM versus eviction and quota admission | 15 |
| Application validation and SLO reasoning | 10 |
| Evidence, RCA, cleanup and handover | 10 |
| **Total** | **100** |

Award five of the 15 memory and quota points for A11, five for A12 and five for A13. A blocked A11 earns zero points and leaves runtime acceptance open.

**Training pass target:** at least 85 points, all mandatory acceptance items Passed, and no unsafe production-like actions. A compatibility block on `minDomains` means A09/A10 remain Blocked and full capstone validation must be completed later on a supported disposable cluster. The scoring rubric is a course assessment, not a professional certification.

## 18. Production prevention checklist

- Define documented node-pool label and taint contracts.
- Verify workload selectors and tolerations in CI before rollout.
- Test hard topology spread against node/zone loss and rollout surge.
- Track node allocatable versus requested capacity and resource fragmentation.
- Use measured CPU/memory requests, realistic limits and workload-specific sizing.
- Monitor Pod Pending age, FailedScheduling, OOMKilled, evictions and quota utilization.
- Reserve quota for rollout surge and scheduled Jobs.
- Avoid blanket tolerations or removal of node-condition taints.
- Align database Pod placement with PVC topology, replication and quorum.
- Use GitOps/source-of-truth changes and record rollback conditions.

## 19. Cleanup and rollback

Save the evidence before cleanup. Verify the local engine, three nodes and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch025)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 3 -or (Compare-Object $expected $nodes)) {
    throw 'Unexpected cluster membership'
}
Invoke-Ch025Kubectl get nodes
$currentUid = Invoke-Ch025Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
$currentNs = Invoke-Ch025Kubectl get namespace ch025 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace identity changed' }
$currentPolicy = Invoke-Ch025Kubectl get namespace ch025-policy -o jsonpath='{.metadata.uid}'
if (!$policyUid -or $currentPolicy -ne $policyUid) { throw 'Policy namespace changed' }
Invoke-Ch025Kubectl get pods -A
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch025-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
Invoke-Ch025Kubectl delete namespace ch025 ch025-policy --timeout=180s
foreach ($worker in $workers) {
    $currentNode = Invoke-Ch025Kubectl get node $worker -o json | ConvertFrom-Json
    $original = $workerNodes | Where-Object { $_.metadata.name -eq $worker }
    if ($currentNode.metadata.uid -ne $original.metadata.uid) { throw 'Node identity changed' }
    if ($worker -eq $workers[0] -and ($currentNode.spec.taints | Where-Object key -eq 'workload.example.com/dedicated')) {
        Remove-Ch025Taint 0 'workload.example.com/dedicated' 'training' 'NoSchedule'
    }
    if ($currentNode.metadata.labels.'workload.example.com/pool' -eq 'training') {
        Invoke-Ch025Kubectl label node $worker workload.example.com/pool-
    }
}
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch025-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch025 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch025') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 20. Final acceptance checklist

- [ ] Disposable three-node cluster created; exact context verified.
- [ ] Healthy API baseline established with two replicas and successful HTTP.
- [ ] Selector mismatch reproduced and corrected.
- [ ] Untolerated NoSchedule taint reproduced and corrected.
- [ ] Unrealistic CPU request rejected and corrected.
- [ ] Topology spread and minDomains incident demonstrated.
- [ ] Eligible domains restored; strict-spread and API healthy.
- [ ] Bounded OOM test observed or environment block documented.
- [ ] ResourceQuota denial reproduced and corrected.
- [ ] API 2/2 Ready, EndpointSlices and HTTP revalidated.
- [ ] Sanitized evidence, incident timeline and RCA completed.
- [ ] All disposable node changes, namespaces and cluster cleaned up.

## 21. Knowledge check

1. Why can a Pod be Pending despite low live CPU usage?
2. How does a ResourceQuota denial differ from a FailedScheduling event?
3. Why does a toleration not force a Pod onto a tainted node?
4. How do hard affinity and topology spread interact?
5. What does `minDomains` change when eligible domains disappear?
6. Why may a running Pod remain after a node label is removed?
7. What evidence distinguishes OOMKilled from node-pressure eviction?
8. How can rollout surge exceed a namespace quota?
9. Why is Pod Ready insufficient as the sole recovery signal?
10. What placement and resource rules should be reviewed for PostgreSQL, Kafka and Elasticsearch?

### Answer key

1. The scheduler compares requests with remaining allocatable capacity. Current CPU usage can be low while requests already consume the available budget.
2. Quota can reject a create request before the Pod exists. FailedScheduling concerns an admitted Pod that cannot be placed.
3. A matching toleration removes an exclusion. A selector or required affinity directs placement.
4. Required affinity filters nodes. With the Honor policy the scheduler also uses those requirements when counting domains. A candidate must pass the hard skew check and all other filters.
5. Below the minimum eligible domain count, the global minimum is zero. With maxSkew one, a second matching replica cannot enter the only occupied domain.
6. Changing a label affects future placement. The selector alone does not evict bound Pods.
7. Compare container termination reason and restart history with the Pod reason, eviction message, node conditions and kernel evidence.
8. Old and new Pods coexist during a rolling update. A surge replica may need another Pod slot plus CPU and memory budget. Check ReplicaSet events.
9. Readiness does not prove that DNS, Service routing, dependencies or customer requests work. Check endpoints, responses, latency and error rate.
10. Verify storage locality, application-level replication, quorum and failure domains, plus peak CPU, memory, cache and off-heap needs. Follow the workload operator’s recovery procedure.

## 22. Part 05 milestone and next chapter

| Chapter | Topic | Writing status |
|---|---|---|
| 021 | Kubernetes Scheduler Internals | Draft |
| 022 | Node Selectors and Affinity Rules | Draft |
| 023 | Taints, Tolerations and Topology Spread | Draft |
| 024 | Resource Requests, Limits, QoS and Quotas | Draft |
| 025 | Scheduling and Resource Pressure Troubleshooting Lab | Draft |

All five chapters have received a first content review. Runtime execution and acceptance evidence remain pending.

### Primary references

- [Node assignment](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/)
- [Taints and tolerations](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/)
- [Topology spread and minimum domains](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/)
- [Resource requests and limits](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [LimitRange defaults](https://kubernetes.io/docs/concepts/policy/limit-range/)
- [ResourceQuota admission](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [Memory limits and OOM diagnosis](https://kubernetes.io/docs/tasks/configure-pod-container/assign-memory-resource/)
- [Node-pressure eviction](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/)
- [EndpointSlice readiness](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Server dry runs](https://kubernetes.io/docs/reference/using-api/api-concepts/)

---

[← Previous · 024](024-resource-requests-limits-qos-and-quotas.md) · [Chapter index](../README.md) · [Next · Chapter 026 — Kubernetes Networking Architecture and CNI →](026-kubernetes-networking-architecture-and-cni.md)
