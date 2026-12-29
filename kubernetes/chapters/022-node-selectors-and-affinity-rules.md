# Chapter 022 — Node Selectors and Affinity Rules

**Track:** Kubernetes Administration · **Part 05:** Scheduling and Resource Management · **Status:** Draft — first content review complete, runtime acceptance pending

## 1. Objectives and scenario

A platform team needs to place latency-sensitive application Pods on a dedicated node pool, keep two replicas away from the same failure domain, and colocate a helper with a service when feasible. An incident occurs because a newly introduced required affinity rule cannot match any node.

This chapter teaches you to:

1. Distinguish `nodeName`, `nodeSelector`, required/preferred node affinity, Pod affinity and anti-affinity.
2. Explain scheduling-time versus execution-time behavior and the `IgnoredDuringExecution` semantics.
3. Understand label governance, node trust boundaries, topology domains and namespace selectors.
4. Design hard requirements and soft preferences with an availability-first mindset.
5. Diagnose unschedulable Pods and affinity deadlocks using events and node labels.
6. Apply placement rules safely to Deployments and stateful workloads.
7. Run seven isolated PowerShell/kind labs and produce an SRE acceptance report.

## 2. Placement mechanisms at a glance

| Mechanism | Hard or soft? | Applies to | Primary use |
|---|---|---|---|
| `spec.nodeName` | Direct assignment, bypasses normal scheduler selection | Pod | Rare low-level troubleshooting; avoid in application manifests |
| `nodeSelector` | Hard | Node labels | Simple pool selection |
| Required node affinity | Hard | Node labels/fields supported by node affinity | Rich node selection expressions |
| Preferred node affinity | Soft | Node labels | Placement optimization |
| Required Pod affinity | Hard | Labels of existing Pods and topology | Mandatory colocation |
| Preferred Pod affinity | Soft | Labels of existing Pods and topology | Favor colocation |
| Required Pod anti-affinity | Hard | Labels of existing Pods and topology | Failure-domain separation |
| Preferred Pod anti-affinity | Soft | Labels of existing Pods and topology | Favor spreading |

**Key distinction:** `nodeSelector` and required node affinity must both be satisfied when both are specified. A preference does not override a requirement. A toleration allows a Pod to be considered for a tainted node; it does not select that node.

## 3. Node labels and label governance

Node labels describe scheduling-relevant attributes such as topology, architecture, node pool or hardware capabilities.

In section 9, inspect the labels actually present on the disposable cluster. A workload selector constrains where that workload can run. It does not reserve the nodes for that workload. Dedicated pools usually combine a required label rule with a taint, an authorized toleration and policy controlling who can use it.

Common topology keys include:

- `kubernetes.io/hostname` — hostname domain. Its value can differ from the Node object name.
- `topology.kubernetes.io/zone` — zone when exposed by the platform.
- `topology.kubernetes.io/region` — region when exposed by the platform.
- Provider-specific node-pool labels — verify rather than assume the key exists.

### Security boundary

For an isolation requirement, verify that the cluster uses the Node authorizer and the NodeRestriction admission plugin. A protected key such as `example.com.node-restriction.kubernetes.io/pci-dss` prevents the kubelet from labeling its own node as compliant under that configuration. Restrict other label writers, enforce the required placement policy at admission and audit changes. The ordinary lab labels have no such protection.

Labels also have operational consequences: changing a node label can make **new** Pods ineligible while existing Pods using `IgnoredDuringExecution` typically continue running.

## 4. nodeSelector: simple required placement

Sections 4–6 are design examples. Run the complete lab manifests starting in section 9. The Deployment selector identifies its Pods. The node selector inside the Pod template identifies eligible nodes.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: api
spec:
  replicas: 2
  selector:
    matchLabels:
      app: api
  template:
    metadata:
      labels:
        app: api
    spec:
      nodeSelector:
        workload.example.com/pool: general
      containers:
        - name: api
          image: nginx:stable
          resources:
            requests:
              cpu: 50m
              memory: 64Mi
```

The scheduler selects only nodes whose labels match every key/value in `nodeSelector`. If no node matches, Pods remain Pending with a `FailedScheduling` event. `nodeSelector` is simple but does not express OR alternatives or preferences.

## 5. Node affinity: richer required and preferred rules

```yaml
affinity:
  nodeAffinity:
    requiredDuringSchedulingIgnoredDuringExecution:
      nodeSelectorTerms:
        - matchExpressions:
            - key: workload.example.com/pool
              operator: In
              values: ["general", "compute"]
        - matchExpressions:
            - key: workload.example.com/pool
              operator: In
              values: ["gpu"]
    preferredDuringSchedulingIgnoredDuringExecution:
      - weight: 80
        preference:
          matchExpressions:
            - key: workload.example.com/cost
              operator: In
              values: ["low"]
```

Place the fragment under the Pod spec. Expressions within one term are joined by AND. Separate terms are joined by OR. Used alone, the example allows `general`, `compute`, or `gpu` pools and prefers low-cost nodes. If you keep the section 4 selector alongside this fragment, only `general` survives the intersection. Multiple preferred terms contribute weights to scoring, alongside other scheduler plugins; they do not guarantee a specific node.

### Supported expression operators

| Operator | Meaning |
|---|---|
| `In` | Label value belongs to listed values |
| `NotIn` | Value is outside the list, or the key is absent |
| `Exists` | Label key is present |
| `DoesNotExist` | Label key is absent |
| `Gt` / `Lt` | Compare an integer-valued label with a single integer string in `values` |

To require a known environment other than `dev`, combine `Exists` and `NotIn` on the same key in the same term. Omit `values` for `Exists` and `DoesNotExist`. Preferred weights range from 1 to 100. A weight of 100 is neither a percentage nor a placement guarantee.

### IgnoredDuringExecution

Required node affinity is enforced when scheduling. With `IgnoredDuringExecution`, removing the matching node label later does **not** automatically evict an already-running Pod. It affects future placement and replacements.

## 6. Pod affinity and anti-affinity

Pod affinity/anti-affinity evaluate labels of **other Pods** within a topology domain. A topology domain is defined by a label key on nodes, such as `kubernetes.io/hostname` or `topology.kubernetes.io/zone`.

### Prefer colocation with an existing backend

```yaml
affinity:
  podAffinity:
    preferredDuringSchedulingIgnoredDuringExecution:
      - weight: 100
        podAffinityTerm:
          labelSelector:
            matchLabels:
              app: backend
          topologyKey: kubernetes.io/hostname
```

This favors nodes hosting a matching backend Pod. It does not require colocation.

### Require separation between replicas

```yaml
affinity:
  podAntiAffinity:
    requiredDuringSchedulingIgnoredDuringExecution:
      - labelSelector:
          matchLabels:
            app: critical-api
        topologyKey: kubernetes.io/hostname
```

With this rule on every replica and consistent hostname labels, a second matching replica cannot use an occupied hostname. A third replica on two eligible hostnames remains Pending. Check that every candidate has the topology label. Missing labels can undermine the intended separation. The optional LimitPodHardAntiAffinityTopology admission plugin restricts required Pod anti-affinity to `kubernetes.io/hostname` when enabled.

### Namespace scope

Pod affinity terms can use `namespaces` and `namespaceSelector`. If neither is specified, matching is limited to the incoming Pod's namespace. Cross-namespace affinity needs explicit review because another team's Pod labels can influence placement. An explicit `namespaceSelector: {}` matches all namespaces. If both fields are present, Kubernetes combines the explicitly listed namespaces with those selected by namespace labels using a union. The term’s `labelSelector` then matches Pods in that scope.

### Self-affinity bootstrap and deadlocks

Required Pod affinity can create bootstrap problems when no matching Pod exists. For the first member of a self-affine group, the scheduler can allow placement when no existing Pod matches the namespace and selector, the incoming Pod matches its own terms, and the node satisfies the required topology and other checks. This exception does not resolve a cycle where service A needs B and B needs A. Prefer a soft rule unless colocation is genuinely mandatory.

## 7. Topology spread versus Pod anti-affinity

Pod anti-affinity is useful for strict separation. `topologySpreadConstraints` offer more explicit control over balancing across zones or nodes, including skew and behavior when constraints cannot be met. For example, three replicas on two eligible hostnames can split 2 and 1 under a spread rule with `maxSkew: 1`. Required hostname anti-affinity permits only 1 and 1 for this matching group. See [Chapter 023](023-taints-tolerations-and-topology-spread.md).

**Production decision:** Use hard anti-affinity only when violating the placement rule is worse than leaving a Pod Pending. For many APIs, preferred anti-affinity plus topology spread is more resilient under node failures or reduced capacity.

## 8. Production use cases

| Workload | Example placement | Caution |
|---|---|---|
| Stateless API | Preferred anti-affinity across nodes | Preserve availability during node maintenance |
| Kafka brokers | Required separation by hostname/zone when capacity allows | Coordinate with broker rack awareness and replication |
| MongoDB replica set | Spread voting members across failure domains | Operator and quorum semantics take precedence |
| Elasticsearch data nodes | Separate shard copies and nodes across zones | Shard allocation awareness must align with Kubernetes |
| GPU inference | Required node affinity to GPU pool | Also request GPU resources and match driver/runtime |
| Monitoring agents | DaemonSet with eligibility rules | Avoid blind toleration of all taints |
| Low-priority batch | Prefer lower-cost pool | May need explicit capacity and priority policies |

Do not relax hard placement constraints for databases without reviewing data replication, storage topology and quorum.

## 9. Lab prerequisites and safety

Use PowerShell on Windows with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session throughout the exercise. Keep the working folder private and outside Git. Use a disposable three-node cluster with access to `busybox:1.36.1` and `nginx:stable`. Record resolved image IDs because tags may change. Use PowerShell 7.3+ for native argument passing.

```powershell
docker context show
docker version
kind version
kubectl version --client
```

Run one block at a time and stop on unexpected errors.

```powershell
# Use a fresh PowerShell session. Close it after cleanup to drop the provider setting.
if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Use a local Docker context without environment overrides' }
$env:KIND_EXPERIMENTAL_PROVIDER = 'docker'
$labEndpoint = docker context inspect --format '{{.Endpoints.docker.Host}}'
if ($LASTEXITCODE -ne 0 -or !$labEndpoint -or $labEndpoint -notmatch '^(npipe:////[.]/pipe/|unix:///)') {
    throw 'Check the local Docker Desktop pipe or Unix socket before creating lab resources'
}
$labEndpoint
if ((Read-Host 'Verify the displayed endpoint belongs to your local Docker Desktop. Type LOCAL to continue') -cne 'LOCAL') {
    throw 'Local engine not confirmed'
}
$engine = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine) { throw 'Check Docker context' }
$existing = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch022') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch022 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
  - role: worker
  - role: worker
'@ | Set-Content -Encoding ascii .\kind-config.yaml
kind create cluster --name k8s-admin-ch022 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch022-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch022Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch022 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch022Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch022Kubectl get nodes -o wide
Invoke-Ch022Kubectl version
$clusterUid = Invoke-Ch022Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch022`, one control plane and two workers. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$expected = @('k8s-admin-ch022-control-plane','k8s-admin-ch022-worker','k8s-admin-ch022-worker2')
$inventory = Invoke-Ch022Kubectl get nodes -o json | ConvertFrom-Json
if (Compare-Object $expected $inventory.items.metadata.name) { throw 'Unexpected nodes' }
$workerNodes = @($inventory.items | Where-Object {
    !$_.metadata.labels.PSObject.Properties['node-role.kubernetes.io/control-plane']
} | Sort-Object { $_.metadata.name })
$workers = @($workerNodes | ForEach-Object { $_.metadata.name })
if ($workers.Count -ne 2) { throw 'Expected two workers' }
$hostLabels = @($workerNodes | ForEach-Object { $_.metadata.labels.'kubernetes.io/hostname' } | Where-Object { $_ } | Sort-Object -Unique)
if ($hostLabels.Count -ne 2) { throw 'Expected two distinct hostname domains' }
foreach ($node in $inventory.items) {
    if ($node.metadata.labels.PSObject.Properties['workload.example.com/pool'] -or
        $node.metadata.labels.PSObject.Properties['workload.example.com/cost']) { throw 'Existing placement labels' }
}
Invoke-Ch022Kubectl create namespace ch022
$nsUid = Invoke-Ch022Kubectl get namespace ch022 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing namespace UID' }
Invoke-Ch022Kubectl label node $workers[0] workload.example.com/pool=general workload.example.com/cost=low
Invoke-Ch022Kubectl label node $workers[1] workload.example.com/pool=compute workload.example.com/cost=high
Invoke-Ch022Kubectl get nodes -L 'workload.example.com/pool,workload.example.com/cost,kubernetes.io/hostname'
$workers
```

### How to collect evidence

Keep the UTC time, Pod UID, scheduler, node name, PodScheduled condition and matching event for each exercise. These helpers wait for the expected reason so an unrelated Pending state cannot pass. Event wording and retention vary. If a check times out, inspect the full event and mark the result unverified until the cause is established.

```powershell
function Get-Ch022Pod {
    param([string]$Name)
    Invoke-Ch022Kubectl -n ch022 get pod $Name -o json | ConvertFrom-Json
}
function Assert-Ch022BlockedPod {
    param([string]$Name, [string]$ExpectedUid)
    $live = Get-Ch022Pod $Name
    if (!$ExpectedUid -or $live.metadata.uid -cne $ExpectedUid -or $live.metadata.deletionTimestamp -or
        $live.spec.nodeName -or $live.status.phase -ne 'Pending') { throw 'Target changed. Repeat diagnosis.' }
}
function Wait-Ch022Blocked {
    param([string]$Name,[string]$Pattern)
    $observedUid = $null
    $deadline = (Get-Date).AddSeconds(120)
    do {
        $p = Get-Ch022Pod $Name
        if ($p.spec.nodeName) { throw "Unexpected placement of $Name" }
        $uid = $p.metadata.uid
        if (!$uid -or $p.metadata.deletionTimestamp -or ($observedUid -and $uid -cne $observedUid)) {
            throw "Missing, deleting or replaced Pod $Name"
        }
        $observedUid = $uid
        $condition = $p.status.conditions | Where-Object type -eq PodScheduled
        $events = Invoke-Ch022Kubectl -n ch022 get events --field-selector "involvedObject.uid=$uid" -o json | ConvertFrom-Json
        $reason = $events.items | Where-Object { $_.involvedObject.uid -ceq $uid -and $_.reason -eq 'FailedScheduling' -and $_.message -match $Pattern }
        if ($p.status.phase -eq 'Pending' -and $condition.status -eq 'False' -and
            $condition.reason -eq 'Unschedulable' -and $condition.message -match $Pattern -and $reason) {
            $reason | Format-Table reason,message -Wrap | Out-Host
            return $uid
        }
        Start-Sleep 2
    } while ((Get-Date) -lt $deadline)
    throw "Inspect conditions and events for $Name"
}
```

Require the current PodScheduled message and a FailedScheduling event for the same UID to agree on the cause. If they disagree, inspect both records and leave the result open. A preflight read cannot make a later name-based delete atomic. Stop on concurrent changes.

## 10. Lab A — nodeSelector successful placement

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: selector-ok
  namespace: ch022
  labels:
    role: backend
spec:
  nodeSelector:
    workload.example.com/pool: general
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 20m
          memory: 16Mi
'@ | Set-Content -Encoding ascii .\selector-ok.yaml

Invoke-Ch022Kubectl apply --dry-run=server -f .\selector-ok.yaml
Invoke-Ch022Kubectl apply -f .\selector-ok.yaml
Invoke-Ch022Kubectl -n ch022 wait --for=condition=Ready pod/selector-ok --timeout=180s
$anchor = Get-Ch022Pod selector-ok
if (!$anchor.metadata.uid -or $anchor.spec.nodeName -ne $workers[0]) { throw 'Check the general pool' }
$anchor.metadata.uid, $anchor.spec.nodeName
```

**Expected:** Pod runs on `$workers[0]`. Record its assigned node and UID.

## 11. Lab B — Diagnose and recover an impossible selector

```powershell
(Get-Content .\selector-ok.yaml -Raw).Replace('selector-ok','selector-blocked').Replace('role: backend','role: test').Replace('pool: general','pool: nonexistent') | Set-Content -Encoding ascii .\selector-blocked.yaml
Invoke-Ch022Kubectl apply -f .\selector-blocked.yaml
$blockedUid = Wait-Ch022Blocked selector-blocked 'affinity|selector'
Invoke-Ch022Kubectl -n ch022 describe pod selector-blocked
Invoke-Ch022Kubectl -n ch022 get pod selector-blocked -o wide
```

**Expected:** Pending, empty nodeName, and FailedScheduling due to label mismatch.

For recovery, fix the **Pod template** rather than weakening production node labels. A standalone Pod's node selector cannot generally be changed in place:

```powershell
(Get-Content .\selector-blocked.yaml -Raw).Replace('pool: nonexistent','pool: compute') | Set-Content -Encoding ascii .\selector-fixed.yaml
$fix = Invoke-Ch022Kubectl create --dry-run=client -f .\selector-fixed.yaml -o json | ConvertFrom-Json
if ($fix.metadata.name -ne 'selector-blocked' -or $fix.spec.nodeSelector.'workload.example.com/pool' -ne 'compute') { throw 'Review corrected manifest' }
Assert-Ch022BlockedPod selector-blocked $blockedUid
Invoke-Ch022Kubectl -n ch022 delete pod selector-blocked --timeout=120s
Invoke-Ch022Kubectl apply --dry-run=server -f .\selector-fixed.yaml
Invoke-Ch022Kubectl apply -f .\selector-fixed.yaml
Invoke-Ch022Kubectl -n ch022 wait --for=condition=Ready pod/selector-blocked --timeout=180s
$fixed = Get-Ch022Pod selector-blocked
if ($fixed.metadata.uid -eq $blockedUid -or $fixed.spec.nodeName -ne $workers[1]) { throw 'Inspect replacement and placement' }
Invoke-Ch022Kubectl -n ch022 get pod selector-blocked -o wide
```

**Expected:** Pod schedules on `$workers[1]`.

## 12. Lab C — Required node affinity with OR and AND

Predict the result before applying the manifest. A `general` worker with high cost would fail both terms. A `compute` worker qualifies regardless of cost. The lab workers satisfy different terms, so a single scheduling decision cannot demonstrate both branches.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: required-node
  namespace: ch022
spec:
  affinity:
    nodeAffinity:
      requiredDuringSchedulingIgnoredDuringExecution:
        nodeSelectorTerms:
          - matchExpressions:
              - key: workload.example.com/pool
                operator: In
                values: ["general"]
              - key: workload.example.com/cost
                operator: In
                values: ["low"]
          - matchExpressions:
              - key: workload.example.com/pool
                operator: In
                values: ["compute"]
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 20m
          memory: 16Mi
'@ | Set-Content -Encoding ascii .\required-node.yaml

Invoke-Ch022Kubectl apply -f .\required-node.yaml
Invoke-Ch022Kubectl -n ch022 wait --for=condition=Ready pod/required-node --timeout=180s
$required = Get-Ch022Pod required-node
if ($required.spec.nodeName -notin $workers) { throw 'Review required terms' }
Invoke-Ch022Kubectl -n ch022 get pod required-node -o wide
```

**Expected:** either worker is valid: `general AND low` OR `compute`. The selected node is not deterministic.

## 13. Lab D — Preferred affinity is not a hard guarantee

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: preferred-node
  namespace: ch022
spec:
  affinity:
    nodeAffinity:
      preferredDuringSchedulingIgnoredDuringExecution:
        - weight: 100
          preference:
            matchExpressions:
              - key: workload.example.com/pool
                operator: In
                values: ["nonexistent"]
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 20m
          memory: 16Mi
'@ | Set-Content -Encoding ascii .\preferred-node.yaml

Invoke-Ch022Kubectl apply -f .\preferred-node.yaml
Invoke-Ch022Kubectl -n ch022 wait --for=condition=Ready pod/preferred-node --timeout=180s
$preferred = Get-Ch022Pod preferred-node
$chosen = Invoke-Ch022Kubectl get node $preferred.spec.nodeName -o json | ConvertFrom-Json
if ($chosen.metadata.labels.'workload.example.com/pool' -eq 'nonexistent') { throw 'Preference unexpectedly matched' }
Invoke-Ch022Kubectl -n ch022 get pod preferred-node -o wide
```

**Expected:** Pod schedules even though no node matches its preferred pool. This is the central difference between a preference and a requirement.

## 14. Lab E — Required Pod anti-affinity and capacity limits

Create a Deployment with two replicas that must occupy different worker hostnames. Constrain it to the two worker pools to avoid using the control plane:

```powershell
@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: separated
  namespace: ch022
spec:
  replicas: 2
  selector:
    matchLabels:
      app: separated
  template:
    metadata:
      labels:
        app: separated
    spec:
      affinity:
        nodeAffinity:
          requiredDuringSchedulingIgnoredDuringExecution:
            nodeSelectorTerms:
              - matchExpressions:
                  - key: workload.example.com/pool
                    operator: In
                    values: ["general", "compute"]
        podAntiAffinity:
          requiredDuringSchedulingIgnoredDuringExecution:
            - labelSelector:
                matchLabels:
                  app: separated
              topologyKey: kubernetes.io/hostname
      containers:
        - name: app
          image: nginx:stable
          readinessProbe:
            httpGet: {path: /, port: 80}
            periodSeconds: 3
          resources:
            requests:
              cpu: 25m
              memory: 32Mi
'@ | Set-Content -Encoding ascii .\separated.yaml

Invoke-Ch022Kubectl apply -f .\separated.yaml
Invoke-Ch022Kubectl -n ch022 rollout status deployment/separated --timeout=180s
function Test-Ch022Spread {
    $list = Invoke-Ch022Kubectl -n ch022 get pods -l app=separated -o json | ConvertFrom-Json
    $ready = @($list.items | Where-Object {
        !$_.metadata.deletionTimestamp -and ($_.status.conditions | Where-Object {
            $_.type -eq 'Ready' -and $_.status -eq 'True'
        })
    })
    if ($ready.Count -ne 2 -or (Compare-Object $workers $ready.spec.nodeName)) {
        throw 'Expected a Ready replica on each worker'
    }
    $ready | Select-Object @{n='Pod';e={$_.metadata.name}},@{n='Node';e={$_.spec.nodeName}}
}
Test-Ch022Spread
```

**Expected:** two Ready Pods, one on each worker.

Now request a third replica:

```powershell
Invoke-Ch022Kubectl -n ch022 scale deployment/separated --replicas=3
$deadline = (Get-Date).AddSeconds(120)
do {
    $list = Invoke-Ch022Kubectl -n ch022 get pods -l app=separated -o json | ConvertFrom-Json
    $waiting = @($list.items | Where-Object { !$_.spec.nodeName -and !$_.metadata.deletionTimestamp })
    if ($waiting.Count -eq 1) { break }
    if ((Get-Date) -ge $deadline) { throw 'Inspect Deployment and ReplicaSet events before scaling back' }
    Start-Sleep 2
} while ($true)
$thirdUid = Wait-Ch022Blocked $waiting[0].metadata.name 'anti[- ]?affinity'
$thirdUid
Test-Ch022Spread
Invoke-Ch022Kubectl -n ch022 get deployment separated
Invoke-Ch022Kubectl -n ch022 get pods -l app=separated -o wide
Invoke-Ch022Kubectl -n ch022 get events --sort-by=.metadata.creationTimestamp
```

**Expected:** only two Pods can be placed; third remains Pending due to hard anti-affinity. Do not wait for `rollout status` to succeed while the third replica is impossible.

Restore the feasible count:

```powershell
Invoke-Ch022Kubectl -n ch022 scale deployment/separated --replicas=2
Invoke-Ch022Kubectl -n ch022 rollout status deployment/separated --timeout=180s
Test-Ch022Spread
```

**Expected:** 2/2 Ready. Save the failed scheduling event before scaling down. If the negative check times out, collect diagnostics and restore the two-replica target before continuing.

**Rollout planning.** Even two replicas can stall during a template update. With `maxUnavailable: 0` and `maxSurge: 1`, the old replicas occupy both domains. The new Pod cannot join either. Check whether another eligible domain is available or whether the service can safely tolerate a temporary reduction in availability.

## 15. Lab F — Preferred Pod colocation

Both workers already host `separated` Pods. Selecting that label would give the same preference to both workers. Instead, target the single `role=backend` Pod from Lab A. It is a placement marker running BusyBox. The helper has two eligible worker pools and one preferred hostname.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: helper
  namespace: ch022
spec:
  affinity:
    nodeAffinity:
      requiredDuringSchedulingIgnoredDuringExecution:
        nodeSelectorTerms:
          - matchExpressions:
              - key: workload.example.com/pool
                operator: In
                values: ["general", "compute"]
    podAffinity:
      preferredDuringSchedulingIgnoredDuringExecution:
        - weight: 100
          podAffinityTerm:
            labelSelector:
              matchLabels:
                role: backend
            topologyKey: kubernetes.io/hostname
  containers:
    - name: helper
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 20m
          memory: 16Mi
'@ | Set-Content -Encoding ascii .\helper.yaml

$peers = Invoke-Ch022Kubectl -n ch022 get pods -l role=backend -o json | ConvertFrom-Json
if ($peers.items.Count -ne 1 -or $peers.items[0].metadata.uid -ne $anchor.metadata.uid) { throw 'Check backend label scope' }
Invoke-Ch022Kubectl apply -f .\helper.yaml
Invoke-Ch022Kubectl -n ch022 wait --for=condition=Ready pod/helper --timeout=180s
$helper = Get-Ch022Pod helper
if ($helper.spec.nodeName -notin $workers) { throw 'Check helper eligibility' }
Write-Output "Preferred=$($anchor.spec.nodeName) Actual=$($helper.spec.nodeName)"
Invoke-Ch022Kubectl -n ch022 get pods -o wide
```

**Expected:** helper becomes Ready. Record whether it colocated. Either worker satisfies the hard rule. A matching placement alone cannot establish which scoring plugin decided the result.

## 16. Lab G — IgnoredDuringExecution and label changes

This exercise tests scheduling-time behavior with `nodeSelector`. The same principle applies to required node affinity with `IgnoredDuringExecution`. Temporarily removing the pool label also reduces the eligible capacity for replacement replicas in Lab E. Do not restart or scale workloads during this test.

```powershell
$oldNode = Invoke-Ch022Kubectl -n ch022 get pod selector-ok -o jsonpath='{.spec.nodeName}'
$oldUid = Invoke-Ch022Kubectl -n ch022 get pod selector-ok -o jsonpath='{.metadata.uid}'
$general = Invoke-Ch022Kubectl get node $workers[0] -o json | ConvertFrom-Json -ErrorAction Stop
if (!$general.metadata.resourceVersion -or $general.metadata.uid -ne $workerNodes[0].metadata.uid -or
    $general.metadata.labels.'workload.example.com/pool' -cne 'general') { throw 'Inspect worker identity and pool label' }
Invoke-Ch022Kubectl label node $workers[0] workload.example.com/pool- "--resource-version=$($general.metadata.resourceVersion)"
Invoke-Ch022Kubectl -n ch022 get pod selector-ok -o wide
Write-Output "Original node=$oldNode UID=$oldUid"
```

**Expected:** existing Pod normally continues running despite node label removal; the label requirement is evaluated when scheduling, not continuously evicting the Pod.

Now create a **new** Pod with the same selector but a different name:

```powershell
(Get-Content .\selector-ok.yaml -Raw).Replace('selector-ok','selector-after-label-change') | Set-Content -Encoding ascii .\selector-after.yaml
Invoke-Ch022Kubectl apply -f .\selector-after.yaml
$heldUid = Wait-Ch022Blocked selector-after-label-change 'affinity|selector'
$existingPod = Get-Ch022Pod selector-ok
if ($existingPod.metadata.uid -ne $oldUid -or $existingPod.spec.nodeName -ne $oldNode -or
    !($existingPod.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' })) {
    throw 'Inspect original Pod and restore lab label'
}
Invoke-Ch022Kubectl -n ch022 describe pod selector-after-label-change
```

**Expected:** new Pod Pending because no node has `pool=general`. This illustrates scheduling-time enforcement. Restore the disposable label and verify:

```powershell
Invoke-Ch022Kubectl label node $workers[0] workload.example.com/pool=general
Invoke-Ch022Kubectl -n ch022 wait --for=condition=Ready pod/selector-after-label-change --timeout=180s
$released = Get-Ch022Pod selector-after-label-change
if ($released.metadata.uid -ne $heldUid -or $released.spec.nodeName -ne $workers[0]) { throw 'Check recovered binding' }
```

**Expected:** the formerly blocked Pod becomes Ready with the same UID. If the negative check fails, restore the training label before proceeding.

## 17. Troubleshooting decision matrix

| Symptom | Evidence | Interpretation | Safe response |
|---|---|---|---|
| `0/N nodes available` selector mismatch | Pod events, node labels | Hard node rule unsatisfied | Correct Pod template or approved node labels |
| Required affinity mismatch | `describe pod` | No feasible node expression match | Review AND/OR terms and pool availability |
| Third replica Pending | Pod anti-affinity event | Too few topology domains | Add eligible nodes or review availability policy |
| Unexpected node choice | Node affinity is preferred | Scheduler uses other scoring inputs | Verify hard requirements and scoring assumptions |
| Running Pod remains after label removal | Pod UID and node | Scheduling-time rule | Expected under IgnoredDuringExecution |
| Colocation never occurs | Pod labels, topologyKey, namespaces | No matching peer or domain | Fix labels/scope or use preference |
| Stateful Pod stuck | PVC, volume topology, anti-affinity | Combined placement constraints | Review storage/quorum before relaxing |
| Node label drift | Audit/change records | Manual changes or node replacement | Use declarative node-pool governance |

### Diagnostic commands

```powershell
Invoke-Ch022Kubectl -n ch022 get pods -o wide
Invoke-Ch022Kubectl -n ch022 get events --sort-by=.metadata.creationTimestamp
Invoke-Ch022Kubectl -n ch022 describe deployment separated
Invoke-Ch022Kubectl -n ch022 describe pod selector-after-label-change
Invoke-Ch022Kubectl get nodes --show-labels
Invoke-Ch022Kubectl describe nodes
```

Capture timestamps, Pod UIDs, placement expressions, node labels, events and final Ready state. Redact sensitive metadata.

## 18. SRE/DBRE operational runbook

1. **Identify scope:** affected Deployment/StatefulSet, cluster, namespace, desired versus Ready replicas, SLO impact.
2. **Confirm scheduling state:** Pending Pods with empty `spec.nodeName` and FailedScheduling events.
3. **Extract constraints:** nodeSelector, required/preferred node affinity, Pod affinity/anti-affinity, topologyKey, namespace scope, taints, resources, PVC topology.
4. **Inspect supply:** eligible nodes, node labels, failure domains, allocatable capacity, storage and node health.
5. **Assess tradeoff:** whether hard separation is necessary for quorum, data safety or regulatory isolation.
6. **Remediate through source of truth:** correct erroneous rules, provision eligible capacity, or make reviewed label changes. Do not bypass controls during incidents without approval.
7. **Verify:** desired Pods scheduled, Ready, endpoints healthy, service error rate/latency stable, and failure-domain placement as intended.
8. **Prevent recurrence:** validate label contracts, node-pool changes, minimum eligible topology domains and admission tests before release.

### Production best practices

- Use stable, documented node-pool label contracts.
- Prefer soft rules for optimization; use hard rules only for true invariants.
- Validate replica count against the number of eligible topology domains.
- Use explicit topology labels and verify provider-specific zone exposure.
- Treat Pod affinity across namespaces as a cross-team dependency.
- For stateful workloads, coordinate Kubernetes placement with storage, application replication and operator semantics.
- Alert on unschedulable Pod age and repeated FailedScheduling events.
- Review placement after autoscaler node replacement and upgrades.

## 19. Cleanup and rollback

Save the evidence before cleanup. Verify the local engine, three nodes and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch022)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 3 -or (Compare-Object $expected $nodes)) {
    throw 'Unexpected cluster membership'
}
Invoke-Ch022Kubectl get nodes
$currentUid = Invoke-Ch022Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
$currentNs = Invoke-Ch022Kubectl get namespace ch022 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace identity changed' }
Invoke-Ch022Kubectl get pods -A
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch022-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
Invoke-Ch022Kubectl delete namespace ch022 --timeout=180s
# On a version conflict, refresh the worker and recheck its labels before retrying that worker only.
foreach ($worker in $workers) {
    $currentNode = Invoke-Ch022Kubectl get node $worker -o json | ConvertFrom-Json
    $original = $workerNodes | Where-Object { $_.metadata.name -eq $worker }
    if ($currentNode.metadata.uid -ne $original.metadata.uid) { throw 'Node identity changed' }
    $expectedPool = if ($worker -eq $workers[0]) { 'general' } else { 'compute' }
    $expectedCost = if ($worker -eq $workers[0]) { 'low' } else { 'high' }
    $labels = $currentNode.metadata.labels
    $remove = @()
    foreach ($key in 'workload.example.com/pool','workload.example.com/cost') {
        if (!$labels.PSObject.Properties[$key]) { continue }
        $expectedValue = if ($key -eq 'workload.example.com/pool') { $expectedPool } else { $expectedCost }
        if ($labels.$key -cne $expectedValue) { throw 'Worker label changed. Inspect before cleanup.' }
        $remove += "$key-"
    }
    if ($remove.Count) {
        if (!$currentNode.metadata.resourceVersion) { throw 'Missing worker version' }
        Invoke-Ch022Kubectl label node $worker @remove "--resource-version=$($currentNode.metadata.resourceVersion)"
    }
}
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch022-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch022 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch022') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 20. Acceptance checklist

- [ ] Three-node kind cluster created; exact context confirmed.
- [ ] Two workers labeled with distinct pool and cost attributes.
- [ ] nodeSelector Pod scheduled to the intended worker.
- [ ] Impossible nodeSelector reproduced and corrected.
- [ ] Predicted eligible nodes for both required terms and verified the selected node.
- [ ] Unmatched preferred node affinity did not block scheduling.
- [ ] Two replicas separated across worker hostnames by required anti-affinity.
- [ ] Third replica remained Pending due to topology constraint.
- [ ] Preferred Pod colocation tested without assuming deterministic placement.
- [ ] Running Pod survived node label removal; new Pod was blocked.
- [ ] Sanitized scheduling events and recovery evidence collected.
- [ ] Temporary node labels, namespace and cluster removed.

### Acceptance report

Record cluster and client versions, UTC timestamps and sanitized evidence. Mark each row Pass, Fail, Blocked or Not Run. A failed admission request cannot count as a scheduler rejection.

| Lab | Required observation | Result and evidence |
|---|---|---|
| A | General worker and Pod UID | |
| B | FailedScheduling followed by a new UID on compute | |
| C | Selected node and matching required term | |
| D | Ready Pod despite the absent preference | |
| E | Two distinct hostnames, third Pod rejection and recovery | |
| F | Single target UID, preferred and actual placement | |
| G | Original UID stays Ready, blocked UID binds after restoration | |
| Cleanup | Node labels, namespace and cluster removed | |

## 21. Knowledge check

1. How does nodeSelector differ from node affinity?
2. How are matchExpressions combined within and across nodeSelectorTerms?
3. Why can a preferred rule select a nonpreferred node?
4. How does Pod anti-affinity differ from node affinity?
5. Why might three replicas with required hostname anti-affinity leave one Pending on two nodes?
6. What happens to a running Pod when a required node label is removed?
7. What are the risks of using untrusted node labels for security isolation?
8. Why do namespaceSelector and topologyKey matter in Pod affinity?
9. When should a database operator's placement policy override a generic affinity example?
10. What operational evidence proves a placement incident has been resolved?

### Answer key

1. A node selector requires exact matches for every entry. Affinity adds set expressions, alternatives and weighted preferences.
2. Expressions in one term all have to match. Any one complete required term can satisfy the node affinity rule.
3. A preferred node may fail another filter or receive a lower total score across plugins.
4. Pod anti-affinity checks for matching peers in a topology domain. Node affinity evaluates node attributes directly.
5. Two eligible hostnames provide two slots for this group. A third replica must wait even if CPU and memory are available.
6. The placement rule alone does not evict the running Pod. A replacement must satisfy the labels present when it is scheduled.
7. A writer able to forge a compliance label could attract sensitive workloads. Restrict label writers and enforce approved placement rules.
8. Namespace scope determines which peers count. The topology key determines whether sharing a hostname, zone or other domain matters.
9. Follow the operator’s supported design whenever voting membership, replication, volume locality or failure recovery depends on placement.
10. Check the intended Pod UIDs and nodes, readiness, restored replica count, eligible failure domains and the affected service’s request and latency measurements.

## 22. Status and next chapter

### Primary references

- [Assigning Pods to nodes](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/)
- [Labels and selector semantics](https://kubernetes.io/docs/concepts/overview/working-with-objects/labels/)
- [NodeRestriction and hard anti-affinity admission](https://kubernetes.io/docs/reference/access-authn-authz/admission-controllers/)
- [Pod topology spread constraints](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/)
- [Deployment rollout strategy](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Taints, tolerations and dedicated nodes](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/)
- [Pod API and namespace selection](https://kubernetes.io/docs/reference/kubernetes-api/core/pod-v1/)

### Validation status

**Draft.** All seven labs and cleanup require observed runtime evidence. These exercises do not establish production isolation or multi-zone resilience.

---

[← Previous · 021](021-kubernetes-scheduler-internals.md) · [Chapter index](../README.md) · [Next · Chapter 023 — Taints, Tolerations and Topology Spread →](023-taints-tolerations-and-topology-spread.md)
