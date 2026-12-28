# Chapter 082 — AKS Node Pools and Autoscaling

**Track:** Kubernetes Administration · **Part 17 — Azure Kubernetes Service**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, Azure platform and FinOps engineers  
**Prerequisites:** Chapters 021–025 and 081; Azure CLI, kubectl, Windows PowerShell, kubelogin; approved AKS staging cluster; Metrics Server or equivalent for utilization inspection

## 1. Production scenario and mission

An AKS platform runs latency-sensitive APIs, stateful services and batch workloads. During peak processing, new Pods remain Pending while the cluster autoscaler cannot provision additional nodes. Meanwhile, an oversized system pool creates unnecessary spend, a Spot pool loses capacity during an eviction, and a node image upgrade stalls because a PodDisruptionBudget prevents safe eviction.

**Mission:** inventory AKS node pools, plan stable and elastic capacity, validate autoscaling behavior, investigate scheduling and Azure quota failures, and design safe node lifecycle procedures.

**Safety:** scaling, node pool upgrades, Spot tests, node drains and deletion can disrupt services and incur Azure charges. All mutating exercises require an approved staging subscription, budget and rollback plan. Do not force-delete database Pods or remove quorum members to complete a lab.

### Learning outcomes

1. Explain AKS system and user node pools and underlying VM Scale Sets.
2. Compare manual scaling, cluster autoscaler and workload-level HPA.
3. Design CPU/memory capacity, max Pods, IP headroom and upgrade surge.
4. Configure node pool labels, taints, zones and workload placement.
5. Understand Spot node pool eviction and retry semantics.
6. Troubleshoot Pending Pods and autoscaler scale-up failures.
7. Apply PodDisruptionBudgets and graceful termination.
8. Plan node image, OS and Kubernetes upgrades.
9. Monitor VMSS health, node pressure and cloud cost.
10. Produce an operational node pool readiness report.

## 2. AKS node pool architecture

| Decision | Responsible component | Evidence |
|---|---|---|
| Change the number of replicas | HPA or a workload owner | Desired replicas, metric values and HPA conditions |
| Place each new Pod | Scheduler | PodScheduled condition, node name and scheduling events |
| Add eligible capacity | AKS cluster autoscaler | Unschedulable Pods, pool bounds and autoscaler decisions |
| Provision infrastructure | AKS and Azure Compute | Pool operations, quota errors and VM provisioning |
| Make new capacity usable | Node bootstrap, kubelet and CNI | Ready condition, allocatable resources and Pod sandbox events |

A manually sized pool stays at its requested count until changed by an operator or another management operation. Do not combine manual node scaling or independent VMSS autoscale rules with the AKS cluster autoscaler on the same pool.

The Kubernetes scheduler selects existing eligible nodes. The cluster autoscaler adjusts supported node pool capacity when unschedulable Pods indicate a need, subject to pool bounds, quotas, subnet capacity and constraints. The Horizontal Pod Autoscaler (HPA) changes workload replica counts; it does not create VM nodes directly.

### Pool choices

| Pool | Typical workloads | Operational consideration |
|---|---|---|
| System | CoreDNS and essential system Pods | Reliable capacity and upgrade headroom |
| User general | Stateless APIs | Autoscaling and zone distribution |
| User stateful | Database/application state | Disk topology, PDB, stable capacity |
| User Spot | Retryable batch jobs | Eviction, checkpointing and taints |
| User GPU | ML inference/training | GPU quota, drivers and device plugin |

This exercise uses traditional VM Scale Set pools on AKS Standard. Virtual Machines pools have a different scaling API. Node auto-provisioning and AKS Automatic are outside the lab. A pool marked System can still accept application Pods unless scheduling controls prevent it.

## 3. Lab 1 — Verify subscription, cluster and node pool inventory

For the private cluster from [Chapter 081](081-azure-aks-architecture-and-provisioning.md), reuse sections 3–6 and 11 in a fresh PowerShell session. Skip provisioning. Keep the isolated kubeconfig, approved Azure identity, subscription, cluster variables and helpers in that session. Match the authenticated subject and resource ID to the change record. Keep inventory and logs private.

```powershell
Confirm-Ch081Target
Invoke-Ch081Kube auth whoami
$aks = Get-Ch081Cluster
$aks.id
$aks.autoScalerProfile
Invoke-Ch081Azure aks nodepool list -g $resourceGroup --cluster-name $cluster
Invoke-Ch081Kube get nodes -o wide
```

Stop on an unexpected target or a failed command. Record pool mode, backing type, priority, VM SKU, count, scaling bounds, OS image, zones and upgrade settings. Sections 8, 9, 12 and 18 contain optional changes. Use an exclusive staging pool and approved time and spend limits. For a shared cluster without that boundary, complete the read-only inventory and tabletop only.

## 4. Lab 2 — Inspect node capacity, topology and pressure

```powershell
Invoke-Ch081Kube get nodes -L 'kubernetes.azure.com/agentpool,topology.kubernetes.io/zone,kubernetes.azure.com/mode' -o wide
Invoke-Ch081Kube describe nodes
$apis = Invoke-Ch081Kube api-resources -o name
if ($apis -contains 'nodes.metrics.k8s.io') { Invoke-Ch081Kube top nodes }
Invoke-Ch081Kube get pods -A -o wide
Invoke-Ch081Kube get pods -A '--field-selector=status.phase=Pending'
Invoke-Ch081Kube get events -A '--sort-by=.metadata.creationTimestamp'
Invoke-Ch081Kube get pdb -A
```

The resource metrics API supplies current usage. Discovery alone cannot prove it works. Compare scheduled requests to allocatable resources on each eligible node. Subtract DaemonSet requests once and avoid subtracting kubelet reservations already excluded from allocatable. Check memory, disk and PID pressure. Creation timestamps show when event objects first appeared, which may differ from their latest observation.

**Worked example.** Two eligible nodes each have 600m CPU, 700 MiB memory and three Pod slots free after existing requests. A 250m, 256 MiB replica fits twice per node. Four replicas fit in total, even though six slots are available. A fifth needs another eligible node or released capacity. Verify addresses, volume limits and placement constraints separately. Low CPU usage alone cannot establish scheduling headroom.

### Capacity worksheet

```text
Node pool and VM SKU:
System/user mode:
Node count, min and max:
Availability zones:
CPU/memory allocatable:
CPU/memory requested:
DaemonSet/system overhead:
Pod density and max Pods:
VNet/subnet free IP headroom:
Upgrade surge capacity:
Azure VM quota:
Spot versus regular:
Cost owner and budget:
```

**Expected:** distinguish allocatable capacity, scheduled requests and actual utilization.

## 5. Lab 3 — Inspect node pool configuration and VMSS backing

Use the Linux user pool named `apps` from Chapter 081. The examples deliberately fail closed if its identity or backing type cannot be established. For another environment review the pool name and both manifest selectors together before adapting the lab.

```powershell
$pool = 'apps'
$poolId = "$expectedId/agentPools/$pool"
function Get-Ch082Pool {
    Confirm-Ch081Target
    $item = Invoke-Ch081Azure aks nodepool show -g $resourceGroup --cluster-name $cluster -n $pool | ConvertFrom-Json
    $kind = $item.typePropertiesType
    if (!$kind) { $kind = $item.type }
    if ($item.id -ne $poolId -or $item.name -ne 'apps' -or $kind -ne 'VirtualMachineScaleSets' -or $item.mode -ne 'User' -or $item.osType -ne 'Linux' -or $item.scaleSetPriority -notin @('Regular',$null) -or $item.provisioningState -ne 'Succeeded') { throw 'Check approved regular VMSS user pool' }
    return $item
}
$before = Get-Ch082Pool
$before | Select-Object -Property @('id','vmSize','count','enableAutoScaling','minCount','maxCount','maxPods','availabilityZones','osSku','nodeImageVersion','orchestratorVersion','upgradeSettings','vnetSubnetId')
Invoke-Ch081Azure vmss list -g $aks.nodeResourceGroup --query '[].{Name:name,Id:id,Sku:sku.name,Capacity:sku.capacity}'
Invoke-Ch081Kube get nodes -l 'kubernetes.azure.com/agentpool=apps' -o 'custom-columns=NAME:.metadata.name,PROVIDER:.spec.providerID'
```

Compare each node provider ID with its scale set in the AKS node resource group. Record the original settings and count outside the session in the restricted change record. Review actual node labels, taints, VMSS health and other workloads. Manage the pool through AKS or the approved IaC owner. Direct scale set edits can conflict with reconciliation.

## 6. Lab 4 — Design system and user pool separation

### Placement strategy

- Reserve reliable system capacity for cluster-critical add-ons.
- Keep application workloads in user pools where practical.
- Use node labels/affinity and taints/tolerations for intentional placement.
- Avoid hard constraints that prevent critical workload recovery.
- Spread critical replicas across available failure domains.
- Use PDBs, graceful termination and spare capacity for upgrades.
- Align stateful workload zones with Azure Disk volume topology.

### Placement review

Review this excerpt from section 9 as part of the Pod template. It is not a standalone manifest.

```yaml
nodeSelector:
  kubernetes.io/os: linux
  kubernetes.azure.com/agentpool: apps
topologySpreadConstraints:
  - maxSkew: 1
    topologyKey: topology.kubernetes.io/zone
    whenUnsatisfiable: ScheduleAnyway
    labelSelector:
      matchLabels:
        app: burst
```

The selector makes the pool mandatory. A toleration permits scheduling past a matching taint but does not attract a Pod. ScheduleAnyway prefers a lower skew and can still place replicas in one zone. Compare actual placement with the resilience objective. For a strict policy, review DoNotSchedule, minimum domains and failure behavior before rollout.

The autoscaler cannot request a particular zone within a multi-zone VMSS. For zonal disks consider separate per-zone pools and evaluate balancing similar groups. Confirm PV node affinity, eligible zones and spare capacity before moving a database replica.

## 7. Lab 5 — Understand AKS cluster autoscaler

The cluster autoscaler evaluates unschedulable Pods and node pool scaling options. It respects supported node pool bounds and Kubernetes scheduling constraints.

```powershell
Get-Ch082Pool | Select-Object -Property @('enableAutoScaling','minCount','maxCount','count')
Invoke-Ch081Kube get pods -A '--field-selector=status.phase=Pending'
Invoke-Ch081Kube get events -A '--sort-by=.metadata.creationTimestamp'
Invoke-Ch081Kube -n kube-system get configmap cluster-autoscaler-status '--ignore-not-found' -o yaml
```

Check PodScheduled=False with reason Unschedulable and the FailedScheduling detail. A Pod already assigned to a node but waiting on image pull, volume mount or sandbox creation needs a different investigation. Look for TriggeredScaleUp or NotTriggerScaleUp events and correlate with Azure operations. Missing status or events alone cannot prove the autoscaler is disabled.

### Scale-up prerequisites

1. Pool autoscaling enabled.
2. `maxCount` greater than current count.
3. Pod requests fit at least one eligible node SKU.
4. Node selectors, taints and topology permit scheduling.
5. Azure VM family quota and regional capacity available.
6. Node subnet and CNI IP headroom sufficient.
7. Cluster identity and networking permissions correct.

### Why nodes can stay after load falls

The autoscaler evaluates whether Pods can move elsewhere without violating placement or eviction constraints. Review utilization based on requests, delay after adding nodes, unneeded time, minimum pool size, local storage and disruption budgets. The autoscaler profile applies cluster-wide. Changing the maximum limits future expansion and does not guarantee immediate removal of excess nodes.

## 8. Lab 6 — Plan a bounded autoscaler change

**Optional billable change.** Use only with exclusive control of the selected pool. Confirm that an IaC reconciler will not overwrite the change. Check family and regional vCPU quotas, subnet and Overlay capacity, zone availability and spend for four nodes plus maintenance surge. Verify that the pool can safely lose capacity down to two nodes. Skip if already configured for the exercise or if the original count falls outside the proposed range.

```powershell
$minNodes = 2
$maxNodes = 4
$current = Get-Ch082Pool
if ($current.enableAutoScaling -ne $before.enableAutoScaling -or $current.minCount -ne $before.minCount -or $current.maxCount -ne $before.maxCount -or $current.count -ne $before.count) { throw 'Recheck changed baseline' }
if ($current.count -lt $minNodes -or $current.count -gt $maxNodes) { throw 'Review pool size' }
if ($current.enableAutoScaling -eq $true) {
    $action = '--update-cluster-autoscaler'
} elseif ($current.enableAutoScaling -eq $false) {
    $action = '--enable-cluster-autoscaler'
} else { throw 'Unknown autoscaler state' }
if ((Read-Host 'Enter approved pool resource ID to apply 2 to 4 bounds') -ine $poolId) { throw 'Cancelled' }
$fresh = Get-Ch082Pool
foreach ($field in @('count','minCount','maxCount','enableAutoScaling','vmSize','maxPods','vnetSubnetId')) {
    if ($fresh.$field -ne $current.$field) { throw "Pool changed during approval ($field)" }
}
Invoke-Ch081Azure aks nodepool update -g $resourceGroup --cluster-name $cluster -n $pool $action --min-count $minNodes --max-count $maxNodes | Out-Null
$after = Get-Ch082Pool
if (!$after.enableAutoScaling -or $after.minCount -ne $minNodes -or $after.maxCount -ne $maxNodes) { throw 'Verify resulting bounds' }
```

If the API omits the autoscaling flag or returns null, leave the change unexecuted and verify manual sizing with the platform owner. Record the Azure operation result, UTC time and resulting settings. On timeout inspect the actual resource before any retry. Enabling autoscaling may change existing capacity even with no lab Pods. Review section 18 before starting.

## 9. Lab 7 — Generate safe staging scheduling demand

Use a fresh, exclusive namespace. Review the manifest, substitute an approved immutable BusyBox digest with the required applets and save `ch082-burst.yaml`. Three replicas request 750m CPU and 768 MiB before admission changes. The HTTP server is mostly idle. Its requests exercise scheduling, not CPU load.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: burst
  namespace: ch082
spec:
  replicas: 3
  selector:
    matchLabels:
      app: burst
  template:
    metadata:
      labels:
        app: burst
    spec:
      automountServiceAccountToken: false
      nodeSelector:
        kubernetes.io/os: linux
        kubernetes.azure.com/agentpool: apps
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        seccompProfile: {type: RuntimeDefault}
      terminationGracePeriodSeconds: 30
      topologySpreadConstraints:
        - maxSkew: 1
          topologyKey: topology.kubernetes.io/zone
          whenUnsatisfiable: ScheduleAnyway
          labelSelector:
            matchLabels:
              app: burst
      containers:
        - name: burst
          image: busybox:1.36
          command: ["sh", "-ec", "mkdir -p /tmp/site && echo ch082-ok > /tmp/site/index.html && exec httpd -f -p 8080 -h /tmp/site"]
          securityContext:
            allowPrivilegeEscalation: false
            capabilities: {drop: ["ALL"]}
          ports:
            - containerPort: 8080
          readinessProbe:
            httpGet:
              path: /
              port: 8080
            initialDelaySeconds: 3
            periodSeconds: 5
          resources:
            requests:
              cpu: 250m
              memory: 256Mi
            limits:
              cpu: 500m
              memory: 512Mi
```

Capture initial capacity and retain the same session through cleanup. Only proceed if the pool and your approved budget can support this demand.

The placement check needs read access to the Deployment, its ReplicaSets, Pods and assigned Nodes. It follows controller UIDs so another workload with the same label cannot satisfy the check. If any read is denied, record placement as unverified.

```powershell
$startPool = Get-Ch082Pool
$startPool.count
Invoke-Ch081Kube get nodes -l 'kubernetes.azure.com/agentpool=apps' -o wide
$labUid = Invoke-Ch081Kube create namespace ch082 -o 'jsonpath={.metadata.uid}'
$labIds = @{}
function Confirm-Ch082Lab {
    Confirm-Ch081Target
    $actual = Invoke-Ch081Kube get namespace ch082 -o 'jsonpath={.metadata.uid}'
    if (!$labUid -or $actual -cne $labUid) { throw 'Namespace changed' }
}
function New-Ch082Object($path, $name) {
    Confirm-Ch082Lab
    $preview = Invoke-Ch081Kube -n ch082 create '--dry-run=server' -f $path -o json | ConvertFrom-Json
    $kind = @{ 'deployment/burst'='Deployment'; 'pdb/burst'='PodDisruptionBudget' }[$name]
    if (!$kind -or $preview.kind -cne $kind -or $preview.metadata.name -cne 'burst' -or $preview.metadata.namespace -cne 'ch082') { throw 'Unexpected object' }
    if ($kind -eq 'Deployment' -and ($preview.spec.replicas -ne 3 -or $preview.spec.template.spec.nodeSelector.'kubernetes.azure.com/agentpool' -cne 'apps')) { throw 'Review placement or count' }
    $labIds[$name] = Invoke-Ch081Kube -n ch082 create -f $path -o 'jsonpath={.metadata.uid}'
    if (!$labIds[$name]) { throw 'Missing object identity' }
}
$started = [DateTime]::UtcNow
New-Ch082Object '.\ch082-burst.yaml' 'deployment/burst'
try {
    Invoke-Ch081Kube -n ch082 rollout status deployment/burst '--timeout=300s'
} finally {
    Invoke-Ch081Kube -n ch082 get pods -o wide
    Invoke-Ch081Kube -n ch082 get events '--sort-by=.metadata.creationTimestamp'
    Invoke-Ch081Kube get nodes -l 'kubernetes.azure.com/agentpool=apps' -L 'topology.kubernetes.io/zone'
}
$elapsed = [DateTime]::UtcNow - $started
$elapsed.TotalSeconds
$eligible = Invoke-Ch081Kube get nodes -l 'kubernetes.azure.com/agentpool=apps' -o json | ConvertFrom-Json
Confirm-Ch082Lab
$live = Invoke-Ch081Kube -n ch082 get deployment/burst -o json | ConvertFrom-Json -ErrorAction Stop
if ($live.metadata.uid -cne $labIds['deployment/burst'] -or $live.metadata.deletionTimestamp -or
    !$live.metadata.generation -or $live.status.observedGeneration -ne $live.metadata.generation -or
    $live.spec.replicas -ne 3 -or $live.status.replicas -ne 3 -or $live.status.updatedReplicas -ne 3 -or
    $live.status.availableReplicas -ne 3 -or $live.status.readyReplicas -ne 3) { throw 'Check current rollout' }
$pods = Invoke-Ch081Kube -n ch082 get pods -l 'app=burst' -o json | ConvertFrom-Json -ErrorAction Stop
if ($pods.items.Count -ne 3) { throw 'Check replica count' }
foreach ($pod in $pods.items) {
    $ready = @($pod.status.conditions | Where-Object type -eq Ready)
    $owner = @($pod.metadata.ownerReferences | Where-Object controller -eq $true)
    if ($pod.metadata.deletionTimestamp -or !$pod.spec.nodeName -or $ready.Count -ne 1 -or
        $ready[0].status -ne 'True' -or $owner.Count -ne 1 -or $owner[0].kind -ne 'ReplicaSet') {
        throw 'Expected a Ready replica'
    }
    $rsName = $owner[0].name
    $rs = Invoke-Ch081Kube -n ch082 get replicaset $rsName -o json | ConvertFrom-Json -ErrorAction Stop
    $parent = @($rs.metadata.ownerReferences | Where-Object controller -eq $true)
    if (!$owner[0].uid -or $rs.metadata.uid -cne $owner[0].uid -or $rs.metadata.deletionTimestamp -or
        $parent.Count -ne 1 -or $parent[0].kind -ne 'Deployment' -or
        $parent[0].uid -cne $live.metadata.uid) { throw 'Unexpected workload owner' }
    $node = Invoke-Ch081Kube get node $pod.spec.nodeName -o json | ConvertFrom-Json -ErrorAction Stop
    $nodeReady = @($node.status.conditions | Where-Object type -eq Ready)
    if ($node.metadata.deletionTimestamp -or $nodeReady.Count -ne 1 -or $nodeReady[0].status -ne 'True' -or
        $node.metadata.labels.'kubernetes.azure.com/agentpool' -cne 'apps') { throw 'Check placement and node health' }
    $pod.spec.containers | Select-Object -Property @('name','resources')
}
Get-Ch082Pool | Select-Object -Property @('count','enableAutoScaling','maxCount')
```

Record Pod creation and Ready transition times, scheduling events and node registration. The displayed elapsed time includes observation overhead. The workload keeps running after an observation timeout. Preserve evidence and proceed to safe cleanup if the window closes.

| Observation | Interpretation |
|---|---|
| Existing nodes fit all replicas | Placement tested. Scale-up remains unverified. |
| Unschedulable Pods, correlated scale-up event, new Ready node and placement | Record the before and after node IDs and latency. Exclude concurrent changes. |
| No suitable node template or pool at maximum | Investigate constraints or bounds before requesting capacity. |

Never increase demand simply to force a scaling event. If creation fails partway, reconcile actual objects with the owner. Do not adopt an existing namespace.

## 10. Lab 8 — Distinguish HPA from node autoscaling

HPA changes Pod replica count based on supported metrics; cluster autoscaler adds nodes when needed for scheduling.

After a successful section 9 run, inspect the Deployment. The HPA below is for calculation only. Do not apply it during the fixed-replica exercise.

```powershell
Confirm-Ch082Lab
Invoke-Ch081Kube get hpa -A
Invoke-Ch081Kube -n ch082 get deployment burst
if ($apis -contains 'pods.metrics.k8s.io') { Invoke-Ch081Kube -n ch082 top pods }
```

### Illustrative HPA

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: burst
  namespace: ch082
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: burst
  minReplicas: 3
  maxReplicas: 6
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 60
```

With equal 250m requests, 150m usage is 60% utilization per Pod. At an average 200m, utilization is 80%. With three Ready replicas and complete metrics, the simplified recommendation is ceil(3 × 80 / 60) = 4. Six replicas would request 1,500m and 1,536 MiB. Real decisions also account for tolerance, missing samples, readiness, limits and stabilization. If adopting HPA, coordinate ownership of the replicas field with GitOps.

The HPA needs working metrics and CPU requests for relevant containers, including injected sidecars. Do not interpret an HPA with unknown metrics as a node autoscaler failure.

## 11. Lab 9 — Spot node pool design and interruption handling

Spot capacity is appropriate only for workloads that tolerate eviction and retries.

### Spot checklist

- Explicit Spot pool taints and workload tolerations.
- Retryable, idempotent jobs or checkpointed consumers.
- Appropriate termination handling and queue visibility.
- Preapproved regular-priority fallback for retryable work.
- Diverse VM SKU and AZ strategy where supported.
- Monitoring of eviction and pending time.
- No reliance on Spot for critical system Pods or database primaries.

```powershell
Invoke-Ch081Azure aks nodepool list -g $resourceGroup --cluster-name $cluster --query '[].{Name:name,Priority:scaleSetPriority,Eviction:scaleSetEvictionPolicy,Count:count,Mode:mode}'
Invoke-Ch081Kube get nodes -L 'kubernetes.azure.com/scalesetpriority,kubernetes.azure.com/agentpool'
```

AKS Spot nodes carry the `kubernetes.azure.com/scalesetpriority=spot:NoSchedule` taint. A matching toleration permits placement. A required Spot selector prevents fallback to regular capacity. For a fallback design use a suitable preference with approved regular pools or explicitly resubmit through a separate queue. Budget the fallback.

**Tabletop.** A worker commits output, then loses its node before acknowledging the message. On redelivery check a durable idempotency key before writing again. Verify one committed result and bounded retries even if no shutdown hook ran.

**Expected:** a Spot interruption tabletop and documented fallback, not an intentional eviction of production nodes.

## 12. Lab 10 — PodDisruptionBudgets and graceful node drains

After confirming three Ready replicas and no overlapping budget, save `ch082-pdb.yaml`.

```yaml
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: burst
  namespace: ch082
spec:
  minAvailable: 2
  selector:
    matchLabels:
      app: burst
```

```powershell
Confirm-Ch082Lab
Invoke-Ch081Kube -n ch082 get pdb
New-Ch082Object '.\ch082-pdb.yaml' 'pdb/burst'
Invoke-Ch081Kube -n ch082 describe pdb burst
Invoke-Ch081Kube -n ch082 get pdb burst -o yaml
```

Wait for status.observedGeneration to match metadata.generation. With three healthy replicas, no in-flight disruptions and minAvailable 2, expect one permitted eviction. At two healthy replicas expect zero. Recheck live status before every eviction. The HPA example keeps a floor of three because a floor of two could leave no voluntary eviction budget. A PDB does not prevent replica-count reductions, direct Pod deletion or Spot loss.

### Safe drain considerations

- Ensure sufficient ready replicas and replacement capacity.
- Confirm PDB `disruptionsAllowed` before voluntary eviction.
- Check stateful storage attachment and zone placement.
- Respect `terminationGracePeriodSeconds`.
- The drain force option allows removal of unmanaged Pods. It does not bypass a PDB. Do not disable eviction checks. Resolve health and placement blockers first.
- Remember PDBs do not prevent every involuntary disruption.

**Expected:** a reviewed drain plan. No node is drained by this lab.

## 13. Lab 11 — Node image and Kubernetes upgrade planning

```powershell
Get-Ch082Pool | Select-Object -Property @('orchestratorVersion','nodeImageVersion','upgradeSettings','provisioningState')
Invoke-Ch081Azure aks get-upgrades -g $resourceGroup -n $cluster
Invoke-Ch081Azure aks nodepool get-upgrades -g $resourceGroup --cluster-name $cluster --nodepool-name $pool
Invoke-Ch081Kube get pdb -A
Invoke-Ch081Kube get pods -A -o wide
```

An image-only upgrade refreshes the worker OS image without advancing the Kubernetes minor version. It can still recycle nodes. For a version upgrade, confirm the supported control-plane path and node pool compatibility before scheduling worker changes. Check automatic upgrade and maintenance settings to avoid simultaneous operations.

### Upgrade runbook

1. Verify supported AKS Kubernetes version and node OS image.
2. Review add-on/CSI/CNI compatibility.
3. Check PDBs and maintenance windows.
4. Validate max surge and subnet/VM quota headroom.
5. Upgrade staging first, one pool at a time where appropriate.
6. Monitor node readiness, Pod rescheduling and application SLIs.
7. Verify storage and network connectivity after replacement.
8. Stop expansion if quorum, replication lag or service objectives breach approved limits. Plan a compatible replacement pool and workload recovery. Do not assume a version downgrade.

**Expected:** an approved node image and version upgrade plan, not an executed production upgrade.

## 14. Lab 12 — Autoscaler failure incident tabletop

**Scenario:** Pods are Pending during a peak ingestion job; the user pool has reached its configured maximum, subnet IPs are low, and the requested VM SKU is unavailable in one zone.

### Investigation

1. Read `FailedScheduling` Events.
2. Confirm autoscaler enabled and maxCount.
3. Check Pod CPU/memory requests against node SKU.
4. Check node selectors, taints and topology spread.
5. Inspect Azure quota and regional VM capacity.
6. Review subnet IP availability and CNI mode.
7. Verify cluster identity permissions.
8. Evaluate an approved alternate pool/SKU or quota change.
9. Confirm recovery without violating database topology.
10. Record time-to-recovery, cost and prevention.

**Decision example.** At 4/4 nodes the bound explains why that pool cannot grow. A capacity error from another zone or earlier operation is a separate risk. Raising the maximum cannot resolve an exhausted subnet or an impossible selector. Pause new batch submissions, protect database capacity and assess an eligible regular pool with verified network headroom. Confirm queued work drains and API latency recovers before resuming ingestion.

## 15. Lab 13 — Cost and capacity acceptance project

### Cost model

```text
System pool VM-hours:
User pool VM-hours:
Spot node VM-hours:
Azure Disk volumes and snapshots:
Public IP / Load Balancer / NAT Gateway:
Azure Monitor and Log Analytics:
Upgrade surge capacity:
Reserved Instances / Savings Plan applicability:
Idle nodes and overprovisioning:
Monthly budget and owner:
```

**Worked estimate.** Moving from two to four workers for 90 minutes adds three VM-hours. One extra surge VM for 30 minutes adds another 0.5 VM-hours if it is outside that count. Multiply each incremental duration by its applicable regional rate and account for disks, logs and network charges separately. With four nodes plus one concurrent surge, plan five node IPs and five IPv4 Overlay /24 blocks for this pool, plus other pools and reserves.

### Capacity acceptance

- System pool has resilient baseline capacity.
- User pool has bounded autoscaler settings.
- Pods can schedule under expected peak requests.
- Quotas and subnet headroom support node growth.
- Stateful workloads preserve volume topology.
- Spot workloads can recover from interruption.
- PDBs permit safe maintenance.
- Alerts exist for Pending Pods, NotReady nodes and cost spikes.

## 16. Production node pool operations runbook

### Detect

1. Identify impacted application and Pending Pods.
2. Check node pool count, autoscaler bounds and node health.
3. Inspect scheduler Events, quotas and resource requests.
4. Check Azure VMSS health, SKU availability and subnet IPs.
5. Review storage and topology constraints.

### Remediate

1. Correct invalid scheduling constraints first.
2. Increase capacity only within approved limits and budget.
3. Use supported AKS node pool APIs, not direct VMSS edits.
4. Protect stateful Pods and verify PDBs.
5. Confirm new nodes Ready and application SLO recovery.

### Prevent

1. Alert on Pending Pods and node provisioning latency.
2. Forecast CPU/memory and subnet IP growth.
3. Review system pool and user pool cost monthly.
4. Test Spot interruption recovery.
5. Plan node image and Kubernetes upgrades.
6. Audit PDBs and graceful termination behavior.

## 17. Troubleshooting matrix

| Symptom | Likely cause | Investigation |
|---|---|---|
| Autoscaler not scaling | Disabled or max reached | Node pool config |
| Pods Pending | Requests, affinity, taints | Scheduler Events |
| New nodes NotReady | Bootstrap, CNI, identity | Node conditions, VMSS |
| Scale-up fails | VM quota/SKU unavailable | Azure quotas, Activity Log |
| IP exhaustion | Subnet/CNI limits | VNet IP capacity |
| PDB blocks upgrade | Insufficient available replicas | PDB status |
| Spot workload interrupted | Capacity eviction | Job retries, events |
| Node pool update stuck | Surge, quota, drain | AKS operations, PDB |
| Database Pod cannot schedule | Zonal PV constraint | PV affinity and eligible zones |
| Disk attach fails after scheduling | Prior attachment or node limit | CSI events and VolumeAttachment |
| Cost spike | Excess node count or SKU | Cost Management |

## 18. Cleanup and safety

Use the same exclusive lab session. Stop if the namespace or objects changed, an unexpected HPA exists or another operator is editing resources. Compare the inventory with recorded UIDs. Reconcile partial runs manually with the staging owner. UID reads cannot prevent a simultaneous replacement.

```powershell
Confirm-Ch082Lab
Invoke-Ch081Kube -n ch082 get 'deployments,pods,hpa,pdb'
```

After review remove the optional PDB and the Deployment. The authorization for this step covers only the lab objects.

```powershell
foreach ($obj in @('pdb/burst','deployment/burst')) {
    if (!$labIds.ContainsKey($obj)) { continue }
    Confirm-Ch082Lab
    $uid = Invoke-Ch081Kube -n ch082 get $obj -o 'jsonpath={.metadata.uid}'
    if (!$uid -or $uid -cne $labIds[$obj]) { throw 'Object changed' }
    Invoke-Ch081Kube -n ch082 delete $obj '--cascade=foreground' '--timeout=120s'
}
Invoke-Ch081Kube -n ch082 get 'deployments,pods,hpa,pdb'
Get-Ch082Pool | Select-Object -Property @('count','enableAutoScaling','minCount','maxCount')
```

Leave namespace retirement to its owner after a full inventory. Observe node count and scale-down blockers separately. Workload cleanup does not restore autoscaler settings.

### Restore the original scaling policy

If section 8 changed the pool, compare current settings with the recorded before and after states. Stop on drift. Under the approved restoration plan, recheck workload headroom and budgets, then use the appropriate AKS node pool update option.

| Recorded baseline | Restoration action |
|---|---|
| Autoscaling enabled | Use `--update-cluster-autoscaler` with the original minimum and maximum. Confirm the values and monitor actual capacity. |
| Manual sizing | Use `--disable-cluster-autoscaler` after capacity review. Disabling leaves the current count in place. If the original count differs, plan a separate safe AKS pool scale after checking placement, quorum and spare capacity. |

Record final settings, Ready nodes, application health and residual charges. Assign a deadline and owner to any deviation. Never delete shared pools or edit their backing scale sets.

## 19. Acceptance checklist

- [ ] Subscription, AKS cluster and kubeconfig context verified.
- [ ] System and user node pool inventory captured.
- [ ] Node capacity, requests and topology analyzed.
- [ ] VMSS ownership and AKS lifecycle boundaries understood.
- [ ] Cluster autoscaler settings and bounds reviewed.
- [ ] Autoscaler change executed under approval or marked Not run.
- [ ] Staging scheduling test executed or marked Not run.
- [ ] HPA and node autoscaling responsibilities differentiated.
- [ ] Spot interruption recovery designed.
- [ ] PDB and drain safety reviewed.
- [ ] Node image and Kubernetes upgrade plan documented.
- [ ] Autoscaler failure tabletop completed.
- [ ] Capacity and cost acceptance report completed.
- [ ] Lab objects removed, scaling policy reconciled and residual charges reviewed or marked Not run.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft — runtime validation and independent technical review pending.

## 20. References

- [AKS Node Pools](https://learn.microsoft.com/en-us/azure/aks/create-node-pools)
- [AKS Cluster Autoscaler](https://learn.microsoft.com/en-us/azure/aks/cluster-autoscaler)
- [AKS Spot Node Pools](https://learn.microsoft.com/en-us/azure/aks/spot-node-pool)
- [AKS Node Image Upgrades](https://learn.microsoft.com/en-us/azure/aks/upgrade-node-image)
- [AKS control-plane-only upgrade](https://learn.microsoft.com/en-us/azure/aks/upgrade-aks-control-plane)
- [AKS Networking Concepts](https://learn.microsoft.com/en-us/azure/aks/concepts-network)
- [Kubernetes Cluster Autoscaling](https://kubernetes.io/docs/concepts/cluster-administration/node-autoscaling/)
- [Kubernetes Horizontal Pod Autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [Kubernetes Pod Disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Azure CLI AKS Nodepool](https://learn.microsoft.com/en-us/cli/azure/aks/nodepool?view=azure-cli-latest)
- [System pool requirements](https://learn.microsoft.com/en-us/azure/aks/use-system-pools)
- [AKS autoscaler behavior and zones](https://learn.microsoft.com/en-us/azure/aks/cluster-autoscaler-overview)
- [AKS IP address planning](https://learn.microsoft.com/en-us/azure/aks/concepts-network-ip-address-planning)
- [AKS upgrade options](https://learn.microsoft.com/en-us/azure/aks/upgrade-options)
- [Kubernetes disruption budgets](https://kubernetes.io/docs/tasks/run-application/configure-pdb/)
- [Pod topology spread](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/)
- [AKS node labels](https://learn.microsoft.com/en-us/azure/aks/use-labels)

---

[← Previous · 081](081-azure-aks-architecture-and-provisioning.md) · [Chapter index](../README.md) · [Next · Chapter 083 — AKS Networking, Load Balancing and Storage →](083-aks-networking-load-balancing-and-storage.md)
