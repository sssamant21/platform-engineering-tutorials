# Chapter 068 — Cluster Autoscaler and Karpenter

**Track:** Kubernetes Administration · **Part 14 — Autoscaling and Capacity Management**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, cloud and platform engineers  
**Prerequisites:** Chapters 021–025 and 066–067; kubectl; Windows PowerShell; EKS/AKS access; approved staging cluster for optional exercises

## 1. Production scenario

A customer-facing API's HPA increases its desired replica count from 6 to 18 during a traffic spike. Four of the twelve additional Pods schedule. The other eight remain Pending with `FailedScheduling: Insufficient cpu`. The cluster has a node autoscaler, but no eligible nodes are provisioned. Treat group limits, subnet exhaustion and topology as hypotheses. A scheduler event alone cannot identify a cloud launch failure.

**Goal:** distinguish Kubernetes scheduling from node provisioning, compare Cluster Autoscaler and Karpenter, troubleshoot provisioning failures, and design safe scale-up/scale-down policies that preserve application availability and stateful workload safety.

### Learning objectives

1. Explain node autoscaling architecture and scheduler integration.
2. Compare Cluster Autoscaler (CA) and Karpenter provisioning models.
3. Diagnose unschedulable Pods, node-group limits, cloud quotas and subnet/IP constraints.
4. Understand NodePools, EC2NodeClasses, NodeClaims and disruption controls in Karpenter.
5. Investigate CA expander decisions, scale-up failures and unneeded-node handling.
6. Design node consolidation, drift and disruption safeguards.
7. Connect HPA/VPA resource requests with node capacity and cloud cost.
8. Apply EKS/AKS-specific diagnostics and a production incident runbook.

## 2. Node autoscaling architecture

The HPA updates the workload's desired replica count. The Deployment controller manages ReplicaSets, which request Pods. Admission may reject creation before the scheduler sees anything. For admitted Pods, the scheduler filters and ranks nodes. A node autoscaler can act on unschedulable demand if it can model a feasible new node.

| Evidence | Next question |
|---|---|
| ReplicaSet reports `FailedCreate` | Did quota, admission policy or permissions reject the Pod? |
| No node assigned, `PodScheduled=False`, reason `Unschedulable` | Which required constraints would a new node satisfy? |
| Node provisioned but absent from Kubernetes | Did the instance bootstrap, authenticate and reach the API? |
| Node assigned, Pod still Pending | Are image pulls, volume mounts, sandbox networking or init containers blocked? |
| Running but unready | What do readiness probes and application dependencies report? |

Follow one Pod UID through events. A scheduling gate or a custom scheduler can also delay binding. CPU usage alone does not tell a node autoscaler which requests will fit. An idle cluster can have all allocatable CPU committed to requests.

## 3. Cluster Autoscaler versus Karpenter

| Dimension | Cluster Autoscaler | Karpenter |
|---|---|---|
| Primary provisioning unit | Configured node groups / autoscaling groups | Dynamic NodeClaims from NodePools |
| Instance selection | Typically node-group-defined templates | Flexible instance type/zone/capacity selection |
| Scaling trigger | Unschedulable Pods and group simulation | Unschedulable Pods and scheduling/provisioning simulation |
| Scale-down | Removes unneeded nodes subject to safety rules | Consolidation, drift and disruption policies |
| Cloud support | Multiple providers including AWS/Azure | Karpenter provider ecosystem; AWS-focused examples here |
| Key constraints | Node-group bounds, templates, expander | NodePool requirements, limits, NodeClass, cloud capacity |
| Operational risks | Fragmented node groups, slow provisioning | Overbroad provisioning or disruptive consolidation |

**Avoid blanket claims:** performance and cost differences depend on workload, instance availability, version, topology and configuration. Karpenter is not a drop-in replacement for every managed node pool or every cloud environment.

## 4. Lab 1 — Establish cluster autoscaler inventory

Use one PowerShell session. Confirm the context and API endpoint with the platform owner. Sections 4–9 are read-only. Run only commands authorized for your scope. If access is denied, record the gap and request the evidence from the operator.

```powershell
kubectl config get-contexts
$lab = Read-Host 'Enter the approved diagnostic context'
if ([string]::IsNullOrWhiteSpace($lab)) { throw 'Context required' }
kubectl --context $lab cluster-info
if ($LASTEXITCODE -ne 0) { throw 'Check cluster access' }
Get-Date -Format o
kubectl --context $lab get nodes -L topology.kubernetes.io/zone -o wide
kubectl --context $lab api-resources | Select-String -Pattern 'nodepool|nodeclaim|nodeclass'
kubectl --context $lab get deployments -A | Select-String -Pattern 'cluster-autoscaler|karpenter'
```

Record region, zones, subnets, node group bounds, NodePool limits, provisioning identity and owner. Cross-check provider settings. An API resource can exist with an unhealthy controller, and a managed controller may be invisible to workload users. If multiple provisioners exist, map each workload to its eligible capacity and avoid overlapping ownership.

## 5. Lab 2 — Diagnose unschedulable Pending Pods

```powershell
$ns = Read-Host 'Workload namespace'
if ([string]::IsNullOrWhiteSpace($ns)) { throw 'Namespace required' }
kubectl --context $lab -n $ns get pods '--field-selector=status.phase=Pending' -o wide
kubectl --context $lab -n $ns get replicasets
kubectl --context $lab -n $ns get 'resourcequota,limitrange,pvc'
```

If there is no Pod, describe the relevant ReplicaSet and inspect its events. Otherwise choose one Pending Pod.

```powershell
$pod = Read-Host 'Pending Pod name'
$uid = kubectl --context $lab -n $ns get pod $pod -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$uid) { throw 'Check Pod identity' }
kubectl --context $lab -n $ns describe pod $pod
kubectl --context $lab -n $ns get events "--field-selector=involvedObject.uid=$uid" '--sort-by=.metadata.creationTimestamp'
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
```

Events expire and repeated messages may be aggregated. Use timestamps from controller and provider logs to reconstruct the sequence.

### Scheduler reason matrix

| Event clue | Investigation |
|---|---|
| Insufficient cpu | Requests versus node allocatable; node capacity |
| Insufficient memory | Requests, allocatable and resource pressure |
| Untolerated taint | Node taints and Pod tolerations |
| Node affinity mismatch | Labels, selectors, eligible pools |
| Topology spread constraints | Zone/skew and `whenUnsatisfiable` |
| PVC node affinity conflict | PV zone/topology |
| Too many pods | Check the node’s allocatable Pod slots and existing Pod count |
| FailedCreatePodSandBox after binding | Check the specific CNI error, IP allocation and subnet capacity |
| No matching instance type | NodePool/NodeClass constraints, resource sizes |

**Expected:** distinguish a genuinely capacity-constrained Pod from a Pod that no node type can satisfy due to incompatible constraints.

## 6. Lab 3 — Cluster Autoscaler architecture and diagnostics

CA simulates adding a node from each eligible group. At zero nodes, the provider must supply enough template information about labels, taints and resources. A group at its maximum cannot grow. An expander chooses among feasible alternatives. For example, `least-waste` favors less unused capacity after placement. It cannot fix an incompatible zone.

For a self-managed installation, use the namespace and Deployment discovered in section 4. For managed CA, use provider diagnostics. The status ConfigMap is optional and its location can vary.

```powershell
$caNs = Read-Host 'CA namespace'
$caName = Read-Host 'CA Deployment name'
kubectl --context $lab -n $caNs get deployment $caName -o yaml
kubectl --context $lab -n $caNs logs "deployment/$caName" '--since=30m' '--tail=300'
kubectl --context $lab -n $caNs get configmap cluster-autoscaler-status -o yaml
```

If the selected replica is idle, locate the leader's logs. Compare a Pod event such as `NotTriggerScaleUp` with the rejected templates. For `TriggeredScaleUp`, compare desired group size with actual instances and registered nodes. A requested increase can still fail at the provider.

### CA investigation checklist

1. Are Pending Pods truly unschedulable and eligible for scale-up?
2. Is the node group already at its maximum?
3. Does the node-group template satisfy Pod selector/taints/topology?
4. Are cloud quotas, launch permissions and instance capacity available?
5. Does the expander select a compatible group?
6. Are provisioning and node registration succeeding?
7. Are new nodes Ready with working CNI, DNS and image pulls?

**Expected:** isolate CA decision failure from cloud launch failure and node bootstrap failure.

## 7. Lab 4 — Karpenter resources and provisioning flow

Karpenter's AWS provider commonly uses:

- `NodePool`: scheduling requirements, limits, disruption policy.
- `EC2NodeClass`: AWS-specific subnets, security groups, AMI and instance profile/role settings.
- `NodeClaim`: concrete node provisioning request and lifecycle.

```powershell
kubectl --context $lab get nodepools.karpenter.sh
kubectl --context $lab get nodeclaims.karpenter.sh -o wide
kubectl --context $lab get nodes -L 'karpenter.sh/nodepool,topology.kubernetes.io/zone' -o wide
```

Run the following only for the self-managed AWS provider when discovery shows this API.

```powershell
kubectl --context $lab get ec2nodeclasses.karpenter.k8s.aws
```

**Expected:** correlate unschedulable Pods with NodePool selection, NodeClaim creation and node registration. CRD names and supported fields depend on Karpenter release; verify installed schemas before applying manifests.

## 8. Lab 5 — Review an illustrative Karpenter NodePool

**Design-only example. Do not apply to production without validating installed Karpenter version, NodeClass and cloud constraints.**

```yaml
apiVersion: karpenter.sh/v1
kind: NodePool
metadata:
  name: general-purpose
spec:
  template:
    spec:
      nodeClassRef:
        group: karpenter.k8s.aws
        kind: EC2NodeClass
        name: general-purpose
      requirements:
        - key: kubernetes.io/arch
          operator: In
          values: ["amd64"]
        - key: karpenter.sh/capacity-type
          operator: In
          values: ["on-demand"]
        - key: node.kubernetes.io/instance-type
          operator: In
          values: ["m6i.large", "m6i.xlarge", "m7i.large"]
  limits:
    cpu: "100"
  disruption:
    consolidationPolicy: WhenEmptyOrUnderutilized
    consolidateAfter: 5m
```

### Design considerations

- NodeClass must match subnet, security group, AMI and IAM configuration.
- Instance availability varies by region and zone.
- Restrictive instance lists reduce provisioning flexibility.
- The CPU limit applies to aggregate pool capacity. Parallel launches can overshoot it because checks are eventually consistent. Use billing alerts and cloud controls too.
- Test the example mentally. An arm64-only Pod has no compatible type here. An amd64 Pod requesting 4 CPU also cannot fit on a 4-vCPU node with less than 4 CPU allocatable. Check the referenced class and DaemonSet requests before expanding the list.
- Consolidation policies and API fields are version-sensitive.
- NodePool requirements must align with Pod affinity, tolerations and topology.

## 9. Lab 6 — Diagnose Karpenter provisioning failures

```powershell
$pool = Read-Host 'Discovered NodePool name'
kubectl --context $lab describe nodepool.karpenter.sh $pool
kubectl --context $lab get nodeclaims.karpenter.sh -o wide
```

If a relevant claim exists, match its pool, creation time, provider ID and node name. Multiple Pods may share one claim.

```powershell
$claim = Read-Host 'NodeClaim name'
kubectl --context $lab describe nodeclaim.karpenter.sh $claim
```

Read conditions in sequence. `Launched` indicates provider launch, `Registered` means the node joined Kubernetes, and `Initialized` requires readiness, cleared startup taints and expected resources. Inspect the first missing or false condition and its message. For an absent claim, start with pool readiness, requirements and controller logs.

### Failure matrix

| Symptom | Potential cause | Evidence |
|---|---|---|
| No NodeClaim created | NodePool mismatch/limits | NodePool conditions, controller logs |
| NodeClaim created but not launched | IAM, EC2 quota, instance capacity | NodeClaim status, cloud events |
| Instance launched but node absent | Bootstrap, networking, kubelet | Cloud logs, NodeClaim conditions |
| Node joins but NotReady | CNI, runtime, certificates | Node conditions, kube-system Pods |
| Pods remain Pending | Affinity, PVC topology, requests | Scheduler Events |
| Excessive nodes | Overbroad pools, workload churn | NodeClaims, consolidation metrics |

**Expected:** identify the failing stage rather than restarting Karpenter indiscriminately.

## 10. Lab 7 — Optional staging Pending Pod exercise

Use a disposable staging cluster without automatic provisioning. A label absent today might be supplied by a future node. This exercise tests scheduler diagnosis only. Skip it if you cannot confirm isolation. Use a fresh namespace and stop on any error.

```powershell
$stage = Read-Host 'Re-enter the verified disposable staging context'
if (!$stage -or $stage -cne $lab) { throw 'Repeat inventory in the staging context' }
$match = kubectl --context $lab get nodes -l 'ch068.example.com/nonexistent=required' -o name
if ($LASTEXITCODE -ne 0 -or $match) { throw 'Cannot confirm selector mismatch' }
$nsUid = kubectl --context $lab create namespace ch068 -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$nsUid) { throw 'Fresh namespace required' }
```

Save `ch068-pending.yaml` in the current directory.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: unschedulable-demo
  namespace: ch068
spec:
  restartPolicy: Never
  automountServiceAccountToken: false
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    seccompProfile:
      type: RuntimeDefault
  nodeSelector:
    kubernetes.io/os: linux
    ch068.example.com/nonexistent: "required"
  containers:
    - name: demo
      image: busybox:1.36
      command: ["/bin/sh", "-c", "sleep 300"]
      securityContext:
        allowPrivilegeEscalation: false
        capabilities:
          drop: ["ALL"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits:
          cpu: 50m
          memory: 32Mi
```

```powershell
$checkNs = kubectl --context $lab get namespace ch068 -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$nsUid -or $checkNs -ne $nsUid) { throw "Namespace changed" }
$demoUid = kubectl --context $lab -n ch068 create -f .\ch068-pending.yaml -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$demoUid) { throw 'Check admission and namespace policy' }
kubectl --context $lab -n ch068 get pod unschedulable-demo -o yaml
kubectl --context $lab -n ch068 describe pod unschedulable-demo
$clock = [Diagnostics.Stopwatch]::StartNew()
do {
    $raw = kubectl --context $lab -n ch068 '--request-timeout=10s' get pod unschedulable-demo -o json
    if ($LASTEXITCODE -ne 0) { throw "Cannot verify Pod" }
    $checkPod = $raw | ConvertFrom-Json -ErrorAction Stop
    if ($checkPod.metadata.uid -ne $demoUid -or $checkPod.metadata.deletionTimestamp -or
        $checkPod.spec.nodeName -or $checkPod.status.phase -in 'Failed','Succeeded') {
        throw 'Unexpected scheduling or Pod change. Stop and follow section 18.'
    }
    $scheduled = @($checkPod.status.conditions | Where-Object type -eq PodScheduled)
    $blocked = $checkPod.status.phase -eq 'Pending' -and $scheduled.Count -eq 1 -and
        $scheduled[0].status -eq 'False' -and $scheduled[0].reason -eq 'Unschedulable'
    if ($blocked) { break }
    Start-Sleep -Seconds 3
} while ($clock.Elapsed.TotalSeconds -lt 90)
if (!$blocked) { throw 'No unschedulable condition observed. Inspect Events and clean up.' }
$scheduled[0].message
kubectl --context $lab -n ch068 get events "--field-selector=involvedObject.uid=$demoUid"
if ($LASTEXITCODE -ne 0) { throw "Cannot verify scheduler Events" }
```

Use a cluster with Ready Linux workers. The loop allows about 90 seconds for scheduling evidence. If you need to repeat the observation, repeat only the reads against the original UID. Do not resubmit the create command. Verify that `spec.nodeName` is empty, `PodScheduled=False` has reason `Unschedulable`, and a scheduler event cites selector mismatch. Record other reasons separately. A quota rejection or an image pull error does not pass this test. Proceed immediately to section 18 for cleanup. The sleep timer starts only after container startup.

For a separate approved provisioning test, use a compatible pool with bounded growth and a cost ceiling. Record time from unschedulable demand to launch, registration, node readiness and Pod readiness. Remove the test workload and confirm capacity returns to the expected baseline under the configured policies.

## 11. Lab 8 — Scale-down, consolidation and disruption safety

### Cluster Autoscaler scale-down

CA evaluates requested resources relative to allocatable capacity, group minimums and configured timing. It identifies potentially unneeded nodes and evaluates whether their Pods can be safely moved. Scale-down can be blocked by Pod placement constraints, disruption rules, system workloads or configured CA policies.

### Karpenter consolidation and drift

Consolidation looks for opportunities to remove or replace nodes economically. Drift identifies nodes that diverge from desired configuration. In section 8, five minutes is a delay after Pod changes before considering consolidation. No deletion deadline follows from that setting.

NodePool disruption budgets limit voluntary node actions such as consolidation and drift. A PodDisruptionBudget (PDB) applies to matching Pods during eviction. For three healthy replicas with `minAvailable: 2`, one voluntary eviction can normally proceed. With only two healthy replicas, check for zero allowed disruptions. Inspect live PDB status and any overlapping budgets.

Expiration and infrastructure interruptions can bypass NodePool disruption budgets. The `karpenter.sh/do-not-disrupt` annotation cannot prevent those events. A configured node termination grace deadline can force Pod deletion even when eviction was blocked.

### Stateful safety checklist

1. Check PDBs and actual application quorum.
2. Check StatefulSet storage class, volume zone and attach/detach behavior.
3. Confirm leader/follower roles, replication lag and failover.
4. Validate terminationGracePeriodSeconds and shutdown hooks.
5. Review `karpenter.sh/do-not-disrupt` use where supported and approved.
6. Ensure capacity exists for replacement Pods before disruption.
7. Avoid simultaneous disruption across availability zones.

**Important:** a PDB alone does not guarantee database consistency or quorum safety. Apply database-specific safeguards.

## 12. Lab 9 — EKS versus AKS autoscaling operations

| Dimension | EKS | AKS |
|---|---|---|
| Group scaling | CA with EC2 Auto Scaling groups, including managed node groups | Managed CA with AKS node pools |
| Dynamic provisioning | Self-managed AWS Karpenter or EKS Auto Mode | AKS node auto-provisioning (NAP), based on Karpenter |
| Class referenced by a NodePool | AWS Karpenter uses `EC2NodeClass`. EKS Auto Mode uses `NodeClass` in `eks.amazonaws.com` | NAP uses `AKSNodeClass` |
| Launch evidence | Auto Scaling activity or NodeClaim, EC2 quota, subnet and role errors | AKS diagnostics, Azure activity logs, regional and VM family quota, identity errors |
| Network evidence | Check subnet availability and VPC CNI allocation for the configured networking mode | Check node subnet space and the Pod address pool for the selected Azure CNI mode |

The manifest in section 8 targets self-managed AWS Karpenter. The upstream NodePool schema can accept a structurally valid nodeClassRef even when that provider, class or matching subnet is absent. Check the NodePool conditions, class readiness and NodeClaim lifecycle before treating the pool as usable. Discover the actual provider API before adapting any example. Managed controllers may require control-plane logging through the cloud service. Verify supported combinations before planning migration.

## 13. Lab 10 — Capacity and cost modeling

Assume 12 Pending Pods each request 500m CPU and 1 GiB memory. Existing nodes have no schedulable headroom.

```text
Additional Pod requests:
CPU = 12 × 0.5 = 6 vCPU
Memory = 12 × 1 GiB = 12 GiB
```

A candidate node type has 4 vCPU and 16 GiB RAM, but allocatable is lower after system reservations.

### Capacity planning steps

1. Use **allocatable**, not advertised instance capacity.
2. Include DaemonSet overhead and per-node Pod count limits.
3. Consider CPU/memory fragmentation and topology.
4. Include network/IP and volume attachment limits.
5. Plan for rollout surge and failure-zone headroom.
6. Compare On-Demand/Spot interruption risk and workload tolerance.
7. Measure actual instance cost and provisioning time.

### Worked placement and cost estimate

Assume a new node has 3600m and 14 GiB allocatable. Required DaemonSets consume 400m and 2 GiB, leaving 3200m and 12 GiB. Assume eight remaining Pod slots with adequate IPs and no other constraints.

| Constraint | Pods per node |
|---|---:|
| CPU, floor(3200 / 500) | 6 |
| Memory, floor(12 / 1) | 12 |
| Remaining slots | 8 |

The smallest value wins. Twelve Pods need two nodes. If seven Pods require zone A and five require zone B, round up separately. Zone A needs two nodes and zone B needs one. At a hypothetical $0.20 per node-hour for four hours, compute costs $1.60 for two nodes or $2.40 for three. Add startup and idle time, storage and networking to estimate the full bill. These counts include no spare node for failure.

## 14. Lab 11 — Production incident tabletop

**Scenario:** HPA scales an API from 8 to 24 replicas. Ten Pods remain Pending. This API selects a Karpenter pool whose launches are blocked by EC2 quota. A separate CA group for other workloads is at maximum. PostgreSQL connection utilization is already 85%.

### Investigation tasks

1. Confirm desired, current and Ready replicas.
2. Inspect FailedScheduling reasons and eligible node pools.
3. Review CA maximum size and Karpenter NodeClaim failures.
4. Check subnet IPs, cloud quotas and zone capacity.
5. Calculate DB connection budget at 24 replicas.
6. Decide whether adding nodes will improve or worsen customer SLIs.
7. Choose a bounded mitigation with approver and rollback.
8. Verify node provisioning, Pod readiness and database health.
9. Document capacity, autoscaler and dependency preventive controls.

### Worked response

The CA group cannot serve the API under its current selector. Investigate the relevant NodeClaim and quota before changing any group maximum.

Suppose PostgreSQL permits 400 connections, with 40 reserved for operations and 80 budgeted to other clients. That leaves 280 for the API. At 15 connections per Pod, 24 Pods could open 360, exceeding the API budget by 80. With two extra concurrent Pods during rollout, floor(280 / 26) = 10 connections per Pod if each Pod has one pool. Include any additional terminating clients and worker processes. The observed 85% means 340 active or idle connections if measured against all 400. Do not add the full projected API count to that observation because it already includes existing API clients.

Use approved traffic controls to protect the database. Test pool changes against queue timeouts and latency before expanding capacity. Restore traffic gradually as Ready endpoints recover. Reverse the last traffic increment if database waits or error rates breach the agreed threshold.

## 15. Production troubleshooting runbook

### Detect

- Pending Pods with FailedScheduling.
- Desired replicas above Ready replicas.
- Node autoscaler scale-up failure or NodeClaim provisioning errors.
- Node capacity, subnet/IP, cloud quota or instance availability alerts.

### Diagnose

1. Capture cluster context, namespace, node groups/NodePools and timestamps.
2. Inspect scheduler Events and Pod placement constraints.
3. Confirm autoscaler ownership and configuration.
4. Review CA logs or Karpenter NodeClaims/controller logs.
5. Validate cloud launch, bootstrap and CNI readiness.
6. Evaluate stateful disruption and downstream capacity.

### Mitigate

1. Correct confirmed configuration/capacity constraints through approved changes.
2. Avoid unreviewed max-limit increases and expensive instance provisioning.
3. Preserve PDBs, quorum and volume topology.
4. Apply rate limiting/load shedding if application or DB cannot scale safely.
5. Document rollback and cost impact.

### Verify

- New nodes become Ready and register correctly.
- Pending Pods schedule and become Ready.
- Customer latency/error rate returns to SLO.
- Database and queue dependencies remain healthy.
- Autoscaler stops unexpected provisioning and consolidation churn.

## 16. Operational observability

### Kubernetes metrics examples

Use a single cluster with deduplicated kube-state-metrics series. If your backend spans clusters, filter to one cluster or retain its label in every aggregation. First count all Pending Pods, including those already bound.

```promql
sum by (namespace) (kube_pod_status_phase{phase="Pending"})
```

Then count Pods marked unschedulable. Investigate persistent values with scheduler events. The metric cannot distinguish a selector mismatch from CPU shortage.

```promql
sum by (namespace) (kube_pod_status_unschedulable)
```

List nodes whose Ready condition is false or unknown. A missing series can also mean a scrape problem. Monitor exporter health separately.

```promql
kube_node_status_condition{condition="Ready",status=~"false|unknown"} == 1
```

The following total includes cordoned and unhealthy nodes. It measures advertised allocatable cores before workload requests. Use per-node placement checks to determine available headroom.

```promql
sum(kube_node_status_allocatable{resource="cpu",unit="core"})
```

Metric names/labels and availability depend on kube-state-metrics version. Combine with cloud autoscaler/Karpenter metrics, instance launch errors and billing dashboards.

### Alert priorities

- Sustained Pending Pods due to insufficient capacity.
- Node-group/NodePool maximum reached.
- Cloud quota or subnet IP exhaustion.
- NodeClaims stuck in provisioning.
- Unhealthy node registration.
- Excessive consolidation or disruption.
- Rapid cloud spend increase.

## 17. Acceptance checklist

- [ ] CA and Karpenter architecture compared accurately.
- [ ] Autoscaler ownership inventoried for the cluster.
- [ ] Pending Pod scheduler Events classified.
- [ ] CA node-group bounds and logs reviewed.
- [ ] Karpenter NodePools, NodeClasses and NodeClaims inspected.
- [ ] Cloud quota, subnet IP and instance availability failure paths reviewed.
- [ ] Isolated staging Pending exercise completed or marked not run.
- [ ] Consolidation, PDB and stateful quorum safety assessed.
- [ ] EKS and AKS differences documented.
- [ ] Capacity/cost model calculated using allocatable resources.
- [ ] Incident tabletop and runbook acceptance completed.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

## 18. Cleanup

Use the original session only if section 10 created the demo. Stop on an identity mismatch. Retain the namespace for the staging owner to dispose of after review.

```powershell
$currentNs = kubectl --context $lab get namespace ch068 -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace mismatch' }
$currentPod = kubectl --context $lab -n ch068 get pod unschedulable-demo -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$demoUid -or $currentPod -ne $demoUid) { throw 'Pod mismatch' }
kubectl --context $lab -n ch068 delete pod unschedulable-demo '--timeout=90s'
if ($LASTEXITCODE -ne 0) { throw 'Inspect deletion status' }
kubectl --context $lab -n ch068 get pods
```

Confirm that the demo Pod is absent. Do not delete CA, Karpenter, NodePools, NodeClaims or production nodes as part of training cleanup.

**Status:** Draft — full runtime validation and independent review pending.

## 19. References

- [Cluster Autoscaler (Kubernetes Autoscaler repository)](https://github.com/kubernetes/autoscaler/tree/master/cluster-autoscaler)
- [Karpenter Documentation](https://karpenter.sh/docs/)
- [Karpenter NodePools](https://karpenter.sh/docs/concepts/nodepools/)
- [Karpenter NodeClaims](https://karpenter.sh/docs/concepts/nodeclaims/)
- [Karpenter Disruption](https://karpenter.sh/docs/concepts/disruption/)
- [Kubernetes Scheduling](https://kubernetes.io/docs/concepts/scheduling-eviction/kube-scheduler/)
- [Kubernetes Resource Management](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Kubernetes Disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Kubernetes node autoscaling](https://kubernetes.io/docs/concepts/cluster-administration/node-autoscaling/)
- [Cluster Autoscaler FAQ](https://github.com/kubernetes/autoscaler/blob/master/cluster-autoscaler/FAQ.md)
- [EKS Auto Mode NodeClass](https://docs.aws.amazon.com/eks/latest/userguide/create-node-class.html)
- [AKS node auto-provisioning](https://learn.microsoft.com/en-us/azure/aks/node-auto-provisioning)
- [AKS NAP operations](https://learn.microsoft.com/en-us/azure/aks/use-node-auto-provisioning)
- [Pod metrics](https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/workload/pod-metrics.md)
- [Node metrics](https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/cluster/node-metrics.md)

---

[← Previous · 067](067-vertical-pod-autoscaler.md) · [Chapter index](../README.md) · [Next · Chapter 069 — CPU, Memory, Network and Storage Capacity Planning →](069-cpu-memory-network-and-storage-capacity-planning.md)
