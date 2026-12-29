# Chapter 077 — EKS Node Groups and Karpenter

**Track:** Kubernetes Administration · **Part 16 — Amazon EKS Administration**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, AWS platform and FinOps engineers  
**Prerequisites:** Chapter 076; scheduling and resource management (Chapters 021–025); AWS CLI v2, kubectl, Windows PowerShell; approved EKS staging cluster; optional Karpenter installation and Helm

## 1. Production scenario

An EKS cluster runs latency-sensitive APIs, PostgreSQL workloads and batch jobs. A nightly ingestion job causes Pods to remain Pending, while existing EC2 nodes are underutilized during daytime. The platform team wants to use EKS managed node groups for stable baseline capacity and Karpenter for workload-driven scaling without triggering unsafe disruptions to databases.

**Mission:** compare provisioning models, design baseline and elastic capacity, configure safe NodePools and EC2NodeClasses, validate scheduling and consolidation, and create incident runbooks for node pressure, Spot interruptions and failed node replacement.

**Safety:** Node provisioning, scale-down, consolidation, eviction, node deletion and cluster IAM changes are mutating operations. Execute only in an approved staging cluster with change authorization, workload ownership and a cost budget.

### Learning outcomes

1. Explain EKS managed node groups, Auto Scaling Groups and Karpenter responsibilities.
2. Distinguish Cluster Autoscaler-style group scaling from Karpenter's direct node provisioning.
3. Inventory node capacity, taints, labels, topology and workload requests.
4. Configure NodePools and EC2NodeClasses and interpret controller-created NodeClaims.
5. Use On-Demand and Spot safely for different workload classes.
6. Apply disruption budgets, consolidation and graceful termination safeguards.
7. Understand PDBs, `do-not-disrupt`, stateful Pods and topology constraints.
8. Troubleshoot unschedulable Pods, capacity shortages and bootstrap failures.
9. Model node utilization, IP exhaustion, quotas and cloud cost.
10. Validate a controlled staging rollout and rollback strategy.

## 2. Architecture and provisioning models

The Kubernetes scheduler binds Pods to suitable nodes. When a Pod cannot fit, a provisioner may add capacity. Once a new node joins, the scheduler still decides placement. Compare three ownership models.

1. **Managed node group.** EKS manages an EC2 Auto Scaling group (ASG). Minimum, desired and maximum sizes set its bounds and target. A controller such as Cluster Autoscaler can change desired capacity for eligible demand. Raising the maximum alone adds no nodes.
2. **Self-managed Karpenter on AWS.** The controller combines pending Pod requirements with dynamic NodePool policy and EC2NodeClass configuration. It creates NodeClaims to request capacity. A NodeClaim records the lifecycle of a particular node. Operators normally configure the pool and class, then observe the claims.
3. **EKS Auto Mode.** AWS operates the provisioning controller. Auto Mode uses a NodeClass in the `eks.amazonaws.com` API group. Sections 7–11 below target the self-managed AWS provider with `karpenter.k8s.aws/v1` EC2NodeClass. Do not submit those templates to Auto Mode.

The comparison below assumes a dynamic NodePool without a fixed replica count.

### Comparison

| Concern | Managed node groups | Karpenter |
|---|---|---|
| Provisioning unit | Node group/ASG | NodeClaim backed by EC2 instance |
| Instance flexibility | Defined group types/config | Flexible instance constraints |
| Scale-out trigger | ASG desired capacity or autoscaler | Unschedulable Pod demand |
| Lifecycle | EKS managed updates | Karpenter disruption/expiration and node lifecycle |
| Stable baseline | Excellent fit | Possible with careful policies |
| Spot diversification | Multiple groups or mixed instances | Flexible eligible instance selection |
| Operational risk | Group scaling/update limits | Provisioning and consolidation policy complexity |

Do not run multiple autoscalers against the same ownership domain without an explicit design. Karpenter-provisioned nodes should not be treated as managed-node-group members.

## 3. Lab 1 — Confirm AWS identity and EKS cluster ownership

Continue in the PowerShell session from [Chapter 076](076-amazon-eks-architecture-and-provisioning.md), sections 3–6 and 12. For a fresh session use its existing-cluster path. Do not provision another cluster. Use the dedicated kubeconfig and expected AWS account, Region, profile, cluster and VPC from those checks. Without staging access, complete the worked examples and mark live checks untested.

```powershell
Confirm-Ch076Account
Confirm-Ch076Cluster
$raw = aws eks describe-cluster --name $cluster --region $region --profile $awsProfile --query cluster --output json
if ($LASTEXITCODE -ne 0 -or !$raw) { throw 'Cannot verify EKS identity' }
$current = $raw | ConvertFrom-Json
if ($current.arn -cne $approvedArn -or $current.endpoint -cne $eks.endpoint -or $current.status -ne 'ACTIVE') { throw 'Unexpected cluster' }
kubectl --kubeconfig $kube --context $ctx get nodes -o wide
if ($LASTEXITCODE -ne 0) { throw 'Check Kubernetes access' }
```

Check the printed principal against the approved role. AWS permissions and Kubernetes authorization are separate. Stop if the endpoint, identity or environment is ambiguous.

## 4. Lab 2 — Inventory managed node groups and node health

```powershell
aws eks list-nodegroups --cluster-name $cluster --region $region --profile $awsProfile
kubectl --kubeconfig $kube --context $ctx get nodes -L 'eks.amazonaws.com/nodegroup,topology.kubernetes.io/zone,karpenter.sh/nodepool' -o wide
kubectl --kubeconfig $kube --context $ctx top nodes
kubectl --kubeconfig $kube --context $ctx get pods -A -o wide
```

Metrics Server or another resource metrics provider is needed for `kubectl --kubeconfig $kube --context $ctx top`. If a managed group exists, select it for this block and section 13. An empty group list does not rule out other compute types.

```powershell
$group = Read-Host 'Managed node group name from the list'
if (!$group) { throw 'Group name required' }
aws eks describe-nodegroup --cluster-name $cluster --nodegroup-name $group --region $region --profile $awsProfile --query 'nodegroup.{Status:status,Scaling:scalingConfig,Capacity:capacityType,InstanceTypes:instanceTypes,Subnets:subnets,Health:health,ASGs:resources.autoScalingGroups}' --output json
```

Correlate node provider IDs with EC2 instances and the ASG or NodeClaim. A label is a useful clue, but ownership matters before any replacement.

### Inventory worksheet

```text
Node group:
Min / desired / max:
Instance family and generation:
On-Demand / Spot:
AMI / Kubernetes version:
Subnets and AZs:
Labels / taints:
CPU and memory allocatable:
Requested vs actual CPU/memory:
Pod IP headroom:
EBS attachment limits:
PDB-sensitive workloads:
Current cost owner:
```

**Expected:** distinguish baseline nodes, Karpenter-owned nodes and any legacy self-managed nodes.

## 5. Lab 3 — Diagnose scheduling demand before scaling

```powershell
$ns = Read-Host 'Affected workload namespace'
if (!$ns) { throw 'Namespace required' }
kubectl --kubeconfig $kube --context $ctx -n $ns get pods '--field-selector=status.phase=Pending' -o wide
kubectl --kubeconfig $kube --context $ctx -n $ns get 'replicasets,jobs,resourcequotas,limitranges,pdb'
kubectl --kubeconfig $kube --context $ctx -n $ns get events '--sort-by=.metadata.creationTimestamp'
```

For an existing affected Pod, inspect its admitted requests and conditions. Describe a candidate node to compare allocatable capacity with existing requests.

```powershell
$pod = Read-Host 'Affected Pod name'
$node = Read-Host 'Candidate node name'
kubectl --kubeconfig $kube --context $ctx -n $ns describe pod $pod
kubectl --kubeconfig $kube --context $ctx describe node $node
```

| Observation | Next decision |
|---|---|
| No Pod and controller reports FailedCreate | Resolve quota, policy or admission errors before sizing nodes. |
| Unbound Pod with PodScheduled=False and Unschedulable | Check effective requests, taints, required affinity, topology spread, Pod slots and PV zone. Can any approved instance fit? |
| Eligible pool but no claim | Check pool readiness, limits, competing provisioners and controller events. |
| Bound Pod still Pending | Inspect CNI address allocation, image pull, init container and volume attach events. More nodes may not address the failure. |

A node can show low CPU use while its CPU request budget is full. Use [Chapter 069](069-cpu-memory-network-and-storage-capacity-planning.md) to calculate effective requests.

## 6. Lab 4 — Design baseline versus elastic node capacity

### Workload placement

| Workload | Preferred capacity strategy | Why |
|---|---|---|
| CoreDNS and Karpenter controller | Reliable baseline nodes | Avoid bootstrap/dependency loops |
| Latency-sensitive API | On-Demand baseline plus elastic headroom | Availability and predictable scheduling |
| Batch processing | Diversified Spot where interruption-tolerant | Lower cost |
| PostgreSQL/MongoDB | Controlled On-Demand placement | Storage and eviction sensitivity |
| GPU inference | Dedicated constraints, quotas and node classes | Hardware-specific scheduling |
| Temporary jobs | Elastic NodePool with limits | Avoid idle baseline spend |

Node-local agents such as the VPC CNI must also reach eligible new EC2 nodes. Check DaemonSet selectors, taint tolerations and resource requests. A Karpenter controller needs stable compute. If its only hosting nodes are provisioned by itself and are disrupted, recovery can become difficult. Use managed nodes or another documented reliable hosting strategy.

### Capacity worksheet

```text
Baseline peak requested CPU:
Baseline peak requested memory:
System DaemonSet overhead:
Kube/system reserved resources:
Peak burst requests:
Zone-failure spare capacity:
Spot interruption tolerance:
Max Pod density and IP limits:
NodePool aggregate CPU/memory limits:
Monthly compute budget:
```

### Worked placement exercise

After node reservations, a candidate has 3600m CPU and 14 GiB allocatable. Subtract required DaemonSets once, here 400m and 2 GiB. Each batch Pod requests 500m and 2 GiB. With eight remaining Pod slots and five usable Pod addresses, the practical upper bound is min(6, 6, 8, 5) = 5. Twelve such Pods need at least three nodes. If six must run in each of two zones, each zone needs two nodes, four total. Address exhaustion can also appear during sandbox creation after scheduling. Validate subnet and instance limits independently.

## 7. Lab 5 — Inspect Karpenter installation and API versions

```powershell
kubectl --kubeconfig $kube --context $ctx api-resources | Select-String -Pattern 'karpenter|nodeclass'
kubectl --kubeconfig $kube --context $ctx get deployments -A | Select-String -Pattern 'karpenter'
```

Identify the actual controller deployment and namespace with the platform owner. For a self-managed AWS installation verify that both v1 APIs are served and the controller runs on independent capacity. If absent, skip the Karpenter execution blocks and continue with design review.

```powershell
$karpenterNs = Read-Host 'Controller namespace'
$controller = Read-Host 'Karpenter Deployment name'
kubectl --kubeconfig $kube --context $ctx -n $karpenterNs get deployment $controller -o wide
kubectl --kubeconfig $kube --context $ctx -n $karpenterNs get pods -o wide
kubectl --kubeconfig $kube --context $ctx get nodepools.karpenter.sh
kubectl --kubeconfig $kube --context $ctx get nodeclaims.karpenter.sh
kubectl --kubeconfig $kube --context $ctx get ec2nodeclasses.karpenter.k8s.aws
kubectl --kubeconfig $kube --context $ctx explain nodepool.spec '--api-version=karpenter.sh/v1'
kubectl --kubeconfig $kube --context $ctx explain ec2nodeclass.spec '--api-version=karpenter.k8s.aws/v1'
```

### Installation prerequisites

- Supported EKS/Karpenter/Kubernetes version combination.
- IAM controller role or EKS Pod Identity and node instance profile/role.
- EC2, pricing and interruption event permissions as required.
- Subnet/security group discovery tags and selection.
- SQS interruption queue/event integration where configured.
- Node bootstrap and AMI family compatibility.
- CoreDNS/CNI and network access to AWS APIs.
- Capacity and spending limits.

**Expected:** Karpenter CRDs and controller are healthy before any NodePool is applied.

## 8. Lab 6 — Define an EC2NodeClass

**Staging-only template.** Save `ch077-ec2nodeclass.yaml`:

```yaml
apiVersion: karpenter.k8s.aws/v1
kind: EC2NodeClass
metadata:
  name: ch077-general
spec:
  amiSelectorTerms:
    - alias: al2023@vREPLACE_WITH_APPROVED_YYYYMMDD
  role: REPLACE_WITH_KARPENTER_NODE_IAM_ROLE_NAME
  subnetSelectorTerms:
    - tags:
        karpenter.sh/discovery: REPLACE_WITH_CLUSTER_DISCOVERY_TAG
  securityGroupSelectorTerms:
    - tags:
        karpenter.sh/discovery: REPLACE_WITH_CLUSTER_DISCOVERY_TAG
  tags:
    environment: staging
    owner: platform-team
```

This is a **version-specific design template**. Replace the AMI date with a published release for the selected Kubernetes version and Region. Verify the installed Karpenter API schema, supported AMI alias, role/instance-profile model and discovery tags. A pinned AMI alias is preferable for reviewed rollout reproducibility; a floating `@latest` can change unexpectedly.

```powershell
kubectl --kubeconfig $kube --context $ctx create '--dry-run=server' -f .\ch077-ec2nodeclass.yaml
if ($LASTEXITCODE -ne 0) { throw 'Resolve dry-run errors before proceeding' }
```

Use exactly one of `role` and `instanceProfile`. The controller needs IAM API connectivity to manage an instance profile from a role. Without that connectivity, supply a pre-created instance profile instead. Check the node role's cluster access separately from the controller's AWS permissions. Review all security groups matching the selectors and ensure only intended subnets are eligible.

Use the class dry run only for a new name. If the class exists, inspect it instead. The dry run requires the CRD to be installed and placeholders replaced. It does not validate all AWS resource permissions or prove nodes can launch.

## 9. Lab 7 — Define a bounded NodePool

Save `ch077-nodepool.yaml`. Skip the create dry run if the name already exists and verify ownership before continuing.

```yaml
apiVersion: karpenter.sh/v1
kind: NodePool
metadata:
  name: ch077-general
spec:
  template:
    metadata:
      labels:
        workload-tier: ch077-elastic
    spec:
      nodeClassRef:
        group: karpenter.k8s.aws
        kind: EC2NodeClass
        name: ch077-general
      taints:
        - key: training.example.com/ch077
          value: "true"
          effect: NoSchedule
      requirements:
        - key: kubernetes.io/os
          operator: In
          values: ["linux"]
        - key: kubernetes.io/arch
          operator: In
          values: ["amd64"]
        - key: karpenter.sh/capacity-type
          operator: In
          values: ["on-demand"]
        - key: karpenter.k8s.aws/instance-category
          operator: In
          values: ["c", "m", "r"]
        - key: karpenter.k8s.aws/instance-generation
          operator: Gt
          values: ["4"]
  limits:
    cpu: "32"
    memory: 128Gi
  disruption:
    consolidationPolicy: WhenEmpty
    consolidateAfter: 10m
    budgets:
      - nodes: "10%"
```

The `limits` constrain aggregate NodePool provisioning, not individual Pod resource usage. NodePool limit enforcement can be eventually consistent during rapid scale-out; use AWS quotas and budget alarms as additional safeguards.

```powershell
kubectl --kubeconfig $kube --context $ctx create '--dry-run=server' -f .\ch077-nodepool.yaml
if ($LASTEXITCODE -ne 0) { throw 'Resolve dry-run errors before proceeding' }
kubectl --kubeconfig $kube --context $ctx get nodepools.karpenter.sh
```

The custom NoSchedule taint keeps ordinary workloads off these nodes unless they tolerate it. A toleration grants eligibility. The selector below chooses the named pool. Neither control is a security boundary. Confirm required system agents can tolerate the taint.

### Decide whether to proceed

Both server dry runs check admission only. They persist no objects. Inspect pool and class names for collisions before proceeding. For a live exercise the platform owner must deploy the reviewed class and pool through the staging change process, in that order, or provide an equivalent dedicated pair with the exact names and settings. Do not adopt existing shared resources. If no pair is approved, stop here and mark provisioning untested.

## 10. Lab 8 — Generate controlled scheduling demand

Verify the installed objects match the approved manifests, including the resolved AMI, role, subnets, security groups, pool constraints, disruption settings and limits. A Ready condition can still describe an earlier generation. Require current condition evidence for both objects. If the installed controller omits observedGeneration, stop and obtain equivalent evidence from the operator. Check the baseline NodeClaims before submitting demand. Stop on failed checks.

```powershell
Confirm-Ch076Account
Confirm-Ch076Cluster
$pool = 'ch077-general'
kubectl --kubeconfig $kube --context $ctx wait '--for=condition=Ready' "ec2nodeclass.karpenter.k8s.aws/$pool" '--timeout=180s'
if ($LASTEXITCODE -ne 0) { throw 'Inspect EC2NodeClass conditions' }
kubectl --kubeconfig $kube --context $ctx wait '--for=condition=Ready' "nodepool.karpenter.sh/$pool" '--timeout=180s'
if ($LASTEXITCODE -ne 0) { throw 'Inspect NodePool conditions' }
function Confirm-Ch077Capacity {
    foreach ($kind in 'ec2nodeclasses.karpenter.k8s.aws','nodepools.karpenter.sh') {
        $raw = kubectl --kubeconfig $kube --context $ctx get $kind $pool -o json
        if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect capacity configuration' }
        $obj = $raw | ConvertFrom-Json -ErrorAction Stop
        $ready = @($obj.status.conditions | Where-Object { $_.type -ceq 'Ready' })
        if (!$obj.metadata.generation -or $obj.metadata.deletionTimestamp -or $ready.Count -ne 1 -or
            $ready[0].status -cne 'True' -or $ready[0].observedGeneration -ne $obj.metadata.generation) {
            throw "Check current Ready condition for $kind"
        }
    }
}
Confirm-Ch077Capacity
kubectl --kubeconfig $kube --context $ctx get ec2nodeclasses.karpenter.k8s.aws $pool -o yaml
kubectl --kubeconfig $kube --context $ctx get nodepools.karpenter.sh $pool -o yaml
kubectl --kubeconfig $kube --context $ctx get nodeclaims.karpenter.sh -l "karpenter.sh/nodepool=$pool" -o wide
```

Save `ch077-workload.yaml`. Replace the image placeholder with an approved Linux amd64 BusyBox image pinned by digest and reachable from the target subnets. The sleeping containers create scheduling demand through their requests without burning CPU. Three replicas request 750m CPU and 384 MiB memory before admission changes. They may fit on one node.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: elastic-demo
  namespace: ch077
spec:
  replicas: 3
  selector:
    matchLabels:
      app: elastic-demo
  template:
    metadata:
      labels:
        app: elastic-demo
    spec:
      automountServiceAccountToken: false
      nodeSelector:
        karpenter.sh/nodepool: ch077-general
      tolerations:
        - key: training.example.com/ch077
          operator: Equal
          value: "true"
          effect: NoSchedule
      terminationGracePeriodSeconds: 30
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: worker
          image: REPLACE_WITH_APPROVED_BUSYBOX_DIGEST
          command: ["sleep", "3600"]
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop: ["ALL"]
          resources:
            requests:
              cpu: 250m
              memory: 128Mi
            limits:
              cpu: 500m
              memory: 256Mi
```

**Billable staging exercise.** The Deployment can trigger EC2 and storage charges. Confirm the teardown owner and stop time. The Deployment restarts the container when sleep exits. Do not leave the exercise unattended.

```powershell
Confirm-Ch076Cluster
$file = '.\ch077-workload.yaml'
$manifest = Get-Content -LiteralPath $file -Raw -ErrorAction Stop
if ($manifest -match 'REPLACE_' -or $manifest -notmatch '@sha256:[a-f0-9]{64}') { throw 'Check image digest' }
$labUid = kubectl --kubeconfig $kube --context $ctx create namespace ch077 -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$labUid) { throw 'Fresh namespace required' }
function Confirm-Ch077Namespace {
    Confirm-Ch076Cluster
    $uid = kubectl --kubeconfig $kube --context $ctx get namespace ch077 -o 'jsonpath={.metadata.uid}'
    if ($LASTEXITCODE -ne 0 -or !$labUid -or $uid -ne $labUid) { throw 'Namespace mismatch' }
}
Confirm-Ch077Namespace
[DateTime]::UtcNow.ToString('o')
$preview = kubectl --kubeconfig $kube --context $ctx -n ch077 create '--dry-run=server' -f $file -o json
if ($LASTEXITCODE -ne 0) { throw 'Inspect workload admission' }
$planned = $preview | ConvertFrom-Json
$spec = $planned.spec.template.spec
if ($planned.kind -ne 'Deployment' -or $planned.metadata.name -cne 'elastic-demo' -or
    $planned.spec.replicas -ne 3 -or $spec.nodeSelector.'karpenter.sh/nodepool' -cne $pool -or
    @($spec.containers).Count -ne 1 -or $spec.containers[0].image -cnotmatch '^\S+@sha256:[a-f0-9]{64}$') {
    throw 'Reconcile the admitted image, replica count and dedicated pool'
}
if ((Get-Content -LiteralPath $file -Raw -ErrorAction Stop) -cne $manifest) { throw 'Workload file changed' }
Confirm-Ch077Namespace
Confirm-Ch077Capacity
$demoUid = kubectl --kubeconfig $kube --context $ctx -n ch077 create -f $file -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$demoUid) { throw 'Check Deployment creation' }
kubectl --kubeconfig $kube --context $ctx -n ch077 rollout status deployment/elastic-demo '--timeout=300s'
if ($LASTEXITCODE -ne 0) { Write-Warning 'Rollout incomplete. Inspect events and follow section 17.' }
Confirm-Ch077Namespace
$raw = kubectl --kubeconfig $kube --context $ctx -n ch077 get deployment elastic-demo -o json
if ($LASTEXITCODE -ne 0) { throw 'Cannot verify Deployment' }
$live = $raw | ConvertFrom-Json -ErrorAction Stop
$actual = $live.spec.template.spec
if ($live.metadata.uid -cne $demoUid -or $live.metadata.deletionTimestamp -or
    $actual.nodeSelector.'karpenter.sh/nodepool' -cne $pool -or @($actual.containers).Count -ne 1 -or
    $actual.containers[0].image -cne $spec.containers[0].image -or $live.spec.replicas -ne 3) {
    throw 'Live Deployment differs from reviewed demand. Reassess capacity and cost.'
}
$rolloutReady = $live.metadata.generation -and $live.status.observedGeneration -eq $live.metadata.generation -and
    $live.status.replicas -eq 3 -and $live.status.updatedReplicas -eq 3 -and
    $live.status.readyReplicas -eq 3 -and $live.status.availableReplicas -eq 3
if (!$rolloutReady) { Write-Warning 'Do not score placement until the current rollout is available.' }
kubectl --kubeconfig $kube --context $ctx -n ch077 get pods -o wide
kubectl --kubeconfig $kube --context $ctx -n ch077 get events '--sort-by=.metadata.creationTimestamp'
kubectl --kubeconfig $kube --context $ctx get nodeclaims.karpenter.sh -l "karpenter.sh/nodepool=$pool" -o wide
kubectl --kubeconfig $kube --context $ctx get nodes -l "karpenter.sh/nodepool=$pool" -L 'karpenter.sh/capacity-type,topology.kubernetes.io/zone'
```

Compare each scheduled node with the pool list. Require a current, available rollout and three Ready Pods on the intended pool for a placement pass. If suitable capacity already existed, record new provisioning as untested. To demonstrate provisioning, compare claim IDs and timestamps before and after, map the new provider ID to EC2 and verify the following conditions.

| Stage | Evidence | If stalled |
|---|---|---|
| Launched | Provider launched an instance | Check IAM, EC2 capacity, quotas and pool limits |
| Registered | Node joined the cluster | Check bootstrap, node access and API connectivity |
| Initialized | Node Ready, startup taints removed and expected resources registered | Check CNI, DaemonSets and device plugins |

A rollout timeout leaves Pods and potential charges active. Capture evidence promptly and proceed to section 17 if the time or cost limit is reached.

## 11. Lab 9 — Disruption budgets, consolidation and graceful termination

Karpenter may consolidate or replace nodes when doing so is permitted by its policies. Kubernetes PodDisruptionBudgets and workload termination behavior affect voluntary evictions.

```powershell
kubectl --kubeconfig $kube --context $ctx get pdb -A
kubectl --kubeconfig $kube --context $ctx get nodepools -o yaml
kubectl --kubeconfig $kube --context $ctx get nodeclaims.karpenter.sh -o wide
kubectl --kubeconfig $kube --context $ctx get nodes -L karpenter.sh/nodepool
kubectl --kubeconfig $kube --context $ctx -n ch077 describe deployment elastic-demo
```

### Interpret a 10% disruption budget

For the sample pool, `WhenEmpty` restricts consolidation to empty nodes. The ten-minute delay follows Pod additions or removals. It does not guarantee termination at minute ten. Drift is a separate disruption reason.

For a percentage budget, round the pool size times the fraction up, then subtract deleting and NotReady nodes. With three healthy nodes, ceil(3 × 0.10) = 1 voluntary disruption can be considered. With one already deleting, no further disruption fits. This budget does not establish replacement capacity. Where multiple budgets apply, the most restrictive wins.

A PodDisruptionBudget (PDB) applies to matching Pods, independently of pool membership. Three healthy replicas with minAvailable of two normally allow one voluntary eviction. If another replica becomes unready, check for zero allowed disruptions. The demo does not create a PDB.

### Safe disruption policy

- Use PDBs to protect minimum availability.
- Configure `terminationGracePeriodSeconds` for graceful shutdown.
- Review Karpenter NodePool disruption budgets.
- Use `karpenter.sh/do-not-disrupt` only with clear ownership and lifecycle plan.
- Avoid consolidation experiments on database primaries or quorum-sensitive workloads.
- Understand that some forceful interruption/expiration or node-failure paths may not honor normal voluntary-disruption protections.
- Observe replacement readiness before approving node removal.

Expiration and infrastructure interruptions bypass the NodePool voluntary disruption budget. A do-not-disrupt annotation cannot stop EC2 from reclaiming an instance. A configured node termination deadline can end a drain despite blocking Pods. For databases, verify leader placement, replication lag, quorum and volume zone before considering any maintenance.

## 12. Lab 10 — Spot interruption and capacity shortage tabletop

**Scenario:** a batch NodePool uses Spot instances and a capacity interruption occurs during a large ingestion job.

### Response sequence

1. Confirm interruption signal and affected NodeClaims.
2. Check queue/job retry and idempotency behavior.
3. Validate graceful termination and checkpointing.
4. Check Karpenter interruption-handling configuration.
5. Ensure multiple eligible instance families/sizes and AZs.
6. Evaluate On-Demand fallback policy for critical work.
7. Monitor provisioning latency and Pending Pods.
8. Record interrupted jobs, replay and cost impact.

### Design comparison

| Workload | Spot recommendation |
|---|---|
| Stateless idempotent batch | Often appropriate |
| Queue consumers with checkpointing | Appropriate with careful termination |
| Latency-sensitive serving | Limited/controlled use |
| Database primary or quorum member | Usually prefer stable On-Demand |
| GPU batch inference | Depends on checkpoint and capacity availability |

### Worked response

The lab pool requests On-Demand only. This separate tabletop assumes a Spot batch pool. Check EventBridge delivery to the configured SQS interruption queue and the controller's queue permissions. Do not assume the replacement will be Ready before termination. A Spot-only requirement also rules out On-Demand fallback.

Suppose the last durable checkpoint is offset 900 and external effects through 930 were committed. On restart verify the checkpoint convention. If 900 was the last completed record, resume at 901 and deduplicate the 30 potentially repeated effects through 930 using stable event IDs. Advance the checkpoint only after durable processing.

## 13. Lab 11 — Managed node group upgrade and safe replacement

EKS managed node group updates can replace worker nodes. Plan PodDisruptionBudgets, capacity headroom, zone constraints and workload termination before an update.

```powershell
aws eks describe-nodegroup --cluster-name $cluster --nodegroup-name $group --region $region --profile $awsProfile --query 'nodegroup.{Status:status,Version:version,ReleaseVersion:releaseVersion,UpdateConfig:updateConfig,Health:health}' --output json
aws eks list-updates --name $cluster --nodegroup-name $group --region $region --profile $awsProfile
kubectl --kubeconfig $kube --context $ctx get pdb -A
kubectl --kubeconfig $kube --context $ctx get pods -A -o wide
```

### Update strategy and disruption

The default managed update strategy adds capacity before replacing old nodes. Check temporary EC2 quota, subnet addresses and AZ availability. The minimal strategy removes old capacity first and can reduce available service capacity. For either strategy, a blocked drain can result in PodEvictionFailure after 15 minutes without force. Review the blocking workload and available replacements before retrying. Do not force an update to bypass a quorum safeguard.

Reducing desired size or an ASG zone rebalance follows a different termination path. AWS documents that termination can proceed after 15 minutes even when a PDB blocks eviction. Karpenter budgets do not apply to managed node group updates.

### Maintenance gate

1. Validate control-plane and node Kubernetes version skew.
2. Confirm add-on/AMI compatibility.
3. Verify PDBs and graceful shutdown behavior.
4. Check spare capacity and EC2 quotas.
5. Schedule a maintenance window for stateful workloads.
6. Update one capacity domain at a time where feasible.
7. Validate application SLIs and storage attachment after replacement.
8. Preserve rollback strategy; node AMI downgrades may require replacement with a prior approved configuration.

**Expected:** reviewed update plan; no production node group update is performed by this tutorial.

## 14. Lab 12 — Capacity and cost acceptance project

### Capacity metrics

```powershell
kubectl --kubeconfig $kube --context $ctx top nodes
kubectl --kubeconfig $kube --context $ctx top pods -A
kubectl --kubeconfig $kube --context $ctx get nodes -o wide
kubectl --kubeconfig $kube --context $ctx get nodeclaims.karpenter.sh -o wide
kubectl --kubeconfig $kube --context $ctx get pods -A '--field-selector=status.phase=Pending'
kubectl --kubeconfig $kube --context $ctx get events -A '--sort-by=.metadata.creationTimestamp'
```

### Cost model

```text
Baseline On-Demand node hours:
Elastic On-Demand node hours:
Spot node hours and interruptions:
EC2 family/generation:
Savings Plans / Reserved Instance applicability:
EBS volume and snapshot costs:
NAT/data transfer costs:
Karpenter consolidation savings estimate:
Peak burst capacity:
Monthly budget and owner:
```

Savings Plans and Reserved Instance applicability depends on the organization's billing arrangements. Do not present Spot savings as guaranteed; prices and availability change.

### Worked compute estimate

For a 30-day month, two continuously running baseline nodes use 1440 node-hours. Four elastic nodes running three hours every night use 360 node-hours. At illustrative rates of $0.12 and $0.16 per node-hour respectively, compute totals $172.80 + $57.60 = $230.40. An additional ten idle minutes per elastic node per night adds 20 node-hours or $3.20. Actual lifetime depends on drain and consolidation. Use billing evidence and add cluster, disk, network and logging costs separately.

### Acceptance gates

- Pending Pods resolve for expected workloads.
- NodePool limits and instance constraints are respected.
- Core add-ons remain on reliable capacity.
- PDBs and disruption controls are reviewed.
- Spot interruption recovery is documented.
- Node group upgrade plan is approved.
- Budget alerts, EC2 quotas and residual charges are reviewed. A budget alert does not cap spending.
- No data integrity regression or dual-writer incident is introduced.

## 15. Troubleshooting matrix

| Symptom | Likely cause | Investigation |
|---|---|---|
| Karpenter controller unavailable | Baseline nodes, IAM, image or network | Controller Pod/Events |
| No NodeClaim for Pending Pod | Constraints, requests, quotas | Pod Events, NodePool status |
| NodeClaim launched but node absent | Bootstrap, IAM, networking | NodeClaim conditions, EC2 logs |
| Node NotReady | CNI, kubelet, DNS, security groups | Node conditions and CNI |
| NodePool not Ready | EC2NodeClass unresolved | NodePool/NodeClass conditions |
| Pods Pending despite nodes | Taints, affinity, topology, PVC | Scheduler Events |
| EC2 capacity unavailable | Spot/instance type/AZ scarcity | Broaden safe constraints |
| High churn | Aggressive consolidation/expiration | Disruption policies and events |
| Database eviction blocked | PDB or do-not-disrupt | PDB status and workload policy |
| Cost spike | Excess scale-out, oversized requests | NodeClaims, Cost Explorer |
| Managed node update stalls | PDB, capacity, node health | EKS update details and Events |

## 16. Production operations runbook

### Diagnose

1. Confirm workload impact and Pending Pods.
2. Inspect scheduler Events and requests.
3. Identify node ownership: managed node group or Karpenter.
4. Inspect NodePool/NodeClaim or ASG/node group health.
5. Verify IAM, subnet IPs, EC2 quotas and instance availability.
6. Check PDBs, topology and stateful storage constraints.

### Remediate

1. Prefer correcting invalid requests/constraints before scaling.
2. Expand capacity only within approved budget and limits.
3. Adjust NodePool requirements with reviewed impact.
4. Avoid disruptive consolidation of critical stateful Pods.
5. Validate replacement nodes and application SLIs.
6. Record cost and capacity effects.

### Prevent

1. Set alerts on Pending Pods and provisioning latency.
2. Monitor subnet IPs, EC2 quotas and node health.
3. Review PDBs and termination behavior.
4. Keep core components on stable baseline capacity.
5. Run scheduled cost and consolidation reviews.
6. Test Spot interruption and AZ failure tabletop scenarios.

## 17. Cleanup and safeguards

Use the same session and verify the namespace and Deployment identities. Review the workload before removal. If creation failed before a UID was captured, inspect the objects with the staging owner instead of guessing ownership.

```powershell
Confirm-Ch077Namespace
$found = kubectl --kubeconfig $kube --context $ctx -n ch077 get deployment elastic-demo -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$demoUid -or $found -ne $demoUid) { throw 'Deployment mismatch' }
kubectl --kubeconfig $kube --context $ctx -n ch077 get 'deployments,pods' -o wide
```

After ownership review, remove only the demonstration workload. Leave namespace disposal to the staging owner.

```powershell
Confirm-Ch077Namespace
$currentUid = kubectl --kubeconfig $kube --context $ctx -n ch077 get deployment elastic-demo -o 'jsonpath={.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$demoUid -or $currentUid -cne $demoUid) { throw 'Deployment changed during review' }
kubectl --kubeconfig $kube --context $ctx -n ch077 delete deployment/elastic-demo '--cascade=foreground' '--timeout=180s'
if ($LASTEXITCODE -ne 0) { throw 'Inspect remaining workload objects' }
kubectl --kubeconfig $kube --context $ctx -n ch077 get pods
kubectl --kubeconfig $kube --context $ctx get nodeclaims.karpenter.sh -l "karpenter.sh/nodepool=$pool" -o wide
```

Recheck after the consolidation interval. Inspect remaining Pods, pool events, disruption allowances and EC2 billing. Verify that only expected baseline capacity remains or assign an owner to investigate residual nodes. Record the time and reason for any removal. Workload deletion alone cannot prove consolidation.

Do not delete shared NodePools, EC2NodeClasses, managed node groups, IAM roles or production EC2 instances as tutorial cleanup. A lab-only NodePool/NodeClass can be decommissioned only after confirming no other workloads depend on it and reviewing disruption/cost consequences.

## 18. Acceptance checklist

- [ ] AWS account, region and staging context verified.
- [ ] Managed node group inventory and scaling bounds captured.
- [ ] Scheduling constraints and Pod resource requests analyzed.
- [ ] Stable baseline and elastic capacity design documented.
- [ ] Karpenter installation/version and controller health checked.
- [ ] EC2NodeClass schema, IAM and subnet discovery reviewed.
- [ ] NodePool instance constraints, limits and budgets reviewed.
- [ ] Staging scheduling test executed or marked Not run.
- [ ] PDB, consolidation and graceful termination controls reviewed.
- [ ] Spot interruption tabletop completed.
- [ ] Managed node group upgrade safety plan documented.
- [ ] Capacity/cost acceptance report completed.
- [ ] Troubleshooting and rollback runbooks reviewed.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft — documentation reviewed, full runtime validation and independent review pending.

## 19. References

- [EKS Managed Node Groups](https://docs.aws.amazon.com/eks/latest/userguide/managed-node-groups.html)
- [Managed node update behavior](https://docs.aws.amazon.com/eks/latest/userguide/managed-node-update-behavior.html)
- [EKS Auto Mode NodeClass](https://docs.aws.amazon.com/eks/latest/userguide/create-node-class.html)
- [Karpenter Documentation](https://karpenter.sh/docs/)
- [Karpenter NodePools](https://karpenter.sh/docs/concepts/nodepools/)
- [Karpenter NodeClaims](https://karpenter.sh/docs/concepts/nodeclaims/)
- [Karpenter EC2NodeClasses](https://karpenter.sh/docs/concepts/nodeclasses/)
- [Karpenter Disruption](https://karpenter.sh/docs/concepts/disruption/)
- [EKS Best Practices — Autoscaling](https://docs.aws.amazon.com/eks/latest/best-practices/karpenter.html)
- [Kubernetes Pod Disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Kubernetes Assigning Pods to Nodes](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/)

---

[← Previous · 076](076-amazon-eks-architecture-and-provisioning.md) · [Chapter index](../README.md) · [Next · Chapter 078 — EKS Networking, Load Balancers and Storage →](078-eks-networking-load-balancers-and-storage.md)
