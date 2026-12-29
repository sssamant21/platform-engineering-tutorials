# Chapter 024 — Resource Requests, Limits, QoS and Quotas

**Track:** Kubernetes Administration · **Part 05 — Scheduling and Resource Management**  
**Status:** Draft — first content review complete, runtime acceptance pending  
**Audience:** SRE, DBRE, Kubernetes administrators and platform engineers  
**Prerequisite:** Chapters 021–023; kubectl, kind, Docker Desktop and PowerShell 7.3+ on Windows

## 1. Incident scenario and learning objectives

A new batch deployment is Pending even though worker-node CPU utilization is low. At the same time, an API Pod restarts with `OOMKilled`, another workload experiences CPU throttling, and a team cannot create more Pods because its namespace has reached a quota. These are related but **different control mechanisms**: scheduling reservations, runtime enforcement, node-pressure eviction and namespace admission.

You will learn to:

1. Explain node **capacity**, **allocatable**, Pod **requests**, and **limits**.
2. Trace how CPU, memory, ephemeral-storage and extended-resource requests influence scheduling.
3. Distinguish CPU throttling from memory OOM kills and kubelet eviction.
4. Determine **Guaranteed**, **Burstable** and **BestEffort** QoS classes.
5. Configure and troubleshoot **LimitRange** and **ResourceQuota**.
6. Interpret namespace quotas, admission failures, default resources and aggregate usage.
7. Diagnose Pending, OOMKilled, CPU throttling and Evicted Pods without relying on a single metric.
8. Perform seven controlled labs with expected evidence, cleanup and an incident acceptance checklist.

**Safety:** All fault injection is confined to a new disposable kind cluster. Do not reproduce memory exhaustion or node pressure in shared or production clusters.

## 2. Architecture: four different enforcement layers

Start with the API response. Admission precedes scheduling. If Pod creation succeeds, check the assigned node before investigating runtime limits. Node pressure can develop independently of any one container hitting its limit.

| First observation | Where to look next |
|---|---|
| No Pod was created | API denial or a controller’s FailedCreate event |
| Pod exists without a node | PodScheduled condition, events and placement constraints |
| Pod assigned but app slow or restarting | Runtime counters, current and previous exit state, application latency |
| Pod failed with reason Evicted | Eviction message, kubelet and node conditions |

- **Admission:** A namespace LimitRange may supply defaults or reject invalid resource settings. ResourceQuota may reject a new object even when nodes have free capacity.
- **Scheduling:** The scheduler considers requests relative to node allocatable and existing reservations. It does not schedule based solely on current `kubectl top` usage.
- **Runtime:** CPU limits are generally enforced through throttling; memory limits can result in container OOM kills. Exact mechanisms depend on the runtime and cgroup configuration.
- **Node pressure:** The kubelet can evict Pods under memory, disk or PID pressure. This is distinct from a container exceeding its own memory limit.

## 3. CPU and memory units

| Resource | Request example | Meaning |
|---|---|---|
| CPU | `250m` | One-quarter of a logical CPU |
| CPU | `1` | One logical CPU |
| Memory | `256Mi` | 256 mebibytes |
| Memory | `1Gi` | 1 gibibyte |
| Ephemeral storage | `500Mi` | Local ephemeral-storage request |
| GPU extended resource | `nvidia.com/gpu: 1` | Device allocation where supported |

CPU is compressible: when limits are configured, CPU use can be throttled. Memory is not similarly compressible; exceeding a cgroup memory limit can cause OOM termination. For extended resources such as GPUs, resource limits and scheduling semantics differ from ordinary CPU/memory, and overcommit is generally not supported.

A CPU unit is one physical or virtual core in the node’s accounting. `1000m` is one CPU, while `"1000"` is a thousand. Memory and storage quantities are bytes. `400m` means 0.4 bytes, a common typo for `400Mi`. The scheduler accounts for local ephemeral-storage requests. Writable layers, logs and disk-backed emptyDir volumes can consume that budget. Memory-backed emptyDir usage counts toward memory instead. For a device plugin GPU, use whole units and equal requests and limits if both are supplied.

**Requests are not utilization measurements.** A Pod requesting 2 CPUs may use 50m most of the time but still consume 2 CPUs of the scheduler's requested-capacity budget.

## 4. Node capacity versus allocatable

Capacity is what the node reports in total. Allocatable is the budget Kubernetes exposes for workloads after applicable system, kubelet and eviction reservations. Start with `status.allocatable` so you do not subtract those reservations twice. Lab A compares both fields and inspects the node hosting the test Pod.

The **Allocated resources** section in `kubectl describe node` reports requests and limits across Pods on that node. Percentages for limits can exceed 100% when overcommit is allowed. Be mindful of init-container effective requests, Pod overhead, and Pod-level resource settings in Kubernetes versions that support them: effective scheduling resources are not always the simple sum of ordinary app-container requests.

### Scheduler incident example

Node allocatable CPU = 4 cores. Existing scheduled Pod requests total 3.8 cores. A new Pod requests 500m. Even if live CPU usage is only 1 core, the new Pod may receive `Insufficient cpu` because only 200m remains. The new Pod is 300m short on this node. Another node may still fit it.

## 5. Requests, limits and common workload patterns

Sections 5, 8 and 9 are reading examples. Run the scoped lab manifests beginning in section 10.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: api
spec:
  replicas: 2
  selector:
    matchLabels:
      app: api
  template:
    metadata:
      labels:
        app: api
    spec:
      containers:
        - name: nginx
          image: nginx:stable
          resources:
            requests:
              cpu: 100m
              memory: 64Mi
            limits:
              cpu: 500m
              memory: 128Mi
```

**Interpretation:** Each Pod requests at least 100m CPU and 64Mi memory for placement, and its container is subject to a 500m CPU limit and 128Mi memory limit. These are illustrative training values, not production recommendations.

Two replicas together request 200m CPU and 128Mi memory. With one extra surge replica, plan for at least 300m and 192Mi plus any overhead, sidecars and terminating overlap. Check both node capacity and namespace quota.

### Request/limit design

- Set requests from observed workload utilization, peaks, latency and concurrency requirements, not arbitrary percentages.
- Avoid extremely low memory requests for bursty services: they increase overcommit and can expose workloads to node pressure.
- Avoid unnecessarily tight CPU limits for latency-sensitive services; throttling can hurt tail latency even when average CPU looks low.
- Use memory limits based on measured working set, application overhead and failure mode; memory limits can be useful isolation boundaries but should not be copied indiscriminately.
- For JVMs, databases and caches, account for off-heap/native allocations, page cache and operator-specific memory sizing.
- Revisit settings after load tests and during incident analysis.

## 6. QoS classes

For the container-level manifests here, inspect admitted CPU and memory values for all regular and init containers, including sidecars. An ephemeral-storage request alone does not change the CPU/memory QoS class. If Pod-level resources are enabled and specified, consult the cluster version’s rules and verify `status.qosClass`.

Kubernetes v1.38 documents stable Pod-level resources. When CPU or memory is specified at Pod level, use the Pod-level QoS criteria for your version. The container-only table below is insufficient for that case.

| QoS class | Typical configuration | Operational implication |
|---|---|---|
| **Guaranteed** | Every container has CPU and memory requests equal to limits, both specified (or defaulted equivalently) | Usually less exposed to memory-pressure eviction |
| **Burstable** | At least one CPU/memory request or limit exists, but not Guaranteed | Risk depends on usage relative to requests and Pod priority |
| **BestEffort** | No CPU/memory requests or limits on any container | More vulnerable during node resource pressure |

QoS is **not** an SLA, scheduler priority class, guaranteed availability, or immunity from OOM/eviction. Even Guaranteed Pods can be terminated under certain conditions. Under memory pressure, the kubelet considers whether usage exceeds requests, Pod priority and usage relative to requests. QoS alone cannot predict exact eviction order. Disk and PID pressure can produce different rankings.

## 7. CPU throttling, OOMKilled and Evicted

| Symptom | Primary cause | Evidence | Immediate investigation |
|---|---|---|---|
| Latency rises under load | CPU quota throttling or contention | Container CPU throttling metrics; CPU usage; traces | Inspect CPU limit and latency correlation |
| `OOMKilled`, exit code 137 | Possible container-limit or node-wide OOM. Exit 137 alone does not establish OOM | Last terminated state, reason, memory trend | Heap, off-heap, cache, spikes and limits |
| `Evicted` Pod | Kubelet resource-pressure eviction | Pod status message, node events/conditions | Node memory/disk/PID pressure and requests |
| Pending `Insufficient cpu` | Scheduler cannot fit request | FailedScheduling event, node allocatable | Requests, reserved capacity, autoscaler |
| Quota admission error | Namespace ResourceQuota exceeded | API error; `describe quota` | Namespace quota and aggregate requests |
| Invalid/denied resource request | LimitRange admission | API error; `describe limitrange` | Defaults, min/max, ratios |

**Do not treat every exit code 137 as proof of a container memory-limit OOM.** Inspect `state.terminated` for a stopped container and `lastState.terminated` after a restart. Compare the admitted limit with memory telemetry, node pressure and kernel evidence. An OOM kill can also originate from node-wide exhaustion.

### Observability signals to investigate

- Container CPU usage and throttling counters/rates, with matching scrape intervals.
- Working set, RSS, memory limit, OOM event counters and restart counts.
- Node allocatable versus total requests, memory pressure and disk pressure.
- Pending Pod age and `FailedScheduling` reason.
- Namespace ResourceQuota used versus hard values.
- Application latency, error rates and throughput.

Metrics and label names depend on Prometheus, cAdvisor and managed-cluster versions. Confirm your actual telemetry schema before adopting dashboards or alerts.

## 8. LimitRange: per-object policy and defaults

`LimitRange` can define default requests/limits and minimum/maximum values in a namespace.

```yaml
apiVersion: v1
kind: LimitRange
metadata:
  name: app-defaults
  namespace: example
spec:
  limits:
    - type: Container
      defaultRequest:
        cpu: 100m
        memory: 64Mi
      default:
        cpu: 500m
        memory: 256Mi
      min:
        cpu: 25m
        memory: 16Mi
      max:
        cpu: "2"
        memory: 1Gi
```

LimitRange is admission-time policy. Existing Pods are not automatically rewritten when a LimitRange changes. Defaults may also be affected by API defaulting rules when only limits are supplied. Review the **effective admitted Pod spec**, not just the source manifest.

## 9. ResourceQuota: aggregate namespace budget

```yaml
apiVersion: v1
kind: ResourceQuota
metadata:
  name: team-budget
  namespace: example
spec:
  hard:
    requests.cpu: "2"
    requests.memory: 2Gi
    limits.cpu: "4"
    limits.memory: 4Gi
    pods: "10"
    persistentvolumeclaims: "5"
```

ResourceQuota is an **admission and accounting mechanism**, not a physical reservation of dedicated node capacity. It can restrict object counts and total requested/limited resources. When quota is configured for compute resources, Pods may need explicit or defaulted resource settings to be admitted.

**Operational distinction:** A Pod can be denied by ResourceQuota before the scheduler sees it. The resulting API error is not a `FailedScheduling` event.

### Namespace governance considerations

- Combine LimitRange defaults with ResourceQuota for consistent onboarding.
- Ensure namespace budgets accommodate rollout surge and Jobs/CronJobs.
- Account for init containers, sidecars and generated workload Pods.
- Review quota scopes, scope selectors and priority-based policies where applicable.
- Avoid using namespace quotas as the only protection against node pressure.

## 10. Lab prerequisites and safety

Use PowerShell on Windows with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session throughout the exercise. Keep the working folder private and outside Git. Use a disposable three-node cluster with access to `busybox:1.36.1` and `python:3.12-alpine`. Record resolved image IDs because tags may change. Use PowerShell 7.3+ for native argument passing.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch024') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch024 -ErrorAction Stop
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
kind create cluster --name k8s-admin-ch024 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch024-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch024Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch024 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch024Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch024Kubectl get nodes -o wide
Invoke-Ch024Kubectl version
$clusterUid = Invoke-Ch024Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch024`, one control plane and two workers. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$expected = @('k8s-admin-ch024-control-plane','k8s-admin-ch024-worker','k8s-admin-ch024-worker2')
$inventory = Invoke-Ch024Kubectl get nodes -o json | ConvertFrom-Json
if (Compare-Object $expected $inventory.items.metadata.name) { throw 'Unexpected nodes' }
Invoke-Ch024Kubectl create namespace ch024
$nsUid = Invoke-Ch024Kubectl get namespace ch024 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing namespace UID' }
$policyUid = $null
Invoke-Ch024Kubectl -n ch024 get 'limitrange,resourcequota'
```

### How to collect evidence

The lab assumes no preexisting policies or injected containers. Stop if the admitted resources differ from the expected values. Record image IDs and use the report in section 20. Do not disable admission or node protections.

Keep the UTC time, Pod UID, scheduler, node name, PodScheduled condition and matching event for each exercise. These helpers wait for the expected reason so an unrelated Pending state cannot pass. Event wording and retention vary. If a check times out, inspect the full event and mark the result unverified until the cause is established.

```powershell
function Get-Ch024Pod {
    param([string]$Name)
    Invoke-Ch024Kubectl -n ch024 get pod $Name -o json | ConvertFrom-Json
}
function Assert-Ch024BlockedPod {
    param([string]$Name, [string]$ExpectedUid)
    $live = Get-Ch024Pod $Name
    if (!$ExpectedUid -or $live.metadata.uid -cne $ExpectedUid -or $live.metadata.deletionTimestamp -or
        $live.spec.nodeName -or $live.status.phase -ne 'Pending') { throw 'Target changed. Repeat diagnosis.' }
}
function Wait-Ch024Blocked {
    param([string]$Name,[string]$Pattern)
    $observedUid = $null
    $deadline = (Get-Date).AddSeconds(120)
    do {
        $p = Get-Ch024Pod $Name
        if ($p.spec.nodeName) { throw "Unexpected placement of $Name" }
        $uid = $p.metadata.uid
        if (!$uid -or $p.metadata.deletionTimestamp -or ($observedUid -and $uid -cne $observedUid)) {
            throw "Missing, deleting or replaced Pod $Name"
        }
        $observedUid = $uid
        $condition = $p.status.conditions | Where-Object type -eq PodScheduled
        $events = Invoke-Ch024Kubectl -n ch024 get events --field-selector "involvedObject.uid=$uid" -o json | ConvertFrom-Json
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

## 11. Lab A — Inspect node allocatable and Pod requests

```powershell
Invoke-Ch024Kubectl get nodes -o custom-columns='NAME:.metadata.name,CAPACITY:.status.capacity.cpu,ALLOCATABLE:.status.allocatable.cpu,MEMORY:.status.allocatable.memory'
Invoke-Ch024Kubectl describe nodes
@'
apiVersion: v1
kind: Pod
metadata:
  name: requests-demo
  namespace: ch024
spec:
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 250m
          memory: 64Mi
        limits:
          cpu: 500m
          memory: 128Mi
'@ | Set-Content -Encoding ascii .\requests-demo.yaml
Invoke-Ch024Kubectl apply --dry-run=server -f .\requests-demo.yaml
Invoke-Ch024Kubectl apply -f .\requests-demo.yaml
Invoke-Ch024Kubectl -n ch024 wait --for=condition=Ready pod/requests-demo --timeout=180s
Invoke-Ch024Kubectl -n ch024 get pod requests-demo -o wide
$demo = Get-Ch024Pod requests-demo
if (!$demo.spec.nodeName -or $demo.status.qosClass -ne 'Burstable') { throw 'Check admitted Pod and placement' }
$demo.spec.containers[0].resources | ConvertTo-Json
Invoke-Ch024Kubectl describe node $demo.spec.nodeName
```

**Expected:** Pod Ready, assigned node, QoS `Burstable`. Inspect the assigned node's allocated resources to see the request contribution.

## 12. Lab B — Impossible CPU request and safe correction

Confirm in Lab A that every node has less than 1,000 allocatable CPUs. Stop if that assumption fails. Create a Pod with an intentionally oversized request.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: cpu-blocked
  namespace: ch024
spec:
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: "1000"
          memory: 16Mi
'@ | Set-Content -Encoding ascii .\cpu-blocked.yaml
Invoke-Ch024Kubectl apply -f .\cpu-blocked.yaml
$blockedUid = Wait-Ch024Blocked cpu-blocked 'Insufficient cpu'
Invoke-Ch024Kubectl -n ch024 get pod cpu-blocked -o wide
Invoke-Ch024Kubectl -n ch024 describe pod cpu-blocked
```

**Expected:** Pending, no `spec.nodeName`, `FailedScheduling` event with `Insufficient cpu`. The unscheduled Pod does not consume the requested CPU at runtime.

Use a replacement for this standalone lab Pod. Supported clusters can also resize CPU and memory through the resize subresource. A normal Pod update is not the resize API. For a managed workload, review the controller template.

```powershell
(Get-Content .\cpu-blocked.yaml -Raw).Replace('cpu: "1000"','cpu: 25m') | Set-Content -Encoding ascii .\cpu-fixed.yaml
$fixed = Invoke-Ch024Kubectl create --dry-run=client -f .\cpu-fixed.yaml -o json | ConvertFrom-Json
if ($fixed.spec.containers[0].resources.requests.cpu -ne '25m') { throw 'Review CPU replacement' }
Assert-Ch024BlockedPod cpu-blocked $blockedUid
Invoke-Ch024Kubectl -n ch024 delete pod cpu-blocked --timeout=120s
Invoke-Ch024Kubectl apply -f .\cpu-fixed.yaml
Invoke-Ch024Kubectl -n ch024 wait --for=condition=Ready pod/cpu-blocked --timeout=180s
$placed = Get-Ch024Pod cpu-blocked
if (!$placed.spec.nodeName -or $placed.metadata.uid -eq $blockedUid -or $placed.spec.containers[0].resources.requests.cpu -ne '25m') { throw 'Check corrected placement' }
```

**Expected:** corrected Pod becomes Ready.

## 13. Lab C — Guaranteed, Burstable and BestEffort QoS

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: qos-guaranteed
  namespace: ch024
spec:
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 100m
          memory: 64Mi
        limits:
          cpu: 100m
          memory: 64Mi
---
apiVersion: v1
kind: Pod
metadata:
  name: qos-burstable
  namespace: ch024
spec:
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 50m
          memory: 32Mi
        limits:
          memory: 128Mi
---
apiVersion: v1
kind: Pod
metadata:
  name: qos-besteffort
  namespace: ch024
spec:
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
'@ | Set-Content -Encoding ascii .\qos.yaml
Invoke-Ch024Kubectl apply -f .\qos.yaml
Invoke-Ch024Kubectl -n ch024 wait --for=condition=Ready pod/qos-guaranteed --timeout=180s
Invoke-Ch024Kubectl -n ch024 wait --for=condition=Ready pod/qos-burstable --timeout=180s
Invoke-Ch024Kubectl -n ch024 wait --for=condition=Ready pod/qos-besteffort --timeout=180s
Invoke-Ch024Kubectl -n ch024 get pods -o custom-columns='NAME:.metadata.name,QOS:.status.qosClass,STATUS:.status.phase'
$classes = @{'qos-guaranteed'='Guaranteed'; 'qos-burstable'='Burstable'; 'qos-besteffort'='BestEffort'}
foreach ($name in $classes.Keys) {
    $pod = Get-Ch024Pod $name
    $pod.spec.containers[0].resources | ConvertTo-Json
    if ($pod.status.qosClass -ne $classes[$name]) { throw "Check defaults or injection on $name" }
}
```

**Expected:** `Guaranteed`, `Burstable`, `BestEffort` respectively. Compare the admitted specs and note that QoS does not by itself measure application reliability.

## 14. Lab D — Controlled container memory-limit OOM

This is a **small bounded fault injection**: a container has a 32Mi memory limit and attempts to allocate more memory using a disposable Python process. Do not increase the allocation or run on production.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: oom-demo
  namespace: ch024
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
$oomUid = Invoke-Ch024Kubectl create -f .\oom-demo.yaml -o jsonpath='{.metadata.uid}'
if (!$oomUid) { throw 'Missing new experiment UID' }
Invoke-Ch024Kubectl -n ch024 wait --for=jsonpath='{.status.containerStatuses[0].state.terminated.reason}' pod/oom-demo --timeout=180s
$oom = Get-Ch024Pod oom-demo
if ($oom.metadata.uid -cne $oomUid -or $oom.metadata.deletionTimestamp -or
    $oom.spec.restartPolicy -ne 'Never' -or $oom.spec.containers.Count -ne 1 -or
    $oom.spec.containers[0].resources.limits.memory -cne '32Mi') {
    throw 'Verify the new Pod identity and admitted memory limit'
}
$end = $oom.status.containerStatuses[0].state.terminated
$end | Format-List reason,exitCode,startedAt,finishedAt
if ($end.reason -ne 'OOMKilled' -or $oom.status.containerStatuses[0].restartCount -ne 0) {
    Write-Warning 'Capture the actual result. A05 remains unverified.'
}
Invoke-Ch024Kubectl -n ch024 describe pod oom-demo
Invoke-Ch024Kubectl -n ch024 get pod oom-demo -o jsonpath='{.status.containerStatuses[0].state.terminated.reason}'
```

**Expected:** after the allocation attempt, the container should terminate with `OOMKilled` on a typical Linux/cgroup kind environment. If the process exits for another reason or the image cannot be pulled, record the actual result and investigate rather than marking success. Because `restartPolicy: Never`, the container is not repeatedly restarted.

**Recovery:** In a real incident, measure peak working set and investigate memory growth before adjusting limits. For this disposable demonstration, delete the Pod:

```powershell
Invoke-Ch024Kubectl -n ch024 delete pod oom-demo --ignore-not-found
```

## 15. Lab E — LimitRange defaulting and admission rejection

Create a separate namespace to avoid changing resource defaults for earlier labs:

```powershell
Invoke-Ch024Kubectl create namespace ch024-policy
$policyUid = Invoke-Ch024Kubectl get namespace ch024-policy -o jsonpath='{.metadata.uid}'
if (!$policyUid) { throw 'Missing policy namespace identity' }
@'
apiVersion: v1
kind: LimitRange
metadata:
  name: app-limits
  namespace: ch024-policy
spec:
  limits:
    - type: Container
      defaultRequest:
        cpu: 50m
        memory: 32Mi
      default:
        cpu: 250m
        memory: 128Mi
      min:
        cpu: 10m
        memory: 16Mi
      max:
        cpu: 500m
        memory: 256Mi
'@ | Set-Content -Encoding ascii .\limitrange.yaml
Invoke-Ch024Kubectl apply -f .\limitrange.yaml
Invoke-Ch024Kubectl -n ch024-policy describe limitrange app-limits
@'
apiVersion: v1
kind: Pod
metadata:
  name: defaulted
  namespace: ch024-policy
spec:
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
'@ | Set-Content -Encoding ascii .\defaulted.yaml
function Test-Ch024Defaults {
    param($Pod)
    $r = $Pod.spec.containers[0].resources
    return ($r.requests.cpu -eq '50m' -and $r.requests.memory -eq '32Mi' -and
            $r.limits.cpu -eq '250m' -and $r.limits.memory -eq '128Mi')
}
$deadline = (Get-Date).AddSeconds(60)
do {
    $preview = Invoke-Ch024Kubectl create --dry-run=server -f .\defaulted.yaml -o json | ConvertFrom-Json
    if (Test-Ch024Defaults $preview) { break }
    if ((Get-Date) -ge $deadline) { throw 'Inspect LimitRange defaults' }
    Start-Sleep 2
} while ($true)
Invoke-Ch024Kubectl create -f .\defaulted.yaml
Invoke-Ch024Kubectl -n ch024-policy wait --for=condition=Ready pod/defaulted --timeout=180s
$defaulted = Invoke-Ch024Kubectl -n ch024-policy get pod defaulted -o json | ConvertFrom-Json
$defaulted.spec.containers[0].resources | ConvertTo-Json
if (!(Test-Ch024Defaults $defaulted) -or $defaulted.status.qosClass -ne 'Burstable') { throw 'Inspect admitted resources' }
```

**Expected:** admission inserts CPU/memory requests and limits from the LimitRange.

The admitted container requests 50m CPU and 32Mi memory with limits of 250m and 128Mi. Compare with the BestEffort Pod in Lab C, which also omitted resources.

Use server dry runs for both negative tests. A dry run exercises admission without saving the proposed object. The helper captures the nonzero exit and checks the error text. If wording varies, inspect the full response and record the actual cause.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: exceeds-limitrange
  namespace: ch024-policy
spec:
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 100m
          memory: 64Mi
        limits:
          cpu: "1"
          memory: 128Mi
'@ | Set-Content -Encoding ascii .\exceeds-limitrange.yaml
function Assert-Ch024Denied {
    param([string]$Path,[string]$Name,[string]$Pattern)
    $PSNativeCommandUseErrorActionPreference = $false
    $message = & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch024 -n ch024-policy create --dry-run=server -f $Path 2>&1
    $code = $LASTEXITCODE
    $detail = $message -join ' '
    $detail
    if ($code -eq 0 -or $detail -notmatch $Pattern) { throw "Unexpected admission result for $Name" }
    if (Invoke-Ch024Kubectl -n ch024-policy get pod $Name --ignore-not-found -o name) { throw 'Unexpected existing Pod' }
}
Assert-Ch024Denied .\exceeds-limitrange.yaml exceeds-limitrange 'maximum cpu usage.*500m'
```

**Expected:** API admission **rejects** the object because 1 CPU exceeds the LimitRange maximum of 500m. Confirm the error identifies the CPU maximum. A permissions error is a different failure.

## 16. Lab F — ResourceQuota admission failure and recovery

Apply a namespace quota that permits only two Pods and a modest aggregate resource budget:

```powershell
@'
apiVersion: v1
kind: ResourceQuota
metadata:
  name: team-budget
  namespace: ch024-policy
spec:
  hard:
    pods: "2"
    requests.cpu: 200m
    requests.memory: 128Mi
    limits.cpu: "1"
    limits.memory: 512Mi
'@ | Set-Content -Encoding ascii .\quota.yaml
Invoke-Ch024Kubectl apply -f .\quota.yaml
function Wait-Ch024Budget {
    param([int]$Count)
    $deadline = (Get-Date).AddSeconds(120)
    do {
        $q = Invoke-Ch024Kubectl -n ch024-policy get resourcequota team-budget -o json | ConvertFrom-Json
        $used = $q.status.used
        if ($q.status.hard.pods -eq '2' -and $used.pods -eq "$Count" -and
            $used.'requests.cpu' -eq "$($Count * 50)m" -and $used.'requests.memory' -eq "$($Count * 32)Mi" -and
            $used.'limits.cpu' -eq "$($Count * 250)m" -and $used.'limits.memory' -eq "$($Count * 128)Mi") {
            $used | ConvertTo-Json
            return
        }
        Start-Sleep 2
    } while ((Get-Date) -lt $deadline)
    throw 'Review quota status, non-terminal Pods and admitted resources'
}
Wait-Ch024Budget 1
Invoke-Ch024Kubectl -n ch024-policy describe resourcequota team-budget
```

The existing `defaulted` Pod consumes one Pod and its admitted default resources. Create one additional Pod:

```powershell
(Get-Content .\defaulted.yaml -Raw).Replace('name: defaulted','name: quota-second') | Set-Content -Encoding ascii .\quota-second.yaml
$budgetUid = Invoke-Ch024Kubectl create -f .\quota-second.yaml -o jsonpath='{.metadata.uid}'
if (!$budgetUid) { throw 'Missing new experiment UID' }
Invoke-Ch024Kubectl -n ch024-policy wait --for=condition=Ready pod/quota-second --timeout=180s
Wait-Ch024Budget 2
Invoke-Ch024Kubectl -n ch024-policy describe resourcequota team-budget
```

**Expected:** two Pods admitted, using two slots of the Pod-count quota and their corresponding aggregate requests/limits.

Predict the third Pod’s effect on the quota. The `pods` key counts non-terminal Pods, including Pending Pods. Each row uses the admitted defaults.

| Scenario | Pods | CPU requests | Memory requests | CPU limits | Memory limits |
|---|---:|---:|---:|---:|---:|
| Hard quota | 2 | 200m | 128Mi | 1000m | 512Mi |
| One admitted | 1 | 50m | 32Mi | 250m | 128Mi |
| Two admitted | 2 | 100m | 64Mi | 500m | 256Mi |
| Projected third | **3** | 150m | 96Mi | 750m | 384Mi |

Only the Pod count would exceed its budget. Test this prediction.

```powershell
(Get-Content .\defaulted.yaml -Raw).Replace('name: defaulted','name: quota-third') | Set-Content -Encoding ascii .\quota-third.yaml
Assert-Ch024Denied .\quota-third.yaml quota-third 'exceeded quota: team-budget.*requested: pods=1.*used: pods=2.*limited: pods=2'
Wait-Ch024Budget 2
```

**Expected:** API rejects the third Pod with a ResourceQuota exceeded message. This is an **admission** failure, not a Pending Pod. Inspect quota used/hard counters and the returned error.

Recover by deleting the disposable second Pod and retrying:

```powershell
$control = Invoke-Ch024Kubectl -n ch024-policy get pod quota-second -o json | ConvertFrom-Json
if (!$budgetUid -or $control.metadata.uid -cne $budgetUid -or $control.metadata.deletionTimestamp) {
    throw 'Quota control Pod changed. Inspect the namespace before deletion.'
}
Invoke-Ch024Kubectl -n ch024-policy delete pod quota-second --timeout=120s
Wait-Ch024Budget 1
Invoke-Ch024Kubectl create -f .\quota-third.yaml
Invoke-Ch024Kubectl -n ch024-policy wait --for=condition=Ready pod/quota-third --timeout=180s
Wait-Ch024Budget 2
Invoke-Ch024Kubectl -n ch024-policy describe resourcequota team-budget
```

**Expected:** third Pod is now admitted and becomes Ready. If quota accounting has not converged yet, wait briefly and inspect actual usage before retrying; do not increase the quota blindly.

## 17. Lab G — CPU limit inspection and throttling evidence

A CPU limit can throttle a CPU-bound container. This lab demonstrates the configuration and provides **optional metrics-based verification**, because kind does not guarantee a metrics stack.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: cpu-throttle
  namespace: ch024
spec:
  restartPolicy: Never
  activeDeadlineSeconds: 180
  terminationGracePeriodSeconds: 2
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["timeout", "-s", "KILL", "60", "sh", "-c", "while true; do :; done"]
      resources:
        requests:
          cpu: 25m
          memory: 16Mi
        limits:
          cpu: 100m
          memory: 64Mi
'@ | Set-Content -Encoding ascii .\cpu-throttle.yaml
function Get-Ch024CpuStat {
    $lines = Invoke-Ch024Kubectl -n ch024 exec cpu-throttle '--' cat /sys/fs/cgroup/cpu.stat
    $stats = @{}
    foreach ($line in $lines) {
        $key,$number = $line -split '\s+',2
        $stats[$key] = [long]$number
    }
    if (!$stats.ContainsKey('nr_throttled') -or !$stats.ContainsKey('throttled_usec')) {
        throw 'Missing cgroup v2 throttling counters'
    }
    return $stats
}
Invoke-Ch024Kubectl create -f .\cpu-throttle.yaml
try {
    Invoke-Ch024Kubectl -n ch024 wait --for=condition=Ready pod/cpu-throttle --timeout=120s
    $cpuPod = Get-Ch024Pod cpu-throttle
    if ($cpuPod.spec.containers[0].resources.limits.cpu -ne '100m') { throw 'Review admitted CPU limit' }
    $cpuPod.metadata.uid
    $cpuPod.spec.containers[0].resources | ConvertTo-Json
    $max = Invoke-Ch024Kubectl -n ch024 exec cpu-throttle '--' cat /sys/fs/cgroup/cpu.max
    $max
    $quota,$period = $max -split '\s+',2
    if ($quota -eq 'max' -or [long]$period -le 0 -or [long]$quota * 10 -ne [long]$period) {
        throw 'Cannot verify a 100m quota at this cgroup path'
    }
    $instance = $cpuPod.status.containerStatuses[0].containerID
    if (!$instance -or !$cpuPod.metadata.uid) { throw 'Missing container or Pod identity' }
    $start = Get-Ch024CpuStat
    Start-Sleep 5
    $finish = Get-Ch024CpuStat
    $after = Get-Ch024Pod cpu-throttle
    if ($after.metadata.uid -ne $cpuPod.metadata.uid -or $after.metadata.deletionTimestamp -or
        $after.status.containerStatuses[0].containerID -ne $instance -or !$after.status.containerStatuses[0].state.running) {
        throw 'Container changed or stopped. Discard the counter interval.'
    }
    $periods = $finish.nr_throttled - $start.nr_throttled
    $micros = $finish.throttled_usec - $start.throttled_usec
    Write-Output "Throttled periods added=$periods, throttled microseconds added=$micros"
    if ($periods -le 0 -or $micros -le 0) { Write-Warning 'Throttling not demonstrated' }
} finally {
    Invoke-Ch024Kubectl -n ch024 delete pod cpu-throttle --ignore-not-found --timeout=90s
}
```

BusyBox sends KILL after 60 seconds if the disposable loop is still running. This fallback can itself produce exit 137, another reason to check termination context. The Pod also has a deadline and cannot restart. Run the block together. If interrupted, verify removal and delete only the lab Pod if it remains.

**Interpretation.** On cgroup v2, `cpu.max` reports quota and period in microseconds. For example, 10000 divided by 100000 gives 0.1 CPU. Compare counters from the same running container. Replacement can reset the counters. Positive changes in both counters support throttling during the sample. A single cumulative reading cannot establish when throttling occurred. If the relevant cgroup is hidden or the platform uses v1, record the measurement as Blocked. If counters remain flat, record the observed deltas and investigate.

`kubectl top` samples usage and depends on the metrics API. It cannot establish throttling by itself. Correlate throttling with latency before changing a production CPU limit.

## 18. Troubleshooting matrix

| Incident | First checks | Common mistake | Safe remediation |
|---|---|---|---|
| Pod Pending with Insufficient CPU | `describe pod`, node allocatable, aggregate requests | Assuming low live CPU means schedulable | Right-size requests or add approved capacity |
| OOMKilled | Termination reason, memory usage, heap/cache, limit | Raising limit without finding leak | Profile usage, correct memory sizing/code |
| CPU latency regression | Throttling, CPU quota, application p95/p99 | Using average CPU alone | Review limit and request under load |
| Pod Evicted | Node conditions, kubelet events, ephemeral storage | Confusing eviction with container OOM | Fix node pressure and workload reservations |
| Quota exceeded | API error, `describe quota` | Debugging scheduler for nonexistent Pod | Adjust workload or reviewed quota |
| LimitRange denied | API error, `describe limitrange` | Assuming manifest resources were accepted | Correct values or approved policy |
| Unexpected QoS | Effective admitted Pod resources | Ignoring init containers/defaults | Inspect every container and admission defaults |
| Rollout stalled after quota | ReplicaSet FailedCreate events, quota used/hard | Ignoring maxSurge budget | Reserve quota for rollout surge |

## 19. SRE/DBRE production runbook

### Phase A — Classify the failure

1. Confirm cluster, namespace, workload owner, incident time and user impact.
2. Determine whether the Pod **exists** (admission), is **unscheduled** (scheduler), is **terminated** (runtime), or is **evicted** (kubelet).
3. Capture sanitized Pod spec/status, events, node allocatable, quota/LimitRange, workload revisions and metrics.

### Phase B — Analyze resource demand

1. Compare requests to observed p50/p95/p99 CPU and memory under representative load.
2. Compare total requests to node allocatable; account for daemon overhead and rollout surge.
3. Inspect CPU throttling and latency correlation; inspect memory OOM events and restarts.
4. Check namespace ResourceQuota `used` versus `hard` and LimitRange effective defaults.
5. For databases, review operator-managed settings, caches, off-heap memory and storage pressure.

### Phase C — Stabilize and validate

1. Prefer a reviewed manifest/source-of-truth change rather than ad hoc `kubectl edit`.
2. For Pending workloads, correct unrealistic requests or provision capacity without removing isolation constraints.
3. For OOM, address workload memory behavior and size the limit with evidence.
4. For quota, coordinate with namespace owners; ensure the budget supports expected replica and rollout counts.
5. Confirm Pod Ready, Service endpoints, request success, latency, errors and restart stability.
6. Record rollback steps, changes, residual risk and alert improvements.

### Special notes for stateful systems

Redis, PostgreSQL, MongoDB, Kafka and Elasticsearch often use substantial caches, native memory, JVM heaps or page cache. Do not set memory limits equal to application heap size without accounting for additional memory. A database Pod being `Guaranteed` does not eliminate the need for capacity planning, backups, replica health and recovery drills.

## 20. Evidence and acceptance rubric

| ID | Exercise | Pass evidence |
|---|---|---|
| A01 | Cluster isolation | Correct context and Ready nodes |
| A02 | Requests/allocatable | Assigned Pod and node resource snapshot |
| A03 | CPU scheduling rejection | FailedScheduling then successful correction |
| A04 | QoS classes | Guaranteed, Burstable, BestEffort statuses |
| A05 | OOM fault injection | Observed OOMKilled with zero restarts |
| A06 | LimitRange defaults | Effective admitted resource fields |
| A07 | LimitRange rejection | Expected API denial |
| A08 | ResourceQuota enforcement | Third Pod denied, then admitted after cleanup |
| A09 | CPU limit/throttling | Admitted 100m limit and positive counter deltas. Record each result separately |
| A10 | Handover and cleanup | Sanitized evidence and deleted disposable cluster |

**Pass criteria:** A01–A04, A06–A08, the A09 limit check and A10 must pass. A05 and the throttling-measurement portion of A09 may be recorded as **Blocked** if the environment prevents deterministic observation; a full validation requires rerunning those tests on a compatible disposable environment. Do not mark blocked tests passed.

### Acceptance report template

```markdown
# Chapter 024 Acceptance Report
Operator:
Reviewer:
Date:
Context: kind-k8s-admin-ch024
Kubernetes version:
Namespace(s): ch024, ch024-policy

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

Incident timeline:
Root causes:
Remediation and rollback:
Observability gaps:
Cleanup confirmation:
Reviewer decision:
```

## 21. Cleanup and rollback

Save the evidence before cleanup. Verify the local engine, three nodes and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch024)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 3 -or (Compare-Object $expected $nodes)) {
    throw 'Unexpected cluster membership'
}
Invoke-Ch024Kubectl get nodes
$currentUid = Invoke-Ch024Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
$currentNs = Invoke-Ch024Kubectl get namespace ch024 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace identity changed' }
$policyNow = Invoke-Ch024Kubectl get namespace ch024-policy --ignore-not-found -o jsonpath='{.metadata.uid}'
if ($policyNow -ne $policyUid) { throw 'Check policy namespace identity' }
Invoke-Ch024Kubectl get pods -A
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
if ($policyUid) { Invoke-Ch024Kubectl delete namespace ch024-policy --timeout=180s }
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch024-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
Invoke-Ch024Kubectl delete namespace ch024 --timeout=180s
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch024-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch024 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch024') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 22. Knowledge check

1. Why can a Pod be Pending on a node with low observed CPU usage?
2. What is the difference between node capacity and allocatable?
3. How do CPU and memory limits behave differently at runtime?
4. How does a container OOM kill differ from kubelet eviction?
5. What makes a Pod Guaranteed rather than Burstable?
6. Can a Guaranteed Pod still be terminated under resource pressure?
7. What does LimitRange defaulting change in an admitted Pod?
8. Why does a ResourceQuota error differ from FailedScheduling?
9. How do rollout surge Pods affect namespace quota requirements?
10. What should you measure before changing PostgreSQL or Elasticsearch memory limits?

### Answer key

1. The scheduler checks requests against remaining allocatable capacity. Low current usage does not free committed requests.
2. Capacity is the reported total. Allocatable is the portion available for workloads after node reservations.
3. A CPU quota can delay execution. A memory allocation that cannot be satisfied after reclaim can trigger an OOM kill.
4. An OOM kill terminates a process and may lead to a container restart. Node-pressure eviction ends the Pod. Check both Pod and container status.
5. In the container-level examples, every regular and init container needs positive CPU and memory requests matching its corresponding limits. Partial or unequal settings generally yield Burstable.
6. Yes. Guaranteed does not protect against every eviction, OOM or node failure.
7. Admission can fill omitted requests and limits. That can change scheduling cost, quota consumption and QoS.
8. Quota can prevent creation. FailedScheduling concerns an admitted Pod awaiting placement.
9. Each additional non-terminal Pod can consume a Pod slot and compute budgets. Include surge and terminating overlap.
10. Measure peak memory, working set, cache, native allocations and node pressure. Account for PostgreSQL connection concurrency and per-operation memory or Elasticsearch heap and off-heap usage. Check latency and recovery under load.

## 23. Status and next chapter

### Primary references

- [Resource management and units](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Pod QoS](https://kubernetes.io/docs/concepts/workloads/pods/pod-qos/)
- [Node-pressure eviction](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/)
- [LimitRange admission](https://kubernetes.io/docs/concepts/policy/limit-range/)
- [ResourceQuota accounting](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [Node allocatable](https://kubernetes.io/docs/tasks/administer-cluster/reserve-compute-resources/)
- [Memory limit exercises](https://kubernetes.io/docs/tasks/configure-pod-container/assign-memory-resource/)
- [In-place container resize](https://kubernetes.io/docs/tasks/configure-pod-container/resize-container-resources/)
- [API dry runs](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [CPU requests and limits](https://kubernetes.io/docs/tasks/configure-pod-container/assign-cpu-resource/)
- [Linux cgroup v2 CPU controls](https://docs.kernel.org/admin-guide/cgroup-v2.html)

### Validation status

**Draft.** All seven labs and cleanup require live evidence. The chapter does not inject node-wide pressure.

---

[← Previous · 023](023-taints-tolerations-and-topology-spread.md) · [Chapter index](../README.md) · [Next · Chapter 025 — Scheduling and Resource Pressure Troubleshooting Lab →](025-scheduling-and-resource-pressure-troubleshooting-lab.md)
