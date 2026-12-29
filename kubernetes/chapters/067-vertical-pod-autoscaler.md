# Chapter 067 — Vertical Pod Autoscaler

**Track:** Kubernetes Administration · **Part 14 — Autoscaling and Capacity Management**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators and platform engineers  
**Prerequisites:** Chapter 066; kubectl; Windows PowerShell; isolated staging environment; VPA components installed for executable labs

## 1. Production scenario

A Kubernetes application has been configured with CPU requests of 2 cores and memory requests of 8 GiB per Pod, yet typical usage is much lower. Meanwhile, a separate worker repeatedly experiences memory pressure during batch processing. The team needs reliable resource recommendations without unexpectedly restarting critical Pods or exceeding node capacity.

**Goal:** understand how Vertical Pod Autoscaler (VPA) recommends and, when configured, adjusts CPU/memory requests; adopt it safely through recommendation-only evaluation, staging validation and controlled rollout.

### Learning objectives

1. Explain VPA architecture: recommender, updater, admission controller and metrics history.
2. Distinguish resource requests, limits, observed utilization and VPA recommendations.
3. Interpret `lowerBound`, `target`, `upperBound` and `uncappedTarget`.
4. Configure recommendation-only VPA and resource policies.
5. Understand `Off`, `Initial`, `Recreate`, `InPlace` and `InPlaceOrRecreate` update modes and version support.
6. Evaluate Pod disruption, eviction, scheduling, PDBs and stateful quorum.
7. Plan VPA alongside HPA and node autoscaling.
8. Apply production SRE/DBRE capacity and rollback controls.

## 2. How a recommendation reaches a Pod

VPA is a separately installed add-on. Its CustomResourceDefinition (CRD) defines the API. A namespaced VerticalPodAutoscaler object identifies a workload and stores its policy and status. A served API alone proves neither controller health nor metrics availability.

1. The **recommender** uses container usage samples and history to estimate requests. The standard setup uses the resource metrics API and can retain historical aggregates in checkpoints. OOM events may influence memory recommendations.
2. The **admission webhook** can adjust resources when a matching Pod is created, even during a routine rollout. The Deployment template can therefore differ from a live Pod.
3. The **updater** evaluates existing Pods in active modes. It can request a resize or evict a Pod according to policy. After eviction the workload controller creates a replacement, which passes through admission and scheduling again.

In `Off` mode the first step still runs. Inspect status to learn what VPA recommends and inspect Pod specs to learn what Kubernetes actually admitted. VPA does not rewrite the Deployment template.

## 3. Requests, limits and scheduling

- **CPU request:** scheduler capacity reservation and CPU share weighting.
- **Memory request:** scheduler capacity reservation and a factor in eviction behavior.
- **CPU limit:** throttling ceiling where enforced.
- **Memory limit:** container memory ceiling, potentially causing OOM kills.
- **VPA target:** recommended request value based on observed workload behavior and policy.

### Example

| Resource | Existing request | Observed pattern | Illustrative VPA target |
|---|---:|---:|---:|
| CPU | 2000m | 200–500m | 600m |
| Memory | 8 GiB | 2–3 GiB | 4 GiB |

These are fictional numbers for learning. Do not apply them without workload-specific measurements and burst analysis.

## 4. Lab 1 — Check the installed API

Use one PowerShell session and a disposable staging cluster. Confirm the context and API endpoint with the platform owner. Stop on any failed prerequisite. The lab requires permission to create a fresh namespace and manage the two namespaced objects below.

```powershell
kubectl config get-contexts
$lab = Read-Host 'Enter the approved staging context'
if ([string]::IsNullOrWhiteSpace($lab)) { throw 'Context required' }
kubectl --context $lab cluster-info
if ($LASTEXITCODE -ne 0) { throw 'Check cluster access' }
kubectl --context $lab explain verticalpodautoscaler.spec.updatePolicy.updateMode '--api-version=autoscaling.k8s.io/v1'
if ($LASTEXITCODE -ne 0) { throw 'Check VPA API discovery and access' }
kubectl --context $lab explain verticalpodautoscaler.spec.resourcePolicy.containerPolicies.controlledValues '--api-version=autoscaling.k8s.io/v1'
if ($LASTEXITCODE -ne 0) { throw 'Check resource policy support' }
```

Confirm the installed VPA release, recommender health and metrics source with the operator. If discovery fails, distinguish missing permissions from a missing API. Use the worked examples if the add-on is unavailable. Keep cluster-wide installation outside this exercise.

## 5. Lab 2 — Define the baseline

Prepare one row per container. Record the image, time window, traffic level, requests, limits, usage percentiles, peak working set, throttling, restarts, OOM events and customer latency. Include startup, normal traffic, peak load and recovery. A single `kubectl top` sample cannot capture these phases.

For the scenario in section 3, moving from 2000m to 600m releases 1400m of requested CPU per Pod. Moving from 8 GiB to 4 GiB releases 4 GiB of requested memory. Actual consumption and the cloud bill could stay unchanged. Check whether smaller requests would still deliver the latency objective under contention.

## 6. Lab 3 — Create an isolated workload

After verifying the endpoint, create a new namespace. Stop if it already exists. Never reuse an existing namespace for this lab.

```powershell
$nsUid = kubectl --context $lab create namespace ch067 -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$nsUid) { throw 'Fresh namespace required' }
function Confirm-Ch067Namespace {
    $id = kubectl --context $lab get namespace ch067 -o 'jsonpath={.metadata.uid}'
    if ($LASTEXITCODE -ne 0 -or !$nsUid -or $id -ne $nsUid) { throw "Namespace mismatch" }
}
kubectl --context $lab -n ch067 get 'limitrange,resourcequota'
```

Save `ch067-workload.yaml`. The sleeping worker provides a low-usage baseline. It cannot simulate a production batch peak.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: vpa-demo
  namespace: ch067
spec:
  replicas: 2
  selector:
    matchLabels:
      app: vpa-demo
  template:
    metadata:
      labels:
        app: vpa-demo
    spec:
      automountServiceAccountToken: false
      nodeSelector:
        kubernetes.io/os: linux
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: worker
          image: busybox:1.36
          command: ["sleep", "3600"]
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop: ["ALL"]
          resources:
            requests:
              cpu: 200m
              memory: 128Mi
            limits:
              cpu: 500m
              memory: 256Mi
```

```powershell
Confirm-Ch067Namespace
$workloadUid = kubectl --context $lab -n ch067 create -f .\ch067-workload.yaml -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$workloadUid) { throw "Missing workload creation UID. Inspect partial setup." }
kubectl --context $lab -n ch067 rollout status deployment/vpa-demo '--timeout=120s'
if ($LASTEXITCODE -ne 0) { throw 'Inspect Pods and events' }
kubectl --context $lab -n ch067 get pods -l app=vpa-demo -o yaml
kubectl --context $lab -n ch067 top pods --containers
```

Expect two Ready Pods. Record each UID, restart count and admitted resources. Metrics can lag startup. Retry after a collection interval and investigate persistent gaps. The kubelet normally restarts each worker in the same Pod when sleep exits under the default Always restart policy, so clean up promptly.

## 7. Lab 4 — Configure recommendation-only VPA

**Requires installed VPA CRD and recommender.** Save `ch067-vpa.yaml`:

```yaml
apiVersion: autoscaling.k8s.io/v1
kind: VerticalPodAutoscaler
metadata:
  name: vpa-demo
  namespace: ch067
spec:
  targetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: vpa-demo
  updatePolicy:
    updateMode: "Off"
  resourcePolicy:
    containerPolicies:
      - containerName: worker
        minAllowed:
          cpu: 50m
          memory: 64Mi
        maxAllowed:
          cpu: 500m
          memory: 256Mi
        controlledValues: RequestsOnly
        controlledResources: ["cpu", "memory"]
```

```powershell
kubectl --context $lab -n ch067 create '--dry-run=server' -f .\ch067-vpa.yaml
if ($LASTEXITCODE -ne 0) { throw 'Check schema and admission' }
Confirm-Ch067Namespace
$vpaUid = kubectl --context $lab -n ch067 create -f .\ch067-vpa.yaml -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$vpaUid) { throw "Missing vpa creation UID. Inspect partial setup." }
kubectl --context $lab -n ch067 get vpa vpa-demo
kubectl --context $lab -n ch067 describe vpa vpa-demo
kubectl --context $lab -n ch067 get vpa vpa-demo -o yaml
```

**Expected:** VPA remains recommendation-only and does not automatically evict Pods. Recommendations may be absent initially until sufficient usage history is collected. If no recommendation appears, inspect VPA components and metrics availability rather than forcing Pod restarts.

## 8. Lab 5 — Interpret VPA recommendations

A typical VPA status contains a recommendation per container:

```yaml
status:
  recommendation:
    containerRecommendations:
      - containerName: worker
        lowerBound:
          cpu: 100m
          memory: 96Mi
        target:
          cpu: 500m
          memory: 192Mi
        upperBound:
          cpu: 500m
          memory: 256Mi
        uncappedTarget:
          cpu: 650m
          memory: 192Mi
```

This hypothetical busy worker needs review. Its raw CPU estimate of 650m exceeds the 500m policy ceiling by 150m. Memory at 192Mi fits inside 64–256Mi and passes through unchanged. The sleeping demo may instead produce values near the floor. A capped target can hide demand, especially if throttling already suppresses measured usage.

### Meaning

| Field | Interpretation |
|---|---|
| `target` | Recommended resource request after applicable constraints |
| `lowerBound` | Below this estimate performance risk rises. It is no guarantee of stability. |
| `upperBound` | Above this estimate requests may be wasteful. This is no enforced limit. |
| `uncappedTarget` | Recommendation before configured min/max policy caps |

```powershell
Confirm-Ch067Namespace
$raw = kubectl --context $lab -n ch067 get deployment vpa-demo -o json
if ($LASTEXITCODE -ne 0) { throw "Cannot verify target" }
$target = $raw | ConvertFrom-Json -ErrorAction Stop
$raw = kubectl --context $lab -n ch067 get vpa vpa-demo -o json
if ($LASTEXITCODE -ne 0) { throw "Cannot verify VPA" }
$vpa = $raw | ConvertFrom-Json -ErrorAction Stop
$ref = $vpa.spec.targetRef
if (!$workloadUid -or $target.metadata.uid -ne $workloadUid -or $target.metadata.deletionTimestamp -or
    !$vpaUid -or $vpa.metadata.uid -ne $vpaUid -or $vpa.metadata.deletionTimestamp -or
    $vpa.spec.updatePolicy.updateMode -cne 'Off' -or $ref.apiVersion -cne 'apps/v1' -or
    $ref.kind -cne 'Deployment' -or $ref.name -cne 'vpa-demo') { throw "Target or policy changed" }
$conditions = @($vpa.status.conditions)
$provided = @($conditions | Where-Object { $_.type -ceq 'RecommendationProvided' -and $_.status -ceq 'True' })
$blocked = @($conditions | Where-Object {
    $_.type -in 'NoPodsMatched','ConfigUnsupported' -and $_.status -eq 'True'
})
if ($provided.Count -ne 1 -or $blocked.Count) { throw 'Inspect VPA conditions before using a recommendation' }
if ($conditions | Where-Object { $_.type -eq 'LowConfidence' -and $_.status -eq 'True' }) {
    Write-Warning 'Low confidence. Gather representative history before considering a resource change.'
}
$worker = @($vpa.status.recommendation.containerRecommendations | Where-Object containerName -eq worker)
if ($worker.Count -ne 1 -or !$worker[0].target.cpu -or !$worker[0].target.memory) {
    throw "Worker recommendation incomplete. Check history and section 13 before scoring."
}
$worker[0] | ConvertTo-Json -Depth 6
kubectl --context $lab -n ch067 describe vpa vpa-demo
```

The lab requires explicit RecommendationProvided evidence. If a different implementation omits this condition, check its documented status contract and mark this check unverified. A status value alone does not prove recent input samples. Repeat the Pod inspection from section 6. A new status alone should leave requests and UIDs unchanged in `Off`. Investigate other controllers or rollouts if they differ.

**Expected:** compare recommendation with real traffic, memory peaks and application performance. A recommendation is an input to engineering judgment, not an automatic production change authorization.

## 9. Lab 6 — Evaluate VPA update modes and disruption

| Update mode | Operational behavior | Production consideration |
|---|---|---|
| `Off` | Recommendation only | Preferred starting point |
| `Initial` | Applies on Pod creation | No proactive eviction for resizing |
| `Recreate` | Updates through Pod replacement/eviction | Disruption and rescheduling risk |
| `InPlaceOrRecreate` | Attempts in-place resize, may recreate | Version and feature support required |
| `InPlace` | Updates at creation and attempts resize without eviction fallback | Only on releases with support enabled. An infeasible change can remain unapplied. |

Upstream deprecates `Auto` (currently equivalent to `Recreate`). Set the mode explicitly. Verify CRD, controller feature gates, API server and kubelet support together. In-place resizing preserves Pod QoS class and may restart a container under its resize policy. Compare Pod spec with container status resources, resize conditions and restart counts before declaring success.

A PodDisruptionBudget (PDB) can block a voluntary eviction. It cannot guarantee replacement placement, protect against every restart or establish database health.

### Disruption gates

Before enabling automated updates:

1. Confirm PodDisruptionBudget and sufficient healthy replicas.
2. Verify readiness, graceful shutdown and termination behavior.
3. Confirm node capacity for recommended requests.
4. Assess storage attach/detach and topology constraints.
5. Validate database quorum, replication lag and failover semantics.
6. Establish rollback and observation window.
7. Check VPA updater behavior against PDBs and deployment policies.

**Do not enable automated eviction for production databases as a generic rightsizing exercise.**

## 10. Lab 7 — Analyze resource policy and limit behavior

Review this alternative fragment under VPA `spec` on paper. Identify why it is unsafe for the worker before reading the answer.

```yaml
resourcePolicy:
  containerPolicies:
    - containerName: worker
      mode: "Auto"
      minAllowed:
        cpu: 100m
        memory: 128Mi
      maxAllowed:
        cpu: "2"
        memory: 2Gi
      controlledResources:
        - cpu
        - memory
      controlledValues: RequestsOnly
```

### Policy controls

- `minAllowed` prevents recommendations below an approved floor.
- `maxAllowed` caps recommendations.
- `controlledResources` selects CPU and/or memory.
- `controlledValues: RequestsOnly` modifies requests rather than requests and limits, where supported.
- Container policy `mode: Off` can exclude a container from VPA resource adjustments.

**Answer.** This policy allows a request of 2 CPU and 2Gi against fixed limits of 500m and 256Mi. Kubernetes requires each request to fit its limit. Keep the section 7 ceilings or review higher limits separately. Container policy `Auto` selects participation and is distinct from the deprecated update mode.

The upstream default `RequestsAndLimits` can scale existing limits proportionally. With a request of 200m and limit of 500m, a new request of 400m implies a 1000m limit at the same ratio before admission constraints. Check LimitRange, ResourceQuota and the resulting Pod. Policy bounds constrain requests, so they do not establish a hard usage ceiling.

## 11. Lab 8 — VPA and HPA interaction

HPA typically changes **replica count**; VPA changes **resource requests**. Running both on the same workload can be appropriate or problematic depending on metrics and versions.

### Common conflict

If HPA scales on CPU utilization relative to CPU requests while VPA changes CPU requests, the denominator changes. This can cause feedback and unstable scaling decisions.

At 150m usage per Pod, changing every CPU request from 200m to 400m moves utilization from 75% to 37.5%. With four Ready replicas and a 60% target, the simplified HPA calculation changes from ceil(4 × 75 / 60) = 5 to ceil(4 × 37.5 / 60) = 3. The calculation above uses the exact fraction for teaching. The upstream utilization helper discussed in Chapter 066 uses 37% after integer truncation, which still gives three in this example. This assumes complete metrics and ignores stabilization and scaling policies. Traffic has not changed.

### Safer design patterns

| Workload | Candidate approach |
|---|---|
| CPU-based HPA | VPA Off for CPU recommendations, or carefully separate resource ownership |
| HPA on external queue depth | VPA for requests, with tested interactions |
| Batch Job | VPA recommendations or Initial mode |
| Stateful database | Recommendation-only, reviewed maintenance |
| Stable background service | VPA Initial/Recreate after disruption testing |

**Rule:** avoid independent controllers fighting over the same effective scaling signal. Confirm interactions with installed HPA/VPA versions and resource ownership.

## 12. Lab 9 — VPA and node capacity planning

Assume a Deployment has 10 replicas. VPA recommends changing each Pod request from 500m CPU/1Gi memory to 1000m CPU/2Gi memory.

```text
Before:
  CPU requested = 10 × 0.5 = 5 vCPU
  Memory requested = 10 × 1 GiB = 10 GiB

After:
  CPU requested = 10 × 1 = 10 vCPU
  Memory requested = 10 × 2 GiB = 20 GiB

Increase:
  +5 vCPU and +10 GiB requested
```

### Operational implications

- Scheduler must find sufficient allocatable capacity.
- Cluster Autoscaler or Karpenter may need to provision nodes.
- Larger Pod requests can reduce bin-packing efficiency.
- Node quotas, subnet IPs, instance limits and zone constraints can block scheduling.
- Stateful volume topology may prevent placement on a new node.
- VPA recommendations can increase cost or expose hidden capacity shortages.

For a separate Deployment rollout with two surge Pods, budget up to 12 × 1 CPU and 12 × 2 GiB = 12 CPU and 24 GiB if all use the new size. Account separately for terminating Pods, sidecars and overhead. VPA eviction itself does not initiate a Deployment surge. Even 3 GiB free across three eligible nodes with 1 GiB each cannot place one 2 GiB Pod.

## 13. Lab 10 — Troubleshoot missing or unexpected recommendations

```powershell
kubectl --context $lab -n ch067 get vpa vpa-demo -o yaml
kubectl --context $lab -n ch067 describe vpa vpa-demo
kubectl --context $lab -n ch067 get pods -o wide
kubectl --context $lab -n ch067 top pods --containers
kubectl --context $lab -n ch067 get events '--sort-by=.metadata.creationTimestamp'
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
```

### Troubleshooting matrix

| Symptom | Likely cause | First investigation |
|---|---|---|
| VPA CRD missing | VPA not installed | Platform add-on inventory |
| No recommendations | Insufficient history or recommender issue | VPA status/logs, metrics |
| Recommendations at maxAllowed | Policy cap reached | Compare uncappedTarget |
| Unexpectedly high memory | Bursty workload or memory retention | Working set history |
| Updater not changing Pods | Off/Initial mode, PDB, updater issue | Update mode and Events |
| Replacement Pods Pending | Increased requests exceed capacity | Scheduler/node autoscaler |
| OOM after rightsizing | Limit too low or memory spike | Termination reason and peak memory |
| HPA instability | CPU request changes affect utilization | HPA/VPA metric interaction |

**Expected:** distinguish recommendation quality from application behavior and scheduler constraints.

## 14. Lab 11 — Stateful database adoption tabletop

**Scenario:** a PostgreSQL StatefulSet has three replicas across zones. VPA recommends increasing memory requests by 50% and decreasing CPU requests by 30%. A maintenance window is proposed to enable automated updates.

### Required review

1. Identify leader/primary and replica roles.
2. Verify synchronous/asynchronous replication and failover ownership.
3. Check quorum, replica lag and transaction durability.
4. Confirm PodDisruptionBudget and storage zone affinity.
5. Estimate capacity after changing requests.
6. Review memory usage, shared buffers, OS cache and OOM history.
7. Choose recommendation-only, manual rolling change or controlled automation.
8. Define maintenance approval, backup, rollback and acceptance tests.

Three PostgreSQL Pods alone establish no replication or election guarantee. With 4Gi and 1 CPU requested per Pod, the proposal yields 6Gi and 700m each, or 18Gi and 2100m total. Check the leader and followers separately. Confirm the operator’s failover rules, synchronous standby availability and recovery objectives. Stop if replication lag breaches the agreed threshold or a replacement cannot mount its volume.

**Expected:** recommendation-only remains the default until database-specific safety, failover and performance validation are complete.

## 15. Lab 12 — Production rightsizing incident tabletop

**Scenario:** a team enables VPA Recreate mode for an API Deployment. Pods are evicted for request updates, replacements remain Pending due to capacity, and customer p95 latency rises. HPA simultaneously requests more replicas.

### Investigation tasks

1. Establish customer impact and incident timeline.
2. Inspect VPA update mode, recommendations and updater Events.
3. Inspect HPA desired/current replicas and scaling metrics.
4. Check scheduler Events, node allocatable and autoscaler limits.
5. Assess PDB and available Ready endpoints.
6. Select low-risk mitigation with owner and rollback.
7. Verify customer SLIs and stable replica placement.
8. Document preventive policy and staged rollout requirements.

**Expected:** identify autoscaler interactions and resource capacity as separate but related failure domains.

## 16. Production runbook

### Detect

- Resource request over/under-provisioning.
- CPU throttling, OOM, scheduling failures or node waste.
- VPA recommendation changes and updater actions.
- HPA instability or workload unavailability after rightsizing.

### Diagnose

1. Confirm VPA installation, target and update mode.
2. Inspect recommendation status and resource policies.
3. Compare measured resource history with SLO and bursts.
4. Assess HPA, PDB, rollout and node autoscaler interactions.
5. Calculate aggregate requests and node capacity.

### Mitigate

1. Prefer Off mode for initial evaluation.
2. Require reviewed change for production resource adjustments.
3. Apply changes through GitOps/approved deployment processes.
4. Avoid concurrent uncoordinated HPA/VPA/resource edits.
5. Preserve database quorum and storage safety.

### Recover from the incident in section 15

Have the workload owner freeze competing changes and set the VPA to `"Off"` in the authoritative configuration. Verify the live mode and check for actions already in flight. Existing Pods retain admitted resources. A Deployment rollback alone may leave the same admission mutation active.

Inspect Pending Pod events for placement failures and ReplicaSet events for rejected creates. Restore eligible capacity or a known-good template as appropriate. If the template is already correct, a Pending Pod can still carry the previous larger request. After verifying admission behavior, replace affected Pods under the workload's disruption procedure, one at a time. Stop if Ready capacity falls or latency worsens. Verify replacement requests and recovery before continuing.

### Verify

- Pods schedule and become Ready.
- CPU throttling/OOM and memory pressure improve.
- Customer latency/error rate remains within SLO.
- No unexpected eviction or HPA oscillation occurs.
- Node utilization and cost remain acceptable.

## 17. Production adoption checklist

- [ ] VPA version and CRD support confirmed.
- [ ] Resource usage history covers peak and normal periods.
- [ ] CPU/memory requests and limits documented.
- [ ] Off mode recommendations collected and reviewed.
- [ ] Resource policy min/max bounds established.
- [ ] HPA metric interactions assessed.
- [ ] Node capacity and autoscaler behavior validated.
- [ ] PDB, rollout and graceful termination reviewed.
- [ ] Stateful quorum/storage/failover risks assessed.
- [ ] Rollback, dashboards and alerting prepared.
- [ ] Staging adoption completed before production automation.
- [ ] Independent technical review and runtime validation recorded.

## 18. Cleanup

In the same session, check the original namespace UID. Remove only the two lab objects and leave namespace disposal to the staging owner. Check for any unexpected ownership changes before deletion.

```powershell
$currentUid = kubectl --context $lab get namespace ch067 -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$nsUid -or $currentUid -ne $nsUid) { throw 'Namespace mismatch' }
kubectl --context $lab -n ch067 get deployment/vpa-demo vpa/vpa-demo -o yaml
```

After inspection, run the following in the same session.

```powershell
Confirm-Ch067Namespace
$id = kubectl --context $lab -n ch067 get vpa/vpa-demo --ignore-not-found -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or ($id -and $id -ne $vpaUid)) { throw "Check vpa ownership" }
kubectl --context $lab -n ch067 delete vpa/vpa-demo --ignore-not-found
if ($LASTEXITCODE -ne 0) { throw 'Check VPA deletion' }
Confirm-Ch067Namespace
$id = kubectl --context $lab -n ch067 get deployment/vpa-demo --ignore-not-found -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or ($id -and $id -ne $workloadUid)) { throw "Check workload ownership" }
kubectl --context $lab -n ch067 delete deployment/vpa-demo '--cascade=foreground' '--timeout=120s' --ignore-not-found
if ($LASTEXITCODE -ne 0) { throw "Inspect Deployment cleanup" }
kubectl --context $lab -n ch067 get 'deployments,pods,vpa'
```

Confirm the demo resources are gone. Do not uninstall cluster-wide VPA components or CRDs as part of chapter cleanup.

**Status:** Draft — full runtime validation and independent review pending.

## 19. References

- [Kubernetes vertical autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/vertical-pod-autoscale/)
- [VPA API fields](https://github.com/kubernetes/autoscaler/blob/master/vertical-pod-autoscaler/docs/api.md)
- [Upstream update modes](https://github.com/kubernetes/autoscaler/blob/master/vertical-pod-autoscaler/docs/quickstart.md)
- [Kubernetes Autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/)
- [Vertical Pod Autoscaler (Autoscaler repository)](https://github.com/kubernetes/autoscaler/tree/master/vertical-pod-autoscaler)
- [VPA README and deployment guidance](https://github.com/kubernetes/autoscaler/blob/master/vertical-pod-autoscaler/README.md)
- [Resource Management for Pods and Containers](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Horizontal Pod Autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [Disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [In-place Pod Resize](https://kubernetes.io/docs/tasks/configure-pod-container/resize-container-resources/)

---

[← Previous · 066](066-horizontal-pod-autoscaler.md) · [Chapter index](../README.md) · [Next · Chapter 068 — Cluster Autoscaler and Karpenter →](068-cluster-autoscaler-and-karpenter.md)
