# Chapter 065 — Production Incident Investigation Project

**Track:** Kubernetes Administration · **Part 13 — Troubleshooting and Incident Response (final capstone)**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, platform engineers, incident commanders and on-call responders  
**Prerequisites:** Chapters 061–064. The tabletop needs no cluster. Optional diagnostics use kubectl and Windows PowerShell with approved read access. Lab 10 requires a disposable staging cluster.

## 1. Capstone mission

A customer-facing API on Kubernetes has 12% HTTP 5xx errors and p95 latency has risen from 250 ms to 5 seconds. During the same 20-minute window:

- A rollout changed the application image and environment configuration.
- Two replacement Pods are Pending.
- One container reports `ImagePullBackOff`.
- One worker repeatedly exits and enters `CrashLoopBackOff`.
- A node reports MemoryPressure and another is NotReady.
- Some application requests report DNS timeouts.
- PostgreSQL connection pool wait time increases.
- The API server is slower than normal for some clients.

**Your mission:** act as the incident response team, establish impact, preserve evidence, separate concurrent failure domains, select safe mitigations, verify customer recovery and produce a defensible blameless incident report.

Work through the synthetic case before reading the worked decisions. Label every finding as observed, inferred or unknown. Use live evidence separately if available.

## 2. Learning objectives and required deliverables

By the end of this capstone, the learner should be able to:

1. Run an incident bridge with explicit technical and communications roles.
2. Scope impact using customer SLIs, cluster topology and workload health.
3. Classify image pull, startup, scheduling, eviction, OOM, network and control-plane symptoms.
4. Build a timestamped evidence timeline from Events, logs, metrics and traces.
5. Test competing hypotheses and identify contradictory evidence.
6. Apply approved, low-blast-radius mitigations with rollback plans.
7. Verify recovery at the application, infrastructure and dependency layers.
8. Write a blameless RCA and preventive action plan.

### Required artifacts

- Incident declaration and severity worksheet.
- Cluster and application baseline snapshot.
- Failure-domain matrix and hypothesis register.
- Time-correlated evidence table.
- Remediation decision and rollback record.
- Recovery verification report.
- Blameless RCA and action tracker.
- Final acceptance sign-off.

## 3. Reference architecture

Trace one request and one attempted replacement separately. A dependency can delay a request while a different problem prevents Kubernetes from replacing lost capacity.

| Path | Evidence | Decision |
|---|---|---|
| Client → gateway → API replica | HTTP outcomes by route, revision and zone | Which traffic needs protection? |
| API → application connection pool → PostgreSQL | Checkout duration, open connections, query and lock waits | Where does the request wait? |
| Deployment → ReplicaSet → Pod → assigned node | Owner UIDs, scheduler conditions and runtime Events | Which step prevents recovery? |
| Client → resolver → Service or upstream | Lookup outcome, endpoint identity and connection result | Does the failure precede connection setup? |
| Operator → Kubernetes API | Verb, resource, response code and server duration | Is the control plane limiting response actions? |

Capture application metrics, structured logs, traces and Kubernetes Events against a shared UTC interval. Keep restricted evidence in the approved incident system.

## 4. Safety gates and operational boundaries

**Production commands in this chapter are read-only by default.** The learner must not force delete Pods, restart CoreDNS, change CNI, drain nodes, alter database replicas, disable admission webhooks or apply blanket resource increases without an approved change and rollback.

Before optional staging experiments:

- Confirm the cluster context, namespace, owner and isolation boundary.
- Use an approved test namespace with resource quota and clear cleanup ownership.
- Avoid live customer traffic, production credentials and sensitive data.
- Define abort conditions: unintended cross-namespace impact, resource pressure or loss of telemetry.
- Preserve healthy workload capacity and stateful quorum.
- Ensure incident communications and change authority are documented.

For optional observations, keep one read-only PowerShell session and use a separate window for Lab 10. Confirm the context before continuing.

```powershell
$ctx = kubectl config current-context
if ($LASTEXITCODE -ne 0 -or !$ctx) { throw "Missing context" }
$ctx
$ns = 'REPLACE_WITH_NAMESPACE'
$deployment = 'REPLACE_WITH_DEPLOYMENT'
$svc = 'REPLACE_WITH_SERVICE'
[DateTime]::UtcNow.ToString('o')
```

```powershell
kubectl --context $ctx auth can-i get pods -n $ns
kubectl --context $ctx auth can-i list pods -n $ns
kubectl --context $ctx auth can-i get pods '--subresource=log' -n $ns
kubectl --context $ctx auth can-i list events -n $ns
function Get-Ch065Object {
    param([string]$Kind, [string]$Name, [string]$Namespace)
    if (!$Kind -or !$Name) { throw "Missing resource identity" }
    $query = @('get', $Kind, $Name, '-o', 'json')
    if ($Namespace) { $query += @('-n', $Namespace) }
    $raw = kubectl --context $ctx '--request-timeout=10s' @query
    if ($LASTEXITCODE -ne 0) { throw "Cannot read $Kind/$Name" }
    $raw | ConvertFrom-Json
}
```

Skip denied checks and request scoped help for cluster-level evidence. Keep raw objects local. Redact identifiers, credentials and sensitive messages before sharing excerpts.

## 5. Lab 1 — Declare the incident and establish customer impact

### Incident intake

Record:

```text
Incident ID:
Start time (UTC):
Incident commander:
Technical lead:
Communications owner:
Affected service / cluster / region:
Customer-facing error ratio:
p95 / p99 latency:
Request volume:
Estimated blast radius:
Data integrity risk:
Current severity and rationale:
Next update time:
```

Use approved application dashboards to establish baseline request rate, HTTP 5xx ratio and latency. If the metrics backend is degraded, use load-balancer logs, application logs or synthetic checks as independent evidence.

### Case evidence A — customer impact

The gateway attributed each completed request once during 14:00–14:20 UTC. The same operation was served by two revisions. The prior comparable window had 0.2% errors. The incident p95 of five seconds comes from the combined request distribution.

| Revision | Requests | HTTP 5xx | Requests waiting over one second for a pool connection |
|---|---:|---:|---:|
| 41 | 12,000 | 120 | 240 |
| 42 | 8,000 | 2,280 | 3,200 |

Calculate the combined failure fraction, each revision's failure fraction and the share of errors on revision 42. Compare traffic mix and node placement before recommending a change. The pool-wait column can overlap with 5xx responses. Do not add the two counts or average revision percentiles.

### Initial questions

1. Which users, endpoints and regions are affected?
2. Is the error rate rising, stable or recovering?
3. Did the issue begin before or after the rollout?
4. Is there a risk of lost, duplicated or inconsistent writes?
5. Are telemetry gaps creating false healthy signals?

**Expected:** a severity decision supported by impact, not merely the number of unhealthy Pods.

## 6. Lab 2 — Capture the cluster baseline

```powershell
[DateTime]::UtcNow.ToString('o')
kubectl --context $ctx -n $ns get pods -o wide
kubectl --context $ctx -n $ns get 'deployments,replicasets,statefulsets'
kubectl --context $ctx get nodes -L topology.kubernetes.io/zone
kubectl --context $ctx '--request-timeout=10s' get --raw /readyz
```

### Case evidence B — workload inventory

The API Deployment desires ten replicas. At 14:10 it has six available revision 41 Pods and two available revision 42 Pods. The following identities are abbreviated for training.

| Pod | Owner | Observation |
|---|---|---|
| api-a | Revision 42 ReplicaSet | Pending, assigned to node A, waiting in ImagePullBackOff with an unauthorized registry response |
| api-b | Revision 42 ReplicaSet | Pending, no node, FailedScheduling reports insufficient CPU |
| worker-c | Separate worker Deployment | Running phase, one container waiting in CrashLoopBackOff, previous exit 1 |

The image failure belongs to one of the two Pending Pods. The worker does not count toward the API Deployment. Eight available replicas do not establish how many requests each one can safely handle. Compare Ready endpoint identities and actual traffic weights.

### Evidence quality

- Preserve timestamps and timezone.
- Identify the exact object UID when Pods have been recreated.
- Prefer bounded logs and time-series views to unbounded output.
- Do not export Secret values or sensitive application payloads.
- Note the age and completeness of each signal.

## 7. Lab 3 — Investigate the failed rollout and image pull

```powershell
$dep = Get-Ch065Object deployment $deployment $ns
$dep.spec.replicas
$dep.status | Select-Object -Property @('observedGeneration','updatedReplicas','readyReplicas','availableReplicas')
kubectl --context $ctx -n $ns rollout history "deployment/$deployment"
$pod = 'REPLACE_WITH_AFFECTED_API_POD'
$p = Get-Ch065Object pod $pod $ns
$owner = $p.metadata.ownerReferences | Where-Object { $_.controller }
if ($owner.kind -ne 'ReplicaSet') { throw "Follow actual controller" }
$rs = Get-Ch065Object replicaset $owner.name $ns
$parent = $rs.metadata.ownerReferences | Where-Object { $_.controller }
if ($rs.metadata.uid -ne $owner.uid -or $parent.kind -ne 'Deployment' -or
    $parent.name -ne $deployment -or !$dep.metadata.uid -or $parent.uid -ne $dep.metadata.uid) { throw "Recheck ownership" }
$rs.metadata.annotations.'deployment.kubernetes.io/revision'
$p.spec.containers | Select-Object -Property @('name','image','imagePullPolicy')
$p.status.containerStatuses | Select-Object -Property @('name','imageID','restartCount','state')
kubectl --context $ctx -n $ns get events --field-selector "involvedObject.uid=$($p.metadata.uid)"
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
```

Compare the admitted Pod specification with the release record. Inspect init container status separately if startup stopped there. Use Chapter 062 to trace the actual pull identity without retrieving Secret values.

### Hypotheses

| Hypothesis | Supporting evidence | Counter-evidence |
|---|---|---|
| Image tag does not exist | Manifest unknown Event | Same registry and repository resolve the exact requested tag to the expected digest |
| Registry auth expired | Unauthorized Event | Same identity newly pulls the exact reference at the same time |
| Node egress broken | Pull timeouts on one subnet | Same node reaches the same registry endpoint over verified TLS |
| Rollout config incompatible | Failure begins at new revision | Old revision shows same errors |

**Expected:** separate registry failures from application startup and readiness failures. Never print registry credentials.

## 8. Lab 4 — Investigate Pending Pods and node pressure

```powershell
kubectl --context $ctx -n $ns get pods '--field-selector=status.phase=Pending' -o wide
kubectl --context $ctx -n $ns get 'resourcequota,limitrange,pvc'
$nodeName = 'REPLACE_WITH_AFFECTED_NODE'
$node = Get-Ch065Object node $nodeName
$node.status.conditions | Select-Object -Property @('type','status','reason','lastTransitionTime')
$lease = Get-Ch065Object lease $nodeName 'kube-node-lease'
$owners = @($lease.metadata.ownerReferences | Where-Object { $_.kind -eq 'Node' })
if (!$lease.metadata.uid -or $lease.metadata.deletionTimestamp -or !$lease.spec.renewTime -or
    $lease.spec.holderIdentity -cne $nodeName -or
    !$node.metadata.uid -or $node.metadata.deletionTimestamp -or $owners.Count -ne 1 -or
    $owners[0].uid -ne $node.metadata.uid -or $owners[0].name -ne $nodeName) {
    throw "Lease sample incomplete. Check the holder, replacement history and platform conventions."
}
$lease.metadata.uid
$lease.spec.renewTime
kubectl --context $ctx top node $nodeName
```

Compare the Ready condition and Lease renewal with a healthy node. An unknown Ready status can reflect a partition. Check fencing before relocating a stateful writer. Recent usage from the Metrics API cannot establish scheduling headroom or reconstruct a past peak.

### Decision matrix

| Symptom | Evidence | Next action |
|---|---|---|
| Pending with FailedScheduling | Insufficient CPU/memory, taint, affinity | Verify requests and eligible capacity |
| Pending after scheduling | Image, volume, CNI or runtime Events | Diagnose startup stage |
| Node MemoryPressure | Node condition and eviction messages | Check headroom and noisy neighbors |
| Node NotReady | Heartbeat/kubelet/cloud health | Check runtime/network/node state |
| Evicted Pod | Pod reason=Evicted | Identify node pressure and replacement |
| OOMKilled container | Current or previous termination reason | Investigate container memory and limits |

**Expected:** do not conflate Pending with CrashLoopBackOff or container OOM with node eviction.

## 9. Lab 5 — Investigate CrashLoopBackOff and dependency health

Select the worker explicitly. Reading the earlier image-pull Pod's logs would investigate the wrong workload.

```powershell
$worker = 'REPLACE_WITH_WORKER_POD'
$container = 'REPLACE_WITH_WORKER_CONTAINER'
$w = Get-Ch065Object pod $worker $ns
$c = $w.status.containerStatuses | Where-Object { $_.name -eq $container }
if (!$c) { throw "Check worker identity and startup stage" }
$c.lastState.terminated | Select-Object -Property @('reason','exitCode','finishedAt')
if ($c.lastState.terminated -and !$c.lastState.terminated.containerID) {
    Write-Warning "Previous runtime ID missing. Preserve termination status and record the log gap."
} elseif ($c.lastState.terminated) {
    kubectl --context $ctx -n $ns logs $worker -c $container --previous --timestamps '--tail=100' '--limit-bytes=32768'
    if ($LASTEXITCODE -ne 0) { Write-Warning "Log unavailable. Record the gap." }
}
if ($c.containerID -and !$c.state.waiting) {
    kubectl --context $ctx -n $ns logs $worker -c $container '--since=30m' --timestamps '--tail=100' '--limit-bytes=32768'
    if ($LASTEXITCODE -ne 0) { Write-Warning "Log unavailable. Record the gap." }
} else {
    Write-Warning "No identifiable current runtime. Keep previous logs separate from current evidence."
}
$again = Get-Ch065Object pod $worker $ns
$latest = $again.status.containerStatuses | Where-Object { $_.name -eq $container }
if ($again.metadata.uid -ne $w.metadata.uid -or !$latest -or $latest.restartCount -ne $c.restartCount -or
    $latest.containerID -cne $c.containerID -or
    $latest.lastState.terminated.containerID -cne $c.lastState.terminated.containerID) {
    throw "Worker identity or restart count changed. Recheck log attribution."
}
```

### Interpret startup failure

1. Determine exit code and previous termination reason.
2. Check startup/liveness probe failures separately from readiness.
3. Inspect missing ConfigMap/Secret references without revealing values.
4. Correlate database connection errors with PostgreSQL availability and pool wait.
5. Determine whether the dependency is failing or the application is exhausting its own connection pool.
6. Confirm whether a rollout changed connection pool settings or retry behavior.

**Expected:** identify whether the crash loop is an application/configuration failure, dependency failure or resource/probe problem.

## 10. Lab 6 — Investigate DNS, Service routing and CNI

```powershell
$service = Get-Ch065Object service $svc $ns
$service.spec | Select-Object -Property @('selector','ports','internalTrafficPolicy','publishNotReadyAddresses')
$raw = kubectl --context $ctx -n $ns get endpointslices -l "kubernetes.io/service-name=$svc" -o json
if ($LASTEXITCODE -ne 0) { throw "EndpointSlice lookup failed" }
foreach ($slice in ($raw | ConvertFrom-Json).items) {
    foreach ($ep in $slice.endpoints) {
        [pscustomobject]@{
            UID = $ep.targetRef.uid
            Node = $ep.nodeName
            Ready = $ep.conditions.ready
            Serving = $ep.conditions.serving
            Terminating = $ep.conditions.terminating
        }
    }
}
kubectl --context $ctx -n $ns get networkpolicies
```

Deduplicate endpoints by target Pod UID when counting replicas. Investigate absent references separately. Verify readiness against the Pod if the Service publishes unready addresses. Compare the affected client's resolver and connection observations with a healthy client in the same namespace. Follow Chapter 064 for node-local DNS caches and nonstandard cluster domains.

### Network hypothesis tests

- Does DNS fail for internal Service names, external names or both?
- Is the issue isolated to one node, zone or namespace?
- Does the Service have Ready endpoints?
- Do selectors and `targetPort` match application Pods?
- Are CNI agents healthy and Pod IPs assigned?
- Do NetworkPolicies permit intended DNS and application traffic?
- Is the upstream resolver or NAT/egress path saturated?

**Expected:** distinguish DNS lookup failure from successful resolution followed by TCP timeout. Avoid changing cluster DNS configuration based only on one timeout.

## 11. Lab 7 — Investigate control-plane and admission symptoms

```powershell
kubectl --context $ctx '--request-timeout=10s' get --raw /readyz
kubectl --context $ctx get apiservices
kubectl --context $ctx get 'validatingwebhookconfigurations,mutatingwebhookconfigurations'
```

Use one verified cluster and scrape source. Adjust the job label. Compare server-side Pod request p99 in seconds with client timing for equivalent operations.

```promql
histogram_quantile(
  0.99,
  sum by (le, verb) (
    rate(apiserver_request_duration_seconds_bucket{job="apiserver",resource="pods",subresource="",verb!~"WATCH|WATCHLIST|CONNECT"}[5m])
  )
)
```

The following query returns server errors per second. Check total traffic, throttling and target coverage before interpreting a decline.

```promql
sum by (code, verb) (
  rate(apiserver_request_total{job="apiserver",resource="pods",subresource="",code=~"5[0-9][0-9]"}[5m])
)
```

Ordinary GET, LIST and WATCH bypass admission. Compare slow writes with matching webhook operations and storage latency. A successful readiness response cannot prove every API replica is healthy. Where managed services restrict metrics, record gaps and request provider evidence.

## 12. Lab 8 — Build the incident evidence timeline

Use timestamps from Prometheus, logs, traces, Events and rollout metadata.

| UTC | Signal | Observation | Confidence | Source |
|---|---|---|---|---|
| 14:00 | Deployment | New image revision begins | High | Release record and ReplicaSet UID |
| 14:02 | Pod Event | Registry unauthorized | High | Describe Pod |
| 14:03 | Scheduler | Insufficient CPU for api-b | High | FailedScheduling |
| 14:04 | Node | MemoryPressure condition changes | High | Node status |
| 14:05 | App logs | DB connection acquisition timeouts | Medium | Previous logs |
| 14:06 | DNS | Intermittent lookup timeout | Medium | Resolver/log evidence |
| 14:07 | API metrics | Elevated p99 latency | Medium | Prometheus |

### Case evidence C — discriminate between hypotheses

For the same route, revision 42 reduces the per-process pool ceiling from 20 to 4. Both revisions use the same PostgreSQL primary. Query execution and lock waits remain near baseline. On one slow revision 42 trace, 4.2 of 5 seconds are spent acquiring a connection before query execution. A separate worker log reports an invalid pool configuration. DNS timeouts occur on one node, but requests failing after checkout timeouts span both zones. The slower API calls are writes. Ordinary reads remain stable.

Keep these observations separate from interpretation. State what further evidence would distinguish a pool limit from a connection leak or a burst of concurrent work. The times and values in this exercise are fictional.

### Hypothesis register

```text
Hypothesis ID:
Proposed causal chain:
Supporting observations:
Contradictory observations:
Evidence gaps:
Safe test:
Result:
Confidence:
Owner:
```

**Expected:** at least three competing hypotheses and a documented reason to accept or reject each.

## 13. Lab 9 — Select mitigations with explicit change gates

### Candidate mitigations

| Confirmed condition | Potential mitigation | Gate |
|---|---|---|
| Registry auth failure | Repair approved image-pull identity | Credential owner, least privilege |
| Invalid rollout | Roll back compatible revision | Schema/API/data compatibility |
| Insufficient schedulable capacity | Add eligible nodes or correct requests | Cloud quota, cost, autoscaler |
| Node pressure | Reduce pressure or replace unhealthy node | PDB, quorum, volume safety |
| DB pool exhaustion | Reduce concurrency or fix pool/dependency | DB capacity and application owner |
| DNS/CNI failure | Restore failing component/path | Network change approval |
| Admission latency | Repair webhook backend | Security/platform approval |

**Never perform multiple uncontrolled changes simultaneously.** Capture before/after SLIs and state. A rollback may be unsafe after irreversible schema or data changes.

### Worked decision

The gateway saw 2,400 failures among 20,000 requests, or 12%. Revision 41 failed on 1% of requests and revision 42 on 28.5%. Revision 42 accounts for 95% of failures on 40% of traffic. Even revision 41 exceeds the historical 0.2% baseline.

| Hypothesis | Decision and next test |
|---|---|
| Smaller API pools amplify checkout waits | Strong lead. Compare concurrency, checked-out connections and hold times on matched replicas. Test the last known compatible configuration on a small canary. |
| PostgreSQL execution slowed across the fleet | Weaker given the stable execution and lock metrics. Check statement mix and slow-query tails before ruling it out. |
| One node's DNS explains every timeout | Inconsistent with checkout failures across zones. Investigate the node separately. |
| Missing capacity prolongs the incident | Supported by the two distinct blocked Pods. Verify both registry permissions and eligible per-node CPU. |

Hold further rollout under incident authority. Before shifting traffic, estimate headroom. Sending all demand to the six revision 41 replicas would raise their aggregate load from 12,000 to 20,000 requests per comparable window, a 66.7% increase. With no headroom evidence, avoid a full shift. Ask the application owner to canary the compatible pool setting only after DBRE verifies the total connection budget including surge replicas, workers and reserved administrative capacity. Prefer approved load shedding if that gate fails.

Record the previous configuration and traffic weights. Stop the canary if it increases errors, reduces healthy endpoints or consumes protected database capacity. Restore the prior weights and configuration through the approved path. A Deployment rollback restores the Pod template. It does not reverse schema changes or edits to externally referenced configuration. A disruption budget cannot prevent rollout-driven replacement.

### Mitigation decision record

```text
Chosen action:
Evidence supporting action:
Expected customer benefit:
Blast radius:
Approver:
Pre-change state:
Rollback trigger:
Rollback procedure:
Success criteria:
Owner and timestamp:
```

## 14. Lab 10 — Optional isolated staging fault exercises

The following exercises are intentionally small and isolated. Do not deploy them to production or shared critical namespaces.

Use a separate PowerShell session, a disposable Linux cluster, approved training images and permission to create and remove a namespace. Verify the selected context first. Confirm the test label matches no existing node. Use a cluster where the test cannot cause unwanted autoscaler provisioning. Never change node labels or registry policy to force a result.

```powershell
$lab = 'REPLACE_WITH_VERIFIED_DISPOSABLE_CONTEXT'
$match = kubectl --context $lab get nodes -l 'ch065.example.com/unavailable-node=required' -o name
if ($LASTEXITCODE -ne 0 -or $match) { throw "Cannot confirm an unmatched selector" }
$created = kubectl --context $lab create namespace ch065 -o json
if ($LASTEXITCODE -ne 0) { throw "Use a fresh namespace" }
$labUid = ($created | ConvertFrom-Json).metadata.uid
if (!$labUid) { throw "Missing namespace UID" }
```

Save `ch065-staging.yaml`:

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: pending-demo
  namespace: ch065
spec:
  automountServiceAccountToken: false
  activeDeadlineSeconds: 180
  restartPolicy: Never
  nodeSelector:
    kubernetes.io/os: linux
    ch065.example.com/unavailable-node: "required"
  containers:
    - name: demo
      image: busybox:1.36
      command: ["/bin/sh", "-c", "sleep 60"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
---
apiVersion: v1
kind: Pod
metadata:
  name: crash-demo
  namespace: ch065
spec:
  automountServiceAccountToken: false
  activeDeadlineSeconds: 180
  restartPolicy: Always
  nodeSelector:
    kubernetes.io/os: linux
  containers:
    - name: demo
      image: busybox:1.36
      command: ["/bin/sh", "-c", "echo ch065-failure; exit 42"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits:
          cpu: 100m
          memory: 64Mi
---
apiVersion: v1
kind: Pod
metadata:
  name: bad-image-demo
  namespace: ch065
spec:
  automountServiceAccountToken: false
  activeDeadlineSeconds: 180
  restartPolicy: Never
  nodeSelector:
    kubernetes.io/os: linux
  containers:
    - name: demo
      image: registry.k8s.io/pause:ch065-nonexistent-tag
      imagePullPolicy: Always
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
```

```powershell
$createdIds = kubectl --context $lab -n ch065 create -f .\ch065-staging.yaml -o 'go-template={{.kind}}/{{.metadata.name}}={{.metadata.uid}};'
if ($LASTEXITCODE -ne 0) { throw "Inspect partial setup and perform Section 21 cleanup" }
$ids = @{}
foreach ($entry in (($createdIds -join '') -split ';')) {
    if (!$entry) { continue }
    $key, $value = $entry -split '=', 2
    if (!$value -or $ids.ContainsKey($key)) { throw "Invalid creation record" }
    $ids[$key] = $value
}
foreach ($demoName in 'pending-demo','crash-demo','bad-image-demo') {
    if (!$ids["Pod/$demoName"]) { throw "Missing creation UID" }
}
$clock = [Diagnostics.Stopwatch]::StartNew()
do {
    $raw = kubectl --context $lab -n ch065 '--request-timeout=10s' get pods -o json
    if ($LASTEXITCODE -ne 0) { throw "Check staging access" }
    $observed = @{}
    foreach ($item in ($raw | ConvertFrom-Json).items) {
        $name = $item.metadata.name
        if ($name -notin @('pending-demo','crash-demo','bad-image-demo')) { continue }
        if ($item.metadata.deletionTimestamp -or $ids["Pod/$name"] -ne $item.metadata.uid) { throw "Pod replaced" }
        $state = $item.status.containerStatuses | Where-Object { $_.name -eq 'demo' }
        $scheduled = $item.status.conditions | Where-Object { $_.type -eq 'PodScheduled' }
        $observed[$name] = [pscustomobject]@{
            Name = $name
            Node = $item.spec.nodeName
            Phase = $item.status.phase
            Scheduling = $scheduled.reason
            Scheduled = $scheduled.status
            Waiting = $state.state.waiting.reason
            PreviousId = $state.lastState.terminated.containerID
            LastExit = $state.lastState.terminated.exitCode
            Restarts = $state.restartCount
        }
    }
    $observed.Values | Format-Table
    $pending = $observed['pending-demo']
    $crash = $observed['crash-demo']
    $image = $observed['bad-image-demo']
    if ($observed.Count -ne 3) { throw 'One or more original exercise Pods missing. Reconcile before scoring.' }
    if ($pending.Phase -eq 'Pending' -and !$pending.Node -and $pending.Scheduled -eq 'False' -and $pending.Scheduling -eq 'Unschedulable' -and
        $image.Node -and $crash.LastExit -eq 42 -and
        $crash.Restarts -ge 1 -and $crash.Waiting -eq 'CrashLoopBackOff' -and
        $image.Waiting -in @('ErrImagePull','ImagePullBackOff')) { break }
    Start-Sleep -Seconds 5
} while ($clock.Elapsed.TotalSeconds -lt 90)
foreach ($id in $ids.Values) {
    kubectl --context $lab -n ch065 get events --field-selector "involvedObject.uid=$id"
    if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
}
if ($crash.Restarts -ge 1) {
    $previousId = $crash.PreviousId
    $crashLog = @(kubectl --context $lab -n ch065 logs crash-demo -c demo --previous --timestamps '--tail=30')
    if ($LASTEXITCODE -ne 0) { throw "Record missing previous logs and proceed to cleanup" }
    $crashLog
    if (!($crashLog -cmatch '^\S+\s+ch065-failure$')) { throw 'Expected previous crash marker missing' }
    $raw = kubectl --context $lab -n ch065 get pod crash-demo -o json
    if ($LASTEXITCODE -ne 0) { throw "Cannot verify crash evidence" }
    $check = $raw | ConvertFrom-Json
    $last = $check.status.containerStatuses | Where-Object { $_.name -eq 'demo' }
    if ($check.metadata.uid -ne $ids['Pod/crash-demo'] -or $last.restartCount -ne $crash.Restarts -or
        $check.metadata.deletionTimestamp -or !$previousId -or
        $last.lastState.terminated.containerID -cne $previousId -or $last.lastState.terminated.exitCode -ne 42) { throw "Recollect evidence for the same restart" }
}
```

Score each case separately. A timeout or missing signal is inconclusive. Preserve the UID and evidence even if other cases fail.

| Pod | Required evidence |
|---|---|
| pending-demo | Pending, PodScheduled=False with reason Unschedulable, no assigned node and a scheduler message identifying the unmatched selector |
| crash-demo | Restart count increases, previous exit 42, ch065-failure log and observed restart backoff |
| bad-image-demo | Assigned node, failed pull and registry message identifying the missing tag. A DNS or authorization error is a different outcome. |

The active deadline starts after Pod start. It cannot remove an unscheduled Pod. Use Section 21 cleanup even after partial creation. These exercises do not reproduce real node loss, DNS failure, database saturation or API latency.

## 15. Lab 11 — Recovery verification and monitoring

### Customer recovery

- HTTP 5xx ratio returns below the incident threshold.
- p95/p99 latency returns to the agreed SLO range.
- Traffic and request success are stable for an agreed observation window.
- No unresolved data integrity, backlog or delayed-write risk remains.

### Kubernetes recovery

Return to the original read-only session. Reconcile the latest generation, desired count and ready endpoints with the affected UIDs and the release record.

```powershell
kubectl --context $ctx -n $ns get deployment $deployment -o wide
kubectl --context $ctx -n $ns get pods -o wide
kubectl --context $ctx -n $ns get endpointslices -l "kubernetes.io/service-name=$svc" -o wide
```

### Case evidence D — decide when to declare recovery

For this tabletop, require two consecutive five-minute windows with at least 4,500 eligible requests, under 0.5% HTTP 5xx, p95 below 500 ms and all ten replicas available. Also require stable data integrity, complete telemetry and working client paths. Agree real thresholds before a live exercise.

| Window ending UTC | Requests | 5xx | p95 | Available | Decision |
|---|---:|---:|---:|---:|---|
| 14:30 | 5,000 | 25 | 420 ms | 10 | Fail. Exactly 0.5% misses the strict threshold. |
| 14:35 | 5,000 | 12 | 370 ms | 10 | First qualifying window |
| 14:40 | 5,000 | 9 | 310 ms | 10 | Second qualifying window |

Use non-overlapping windows. At 5,000 requests the largest passing error count is 24, because 25 reaches the boundary. A missing middle window breaks the sequence. The earliest provisional recovery decision is 14:40 UTC if dependency, telemetry and data-safety checks also pass. Review the worst affected route separately so healthy traffic cannot hide a remaining outage.

### Dependency and observability recovery

- PostgreSQL pool wait, connections and query latency normalize.
- DNS lookup error/timeout rates return to baseline.
- Prometheus targets and log/trace ingestion are healthy.
- Alertmanager incident state resolves without masking active impact.

**Expected:** distinguish “Pods are Ready” from “customer impact has ended.” Require independent customer-facing verification.

## 16. Lab 12 — Blameless RCA and corrective action project

### RCA template

```text
Title:
Incident ID:
Date / duration:
Customer impact:
Detection source and delay:
Incident severity:
Systems involved:
Timeline (UTC):
Primary triggering event:
Confirmed causal mechanism:
Contributing factors:
Why safeguards did not prevent impact:
Mitigation and recovery:
What worked well:
What could improve:
Evidence gaps / unknowns:
Corrective actions with owners and due dates:
Acceptance tests:
Review and approval:
```

### Corrective action examples

| Gap | Action | Acceptance evidence |
|---|---|---|
| Invalid image release | Verify digest and registry auth in CI | Failed release blocked |
| Insufficient rollout headroom | Capacity and surge scheduling test | Replacement replicas schedule |
| Unbounded DB retries | Backoff/jitter and connection budget | Load test |
| Missing DNS visibility | DNS latency/error dashboards | Alert exercise |
| Unclear incident ownership | On-call runbook and escalation | Tabletop sign-off |
| Incomplete telemetry | Target coverage and trace propagation checks | Acceptance report |

Avoid attributing incidents to individuals. Focus on system design, operating conditions, change controls and detection gaps.

## 17. Incident response roles and communication

| Role | Responsibility |
|---|---|
| Incident commander | Scope, priorities, decision log, escalation |
| Kubernetes lead | Workload, scheduler, node and control-plane diagnosis |
| Network/platform lead | CNI, DNS, ingress and cloud network |
| Application lead | Logs, probes, rollouts and code/config |
| DBRE | PostgreSQL/Redis/Kafka health, data safety and dependency capacity |
| Communications owner | Stakeholder updates and incident chronology |
| Scribe | Timestamped decisions, evidence and action items |

### Example update structure

```text
Time (UTC):
Customer impact:
Current severity:
What we know:
What remains uncertain:
Mitigation underway:
Risks and approvals:
Next update:
```

**Example stakeholder update at 14:20 UTC**

> The API returned server errors on 12% of requests over the last 20 minutes. Most failures are on the new revision. We have paused the rollout and are checking connection pool settings and replacement capacity. Data integrity checks are still underway. The next update is due at 14:35 UTC.

Use only actions and times confirmed by the incident scribe.

## 18. Final capstone acceptance matrix

| Test | Pass criterion | Evidence |
|---|---|---|
| Incident declaration | Impact, scope and severity documented | Intake record |
| Baseline | Cluster, workloads, nodes and Events captured | Snapshot |
| Image/startup diagnosis | Waiting reason and registry/config evidence classified | Pod investigation |
| Pending/pressure diagnosis | Scheduler, node and memory evidence separated | Event/metric matrix |
| DNS/network diagnosis | Resolver versus Service/CNI failure distinguished | Network worksheet |
| Control plane | API/admission health assessed | API metrics and checks |
| Correlation | Timestamped evidence and competing hypotheses | Timeline/register |
| Safe mitigation | Owner, approval, rollback and blast radius | Change record |
| Recovery | Customer SLIs and infrastructure verified | Before/after evidence |
| RCA | Blameless causal analysis and action owners | RCA report |
| Staging lab | All three isolated exercises meet their evidence criteria | Lab evidence |
| Review | Independent technical review recorded | Sign-off |

Mark each row **Pass**, **Fail**, **Not run** or **Not applicable**, with timestamp, owner and evidence link. A tabletop pass does not imply live runtime validation.

## 19. Troubleshooting and decision pitfalls

| Pitfall | Why it fails | Correct practice |
|---|---|---|
| Restarting all Pods | Destroys evidence and capacity | Classify failure first |
| Treating a recent rollout as proven cause | Confuses correlation with causation | Compare revisions and timelines |
| Raising all memory limits | Can increase memory pressure even when requests stay fixed | Analyze actual memory behavior |
| Deleting Evicted Pods immediately | Loses useful status evidence | Capture reason and node pressure |
| Ignoring DB pool waits | Misattributes dependency latency | Compare trace and DB metrics |
| Disabling admission security | Introduces security exposure | Escalate with controlled approval |
| Draining unhealthy node blindly | Risks stateful quorum and PDB | Validate durability and disruption |
| Trusting a single dashboard | Missing targets can hide impact | Cross-check independent signals |
| Declaring success at Pod Ready | Customer errors may persist | Verify end-to-end SLIs |

## 20. Project submission and handover checklist

- [ ] Incident scope, severity and roles established.
- [ ] Cluster context and baseline evidence preserved.
- [ ] Image pull, container startup and rollout symptoms investigated.
- [ ] Pending, Evicted, OOMKilled and CrashLoopBackOff differentiated.
- [ ] Node, DNS, Service, CNI and control-plane failure paths reviewed.
- [ ] Dependency latency and database safety assessed.
- [ ] Metrics, logs, Events and traces correlated.
- [ ] At least three competing hypotheses tested or documented.
- [ ] Approved mitigation and rollback criteria recorded.
- [ ] Customer SLIs, endpoints and dependency recovery verified.
- [ ] Blameless RCA, action owners and acceptance tests documented.
- [ ] Isolated staging exercise completed or explicitly marked not run.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Part 13 milestone** — Chapters 061–065 have completed a first content review. Runtime validation and independent technical review remain pending.

## 21. Cleanup

Only remove resources created for this chapter in the approved staging cluster:

```powershell
kubectl --context $lab -n ch065 get pods
```

Review the inventory in the original staging session. Stop if unrelated resources are present. Namespace deletion removes all contents. Skip this step if you did not create the namespace.

```powershell
$uid = kubectl --context $lab get namespace ch065 -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$labUid -or $uid -ne $labUid) { throw "Verify namespace identity" }
kubectl --context $lab delete namespace ch065 '--timeout=120s'
```

Do not delete production resources, cluster-system Pods, incident evidence or monitoring data.

## 22. References

- [Kubernetes Troubleshooting](https://kubernetes.io/docs/tasks/debug/)
- [Debug Pods](https://kubernetes.io/docs/tasks/debug/debug-application/debug-pods/)
- [Debug Services](https://kubernetes.io/docs/tasks/debug/debug-application/debug-service/)
- [Debug Cluster](https://kubernetes.io/docs/tasks/debug/debug-cluster/)
- [Node-pressure Eviction](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/)
- [Pod Lifecycle](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)
- [Kubernetes Observability](https://kubernetes.io/docs/concepts/cluster-administration/observability/)
- [DNS Debugging](https://kubernetes.io/docs/tasks/administer-cluster/dns-debugging-resolution/)
- [Event field selectors](https://kubernetes.io/docs/concepts/overview/working-with-objects/field-selectors/)
- [kubectl logs](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_logs/)
- [EndpointSlice conditions](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Admission control](https://kubernetes.io/docs/reference/access-authn-authz/admission-controllers/)
- [Kubernetes metrics reference](https://kubernetes.io/docs/reference/instrumentation/metrics/)
- [Deployment rollback](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Image pulls](https://kubernetes.io/docs/concepts/containers/images/)
- [Disruption budgets](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Google SRE incident management](https://sre.google/sre-book/managing-incidents/)
- [Google SRE postmortem culture](https://sre.google/sre-book/postmortem-culture/)

---

[← Previous · 064](064-node-network-dns-and-control-plane-failures.md) · [Chapter index](../README.md) · [Next · Chapter 066 — Horizontal Pod Autoscaler →](066-horizontal-pod-autoscaler.md)
