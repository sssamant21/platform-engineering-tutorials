# Chapter 046 — Node Architecture, Kubelet and Node Conditions

**Track:** Kubernetes Administration · **Part 10 — Node Operations and Troubleshooting**  
**Status:** Draft — documentation and offline checks complete, live validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators and platform engineers  
**Prerequisites:** Chapters 006–010, 016–025 and 041–045; kubectl and PowerShell 7.3+ with read access to Nodes, Pods, Events and node Leases. Metrics and host access are optional.

## 1. Production scenario

During an application incident, one worker node reports `NotReady`. Some Pods remain in `Running`, while replacements are Pending. The on-call engineer must determine whether the issue involves kubelet, container runtime, API connectivity, node resource pressure or the underlying VM. The investigation must avoid unnecessary evictions and preserve forensic evidence.

**Goal:** understand the node control loop and build a reliable node-health investigation workflow before performing node maintenance in Chapter 047.

### Learning objectives

1. Describe the worker node architecture and kubelet responsibilities.
2. Read Node status, conditions, capacity, allocatable resources and taints.
3. Interpret node heartbeats and `kube-node-lease` Lease objects.
4. Correlate Node conditions with Pod placement, events and application health.
5. Distinguish CPU saturation from memory, disk and PID pressure and their operational effects.
6. Identify kubelet, container runtime, CNI and cloud infrastructure failure domains.
7. Produce a node incident runbook with clear escalation and recovery criteria.

## 2. Worker node architecture

The scheduler selects an eligible node for an unassigned Pod and records the binding through the API server. The kubelet on that node reconciles the assigned Pod with its specification. A Pod can be bound successfully and still fail to start.

| Component | Responsibility | Evidence to inspect |
|---|---|---|
| Scheduler | Evaluate requests, placement constraints and available nodes | PodScheduled condition and FailedScheduling events |
| Kubelet | Coordinate Pod startup, volume setup, probes, status and heartbeats | Node conditions, Lease and kubelet logs |
| Container runtime | Implement the Container Runtime Interface (CRI), manage sandboxes, images and containers | Runtime version, sandbox and image events |
| Network implementation | Configure Pod networking, typically through CNI plugins invoked by the runtime | Sandbox events, IP allocation and node network agent health |
| Storage implementation | Coordinate attachment and node-side volume staging and publishing where required, often using CSI | Volume events, attachment state and driver health |
| Host and infrastructure | Supply compute, filesystems, connectivity and the kernel | VM checks, host metrics, disk space and inode availability |

The control plane observes these components through API objects. During a partition its last reported state may differ from what is still executing on the machine. Managed service operators may need provider diagnostics instead of host access.

## 3. Node conditions and meanings

The kubectl STATUS column is a summary. Inspect the actual Ready condition to distinguish False from Unknown. SchedulingDisabled reflects spec.unschedulable and is not a Node condition.

| Condition | Interpretation | First follow-up |
|---|---|---|
| Ready=True | The node reports readiness. It can still be cordoned, tainted or out of schedulable capacity. | Check placement and service health separately. |
| Ready=False | The node reports a health problem. | Inspect reason and message, runtime and network initialization. |
| Ready=Unknown | The control plane lacks timely health information. | Compare Lease renewals and peer nodes before inferring host failure. |
| MemoryPressure=True | Available memory crossed a configured pressure threshold. | Check memory.available, working sets, OOM and eviction events. |
| DiskPressure=True | Available bytes or inodes are low on a monitored filesystem. | Identify nodefs, imagefs or containerfs where supported. |
| PIDPressure=True | Available process IDs are low. | Inspect host process counts and PID limits. |
| NetworkUnavailable=True | Node networking is reported as incorrectly configured. | Inspect provider routes and network agents. This condition can be absent. |

Missing and Unknown are separate observations from False. There is no standard CPUPressure Node condition. CPU contention or throttling can affect latency even when Ready is True.

## 4. Lab prerequisites and safety

All seven labs are observational. Do not induce an outage, restart services, change taints, cordon, drain or delete anything. Use an authorized context and keep sensitive node addresses, provider identifiers, Pod details and logs in an approved evidence store. Use a healthy worker for practice and the synthetic incident in Lab 7 for failure analysis.

Use one PowerShell session. Compare the context and API endpoint with the intended cluster before entering the exact context name. Pin subsequent calls to that context and keep the kubeconfig unchanged throughout.

```powershell
kubectl config get-contexts
$ctx = Read-Host 'Exact approved context name'
if ([string]::IsNullOrWhiteSpace($ctx)) { throw 'Context required' }
function Invoke-Ch046Kubectl {
    & kubectl --context $ctx --request-timeout=30s @args
    if ($LASTEXITCODE -ne 0) { throw 'Review the API error. Missing evidence is not a healthy result.' }
}
Invoke-Ch046Kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}'
```

Stop on a mismatch. Confirm the scope of each permission. A named get and a collection list are different operations. Run individual blocks only where authorized.

```powershell
Invoke-Ch046Kubectl auth can-i list nodes
Invoke-Ch046Kubectl get nodes -o wide
$node = (Read-Host 'Affected node name from the inventory').Trim()
if ($node -cnotmatch '^[a-z0-9][a-z0-9.-]*$') { throw 'Enter one exact node name' }
Invoke-Ch046Kubectl auth can-i get "nodes/$node"
$initial = Invoke-Ch046Kubectl get node $node -o json | ConvertFrom-Json
$nodeUid = $initial.metadata.uid
if (!$nodeUid -or $initial.metadata.name -cne $node) { throw 'Check node identity' }
Get-Date -AsUTC -Format o
$nodeUid
```

Confirm the selected machine against the incident record, node pool and provider inventory. Do not infer a worker role from row order or a missing role label. If a permission check fails, mark that evidence unavailable and continue with independent authorized observations.

## 5. Lab 1 — Identify the machine and software

```powershell
function Get-Ch046Node {
    $currentNode = Invoke-Ch046Kubectl get node $node -o json | ConvertFrom-Json
    if (!$nodeUid -or $currentNode.metadata.deletionTimestamp -or $currentNode.metadata.uid -ne $nodeUid) {
        throw 'Node object changed. Start a separate timeline.'
    }
    return $currentNode
}
$info = (Get-Ch046Node).status.nodeInfo
$info | Select-Object operatingSystem,architecture,osImage,kernelVersion,kubeletVersion,containerRuntimeVersion,bootID
$initial.spec.providerID
$initial.metadata.labels.'topology.kubernetes.io/zone'
$initial.metadata.labels.'kubernetes.io/hostname'
Invoke-Ch046Kubectl version
```

Record the node UID, boot ID where available, zone, runtime and versions. The UID identifies the Kubernetes object. A changed boot ID suggests a reboot even when that object persists. Compare provider identity and infrastructure history as well, especially when a machine name is reused. Empty provider or topology fields are possible. Check version skew against the supported release policy during upgrades.

## 6. Lab 2 — Read conditions and placement restrictions

```powershell
$snapshot = Get-Ch046Node
$snapshot.status.conditions | Select-Object type,status,reason,lastHeartbeatTime,lastTransitionTime,message | Format-List
$snapshot.spec.unschedulable -eq $true
$snapshot.spec.taints | Select-Object key,value,effect,timeAdded
Invoke-Ch046Kubectl auth can-i list events --all-namespaces
Invoke-Ch046Kubectl get events -A --field-selector "involvedObject.uid=$nodeUid" --sort-by=.metadata.creationTimestamp
```

lastTransitionTime records a change in condition status. A fresh heartbeat does not reset that time when the status stays the same. A missing unschedulable flag normally means the node is not cordoned. That alone does not make a Pod eligible.

Expect the not-ready taint for Ready=False or unreachable for Ready=Unknown after controller reconciliation. Check the actual effect and matching tolerations. Pressure taints can independently restrict placement. Events are transient and may aggregate repeated observations. Sorting by creation time orders Event objects, not every occurrence. Inspect eventTime, series.lastObservedTime or lastTimestamp where populated. Keep an empty event history distinct from a failed query.

## 7. Lab 3 — Compare Lease renewals with Ready

This exercise requires a Node owner reference and a matching holder identity to attribute samples to one worker. If either is missing, record the association as unverified and consult platform evidence. A node normally has a Lease of the same name in kube-node-lease. By default the kubelet renews it about every ten seconds, independently of Node status updates. An unchanged Ready heartbeat during a short sample can be normal.

```powershell
Invoke-Ch046Kubectl auth can-i get "leases.coordination.k8s.io/$node" -n kube-node-lease
function Get-Ch046Heartbeat {
    $lease = Invoke-Ch046Kubectl -n kube-node-lease get lease $node -o json | ConvertFrom-Json
    $n = Get-Ch046Node
    $ready = @($n.status.conditions | Where-Object { $_.type -eq 'Ready' })
    if ($lease.metadata.deletionTimestamp -or $lease.spec.holderIdentity -cne $node -or
        $ready.Count -ne 1 -or !$lease.spec.renewTime -or !$lease.metadata.uid) {
        throw 'Missing Ready condition or Lease data'
    }
    $owners = @($lease.metadata.ownerReferences | Where-Object { $_.kind -eq 'Node' })
    if ($owners.Count -ne 1 -or $owners[0].uid -ne $nodeUid -or $owners[0].name -cne $node) { throw 'Cannot confirm Lease ownership' }
    [pscustomobject]@{
        ObservedUTC = [DateTimeOffset]::UtcNow
        NodeUID = $n.metadata.uid
        LeaseUID = $lease.metadata.uid
        RenewUTC = ([DateTimeOffset]$lease.spec.renewTime).ToUniversalTime()
        Ready = $ready[0].status
        Reason = $ready[0].reason
        Heartbeat = $ready[0].lastHeartbeatTime
        Transition = $ready[0].lastTransitionTime
    }
}
$first = Get-Ch046Heartbeat
Start-Sleep -Seconds 30
$second = Get-Ch046Heartbeat
$first, $second | Format-List
if ($first.LeaseUID -ne $second.LeaseUID) { throw 'Lease replaced. Rebaseline before comparing.' }
$advance = ($second.RenewUTC - $first.RenewUTC).TotalSeconds
"Renewal timestamp change in seconds = $advance"
if ($advance -lt 0) { throw 'Renewal went backwards. Check clocks and worker identity before using this sample.' }
```

| Observation | Interpretation |
|---|---|
| Positive change | A newer renewal reached the API. Check Ready and service health independently. |
| Zero change | No advance observed in this window. Verify the configured interval, repeat and compare peers. |
| Negative change | Investigate clock changes, identity and sample ordering. Do not calculate outage duration from this pair. |
| Missing, forbidden or timed-out response | No valid comparison. Record the error and use monitoring or provider evidence. |

The 30-second interval is a teaching sample, not a detection threshold. These two API reads are not atomic. Check time synchronization before estimating age. If authorized, compare a healthy worker in the same pool and one in a different zone. A broad interruption suggests a shared API, network or provider fault. A single stalled Lease with advancing peers narrows the search without proving that the kubelet crashed.

## 8. Lab 4 — Compare capacity, requests and usage

```powershell
$resources = (Get-Ch046Node).status
$resources.capacity
$resources.allocatable
Invoke-Ch046Kubectl auth can-i list pods --all-namespaces
Invoke-Ch046Kubectl describe node $node
```

Capacity is the node's reported total. Allocatable is its scheduling budget after configured reservations and applicable eviction headroom. In the Allocated resources section, requests and limits are derived from Pod specifications. Scheduling considers effective requests, including applicable init container and Pod overhead rules. Limits and observed consumption answer different questions.

**Worked example.** A worker has 8 logical CPUs of capacity, 7200m allocatable and 6500m in effective CPU requests. Only 700m remains for new requests. A Pod requesting 1000m does not fit on that snapshot even if CPU usage is only 2000m. Other constraints can exclude a Pod that fits the CPU budget.

Optional when the resource metrics API is available and authorized.

```powershell
Invoke-Ch046Kubectl top node $node
```

Record the measurement window and source. Missing metrics do not imply zero utilization. Inspect disk bytes and inodes, PID availability and eviction signals through approved node monitoring. CPU and memory readings alone cannot rule out those failures.

## 9. Lab 5 — Map assigned Pods and find replacements

First inventory assigned Pods. If you can only see one namespace, replace -A with -n followed by that namespace in the inventory command and document the narrower coverage.

```powershell
$assigned = Invoke-Ch046Kubectl get pods -A --field-selector "spec.nodeName=$node" -o json | ConvertFrom-Json
foreach ($pod in $assigned.items) {
    $controller = $pod.metadata.ownerReferences | Where-Object { $_.controller -eq $true }
    $condition = $pod.status.conditions | Where-Object { $_.type -eq 'Ready' }
    [pscustomobject]@{
        Namespace = $pod.metadata.namespace
        Pod = $pod.metadata.name
        UID = $pod.metadata.uid
        OwnerKind = $controller.kind
        OwnerName = $controller.name
        Phase = $pod.status.phase
        Ready = $condition.status
        Deleting = $pod.metadata.deletionTimestamp
        Restarts = ($pod.status.containerStatuses | Measure-Object -Property restartCount -Sum).Sum
    }
}
```

Blank values mean the field was unavailable. The restart sum covers regular container statuses only. Inspect init containers separately. A Deployment Pod normally points to a ReplicaSet, so follow that owner's reference before attributing impact to a Deployment. A Running phase can coexist with Ready=False or stale status.

**Find the replacements separately.** A Pod without spec.nodeName cannot appear in the assigned inventory. Select an affected namespace and a real workload selector from its controller specification. Check for other workloads sharing those labels.

```powershell
$ns = (Read-Host 'Affected namespace').Trim()
$selector = (Read-Host 'Workload label selector, for example app=orders').Trim()
if ($ns -cnotmatch '^[a-z0-9][a-z0-9-]*$' -or !$selector) { throw 'Review namespace and selector' }
Invoke-Ch046Kubectl -n $ns get pods -l $selector -o wide
$podName = (Read-Host 'Exact Pod name to investigate from this list').Trim()
if ($podName -cnotmatch '^[a-z0-9][a-z0-9.-]*$') { throw 'Review Pod name' }
$target = Invoke-Ch046Kubectl -n $ns get pod $podName -o json | ConvertFrom-Json
$target.metadata.ownerReferences | Select-Object kind,name,uid,controller
$target.spec.nodeName
$target.status.conditions | Select-Object type,status,reason,message | Format-List
$target.spec.tolerations | Select-Object key,operator,value,effect,tolerationSeconds
$target.spec.volumes | Where-Object { $_.persistentVolumeClaim } | ForEach-Object { $_.persistentVolumeClaim.claimName }
Invoke-Ch046Kubectl -n $ns get events --field-selector "involvedObject.uid=$($target.metadata.uid)" --sort-by=.metadata.creationTimestamp
```

If no replacement exists, investigate the owner's desired replica count, deletion state, admission events and controller behavior. An unassigned Pod with PodScheduled=False and FailedScheduling points toward placement. A scheduled Pending Pod may instead be waiting for a sandbox, image, volume or init container. Correlate Pod readiness with EndpointSlice membership, error rates and a representative application transaction.

## 10. Lab 6 — Narrow the fault domain

### Fault isolation decision table

| Symptom | Candidate fault domain | Additional evidence |
|---|---|---|
| Lease stale, Ready Unknown | Kubelet/API connectivity | Cloud instance/network, kubelet logs |
| Lease fresh, Ready False | Kubelet-reported node problem | Condition reason/message, runtime |
| Pods stuck ContainerCreating | Runtime/CNI/CSI/image pull | Pod events, CRI/CNI/CSI logs |
| DiskPressure True | Node storage | Filesystem usage, image/log growth |
| MemoryPressure True | Node memory | Working set, OOM/eviction events |
| PIDPressure True | Process exhaustion | PID usage, process count |
| All nodes affected | Control plane/network/provider | API server and infrastructure health |
| Only one app affected | Application or workload config | Probes, logs, dependencies |

**Optional host-level checks (authorized node access only):**

For an authorized Linux host with systemd and containerd, first match the machine to the provider ID. Use the actual incident window. Review logs locally and redact sensitive data. These commands run on the host, outside the PowerShell session.

```bash
sudo systemctl status kubelet --no-pager
sudo journalctl -u kubelet --since "30 minutes ago" --no-pager
sudo systemctl status containerd --no-pager
sudo journalctl -u containerd --since "30 minutes ago" --no-pager
df -h
df -i
free -h
```

Compare available memory with kubelet eviction signals. The output of free alone cannot reproduce the kubelet calculation. Not all clusters use `containerd`, systemd or SSH-accessible nodes. On EKS/AKS/GKE, use approved provider diagnostics, managed logging and node pool tools. Do not restart services as a first diagnostic action.

## 11. Lab 7 — Node incident tabletop and acceptance

**Synthetic incident.** At 14:00 UTC, worker-a reports Ready=True with a Lease renewal at 13:59:58. At 14:02 UTC, Ready is Unknown and the same Lease still shows 13:59:58. Two peers renewed at 14:01:57. The API shows a database Pod on worker-a as Running. Its storage attachment remains visible and the infrastructure team cannot yet confirm that the VM stopped. A separate stateless replacement has no assigned node. Its event reports insufficient CPU on two workers and an untolerated unreachable taint on the third. Customer write failures are rising.

Before reading the answer, identify what is known, what remains uncertain and which team should act first. Decide whether deleting the Node would make a new database writer safe.

### Worked response

1. Declare service impact using the write failures and timeline. The selected Lease did not advance over 120 seconds. Peer renewals make a cluster-wide heartbeat failure less likely. A network partition, node failure or kubelet failure remains possible.
2. Ask infrastructure to verify VM power, connectivity and host health. Ask the database and storage owners to verify quorum, current writer and attachment state in parallel. A stale Running phase cannot establish that the old writer is alive or stopped.
3. Resolve the stateless scheduling constraint independently. Check eligible capacity, effective requests and placement rules. Evaluate approved capacity expansion. Removing the unreachable taint would not make the worker healthy.
4. Do not force-delete the database Pod or delete the Node to infer shutdown. Before authorizing a replacement writer, obtain workload-specific evidence that the former writer cannot write, such as verified fencing, and follow the database failover and storage procedures. Fencing means isolating the previous writer from the resource it could still modify.
5. Verify one authoritative writer, replication health, successful writes, replacement readiness and stable error rates. Record unresolved evidence and who owns it. The scenario supplies no successful recovery observation, so recovery time remains unknown.

### Incident record

| Field | Minimum useful evidence |
|---|---|
| Scope | Cluster, node name and UID, provider identity, zone, UTC window |
| Health | Both Lease samples, Ready status and reason, pressure conditions and taints |
| Impact | Affected Pod UIDs, owners, storage dependencies and user-facing errors |
| Placement | PodScheduled result, scheduler event and capacity calculation |
| Decision | Leading hypothesis, competing explanation, next check, owner and safety constraint |
| Recovery | Actual service evidence or explicitly pending validation |

## 12. Scheduling, eviction and disruption protection

| Mechanism | What happens | Operational consequence |
|---|---|---|
| Cordon | Marks a node unschedulable for ordinary scheduler placement | Existing Pods stay. Some workloads, including DaemonSet Pods, can still be placed. |
| NoSchedule | Blocks new scheduler placements without a matching toleration | Does not evict existing Pods. PreferNoSchedule is a soft preference. |
| NoExecute | Can remove already bound Pods that lack a matching toleration or exceed its duration | Review the actual Pod tolerations and taint times. |
| Drain | Normally requests voluntary eviction through the Eviction API | A PodDisruptionBudget (PDB) can block an eviction. Ownership, flags and local storage matter. |
| Kubelet node-pressure eviction | The kubelet terminates selected Pods to reclaim resources | The kubelet does not honor PDBs for this mechanism. A container OOM kill is a different event. |
| Node loss or partition | The control plane may remove Pods after detection and toleration delays | A PDB cannot prevent involuntary failure. API deletion does not prove host processes stopped. |

Kubernetes normally adds 300-second NoExecute tolerations for not-ready and unreachable unless explicitly configured otherwise. DaemonSet Pods normally tolerate those two taints indefinitely. The 300 seconds are neither a recovery objective nor a guaranteed time to replacement. Detection, controller rate limits, workload ownership, storage and placement constraints all matter. Chapter 047 covers maintenance execution.

## 13. Production node-health runbook

### Detect

Monitor Node Ready state, Lease freshness, kubelet health, container runtime errors, filesystem capacity, memory pressure, PID pressure, Pod restarts, eviction events and unschedulable workloads.

### Triage

1. Identify affected node, node pool, zone, workloads and service impact.
2. Compare neighboring nodes and control-plane health.
3. Read conditions, taints, transition times and Lease renewals.
4. Correlate events, Pod failures and scheduling constraints.
5. Collect cloud VM/network/storage and kubelet/runtime evidence.
6. Decide whether a safe workload migration is possible.

### Recover

Choose a recovery path based on the verified fault domain. Possible actions include restoring API connectivity, recovering the runtime, resolving disk pressure, adding capacity or replacing a failed machine under change control. Respect workload disruption budgets and stateful storage safety. Avoid manual edits to kubelet configuration without a documented change plan.

### Validate

For a repaired or replacement worker, confirm healthy conditions and advancing Leases. Verify expected Pod placement, no continuing eviction/restart surge, recovered application transactions and stable monitoring. Record actual detection and recovery times.

## 14. Troubleshooting matrix

| Symptom | Likely cause | Next action |
|---|---|---|
| Node NotReady | Kubelet, CRI, network or OS issue | Conditions, Lease, provider metrics |
| Ready Unknown | Missed heartbeat | Lease, API reachability |
| DiskPressure | Node filesystem/image pressure | Disk usage, logs, GC, eviction |
| MemoryPressure | Low available memory | Memory metrics, OOM, requests |
| PIDPressure | PID exhaustion | Host process metrics |
| Pods Pending | Placement or post-binding startup issue | PodScheduled, nodeName and events |
| ImagePullBackOff | Registry/network/auth | Pod events and runtime logs |
| ContainerCreating | CNI/CSI/runtime | Pod events, node agents |
| Node healthy, app down | Application/dependency failure | Probes, traces, endpoints |

## 15. Cleanup

The core labs are read-only and create no Kubernetes resources. Remove any local incident evidence only according to your organization's retention policy. Do not delete Nodes, Leases, Pods or system DaemonSets as cleanup.

## 16. Acceptance checklist

- [ ] Node components and kubelet responsibilities explained.
- [ ] Node OS, runtime, kubelet and provider metadata inspected.
- [ ] Node conditions and taints interpreted.
- [ ] Two Lease samples compared with Ready and peer evidence.
- [ ] Capacity, allocatable, requests and usage distinguished.
- [ ] Assigned Pods and unassigned replacements investigated separately.
- [ ] Node fault domains classified without disruptive actions.
- [ ] Stateful and storage risks considered before recovery.
- [ ] Node incident report and validation evidence produced.
- [ ] Runtime lab validation and independent technical review completed before marking Lab Validated.

**Status:** Draft. Live testing and independent technical review remain pending.

## 17. References

- [Kubernetes Nodes](https://kubernetes.io/docs/concepts/architecture/nodes/)
- [Node Status](https://kubernetes.io/docs/reference/node/node-status/)
- [Kubelet](https://kubernetes.io/docs/reference/command-line-tools-reference/kubelet/)
- [Node-pressure Eviction](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/)
- [Taints and Tolerations](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/)
- [Resource Management](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Disruptions and PodDisruptionBudgets](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [StatefulSet force deletion risks](https://kubernetes.io/docs/tasks/run-application/force-delete-stateful-set-pod/)
- [Field selectors](https://kubernetes.io/docs/concepts/overview/working-with-objects/field-selectors/)
- [Version skew policy](https://kubernetes.io/releases/version-skew-policy/)
- [Lease API](https://kubernetes.io/docs/concepts/architecture/leases/)

---

[← Previous · 045](045-kubernetes-security-hardening-project.md) · [Chapter index](../README.md) · [Next · Chapter 047 — Cordon, Drain and Node Maintenance →](047-cordon-drain-and-node-maintenance.md)
