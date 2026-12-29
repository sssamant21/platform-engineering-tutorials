# Chapter 023 — Taints, Tolerations and Topology Spread

**Track:** Kubernetes Administration · **Part 05:** Scheduling and Resource Management · **Status:** Draft — first content review complete, runtime acceptance pending

## 1. Scenario and learning outcomes

Your platform team operates general-purpose, batch and critical-service node pools across multiple failure domains. A rollout leaves Pods Pending because of untolerated taints, while another service places too many replicas on the same node. You need to restore scheduling without weakening isolation or increasing failure blast radius.

By the end of this chapter, you will:

1. Explain the three taint effects: `NoSchedule`, `PreferNoSchedule`, and `NoExecute`.
2. Distinguish taints (node repulsion) from tolerations (permission) and affinity (placement).
3. Use `Equal` and `Exists` toleration operators and `tolerationSeconds` safely.
4. Explain default node-condition taints and their operational consequences.
5. Configure topology spread constraints with `maxSkew`, `topologyKey`, `whenUnsatisfiable`, and eligibility controls.
6. Diagnose hard topology-spread failures, zone/node skew, and capacity constraints.
7. Complete seven reproducible labs on a disposable multi-node kind cluster and capture incident evidence.

## 2. Mental model

Ask three questions before changing a node.

| Question | Evidence | Example |
|---|---|---|
| Which nodes can host this Pod? | Hard filters, including requests, storage, selectors and untolerated hard taints | A worker has enough CPU but rejects the Pod because of a dedicated-pool taint. |
| Which domains contribute to the spread calculation? | Topology labels, inclusion policies and matching Pods in the same namespace | A tainted worker can still contribute an empty domain to the calculation. |
| Which feasible node is preferred? | Scores from spread, affinity and other plugins | A soft taint lowers preference but the only feasible worker can still win. |

After binding, the kubelet starts the workload. Adding a hard scheduling rule later does not automatically move existing Pods. A `NoExecute` taint can instead trigger eviction.

Taints and tolerations are **not** a node selector. A Pod tolerating a taint can still be placed on another eligible node unless required node affinity or a selector constrains it. Tolerations also do not override CPU/memory, storage, or required affinity constraints.

## 3. Taints: node-level repulsion

Read sections 3–8 as examples. Run commands only in the isolated cluster starting in section 10. A taint has a key, optional value and effect, for example `workload.example.com/dedicated=analytics:NoSchedule`. A trailing minus sign in the kubectl taint argument requests removal. Removal by key alone affects every effect for that key. Specifying an effect narrows the match, but including the value does not protect a changed value. Verify the current entry and ownership before removal. Use the specific training key and effect.

| Effect | New Pod scheduling | Already-running Pods | Operational use |
|---|---|---|---|
| `NoSchedule` | Rejects Pods without matching toleration | Does not evict them by itself | Dedicated or restricted node pools |
| `PreferNoSchedule` | Scheduler attempts to avoid node | Does not evict them by itself | Soft preference for keeping capacity free |
| `NoExecute` | Rejects Pods without matching toleration | Evicts Pods without matching toleration; finite toleration may delay eviction | Node condition or planned isolation |

Taint-based eviction is subject to controller behavior and cluster configuration; do not assume instantaneous termination.

## 4. Toleration anatomy

```yaml
tolerations:
  - key: workload.example.com/dedicated
    operator: Equal
    value: analytics
    effect: NoSchedule
  - key: node.kubernetes.io/not-ready
    operator: Exists
    effect: NoExecute
    tolerationSeconds: 30
```

- `Equal` matches key, value, and optionally effect.
- `Exists` matches the key regardless of value. Leave `value` empty. Omitting key with `Exists` can match all keys and should be reviewed carefully.
- An omitted `effect` can match any effect for the specified key/operator.
- `tolerationSeconds` applies to `NoExecute` and controls how long a Pod may remain bound after the matching taint appears. It does not delay initial scheduling.
- Multiple taints are evaluated together. A Pod must tolerate every relevant hard taint to remain eligible.

Kubernetes also documents alpha numeric `Gt` and `Lt` comparisons since v1.35 under `TaintTolerationComparisonOperators`, disabled by default. The examples use standard operators.

### Security caution

A broad toleration such as `operator: Exists` without a key can let a Pod be considered for nodes intended for special workloads. Restrict tolerations to known keys/effects and combine with explicit node placement when necessary.

## 5. Node-condition taints

Kubernetes uses taints to represent some node conditions. Common examples include:

- `node.kubernetes.io/not-ready`
- `node.kubernetes.io/unreachable`
- `node.kubernetes.io/memory-pressure`
- `node.kubernetes.io/disk-pressure`
- `node.kubernetes.io/pid-pressure`
- `node.kubernetes.io/unschedulable`

`unschedulable` reflects a cordon. The default admission configuration typically adds 300-second `NoExecute` tolerations for `not-ready` and `unreachable` unless explicitly specified. DaemonSet Pods normally tolerate those two taints indefinitely. Inspect the admitted Pod before predicting eviction. A custom maintenance taint is separate from those built-in keys.

**Do not remove a node-condition taint to conceal an unhealthy node.** Diagnose node pressure, kubelet connectivity, disk usage and runtime health first.

## 6. Topology spread constraints

Topology spread lets you distribute matching Pods across domains such as hostnames and availability zones.

```yaml
topologySpreadConstraints:
  - maxSkew: 1
    topologyKey: kubernetes.io/hostname
    whenUnsatisfiable: DoNotSchedule
    labelSelector:
      matchLabels:
        app: api
```

A topology domain groups nodes with the same value for the specified `topologyKey`. With `DoNotSchedule`, the scheduler tests the candidate domain’s projected matching count against the global minimum plus `maxSkew`. This test does not rebalance existing Pods. With `ScheduleAnyway`, skew influences scoring.

Count matching Pods in the incoming Pod’s namespace. For the hard constraints here, nodes missing a required topology key cannot host the incoming Pod and their Pods do not count toward skew. A counted domain can still lack capacity.

### Key fields

| Field | Meaning | Notes |
|---|---|---|
| `maxSkew` | Allowed skew relative to the global minimum | Must be positive; behavior depends on policy |
| `topologyKey` | Node label defining domains | All intended nodes should have the label |
| `whenUnsatisfiable` | `DoNotSchedule` or `ScheduleAnyway` | Hard filtering versus soft scoring |
| `labelSelector` | Which existing Pods count | Use the workload’s own Pod labels so incoming replicas count themselves |
| `matchLabelKeys` | Additional keys from incoming Pod labels | Useful for revision-aware spread on supported versions |
| `minDomains` | Minimum eligible domains for skew calculation | Only valid with `DoNotSchedule`. Defaults to 1 |
| `nodeAffinityPolicy` | Include only nodes satisfying required node affinity and node selector with `Honor` | Defaults to `Honor` |
| `nodeTaintsPolicy` | With `Honor`, exclude nodes with untolerated hard taints from the calculation | Defaults to `Ignore` |

### DoNotSchedule versus ScheduleAnyway

- `DoNotSchedule`: a candidate placement violating maxSkew is rejected. Pods may remain Pending.
- `ScheduleAnyway`: scheduler prefers nodes that reduce skew but does not make maxSkew a hard admission limit.

With `ScheduleAnyway`, skew is a scoring preference, not a strict invariant. The actual node choice also depends on other scoring plugins and node feasibility.

### Multiple constraints

Multiple topology spread constraints are combined; a candidate node must satisfy all hard constraints. For example, spreading by both `zone` and `hostname` can provide zone-level and node-level balance but may reduce placement options.

## 7. How skew is calculated

For `DoNotSchedule`, start with the smallest matching Pod count across eligible domains **before** placing the new Pod. If fewer domains qualify than `minDomains`, use zero instead. Subtract this global minimum from the candidate domain's count after adding the incoming matching Pod. The result must be at most `maxSkew`.

Consider three eligible hostname domains with matching Pod counts.

| Node/domain | Existing matching Pods | Candidate Pod makes count | Difference from global minimum (0) |
|---|---:|---:|---:|
| worker-a | 2 | 3 | 3 |
| worker-b | 1 | 2 | 2 |
| worker-c | 0 | 1 | 1 |

With `maxSkew: 1`, only worker-c is eligible for the new Pod in this simplified example. The global minimum depends on eligible domains, `minDomains`, and node affinity/taint eligibility policies; it is not always the count on the least-loaded physical node in the entire cluster.

### A tainted worker can change the answer

Suppose two workers each host one matching Pod. A third worker is empty and has an untolerated `NoSchedule` taint. All three match the pool selector and have distinct hostnames. Assume `maxSkew: 1` and a hard spread rule.

| Taint policy | Minimum domains | Counts used | Global minimum | Can a usable worker take Pod 3? |
|---|---:|---|---:|---|
| Ignore (default) | 1 | 1, 1, 0 | 0 | No. 2 − 0 = 2 |
| Honor | 1 | 1, 1 | 1 | Yes. 2 − 1 = 1 |
| Honor | 3 | 1, 1 | 0 | No. 2 − 0 = 2 |

Ignoring taints for counting never grants a toleration. A domain may also count despite a separate scheduling obstacle such as insufficient CPU. Spread constraints guide new placements. They do not continuously rebalance running Pods.

**Operational implication:** A node can have spare CPU yet reject a Pod because placing it there would violate a hard topology rule.

## 8. Combining taints, affinity and topology spread

Consider a critical service that must run only on `critical` pool nodes, tolerate that pool's dedicated taint, and spread across zones.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: critical-api
  labels:
    app: critical-api
spec:
  nodeSelector:
    workload.example.com/pool: critical
  tolerations:
    - key: workload.example.com/dedicated
      operator: Equal
      value: critical
      effect: NoSchedule
  topologySpreadConstraints:
    - maxSkew: 1
      topologyKey: topology.kubernetes.io/zone
      whenUnsatisfiable: DoNotSchedule
      labelSelector:
        matchLabels:
          app: critical-api
  containers:
    - name: api
      image: nginx:stable
      resources:
        requests:
          cpu: 100m
          memory: 128Mi
```

With the default minimum of one domain, this rule alone cannot guarantee multi-zone availability. If only one zone qualifies, replicas can all land there. The toleration allows use of dedicated nodes; the selector requires the pool; the spread rule distributes matching replicas when feasible. Check that your cluster exposes real zone labels. **Do not fabricate availability-zone labels and claim production zone resilience.**

## 9. Production workload tradeoffs

| Workload | Typical approach | Guardrail |
|---|---|---|
| Stateless API | Soft zone spread and hard/soft hostname spread as availability requires | Ensure enough nodes for desired replicas |
| Kafka brokers | Dedicated pool taints plus zone/rack-aware spread | Align with Kafka replication and rack awareness |
| MongoDB replica set | Spread voting members and protect storage/quorum | Operator-specific policies take precedence |
| Elasticsearch/OpenSearch | Node-pool isolation and data-node spread | Align with shard allocation awareness |
| GPU model serving | Tolerate GPU taints and require GPU node affinity/resources | Check driver, runtime and accelerator resources |
| Telemetry DaemonSet | Target eligible nodes with controlled tolerations | Avoid blanket access to every restricted node |
| Batch processing | Prefer batch nodes, allow flexible fallback where approved | Do not consume critical capacity unintentionally |

A hard rule that leaves Pods Pending can be preferable to unsafe colocation for quorum-sensitive systems. For customer-facing stateless services, an overly strict rule can worsen availability during node loss. Choose based on failure consequences, not a universal default.

## 10. Lab prerequisites and safety

Use PowerShell on Windows with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session throughout the exercise. Keep the working folder private and outside Git. Use a disposable four-node cluster with access to `busybox:1.36.1` and `nginx:stable`. Record resolved image IDs because tags may change. Use PowerShell 7.3+ for native argument passing.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch023') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch023 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
  - role: worker
  - role: worker
  - role: worker
'@ | Set-Content -Encoding ascii .\kind-config.yaml
kind create cluster --name k8s-admin-ch023 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch023-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch023Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch023 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch023Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch023Kubectl get nodes -o wide
Invoke-Ch023Kubectl version
$clusterUid = Invoke-Ch023Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch023`, one control plane and three workers. Use Kubernetes v1.33 or newer for the stable node inclusion policies in this lab. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$expected = @('k8s-admin-ch023-control-plane','k8s-admin-ch023-worker','k8s-admin-ch023-worker2','k8s-admin-ch023-worker3')
$inventory = Invoke-Ch023Kubectl get nodes -o json | ConvertFrom-Json
if (Compare-Object $expected $inventory.items.metadata.name) { throw 'Unexpected nodes' }
$workerNodes = @($inventory.items | Where-Object {
    !$_.metadata.labels.PSObject.Properties['node-role.kubernetes.io/control-plane']
} | Sort-Object { $_.metadata.name })
$workers = @($workerNodes | ForEach-Object { $_.metadata.name })
if ($workers.Count -ne 3) { throw 'Expected three workers' }
$hostnames = @($workerNodes | ForEach-Object { $_.metadata.labels.'kubernetes.io/hostname' })
$hostLabels = @($workerNodes | ForEach-Object { $_.metadata.labels.'kubernetes.io/hostname' } | Where-Object { $_ } | Sort-Object -Unique)
if ($hostLabels.Count -ne 3) { throw 'Expected three distinct hostname domains' }
foreach ($node in $inventory.items) {
    if ($node.metadata.labels.PSObject.Properties['workload.example.com/pool'] -or
        ($node.spec.taints | Where-Object { $_.key -like 'workload.example.com/*' })) { throw 'Existing lab key' }
    if ($node.metadata.name -in $workers -and $node.spec.taints) { throw 'Inspect unexpected worker taints' }
}
Invoke-Ch023Kubectl create namespace ch023
$nsUid = Invoke-Ch023Kubectl get namespace ch023 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing namespace UID' }
foreach ($node in $workers) {
    Invoke-Ch023Kubectl label node $node workload.example.com/pool=training
}
Invoke-Ch023Kubectl get nodes -L 'workload.example.com/pool,kubernetes.io/hostname'
$workers
```

### How to collect evidence

Keep the UTC time, Pod UID, scheduler, node name, PodScheduled condition and matching event for each exercise. These helpers wait for the expected reason so an unrelated Pending state cannot pass. Event wording and retention vary. If a check times out, inspect the full event and mark the result unverified until the cause is established.

A taint removal using a trailing minus matches key and effect even when a value is supplied. For these disposable workers the helper checks the original node UID and the exact key, value and effect in a single JSON Patch. If the list changes position, inspect the current state before retrying. Keep the lab folder private.

```powershell
# Read the original worker identity and test the live taint before removing it.
function Remove-Ch023Taint {
    param([int]$Index, [string]$Key, [string]$Value, [string]$Effect)
    $original = $workerNodes[$Index]
    $node = Invoke-Ch023Kubectl get node $workers[$Index] -o json | ConvertFrom-Json -ErrorAction Stop
    if (!$original.metadata.uid -or $node.metadata.uid -cne $original.metadata.uid) { throw 'Worker identity changed' }
    $positions = @(for ($j = 0; $j -lt $node.spec.taints.Count; $j++) {
        $item = $node.spec.taints[$j]
        if ($item.key -ceq $Key -and $item.effect -ceq $Effect) { $j }
    })
    if ($positions.Count -ne 1 -or $node.spec.taints[$positions[0]].value -cne $Value) {
        throw 'Missing or changed lab taint. Inspect the worker before cleanup.'
    }
    $path = "/spec/taints/$($positions[0])"
    $ops = @(
        @{ op='test'; path='/metadata/uid'; value=$original.metadata.uid }
        @{ op='test'; path="$path/key"; value=$Key }
        @{ op='test'; path="$path/value"; value=$Value }
        @{ op='test'; path="$path/effect"; value=$Effect }
        @{ op='remove'; path=$path }
    )
    $ops | ConvertTo-Json -Depth 5 | Set-Content -Encoding ascii -ErrorAction Stop .\remove-taint.json
    Invoke-Ch023Kubectl patch node $workers[$Index] --type=json --patch-file .\remove-taint.json
}
function Get-Ch023Pod {
    param([string]$Name)
    Invoke-Ch023Kubectl -n ch023 get pod $Name -o json | ConvertFrom-Json
}
function Assert-Ch023BlockedPod {
    param([string]$Name, [string]$ExpectedUid)
    $live = Get-Ch023Pod $Name
    if (!$ExpectedUid -or $live.metadata.uid -cne $ExpectedUid -or $live.metadata.deletionTimestamp -or
        $live.spec.nodeName -or $live.status.phase -ne 'Pending') { throw 'Target changed. Repeat diagnosis.' }
}
function Wait-Ch023Blocked {
    param([string]$Name,[string]$Pattern)
    $observedUid = $null
    $deadline = (Get-Date).AddSeconds(120)
    do {
        $p = Get-Ch023Pod $Name
        if ($p.spec.nodeName) { throw "Unexpected placement of $Name" }
        $uid = $p.metadata.uid
        if (!$uid -or $p.metadata.deletionTimestamp -or ($observedUid -and $uid -cne $observedUid)) {
            throw "Missing, deleting or replaced Pod $Name"
        }
        $observedUid = $uid
        $condition = $p.status.conditions | Where-Object type -eq PodScheduled
        $events = Invoke-Ch023Kubectl -n ch023 get events --field-selector "involvedObject.uid=$uid" -o json | ConvertFrom-Json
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

## 11. Lab A — NoSchedule taint blocks a Pod

Taint one worker and create a Pod required to run there:

```powershell
Invoke-Ch023Kubectl taint node $workers[0] workload.example.com/dedicated=training:NoSchedule
@'
apiVersion: v1
kind: Pod
metadata:
  name: taint-blocked
  namespace: ch023
spec:
  nodeSelector:
    kubernetes.io/hostname: "PLACEHOLDER"
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 20m
          memory: 16Mi
'@.Replace('PLACEHOLDER', $hostnames[0]) | Set-Content -Encoding ascii .\taint-blocked.yaml

Invoke-Ch023Kubectl apply -f .\taint-blocked.yaml
# Some scheduler events report an untolerated taint without including its key.
$targetNode = Invoke-Ch023Kubectl get node $workers[0] -o json | ConvertFrom-Json
if (!($targetNode.spec.taints | Where-Object {
    $_.key -eq 'workload.example.com/dedicated' -and $_.value -eq 'training' -and $_.effect -eq 'NoSchedule'
})) { throw 'Expected NoSchedule taint missing on the selected worker' }
$blockedUid = Wait-Ch023Blocked taint-blocked 'workload\.example\.com/dedicated|untolerated taint'
Invoke-Ch023Kubectl -n ch023 get pod taint-blocked -o wide
Invoke-Ch023Kubectl -n ch023 describe pod taint-blocked
```

**Expected:** Pending, empty nodeName and `FailedScheduling` event indicating an untolerated taint. Other workers are excluded by the required hostname selector.

## 12. Lab B — Matching toleration restores eligibility

Delete the disposable Pod and recreate with a narrow toleration:

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: taint-blocked
  namespace: ch023
spec:
  nodeSelector:
    kubernetes.io/hostname: "PLACEHOLDER"
  tolerations:
    - key: workload.example.com/dedicated
      operator: Equal
      value: training
      effect: NoSchedule
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 20m
          memory: 16Mi
'@.Replace('PLACEHOLDER', $hostnames[0]) | Set-Content -Encoding ascii .\taint-tolerated.yaml

Invoke-Ch023Kubectl create --dry-run=client -f .\taint-tolerated.yaml -o yaml
Assert-Ch023BlockedPod taint-blocked $blockedUid
Invoke-Ch023Kubectl -n ch023 delete pod taint-blocked --timeout=120s
Invoke-Ch023Kubectl apply --dry-run=server -f .\taint-tolerated.yaml
Invoke-Ch023Kubectl apply -f .\taint-tolerated.yaml
Invoke-Ch023Kubectl -n ch023 wait --for=condition=Ready pod/taint-blocked --timeout=180s
$tolerated = Get-Ch023Pod taint-blocked
if ($tolerated.metadata.uid -eq $blockedUid -or $tolerated.spec.nodeName -ne $workers[0]) { throw 'Check replacement and node' }
Invoke-Ch023Kubectl -n ch023 get pod taint-blocked -o wide
```

**Expected:** Pod schedules to `$workers[0]`. The selector determines the target node; the toleration only removes the taint exclusion.

## 13. Lab C — PreferNoSchedule is a soft preference

Apply a soft taint to the second worker and create a Pod required to use that worker:

```powershell
Invoke-Ch023Kubectl taint node $workers[1] workload.example.com/prefer-avoid=true:PreferNoSchedule
@'
apiVersion: v1
kind: Pod
metadata:
  name: soft-taint
  namespace: ch023
spec:
  nodeSelector:
    kubernetes.io/hostname: "PLACEHOLDER"
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 20m
          memory: 16Mi
'@.Replace('PLACEHOLDER', $hostnames[1]) | Set-Content -Encoding ascii .\soft-taint.yaml

Invoke-Ch023Kubectl apply -f .\soft-taint.yaml
Invoke-Ch023Kubectl -n ch023 wait --for=condition=Ready pod/soft-taint --timeout=180s
if ((Get-Ch023Pod soft-taint).spec.nodeName -ne $workers[1]) { throw 'Check hostname selector' }
Invoke-Ch023Kubectl -n ch023 get pod soft-taint -o wide
Remove-Ch023Taint 1 'workload.example.com/prefer-avoid' 'true' 'PreferNoSchedule'
```

**Expected:** Pod can schedule on the softly tainted worker because `PreferNoSchedule` is not a hard exclusion. This does not imply the scheduler would prefer that node without the hostname selector.

## 14. Lab D — NoExecute eviction and tolerationSeconds

A custom NoExecute taint affects every namespace on the worker. Inspect its Pods before proceeding. Stop if any workload cannot tolerate disruption. First create a Pod pinned to `$workers[2]` with a finite `NoExecute` toleration:

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: finite-toleration
  namespace: ch023
spec:
  nodeSelector:
    kubernetes.io/hostname: "PLACEHOLDER"
  tolerations:
    - key: workload.example.com/maintenance
      operator: Equal
      value: planned
      effect: NoExecute
      tolerationSeconds: 20
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 20m
          memory: 16Mi
'@.Replace('PLACEHOLDER', $hostnames[2]) | Set-Content -Encoding ascii .\finite-toleration.yaml

Invoke-Ch023Kubectl apply -f .\finite-toleration.yaml
Invoke-Ch023Kubectl -n ch023 wait --for=condition=Ready pod/finite-toleration --timeout=180s
$finite = Get-Ch023Pod finite-toleration
if ($finite.spec.nodeName -ne $workers[2]) { throw 'Inspect target worker' }
$uid = $finite.metadata.uid
Invoke-Ch023Kubectl get pods -A --field-selector "spec.nodeName=$($workers[2])" -o wide
```

Run the next block only after reviewing the worker inventory. Keep the taint in place until the test finishes. The cleanup runs even if the deletion wait times out.

```powershell
$start = [DateTime]::UtcNow
$added = $false
try {
    $live = Get-Ch023Pod finite-toleration
    if (!$uid -or $live.metadata.uid -cne $uid -or $live.metadata.deletionTimestamp -or
        $live.spec.nodeName -ne $workers[2]) { throw 'Recheck the original finite-toleration Pod' }
    Invoke-Ch023Kubectl taint node $workers[2] workload.example.com/maintenance=planned:NoExecute
    $added = $true
    Write-Host "Taint applied after $($start.ToString('o'))"
    Invoke-Ch023Kubectl -n ch023 wait --for=delete pod/finite-toleration --timeout=120s
    $end = [DateTime]::UtcNow
    $events = Invoke-Ch023Kubectl -n ch023 get events --field-selector "involvedObject.uid=$uid" -o json | ConvertFrom-Json
    $events.items | Format-Table reason,message -Wrap
    Write-Output "UID=$uid elapsed seconds=$(($end - $start).TotalSeconds)"
    if (!($events.items | Where-Object reason -eq TaintManagerEviction)) {
        # Some controller events omit the Pod UID. Keep these separate from UID matches.
        $byName = Invoke-Ch023Kubectl -n ch023 get events --field-selector 'involvedObject.kind=Pod,involvedObject.name=finite-toleration,reason=TaintManagerEviction' -o json | ConvertFrom-Json
        $byName.items | Select-Object reason,message,lastTimestamp,eventTime,
            @{Name='Created';Expression={$_.metadata.creationTimestamp}},
            @{Name='PodUID';Expression={$_.involvedObject.uid}} | Format-List
        Write-Warning 'No UID match. Compare event times with the taint window and check for Pod name reuse. Leave the cause open if ambiguous.'
    }
} finally {
    if ($added) {
        Remove-Ch023Taint 2 'workload.example.com/maintenance' 'planned' 'NoExecute'
    }
}
```

**Expected.** The standalone Pod disappears after its finite toleration expires. Inspect the UID-specific event for a deletion decision, including any cancellation. The observed interval includes API latency, controller processing and termination grace. It cannot establish an exact 20-second shutdown time. If the controller is disabled or events are unavailable, record the limitation. Verify the maintenance taint is gone before Lab E.

## 15. Lab E — Hard hostname topology spread

Keep the Lab A taint on the first worker. The next Deployment explicitly honors hard taints when counting domains. With three matching Pods, two usable hostnames and no explicit minimum, predict a 2/1 split. The helper reports Ready counts in worker order, including zeros.

```powershell
function Get-Ch023Counts {
    param([string]$App)
    $list = Invoke-Ch023Kubectl -n ch023 get pods -l "app=$App" -o json | ConvertFrom-Json
    $ready = @($list.items | Where-Object {
        !$_.metadata.deletionTimestamp -and ($_.status.conditions | Where-Object {
            $_.type -eq 'Ready' -and $_.status -eq 'True'
        })
    })
    if ($ready | Where-Object { $_.spec.nodeName -notin $workers }) { throw 'Unexpected placement' }
    foreach ($worker in $workers) {
        @($ready | Where-Object { $_.spec.nodeName -eq $worker }).Count
    }
}
Invoke-Ch023Kubectl get nodes -o custom-columns='NAME:.metadata.name,TAINTS:.spec.taints'
```

Verify only the first worker retains a training taint. Server validation checks the manifest. It does not simulate the scheduler.

```powershell
@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: spread-hard
  namespace: ch023
spec:
  replicas: 3
  selector:
    matchLabels:
      app: spread-hard
  template:
    metadata:
      labels:
        app: spread-hard
    spec:
      nodeSelector:
        workload.example.com/pool: training
      topologySpreadConstraints:
        - maxSkew: 1
          topologyKey: kubernetes.io/hostname
          nodeAffinityPolicy: Honor
          nodeTaintsPolicy: Honor
          whenUnsatisfiable: DoNotSchedule
          labelSelector:
            matchLabels:
              app: spread-hard
      containers:
        - name: nginx
          image: nginx:stable
          readinessProbe:
            httpGet: {path: /, port: 80}
            periodSeconds: 3
          resources:
            requests:
              cpu: 25m
              memory: 32Mi
'@ | Set-Content -Encoding ascii .\spread-hard.yaml

Invoke-Ch023Kubectl apply --dry-run=server -f .\spread-hard.yaml
Invoke-Ch023Kubectl apply -f .\spread-hard.yaml
Invoke-Ch023Kubectl -n ch023 rollout status deployment/spread-hard --timeout=180s
Invoke-Ch023Kubectl -n ch023 get pods -l app=spread-hard -o wide
```

**Expected.** The first worker has zero matching replicas. Either of the other workers can have two. Remove the old replicas before testing all three domains so there is no surge overlap. Scaling to zero interrupts this disposable workload. Never use this reset as a production rebalancing procedure.

```powershell
$two = @(Get-Ch023Counts spread-hard)
$two -join ','
if ($two[0] -ne 0 -or (($two | Sort-Object) -join ',') -ne '0,1,2') { throw 'Check domain inclusion and events' }
Invoke-Ch023Kubectl -n ch023 scale deployment/spread-hard --replicas=0
Invoke-Ch023Kubectl -n ch023 rollout status deployment/spread-hard --timeout=180s
$deadline = (Get-Date).AddSeconds(180)
while (Invoke-Ch023Kubectl -n ch023 get pods -l app=spread-hard -o name) {
    if ((Get-Date) -ge $deadline) { throw 'Old replicas still present' }
    Start-Sleep 2
}
Remove-Ch023Taint 0 'workload.example.com/dedicated' 'training' 'NoSchedule'
Invoke-Ch023Kubectl -n ch023 scale deployment/spread-hard --replicas=3
Invoke-Ch023Kubectl -n ch023 rollout status deployment/spread-hard --timeout=180s
$three = @(Get-Ch023Counts spread-hard)
$three -join ','
if (($three -join ',') -ne '1,1,1') { throw 'Review all three domains' }
```

**Expected.** Three empty eligible domains now receive one replica each. Removing a taint alone would not move the existing Pods.

## 16. Lab F — Hard topology spread under node loss of eligibility

Use two eligible workers and set `minDomains: 3`. This changes the minimum used for skew without preventing the first two replicas from scheduling. Predict which replica will wait before running the test.

```powershell
@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: spread-min-domains
  namespace: ch023
spec:
  replicas: 3
  selector:
    matchLabels:
      app: spread-min-domains
  template:
    metadata:
      labels:
        app: spread-min-domains
    spec:
      nodeSelector:
        workload.example.com/pool: training
      topologySpreadConstraints:
        - maxSkew: 1
          minDomains: 3
          topologyKey: kubernetes.io/hostname
          nodeAffinityPolicy: Honor
          nodeTaintsPolicy: Honor
          whenUnsatisfiable: DoNotSchedule
          labelSelector:
            matchLabels:
              app: spread-min-domains
      containers:
        - name: nginx
          image: nginx:stable
          readinessProbe:
            httpGet: {path: /, port: 80}
            periodSeconds: 3
          resources:
            requests:
              cpu: 25m
              memory: 32Mi
'@ | Set-Content -Encoding ascii .\spread-min-domains.yaml

Invoke-Ch023Kubectl apply --dry-run=server -f .\spread-min-domains.yaml
```

If validation fails, inspect the API version, permissions and admission policy before making a node change. With a clean validation, remove the third worker's training label **before** creating the new Deployment. This isolates the scheduling decision from rolling-update behavior. Existing Lab E Pods can remain assigned after the label change. Their different app label excludes them from this count.

```powershell
$heldUid = $null
Invoke-Ch023Kubectl label node $workers[2] workload.example.com/pool-
try {
    Invoke-Ch023Kubectl apply -f .\spread-min-domains.yaml
    $deadline = (Get-Date).AddSeconds(180)
    do {
        $list = Invoke-Ch023Kubectl -n ch023 get pods -l app=spread-min-domains -o json | ConvertFrom-Json
        $waiting = @($list.items | Where-Object { !$_.spec.nodeName -and !$_.metadata.deletionTimestamp })
        $counts = @(Get-Ch023Counts spread-min-domains)
        if ($waiting.Count -eq 1 -and ($counts -join ',') -eq '1,1,0') { break }
        if ((Get-Date) -ge $deadline) { throw 'Inspect placement and replica readiness' }
        Start-Sleep 2
    } while ($true)
    $heldName = $waiting[0].metadata.name
    $heldUid = Wait-Ch023Blocked $heldName 'topology spread'
    $heldUid
    Invoke-Ch023Kubectl -n ch023 get pods -l app=spread-min-domains -o wide
} finally {
    Invoke-Ch023Kubectl label node $workers[2] workload.example.com/pool=training
}
```

With two domains and `minDomains: 3`, the global minimum is zero. A second Pod on either occupied worker would produce skew 2. The last Pod waits. The block restores the label even on a failed check. Inspect the label before proceeding if interrupted.

```powershell
if (!$heldUid) { throw 'Missing rejection evidence' }
Invoke-Ch023Kubectl -n ch023 rollout status deployment/spread-min-domains --timeout=180s
$recovered = Get-Ch023Pod $heldName
$counts = @(Get-Ch023Counts spread-min-domains)
if ($recovered.metadata.uid -ne $heldUid -or $recovered.spec.nodeName -ne $workers[2] -or
    ($counts -join ',') -ne '1,1,1') { throw 'Review restored eligibility and Pod identities' }
$counts -join ','
```

**Expected.** The same pending Pod binds to the restored worker. Record its UID, the scheduling event and the final distribution.

## 17. Lab G — Soft topology spread and practical tradeoffs

```powershell
@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: spread-soft
  namespace: ch023
spec:
  replicas: 4
  selector:
    matchLabels:
      app: spread-soft
  template:
    metadata:
      labels:
        app: spread-soft
    spec:
      nodeSelector:
        workload.example.com/pool: training
      topologySpreadConstraints:
        - maxSkew: 1
          topologyKey: kubernetes.io/hostname
          nodeAffinityPolicy: Honor
          nodeTaintsPolicy: Honor
          whenUnsatisfiable: ScheduleAnyway
          labelSelector:
            matchLabels:
              app: spread-soft
      containers:
        - name: nginx
          image: nginx:stable
          readinessProbe:
            httpGet: {path: /, port: 80}
            periodSeconds: 3
          resources:
            requests:
              cpu: 25m
              memory: 32Mi
'@ | Set-Content -Encoding ascii .\spread-soft.yaml

Invoke-Ch023Kubectl apply -f .\spread-soft.yaml
Invoke-Ch023Kubectl -n ch023 rollout status deployment/spread-soft --timeout=180s
Invoke-Ch023Kubectl -n ch023 get pods -l app=spread-soft -o wide
$soft = @(Get-Ch023Counts spread-soft)
$soft -join ','
if (($soft | Measure-Object -Sum).Sum -ne 4) { throw 'Expected four Ready replicas' }
```

**Expected:** four replicas schedule if capacity permits. The scheduler prefers lower skew but may choose a nonideal distribution. This is a soft scoring policy, not a hard 2/1/1 guarantee.

## 18. Incident investigation and troubleshooting

| Symptom | Likely reason | Evidence | Safe action |
|---|---|---|---|
| Pod Pending with untolerated taint | No matching toleration | `describe pod`, node taints | Review node pool and toleration |
| Pod lands on unexpected node | Toleration without selector | Pod spec and node labels | Add approved required affinity |
| Pod evicted after node taint | `NoExecute` | Events, tolerationSeconds | Diagnose taint source and workload policy |
| Hard spread leaves Pods Pending | Insufficient eligible domains or skew | Pod events, topology labels | Restore domains/capacity or review policy |
| Soft spread uneven | Scoring and competing constraints | Pod node placement | Inspect scheduler preferences and feasibility |
| Zone spread not working | Missing/mismatched zone labels | Node labels | Correct infrastructure label contract |
| Workload cannot use GPU pool | GPU taint or resource mismatch | Events, GPU allocatable | Fix resource requests, toleration and node affinity |
| Node condition taint present | Node unhealthy | Node conditions and kubelet events | Remediate node health, not just taint |

### Read-only evidence commands

```powershell
Invoke-Ch023Kubectl get nodes -o wide
Invoke-Ch023Kubectl get nodes --show-labels
Invoke-Ch023Kubectl describe nodes
Invoke-Ch023Kubectl -n ch023 get pods -o wide
Invoke-Ch023Kubectl -n ch023 get events --sort-by=.metadata.creationTimestamp
Invoke-Ch023Kubectl -n ch023 describe deployment spread-min-domains
Invoke-Ch023Kubectl -n ch023 get deployments
```

## 19. Production SRE runbook

### Pre-change review

1. Identify node pool ownership, workloads, SLOs, capacity and topology.
2. Inspect taints, tolerations, selectors, affinity and topology spread together.
3. Confirm eligible domain count supports the desired replica count and maxSkew.
4. Assess stateful replication, quorum and PVC zone constraints.
5. Obtain approval for any `NoExecute` taint or broad toleration.
6. Record rollback commands and the source of truth.

### Incident response

1. Confirm the Pod is unscheduled (`spec.nodeName` empty) versus bound but unready.
2. Capture FailedScheduling events, node taints, Pod tolerations and topology rules.
3. Calculate the domains used for skew separately from nodes passing all scheduling filters.
4. Decide whether capacity, labels, or workload policy is incorrect.
5. Apply the smallest approved correction; avoid blindly removing isolation controls.
6. Watch scheduling, readiness, EndpointSlices and application SLOs.
7. Record before/after evidence and root cause.

### Prevention

- Standardize node-pool taints and corresponding workload tolerations.
- Alert on Pending age and scheduling failures.
- Test topology constraints with reduced eligible-domain scenarios.
- Use capacity planning for surge Pods and multi-zone resilience.
- Review node replacement/autoscaler behavior and label contracts.
- Coordinate with application operators for data services.

## 20. Cleanup and rollback

Save the evidence before cleanup. Verify the local engine, four nodes and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch023)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 4 -or (Compare-Object $expected $nodes)) {
    throw 'Unexpected cluster membership'
}
Invoke-Ch023Kubectl get nodes
$currentUid = Invoke-Ch023Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
$currentNs = Invoke-Ch023Kubectl get namespace ch023 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace identity changed' }
Invoke-Ch023Kubectl get pods -A
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch023-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
Invoke-Ch023Kubectl delete namespace ch023 --timeout=180s
foreach ($worker in $workers) {
    $currentNode = Invoke-Ch023Kubectl get node $worker -o json | ConvertFrom-Json
    $original = $workerNodes | Where-Object { $_.metadata.name -eq $worker }
    if ($currentNode.metadata.uid -ne $original.metadata.uid) { throw 'Node identity changed' }
    if ($worker -eq $workers[0] -and ($currentNode.spec.taints | Where-Object key -eq 'workload.example.com/dedicated')) {
        Remove-Ch023Taint 0 'workload.example.com/dedicated' 'training' 'NoSchedule'
    }
    if ($worker -eq $workers[1] -and ($currentNode.spec.taints | Where-Object key -eq 'workload.example.com/prefer-avoid')) {
        Remove-Ch023Taint 1 'workload.example.com/prefer-avoid' 'true' 'PreferNoSchedule'
    }
    if ($worker -eq $workers[2] -and ($currentNode.spec.taints | Where-Object key -eq 'workload.example.com/maintenance')) {
        Remove-Ch023Taint 2 'workload.example.com/maintenance' 'planned' 'NoExecute'
    }
    if ($currentNode.metadata.labels.'workload.example.com/pool' -eq 'training') {
        Invoke-Ch023Kubectl label node $worker workload.example.com/pool-
    }
}
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch023-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch023 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch023') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 21. Acceptance checklist

- [ ] Four-node kind cluster created and exact context verified.
- [ ] Three worker nodes labeled for training.
- [ ] `NoSchedule` taint blocked a Pod without toleration.
- [ ] Narrow toleration restored scheduling eligibility.
- [ ] `PreferNoSchedule` did not hard-block placement.
- [ ] `NoExecute` finite toleration and eventual eviction observed.
- [ ] Hard topology spread evaluated across eligible hostnames.
- [ ] `minDomains` rejection and recovery verified for the same Pod UID. Leave open if blocked.
- [ ] Soft topology spread tested without assuming guaranteed distribution.
- [ ] Captured node taints, events, placement and readiness evidence.
- [ ] Restored node labels/taints and removed disposable resources.

### Lab evidence record

Capture UTC times, cluster version and sanitized output. Use Pass, Fail, Blocked or Not Run. Record a timeout separately from a confirmed scheduling rejection.

| Lab | Required evidence | Result and observation |
|---|---|---|
| A | Pod UID and untolerated training taint event | |
| B | New UID and worker 1 placement | |
| C | Ready on worker 2 despite the soft taint | |
| D | Eviction evidence, elapsed time and taint removal | |
| E | Counts on two and three eligible workers | |
| F | Skew calculation, failed scheduling and recovered UID | |
| G | Actual counts adding up to four Ready replicas | |
| Cleanup | Cluster identity checked and deletion verified | |

## 22. Knowledge check

1. Why does a toleration not guarantee placement on a dedicated node?
2. How do `NoSchedule`, `PreferNoSchedule` and `NoExecute` differ?
3. What does `tolerationSeconds` control?
4. Why should you not remove a node-pressure taint to fix scheduling?
5. What does `maxSkew` mean for hostname spread?
6. How does `ScheduleAnyway` differ from `DoNotSchedule`?
7. How can `minDomains` affect skew when a zone becomes ineligible?
8. Why might an existing Pod remain on a relabeled node?
9. What must be considered when combining taints, affinity and PVC topology?
10. What evidence proves a topology scheduling incident has recovered?

### Answer key

1. A toleration removes a matching exclusion. A required selector or affinity rule directs placement.
2. NoSchedule blocks new untolerated placements. PreferNoSchedule discourages them. NoExecute also triggers eviction of bound Pods that lack an effective toleration.
3. A finite value limits how long the Pod tolerates a matching NoExecute taint. Removing the taint in time can cancel pending eviction.
4. Removing a pressure taint leaves the underlying condition unresolved. Check node resources and kubelet health first.
5. For a hard rule, compare the prospective hostname count with the global minimum. A difference greater than maxSkew fails the check.
6. ScheduleAnyway influences scoring. DoNotSchedule filters candidates that exceed the bound.
7. With fewer eligible domains than minDomains, the minimum becomes zero. This can prevent adding replicas to surviving zones.
8. A selector is checked during placement. A later label change alone does not evict a bound Pod.
9. Compare domains counted for skew with nodes that also satisfy taints, required placement, resource requests and volume topology. Protect quorum and storage ownership.
10. Verify the actual domain counts, Pod readiness, restored policy, eligible endpoints and user-facing service health.

## 23. Status and next chapter

### Primary references

- [Taints and tolerations](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/)
- [Pod topology spread constraints](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/)
- [Pod API and inclusion policies](https://kubernetes.io/docs/reference/kubernetes-api/core/pod-v1/)
- [Node assignment](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/)
- [kubectl taint](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_taint/)
- [DaemonSet tolerations](https://kubernetes.io/docs/concepts/workloads/controllers/daemonset/)
- [Scaling Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Default toleration admission](https://kubernetes.io/docs/reference/access-authn-authz/admission-controllers/)

### Validation status

**Draft.** All seven labs and cleanup require observed runtime evidence. Local kind workers share a host and cannot demonstrate real zone fault tolerance.

---

[← Previous · 022](022-node-selectors-and-affinity-rules.md) · [Chapter index](../README.md) · [Next · Chapter 024 — Resource Requests, Limits, QoS and Quotas →](024-resource-requests-limits-qos-and-quotas.md)
