# Chapter 061 — Kubernetes Troubleshooting Methodology

**Track:** Kubernetes Administration · **Part 13 — Troubleshooting and Incident Response**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, incident commanders and platform engineers  
**Prerequisites:** Chapters 001–060; kubectl, Windows PowerShell; approved read-only cluster access; no production changes required

## 1. Production scenario

A customer-facing application is intermittently unavailable. Some Pods are Pending, others restart, and application p95 latency has increased. A recent Deployment occurred, one node reports pressure and the database has elevated connection wait times. Multiple plausible explanations exist; immediately deleting Pods or increasing limits risks obscuring evidence and making the incident worse.

**Goal:** use a systematic, evidence-driven investigation framework to identify the blast radius, isolate the failing layer, form and test hypotheses, mitigate safely and verify customer recovery.

### Learning objectives

1. Apply an incident-first, symptom-to-root-cause investigation sequence.
2. Separate customer impact from infrastructure symptoms.
3. Identify the failure domain: application, Pod, controller, scheduler, node, network, storage, cluster or external dependency.
4. Collect time-bounded evidence from metrics, logs, Events, traces and object status.
5. Distinguish observations, hypotheses, contributing factors and confirmed causes.
6. Select low-risk mitigations and preserve rollback paths.
7. Produce an incident timeline, acceptance criteria and blameless follow-up report.

## 2. Core troubleshooting framework

Start with one failing request path and one healthy comparison. Keep region, operation, traffic mix and time window as similar as possible. Change one dimension at a time, such as application revision or node. Use the differences to decide what to inspect next.

| Evidence | First branch | What would change your mind? |
|---|---|---|
| Desired replica has no Pod object | Controller and admission, Lab 3 | A matching Pod UID exists |
| Pod exists but has no node | Scheduling, Lab 4 | Node assignment appears |
| Node assigned but startup stalls | Init, image and storage, Labs 2 and 7 | Containers start and stay healthy |
| Running Pod receives no traffic | Readiness and routing, Lab 6 | Requests reach the intended backend |
| Requests arrive but complete slowly | Application and dependencies, Lab 8 | Delay occurs before the application receives the request |

Run independent investigations in parallel during severe incidents. Preserve enough evidence for attribution while an authorized responder mitigates immediate customer or data risk.

### The seven questions to answer first

1. **What is broken?** Error rate, latency, data integrity, unavailable functionality or delayed processing.
2. **Who is affected?** Service, tenant, region, cluster, namespace and request type.
3. **When did it start?** Precise timestamps, timezone and deployment/maintenance correlation.
4. **What changed?** Deployments, configuration, traffic, autoscaling, certificates, storage, network and upstream dependencies.
5. **Which layer is failing?** Application, Pod, scheduler, node, networking, storage, control plane or dependency.
6. **What evidence supports the hypothesis?** Independent metrics, logs, Events, traces and reproduction.
7. **How will recovery be verified?** Customer SLIs, Ready endpoints, successful transactions, queue recovery and data consistency.

**Rule:** do not infer root cause from a single Warning Event, high CPU sample or recent deployment alone.

## 3. Safety, permissions and evidence preservation

All commands in this chapter are observational. Use one PowerShell session and an approved namespace. Production changes require incident authority, a rollback plan and review of stateful dependencies. Verify the displayed context against the cluster inventory before continuing.

```powershell
$ctx = kubectl config current-context
if ($LASTEXITCODE -ne 0 -or !$ctx) { throw "Missing context" }
$ctx
$ns = 'REPLACE_WITH_NAMESPACE'
[DateTime]::UtcNow.ToString('o')
```

```powershell
kubectl --context $ctx version
kubectl --context $ctx auth can-i list pods -n $ns
kubectl --context $ctx auth can-i get pods -n $ns
kubectl --context $ctx auth can-i get pods '--subresource=log' -n $ns
kubectl --context $ctx auth can-i list events -n $ns
kubectl --context $ctx auth can-i list endpointslices.discovery.k8s.io -n $ns
```

Controller, storage, Node, health endpoint and metrics permissions are separate. Skip denied steps, record the evidence gap and request scoped assistance. A failed query cannot establish that the resource is missing.

Use this helper for named resources. It keeps the context explicit and stops on failed reads. Keep returned objects local because their specifications can contain sensitive values.

```powershell
function Get-Ch061Object {
    param([string]$Kind, [string]$Name, [string]$Namespace)
    if (!$Kind -or !$Name) { throw "Supply a resource type and name" }
    $query = @('get', $Kind, $Name, '-o', 'json')
    if ($Namespace) { $query += @('-n', $Namespace) }
    $raw = kubectl --context $ctx '--request-timeout=15s' @query
    if ($LASTEXITCODE -ne 0) { throw "Cannot read $Kind/$Name" }
    $raw | ConvertFrom-Json
}
```

### Preserve before changing

- Pod identity, owner, node, zone, restart count and previous termination reason.
- Current and previous container logs (with sensitive content redacted).
- Pod/Node Events, Deployment revision and ReplicaSet changes.
- CPU/memory, saturation, latency and error-rate trends.
- Service endpoints, DNS, network policy and storage status.
- Database/queue/cache state and quorum when relevant.
- Current alert state and customer-facing SLIs.

Do not copy Secrets, tokens, raw patient information or other sensitive application data into tickets. Avoid force deleting stateful Pods or restarting databases before assessing quorum and durability.

## 4. Lab 1 — Establish incident scope and baseline

```powershell
[DateTime]::UtcNow.ToString('o')
kubectl --context $ctx -n $ns get pods -o wide
kubectl --context $ctx -n $ns get 'deployments,replicasets,statefulsets,daemonsets'
kubectl --context $ctx '--request-timeout=10s' get --raw /readyz
```

Record the UTC interval, request count, error count and latency distribution. Compare with a healthy interval and the same operation in another failure domain. Extend the investigation to other authorized namespaces or nodes only when evidence supports it. A healthy API readiness response concerns the answering API server. Use an independent client or gateway signal for customer availability.

### Scope matrix

| Scope | Likely first checks |
|---|---|
| One container | Logs, exit code, probes, limits |
| One Pod | Node placement, volumes, events |
| One Deployment | Rollout, image, ConfigMap/Secret references |
| One node | Conditions, kubelet, runtime, disk/memory |
| One zone | Node pool, storage affinity, subnet, load balancer |
| One namespace | Quota, RBAC, policy, network policy |
| Cluster-wide | API, DNS, CNI, storage controller, capacity |
| Cross-cluster | Upstream service, identity, DNS, cloud service |

## 5. Lab 2 — Classify Pod and workload failure

Select one affected Pod. Record its UID and controller before collecting logs. A replacement can reuse a name, while a container restart can occur under the same Pod UID.

```powershell
$pod = 'REPLACE_WITH_POD'
$p = Get-Ch061Object pod $pod $ns
$podUid = $p.metadata.uid
if (!$podUid) { throw "Missing Pod UID" }
$p.metadata | Select-Object -Property @('name', 'uid', 'creationTimestamp', 'deletionTimestamp')
$p.metadata.ownerReferences | Where-Object { $_.controller } | Select-Object -Property @('kind', 'name', 'uid')
$p.spec.nodeName
$p.status | Select-Object -Property @('phase', 'reason', 'startTime')
$p.status.conditions | Select-Object -Property @('type', 'status', 'reason', 'lastTransitionTime')
$p.status.initContainerStatuses | Select-Object -Property @('name', 'ready', 'restartCount', 'state')
$p.status.containerStatuses | Select-Object -Property @('name', 'ready', 'restartCount', 'state')
kubectl --context $ctx -n $ns get events --field-selector "involvedObject.uid=$podUid"
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
```

For an incident timeline, use the timestamp precedence and UID checks in [Chapter 056](056-kubernetes-metrics-logs-and-events.md). Event retention is limited and repeated reports may be aggregated.

### Choose the next investigation

| Observation | First investigation |
|---|---|
| Pending, no node assigned | PodScheduled condition, scheduling gates and FailedScheduling details |
| Pending, node assigned | Sandbox network, volumes, init containers and image pulls |
| ImagePullBackOff | Registry access, image reference, credentials and network |
| CreateContainerConfigError | Missing ConfigMap or Secret reference, invalid key |
| CrashLoopBackOff | Previous termination, startup or liveness probe failures, application logs |
| OOMKilled | Memory limit, historical usage and node-level OOM evidence |
| Running but unready | Readiness checks, readiness gates and dependencies |
| Deletion timestamp persists | Grace period, shutdown hook, unreachable node and finalizers |
| Completed unexpectedly | Compare exit status with Job or long-running workload intent |

Pending and Running are Pod phases. CrashLoopBackOff and ImagePullBackOff describe container waiting reasons. Terminating is a display status. A failed readiness probe alone does not restart a container. Startup and liveness failures can trigger a restart after their configured thresholds.

### Inspect one container

Select the affected regular container. For a failing init container use `initContainerStatuses` in both lookups. If the container has never started, prioritize Events and waiting reasons.

```powershell
$container = 'REPLACE_WITH_CONTAINER'
$c = $p.status.containerStatuses | Where-Object { $_.name -eq $container }
if (!$c) { throw "Check container type and startup state" }
$c | Select-Object -Property @('name', 'imageID', 'restartCount')
$c.lastState.terminated | Select-Object -Property @('reason', 'exitCode', 'signal', 'startedAt', 'finishedAt')
if ($c.lastState.terminated -and !$c.lastState.terminated.containerID) {
    Write-Warning "Previous runtime ID missing. Preserve termination status and record the log gap."
} elseif ($c.lastState.terminated) {
    kubectl --context $ctx -n $ns logs $pod -c $container --previous --timestamps '--tail=100' '--limit-bytes=32768'
    if ($LASTEXITCODE -ne 0) { Write-Warning "Log unavailable. Record the gap." }
}
if ($c.containerID -and !$c.state.waiting) {
    kubectl --context $ctx -n $ns logs $pod -c $container '--since=30m' --timestamps '--tail=200' '--limit-bytes=65536'
    if ($LASTEXITCODE -ne 0) { Write-Warning "Log unavailable. Record the gap." }
} else {
    Write-Warning "No identifiable current runtime. Keep previous logs separate from current evidence."
}
$again = Get-Ch061Object pod $pod $ns
$current = $again.status.containerStatuses | Where-Object { $_.name -eq $container }
if ($again.metadata.uid -ne $podUid -or !$current -or $current.restartCount -ne $c.restartCount -or
    $current.containerID -cne $c.containerID -or
    $current.lastState.terminated.containerID -cne $c.lastState.terminated.containerID) {
    throw "Identity or restart count changed. Recheck attribution."
}
```

Previous logs depend on retention. A missing log does not establish a clean exit. Exit 137 alone cannot establish an OOM. A node-pressure eviction terminates the Pod, whereas a container OOM can leave the Pod running after a restart.

## 6. Lab 3 — Analyze rollout and controller behavior

For a Deployment, verify both controller references. A name prefix cannot establish ownership. Skip this block for Jobs and StatefulSets and inspect their actual controller instead.

```powershell
$owner = $p.metadata.ownerReferences | Where-Object { $_.controller }
if ($owner.kind -ne 'ReplicaSet') { throw "Follow the actual Pod controller" }
$rs = Get-Ch061Object replicaset $owner.name $ns
if ($rs.metadata.uid -ne $owner.uid) { throw "ReplicaSet changed" }
$parent = $rs.metadata.ownerReferences | Where-Object { $_.controller }
if ($parent.kind -ne 'Deployment') { throw "Check ReplicaSet ownership" }
$deploy = Get-Ch061Object deployment $parent.name $ns
if ($deploy.metadata.uid -ne $parent.uid) { throw "Deployment changed" }
$rs.metadata.annotations.'deployment.kubernetes.io/revision'
$deploy.metadata.generation
$deploy.spec.replicas
$deploy.status | Select-Object -Property @('observedGeneration', 'updatedReplicas', 'readyReplicas', 'availableReplicas')
$deploy.status.conditions | Select-Object -Property @('type', 'status', 'reason', 'lastUpdateTime')
kubectl --context $ctx -n $ns rollout history "deployment/$($parent.name)"
kubectl --context $ctx -n $ns get events --field-selector "involvedObject.uid=$($rs.metadata.uid)"
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
```

If observed generation trails the desired generation, the controller has not yet reported on the latest change. Compare Ready and Available with `minReadySeconds`. Check image digests and deployment records to establish timing. When no Pod exists, start from the known Deployment, identify its ReplicaSets by owner UID and inspect FailedCreate Events on the affected ReplicaSet. A quota rejection can prevent creation entirely.

### Rollback decision gate

A rollback may be appropriate when evidence strongly links a recent revision to failure, the previous revision is known healthy, and database schema or API compatibility permits reversal. **Do not automatically rollback** if data migrations or irreversible side effects have occurred.

A Deployment rollback restores the Pod template. It cannot undo a database migration or restore external configuration changed under an unchanged reference. Document the proposed change, approver, expected effect and verification plan.

## 7. Lab 4 — Investigate scheduling and capacity

```powershell
kubectl --context $ctx -n $ns get pods '--field-selector=status.phase=Pending' -o wide
kubectl --context $ctx -n $ns get resourcequota
kubectl --context $ctx -n $ns get pvc
kubectl --context $ctx get nodes -L topology.kubernetes.io/zone
```

Inspect each affected UID separately. Scheduler decisions depend on effective Pod requests, existing reservations and placement rules. A Pod requesting 1500m CPU cannot fit if each of three otherwise eligible nodes has only 1000m uncommitted. Their combined 3000m cannot be pooled for a single Pod. Recent utilization from `kubectl top` answers a different question.

### Scheduling hypothesis worksheet

| Hypothesis | Supporting evidence | Next check |
|---|---|---|
| CPU shortage | FailedScheduling reports insufficient CPU | Compare effective requests with uncommitted allocatable on each eligible node |
| Untolerated taint | Event identifies a blocking taint | Match key, value, effect and toleration operator |
| Zone constraint | Hard spread or affinity rejection | Recompute eligible domains and skew using Chapter 054 |
| PV topology conflict | Bound volume node affinity conflict | Compare volume requirements with eligible node labels |
| Admission denied | ReplicaSet FailedCreate with quota message | Check quota at creation time and the requested change |
| Autoscaling blocked | Provisioning errors | Check pool limits, subnet addresses and compatible node types |

## 8. Lab 5 — Investigate node health and resource pressure

Use the assigned node from Lab 2. If no node has been assigned, stay with the scheduling branch. Node reads may require the platform owner.

```powershell
$nodeName = $p.spec.nodeName
if (!$nodeName) { throw "Pod has no assigned node" }
$node = Get-Ch061Object node $nodeName
$node.metadata.labels.'topology.kubernetes.io/zone'
$node.status.conditions | Select-Object -Property @('type', 'status', 'reason', 'lastTransitionTime')
$node.status.allocatable
kubectl --context $ctx top node $nodeName
kubectl --context $ctx -n $ns get pods -o wide --field-selector "spec.nodeName=$nodeName"
```

Compare the affected node with a healthy peer. Namespace-scoped results omit other tenants. Request platform-level reservation and eviction evidence before drawing conclusions about the entire node. A pressure condition observed now may have begun after the customer symptoms.

### Node-level investigation branches

- **Memory:** node pressure, container OOM, working set, eviction threshold.
- **CPU:** utilization, throttling, noisy neighbors, requests/limits.
- **Storage:** disk/inode pressure, image garbage collection, PV I/O.
- **Runtime:** containerd/CRI health and image unpack failures.
- **Kubelet:** registration, certificate, status updates, probe failures.
- **Network:** CNI readiness, packet drops, conntrack, DNS.

Managed nodes may require approved cloud logging/SSM/diagnostics; do not assume SSH or privileged node access.

## 9. Lab 6 — Investigate Services, DNS and network path

Start from a normal selector-backed Service. For ExternalName or a Service without selectors, establish how DNS or an external controller supplies the destination.

```powershell
$service = 'REPLACE_WITH_SERVICE'
$svc = Get-Ch061Object service $service $ns
$svc.spec | Select-Object -Property @('type', 'selector', 'publishNotReadyAddresses', 'internalTrafficPolicy')
$svc.spec.ports | Select-Object -Property @('name', 'port', 'targetPort', 'protocol')
$raw = kubectl --context $ctx -n $ns get endpointslices -l "kubernetes.io/service-name=$service" -o json
if ($LASTEXITCODE -ne 0) { throw "EndpointSlice query failed" }
$slices = ($raw | ConvertFrom-Json).items
foreach ($slice in $slices) {
    $slice.ports | Select-Object -Property @('name', 'port', 'protocol')
    foreach ($ep in $slice.endpoints) {
        [pscustomobject]@{
            Slice = $slice.metadata.name
            TargetUID = $ep.targetRef.uid
            Ready = $ep.conditions.ready
            Serving = $ep.conditions.serving
            Terminating = $ep.conditions.terminating
        }
    }
}
kubectl --context $ctx -n $ns get 'ingress,networkpolicies'
```

Compare the Pod UID with endpoint target references. Deduplicate across slices and address families when counting Pods. A missing target reference requires separate validation. Inspect readiness on individual endpoints. A blank readiness field is unspecified and normally interpreted as ready by consumers. With `publishNotReadyAddresses`, the ready flag can be true for an unready Pod. During termination check serving and terminating together. A proxy may use terminating, serving endpoints when all available endpoints are terminating.

### Layered network checklist

1. Does the application listen on the expected port and address?
2. Is the Pod Ready and included in EndpointSlices?
3. Does Service selector match Pod labels?
4. Are `port` and `targetPort` correct?
5. Is cluster DNS resolution working?
6. Are NetworkPolicies/CNI rules blocking traffic?
7. Is ingress/LB routing healthy and are backends registered?
8. Are TLS, certificates and external dependencies valid?

Use existing approved observations from the affected client's network location. Compare name resolution, Service connectivity and direct backend health. A successful DNS answer establishes only resolution. If isolation applies, the source egress and destination ingress policies must both allow the flow. Verify CNI enforcement. A policy listing alone cannot prove packet delivery.

## 10. Lab 7 — Investigate storage and stateful dependencies

```powershell
$p.spec.volumes | Where-Object { $_.persistentVolumeClaim } |
    ForEach-Object { $_.persistentVolumeClaim.claimName }
$claim = 'REPLACE_WITH_AFFECTED_CLAIM'
$pvc = Get-Ch061Object pvc $claim $ns
$pvc.status.phase
$pvc.spec | Select-Object -Property @('storageClassName', 'volumeName', 'accessModes')
kubectl --context $ctx -n $ns get events --field-selector "involvedObject.uid=$($pvc.metadata.uid)"
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
if ($pvc.spec.storageClassName) {
    $class = Get-Ch061Object storageclass $pvc.spec.storageClassName
    $class | Select-Object -Property @('provisioner', 'volumeBindingMode', 'allowedTopologies')
}
if ($pvc.spec.volumeName) {
    $pv = Get-Ch061Object pv $pvc.spec.volumeName
    $ref = $pv.spec.claimRef
    $fresh = Get-Ch061Object pvc $claim $ns
    if (!$pvc.metadata.uid -or $pvc.metadata.deletionTimestamp -or $pv.metadata.deletionTimestamp -or
        $fresh.metadata.uid -ne $pvc.metadata.uid -or $fresh.metadata.deletionTimestamp -or
        $fresh.spec.volumeName -ne $pv.metadata.name -or $fresh.status.phase -ne 'Bound' -or
        $pv.status.phase -ne 'Bound' -or $ref.uid -ne $pvc.metadata.uid -or
        $ref.namespace -ne $ns -or $ref.name -ne $claim) {
        throw "Binding incomplete or changed. Recheck the PVC and PV before attribution."
    }
    $pv.spec.nodeAffinity | ConvertTo-Json -Depth 10
}
```

A Pending claim with `WaitForFirstConsumer` can be expected until a consumer can be scheduled. A volume name can be preselected before binding finishes. Check both Bound phases and match the PV claim reference to the current PVC UID before attributing its topology. If either object is terminating, investigate the release sequence separately. For a bound claim, inspect Pod mount and attachment Events. Binding alone establishes neither a successful mount nor healthy database I/O.

### DBRE safety gates

- Check database quorum and replication before Pod or node maintenance.
- Distinguish zonal PV unavailability from a database corruption problem.
- Confirm backup/restore and recovery ownership.
- Do not force delete a stateful Pod to resolve a storage attachment conflict without verifying the old process is stopped.
- Assess write consistency, RPO and RTO before failover.

## 11. Lab 8 — Correlate metrics, logs, Events and traces

```powershell
[DateTime]::UtcNow.ToString('o')
kubectl --context $ctx -n $ns top pod $pod --containers
kubectl --context $ctx -n $ns get events --field-selector "involvedObject.uid=$podUid"
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
```

Use the original observation window and verify that the Pod name still maps to the recorded UID. If it has changed, query retained telemetry for the original instance. Check target coverage and timestamp alignment before interpreting an apparent reduction in resource use.

Use approved Prometheus/Grafana and OpenTelemetry dashboards to compare:

- Customer request rate, error ratio and p95/p99 latency.
- CPU throttling, memory working set and restarts.
- Desired/Ready replicas and scheduling failures.
- Trace critical-path spans and dependency timing.
- Database lock waits, connection pool waits, queue backlog or cache latency.
- Deployment revisions and change annotations.

### Example incident timeline

| UTC | Observation | Hypothesis | Next validation |
|---|---|---|---|
| 14:00 | New rollout starts | Regression | Compare revisions |
| 14:02 | Readiness failures rise | Dependency not ready | Probe and app logs |
| 14:03 | p95 latency increases | Downstream saturation | Trace critical path |
| 14:04 | DB pool wait rises | Connection pool exhausted | DB sessions/pool metrics |
| 14:05 | Pending replacement Pods | Capacity shortage | Scheduler Events |

**Expected:** separate temporal correlation from proven causation and record contradictory evidence.

## 12. Lab 9 — Controlled troubleshooting tabletop

**Scenario:** a production API has 8% HTTP 5xx errors, one Pod in CrashLoopBackOff, two Pending replicas, high node memory pressure and elevated PostgreSQL pool wait times.

### Required exercise

1. Declare incident severity from customer SLIs.
2. Identify scope, recent changes and available healthy capacity.
3. Preserve failing Pod's previous logs and restart reason.
4. Inspect scheduling Events for Pending replicas.
5. Assess node pressure and whether autoscaling can restore capacity.
6. Correlate DB connection pool wait with actual DB query time.
7. Decide whether rollback, capacity increase, traffic shaping or DB remediation is lowest risk.
8. Specify approval and rollback for the selected mitigation.
9. Verify error rate, p95, Ready endpoints and database health.
10. Produce a blameless incident timeline and action register.

### Worked decision

Assume the following **synthetic** five-minute observations. Decide on a mitigation before reading the answer.

| Evidence | Observation |
|---|---|
| Revision 41 | 20 failures among 10,000 requests |
| Revision 42 | 1,580 failures among 10,000 comparable requests across two zones |
| Restarting Pod | Revision 42 exits with a configuration error. No OOM termination is recorded. |
| Pending Pods | Both unassigned. Scheduler reports insufficient CPU. |
| Node pressure | First observed after the error spike on one node |
| PostgreSQL | Pool checkout has slowed. Server execution time is near baseline. |

**Interpretation.** The combined failure fraction is 1,600 / 20,000 = 8%. Revision 41 has 0.2% failures and revision 42 has 15.8%. The revision difference is the strongest lead. One crash log cannot explain every error. Compare failing request traces and effective configuration across both revisions. The CPU shortage limits recovery capacity. Pool waiting can amplify latency even with stable query time.

**Decision.** Hold the rollout under the incident plan. If revision 41 has verified headroom, shift traffic back in a small approved step using existing routing controls. If capacity is insufficient, restore schedulable capacity or reduce noncritical load first. Confirm schema and configuration compatibility before reversing the template. Record the original traffic weights and reverse the step if healthy endpoints fall, request failures increase or data safety changes. Assign the application owner to the revision comparison and the platform owner to the placement issue.

**Verify.** For this exercise require two consecutive five-minute windows below 0.5% errors and p95 below 500 ms, with representative traffic, expected endpoints, stable replication and no new restarts. At 20,000 requests, 99 failures pass the strict error threshold and 100 fail. No traffic or missing telemetry leaves recovery unverified. Replace these example thresholds with the service's agreed criteria.

## 13. Root cause and hypothesis discipline

Use the following classifications:

- **Observation:** directly measured, e.g. `FailedScheduling` reports insufficient CPU.
- **Hypothesis:** plausible explanation requiring tests, e.g. autoscaler quota prevented new nodes.
- **Contributing factor:** worsened the incident, e.g. insufficient zone headroom.
- **Root cause:** supported causal mechanism that explains the failure.
- **Unknown:** missing evidence, e.g. exporter outage removed node metrics.

Avoid treating a restart, high CPU or an Event reason as a complete RCA. Distinguish primary trigger from latent design weaknesses and monitoring gaps.

## 14. Production incident command workflow

### Detect and triage

1. Confirm service/customer impact and start an incident timeline.
2. Identify incident commander, technical leads and communications owner.
3. Freeze unrelated changes when warranted.
4. Assess data integrity, quorum and safety risks.

### Diagnose

1. Work from broad scope to the narrowest failing layer.
2. Collect bounded, timestamped evidence.
3. Rank hypotheses by explanatory power and testability.
4. Avoid simultaneous uncontrolled changes.

### Mitigate and recover

1. Select a low-risk, reversible action with an explicit owner.
2. Capture before/after SLIs and health.
3. Verify traffic, readiness, dependency state and data consistency.
4. Monitor for recurrence and residual risk.

### Close and prevent

1. Document timeline, customer impact and contributing factors.
2. Record what evidence was missing and why.
3. Assign remediation actions with measurable acceptance.
4. Update runbooks, alerts, capacity and resilience tests.

## 15. Common troubleshooting mistakes

| Mistake | Why it is harmful | Better approach |
|---|---|---|
| Restarting Pods first | Destroys transient evidence | Collect status and previous logs |
| Force deleting stateful Pods | Risks split-brain/data loss | Check quorum and fencing |
| Treating Running as healthy | Readiness can still fail | Check probes and endpoints |
| Treating `kubectl top` as history | Only recent metrics | Use Prometheus time series |
| Assuming Event equals root cause | Event may be consequence | Correlate multiple signals |
| Ignoring timezones | Breaks incident chronology | Normalize timestamps |
| Changing multiple variables | Obscures causality | One controlled change at a time |
| Ignoring monitoring gaps | Creates false healthy signals | Check target coverage |
| Scaling without capacity checks | Can worsen resource pressure | Check allocatable/quotas |
| Declaring recovery from Pod Ready | Customer SLI may still fail | Verify request success and latency |

## 16. Evidence collection template

```text
Incident ID:
Date/time window (UTC):
Cluster / context:
Environment / region / zones:
Namespace / service:
Incident commander / owners:
Customer-facing SLIs:
Blast radius:
Recent changes:
Pod/Deployment/Node status:
Events:
Logs (current and previous):
Metrics / dashboards:
Trace IDs and dependency findings:
Storage/database state:
Confirmed facts:
Hypotheses:
Contradictory evidence:
Chosen mitigation / approver:
Rollback plan:
Recovery verification:
Root cause confidence:
Follow-up actions and owners:
```

## 17. Acceptance checklist

- [ ] Customer impact and investigation window established.
- [ ] Scope classified by Pod, node, namespace, zone or cluster.
- [ ] Read-only baseline evidence collected before mutation.
- [ ] Pod status, restart reasons, probes and logs reviewed.
- [ ] Rollout and controller state examined.
- [ ] Scheduling and node-pressure hypotheses tested.
- [ ] Service, DNS, CNI and ingress path assessed.
- [ ] Storage and stateful quorum risks assessed.
- [ ] Metrics, logs, Events and traces correlated.
- [ ] Competing hypotheses and contradictory evidence recorded.
- [ ] Mitigation approval, rollback and recovery SLIs defined.
- [ ] Blameless incident report and follow-up actions completed.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft — full runtime validation and independent review pending.

## 18. References

- [Kubernetes Troubleshooting](https://kubernetes.io/docs/tasks/debug/)
- [Debug Pods](https://kubernetes.io/docs/tasks/debug/debug-application/debug-pods/)
- [Debug Services](https://kubernetes.io/docs/tasks/debug/debug-application/debug-service/)
- [Debug Cluster](https://kubernetes.io/docs/tasks/debug/debug-cluster/)
- [Kubernetes Observability](https://kubernetes.io/docs/concepts/cluster-administration/observability/)
- [Resource Metrics Pipeline](https://kubernetes.io/docs/tasks/debug/debug-cluster/resource-metrics-pipeline/)
- [Pod Lifecycle](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)
- [Node-pressure Eviction](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/)
- [Field selectors](https://kubernetes.io/docs/concepts/overview/working-with-objects/field-selectors/)
- [kubectl logs](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_logs/)
- [EndpointSlice conditions](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Resource quotas](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [Deployment revisions and rollback](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Volume binding modes](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [Resource requests and limits](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Authorization checks](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [Network policies](https://kubernetes.io/docs/concepts/services-networking/network-policies/)

---

[← Previous · 060](060-production-observability-and-alerting-project.md) · [Chapter index](../README.md) · [Next · Chapter 062 — Container Startup and Image Pull Failures →](062-container-startup-and-image-pull-failures.md)
