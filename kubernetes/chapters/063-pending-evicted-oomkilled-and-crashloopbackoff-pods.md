# Chapter 063 — Pending, Evicted, OOMKilled and CrashLoopBackOff Pods

**Track:** Kubernetes Administration · **Part 13 — Troubleshooting and Incident Response**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators and platform engineers  
**Prerequisites:** Chapters 061–062; kubectl, Windows PowerShell; approved staging cluster and read-only production access

## 1. Production scenario

A customer-facing API has three Pending replacement Pods, one Evicted Pod, two containers showing OOMKilled in their last termination state and a worker in CrashLoopBackOff. Some nodes report MemoryPressure and the database connection pool is saturated. A single blanket action—restarting everything or raising memory limits—could worsen capacity pressure and obscure the actual causes.

**Goal:** identify the distinct failure domains, gather precise evidence, reproduce safe cases in staging, choose appropriate mitigations and verify customer recovery without jeopardizing stateful services.

### Learning objectives

1. Explain the differences among Pod phase, Pod status reason, container state and restart backoff.
2. Separate admission rejection from scheduling, PVC binding and container startup delays.
3. Diagnose Evicted Pods and node-pressure eviction signals.
4. Distinguish container OOMKilled from node-level eviction and other SIGKILL exits.
5. Troubleshoot CrashLoopBackOff using previous logs, exit codes, probes and dependencies.
6. Relate resource requests, limits, QoS classes, node allocatable and eviction policy.
7. Apply safe mitigation, validation and prevention practices.

## 2. Failure taxonomy

| Condition | Where it appears | What it means | Key evidence |
|---|---|---|---|
| Pending | Pod phase | Pod accepted but not yet running; may be unscheduled or initializing | Pod conditions, scheduler Events |
| Evicted | Pod status reason | Kubelet terminated Pod, commonly due to node pressure | Pod reason/message, node conditions |
| OOMKilled | Current or previous container termination reason | Container process killed by OOM handling | Exit 137, memory limit, metrics, kernel evidence |
| CrashLoopBackOff | Container waiting reason | Delay before another restart attempt | Previous logs, exit code, Events |
| ContainerCreating | Container waiting reason | Sandbox, image, network or mount preparation | Kubelet Events, CSI/CNI |
| ImagePullBackOff | Container waiting reason | Image pull retries | Registry error and pull Events |

**Read all levels together.** A Pod can be Running while one container waits in CrashLoopBackOff and its previous termination shows OOMKilled. That is one container history with two useful observations. A replacement Pod has a different UID, even if its name is reused. Count unique affected replicas before estimating lost capacity.

## 3. Safety and preflight

Default production investigation is read-only. Avoid deleting Evicted Pods before evidence capture, blindly raising memory limits, disabling probes or force deleting stateful Pods. Review node capacity, PDBs, database quorum, application SLOs and change approvals before remediation.

Use one read-only PowerShell session for diagnosis. Set the namespace, Pod and regular container to an authorized target. Verify the context before querying. Run the optional staging exercises in a separate session. A tabletop can be completed without a cluster.

```powershell
$ctx = kubectl config current-context
if ($LASTEXITCODE -ne 0 -or !$ctx) { throw "Missing context" }
$ctx
$ns = 'REPLACE_WITH_NAMESPACE'
$pod = 'REPLACE_WITH_POD'
$container = 'REPLACE_WITH_CONTAINER'
[DateTime]::UtcNow.ToString('o')
```

```powershell
kubectl --context $ctx auth can-i get pods -n $ns
kubectl --context $ctx auth can-i list pods -n $ns
kubectl --context $ctx auth can-i get pods '--subresource=log' -n $ns
kubectl --context $ctx auth can-i list events -n $ns
```

Skip denied checks and record the missing evidence. Node and metrics access can differ. Redact credentials, personal data and sensitive application messages before sharing evidence.

## 4. Lab 1 — Collect status and termination evidence

```powershell
function Get-Ch063Pod {
    $raw = kubectl --context $ctx -n $ns get pod $pod -o json
    if ($LASTEXITCODE -ne 0) { throw "Cannot read Pod" }
    $raw | ConvertFrom-Json
}
$p = Get-Ch063Pod
$podUid = $p.metadata.uid
if (!$podUid) { throw "Missing Pod UID" }
$p.metadata | Select-Object -Property @('name','uid','creationTimestamp','deletionTimestamp')
$p.metadata.ownerReferences | Select-Object -Property @('kind','name','uid')
$p.spec.nodeName
$p.status | Select-Object -Property @('phase','reason','qosClass')
$p.status.conditions | Select-Object -Property @('type','status','reason','lastTransitionTime')
$statuses = @($p.status.initContainerStatuses) + @($p.status.containerStatuses)
foreach ($item in $statuses) {
    if (!$item) { continue }
    [pscustomobject]@{
        Name = $item.name
        Waiting = $item.state.waiting.reason
        CurrentExit = $item.state.terminated.exitCode
        CurrentReason = $item.state.terminated.reason
        CurrentFinish = $item.state.terminated.finishedAt
        PreviousExit = $item.lastState.terminated.exitCode
        PreviousReason = $item.lastState.terminated.reason
        PreviousFinish = $item.lastState.terminated.finishedAt
        Restarts = $item.restartCount
        Ready = $item.ready
    }
}
kubectl --context $ctx -n $ns get events --field-selector "involvedObject.uid=$podUid"
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
```

**Read the record in order.** First check assignment and Pod conditions. Then inspect the init and regular containers separately. A container that has stopped without restarting can have a populated `state.terminated` and an empty `lastState`. After a restart the prior termination is usually in `lastState.terminated`. A later restart can replace that evidence. Save timestamps and compare with retained telemetry. Use Chapter 056 for aggregated Event times. A missing Event cannot exclude a failure.

## 5. Lab 2 — Diagnose Pending Pods

```powershell
kubectl --context $ctx -n $ns get pods '--field-selector=status.phase=Pending' -o wide
kubectl --context $ctx -n $ns get pvc
kubectl --context $ctx -n $ns get 'resourcequota,limitrange'
kubectl --context $ctx get nodes -L topology.kubernetes.io/zone
```

First confirm that the desired Pod exists. If a controller could not create it, inspect the ReplicaSet's FailedCreate Events. A quota violation can reject admission with HTTP 403 before any Pod exists. If the Pod exists but lacks a node, check scheduling gates and the PodScheduled condition. After assignment, inspect init containers, images, sandbox networking and volume setup.

### Pending investigation branches

| Observation | Next check |
|---|---|
| `FailedScheduling: Insufficient cpu` | Requests versus allocatable; autoscaler |
| `FailedScheduling: Insufficient memory` | Effective requests and available per-node capacity |
| Untolerated taint | Tolerations and node conditions |
| Node affinity mismatch | Labels, required rules, topology |
| PVC unbound | StorageClass, provisioner, capacity, binding mode |
| PV node affinity conflict | Zone and volume topology |
| PodScheduled=True but Pending | Image pull, volume mount, sandbox or container config |
| Pending PVC with WaitForFirstConsumer | Check consumer placement and allowed zones before treating delayed binding as a failure |

**Expected:** identify whether the Pod is unscheduled, waiting on storage, or blocked after scheduling. Do not infer scheduling failure from the Pending phase alone.

## 6. Lab 3 — Reproduce a scheduling failure in staging

### Shared setup for Labs 3, 6 and 8

Use an approved disposable Linux cluster with spare capacity. Confirm that no provisioner can create a node for the artificial selector. A negative label query checks only existing nodes. Confirm permission to create and remove the dedicated namespace, create and read Pods, inspect Events and read logs. Do not trigger node pressure to demonstrate eviction. Use the separate staging session throughout and clean up in Section 18 even after a failed test.

```powershell
$lab = 'REPLACE_WITH_VERIFIED_DISPOSABLE_CONTEXT'
$created = kubectl --context $lab create namespace ch063 -o json
if ($LASTEXITCODE -ne 0) { throw "Use a fresh namespace" }
$labUid = ($created | ConvertFrom-Json).metadata.uid
if (!$labUid) { throw "No namespace UID" }

function Confirm-Ch063Namespace {
    $uid = kubectl --context $lab get namespace ch063 -o 'jsonpath={.metadata.uid}'
    if ($LASTEXITCODE -ne 0 -or !$labUid -or $uid -ne $labUid) { throw "Check namespace identity" }
}

function Start-Ch063Exercise {
    param([ValidateSet('pending','oom','crash')][string]$Case)
    Confirm-Ch063Namespace
    $file = ".\ch063-$Case.yaml"
    $raw = kubectl --context $lab -n ch063 create -f $file -o json
    if ($LASTEXITCODE -ne 0) { throw "Inspect admission and context" }
    $initial = $raw | ConvertFrom-Json
    $id = $initial.metadata.uid
    $name = $initial.metadata.name
    if (!$id -or !$name) { throw "Missing Pod identity" }
    $timer = [Diagnostics.Stopwatch]::StartNew()
    do {
        $raw = kubectl --context $lab -n ch063 '--request-timeout=10s' get pod $name -o json
        if ($LASTEXITCODE -ne 0) { throw "Cannot read demo Pod" }
        $obj = $raw | ConvertFrom-Json
        if ($obj.metadata.deletionTimestamp -or $obj.metadata.uid -ne $id) { throw "Demo Pod changed" }
        $c = $obj.status.containerStatuses | Where-Object { $_.name -eq 'demo' }
        $scheduled = $obj.status.conditions | Where-Object { $_.type -eq 'PodScheduled' }
        if ($obj.status.phase -in @('Failed','Succeeded')) { break }
        if ($Case -eq 'pending' -and ($scheduled.reason -eq 'Unschedulable' -or $obj.spec.nodeName)) { break }
        if ($Case -eq 'crash' -and $c.restartCount -ge 1 -and $c.state.waiting.reason -eq 'CrashLoopBackOff') { break }
        Start-Sleep -Seconds 3
    } while ($timer.Elapsed.TotalSeconds -lt 90)
    kubectl --context $lab -n ch063 get events --field-selector "involvedObject.uid=$id" | Out-Host
    if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
    return $obj
}
```

The helper returns the last observation after roughly 90 seconds or earlier when a decision is possible. A timeout alone is inconclusive. Use the exact filenames below. Confirm manifests before creation. The active deadline applies after Pod start and will not clean up an unassigned Pod.

Save `ch063-pending.yaml`.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: pending-affinity
  namespace: ch063
spec:
  automountServiceAccountToken: false
  activeDeadlineSeconds: 180
  restartPolicy: Never
  nodeSelector:
    kubernetes.io/os: linux
    ch063.example.com/nonexistent-node-label: "required"
  containers:
    - name: demo
      image: busybox:1.36
      command: ["/bin/sh", "-c", "sleep 120"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
```

```powershell
$matching = kubectl --context $lab get nodes -l 'ch063.example.com/nonexistent-node-label=required' -o name
if ($LASTEXITCODE -ne 0 -or $matching) { throw "Cannot confirm an unmatched selector" }
$pending = Start-Ch063Exercise -Case pending
$pending.status.conditions | Select-Object -Property @('type','status','reason','message')
$pending.spec.nodeName
$condition = @($pending.status.conditions | Where-Object type -eq PodScheduled)
if ($pending.status.phase -ne 'Pending' -or $pending.spec.nodeName -or $condition.Count -ne 1 -or
    $condition[0].status -ne 'False' -or $condition[0].reason -ne 'Unschedulable') {
    throw 'Scheduling failure unconfirmed. Preserve the message and clean up.'
}
```

**Pass criterion.** Confirm Pending, no assigned node and PodScheduled=False with an Unschedulable reason. Check the scheduler message specifically for selector mismatch. A different blocker or unexpected assignment leaves the intended test unverified. A node pool scaled to zero could later provision a matching node. Do not change node labels for this lab.

### Remediation decision

Fix incorrect scheduling constraints, supply compatible node capacity or change workload placement through reviewed configuration. Do not remove security or dedicated-pool node selectors simply to make a Pod run.

## 7. Lab 4 — Diagnose Evicted Pods and node pressure

Return to the read-only session. List failed Pods and repeat Lab 1 for the selected failed UID before inspecting its node. A Failed phase also covers application failures.

```powershell
kubectl --context $ctx -n $ns get pods '--field-selector=status.phase=Failed' -o wide
$p.status | Select-Object -Property @('phase','reason','message')
$nodeName = $p.spec.nodeName
if (!$nodeName) { throw "Select a Pod with an assigned node" }
$raw = kubectl --context $ctx get node $nodeName -o json
if ($LASTEXITCODE -ne 0) { throw "Request node evidence from the platform owner" }
$node = $raw | ConvertFrom-Json
$node.status.conditions | Select-Object -Property @('type','status','reason','lastTransitionTime')
kubectl --context $ctx top node $nodeName
```

Look for the Evicted reason and inspect the message locally for the resource involved. Correlate with kubelet records at that timestamp. Local ephemeral storage limit violations can also lead to eviction. Present-day node health cannot establish past pressure.

### Pressure signals

| Node condition | Typical concern |
|---|---|
| MemoryPressure | Available node memory below eviction threshold |
| DiskPressure | Node filesystem/image filesystem space or inodes |
| PIDPressure | Process ID exhaustion |
| Ready=False/Unknown | Kubelet/node connectivity or health issue |

### QoS and eviction nuance

For memory pressure, the kubelet first considers whether usage exceeds requests, then Pod priority, then usage relative to requests. QoS can suggest likely behavior but the class itself is not the ranking key. For example, a Burstable Pod consuming 900 MiB against a 512 MiB request exceeds its request. A peer using 400 MiB against the same request does not. Disk and inode pressure require filesystem-specific evidence. CPU and memory QoS labels do not determine disk eviction order.

Node-pressure eviction ends the Pod and does not honor a PodDisruptionBudget. Hard thresholds can lead to immediate termination. A controller may create a replacement with a new UID. A voluntary API eviction, such as a normal drain, follows a different path and can be blocked by a budget.

### Evidence

Record node condition transitions, eviction messages, resource availability, affected Pods, zone, PDBs and workload replacement behavior.

**Expected:** distinguish kubelet eviction from container OOM and API-driven Pod deletion.

## 8. Lab 5 — Diagnose OOMKilled

Use the Lab 1 record for the affected regular container. For an init container, select the corresponding init specification and status arrays instead.

```powershell
$spec = $p.spec.containers | Where-Object { $_.name -eq $container }
$c = $p.status.containerStatuses | Where-Object { $_.name -eq $container }
if (!$spec -or !$c) { throw "Check container identity and startup state" }
$spec.resources | ConvertTo-Json -Depth 5
$c.state.terminated | Select-Object -Property @('reason','exitCode','signal','finishedAt')
$c.lastState.terminated | Select-Object -Property @('reason','exitCode','signal','finishedAt')
kubectl --context $ctx -n $ns top pod $pod --containers
```

A memory request influences placement. The container limit is enforced by the runtime and kernel. A cgroup OOM at the limit and a node-wide kernel OOM can both kill processes. Ask the node owner to compare time-aligned cgroup counters and kernel OOM records with the container ID. A single OOMKilled reason cannot tell you which boundary was exhausted.

### OOM investigation

1. Confirm OOMKilled reason, timestamp and container identity.
2. Compare memory limits, requests and observed working set trends.
3. Check peak memory and application heap/off-heap behavior.
4. Look for batch spikes, cache growth, concurrency or memory leaks.
5. Assess node pressure and whether multiple containers are affected.
6. Check whether OOM followed a deployment or workload change.
7. Decide between memory optimization, controlled scaling or reviewed limit adjustment.

**Caution:** `kubectl top` provides recent measurements and may miss short memory spikes. Exit code 137 can also result from other SIGKILL scenarios; confirm OOM-specific evidence.

## 9. Lab 6 — Reproduce a controlled container OOM in staging

**Optional, disposable lab only.** Use the Lab 3 session only after confirming Linux memory limit enforcement and healthy spare node capacity. Skip this exercise on shared nodes. The program requests at most twelve 8 MiB chunks, touches their pages and stops. It aims to exceed a 64 MiB container limit without relying on an infinite loop. Runtime overhead is additional. Save `ch063-oom.yaml`.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: oom-demo
  namespace: ch063
spec:
  automountServiceAccountToken: false
  activeDeadlineSeconds: 180
  restartPolicy: Never
  nodeSelector:
    kubernetes.io/os: linux
  containers:
    - name: demo
      image: python:3.12-alpine
      command:
        - python
        - -c
        - |
          import time
          chunks = []
          for _ in range(12):
              block = bytearray(8 * 1024 * 1024)
              for offset in range(0, len(block), 4096):
                  block[offset] = 1
              chunks.append(block)
              time.sleep(0.1)
          print("Allocation ended without an OOM kill")
      resources:
        requests:
          cpu: 20m
          memory: 32Mi
        limits:
          cpu: 200m
          memory: 64Mi
```

```powershell
$oom = Start-Ch063Exercise -Case oom
$oom.status.phase
$oom.status.reason
$oomState = $oom.status.containerStatuses | Where-Object { $_.name -eq 'demo' }
$oomState.state.terminated | Select-Object -Property @('reason','exitCode','finishedAt')
$oomState.restartCount
if ($oom.status.phase -ne 'Failed' -or $oomState.state.terminated.reason -cne 'OOMKilled' -or
    $oomState.restartCount -ne 0) { throw 'Container OOM unconfirmed. Preserve status and clean up.' }
```

**Pass criterion.** Expect Failed, current termination reason OOMKilled and zero restarts because this regular container has restartPolicy Never. Inspect the admitted memory limit if the result differs. A Python MemoryError, eviction, timeout or normal completion is a different outcome. Do not increase the allocation to force the result.

## 10. Lab 7 — Diagnose CrashLoopBackOff

Use a fresh Lab 1 record for the affected Pod. Read the previous instance first because another restart can replace its logs. The current instance may still be waiting.

```powershell
$c = $p.status.containerStatuses | Where-Object { $_.name -eq $container }
if (!$c) { throw "Check regular container name" }
if ($c.lastState.terminated -and !$c.lastState.terminated.containerID) {
    Write-Warning "Previous runtime ID missing. Preserve termination status and record the log gap."
} elseif ($c.lastState.terminated) {
    kubectl --context $ctx -n $ns logs $pod -c $container --previous --timestamps '--tail=100' '--limit-bytes=32768'
    if ($LASTEXITCODE -ne 0) { Write-Warning "Log unavailable. Record the gap." }
}
if ($c.containerID -and !$c.state.waiting) {
    kubectl --context $ctx -n $ns logs $pod -c $container --timestamps '--since=15m' '--tail=100' '--limit-bytes=32768'
    if ($LASTEXITCODE -ne 0) { Write-Warning "Log unavailable. Record the gap." }
} else {
    Write-Warning "No identifiable current runtime. Keep previous logs separate from current evidence."
}
$again = Get-Ch063Pod
$latest = $again.status.containerStatuses | Where-Object { $_.name -eq $container }
if ($again.metadata.uid -ne $podUid -or !$latest -or $latest.restartCount -ne $c.restartCount -or
    $latest.containerID -cne $c.containerID -or
    $latest.lastState.terminated.containerID -cne $c.lastState.terminated.containerID) {
    throw "Identity changed. Recheck log attribution."
}
```

The backoff describes the next retry. Check the previous exit reason and whether the process is supposed to stay running. Even a successful short-lived command can loop under Always.

### Crash-loop classification

| Signal | Hypothesis | Validation |
|---|---|---|
| Exit 1 | Application/config error | Previous logs, env references |
| Exit 137 | SIGKILL/OOM possibility | Termination reason, memory data |
| Exit 143 | Possible SIGTERM | Rollout, graceful shutdown, probe |
| Liveness failures | Health check too strict or application hung | Probe Events, endpoint behavior |
| Startup failures | Slow initialization or dependency unavailable | Startup probe and dependency metrics |
| Missing binary | Command/entrypoint failure | Events, image contents |
| Database connection errors | Dependency or credential issue | DB health, Secret references |

**Important:** a readiness probe failure alone does not restart a container. Liveness/startup failures can restart it. The reason is often in **previous** container logs, not current logs.

## 11. Lab 8 — Reproduce a simple crash loop in staging

Save `ch063-crash.yaml`:

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: crash-demo
  namespace: ch063
spec:
  automountServiceAccountToken: false
  activeDeadlineSeconds: 180
  restartPolicy: Always
  nodeSelector:
    kubernetes.io/os: linux
  containers:
    - name: demo
      image: busybox:1.36
      command: ["/bin/sh", "-c", "echo 'ch063 simulated failure'; exit 42"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits:
          cpu: 100m
          memory: 64Mi
```

```powershell
$crash = Start-Ch063Exercise -Case crash
$crashState = $crash.status.containerStatuses | Where-Object { $_.name -eq 'demo' }
$crashState.state.waiting.reason
$crashState.lastState.terminated.exitCode
$crashState.restartCount
if ($crashState.restartCount -ge 1) {
    $previousId = $crashState.lastState.terminated.containerID
    $crashLog = @(kubectl --context $lab -n ch063 logs crash-demo -c demo --previous --timestamps '--tail=30')
    if ($LASTEXITCODE -ne 0) { throw "Record missing previous logs and proceed to cleanup" }
    $crashLog
    if (!($crashLog -cmatch '^\S+\s+ch063 simulated failure$')) { throw 'Expected previous crash marker missing' }
    $raw = kubectl --context $lab -n ch063 get pod crash-demo -o json
    if ($LASTEXITCODE -ne 0) { throw "Cannot verify crash evidence" }
    $check = $raw | ConvertFrom-Json
    $last = $check.status.containerStatuses | Where-Object { $_.name -eq 'demo' }
    if ($check.metadata.uid -ne $crash.metadata.uid -or $last.restartCount -ne $crashState.restartCount -or
        $check.metadata.deletionTimestamp -or !$previousId -or
        $last.lastState.terminated.containerID -cne $previousId -or $last.lastState.terminated.exitCode -ne 42) { throw "Recollect evidence for the same restart" }
}
```

**Pass criterion.** Record a restart, previous exit 42, the synthetic failure message and a CrashLoopBackOff observation for the same Pod. If the waiting interval was missed, mark it unobserved. Timing varies by kubelet configuration. Compare this previous termination with the current termination in Lab 6. Complete cleanup after collecting evidence.

## 12. Lab 9 — Correlate application SLIs with resource failures

Use a single cluster and one deduplicated kube-state-metrics source. Replace the example job and namespace labels. Check the exporter inventory separately. An empty query result can reflect missing telemetry.

### Recent restarts

```promql
sum by (namespace, pod, uid, container) (
  increase(kube_pod_container_status_restarts_total{job="kube-state-metrics",namespace="shop"}[15m])
)
```

### Current and previous OOM termination

```promql
kube_pod_container_status_terminated_reason{job="kube-state-metrics",namespace="shop",reason="OOMKilled"} == 1
```

```promql
kube_pod_container_status_last_terminated_reason{job="kube-state-metrics",namespace="shop",reason="OOMKilled"} == 1
```

### Node memory pressure

```promql
kube_node_status_condition{job="kube-state-metrics",condition="MemoryPressure",status="true"} == 1
```

### Pending Pods

```promql
sum by (namespace) (
  kube_pod_status_phase{job="kube-state-metrics",namespace="shop",phase="Pending"}
)
```

The termination gauges describe snapshots. Neither counts OOM events. The restart counter includes other causes and its extrapolated increase can be fractional. Init containers have separate metric families. Match UID, container, node and time to the incident. Sum the Pending indicator directly so a namespace with observed non-Pending Pods can return zero. A namespace with no series returns no value.

**Expected:** connect workload failures to customer latency/error rates, replica availability, autoscaling and node pressure. Do not claim causality from correlation alone.

## 13. Lab 10 — Multi-symptom production incident tabletop

**Scenario:** a service has 10 desired replicas but only 6 available. Two replacement Pods are Pending due to insufficient CPU requests capacity, one Pod was Evicted after DiskPressure, and one container was OOMKilled. A separate worker is CrashLoopBackOff because its database connection pool cannot initialize.

### Required actions

1. Establish customer impact and incident severity.
2. Record available/desired replicas, affected nodes and zones.
3. Separate scheduling, eviction, OOM and crash-loop failure mechanisms.
4. Check whether the autoscaler can provision nodes.
5. Verify DiskPressure and image filesystem/inode conditions.
6. Assess application memory and database connection behavior.
7. Preserve healthy replicas and respect PDB/stateful quorum.
8. Choose low-risk mitigations with approvers and rollback.
9. Verify error rate, p95 latency, Ready endpoints and DB health.
10. Produce a blameless timeline and action register.

### Worked decision

Six of ten replicas are available, a 40% shortfall. At unchanged demand and even load, each survivor handles about 1.67 times its former share. The four missing replicas cannot be assigned to four symptoms without checking identities. An evicted Pod may already have a Pending replacement. A previous OOM may belong to a recovered replica. The separate worker is outside the API replica count.

1. Build a ledger of owner UID, current Pod UID, revision, node and availability. Compare availability with ready endpoint identities and request success.
2. If both Pending Pods request 1500m CPU and the only eligible nodes each have 1000m uncommitted, neither fits. Verify whether new eligible capacity can arrive in time. Protect existing healthy replicas and use approved load reduction if required.
3. Have the platform owner verify disk space and inode recovery before admitting more workloads on the affected node. Have the application owner compare OOM timing with memory peaks. Check database health and pool checkout latency before scaling the worker.
4. Require recovery against agreed customer targets, restored availability and stable restart counts over a representative window. Reverse a change if it increases errors or compromises data safety. Keep unresolved causes and monitoring gaps open.

## 14. Mitigation and prevention matrix

| Condition | Safe mitigation | Prevention |
|---|---|---|
| Pending: insufficient capacity | Add eligible capacity or review requests | Capacity headroom and autoscaling tests |
| Pending: placement constraints | Correct verified selector/affinity mismatch | Policy checks in CI |
| Pending: PVC | Repair storage provisioning/topology | StorageClass and zone design |
| Evicted: memory | Restore node headroom, reduce pressure | Requests, QoS, alerts |
| Evicted: disk | Reclaim safe node disk usage, investigate images/logs | Disk/inode monitoring |
| OOMKilled | Fix memory behavior, tune limits after evidence | Profiling, load tests, memory alerts |
| CrashLoopBackOff | Fix app/config/dependency or probes | Startup validation and dependency tests |

Raising only a memory limit with an unchanged explicit request leaves the scheduler's request calculation unchanged but can increase aggregate memory pressure. Raising the request can reduce placement options. Check defaulted and admitted values before changing either. Do not force delete a database Pod to clear a crash loop without quorum and storage checks.

## 15. Production runbook

### Detect and classify

1. Confirm customer SLIs and desired/available replicas.
2. Inspect Pod phase, status reason and container waiting/termination states.
3. Check node conditions, scheduler Events and storage status.

### Investigate

1. For Pending: identify unscheduled versus initialization blockage.
2. For Evicted: inspect node pressure, eviction message and affected workloads.
3. For OOMKilled: inspect limits, memory trends and peak behavior.
4. For CrashLoopBackOff: inspect previous logs, exit codes and probes.
5. Correlate changes, dependency health and telemetry gaps.

### Mitigate and verify

1. Apply approved targeted change with rollback.
2. Verify Pods become Ready and Service EndpointSlices are healthy.
3. Confirm customer latency/error rates and dependency health recover.
4. Continue monitoring for recurring pressure and restarts.

### Close

Record exact failure reasons, impact, contributing factors, capacity/probe/config improvements and owners.

## 16. Evidence template

```text
Incident ID:
Cluster / namespace / workload:
Incident window (UTC):
Pod UID / node / zone:
Pod phase / status reason:
Container waiting / terminated reason:
Exit code / restart count:
Events / previous logs:
Requests / limits / QoS:
Node conditions / allocatable:
PVC / topology / scheduling constraints:
Customer SLIs / available replicas:
Hypotheses and supporting evidence:
Chosen mitigation / approver:
Rollback plan:
Recovery verification:
Follow-up owners:
```

## 17. Acceptance checklist

- [ ] Pod phase versus container waiting/termination state distinguished.
- [ ] Pending scheduling and initialization causes classified.
- [ ] Evicted Pods correlated with node pressure and eviction evidence.
- [ ] OOMKilled confirmed using termination reason and memory evidence.
- [ ] CrashLoopBackOff investigated using previous logs and exit code.
- [ ] QoS, requests, limits and node allocatable implications understood.
- [ ] Pending lab completed or marked not run.
- [ ] Optional isolated OOM lab completed or marked not run.
- [ ] CrashLoopBackOff lab completed or marked not run.
- [ ] Prometheus and customer SLI correlation reviewed.
- [ ] Multi-symptom incident tabletop and runbook completed.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

## 18. Cleanup

Delete only the isolated training namespace after preserving approved evidence:

```powershell
Confirm-Ch063Namespace
kubectl --context $lab -n ch063 get pods
```

Stop if the namespace contains unrelated resources. After review, delete only the dedicated namespace created in Lab 3. This also removes any still-unscheduled Pod.

```powershell
Confirm-Ch063Namespace
kubectl --context $lab delete namespace ch063 '--timeout=120s'
```

Do not remove production failed Pods, node logs or monitoring data as part of training cleanup.

**Status:** Draft — full runtime validation and independent review pending.

## 19. References

- [Kubernetes Pod Lifecycle](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)
- [Node-pressure Eviction](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/)
- [Pod Quality of Service Classes](https://kubernetes.io/docs/concepts/workloads/pods/pod-qos/)
- [Resource Management for Pods and Containers](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Assign Pods to Nodes](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/)
- [Debug Pods](https://kubernetes.io/docs/tasks/debug/debug-application/debug-pods/)
- [Configure Probes](https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/)
- [Event field selectors](https://kubernetes.io/docs/concepts/overview/working-with-objects/field-selectors/)
- [kubectl logs](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_logs/)
- [Resource quota admission](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [Volume binding](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [kube-state-metrics Pod metrics](https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/workload/pod-metrics.md)
- [kube-state-metrics Node metrics](https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/cluster/node-metrics.md)
- [PromQL functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)

---

[← Previous · 062](062-container-startup-and-image-pull-failures.md) · [Chapter index](../README.md) · [Next · Chapter 064 — Node, Network, DNS and Control Plane Failures →](064-node-network-dns-and-control-plane-failures.md)
