# Chapter 072 — AKS Node Pools, Autoscaling, Scheduling and Production Capacity Management

**Curriculum:** Enterprise GitLab CI/CD, Helm, GitOps and Argo CD  
**Part 15:** Azure Kubernetes Service (AKS)  
**Chapter:** 072 / 100  
**Audience:** Platform Engineers, SREs, Cloud Engineers, Kubernetes Administrators and FinOps

> **Lab safety:** All changes and disruption tests are for a dedicated staging AKS cluster with synthetic workloads. Node pool deletion, eviction, Spot interruption and autoscaler misconfiguration can cause outages. Never scale system capacity to zero or force-drain critical production workloads. Confirm Azure subscription and Kubernetes context before each write.

## 1. Learning objectives

After this chapter you will:

1. Design dedicated AKS system and user node pools.
2. Compare manual scaling, Cluster Autoscaler, Horizontal Pod Autoscaler and node auto-provisioning.
3. Configure autoscaling safely using Terraform and Azure CLI.
4. Control placement with selectors, affinity, taints, tolerations and topology spread.
5. Use Azure Spot node pools for interruption-tolerant workloads.
6. Diagnose Pending Pods, insufficient VM capacity, subnet limits and node readiness failures.
7. Apply PodDisruptionBudgets, graceful termination and safe upgrade policies.
8. Design capacity headroom, quotas, budgets and operational dashboards.
9. Validate failure recovery, GitOps ownership and FinOps acceptance.

## 2. Architecture

| Trigger | Decision | Evidence |
| --- | --- | --- |
| Protected infrastructure change | Terraform sets pool configuration and approved bounds | Plan, pool identity and min/max |
| Application change | Argo CD reconciles workload templates, HPA and disruption policy | Reviewed Git revision and live spec |
| CPU demand | HPA requests a new replica count through the scale subresource | Current and desired replicas, metric samples |
| Pod creation | Scheduler tries eligible nodes against requests and constraints | Binding or FailedScheduling event |
| Unschedulable demand | Cluster Autoscaler evaluates existing pool templates and limits | Autoscaler logs, Azure operations and new Ready nodes |
| Falling demand | HPA may reduce replicas and the autoscaler may later remove eligible nodes | Replica history, drain events and service health |

**Control loops:** HPA changes workload replica counts based on metrics. Cluster Autoscaler changes node pool size based on schedulability and utilization constraints. AKS node auto-provisioning, where supported, can provision node configurations dynamically; it is not identical to Cluster Autoscaler and must not be assumed to coexist with every AKS configuration.

## 3. Capacity control comparison

| Control | Primary function | Common owner |
| --- | --- | --- |
| Manual node count | Fixed VM count | Terraform/AKS operator |
| Cluster Autoscaler | Scale existing eligible node pools | AKS managed autoscaler |
| Horizontal Pod Autoscaler | Scale Pod replicas | Kubernetes application |
| Vertical Pod Autoscaler | Recommend/adjust Pod requests | Platform/application team |
| AKS node auto-provisioning | Dynamically provision node capacity | AKS NAP controller |
| Scheduled scaling | Planned capacity changes | Approved automation |

**Important:** use the official AKS compatibility documentation before enabling node auto-provisioning. It has requirements and feature limitations, and its provisioning model must not conflict with Cluster Autoscaler ownership.

## 4. System versus user node pools

A system pool should provide stable capacity for critical Kubernetes components and approved platform controllers. User pools should host application workloads and may have different VM sizes, OS images, capacity types and scaling limits.

Recommended principles:

- Maintain sufficient system nodes for multi-AZ resilience and rolling upgrades.
- Use On-Demand for critical system workloads.
- Keep a minimum reliable application capacity for important services.
- Use taints and tolerations deliberately; do not strand essential add-ons.
- Avoid mixing privileged system workloads with untrusted application workloads.
- Plan resource reservations and DaemonSet overhead.
- Maintain separate ownership for infrastructure and Kubernetes workload placement.

## 5. Preflight and inventory

Use the private staging cluster from [Chapter 071](071-azure-aks-gitops-architecture-cluster-provisioning-platform-foundations.md). Repeat the operator setup in sections 5 and 17 in a fresh Bash session. Keep the temporary kubeconfig, account71, private71 and k71 helpers in scope. The examples use the same subscription, tenant, region and private host. Stop if a check fails. Keep tracing off and redact inventory before archiving.

~~~bash
set -eu -o pipefail
target72() {
  local host
  host=$(private71) || return 1
  [[ -n "$host" && "$host" == "$host71" ]] || return 1
  k71 get nodes -L agentpool,kubernetes.azure.com/mode,topology.kubernetes.io/zone
}
target72 || exit 1
az aks nodepool list --subscription "$sub" -g "$rg" --cluster-name "$cluster" \
  --query '[].{pool:name,mode:mode,sku:vmSize,count:count,min:minCount,max:maxCount,autoscale:enableAutoScaling,zones:availabilityZones}' -o json
k71 get pods -A -o wide
k71 get pdb -A
~~~

Verify that resource groups, cluster names, Azure region and subscription match the approved staging environment.

## 6. Terraform system pool

Retain this block inside the existing azurerm_kubernetes_cluster.aks resource from [Chapter 071](071-azure-aks-gitops-architecture-cluster-provisioning-platform-foundations.md). Do not declare the cluster a second time.

~~~hcl
  default_node_pool {
    name                         = "system"
    vm_size                      = "Standard_D4s_v5"
    node_count                   = 3
    vnet_subnet_id               = azurerm_subnet.nodes.id
    zones                        = ["1", "2", "3"]
    only_critical_addons_enabled = true
  }
~~~

With AzureRM 4.40.0 this setting applies CriticalAddonsOnly=true:NoSchedule. Check tolerations and actual placement of every required component, including bootstrap Jobs. Three nodes across three configured zones do not guarantee one Ready node in each. Availability zones and VM SKUs vary by region. The system pool must have adequate headroom for CoreDNS, monitoring, Argo CD, admission webhooks and maintenance.

## 7. Terraform user pool with Cluster Autoscaler

Update the existing apps resource in place in source control. This exercise increases the [Chapter 071](071-azure-aks-gitops-architecture-cluster-provisioning-platform-foundations.md) ceiling from six to eight nodes. Review the plan for replacements and approve the additional quota and cost before applying.

~~~hcl
resource "azurerm_kubernetes_cluster_node_pool" "apps" {
  name                  = "apps"
  kubernetes_cluster_id = azurerm_kubernetes_cluster.aks.id
  vm_size               = "Standard_D4s_v5"
  mode                  = "User"
  auto_scaling_enabled  = true
  node_count            = 2
  min_count             = 2
  max_count             = 8
  zones                 = ["1", "2", "3"]
  vnet_subnet_id        = azurerm_subnet.nodes.id

  lifecycle {
    ignore_changes = [node_count]
  }

  node_labels = {
    "workload-tier" = "applications"
  }

  tags = {
    Environment = "staging"
    ManagedBy   = "terraform"
  }
}
~~~

The initial node count is two. The autoscaler then owns the live count. Terraform continues to enforce the bounds. Inspect actual counts in Azure because the lifecycle rule suppresses count drift in the plan. Do not simultaneously manage a fixed desired node count and autoscaler-managed size in conflicting controllers.

## 8. Azure CLI node pool inspection and scaling

~~~bash
set -eu -o pipefail
target72 || exit 1
pool72=$(az aks nodepool show --subscription "$sub" -g "$rg" \
  --cluster-name "$cluster" --name apps -o json)
jq -se --arg id "$rid/agentPools/apps" 'if length != 1 then error("expected one JSON document") else .[0] end |
  select((.id | ascii_downcase) == ($id | ascii_downcase) and
         .name == "apps" and .mode == "User" and (.typePropertiesType // .type) == "VirtualMachineScaleSets" and
         .provisioningState == "Succeeded" and .enableAutoScaling == true and
         .minCount == 2 and (.maxCount == 6 or .maxCount == 8)) |
  {name,count,minCount,maxCount,enableAutoScaling}' <<< "$pool72" || exit 1
if [[ $(jq -r .maxCount <<< "$pool72") == 6 ]]; then
  printf '%q ' az aks nodepool update --subscription "$sub" -g "$rg" \
    --cluster-name "$cluster" --name apps --update-cluster-autoscaler \
    --min-count 2 --max-count 8
  printf '\n'
fi
~~~

This prints a proposed command only for the six-node baseline. At eight, no update is needed. Confirm the pool type field in your CLI version and stop on missing or unexpected values. Use --enable-cluster-autoscaler for first enablement and --update-cluster-autoscaler for an already enabled VM scale set pool. Verify provisioning status and bounds again after any approved change.

CLI changes can introduce Terraform drift. Prefer an approved infrastructure change through Terraform; use direct CLI mutation only under documented emergency/change procedure and reconcile back to IaC.

## 9. Scheduling constraints

A Pod may be unschedulable because of:

- Insufficient requested CPU, memory, ephemeral storage or GPU.
- Node selector or required affinity that matches no pool.
- Missing toleration for a node taint.
- Strict zone/topology spread with insufficient AZ capacity.
- Volume node affinity (Azure Disk zonal storage).
- Unsupported hardware requests or architecture constraints.
- No free Pod slots on eligible nodes.

Distinguish these cases from admission failures and post-binding failures. A rejected quota request can leave a ReplicaSet with FailedCreate events and no new Pod. A scheduled Pod waiting for network setup or image pulls may also display Pending. Check PodScheduled, the node assignment and the most recent events before diagnosing scale-up.

Cluster Autoscaler can only help if an eligible node pool can supply a node satisfying the Pod constraints.

## 10. Workload placement example

~~~yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo-api
  namespace: demo-staging
spec:
  selector:
    matchLabels:
      app: demo-api
  template:
    metadata:
      labels:
        app: demo-api
    spec:
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        seccompProfile: {type: RuntimeDefault}
      nodeSelector:
        workload-tier: applications
      topologySpreadConstraints:
        - maxSkew: 1
          topologyKey: topology.kubernetes.io/zone
          whenUnsatisfiable: ScheduleAnyway
          labelSelector:
            matchLabels:
              app: demo-api
      containers:
        - name: api
          image: registry.example.internal/demo/api@sha256:REPLACE_WITH_REAL_DIGEST
          securityContext:
            allowPrivilegeEscalation: false
            capabilities: {drop: ["ALL"]}
          ports:
            - containerPort: 8080
          readinessProbe:
            httpGet: {path: /readyz, port: 8080}
          resources:
            requests:
              cpu: 250m
              memory: 256Mi
            limits:
              cpu: "1"
              memory: 512Mi
~~~

Use an approved non-root image by digest that responds successfully on /readyz at port 8080. This Deployment delegates replicas to the HPA in section 12. Install both before measuring availability and wait for at least three Ready replicas. Without the HPA, initial creation defaults to one. For a standalone fixed-count trial use a separate overlay with three replicas and no HPA. ScheduleAnyway provides preferred spreading; it does not guarantee one replica per AZ. Use strict topology only when its Pending behavior is acceptable.

## 11. Node taints and tolerations

Use this finite Job with the Spot pool in section 14. Replace the placeholder with a signed non-root worker image that exits successfully after processing a synthetic item. Use an external checkpoint and an idempotent item key.

~~~yaml
apiVersion: batch/v1
kind: Job
metadata:
  name: synthetic-batch
  namespace: demo-staging
spec:
  backoffLimit: 3
  activeDeadlineSeconds: 900
  template:
    metadata:
      labels: {app: synthetic-batch}
    spec:
      restartPolicy: Never
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        seccompProfile: {type: RuntimeDefault}
      nodeSelector:
        workload-tier: batch
        kubernetes.azure.com/scalesetpriority: spot
      tolerations:
        - key: kubernetes.azure.com/scalesetpriority
          operator: Equal
          value: spot
          effect: NoSchedule
        - key: workload
          operator: Equal
          value: batch
          effect: NoSchedule
      containers:
        - name: worker
          image: registry.example.internal/demo/worker@sha256:REPLACE_WITH_REAL_DIGEST
          securityContext:
            allowPrivilegeEscalation: false
            capabilities: {drop: ["ALL"]}
          resources:
            requests: {cpu: 100m, memory: 128Mi}
            limits: {memory: 256Mi}
~~~

Unlike a bare Pod with restartPolicy Never, the Job controller can replace failed Pods within its retry and deadline limits. The selector pins this Job to Spot. For fallback use a separately reviewed regular-capacity Job template with matching labels, and guard against duplicate processing.

A toleration permits placement but does not force it. Pair it with labels/affinity for isolation. Taints do not replace Kubernetes RBAC or network security.

## 12. HPA versus node autoscaling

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
~~~

Check metrics.k8s.io and CPU requests for every relevant container, including injected sidecars. For three Ready replicas with 250m requests and mean 200m usage, utilization is 80%. The basic recommendation is ceil(3 × 80 / 65) = 4 replicas. Bounds, tolerance, missing metrics, readiness and stabilization can alter actual behavior. HPA updates the replica target, the Deployment controller manages ReplicaSets and the scheduler places Pods.

~~~bash
set -eu -o pipefail
k71 -n demo-staging describe hpa demo-api
k71 -n demo-staging top pods -l app=demo-api
k71 -n demo-staging get pods -l app=demo-api -o wide
k71 -n demo-staging get events --sort-by=.metadata.creationTimestamp
~~~

Avoid reapplying a fixed spec.replicas while HPA owns scaling. For existing workloads, rehearse the ownership handoff to avoid a temporary reset to one replica. If using Argo CD ignoreDifferences, scope /spec/replicas to the named Deployment and enable RespectIgnoreDifferences=true for sync. Check initial creation separately.

## 13. Cluster Autoscaler scale-down controls

Review:

- Scale-down delay after scale-up.
- Unneeded-node evaluation timing.
- PodDisruptionBudgets and eviction rules.
- System Pods and kube-system priority.
- Node group minimum and maximum sizes.
- Pod local storage and graceful termination.
- Autoscaler profile options supported by AKS.

The AKS profile applies across autoscaled pools. Review the effect on other workloads before changing it. Do not copy upstream Cluster Autoscaler flags into AKS blindly; AKS exposes a supported autoscaler profile subset through Azure configuration.

## 14. Spot node pools

Azure Spot VMs may be evicted when capacity is reclaimed or pricing conditions change. Use them only for tolerant batch, queue workers and appropriately replicated stateless workloads.

Preview the CLI request for an isolated, single-node test pool outside Terraform ownership. It prints a command without submitting it. Set APPROVED_SUBNET_ID from the reviewed subnet resource ID. Verify the name is unused, the application subnet is approved and the SKU and Spot quota are available. For a Terraform-managed environment deliver equivalent settings through a protected IaC change instead.

~~~bash
set -eu -o pipefail
target72 || exit 1
subnet72=$(az aks nodepool show --subscription "$sub" -g "$rg" \
  --cluster-name "$cluster" --name apps --query vnetSubnetId -o tsv)
[[ -n "$subnet72" && "$subnet72" == "${APPROVED_SUBNET_ID:?required}" ]] || exit 1
printf '%q ' az aks nodepool add --subscription "$sub" -g "$rg" \
  --cluster-name "$cluster" --name spotbatch --mode User \
  --priority Spot --eviction-policy Delete --spot-max-price -1 \
  --node-vm-size Standard_D4s_v5 --node-count 1 --vnet-subnet-id "$subnet72" \
  --labels workload-tier=batch --node-taints workload=batch:NoSchedule
printf '\n'
~~~

The -1 price setting permits pricing up to the regular VM price. Check the actual AKS Spot label and NoSchedule taint and the custom batch label and taint before Lab J. This fixed pool has no autoscaler configured. After eviction verify capacity explicitly. A retrying Job cannot create a VM.

Spot availability is not guaranteed, and eviction may occur independently of PodDisruptionBudgets. Never rely on Spot as the sole capacity for critical system services. Include queue retries, idempotency and checkpoints.

## 15. Availability zones and disruption

Zone spreading protects against some infrastructure failures but does not automatically make an application highly available. Deploy multiple replicas, readiness probes, topology spread and safe PodDisruptionBudgets. Cluster Autoscaler does not choose which zone in a multi-zone scale set gets the next node. Two minimum nodes cannot cover three zones. For strict zonal demand, evaluate separate pools per zone and balancing similar groups. Verify actual eligible domains, including taints and affinity. A zonal Azure Disk requires compatible placement. Supported zone-redundant disks can attach across zones in the region. Inspect SKU, PV affinity and CSI constraints before attributing a failure to zone mismatch.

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

With three healthy replicas and no outstanding disruptions, minAvailable 2 normally allows one eviction. At twelve healthy replicas the same floor can allow ten. Review whether that protects peak demand. Check status.disruptionsAllowed before draining. Deployment rollout strategy and HPA scale-down require separate controls. A PDB constrains voluntary evictions; it cannot prevent an Azure VM failure or Spot eviction. A too-strict PDB can block upgrades and scale-down.

## 16. Resource requests and capacity planning

Start with node allocatable resources, which already reflect kubelet and OS reservations. Subtract scheduled DaemonSets and other committed requests once. Then reserve the desired fraction of the remaining CPU and memory. Derive the remaining Pod slots after existing Pods. Use the most restrictive dimension for identical single-container replicas. Also check ephemeral storage, devices, disk attachment limits, affinity and upgrade surge.

Suppose the remaining capacity is 3,500m CPU, 8,192 MiB and 20 Pod slots. With 20% headroom the CPU budget is 2,800m. At 500m per Pod, only five fit. Six need 3,000m and leave 14.3% headroom. For the section 10 workload at 250m and 256 MiB, CPU permits 11 replicas, memory permits 25 and slots permit 20. The planning bound is 11 per node.

~~~python
def capacity(cpu_m, memory_mib, slots, request_m, request_mib, replicas, reserve=20):
    values = (cpu_m, memory_mib, slots, request_m, request_mib, replicas, reserve)
    if any(type(x) is not int or x < 0 for x in values):
        raise ValueError("Use nonnegative integer units")
    if request_m == 0 or request_mib == 0 or reserve >= 100:
        raise ValueError("Check requests and reserve percentage")
    usable = 100 - reserve
    per_node = min(cpu_m * usable // (100 * request_m),
                   memory_mib * usable // (100 * request_mib), slots)
    if replicas and not per_node:
        raise ValueError("No replica fits this node template")
    nodes = (replicas + per_node - 1) // per_node if replicas else 0
    return per_node, nodes

print(capacity(3500, 8192, 20, 250, 256, 12))  # (11, 2)
~~~

Two such nodes meet this planning bound at HPA maximum, so the HPA demo alone may never trigger node scale-up. To preserve this reserve through one node loss, plan three eligible nodes before considering topology. Headroom in a worksheet does not constrain the scheduler. For autoscaler testing exceed the actual free requests on eligible nodes using bounded synthetic demand.

## 17. Azure quotas and VM SKU availability

Node scale-up can fail because of regional or VM-family vCPU quota, zone scarcity, subscription policy, capacity reservations or networking limitations.

~~~bash
set -eu -o pipefail
target72 || exit 1
az vm list-usage --subscription "$sub" --location "$region" -o table
az aks nodepool list --subscription "$sub" -g "$rg" --cluster-name "$cluster" -o table
k71 get events -A --sort-by=.metadata.creationTimestamp
~~~

For the section 7 maximum, three system and eight application nodes at four vCPUs each need 44 regular vCPUs. One surge node per pool adds eight if both overlap. Include other consumers and check regional and family quotas independently. Account for Spot quota separately. With the [Chapter 071](071-azure-aks-gitops-architecture-cluster-provisioning-platform-foundations.md) Overlay design, these 13 nodes plus one Spot node need 14 /24 blocks. Quota does not guarantee SKU availability. Investigate the precise Azure operation error before changing instance sizes or quotas.

## 18. AKS node auto-provisioning (NAP)

Where supported, AKS node auto-provisioning uses a Karpenter-based model to dynamically select/provision capacity. Its feature compatibility, APIs and limitations are not the same as self-managed upstream Karpenter on EKS.

Before enabling:

1. Verify supported AKS region, version, network mode and cluster configuration.
2. Choose a documented migration path. Disabling the autoscaler leaves fixed pools. Temporary side-by-side migration requires verifying the AllowClusterAutoscalerAndNAP feature and isolating demand. Avoid indefinite overlap.
3. Check supported node pool and workload configurations.
4. Define approved VM families, Spot use and resource ceilings.
5. Test provisioning, disruption and drift behavior in staging.
6. Establish a migration and rollback plan.

Do not install upstream AWS Karpenter controllers or AWS EC2NodeClass manifests into AKS.

## 19. GitOps ownership and policy checks

~~~text
Terraform:
  AKS cluster, system/user node pools, Azure quotas/identity
Argo CD:
  namespace quotas, workload requests, HPA, PDB, affinity
AKS controllers:
  Cluster Autoscaler or supported NAP-managed capacity
GitLab:
  protected MR review, validation, cost and policy gates
~~~

Do not let GitOps continuously revert autoscaler-managed node counts through Terraform. Keep autoscaler ownership explicit and review drift handling.

## 20. GitLab capacity governance example

~~~yaml
workflow:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
    - if: '$CI_PIPELINE_SOURCE == "push" && $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH'
stages: [validate, policy]

validate:
  rules:
    - when: on_success
  stage: validate
  image: registry.example.internal/ci/kubernetes-tools@sha256:REPLACE_WITH_APPROVED_DIGEST
  script:
    - ./ci/validate-workload-resources.sh
    - ./ci/validate-pdb-topology.sh

capacity_policy:
  rules:
    - when: on_success
  stage: policy
  image: registry.example.internal/ci/policy-tools@sha256:REPLACE_WITH_APPROVED_DIGEST
  script:
    - ./ci/check-nodepool-min-max.sh
    - ./ci/check-spot-placement.sh
    - ./ci/check-approved-vm-skus.sh
~~~

Run without cloud credentials on isolated runners. Reject unresolved image digests, HPA targets with missing requests, PDB selector mismatches, absent Spot tolerations and pool bounds exceeding the approved envelope. The internal images and scripts are illustrative interfaces, not provided executable assets. Implement them with approved schema validation, policy-as-code and a maintained SKU/region matrix.

## 21. Monitoring and alerting

Monitor:

- Nodes Ready/NotReady by node pool and AZ.
- Pending Pods and scheduler failure reasons.
- Cluster Autoscaler activity, failures and scale latency.
- HPA desired/current replicas and metrics health.
- CPU/memory requests versus allocatable capacity.
- Node memory, disk and PID pressure.
- Azure VM quota and regional SKU capacity failures.
- Spot eviction signals and application recovery.
- PodDisruptionBudget violations and blocked drains.
- Azure CNI Pod IP/network capacity.
- Azure Disk CSI attachment failures.
- Node image version and upgrade progress.
- Node pool VM cost, idle headroom and log ingestion cost.

Metric series depend on installed monitoring components. Validate actual telemetry before creating alerts.

## 22. Production change workflow

1. Create an infrastructure or GitOps MR with capacity forecast.
2. Validate Terraform and Kubernetes manifests.
3. Review VM SKU, quota, AZ, Spot risk and monthly cost.
4. Confirm PDB, topology, storage and application SLO compatibility.
5. Apply to staging and observe for an agreed soak period.
6. Promote with independent approval.
7. Monitor scheduling latency and service health.
8. Reconcile any emergency CLI change back to IaC.

## 23. Upgrade and node image lifecycle

Coordinate node image updates with workload readiness, autoscaler limits and surge headroom. Validate PDBs and Azure Disk topology before draining. Keep system pool healthy during user-pool rotations.

AKS control-plane upgrades and node image upgrades are distinct operations. Neither should be assumed reversible by downgrading the control plane.

For each lab, record owner, baseline, spend and time limits, recovery revision and stop conditions. Stop on service degradation, unexpected node creation or loss of isolation. Use only approved disposable targets. Restore changes via the owning controller, verify readiness and node counts, and check for retained charges. Record simulations separately from live evidence.

## 24. Lab A — Node pool inventory

1. Confirm subscription and cluster context.
2. Inventory system and user pools, sizes, AZs and autoscaling settings.
3. Record node labels and taints.
4. Calculate allocatable versus requested CPU/memory.
5. Identify system workload placement.
6. Save redacted baseline evidence.

**Pass:** every node has a documented capacity owner.

## 25. Lab B — Create a user pool with Terraform

1. Update the existing apps resource from [Chapter 071](071-azure-aks-gitops-architecture-cluster-provisioning-platform-foundations.md) or create it once if absent.
2. Configure autoscaling min/max and AZs.
3. Run Terraform fmt, validate and plan.
4. Obtain reviewed staging approval.
5. Apply and verify node registration.
6. Document cost and rollback.

**Pass:** the user pool is healthy and Terraform-managed.

## 26. Lab C — Scheduling with node selectors

1. Deploy synthetic workload with nodeSelector matching user pool.
2. Confirm placement using k71 -n demo-staging get pods -o wide and compare the selected nodes with pool labels.
3. Change selector to nonexistent label in disposable namespace.
4. Observe Pending scheduler events.
5. Restore valid selector.
6. Record diagnosis.

**Pass:** placement constraints are understood and recoverable.

## 27. Lab D — Taints and tolerations

1. Create isolated batch pool or disposable tainted node group.
2. Apply workload without toleration.
3. Observe unschedulability.
4. Repeat using a new test workload with matching toleration and selector. Keep selectors identical between trials.
5. Verify placement.
6. Remove test resources.

**Pass:** batch isolation works without affecting system workloads.

## 28. Lab E — Cluster Autoscaler scale-up

1. Deploy a separate bounded synthetic workload with explicit CPU and memory requests and no HPA. Ensure one Pod fits an empty eligible node.
2. Increase replicas beyond existing user-pool allocatable capacity.
3. Observe Pending Pods and autoscaler decisions.
4. Verify node pool scale-up.
5. Measure Pod scheduling latency.
6. Scale back and observe safe scale-down.

**Pass:** autoscaler reacts within approved objective.

## 29. Lab F — HPA plus node autoscaler

1. Deploy metrics-server-compatible synthetic CPU workload.
2. Configure HPA with min/max replicas.
3. Generate controlled CPU load.
4. Observe HPA increasing replicas.
5. Verify Cluster Autoscaler provisions nodes if needed.
6. Stop load and measure scale-down behavior.

**Pass:** record HPA movement and service health. Claim combined scaling only when extra unschedulable replicas triggered a confirmed node increase. Otherwise leave combined scaling pending.

## 30. Lab G — Resource request accuracy

1. Capture actual CPU/memory use and requests.
2. Identify under- and over-requested synthetic workloads.
3. Adjust requests through reviewed GitOps MR.
4. Observe scheduling and HPA changes.
5. Validate latency/error SLO.
6. Record capacity efficiency.

**Pass:** requests reflect workload demand and headroom.

## 31. Lab H — Availability-zone topology

1. Deploy three synthetic replicas.
2. Apply preferred topology spread across AZs.
3. Verify actual node/AZ placement.
4. Simulate a constrained AZ in staging using node affinity.
5. Observe scheduler and autoscaler behavior.
6. Restore safe placement.

**Pass:** zone constraints and capacity tradeoffs are documented.

## 32. Lab I — PDB and voluntary disruption

1. Deploy replicated synthetic API.
2. Configure PDB minAvailable 2.
3. Verify spare capacity, local data safety, healthy replicas and allowed disruptions before draining one disposable application node. Stop on blocked eviction. Never bypass the eviction API.
4. Observe evictions, readiness and rescheduling.
5. Test an overly strict PDB in isolated namespace.
6. Restore the reviewed PDB and schedulability on any retained test node. Verify Ready replicas.

**Pass:** voluntary disruption respects availability objective.

## 33. Lab J — Spot batch scheduling

1. Create isolated staging Spot pool.
2. Submit the section 11 Job with both selectors and tolerations. Verify the work item is idempotent.
3. Verify Spot placement.
4. Simulate interruption through an approved test harness.
5. Confirm retries and durable checkpoints, then reconcile completed item IDs. If Spot remains unavailable, test the approved separate fallback template.
6. Remove Spot test resources.

**Pass:** workload tolerates interruption without losing required work.

## 34. Lab K — Pool ceiling and quota diagnosis

1. Record regional VM-family quota.
2. Restrict disposable staging pool max size below demand.
3. Trigger synthetic scale-up.
4. Observe autoscaler and Pending events.
5. Restore safe limits and capacity.
6. Document actual quota escalation process.

**Pass:** demonstrate the configured ceiling and identify the evidence needed for a genuine quota rejection. Only report a quota failure with a matching Azure operation error. Do not exhaust a subscription to generate one.

## 35. Lab L — System pool resilience

1. Verify critical platform Pods on system nodes.
2. Check system pool capacity and AZ spread.
3. Verify remaining capacity, multiple healthy replicas and recovery access. Use an approved maintenance rehearsal on one disposable node. Stop on a blocked eviction or degraded platform component.
4. Verify CoreDNS, Argo CD and monitoring remain healthy.
5. Restore node readiness.
6. Record SLO impact.

**Pass:** platform controllers survive a controlled node rotation.

## 36. Lab M — Azure Disk topology

1. Bind a disposable zonal Azure Disk claim with a consumer. Check that the selected SKU is zonal before continuing.
2. Identify PV zone affinity.
3. Stop the original synthetic consumer, confirm detachment, then request a different zone for its replacement. Never force-detach the disk.
4. Inspect scheduler and CSI errors.
5. Restore compatible node placement.
6. Validate synthetic data integrity.

**Pass:** storage topology constraints are understood.

## 37. Lab N — GitOps capacity rollback

1. Propose workload resource and HPA changes through protected MR.
2. Run capacity and policy checks.
3. Merge to staging.
4. Submit an unsafe replica/request fixture to CI and confirm rejection without deploying it.
5. Revert reviewed GitOps change.
6. Verify application health and node scale stabilization.

**Pass:** workload capacity policy is safely reversible.

## 38. Lab O — FinOps and operational acceptance

1. Inventory node pool VM SKUs and hourly cost.
2. Measure requested/allocatable CPU and memory.
3. Compare On-Demand and Spot workload placement.
4. Review unused node headroom and autoscaler bounds.
5. Multiply measured node-hours by effective SKU rates, including idle and surge periods. Project a representative daily cost over 730/24 days and add disks, networking and monitoring. Record interruption risk separately.
6. Approve production capacity guardrails.

**Pass:** capacity changes improve efficiency without violating SLOs.

## 39. Troubleshooting — eighteen scenarios

| # | Symptom | Likely cause | Response |
| --- | --- | --- | --- |
| 1 | Pods Pending despite spare nodes | Affinity/taints/requests | Inspect scheduler events |
| 2 | Node pool does not scale | Autoscaler disabled/max reached | Review autoscaler configuration |
| 3 | Scale-up fails | Azure vCPU quota | Review quota and Azure operations |
| 4 | Scale-up unavailable in AZ | VM SKU scarcity | Use approved zone/SKU alternative |
| 5 | Nodes NotReady | CNI/kubelet/OS/network | Inspect node conditions |
| 6 | System Pods Pending | Insufficient system capacity | Restore system pool headroom |
| 7 | HPA shows unknown metrics | Metrics pipeline unavailable | Repair metrics-server/adapter |
| 8 | HPA scales but Pods stay Pending | Node capacity or constraints | Diagnose Cluster Autoscaler |
| 9 | Spot Pods evicted | Azure Spot interruption | Retry/fallback to On-Demand |
| 10 | Scale-down blocked | PDB/local storage/system Pods | Review eviction constraints |
| 11 | Excessive node churn | Aggressive scale-down | Tune supported autoscaler profile |
| 12 | Application concentrated in one AZ | Weak topology spread | Adjust scheduling rules |
| 13 | Disk PVC prevents rescheduling | PV zone affinity | Restore zonal node capacity |
| 14 | Wrong VM architecture | Missing architecture constraint | Restrict supported architecture |
| 15 | Pod density exhausted | maxPods/CNI capacity | Review networking configuration |
| 16 | Terraform continually changes count | Autoscaler/IaC ownership conflict | Resolve desired-size ownership |
| 17 | Upgrade stalls | PDB/insufficient surge | Restore headroom and eviction path |
| 18 | Azure spend spikes | Overprovisioned nodes | Review requests, pools and budgets |

## 40. Runbook — Pending Pods and failed scale-up

1. Confirm subscription, AKS context, namespace and affected Pods.
2. Inspect Pod requests, selectors, taints, affinity and topology.
3. Check autoscaler status, node pool bounds and node conditions.
4. Review Azure quota, VM SKU capacity and subnet networking.
5. Restore approved capacity or correct constraints.
6. Verify Pod readiness, Service endpoints and application SLO.
7. Record incident timeline and forecast changes.

## 41. Runbook — Spot interruption

1. Identify evicted Spot nodes and affected batch workloads.
2. Confirm retries, checkpoint status and queue backlog.
3. Check remaining Spot availability. Verify a separately approved regular-capacity template can resume the work before switching. Ensure the prior worker cannot commit duplicate output.
4. Restore capacity within approved cost guardrails.
5. Validate data/work completion and application health.
6. Review diversification and interruption handling.
7. Document recovery and follow-up.

## 42. Runbook — system node pool outage

1. Identify unavailable system nodes and critical add-ons.
2. Check AKS control-plane status and node pool health.
3. Restore On-Demand system capacity and zone coverage.
4. Validate CoreDNS, CNI, CSI, Argo CD and monitoring.
5. Avoid deleting the last healthy system node.
6. Confirm platform and application SLO.
7. Record preventive headroom and maintenance improvements.

## 43. Runbook — autoscaler oscillation

1. Inspect recent workload and Terraform/GitOps changes.
2. Review autoscaler events, HPA metrics and node churn.
3. Identify over-aggressive requests, limits or scale-down.
4. Stabilize workload replica policy and capacity headroom.
5. Correct supported autoscaler profile under change control.
6. Verify stable scale behavior and costs.
7. Add regression tests.

## 44. Runbook — node upgrade blocked by PDB

1. Identify affected node pool and Pods blocking eviction.
2. Inspect PDB allowed disruptions and workload health.
3. Restore missing replicas or capacity before changing PDB.
4. Review topology and Azure Disk placement.
5. Resume approved node rotation with surge headroom.
6. Verify workload readiness and data consistency.
7. Record change evidence.

## 45. Evidence template

~~~text
Change / incident ID:
Azure subscription, region, AKS cluster:
System/user node pools:
VM SKUs, AZs and autoscaler bounds:
Node labels, taints and topology:
Workload requests/limits and HPA:
Cluster Autoscaler / NAP configuration:
Pending Pods and scheduler events:
Spot eviction and fallback evidence:
PDB and node rotation results:
Azure quota and networking:
GitOps and Terraform revisions:
SLO and scheduling latency:
Monthly cost baseline and forecast:
Recovery time, owner and approver:
~~~

## 46. Scored operational readiness

| Domain | Points | Evidence |
| --- | ---: | --- |
| System/user pool architecture | 20 | Capacity ownership and availability |
| Cluster Autoscaler/HPA behavior | 20 | Scale-up/down tests |
| Scheduling and topology | 15 | Affinity, taints, AZ spread |
| Spot and disruption resilience | 15 | Retry/PDB/drain tests |
| GitOps and Terraform governance | 10 | Reviewed changes and rollback |
| Monitoring and incident recovery | 10 | Alerts and runbooks |
| FinOps and capacity planning | 10 | Budget and utilization analysis |
| **Total** | **100** | |

**Pass:** at least 85/100 and no critical failure: critical system services depend solely on Spot capacity, unauthorized node pool changes, uncontrolled autoscaler ownership conflict, untested data loss risk, or missing recovery procedure.

## 47. Final acceptance checklist

- [ ] System/user node pool separation validated.
- [ ] Autoscaler ownership and Terraform drift handling documented.
- [ ] Node pool min/max bounds and Azure quotas reviewed.
- [ ] Workload requests, HPA and scheduler constraints tested.
- [ ] Taints, tolerations and topology spread validated.
- [ ] Spot limited to interruption-tolerant workloads.
- [ ] PDBs and controlled node drains tested.
- [ ] Azure Disk topology considered for stateful Pods.
- [ ] System pool survives controlled maintenance.
- [ ] GitOps capacity changes and rollback reviewed.
- [ ] Fifteen hands-on labs completed.
- [ ] Eighteen troubleshooting scenarios reviewed.
- [ ] Five production runbooks tested.
- [ ] SLO, cost and capacity objectives accepted.

## 48. Knowledge check

1. Why are AKS system and user pools separated?
2. How do HPA and Cluster Autoscaler interact?
3. Why can a Pending Pod fail to trigger a successful node scale-up?
4. What is the difference between a toleration and a node selector?
5. Why does a PDB not protect against all Spot evictions?
6. How does Azure Disk zone affinity constrain rescheduling?
7. Why must Terraform not fight autoscaler-managed node count?
8. When should AKS node auto-provisioning be considered?
9. Which metrics indicate under-requested versus over-requested workloads?
10. What evidence proves a node pool is production-ready?

### Answer guide

1. Independent system capacity limits interference from application demand.
2. HPA requests replicas. Unschedulable replicas can trigger eligible pool growth.
3. Check template fit, pool bounds, quota, subnet space, volume zones and SKU availability.
4. Tolerations allow matching taints. Selectors require matching labels.
5. Spot reclamation can occur outside voluntary eviction controls.
6. A zonal volume needs a compatible node in the same zone. Check the actual disk SKU.
7. Resetting live counts during apply can reverse a scaling decision.
8. Evaluate NAP for variable VM requirements after testing AKS compatibility and migration.
9. Compare requests with sustained and peak usage, throttling, OOM events, latency and idle capacity.
10. Require live placement, scaling, disruption, recovery, cost and SLO evidence plus approved ownership.

## 49. References

- [GitLab job rules and merge request defaults](https://docs.gitlab.com/ci/jobs/job_rules/)
- [AKS Node Pools](https://learn.microsoft.com/azure/aks/create-node-pools)
- [AKS Cluster Autoscaler](https://learn.microsoft.com/azure/aks/cluster-autoscaler)
- [AKS Node Auto-Provisioning](https://learn.microsoft.com/azure/aks/node-auto-provisioning)
- [AKS Spot Node Pools](https://learn.microsoft.com/azure/aks/spot-node-pool)
- [AKS Availability Zones](https://learn.microsoft.com/azure/aks/reliability-availability-zones-configure)
- [AKS Monitoring](https://learn.microsoft.com/azure/aks/monitor-aks)
- [Kubernetes Assign Pods to Nodes](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/)
- [Kubernetes Topology Spread](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/)
- [Kubernetes HPA](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [Kubernetes PDB](https://kubernetes.io/docs/tasks/run-application/configure-pdb/)
- [Terraform AzureRM Provider](https://registry.terraform.io/providers/hashicorp/azurerm/latest/docs)

- [System pools](https://learn.microsoft.com/azure/aks/use-system-pools)
- [Azure Disk CSI and ZRS](https://learn.microsoft.com/azure/aks/csi-storage-drivers)
- [Autoscaler and zone behavior](https://learn.microsoft.com/azure/aks/cluster-autoscaler-overview)
- [Migration to NAP](https://learn.microsoft.com/en-us/azure/aks/migrate-from-autoscaler-to-node-auto-provisioning)
- [Azure CLI pool operations](https://learn.microsoft.com/en-us/cli/azure/aks/nodepool?view=azure-cli-latest)
- [Kubernetes Jobs](https://kubernetes.io/docs/concepts/workloads/controllers/job/)
- [Argo CD sync options](https://argo-cd.readthedocs.io/en/stable/user-guide/sync-options/)
- [jq input handling and slurp mode](https://jqlang.org/manual/)

---

[← Previous · 071](071-azure-aks-gitops-architecture-cluster-provisioning-platform-foundations.md) · [GitOps index](../README.md) · [Next · 073 →](073-aks-networking-ingress-azure-disk-azure-files-csi-gitops.md)
