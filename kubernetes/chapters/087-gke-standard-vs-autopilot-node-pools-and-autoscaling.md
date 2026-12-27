# Chapter 087 — GKE Standard vs Autopilot, Node Pools and Autoscaling

**Track:** Kubernetes Administration · **Part 18 — Google Kubernetes Engine**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** SRE, DBRE, Kubernetes platform and Google Cloud FinOps engineers  
**Prerequisites:** Chapters 021–025 and 086; Windows PowerShell, Google Cloud CLI, gke-gcloud-auth-plugin, kubectl; approved staging project and GKE cluster

## 1. Production scenario

A GKE platform hosts stateless APIs, batch consumers and a stateful database. A traffic spike increases desired replicas, but Pods remain Pending despite apparent idle CPU. The Standard cluster autoscaler has reached its node pool maximum, one node pool has a restrictive taint, and a PodDisruptionBudget blocks an upgrade. Meanwhile, the team is considering Autopilot to reduce node-management overhead, without yet verifying privileged-agent and GPU requirements.

**Mission:** compare Standard and Autopilot operating models, inventory capacity, validate scheduling, understand workload and node autoscaling, and deliver safe upgrade, Spot and cost-management procedures.

**Safety:** node pool changes, workload stress, drains and upgrades may incur costs or disrupt services. Perform mutations only in approved staging clusters with a defined budget, quota and rollback procedure. Do not force-delete stateful Pods.

### Learning outcomes

1. Choose Standard or Autopilot based on operational requirements.
2. Inventory Standard node pools, machine types, zones and autoscaler bounds.
3. Understand Autopilot resource admission, workload constraints and provisioning.
4. Distinguish HPA, VPA and cluster autoscaler responsibilities.
5. Diagnose Pending Pods caused by requests, taints, topology, quota or IP exhaustion.
6. Plan Spot VM capacity and interruption-tolerant workloads.
7. Design safe PodDisruptionBudgets and maintenance procedures.
8. Review node auto-upgrades, release channels and surge capacity.
9. Forecast compute cost and capacity growth.
10. Produce operational acceptance evidence.

## 2. Architecture and scaling layers

| Decision | Input | What to inspect |
|---|---|---|
| HPA changes replica count | Measured workload demand and target | Current and desired replicas, metrics and conditions |
| VPA recommends resource changes | Historical CPU and memory use | Recommendation, update mode and admitted requests |
| Scheduler selects a node | Requests, available slots and placement constraints | PodScheduled condition and events |
| GKE provisions capacity | Unschedulable demand that a candidate node can satisfy | Pool limits, autoscaler decisions, cloud errors and node readiness |
| GKE removes capacity | Unneeded nodes and ability to relocate workloads | Requests, minimum capacity, disruption budgets and placement |

The HPA can increase demand without triggering a node addition if there is already room. A larger CPU request can have two effects at once. It reduces the number of replicas that fit on a node and lowers reported utilization for the same CPU usage.

On Standard, the cluster autoscaler can also remove unneeded workers when workloads can move safely. On Autopilot, GKE manages node infrastructure. Application owners still choose requests, availability targets and placement rules.

## 3. Lab 1 — Verify project, cluster and operating mode

Use an existing regional cluster with the internal IP endpoint from [Chapter 086](086-google-gke-architecture-control-plane-and-cluster-provisioning.md). Complete sections 3, 4, 8 and 12 there in a fresh PowerShell session. Keep the same project, region, verified cluster ID, direct user, isolated kubeconfig and helpers. Skip provisioning. Stop on a mismatch or failed prerequisite. Keep evidence private.

```powershell
Confirm-Ch086Operator
$location = $region
$gke = Get-Ch086Cluster
$auto = $gke.autopilot.enabled -eq $true
$gke | Select-Object -Property @('id','name','location','autopilot','currentMasterVersion','releaseChannel','ipAllocationPolicy')
Invoke-Ch086Cloud container clusters describe $cluster --location $location '--format=yaml(autoscaling,maintenancePolicy)'
$apis = Invoke-Ch086Kube api-resources -o name
Invoke-Ch086Kube get nodes -o wide
```

Record the mode, release channel and location. Standard pool administration in sections 5 and 7 is unsuitable for Autopilot clusters. On Standard, also check whether a workload requests an Autopilot ComputeClass. Use a conventional, dedicated Standard pool for the pool-specific exercise. All changes are optional. Set a spend ceiling and cleanup deadline before creating workloads.

## 4. Lab 2 — Compare Standard and Autopilot

| Dimension | Standard | Autopilot |
|---|---|---|
| Node pool configuration | Customer-managed pools | Platform-managed node infrastructure |
| VM family control | Broad supported machine-type choices | Workload and compute-class driven |
| Autoscaling | Configurable cluster autoscaler | Managed provisioning behavior |
| Pod resource requests | Customer-defined | Admission/defaulting/minimums may apply |
| Privileged/host access | Possible with security review | More restrictive |
| Spot | Supported node pool options | Supported eligible Spot workload patterns |
| Upgrade responsibility | Control-plane and node pool planning | More node lifecycle automation |
| Billing | Nodes and cluster-related resources | Autopilot-specific workload/cluster pricing |

For a general-purpose Autopilot Pod, inspect the admitted CPU, memory and ephemeral storage requests. GKE can supply defaults or raise requests to meet compute class minimums and CPU-to-memory ratios. Workloads selecting specific hardware can use node-based billing. Record the actual billing model before comparing costs.

**Decision example.** A stateless API without host access is a candidate for an Autopilot admission and latency test. A required host-level agent with unsupported privileges can justify a Standard pool. Confirm whether a supported partner integration can meet the same observability requirement. Validate the current support matrix for GPU, privileged DaemonSets, host networking, local SSD, CSI and specialized workloads.

### Decision worksheet

```text
Application type:
Privileged/host access:
Node-local observability agent:
GPU / custom machine family:
Spot tolerance:
Stateful volume topology:
Autoscaling requirements:
SLO and failure-domain design:
Cost model and budget:
Chosen mode and justification:
```

## 5. Lab 3 — Inventory Standard node pools and machine capacity

**Standard clusters only:**

```powershell
if (!$auto) {
    Invoke-Ch086Cloud container node-pools list --cluster $cluster --location $location
    $pool = Read-Host 'Approved existing Standard node pool name'
    if (!$pool) { throw 'Missing pool name' }
    function Get-Ch087Pool {
        Confirm-Ch086Operator
        $item = Invoke-Ch086Cloud container node-pools describe $pool --cluster $cluster --location $location '--format=json(name,status,locations,autoscaling,initialNodeCount,config.machineType,config.spot,config.preemptible,config.taints,config.labels,management,maxPodsConstraint,upgradeSettings)' | ConvertFrom-Json
        if ($item.name -cne $pool -or $item.status -ne 'RUNNING') { throw 'Check pool state' }
        return $item
    }
    $before = Get-Ch087Pool
    $before | Select-Object -Property @('name','locations','autoscaling','management','maxPodsConstraint','upgradeSettings')
    $before.config | Select-Object -Property @('machineType','spot','preemptible','taints','labels')
    Invoke-Ch086Kube get nodes -l "cloud.google.com/gke-nodepool=$pool" -L 'topology.kubernetes.io/zone' -o wide
}
```

Save original settings and actual node counts by zone in the restricted change record. The initialNodeCount field reflects initial configuration. Count current registered nodes separately and compare with provisioning operations. On Autopilot inspect workload requests, scheduling events and supported node observations instead.

### Capacity evidence

- Machine type and allocatable CPU/memory.
- DaemonSet overhead and reserved resources.
- Pod requests versus actual utilization.
- Nodes per zone and failure-domain distribution.
- Max Pods and VPC secondary range capacity.
- Node pool min/max and location policy.
- VM quota and regional capacity.

## 6. Lab 4 — Identify scheduler constraints

```powershell
Invoke-Ch086Kube get pods -A '--field-selector=status.phase=Pending'
Invoke-Ch086Kube get events -A '--sort-by=.metadata.creationTimestamp'
Invoke-Ch086Kube get nodes -L 'topology.kubernetes.io/zone,cloud.google.com/gke-nodepool'
Invoke-Ch086Kube describe nodes
Invoke-Ch086Kube get pdb -A
Invoke-Ch086Kube get resourcequotas -A
Invoke-Ch086Kube get limitranges -A
if ($apis -contains 'nodes.metrics.k8s.io') { Invoke-Ch086Kube top nodes }
```

The resource metrics API shows usage. Events here sort by creation time, which can differ from the latest occurrence.

| Observation | Next investigation |
|---|---|
| Desired replicas exceed created Pods | Check ReplicaSet FailedCreate, admission, quota and LimitRange before troubleshooting the scheduler |
| No node assigned and FailedScheduling | Compare admitted requests with spare allocatable capacity per eligible node, including Pod slots, affinity, taints and PV topology |
| No candidate template can fit the Pod | Correct the request or choose compatible capacity. More identical nodes cannot help. |
| Eligible pool at maximum | Review bounds, regional quota, VM availability and Pod IP headroom before changing capacity |
| Node assigned but Pod Pending | Inspect image pulls, sandbox creation, volume attach and mount events |

**Worked example.** Two nodes each have 400m CPU free after scheduled requests. An incoming Pod requests 500m. It cannot combine the 800m across nodes even if actual usage is low. Check DaemonSet overhead once and avoid subtracting reservations already excluded from allocatable.

## 7. Lab 5 — Design bounded Standard cluster autoscaling

**Standard only.** A regional pool in three zones with `--min-nodes 1 --max-nodes 3` permits one to three nodes **per zone**, or three to nine across those locations. The example below instead uses three to six **total**. A total minimum does not guarantee one worker in every zone. Choose one pair of flags and document the availability tradeoff.

### Review the proposed change

```powershell
if (!$auto) {
    $baseline = Get-Ch087Pool
    $baseline.locations
    $baseline.autoscaling
    $changeArgs = @(
        'container','node-pools','update',$pool,'--cluster',$cluster,'--location',$location
        '--enable-autoscaling','--total-min-nodes','3','--total-max-nodes','6'
    )
    $changeArgs
}
```

Only proceed for an exclusive, approved, conventional Standard pool without concurrent editors. Check actual node counts and existing commitments. Skip the change if the current count is outside three to six, if the pool cannot safely shrink to three, or if another controller manages these settings. Review quota, zone capacity, budget and Pod CIDR at maximum plus surge. Do not enable Compute Engine autoscaling on the backing managed instance groups. Prepare restoration per section 18.

### Optional billable change

```powershell
if ($auto -or !$baseline -or !$changeArgs) { throw 'Standard review required' }
$approvedArgs = @('container','node-pools','update',$pool,'--cluster',$cluster,'--location',$location,
    '--enable-autoscaling','--total-min-nodes','3','--total-max-nodes','6')
if ((ConvertTo-Json -InputObject $changeArgs -Compress) -cne (ConvertTo-Json -InputObject $approvedArgs -Compress)) { throw 'Change target drifted' }
$current = Get-Ch087Pool
if ($current.name -cne $baseline.name -or $current.config.spot -or $current.config.preemptible -or $current.autoscaling.autoprovisioned) { throw 'Review intended regular pool' }
if (($current.autoscaling | ConvertTo-Json -Compress) -cne ($baseline.autoscaling | ConvertTo-Json -Compress)) { throw 'Scaling policy changed' }
$nodes = Invoke-Ch086Kube get nodes -l "cloud.google.com/gke-nodepool=$pool" -o json | ConvertFrom-Json
if ($nodes.items.Count -lt 3 -or $nodes.items.Count -gt 6) { throw 'Review live count' }
$target = "$project/$location/$cluster/$pool"
if ((Read-Host 'Enter the approved project/location/cluster/pool for total bounds 3 to 6') -cne $target) { throw 'Cancelled' }
Confirm-Ch086Operator
$fresh = Get-Ch087Pool
if (($fresh | ConvertTo-Json -Depth 10 -Compress) -cne ($current | ConvertTo-Json -Depth 10 -Compress)) { throw 'Pool changed during approval' }
Invoke-Ch086Cloud @approvedArgs
$after = Get-Ch087Pool
if (!$after.autoscaling.enabled -or $after.autoscaling.totalMinNodeCount -ne 3 -or $after.autoscaling.totalMaxNodeCount -ne 6) { throw 'Verify resulting policy' }
```

If a change times out, inspect GKE operations and current state before retrying. A healthy pool can stay at its current count until demand changes. Scale-down requires removable nodes and feasible rescheduling.

### Scaling acceptance

- Autoscaler enabled for the intended Standard pool.
- Min/max match budget and SLO.
- Quota and secondary CIDR support growth.
- New nodes can join and reach Ready.
- System Pods retain stable capacity.
- Scale-down respects disruption and utilization constraints.

## 8. Lab 6 — Isolated workload scheduling test

Use a new exclusive namespace. Verify that three replicas and the optional HPA maximum of six fit the budget. Use an approved immutable BusyBox digest with httpd support. Save `ch087-burst.yaml`. For the Standard pool test, add `cloud.google.com/gke-nodepool: YOUR_POOL_NAME` under nodeSelector with the exact section 5 pool name. On Autopilot leave that key absent. The preflight checks this choice before deployment.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: burst
  namespace: ch087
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
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        seccompProfile: {type: RuntimeDefault}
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
          command: ["sh", "-ec", "mkdir -p /tmp/site && echo ch087-ok > /tmp/site/index.html && exec httpd -f -p 8080 -h /tmp/site"]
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

ScheduleAnyway favors a smaller zone skew but can still place all replicas in one zone. The server is intentionally idle. The initial manifest requests 750m CPU and 768 MiB before admission changes.

The placement check needs read access to the Deployment, its ReplicaSets, Pods and assigned Nodes. It follows controller UIDs so another workload with the same label cannot satisfy the check. If any read is denied, record placement as unverified.

```powershell
Confirm-Ch086Operator
$labUid = Invoke-Ch086Kube create namespace ch087 -o 'jsonpath={.metadata.uid}'
$labIds = @{}
function Confirm-Ch087Lab {
    Confirm-Ch086Operator
    $uid = Invoke-Ch086Kube get namespace ch087 -o 'jsonpath={.metadata.uid}'
    if (!$labUid -or $uid -cne $labUid) { throw 'Namespace changed' }
}
function New-Ch087Object($file, $name) {
    Confirm-Ch087Lab
    $preview = Invoke-Ch086Kube -n ch087 create '--dry-run=server' -f $file -o json | ConvertFrom-Json
    if ("$($preview.kind)/$($preview.metadata.name)" -ine $name -or $preview.metadata.namespace -cne 'ch087') { throw 'Unexpected object' }
    if ($preview.kind -eq 'Deployment') {
        if ($preview.spec.replicas -ne 3) { throw 'Review replica count' }
        $selector = $preview.spec.template.spec.nodeSelector.'cloud.google.com/gke-nodepool'
        if (($auto -and $selector) -or (!$auto -and (!$pool -or $selector -cne $pool))) { throw 'Check node selector' }
    }
    $labIds[$name] = Invoke-Ch086Kube -n ch087 create -f $file -o 'jsonpath={.metadata.uid}'
    if (!$labIds[$name]) { throw 'Missing UID' }
}
Invoke-Ch086Kube get nodes -o wide
$start = [DateTime]::UtcNow
New-Ch087Object '.\ch087-burst.yaml' 'deployment/burst'
try {
    Invoke-Ch086Kube -n ch087 rollout status deployment/burst '--timeout=300s'
} finally {
    Invoke-Ch086Kube -n ch087 get pods -o wide
    Invoke-Ch086Kube -n ch087 get events '--sort-by=.metadata.creationTimestamp'
    Invoke-Ch086Kube get nodes -L 'cloud.google.com/gke-nodepool,topology.kubernetes.io/zone'
}
([DateTime]::UtcNow - $start).TotalSeconds
Confirm-Ch087Lab
$live = Invoke-Ch086Kube -n ch087 get deployment/burst -o json | ConvertFrom-Json -ErrorAction Stop
if ($live.metadata.uid -cne $labIds['deployment/burst'] -or $live.metadata.deletionTimestamp -or
    !$live.metadata.generation -or $live.status.observedGeneration -ne $live.metadata.generation -or
    $live.spec.replicas -ne 3 -or $live.status.replicas -ne 3 -or $live.status.updatedReplicas -ne 3 -or
    $live.status.availableReplicas -ne 3 -or $live.status.readyReplicas -ne 3) { throw 'Check current rollout' }
$pods = Invoke-Ch086Kube -n ch087 get pods -l 'app=burst' -o json | ConvertFrom-Json -ErrorAction Stop
if ($pods.items.Count -ne 3) { throw 'Check replica count' }
foreach ($pod in $pods.items) {
    $ready = @($pod.status.conditions | Where-Object type -eq Ready)
    $owner = @($pod.metadata.ownerReferences | Where-Object controller -eq $true)
    if ($pod.metadata.deletionTimestamp -or !$pod.spec.nodeName -or $ready.Count -ne 1 -or
        $ready[0].status -ne 'True' -or $owner.Count -ne 1 -or $owner[0].kind -ne 'ReplicaSet') {
        throw 'Expected a Ready replica'
    }
    $rsName = $owner[0].name
    $rs = Invoke-Ch086Kube -n ch087 get replicaset $rsName -o json | ConvertFrom-Json -ErrorAction Stop
    $parent = @($rs.metadata.ownerReferences | Where-Object controller -eq $true)
    if (!$owner[0].uid -or $rs.metadata.uid -cne $owner[0].uid -or $rs.metadata.deletionTimestamp -or
        $parent.Count -ne 1 -or $parent[0].kind -ne 'Deployment' -or
        $parent[0].uid -cne $live.metadata.uid) { throw 'Unexpected workload owner' }
    $node = Invoke-Ch086Kube get node $pod.spec.nodeName -o json | ConvertFrom-Json -ErrorAction Stop
    $nodeReady = @($node.status.conditions | Where-Object type -eq Ready)
    if ($node.metadata.deletionTimestamp -or $nodeReady.Count -ne 1 -or $nodeReady[0].status -ne 'True' -or
        (!$auto -and $node.metadata.labels.'cloud.google.com/gke-nodepool' -cne $pool)) { throw 'Check placement and node health' }
    $pod.spec.containers | Select-Object -Property @('name','resources')
}
```

Record the actual admitted requests and zone distribution. Elapsed time includes the observation commands. To claim scale-up, correlate the unschedulable Pod, GKE scaling decision, new Ready node and resulting placement. If everything fits, report placement verified and scale-up Not run. Do not increase demand just to obtain a scaling event. A timed-out rollout keeps running. Preserve evidence and follow section 18 on failure.

## 9. Lab 7 — Horizontal Pod Autoscaler

Optional after section 8. Save `ch087-hpa.yaml`. Coordinate replica ownership with GitOps. Do not reapply a fixed replica count while the HPA owns it.

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: burst
  namespace: ch087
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

```powershell
Confirm-Ch087Lab
if ($apis -notcontains 'pods.metrics.k8s.io') { throw 'Skip HPA until metrics are available' }
Invoke-Ch086Kube -n ch087 top pods
New-Ch087Object '.\ch087-hpa.yaml' 'horizontalpodautoscaler/burst'
Invoke-Ch086Kube -n ch087 get hpa
Invoke-Ch086Kube -n ch087 describe hpa burst
```

Wait for valid samples and inspect AbleToScale, ScalingActive, ScalingLimited and events. Unknown metrics do not count as a successful test. Inspect requests on every relevant container, including injected sidecars.

**Calculation.** With three Ready replicas, complete metrics and equal 250m CPU requests, 200m average usage is 80%. The simplified desired count is ceil(3 × 80 / 60) = 4. If admission raises each request to 500m, the same usage becomes 40% and the raw result is two, bounded to three by minReplicas. The actual controller also accounts for tolerance, missing metrics, readiness and stabilization. Low traffic can leave the HPA at its minimum.

## 10. Lab 8 — VPA and resource request governance

```powershell
if ($apis -contains 'verticalpodautoscalers.autoscaling.k8s.io') {
    Invoke-Ch086Kube get verticalpodautoscalers.autoscaling.k8s.io -A
}
Invoke-Ch086Kube get limitranges -A
Invoke-Ch086Kube get resourcequotas -A
```

If no VPA API is served, record that observation. If present, verify controller health and recommendation history. Start with recommendation-only Off mode. Automatic CPU request changes can alter the denominator used by the CPU HPA in section 9. Avoid independent controllers changing the same CPU signal. Consider a tested external demand metric such as queue depth for HPA. Review restart, eviction and in-place resize behavior for the actual VPA mode before enabling changes.

### Request sizing principles

- CPU requests affect scheduling and autoscaler calculations.
- Memory requests must cover normal working set with headroom.
- Memory limits can cause OOMKilled during spikes.
- Over-requesting drives excess node capacity and cost.
- Under-requesting increases contention and latency.
- Autopilot has mode-specific request rules and billing implications.

**Expected:** resource request and limit policy linked to SLO and cost evidence.

## 11. Lab 9 — Spot VM and interruption-tolerant capacity

```powershell
if (!$auto) { Invoke-Ch086Cloud container node-pools list --cluster $cluster --location $location }
Invoke-Ch086Kube get nodes -L 'cloud.google.com/gke-spot,cloud.google.com/gke-nodepool'
Invoke-Ch086Kube get pods -A -o wide
```

On Standard, inspect pool labels and actual taints. A toleration permits placement but does not require it. A hard `cloud.google.com/gke-spot: "true"` selector requests Spot placement and excludes regular nodes. Autopilot can also provision eligible Spot Pods using this selector. A fallback requires an explicit alternative scheduling or queue strategy. Test a duplicate delivery after a worker commits output but loses its node before acknowledgement. Require one durable result even if the shutdown hook never runs.

### Spot workload acceptance

1. Job is retryable and idempotent.
2. Checkpoints or durable queue protect progress.
3. No database primary depends solely on Spot capacity.
4. Node selectors/tolerations match actual Spot pool policy.
5. Graceful termination and eviction handling are tested.
6. On-demand fallback and capacity quotas are planned.
7. SLO and cost tradeoff documented.

Spot availability is not guaranteed. Do not use intentional production eviction as a tutorial exercise.

## 12. Lab 10 — PodDisruptionBudgets and maintenance safety

After a successful section 8 run, check for overlapping budgets and confirm at least three Ready replicas. Save `ch087-pdb.yaml`.

```yaml
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: burst
  namespace: ch087
spec:
  minAvailable: 2
  selector:
    matchLabels:
      app: burst
```

```powershell
Confirm-Ch087Lab
Invoke-Ch086Kube -n ch087 get pdb
Invoke-Ch086Kube -n ch087 get deployment burst
```

Proceed only after reviewing the existing selectors and current health.

```powershell
New-Ch087Object '.\ch087-pdb.yaml' 'poddisruptionbudget/burst'
Invoke-Ch086Kube -n ch087 get pdb burst -o yaml
Invoke-Ch086Kube -n ch087 describe pdb burst
```

Wait for observedGeneration to match metadata.generation. With three healthy replicas, no evictions in progress and minAvailable 2, expect one allowed voluntary eviction. With two healthy replicas expect zero. This is why the HPA floor is three. PDBs do not block replica reductions, direct deletions or loss of a Spot VM.

### Drain safety

- Check Ready replicas and `disruptionsAllowed`.
- Ensure replacement capacity and correct zone placement.
- Protect stateful volume ownership and quorum.
- Respect graceful termination.
- Check autoscaler and upgrade maintenance policies.
- The drain force flag addresses unmanaged Pods. It does not override a PDB. Avoid bypassing eviction safeguards. GKE surge upgrades can forcibly evict remaining Pods after the documented one-hour drain window. Resolve blockers before maintenance.

**Expected:** maintenance plan and PDB evidence. No node drain is executed.

## 13. Lab 11 — Node upgrades and release channel readiness

```powershell
Invoke-Ch086Cloud container clusters describe $cluster --location $location '--format=yaml(currentMasterVersion,releaseChannel,maintenancePolicy)'
if (!$auto) {
    Get-Ch087Pool | Select-Object -Property @('locations','management','upgradeSettings')
}
Invoke-Ch086Kube get pdb -A
Invoke-Ch086Kube get apiservices
Invoke-Ch086Kube get crds
```

### Upgrade gates

1. Review supported Kubernetes target and release channel.
2. Audit deprecated APIs, admission webhooks and CRDs.
3. Validate CSI, CNI, ingress and metrics compatibility.
4. Ensure surge/blue-green capacity where applicable.
5. Review PDBs, quotas, IP ranges and node image policy.
6. Test staging application and database recovery.
7. Monitor during rollout and document rollback constraints.

Autopilot manages the node lifecycle. Application owners still validate availability and compatibility. Check recent API usage and rendered manifests in addition to CRD lists. Rehearse recovery before rolling forward.

For Standard, distinguish an interrupted node pool upgrade from a completed upgrade. Check supported rollback or downgrade targets and version skew separately. A control-plane patch downgrade requires an available earlier patch in the same minor. A minor rollback requires an eligible two-step upgrade after the binary step and before the emulated version advances. Once that step completes, plan a forward fix or tested replacement environment. No upgrade or rollback is performed here.

## 14. Lab 12 — Autoscaling failure tabletop

**Scenario:** API replicas double, but Pods remain Pending. A Standard pool is at maximum size, a zonal VM SKU is temporarily unavailable, and a database Pod is pinned to a zonal disk.

### Investigation

1. Identify Pending Pods and scheduler reasons.
2. Compare HPA desired/current replicas.
3. Inspect node pool autoscaling limits.
4. Check VM quotas, regional capacity and selected zones.
5. Review taints, affinity and topology spread.
6. Check VPC Pod secondary range capacity.
7. Inspect PVC topology and storage constraints.
8. Evaluate approved alternate pool/SKU and placement.
9. Record recovery time, cost and application SLIs.
10. Document preventive monitoring and forecast.

**Decision example.** A pool at its total maximum of six cannot grow. A prior stockout in one zone is a separate risk. Pause new batch work and evaluate whether an approved regular pool can accept the API replicas. An alternate pool in another zone cannot satisfy a zonal disk’s attachment requirement. Restore eligible capacity in the disk zone or use a rehearsed database recovery procedure with writer fencing. Confirm queue progress, application latency and data integrity before declaring recovery.

## 15. Lab 13 — Capacity and FinOps acceptance

### Forecast worksheet

```text
Cluster mode:
Region/zones:
Peak concurrent Pods:
CPU/memory requests:
Standard node pool min/max:
Autopilot resource classes:
VM quota and IP headroom:
Spot percentage and fallback:
Upgrade surge allowance:
Persistent storage:
Logging/monitoring:
Expected monthly spend:
Budget owner and alert:
```

**Worked forecast.** Three zones with a per-zone maximum of three permit nine workers. The six-worker total cap permits three fewer. At those ceilings for four hours the difference is 12 VM-hours, assuming identical machines and no surge. These are ceilings, not a savings forecast. Include maintenance surge, disks and egress separately.

For Pod-based billing, six replicas at the unmodified section 8 requests total 1.5 vCPU and 1.5 GiB. Four hours at that size give 6 vCPU-hours and 6 GiB-hours of requested memory. Include ephemeral storage, any injected containers and admission changes. Use node prices and applicable premiums for node-based workloads. Compare both designs against the same workload trace and failure-domain target.

### Operational signals

| Domain | Signal | Response |
|---|---|---|
| Scheduling | Pending Pods and FailedScheduling | Check requests, constraints, quota |
| Autoscaling | Desired versus actual nodes | Check pool bounds and cloud capacity |
| Nodes | Ready, pressure and eviction | Review node health |
| Workloads | HPA desired/current replicas | Check metrics and load |
| Storage | PVC Pending and disk topology | Check CSI and zones |
| Cost | Node-hours or Autopilot usage | Rightsize and forecast |
| Maintenance | PDB and upgrade blockers | Plan safe replacement capacity |

**Expected:** documented scaling limits, alert thresholds, ownership and cost budget.

## 16. Production operations runbook

### Detect

1. Identify customer symptoms and SLO impact.
2. Capture Pod, node and HPA state.
3. Inspect scheduling Events and cloud node provisioning.
4. Review quota, Pod IPs, node capacity and topology.
5. Distinguish application load from infrastructure failure.

### Remediate

1. Correct invalid requests or placement policies.
2. Adjust approved Standard node pool bounds only if required.
3. Avoid breaking PDBs or stateful quorum.
4. Prefer reversible changes and monitor node readiness.
5. Confirm application recovery and cost impact.

### Prevent

1. Alert the platform owner on sustained unschedulable demand at the pool limit. For example, investigate after five minutes and escalate sooner if the application SLO is burning rapidly.
2. Test Spot interruption and retry behavior.
3. Review VPA/HPA request governance.
4. Validate upgrade and node lifecycle plans.
5. Review Standard versus Autopilot economics periodically.

## 17. Troubleshooting matrix

| Symptom | Likely cause | Investigation |
|---|---|---|
| Pods Pending | Scheduling or startup | Check node assignment and events |
| No new Pods created | Admission or quota rejection | ReplicaSet FailedCreate |
| Autoscaler at max | Pool bounds | Node pool configuration |
| Nodes not provisioned | Quota/SKU capacity | GKE operations, quotas |
| New nodes NotReady | Network/bootstrap | Node conditions |
| Pod IP exhaustion | Secondary range capacity | VPC-native network plan |
| HPA metrics unknown | Metrics pipeline | HPA describe, monitoring |
| Upgrade stalled | PDB, compatibility, quota | Upgrade state, Events |
| Spot job interrupted | Capacity reclaim | Retry/checkpoint logs |
| Unexpected spend | Oversizing or scaling | Billing and requests |
| Disk Pod Pending | Zonal PV topology | PV/node labels |

## 18. Cleanup

For the same exclusive run, inspect the inventory and save the evidence. Stop if names or UIDs changed, concurrent editors are present or a partially created object lacks a recorded UID. Reconcile exceptions with the owner. UID reads cannot prevent a simultaneous replacement.

```powershell
Confirm-Ch087Lab
Invoke-Ch086Kube -n ch087 get 'deployments,pods,hpa,pdb'
```

After confirming ownership, remove the optional autoscaler and budget before the Deployment. Skip objects that were never created.

```powershell
foreach ($obj in @('horizontalpodautoscaler/burst','poddisruptionbudget/burst','deployment/burst')) {
    if (!$labIds.ContainsKey($obj)) { continue }
    Confirm-Ch087Lab
    $uid = Invoke-Ch086Kube -n ch087 get $obj -o 'jsonpath={.metadata.uid}'
    if (!$uid -or $uid -cne $labIds[$obj]) { throw 'Object changed' }
    Invoke-Ch086Kube -n ch087 delete $obj '--cascade=foreground' '--timeout=120s'
}
Invoke-Ch086Kube -n ch087 get 'deployments,pods,hpa,pdb'
```

Leave namespace retirement to its owner after full inventory. Even when the workload was skipped, reconcile any section 7 change separately. Under the approved restoration plan compare the live pool to the change record and stop on drift. Restore the original per-zone or total bounds and location policy if previously enabled. If originally manual, review `--no-enable-autoscaling` for the selected pool and verify the intended size before any separate resize. Confirm node counts, application health and remaining charges. Do not delete shared pools or edit underlying instance groups.

## 19. Acceptance checklist

- [ ] Project, cluster and context verified.
- [ ] Standard versus Autopilot decision documented.
- [ ] Standard node pool inventory captured or marked Not applicable.
- [ ] Requests, allocatable resources and topology analyzed.
- [ ] Autoscaler bounds and quota/IP capacity reviewed.
- [ ] Scaling change approved and executed or marked Not run.
- [ ] Staging workload scheduling validated or marked Not run.
- [ ] HPA and VPA responsibilities understood.
- [ ] Spot recovery and fallback strategy documented.
- [ ] PDB and safe maintenance plan reviewed.
- [ ] Upgrade and release channel readiness documented.
- [ ] Autoscaling failure tabletop completed.
- [ ] Cost/capacity forecast and owners recorded.
- [ ] Lab objects, original scaling policy and remaining costs reconciled or marked Not run.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft — runtime validation and independent technical review pending.

## 20. References

- [Choose a GKE Cluster Mode](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/choose-cluster-mode)
- [GKE Standard Node Pools](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/node-pools)
- [GKE Cluster Autoscaler](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/cluster-autoscaler)
- [GKE Autopilot Overview](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/autopilot-overview)
- [GKE Spot VMs](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/spot-vms)
- [GKE Release Channels](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/release-channels)
- [GKE Node Auto-upgrades](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/node-auto-upgrades)
- [Kubernetes HPA](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [Kubernetes Pod Disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [gcloud container node-pools](https://docs.cloud.google.com/sdk/gcloud/reference/container/node-pools)
- [Node pool update CLI](https://docs.cloud.google.com/sdk/gcloud/reference/container/node-pools/update)
- [Autopilot resource admission](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/autopilot-resource-requests)
- [Vertical Pod autoscaling](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/verticalpodautoscaler)
- [Autopilot Spot Pods](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/autopilot-spot-pods)
- [Node upgrade strategies](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/node-pool-upgrade-strategies)
- [Per-zone and total scaling limits](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/cluster-autoscaler)
- [GKE upgrade and recovery options](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/upgrading-a-cluster)
- [GKE billing models](https://cloud.google.com/kubernetes-engine/pricing)
- [Disruption budget examples](https://kubernetes.io/docs/tasks/run-application/configure-pdb/)

---

[← Previous · 086](086-google-gke-architecture-control-plane-and-cluster-provisioning.md) · [Chapter index](../README.md) · [Next · Chapter 088 — GKE Networking, VPC-Native Clusters, Load Balancing and Storage →](088-gke-networking-vpc-native-clusters-load-balancing-and-storage.md)
