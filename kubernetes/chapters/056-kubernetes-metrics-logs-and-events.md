# Chapter 056 — Kubernetes Metrics, Logs and Events

**Track:** Kubernetes Administration · **Part 12 — Observability and Monitoring**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators and platform engineers  
**Prerequisites:** Chapters 016–020, 021–025, 046–055; kubectl, Windows PowerShell; read-only cluster access; approved isolated staging namespace for the optional failure lab

## 1. Production scenario

A production API shows intermittent 5xx errors and high p95 latency. Some Pods restart with OOMKilled, new Pods remain Pending, and one node reports MemoryPressure. The SRE needs a defensible incident timeline that correlates container resource usage, application logs, kubelet/scheduler Events, and infrastructure metrics without confusing correlation with causation.

**Goal:** establish a repeatable Kubernetes triage workflow, distinguish metric/log/Event data models, gather evidence safely, and build observability acceptance criteria for production incidents.

### Learning objectives

1. Identify Kubernetes resource, component and application metric sources.
2. Explain Metrics Server versus Prometheus and monitoring backends.
3. Inspect container and previous-container logs safely.
4. Use Kubernetes Events to investigate scheduling, probes, volume and image failures.
5. Correlate timestamps, namespaces, nodes, Pods and deployment revisions.
6. Diagnose CPU throttling, memory OOM, restarts and scheduling pressure.
7. Design production monitoring, retention, alerting and incident evidence standards.

## 2. Observability architecture

Start with the customer symptom. Use the request rate, error fraction and latency distribution to bound the incident. Then look for a change in the affected workload that explains the timing and scope.

- **Resource usage.** Metrics Server reads kubelet resource metrics and serves the aggregated Metrics API used by `kubectl top` and resource-based autoscaling.
- **Time series.** A monitoring system such as Prometheus independently scrapes configured endpoints. Application instrumentation supplies request counts and duration distributions. kube-state-metrics describes API objects.
- **Container output.** The runtime captures standard output and error on the node. The kubelet serves retained container logs through the API. A separate collector can preserve them beyond Pod deletion.
- **Kubernetes Events.** Controllers, the scheduler and kubelets report observations to the API. Retention and aggregation limit the timeline you can reconstruct.

Keep the cluster, namespace, object UID and UTC window with every observation. A Pod name can be reused after deletion. A container can restart while its Pod UID stays the same.

| Signal | Answers | Common source | Limitation |
|---|---|---|---|
| Metrics | How much, how often, how fast? | kubelet, cAdvisor, components, apps | Sampling and cardinality |
| Logs | What did a process report? | Container stdout/stderr, node journals | Missing context, rotation |
| Events | What noteworthy Kubernetes transition occurred? | Scheduler, kubelet, controllers | TTL, aggregation, best effort |
| Traces | Where was request time spent? | OpenTelemetry/APM | Requires instrumentation |
| Audit logs | Who called the API and what was allowed? | API audit pipeline | Different from Events; access-controlled |

## 3. Safety and access prerequisites

Labs 1–6 are read-only. Use one PowerShell session. Substitute the approved namespace, Pod and regular container below. Verify the displayed context against your inventory before reading workload data. Keep raw records inside the authorized environment. Redact patient data, tokens, customer identifiers and sensitive log messages before sharing.

```powershell
$ctx = kubectl config current-context
if ($LASTEXITCODE -ne 0 -or !$ctx) { throw "Missing context" }
$ctx
$ns = 'REPLACE_WITH_NAMESPACE'
$pod = 'REPLACE_WITH_POD'
$container = 'REPLACE_WITH_CONTAINER'
```

```powershell
kubectl --context $ctx version
kubectl --context $ctx auth can-i get pods -n $ns
kubectl --context $ctx auth can-i list pods -n $ns
kubectl --context $ctx auth can-i get pods --subresource=log -n $ns
kubectl --context $ctx auth can-i list events -n $ns
kubectl --context $ctx auth can-i get pods.metrics.k8s.io -n $ns
```

Record denied checks as evidence gaps. Skip inaccessible steps and request only the missing scope. Controller, Node, API health and Metrics API access can differ. The optional staging lab requires separate write permissions.

## 4. Lab 1 — Establish a baseline and pin the Pod identity

```powershell
[DateTime]::UtcNow.ToString('o')
kubectl --context $ctx -n $ns get pods -o wide
kubectl --context $ctx -n $ns get deployments,statefulsets,daemonsets
kubectl --context $ctx get --raw /readyz
function Get-Ch056Pod {
    $raw = kubectl --context $ctx -n $ns get pod $pod -o json
    if ($LASTEXITCODE -ne 0) { throw "Cannot read selected Pod" }
    $raw | ConvertFrom-Json
}
$p = Get-Ch056Pod
$podUid = $p.metadata.uid
if (!$podUid -or $container -notin $p.spec.containers.name) { throw "Check Pod and container" }
$p.metadata | Select-Object name,uid,creationTimestamp
$p.status | Select-Object phase,reason,startTime
$p.spec.nodeName
```

API readiness describes the server answering that request. Independently check the customer path. If the Pod disappears, preserve its UID for historical searches and start a new record for its replacement.

### Evidence requirements

- Record investigation start and end time with timezone.
- Capture cluster/context, namespace, workload and node identity.
- Separate currently failing Pods from historical Events.
- Record whether the API itself was reachable.
- Avoid assuming a single snapshot establishes a trend.

## 5. Lab 2 — Inspect CPU and memory metrics

```powershell
kubectl --context $ctx -n $ns top pod $pod --containers
kubectl --context $ctx get --raw "/apis/metrics.k8s.io/v1beta1/namespaces/$ns/pods/$pod"
$p.spec.containers | Where-Object { $_.name -eq $container } | Select-Object name,resources | ConvertTo-Json -Depth 6
```

Check the Metrics API timestamp and window. CPU is an average over that window. Memory is an estimate of the working set at collection time. A newly created Pod may lack a sample. A 403 suggests access restrictions. If the API is unavailable, ask the platform owner to check APIService availability and kubelet collection. Missing values are unknown.

**Worked example.** A container averages 250m over 30 seconds, requests 200m and has a 500m CPU limit. It used 0.25 cores on average, 125% of its request and 50% of its limit. Exceeding a request is allowed. The average can hide short bursts. Check throttled time and throttled periods alongside latency and node contention before diagnosing CPU throttling.

A 384 MiB working set against a 512 MiB limit is 75% at that instant. The difference is not guaranteed headroom. A prior spike can disappear after restart. Compare historical usage and enforcement evidence with the termination time. For placement, compare effective Pod requests with remaining node allocatable resources and scheduling constraints.

### Node pressure interpretation

| Signal | What to check | Typical consequence |
|---|---|---|
| CPU saturation | Node CPU, per-container usage, throttling | High latency |
| MemoryPressure | Node condition, working set, eviction | Pod eviction / OOM |
| DiskPressure | Filesystem, imagefs/nodefs, inode use | Evictions, image failures |
| PIDPressure | Node PID usage | Process creation failure |
| Network pressure | Drops, retransmits, DNS, CNI | Timeouts and connection failures |

## 6. Lab 3 — Inspect application logs and restarts

Capture termination details before another restart changes them. The previous instance and current instance can have different outcomes.

```powershell
$p = Get-Ch056Pod
if ($p.metadata.uid -ne $podUid) { throw "Pod replaced" }
$c = $p.status.containerStatuses | Where-Object { $_.name -eq $container }
if (!$c) { throw "No regular container status yet. Check init containers and scheduling." }
if (!$c.containerID -or ($c.lastState.terminated -and !$c.lastState.terminated.containerID)) {
    throw 'Cannot attribute all requested logs to container IDs. Record the gap and inspect status and Events.'
}
$c | Select-Object name,ready,restartCount,imageID
$c.state | ConvertTo-Json -Depth 4
$c.lastState.terminated | Select-Object reason,exitCode,signal,startedAt,finishedAt
kubectl --context $ctx -n $ns logs $pod -c $container --since=30m --timestamps --tail=200 --limit-bytes=65536
if ($LASTEXITCODE -ne 0) { throw "Current log request failed. Record the evidence gap." }
if ($c.lastState.terminated) {
    kubectl --context $ctx -n $ns logs $pod -c $container --previous --timestamps --tail=100 --limit-bytes=32768
    if ($LASTEXITCODE -ne 0) { throw "Previous log request failed. Check log retention." }
}
$check = Get-Ch056Pod
$latest = $check.status.containerStatuses | Where-Object { $_.name -eq $container }
if ($check.metadata.uid -ne $podUid -or !$latest -or
    $latest.lastState.terminated.containerID -cne $c.lastState.terminated.containerID -or
    $latest.restartCount -ne $c.restartCount -or $latest.containerID -cne $c.containerID) {
    throw "Identity or restart count changed. Recheck log attribution."
}
```

`--previous` requests the most recent terminated instance of that named container if retained. Rotation can remove earlier lines even within the requested window. Search the central log store by UID, container and UTC interval when local logs are incomplete. Check `initContainerStatuses` separately when initialization stalls.

**Distinguish three outcomes.** A container reported as OOMKilled needs memory investigation. Check the cgroup limit, kernel or runtime records and node pressure. Exit 137 alone cannot identify an OOM. A node-pressure eviction terminates the Pod and can leave a Failed Pod with reason Evicted. An application exiting with a nonzero code can restart inside the same Pod. CrashLoopBackOff describes the delay between attempts.

## 7. Lab 4 — Analyze Kubernetes Events

Use the core v1 API and the UID captured in Lab 1. The result can include multiple Event objects about the same Pod.

```powershell
$eventPath = "/api/v1/namespaces/$ns/events?fieldSelector=involvedObject.uid%3D$podUid"
$events = kubectl --context $ctx get --raw $eventPath
if ($LASTEXITCODE -ne 0) { throw "Event query failed" }
($events | ConvertFrom-Json).items | Select-Object type,reason,count,eventTime,lastTimestamp,series
```

An Event series summarizes occurrences up to its latest report. Use `series.lastObservedTime` when present, then legacy `lastTimestamp`. If only `eventTime` exists it denotes the **first** observation. Use legacy `firstTimestamp` when only the initial legacy observation is available. Creation time describes API storage. Never present it as exact incident onset. Missing Events can reflect expiry or incomplete reporting. Avoid adding counts from repeated reads of the same Event.

### Optional UTC timeline helper

Save as `event_timeline.py` and use Python 3.11 or newer. This helper processes the core v1 list above, filters by UID again, labels the timestamp source and omits free-text messages. For this lab, a missing count on a single occurrence defaults to one. A series needs a positive integer count. Treat malformed counts as an evidence gap. The separate events.k8s.io/v1 schema uses `regarding` and different legacy field names.

```python
import json
import sys
from datetime import datetime, timezone


def timeline(document, uid):
    if not uid or document.get("apiVersion") != "v1" or document.get("kind") != "EventList":
        raise ValueError("Expected a core v1 EventList and a Pod UID")
    rows = []
    for event in document["items"]:
        ref = event.get("involvedObject", {})
        if ref.get("kind") != "Pod" or ref.get("uid") != uid:
            continue
        series = event.get("series") or {}
        choices = [
            ("series-last", series.get("lastObservedTime")),
            ("legacy-last", event.get("lastTimestamp")),
            ("first", event.get("eventTime")),
            ("legacy-first", event.get("firstTimestamp")),
            ("created", event["metadata"].get("creationTimestamp")),
        ]
        label, raw = next(((k, v) for k, v in choices if v), ("unknown", None))
        stamp = None
        if raw:
            dt = datetime.fromisoformat(raw)
            if dt.utcoffset() is None:
                raise ValueError("Timestamp requires a UTC offset")
            stamp = dt.astimezone(timezone.utc).isoformat(timespec="microseconds")
        count = series.get("count") if series else event.get("count")
        if count is None and not series:
            count = 1
        if type(count) is not int or count < 1:
            raise ValueError("Missing or invalid Event occurrence count")
        rows.append((stamp, label, event.get("reason", ""), count))
    return sorted(rows, key=lambda r: (r[0] is None, r[0]))


if __name__ == "__main__":
    for row in timeline(json.load(sys.stdin), sys.argv[1]):
        print(*row, sep="\t")
```

```powershell
# Preserve Unicode in the JSON sent to Python, including on Windows PowerShell.
$priorEncoding = $OutputEncoding
try {
    $OutputEncoding = [Text.UTF8Encoding]::new($false)
    $events | python -X utf8 .\event_timeline.py $podUid
    if ($LASTEXITCODE -ne 0) { throw "Timeline processing failed" }
} finally {
    $OutputEncoding = $priorEncoding
}
```

Output columns are UTC timestamp, source, reason and reported occurrences. Unknown times sort last. Empty output means no matching records were returned. Use the timestamps to locate the relevant log window.

| Event/reason | Investigation path |
|---|---|
| FailedScheduling | Requests, taints, affinity, topology and PVC binding |
| BackOff | Read the message to distinguish a restart from an image retry |
| Unhealthy | Probe path, timeout, dependency, CPU pressure |
| FailedMount | CSI, PVC, PV zone affinity, credentials |
| Failed or BackOff during pull | Check waiting reasons ErrImagePull and ImagePullBackOff, registry access and image name |
| Evicted | Node pressure, eviction threshold |
| Killing | Lifecycle termination reason and controller actions |

**Caution:** an Event describes an observed condition, not necessarily the root cause. A `FailedScheduling` Event can coexist with an independent application error.

## 8. Lab 5 — Correlate workload, node and controller evidence

Follow controller references instead of inferring ownership from a Pod name. This example applies to Deployment Pods. For a StatefulSet or Job, follow its actual owner and record its UID.

```powershell
$owner = $p.metadata.ownerReferences | Where-Object { $_.controller }
$owner | Select-Object kind,name,uid
if ($owner.kind -eq 'ReplicaSet') {
    $raw = kubectl --context $ctx -n $ns get rs $owner.name -o json
    if ($LASTEXITCODE -ne 0) { throw "ReplicaSet unavailable" }
    $rs = $raw | ConvertFrom-Json
    if ($rs.metadata.uid -ne $owner.uid) { throw "ReplicaSet replaced" }
    $rs.metadata.ownerReferences | Where-Object { $_.controller } | Select-Object kind,name,uid
    $rs.metadata.annotations.'deployment.kubernetes.io/revision'
}
if ($p.spec.nodeName) {
    $raw = kubectl --context $ctx get node $p.spec.nodeName -o json
    if ($LASTEXITCODE -ne 0) { throw "Node inventory unavailable" }
    $node = $raw | ConvertFrom-Json
    $node.status.conditions | Select-Object type,status,reason,lastTransitionTime
}
```

Compare the ReplicaSet revision with rollout records and the image ID actually running. A node condition's last transition time is the latest change of that condition. Use historical monitoring for earlier transitions.

### Timeline example

| Time (UTC) | Evidence | Interpretation |
|---|---|---|
| 10:02 | Deployment revision changed | Candidate triggering change |
| 10:03 | Pods start failing readiness | Traffic capacity decreases |
| 10:04 | Node CPU saturation rises | Possible contention |
| 10:05 | App p95 increases and 5xx rise | Customer-visible impact |
| 10:06 | Pods restart | Consequence or additional cause |

**Expected:** a hypothesis with timestamps and cross-signal support. Do not claim causation merely because two metrics moved at the same time.

## 9. Lab 6 — Investigate a scheduling and resource-pressure incident

**Scenario:** a Deployment has two Pending Pods, one existing Pod is OOMKilled, and a node has MemoryPressure. Perform read-only triage:

```powershell
kubectl --context $ctx -n $ns get pods --field-selector=status.phase=Pending -o wide
kubectl --context $ctx -n $ns get replicasets
kubectl --context $ctx -n $ns get resourcequota
kubectl --context $ctx -n $ns get pvc
```

Repeat Labs 1–4 for each affected UID. Check `PodScheduled` and `spec.nodeName` before choosing a branch.

| Observation | Next check |
|---|---|
| No Pod created for a desired replica | Inspect ReplicaSet FailedCreate Events and admission responses. A quota violation can reject creation with HTTP 403. |
| Pending, unassigned, PodScheduled=False | Read FailedScheduling details for requests, affinity, untolerated taints or volume binding. |
| Pending, assigned | Check init containers, image pulls, volume mounts and sandbox networking. |
| Running after an OOM | Align the previous termination with that node's memory and workload history. |

**Decision example.** If a replacement requests 2 GiB and each eligible node has only 1 GiB of uncommitted allocatable memory, the replacement cannot span nodes. Investigate capacity or a reviewed request change. This establishes a placement constraint. It does not explain the earlier OOM. A rollback needs separate evidence linking a revision to the regression.

### Required decisions

1. Determine whether Pending Pods are blocked by memory requests, taints, affinity, PV or image issues.
2. Inspect actual memory usage, memory limits, restarts and node pressure.
3. Check for recent rollout, batch-job or autoscaler changes.
4. Distinguish OOMKilled from eviction and application crash.
5. Determine whether capacity expansion, workload rollback, right-sizing or traffic mitigation is safest.
6. Verify error rate, latency and Ready endpoints after remediation.

**Expected:** an incident triage record with evidence and a safe remediation decision; do not increase limits or delete Pods blindly.

## 10. Lab 7 — Isolated observability failure demonstration

**Optional staging-only exercise.** Use a separate PowerShell session on a disposable Linux cluster. Verify the context, permission to create and delete the dedicated namespace and permission to create and read Pods, logs and Events. Stop if the namespace already exists. Save the Pod as `ch056-failure.yaml`.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: intentional-failure
  namespace: ch056
spec:
  automountServiceAccountToken: false
  nodeSelector:
    kubernetes.io/os: linux
  activeDeadlineSeconds: 180
  restartPolicy: Always
  containers:
    - name: demo
      image: busybox:1.36
      command: ["/bin/sh", "-c", "echo 'simulated application failure'; exit 42"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits:
          cpu: 100m
          memory: 64Mi
```

```powershell
$lab = 'REPLACE_WITH_VERIFIED_STAGING_CONTEXT'
$created = kubectl --context $lab create namespace ch056 -o json
if ($LASTEXITCODE -ne 0) { throw "Namespace creation failed" }
$labUid = ($created | ConvertFrom-Json).metadata.uid
if (!$labUid) { throw "Missing namespace UID" }
$raw = kubectl --context $lab -n ch056 create -f .\ch056-failure.yaml -o json
if ($LASTEXITCODE -ne 0) { throw "Inspect setup and perform cleanup" }
$demoUid = ($raw | ConvertFrom-Json).metadata.uid
if (!$demoUid) { throw "Missing Pod UID" }
$timer = [Diagnostics.Stopwatch]::StartNew()
do {
    Start-Sleep -Seconds 3
    $raw = kubectl --context $lab --request-timeout=10s -n ch056 get pod intentional-failure -o json
    if ($LASTEXITCODE -ne 0) { throw "Read failed. Check context before cleanup" }
    $demo = $raw | ConvertFrom-Json
    if ($demo.metadata.uid -ne $demoUid) { throw "Demo Pod replaced" }
    $status = $demo.status.containerStatuses | Where-Object { $_.name -eq 'demo' }
    $status | Select-Object restartCount,state,lastState | ConvertTo-Json -Depth 5
} until (($status.restartCount -ge 1 -and $status.lastState.terminated.exitCode -eq 42) -or $timer.Elapsed.TotalSeconds -ge 90)
kubectl --context $lab -n ch056 get events --field-selector "involvedObject.uid=$demoUid"
if ($timer.Elapsed.TotalSeconds -gt 90 -or $status.restartCount -lt 1 -or
    !$status.lastState.terminated.containerID -or $status.lastState.terminated.exitCode -ne 42) {
    throw "Restart evidence incomplete within 90 seconds. Inspect and clean up the lab."
}
if ($status.restartCount -ge 1) {
    kubectl --context $lab -n ch056 logs intentional-failure -c demo --previous --timestamps --tail=30
    if ($LASTEXITCODE -ne 0) { throw "Previous log unavailable. Record the gap and clean up." }
    $raw = kubectl --context $lab -n ch056 get pod intentional-failure -o json
    if ($LASTEXITCODE -ne 0) { throw "Cannot confirm identity after logs" }
    $check = $raw | ConvertFrom-Json
    $latest = $check.status.containerStatuses | Where-Object { $_.name -eq 'demo' }
    if ($check.metadata.uid -ne $demoUid -or !$latest -or $latest.restartCount -ne $status.restartCount -or
        $latest.lastState.terminated.containerID -ne $status.lastState.terminated.containerID) {
        throw "Log attribution changed. Record the gap and clean up."
    }
}
```

**Expected evidence** — the same Pod UID, a restart count of at least one, exit code 42 and the previous log line `simulated application failure`. If any is missing, record the gap. Scheduling or image retrieval can consume the observation window. BackOff timing varies. The process exits deliberately and does not exhaust memory. The active deadline limits runtime after Pod start. It does not delete the namespace or guarantee scheduling.

### Cleanup after success or failure

Use only the original staging session. Check the namespace contains solely the disposable exercise and its normal system-created resources. Namespace deletion removes all contents.

```powershell
kubectl --context $lab -n ch056 get pods
$uid = kubectl --context $lab get namespace ch056 -o jsonpath='{.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$labUid -or $uid -ne $labUid) { throw "Verify namespace identity" }
kubectl --context $lab delete namespace ch056 --timeout=120s
```

## 11. Metrics collection architecture and retention

### Metrics Server

Provides resource metrics for HPA/VPA integrations and `kubectl top` where configured. It is not a full observability backend.

### Prometheus

Scrapes instrumented application, node, kube-state-metrics and control-plane endpoints where exposed. Supports time-series queries and alert rules. Design labels, scrape intervals, retention and remote storage for scale and cost.

### kube-state-metrics

Exposes Kubernetes object-state metrics (desired replicas, Pod phases, resource requests and other API object status). It does **not** replace node resource metrics or application request instrumentation.

### Log aggregation

Use a supported collector (for example Fluent Bit, Vector or OpenTelemetry Collector) to forward container logs to a centralized backend. Define log rotation, retention, indexing, access control, redaction and ingestion-failure monitoring.

### Events

Use Event collectors/exporters if longer history is required. Events are ephemeral and best-effort, so they should complement, not replace, durable monitoring and audit logs.

## 12. Production alerting and dashboards

| Layer | Recommended signal | Alerting objective |
|---|---|---|
| API server | Request errors/latency | Detect control-plane unavailability |
| Node | Ready, pressure, CPU/memory, filesystem | Detect resource and scheduling risk |
| Workload | Ready versus desired replicas, restart trend | Detect availability regression |
| Application | Request success, p95/p99, queue depth | Detect customer impact |
| Scheduling | Pending Pods, unschedulable reasons | Detect capacity/configuration failures |
| Storage | PV capacity, CSI failures, latency | Detect mount and I/O incidents |
| Logs | Collector backlog/drop rate | Detect blind spots |
| Events | Critical reasons and trends | Enrich diagnosis |

For example, 40 server errors among 2,000 eligible requests give a 2% error rate in that window. Aggregate error and request counts before dividing. For p95, aggregate compatible histogram buckets before computing the percentile. Averaging per-Pod percentiles can obscure a busy, slow replica. Keep request IDs in logs or traces to avoid unbounded metric labels.

Set thresholds from measured baselines, service SLOs and error budgets. Avoid paging on every transient restart or Warning Event; alert on sustained customer-impacting conditions and actionable infrastructure failures.

## 13. Troubleshooting matrix

| Symptom | Metrics | Logs | Events / other |
|---|---|---|---|
| Pod OOMKilled | Working set and limit | Previous container | Last termination reason |
| High CPU latency | CPU and throttling | Request timing | Node pressure if any |
| Pods Pending | Allocatable and requests | Scheduler logs if accessible | FailedScheduling |
| Pod CrashLoopBackOff | Restart count | Previous container | BackOff |
| ImagePullBackOff | Registry/network | Runtime/kubelet | Pull failure message |
| PVC mount failure | CSI and storage metrics | CSI controller/node | FailedMount |
| Probe failures | App latency and CPU | App startup/errors | Unhealthy |
| API timeout | API latency/error | API/controller logs | Independent control-plane metrics |

## 14. Incident investigation runbook

### Phase A — Scope

1. Confirm incident window, timezone, cluster, namespace, workload and customer impact.
2. Record current API health and node/workload status.
3. Identify recent changes and known batch/maintenance windows.

### Phase B — Correlate

1. Compare application SLIs with infrastructure metrics.
2. Review current and previous container logs with timestamps.
3. Inspect Pod/Node Events and controller conditions.
4. Map affected Pods to nodes, zones, ReplicaSets and PVCs.
5. Form competing hypotheses and gather discriminating evidence.

### Phase C — Mitigate

1. Choose the lowest-risk mitigation supported by evidence.
2. Protect stateful quorum and avoid blind force deletion.
3. Validate application request success, latency, readiness and data safety.
4. Continue monitoring after recovery and record unresolved risks.

### Phase D — Close

Capture timeline, contributing factors, root-cause confidence, missing telemetry, follow-up owners and SLO impact. Maintain a blameless distinction between observed facts and hypotheses.

## 15. Acceptance checklist

- [ ] Cluster context and investigation window recorded.
- [ ] Metrics Server availability and limitations understood.
- [ ] CPU/memory usage compared with requests and limits.
- [ ] Current and previous container logs inspected safely.
- [ ] Events interpreted with retention and aggregation limitations.
- [ ] Pod restarts, OOM, eviction and scheduling errors distinguished.
- [ ] Application, Node and controller evidence correlated.
- [ ] Isolated failure lab completed or explicitly marked not executed.
- [ ] Monitoring, log retention and access controls documented.
- [ ] Alerting mapped to SLIs/SLOs and actionable conditions.
- [ ] Incident runbook and evidence package produced.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft — full runtime validation and independent technical review pending.

## 16. References

- [Kubernetes Observability](https://kubernetes.io/docs/concepts/cluster-administration/observability/)
- [Resource Metrics Pipeline](https://kubernetes.io/docs/tasks/debug/debug-cluster/resource-metrics-pipeline/)
- [kubectl top](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_top/)
- [kubectl logs](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_logs/)
- [Debug Running Pods](https://kubernetes.io/docs/tasks/debug/debug-application/debug-running-pod/)
- [Kubernetes Events](https://kubernetes.io/docs/reference/kubernetes-api/core/event-v1/)
- [Prometheus Documentation](https://prometheus.io/docs/introduction/overview/)
- [Event field selectors](https://kubernetes.io/docs/concepts/overview/working-with-objects/field-selectors/)
- [Container log retention](https://kubernetes.io/docs/concepts/cluster-administration/logging/)
- [Node-pressure eviction](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/)
- [Pod lifecycle and restarts](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)
- [Container resource management](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Authorization checks](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [Resource quotas](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [Kubernetes object state metrics](https://kubernetes.io/docs/concepts/cluster-administration/kube-state-metrics/)

---

[← Previous · 055](055-high-availability-failure-simulation-project.md) · [Chapter index](../README.md) · [Next · Chapter 057 — Metrics Server and Prometheus →](057-metrics-server-and-prometheus.md)
