# Chapter 077 — GKE Node Pools, Autoscaling, Scheduling and Production Capacity Management

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 16:** Google Kubernetes Engine (GKE)  
**Chapter:** 077 / 100  
**Audience:** SREs, Platform Engineers, Cloud Architects, FinOps and Kubernetes Administrators

> **Safety:** Execute labs in a dedicated, budget-controlled GKE Standard staging cluster. Regional node counts may multiply across zones. Scaling, node-pool deletion, taints, PodDisruptionBudget changes and upgrades can disrupt applications or incur significant costs. Use synthetic workloads and confirm project, cluster, region and node pool before modifying resources.

## 1. Objectives

By the end of this chapter, you can:

1. Design GKE Standard system and application node pools.
2. Compare GKE Standard and Autopilot capacity management.
3. Understand regional node count, zones, quotas and reservations.
4. Configure Cluster Autoscaler and workload autoscaling without conflicting ownership.
5. Use HPA, VPA and workload resource requests appropriately.
6. Control placement with selectors, affinity, taints, tolerations and topology spread.
7. Use Spot VMs safely for interruption-tolerant workloads.
8. Plan GPU and specialized workload capacity.
9. Perform controlled node maintenance, surge upgrades and PDB validation.
10. Diagnose Pending Pods, scale-up failures, evictions and cost anomalies.

## 2. Architecture

| Observation | Controller decision | What to inspect |
| --- | --- | --- |
| CPU utilization exceeds target | HPA may request more replicas | Metrics, requests and HPA conditions |
| A new Pod cannot fit | Scheduler reports FailedScheduling | Pod conditions and feasible pool templates |
| Another node would help | Cluster Autoscaler may expand an eligible pool | Bounds, IP space, quota and VM availability |
| Requests could be improved | VPA in Off mode reports recommendations | Compare against peaks and startup demand |
| Demand falls | HPA can reduce replicas, then node consolidation may become possible | Stabilization, PDBs and remaining placement options |

**Responsibility boundary:** HPA changes workload replicas; Cluster Autoscaler changes node capacity; GKE node auto-provisioning can create pools under supported configurations; VPA may adjust resource recommendations or Pod requests depending on its mode. Avoid configuring independent systems to compete over the same scaling decisions.

## 3. Standard versus Autopilot

In Standard, platform teams design node pools, machine types, upgrade strategy and autoscaling bounds. In Autopilot, GKE manages node provisioning based on workload requirements and supported platform constraints.

This chapter uses Standard for explicit node pool labs. For Autopilot, use supported workload resource specifications and validate the applicable scheduling, security and billing model; do not apply Standard node-pool commands to Autopilot.

## 4. Regional capacity math

Count the zones assigned to each pool. In [Chapter 076](076-gke-gitops-architecture-cluster-provisioning-platform-foundations.md), three platform nodes stay fixed. The apps pool starts with one node per zone. Its per-zone minimum of one and maximum of four yield 3–12 application nodes across three zones and 6–15 nodes overall during normal operation. Two nodes per zone would mean six for that pool alone.

Pool-wide total_min_node_count and total_max_node_count are an alternative pair. A total minimum of three does not guarantee a node in every zone. Never mix total and per-zone bounds. A quota permits consumption. Verify actual zonal stock and any matching reservation separately.

Run the read-only blocks at the relevant lab stages. Append each block to the [Chapter 076](./076-gke-gitops-architecture-cluster-provisioning-platform-foundations.md) staging script after Sections 5, 6 and 19, before its temporary kubeconfig is removed. The gc and k arrays carry the verified account, project, context and demo-staging namespace. Obtain scoped read access for nodes, metrics, events, HPA, PDB and pool inventory. Stop on any mismatch or authorization failure.

~~~bash
"${gc[@]}" container node-pools list --cluster="$cluster" --region="$region"
"${k[@]}" get nodes -L topology.kubernetes.io/zone,cloud.google.com/gke-nodepool,workload_tier
"${k[@]}" get nodes -l cloud.google.com/gke-nodepool=apps -o json |
  jq -se 'if length != 1 then error("expected one JSON document") else .[0] end | [.items[] | select(.metadata.deletionTimestamp == null) |
    if .metadata.labels["cloud.google.com/gke-nodepool"] != "apps" or
       (.metadata.labels["topology.kubernetes.io/zone"] | type != "string" or length == 0)
    then error("unexpected pool or missing zone") else . end |
    {zone:.metadata.labels["topology.kubernetes.io/zone"],
    ready:any(.status.conditions[]; .type=="Ready" and .status=="True"),
    cordoned:(.spec.unschedulable // false)}] |
    if length == 0 then error("no apps nodes") else
    group_by(.zone) | map({zone:.[0].zone, total:length,
    readyUncordoned:map(select(.ready and (.cordoned|not)))|length}) end'
~~~

The summary excludes deleting nodes and rejects missing zone labels. Compare this snapshot with the three approved locations. A zone with zero nodes is absent from the grouping. Ready and uncordoned nodes may still be unsuitable for a specific Pod.

## 5. System and user pool strategy

Use reliable on-demand capacity for critical platform controllers (Argo CD, ingress, observability and security components) where supported. Separate application pools by resource profile, availability and lifecycle.

The platform pool is an ordinary labeled pool. Enforce tenant placement through policy and verify managed add-ons still have a viable pool. Apply node affinity or taints only with matching scheduling rules. A tainted system pool with no tolerations for critical controllers can make the platform unavailable.

## 6. Node sizing

Select machine families using CPU, memory, network, storage and cost needs. Start with reported allocatable capacity, which already accounts for node reservations. Subtract scheduled DaemonSet requests, other committed requests and intentional headroom once. Keep capacity for deployment rollouts distinct from temporary VMs for node upgrades.

~~~bash
"${k[@]}" get nodes -o 'custom-columns=NODE:.metadata.name,CPU:.status.allocatable.cpu,RAM:.status.allocatable.memory,PODS:.status.allocatable.pods'
"${k[@]}" get pods -o wide
"${k[@]}" top nodes
~~~

The last command requires the resource metrics API and suitable permissions. Use Cloud Monitoring for history and percentiles. Obtain a platform inventory of requests across namespaces before sizing from a namespace view.

## 7. Resource requests, limits and QoS

The scheduler uses requests to place Pods; actual usage can differ. CPU limits can throttle; memory limits can cause OOM kills. QoS classes affect eviction priority under resource pressure but do not replace SLO design.

~~~yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo-api
  namespace: demo-staging
spec:
  replicas: 3
  selector:
    matchLabels: {app: demo-api}
  template:
    metadata:
      labels: {app: demo-api}
    spec:
      nodeSelector:
        workload_tier: applications
      securityContext:
        runAsNonRoot: true
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: api
          image: REGION-docker.pkg.dev/PROJECT_ID/demo/api@sha256:REPLACE_WITH_DIGEST
          securityContext:
            allowPrivilegeEscalation: false
            capabilities:
              drop: ["ALL"]
          ports:
            - {name: http, containerPort: 8080}
            - {name: metrics, containerPort: 9090}
          readinessProbe:
            httpGet:
              path: /ready
              port: 8080
          resources:
            requests:
              cpu: 250m
              memory: 256Mi
            limits:
              memory: 512Mi
~~~

For Chapter 079 use an instrumented build serving /metrics on 9090 and restrict access to authorized collectors. Declaring a container port cannot make an application listen.

Use a verified image with a numeric nonroot user and a working /ready endpoint on port 8080. Replace region, project and digest. Check readiness before testing disruption. This single-container Pod is Burstable. Give demo-api an exclusive selector in this namespace. Configure the replica ownership rule in Section 24 before enabling HPA.

## 8. Cluster Autoscaler

GKE Cluster Autoscaler can add nodes when Pods cannot schedule and remove underutilized nodes when safe. It is constrained by node pool min/max, regional capacity, quota, scheduling constraints, PDBs and infrastructure availability.

~~~bash
"${gc[@]}" container node-pools describe apps --cluster="$cluster" --region="$region" \
  --format="yaml(autoscaling,locations,config.machineType,config.labels,config.taints)"
"${k[@]}" get events --sort-by=.metadata.creationTimestamp
~~~

Scale-up depends on unschedulable requests and simulated fit on a new node. High observed CPU alone does not request a node. During scale-down, check whether remaining Pods can relocate and whether eviction is allowed. Do not enable Compute Engine autoscaling on the underlying managed instance groups.

Never rely on Cluster Autoscaler to fix invalid Pod selectors or unavailable volume topology.

## 9. Autoscaling Terraform ownership

Terraform should manage approved autoscaling configuration and pool policy without continuously resetting autoscaler-controlled current node count.

~~~hcl
resource "google_container_node_pool" "apps" {
  name               = "apps"
  location           = var.region
  cluster            = google_container_cluster.gke.name
  node_locations     = var.zones
  initial_node_count = 1

  autoscaling {
    min_node_count = 1
    max_node_count = 4
  }

  node_config {
    machine_type    = "e2-standard-4"
    service_account = google_service_account.nodes.email
    oauth_scopes = [
      "https://www.googleapis.com/auth/cloud-platform"
    ]
    labels = {
      workload_tier = "applications"
    }
    workload_metadata_config { mode = "GKE_METADATA" }
    metadata = {
      disable-legacy-endpoints = "true"
    }
  }

  management {
    auto_repair  = true
    auto_upgrade = true
  }
}
~~~

This is the same apps resource as [Chapter 076](076-gke-gitops-architecture-cluster-provisioning-platform-foundations.md) with hashicorp/google 6.49.2. Keep a single declaration in that root. Preserve the node identity, metadata server and placement labels. Omit node_count and avoid blanket drift suppression. Treat initial_node_count as creation input. Reject unexpected replacement or size resets in the plan and inspect a second plan after a scale event.

## 10. HPA fundamentals

Horizontal Pod Autoscaler adjusts replicas using CPU, memory or supported custom/external metrics. CPU utilization scaling depends on valid resource requests and functioning metrics pipeline.

~~~yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: demo-api
  namespace: demo-staging
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: demo-api
  minReplicas: 3
  maxReplicas: 12
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 65
  behavior:
    scaleDown:
      stabilizationWindowSeconds: 300
~~~

With three Ready Pods each requesting 250m and averaging 250m usage, utilization is 100%. The simplified recommendation is ceil(3 × 100 / 65) = 5. At the target each Pod averages 162.5m. The controller accounts for tolerance, missing metrics, startup readiness, rate limits and bounds. Give all relevant containers CPU requests, including injected sidecars. The 300-second downscale window retains the highest recent recommendation.

~~~bash
"${k[@]}" describe hpa demo-api
"${k[@]}" get deployment demo-api
"${k[@]}" top pods -l app=demo-api --containers
~~~

## 11. VPA fundamentals

Vertical Pod Autoscaler recommends or adjusts requests depending on its configured mode and installed components. Applying VPA changes may recreate Pods. Combining VPA and HPA on the same CPU/memory resource can create competing feedback loops.

Use updateMode Off on a VPA targeting the Deployment for recommendations first for critical workloads and test interactions with HPA, PDBs and stateful storage.

## 12. Node auto-provisioning

GKE node auto-provisioning can create pools for unschedulable workloads under supported configurations. It needs clear resource limits, service accounts, machine family restrictions and workload scheduling design.

Do not assume it is enabled, available in all cluster modes, or appropriate for specialized workloads without testing.

## 13. Node selectors and affinity

~~~yaml
spec:
  nodeSelector:
    workload_tier: applications
  affinity:
    nodeAffinity:
      requiredDuringSchedulingIgnoredDuringExecution:
        nodeSelectorTerms:
          - matchExpressions:
              - key: cloud.google.com/gke-nodepool
                operator: In
                values: ["apps"]
~~~

Merge the fields inside spec into the Deployment's spec.template.spec. Both the label and the pool name must match. The hard pool name excludes replacement pools with different names, including automatically created pools. IgnoredDuringExecution means a later label change alone does not evict a running Pod.

## 14. Taints and tolerations

~~~bash
"${k[@]}" get nodes -l workload=batch -o 'custom-columns=NAME:.metadata.name,TAINTS:.spec.taints'
~~~

Configure a disposable pool with label workload=batch and taint workload=batch:NoSchedule through reviewed infrastructure code. NoSchedule filters new placements and leaves existing Pods running. Use this separate batch PodSpec fragment without the apps selector.

~~~yaml
nodeSelector:
  workload: batch
tolerations:
  - key: workload
    operator: Equal
    value: batch
    effect: NoSchedule
~~~

Toleration permits placement but does not require it; combine with affinity where isolation is required.

## 15. Topology spread

~~~yaml
topologySpreadConstraints:
  - maxSkew: 1
    topologyKey: topology.kubernetes.io/zone
    whenUnsatisfiable: ScheduleAnyway
    labelSelector:
      matchLabels:
        app: demo-api
~~~

Merge this preference into spec.template.spec. It permits imbalance. GKE Cluster Autoscaler does not support strict DoNotSchedule topology spread. For the isolated scheduler exercise only, use preprovisioned capacity, set whenUnsatisfiable to DoNotSchedule and add minDomains: 3 on a supporting cluster. With two eligible zones, the global minimum becomes zero. Starting empty with maxSkew 1, only one matching Pod fits per zone. Without minDomains, a 2+1 split can be valid. Restoring capacity alone does not rebalance already running Pods.

## 16. PodDisruptionBudgets

~~~yaml
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: demo-api
  namespace: demo-staging
spec:
  minAvailable: 2
  selector:
    matchLabels:
      app: demo-api
~~~

For a settled budget with three healthy replicas and no pending disruptions, one eviction is available. With two healthy replicas, none is available. Inspect status.disruptionsAllowed and observedGeneration before proceeding. The fixed floor of two allows up to ten disruptions at twelve healthy replicas. Review whether this meets the SLO at peak. A PDB governs API evictions. Direct deletion, controller rollouts, node failure and Spot reclamation can still interrupt service.

~~~bash
"${k[@]}" get pdb demo-api -o 'custom-columns=GEN:.metadata.generation,SEEN:.status.observedGeneration,HEALTHY:.status.currentHealthy,REQUIRED:.status.desiredHealthy,ALLOWED:.status.disruptionsAllowed'
~~~

## 17. Spot VM pools

Spot VMs are interruptible and suited to stateless, retryable or checkpointed workloads. Do not place critical quorum systems or sole replicas on Spot without an explicit resilience design.

Use taints, tolerations, node affinity, priority classes and fallback capacity. A hard cloud.google.com/gke-spot=true selector excludes on-demand fallback. For fallback use a preferred Spot affinity and allow a compatible standard pool, or resubmit a reviewed Job with adjusted placement. Store checkpoints outside the node and make output commits idempotent. Assume termination may occur before the final checkpoint.

## 18. GPU and specialized nodes

GPU workloads require supported accelerator machine types, regional quota, drivers, compatible GKE versions and correct Pod GPU resource requests. Validate device plugin/runtime integration and scheduling labels.

For a conventional whole GPU, specify nvidia.com/gpu: 1 under container limits. An omitted GPU request defaults to that limit. An explicit request must match it. Confirm the node advertises the resource in allocatable. A Pod requesting GPU cannot be rescued by scaling a CPU-only pool. Cost controls should include scale-to-zero where supported, job timeouts and idle GPU alerts.

## 19. Storage topology and node scheduling

Zonal Persistent Disk volumes constrain Pod placement. A StorageClass with volumeBindingMode set to WaitForFirstConsumer helps align new PVC provisioning with scheduling. Existing bound PVs may prevent a workload from moving to another AZ.

For stateful workloads, combine topology, backup and recovery testing; replicas do not automatically make a single-writer disk portable.

## 20. Node upgrades and maintenance

Use approved GKE maintenance windows, release channels and node upgrade strategies. Check surge capacity, PDBs, stateful attachment, admission webhooks and controller compatibility.

~~~bash
"${gc[@]}" container clusters describe "$cluster" --region="$region" \
  --format="yaml(releaseChannel,maintenancePolicy)"
"${gc[@]}" container node-pools describe apps --cluster="$cluster" --region="$region" \
  --format="yaml(management,upgradeSettings,version)"
~~~

For a standard surge upgrade, GKE processes a multi-zone pool one zone at a time. With maxSurge 1 and maxUnavailable 0, plan for one additional VM for that pool and verify quota, IPs and capacity in every affected zone. GKE can force eviction after honoring disruption and graceful termination settings for up to one hour during drain. Stop before initiating maintenance if a protected replica cannot relocate. During a stall, escalate immediately and restore headroom before the deadline. Check blue-green deletion behavior separately.

Never assume a failed control-plane upgrade can be rolled back by downgrading Kubernetes.

## 21. Capacity forecasting

Track per-node allocatable CPU/memory, p95/p99 workload utilization, Pending Pod time, HPA demand, autoscaler latency, storage/network saturation, zone quota and upgrade headroom.

**Worked capacity test**

Suppose each apps node has 3000m CPU, 6 GiB and 20 Pod slots left after baseline reservations and other workloads. A synthetic worker requests 500m and 1536 MiB. Each node fits min(floor(3000/500), floor(6144/1536), 20) = 4 workers. Check that a single Pod fits before dividing demand by node capacity.

| Condition | Calculation | Result |
| --- | --- | --- |
| 24 workers, three zones | 8 per zone ÷ 4 | 2 nodes per zone |
| One zone lost, same demand | 12 per surviving zone ÷ 4 | 3 per surviving zone |
| One zone lost, 25% rollout surge | ceil(15 per surviving zone ÷ 4) | 4 per surviving zone |
| 33 workers with two zones and four nodes each | 33 requested vs 32 slots | At least one Pending |

For immediate survival of any one-zone loss at 24 workers, preposition three apps nodes in each zone, nine total, before counting the three platform nodes. The [Chapter 076](076-gke-gitops-architecture-cluster-provisioning-platform-foundations.md) minimum of one per zone cannot guarantee this. The rollout case requires four per zone for immediate failover. These are packing estimates assuming movable workers, no strict three-domain rule, no extra terminating Pods and sufficient storage, network and quota. Measure actual recovery time and application throughput.

## 22. FinOps model

Account for regional node multiplicity, machine families, persistent disks, egress, load balancers, Cloud NAT, logging/metrics ingestion and GKE cluster fees where applicable.

For a flat illustrative VM rate R per hour, 730 hours at 6–15 nodes costs 4,380R–10,950R before extra services, surge, discounts and taxes. Integrate actual node-hours by SKU. Budget alerts do not cap spend. Set budgets, resource labels, idle pool reviews and namespace chargeback. Savings from Spot or autoscaling should be measured against reliability and operational overhead.

## 23. Observability

Correlate workload metrics and HPA conditions with scheduling events, then inspect Cluster Autoscaler visibility logs for scaleUp, eventResult, noScaleUp and noScaleDown. Match project, cluster, location, pool and timestamps. A missing best-effort event cannot prove success. Measure from the first unschedulable Pod through node readiness to application readiness.

Monitor Pending Pods, unschedulable reasons, node Ready, pool min/max saturation, evictions, OOMKills, CPU throttling, quota errors, GPU idle and cost trends.

## 24. GitOps ownership

Terraform manages declared pool configuration and IAM. Track approved quota changes and actual provider limits separately. Argo CD owns approved Deployment/HPA/PDB/affinity manifests. Manual emergency changes require incident tracking and reconciliation back into Git.

The Deployment seeds three replicas on creation. Merge this scoped fragment into the Argo CD Application so subsequent syncs respect HPA ownership. Preserve existing sync options. Test by changing an unrelated annotation through Git during a scale-up and checking that replicas remain HPA-controlled.

~~~yaml
spec:
  ignoreDifferences:
    - group: apps
      kind: Deployment
      namespace: demo-staging
      name: demo-api
      jsonPointers:
        - /spec/replicas
  syncPolicy:
    syncOptions:
      - RespectIgnoreDifferences=true
~~~

For a new HPA-managed manifest you can omit spec.replicas if initial default sizing is acceptable. Plan ownership transfer carefully for an existing Deployment to avoid a transient replica reduction.

**Lab controls**

Record a baseline, named owner, approved spend ceiling, timeout and rollback revision for each lab. Stop on an unexpected target, service degradation, data risk or budget breach. Remove synthetic load and revert test changes through their owners. Verify replica recovery, available capacity, orphaned disks and billing after cleanup.

## 25. Lab A — Node pool baseline

1. Verify project, cluster and region.
2. List node pools and machine types.
3. Record zones and current node counts.
4. Inspect allocatable CPU/memory.
5. Map system and application Pods to pools.
6. Record hourly cost estimate.

**Pass:** node capacity inventory is accurate.

## 26. Lab B — Regional count and quota

1. Inspect node pool locations and per-zone counts.
2. Compare configured bounds to actual VMs.
3. Review Compute Engine regional quotas.
4. Model one-zone capacity loss.
5. Validate reserved headroom.
6. Document scale-up limits.

**Pass:** regional multiplicity and quota are understood.

## 27. Lab C — Terraform autoscaling bounds

1. Inspect approved Terraform node pool config.
2. Set safe min/max bounds in staging.
3. Run plan and review impact.
4. Apply through approved pipeline.
5. Verify autoscaling settings in GKE.
6. Confirm Terraform does not reset current autoscaled size.

**Pass:** infrastructure ownership does not conflict with autoscaler.

## 28. Lab D — HPA CPU scaling

1. Deploy synthetic app with CPU requests.
2. Apply autoscaling/v2 HPA.
3. Generate controlled CPU load.
4. Observe target utilization and replicas.
5. Stop load and observe stabilization.
6. Record scale latency.

**Pass:** HPA reacts predictably.

## 29. Lab E — Cluster Autoscaler scale-up

1. Record pool baseline.
2. Use a separate fixed-size test Deployment without HPA. Request more than remaining slots but keep each Pod small enough for a new node.
3. Observe Pending scheduling events.
4. Confirm autoscaler adds compatible nodes.
5. Verify Pods become Ready.
6. Scale down and measure recovery.

**Pass:** scale-up works within approved quota.

## 30. Lab F — Unschedulable affinity

1. Use a disposable Pod requiring a nonexistent pool with automatic pool creation disabled for this exercise.
2. Observe FailedScheduling event.
3. Confirm Cluster Autoscaler cannot fix invalid constraint.
4. Correct selector to approved pool.
5. Verify scheduling.
6. Record diagnosis.

**Pass:** constraint failure is distinguished from capacity shortage.

## 31. Lab G — Taints and tolerations

1. Create disposable tainted pool or test node.
2. Require the batch label on a new Pod without the toleration.
3. Confirm scheduling denial.
4. Recreate the test Pod with the Section 14 toleration and selector.
5. Verify placement.
6. Remove test resources.

**Pass:** isolation is explicit.

## 32. Lab H — Zone topology spread

1. Use a separate three-replica test Deployment with unique labels and matching spread selector.
2. Verify placement with the soft preference on three provisioned zones.
3. In a fresh test use the strict variant in Section 15.
4. Limit eligible zones to two through required node affinity on topology.kubernetes.io/zone, leaving real nodes untouched.
5. Verify two scheduled and one Pending with a topology scheduling reason.
6. Restore eligibility across three zones and verify the new rollout.

**Pass:** availability tradeoffs are documented.

## 33. Lab I — PDB and controlled drain

1. Deploy healthy replicas.
2. Apply PDB minAvailable.
3. Check disruptionsAllowed and use the Eviction API on an isolated test replica only when allowed.
4. At zero allowed disruptions, stop the drain and record the budget. Never bypass eviction safeguards.
5. Restore replicas/capacity.
6. Verify safe completion on a disposable node and restore schedulability if retained.

**Pass:** PDB protects availability without indefinite maintenance blockage.

## 34. Lab J — Spot batch resilience

1. Create isolated Spot pool.
2. Deploy retryable synthetic Job with checkpoint.
3. Verify node affinity and toleration.
4. Simulate interruption using approved test method.
5. Confirm retry/fallback.
6. Review cost and completion time.

**Pass:** retry resumes from durable progress and produces one correct output.

## 35. Lab K — VPA recommendation

1. Deploy synthetic app with resource requests.
2. Enable supported VPA recommendation mode.
3. Generate workload.
4. Review recommendations.
5. Compare with HPA configuration.
6. Record request adjustments for review.

**Pass:** resource tuning avoids conflicting autoscalers.

## 36. Lab L — GPU capacity planning

1. Review available accelerator SKU and regional quota.
2. Inspect GPU node pool labels and taints.
3. Validate GPU Pod resource requests.
4. Replay captured scheduling events offline without submitting GPU demand to an autoscaled cluster.
5. Review Pending diagnostics.
6. Document GPU cost safeguards.

**Pass:** GPU scheduling requirements are understood without unnecessary spend.

## 37. Lab M — Zonal storage placement

1. Create disposable Persistent Disk PVC.
2. Deploy consuming Pod.
3. Record disk zone and node zone.
4. Stop the test writer cleanly and create a replacement consumer restricted to an incompatible zone.
5. Inspect scheduler/CSI events.
6. Remove the failed consumer, restore compatible placement and verify the original checksum.

**Pass:** disk topology is diagnosed safely.

## 38. Lab N — Node image upgrade rehearsal

1. Verify supported target image/version.
2. Inspect surge capacity and PDBs.
3. Approve staging node pool upgrade.
4. Observe cordon/drain/replacement.
5. Verify app readiness and storage.
6. Record disruption and forward repair.

**Pass:** node maintenance meets SLO.

## 39. Lab O — Capacity incident capstone

1. Deploy synthetic multi-tier workload.
2. Trigger CPU demand and constrained scheduling.
3. Simulate one quota or pool-bound limitation.
4. Correlate HPA, scheduler and autoscaler.
5. Restore bounds or placement through approved changes.
6. Measure recovery, cost and postmortem evidence.

**Pass:** capacity incident can be resolved without unsafe scaling.

## 40. Troubleshooting — eighteen scenarios

| # | Symptom | Likely cause | Safe response |
| --- | --- | --- | --- |
| 1 | Pod Pending | Requests exceed available capacity | Confirm PodScheduled=False and reason Unschedulable |
| 2 | Autoscaler no scale-up | Pool max reached | Review bounds |
| 3 | Autoscaler no scale-up | Regional VM quota | Request quota/alternate SKU |
| 4 | Autoscaler no scale-up | Invalid node affinity | Fix placement |
| 5 | Pods stuck in one zone | Topology constraints | Restore AZ capacity |
| 6 | HPA unknown metrics | Metrics pipeline | Repair collection |
| 7 | HPA no scale | Missing CPU requests | Set realistic requests |
| 8 | HPA oscillation | Unstable load/targets | Tune stabilization |
| 9 | VPA/HPA conflict | Same resource control | Separate strategies |
| 10 | Node drain blocked | PDB/no healthy replicas | Restore capacity |
| 11 | Spot Job lost | Missing retry/checkpoint | Fix batch semantics |
| 12 | GPU Pod Pending | No GPU capacity/driver | Check accelerator pool |
| 13 | Disk-attached Pod Pending | Wrong AZ | Align placement |
| 14 | Node NotReady | Runtime/network/pressure | Inspect node |
| 15 | OOMKilled | Memory limit/workload | Profile and resize |
| 16 | CPU throttling | Low CPU limit | Tune resources |
| 17 | Unexpected cost spike | Regional count/idle pool | Audit capacity |
| 18 | Upgrade stalled | PDB/surge/quota | Restore headroom |

## 41. Runbook — Pending Pods and autoscaler failure

1. Confirm affected namespace, Deployment and Pod requests.
2. Inspect PodScheduled and FailedScheduling events. If already bound, check image, mount and init failures before adding nodes.
3. Review node selectors, taints, topology and PVC zone.
4. Check autoscaler logs, pool bounds and regional quota.
5. Restore compatible capacity or correct GitOps constraints.
6. Verify Pod Ready and application SLO.
7. Record cause and preventive alerts.

## 42. Runbook — node pool outage

1. Identify impacted pool, zones and nodes.
2. Check GKE operation and Compute Engine status.
3. Verify critical system controllers remain available.
4. Restore on-demand capacity and safe placement.
5. Confirm ingress, DNS, storage and workload readiness.
6. Measure RTO and cost.
7. Document RCA.

## 43. Runbook — HPA/VPA instability

1. Inspect HPA metrics, targets and replica history.
2. Compare requests/limits with measured usage.
3. Check metrics availability and VPA mode.
4. Remove conflicting automation through reviewed GitOps.
5. Tune stabilization and capacity headroom.
6. Verify steady-state SLO.
7. Record tuning rationale.

## 44. Runbook — Spot interruption and batch recovery

1. Identify affected Spot pool and Jobs.
2. Check Pod termination and retry events.
3. Verify checkpoint and idempotent processing.
4. Restore approved on-demand fallback if necessary.
5. Confirm output correctness and no duplicate side effects.
6. Review interruption frequency and savings.
7. Update workload placement policy.

## 45. Runbook — node upgrade stalled

1. Freeze concurrent changes.
2. Inspect GKE upgrade status and node pool settings.
3. Record drain start time and strategy. Review PDBs, surge capacity, quota and unhealthy Pods against the applicable eviction deadline.
4. Restore sufficient capacity without force-evicting stateful data.
5. Resume supported upgrade or plan forward repair.
6. Validate CSI, ingress and application SLO.
7. Document corrective actions.

## 46. Evidence template

~~~text
Change / incident ID:
GCP project, cluster, region:
GKE mode and Kubernetes version:
Node pool, machine type, zones:
Configured per-zone/total min and max:
Actual nodes and allocatable resources:
CPU/memory requests and observed usage:
HPA targets, replica history:
VPA recommendations:
Autoscaler and scheduler events:
Taints, affinity and topology constraints:
PDB and drain evidence:
Spot/GPU workload handling:
Persistent Disk topology:
Node upgrade status:
Measured recovery and cost:
GitLab/Argo CD revision and approver:
~~~

## 47. Scored readiness assessment

| Domain | Points | Evidence |
| --- | ---: | --- |
| Regional node pool architecture | 20 | AZ and capacity inventory |
| Cluster Autoscaler and quota | 20 | Scale-up/scale-down test |
| HPA/VPA resource management | 15 | Metrics and stability |
| Scheduling and disruption control | 20 | Affinity, topology, PDB |
| Spot/GPU and specialized workloads | 10 | Safe placement |
| Upgrade operations and incident response | 10 | Runbooks and rehearsal |
| FinOps and evidence | 5 | Cost review |
| **Total** | **100** | |

**Pass:** at least 85/100 and no critical failure: missing stable platform capacity, unbounded scaling cost, forced disruption of protected workloads, unsupported GPU/Spot placement for critical state or no capacity recovery path.

## 48. Final acceptance checklist

- [ ] GKE mode and regional node count semantics documented.
- [ ] System and application pools isolated appropriately.
- [ ] Per-zone capacity, quotas and headroom verified.
- [ ] Cluster Autoscaler bounds and Terraform ownership reviewed.
- [ ] HPA and metrics tested.
- [ ] VPA interaction reviewed.
- [ ] Resource requests/limits based on measurements.
- [ ] Taints, affinity and topology tested.
- [ ] PDB and drain behavior verified.
- [ ] Spot and GPU safeguards reviewed.
- [ ] Persistent Disk topology understood.
- [ ] Node upgrade rehearsal completed.
- [ ] Fifteen hands-on labs completed.
- [ ] Eighteen troubleshooting scenarios reviewed.
- [ ] Five production runbooks validated.
- [ ] Cost and operational evidence approved.

## 49. Knowledge check

1. How does regional node pool sizing affect cost?
2. What is the difference between HPA and Cluster Autoscaler?
3. Why can Cluster Autoscaler fail even with free quota?
4. Why are CPU requests important for CPU-based HPA?
5. When can VPA conflict with HPA?
6. How do taints differ from node affinity?
7. Why can strict topology spread leave Pods Pending?
8. What is a safe workload for Spot VMs?
9. Why can Persistent Disk topology block rescheduling?
10. How do PDBs affect GKE node upgrades?

**Answer guide**

1. Multiply per-zone sizes by configured zones and add fixed pools and transient capacity.
2. HPA changes desired replicas. Cluster Autoscaler changes node capacity.
3. Check machine availability, compatible templates, IP space, volume zones and bounds.
4. CPU requests provide the utilization denominator.
5. Changing requests can alter the signal used by utilization-based HPA.
6. Taints repel Pods without tolerations. Required node affinity limits eligible nodes.
7. A placement may exceed permitted skew even with free CPU.
8. Use retryable, idempotent work with durable checkpoints.
9. An existing zonal disk needs a compatible node in its zone.
10. Budgets can delay surge drains. The managed eviction deadline still applies.

## 50. References

- [GKE node pools](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/node-pools)
- [GKE Cluster Autoscaler](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/cluster-autoscaler)
- [GKE node auto-provisioning](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/node-auto-provisioning)
- [GKE Spot VMs](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/spot-vms)
- [GKE node upgrades](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/node-pool-upgrade-strategies)
- [GKE GPU workloads](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/gpus)
- [Kubernetes HPA](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [Kubernetes node affinity](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/)
- [Kubernetes topology spread](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/)
- [Kubernetes PodDisruptionBudget](https://kubernetes.io/docs/tasks/run-application/configure-pdb/)
- [Kubernetes resource management](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Argo CD sync options](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-options/)
- [GKE vertical Pod autoscaling](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/verticalpodautoscaler)
- [Autoscaler visibility events](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/cluster-autoscaler-visibility)
- [GKE persistent volumes](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/persistent-volumes)
- [Taints and tolerations](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/)

---

[Chapter 076](./076-gke-gitops-architecture-cluster-provisioning-platform-foundations.md) · [Chapter 078](./078-gke-networking-ingress-gateway-api-persistent-storage-gitops.md)
- [jq input handling and slurp mode](https://jqlang.org/manual/)

---

[← Previous · 076](076-gke-gitops-architecture-cluster-provisioning-platform-foundations.md) · [GitOps index](../README.md) · [Next · 078 →](078-gke-networking-ingress-gateway-api-persistent-storage-gitops.md)
