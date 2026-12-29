# Chapter 050 — Cluster Upgrade and Maintenance Project

**Track:** Kubernetes Administration · **Part 10 — Node Operations and Troubleshooting (final capstone)**  
**Status:** Draft — documentation and offline checks complete, live validation and independent review pending  
**Audience:** SRE, DBRE, platform engineers, Kubernetes administrators  
**Prerequisites:** Chapters 046–049; PowerShell 7.3+, kubectl, approved staging read access, Docker Desktop and kind for the disposable exercise

## 1. Production scenario and objective

A production Kubernetes cluster approaches its support deadline. The upgrade requires a control-plane version change, worker-node replacement, add-on compatibility verification and certificate lifecycle review. Workloads include replicated APIs, a StatefulSet database, ingress, CNI/CSI, admission webhooks and observability agents.

**Goal:** deliver an evidence-backed upgrade plan, execute a **safe node-maintenance rehearsal** in a disposable cluster, and distinguish measured results from unresolved production risks. This chapter does not initiate an actual control-plane upgrade or rotate production certificates.

### Capstone outcomes

1. Inventory Node architecture, health, Leases and capacity.
2. Evaluate Kubernetes version skew, deprecated APIs and add-on compatibility.
3. Identify PKI, webhook and workload certificate rotation dependencies.
4. Assess PDBs, StatefulSet quorum, volume topology and surge capacity.
5. Rehearse cordon, PDB-aware drain and uncordon in an isolated cluster.
6. Recover from a blocked lab drain and explain how to handle failed admission in a tabletop incident.
7. Produce an upgrade runbook, rollback decision tree and acceptance evidence.

## 2. What counts as evidence?

The capstone asks whether the next upgrade step is safe. Maintain separate records for the staging assessment, the local maintenance rehearsal and the hypothetical incident. A successful kind drain cannot certify the production database or a managed control plane.

| Activity | Result you can claim | Evidence still needed for production |
|---|---|---|
| Labs 1–4, staging reads | Observed state, dependencies and blockers | A representative target-version upgrade, recovery rehearsal and application tests |
| Labs 5–6, disposable kind | A selected workload can recover from a blocked eviction under a fixed budget | Full worker evacuation, provider change, storage and failure-domain tests |
| Lab 7, tabletop | A reasoned incident decision | Actual service recovery and audit evidence |

Record each required gate as **pass**, **hold** or **unverified**. A missing critical observation blocks approval. Give each hold an owner, the evidence needed to reopen it and a decision deadline.

## 3. Keep staging assessment separate from maintenance

Run Labs 1–4 in an approved staging context. These PowerShell commands only read state. They do not perform a version change, rotate certificates or administer a node. Keep sensitive identifiers in the approved change record and never paste kubeconfig contents or Secret data into reports.

```powershell
kubectl config get-contexts
$assessmentContext = (Read-Host 'Exact approved staging context').Trim()
if (!$assessmentContext) { throw 'Context required' }
function Read-Ch050Cluster {
    & kubectl --context $assessmentContext --request-timeout=30s @args
    if ($LASTEXITCODE -ne 0) { throw 'Record missing evidence and inspect the API error' }
}
Read-Ch050Cluster config view --minify -o jsonpath='{.clusters[0].cluster.server}'
```

Confirm the endpoint against the platform inventory. Keep the kubeconfig unchanged. Run optional queries only where the APIs are available and access is authorized. Use a separate PowerShell session for Lab 5.

## 4. Lab 1 — Identify the canary and its dependencies

```powershell
Get-Date -AsUTC -Format o
Read-Ch050Cluster version
Read-Ch050Cluster get nodes -o wide
Read-Ch050Cluster get nodes -L topology.kubernetes.io/zone
$canary = (Read-Host 'Exact staging worker name').Trim()
if ($canary -cnotmatch '^[a-z0-9][a-z0-9.-]*$') { throw 'Review worker name' }
$before = Read-Ch050Cluster get node $canary -o json | ConvertFrom-Json
$before.status.nodeInfo | Select-Object kubeletVersion,containerRuntimeVersion,osImage,bootID
$before.status.conditions | Select-Object type,status,reason,lastTransitionTime
$before.spec.taints
Read-Ch050Cluster describe node $canary
Read-Ch050Cluster get pods -A --field-selector "spec.nodeName=$canary" -o wide
```

Choose a representative worker that is eligible for the planned operation. Record its UID, pool, zone, original scheduling state and all affected owners. A worker hosting only test Pods may not represent pools that use a different runtime, operating system or storage class.

```powershell
$first = Read-Ch050Cluster -n kube-node-lease get lease $canary -o json | ConvertFrom-Json
Start-Sleep -Seconds 30
$second = Read-Ch050Cluster -n kube-node-lease get lease $canary -o json | ConvertFrom-Json
$afterSample = Read-Ch050Cluster get node $canary -o json | ConvertFrom-Json
if (!$before.metadata.uid -or $before.metadata.uid -ne $afterSample.metadata.uid -or
    !$first.metadata.uid -or $first.metadata.uid -ne $second.metadata.uid -or
    !$first.spec.renewTime -or !$second.spec.renewTime) { throw 'Recheck object identity and Lease data' }
if ($before.metadata.deletionTimestamp -or $afterSample.metadata.deletionTimestamp) { throw 'Canary terminating' }
foreach ($sample in @($first,$second)) {
    $owners = @($sample.metadata.ownerReferences | Where-Object kind -eq Node)
    if ($sample.metadata.deletionTimestamp -or $sample.spec.holderIdentity -cne $canary -or
        $owners.Count -ne 1 -or $owners[0].name -cne $canary -or $owners[0].uid -ne $before.metadata.uid) {
        throw 'Cannot attribute both Lease samples to the selected Node. Check platform evidence.'
    }
}
$advance = ([DateTimeOffset]$second.spec.renewTime - [DateTimeOffset]$first.spec.renewTime).TotalSeconds
$advance
```

A positive delta shows that a newer Lease timestamp reached the API. Recheck Ready, pressure conditions and service health. If the Lease does not advance, compare peer workers and the configured interval as in [Chapter 046](046-node-architecture-kubelet-and-node-conditions.md). Hold unexplained changes. Use monitoring for consumption and allocatable minus effective requests for initial scheduling estimates.

## 5. Lab 2 — Build the compatibility register

```powershell
Read-Ch050Cluster api-versions
Read-Ch050Cluster api-resources -o wide
Read-Ch050Cluster get crds
Read-Ch050Cluster get apiservices
Read-Ch050Cluster -n kube-system get 'deployments,daemonsets' -o wide
Read-Ch050Cluster get csidrivers
Read-Ch050Cluster get ingressclasses
Read-Ch050Cluster get validatingwebhookconfigurations
Read-Ch050Cluster get mutatingwebhookconfigurations
```

Use [Chapter 048](048-kubernetes-version-upgrades.md) to check each intermediate version, including mixed API servers. A single version response cannot establish that all replicas match. Include node pools scaled to zero and add-ons managed outside kube-system. Record source build, target build, permitted order, test evidence and owner for every dependency.

### Compatibility register

| Component | Evidence required | Acceptance gate |
|---|---|---|
| API server | Current and target release | Supported upgrade hop |
| Kubelet | Per-pool version inventory | Supported version skew |
| CNI and kube-proxy/eBPF | Installed versions and vendor matrix | Target compatible |
| CSI | Driver versions and storage tests | Attach/mount works |
| CoreDNS | Version and DNS smoke tests | Service discovery works |
| Admission webhooks | API versions, TLS, endpoints | New Pod admission works |
| Ingress/Gateway | Controller version and route tests | External traffic works |
| Autoscaler | Controller and API compatibility | Node provisioning works |
| GitOps/Helm/CRDs | Rendered manifests | No removed API dependencies |

Discovery shows what the current server offers. Check deprecated API metrics, audit records, rendered manifests and stored CRD versions. Include scheduled clients and recovery manifests. Identify any controller, network driver or webhook that must be upgraded before the control plane.

**Decision exercise.** All current API servers are at minor N. One kubelet is at N−3. For contemporary components subject to the upstream three-minor limit, the first N+1 API server would put that worker four minors behind. Hold the hop. Bring the pool into a supported range first and verify provider-specific rules. Use the actual release matrix for approval.

## 6. Lab 3 — Challenge the stateful recovery plan

```powershell
Read-Ch050Cluster get statefulsets -A
Read-Ch050Cluster get pvc -A
Read-Ch050Cluster get pv
Read-Ch050Cluster get storageclasses
Read-Ch050Cluster get volumeattachments.storage.k8s.io
Read-Ch050Cluster get pdb -A -o wide
Read-Ch050Cluster get pods -A --field-selector=status.phase=Pending -o wide
```

For each stateful member, trace Pod to claim, volume, node affinity and eligible replacement capacity. Record application role, replication lag, quorum, storage attachment and disruption budget. A PodDisruptionBudget (PDB) limits voluntary eviction. It cannot guarantee writer safety, replica catch-up or placement.

**Worked gate.** Assume three voting members, quorum two and a PDB requiring two available. If one member is already unavailable, evicting another healthy voter would leave one. Hold maintenance even if an incorrect PDB selector appears to allow it. Restore redundancy, check the selector and verify the actual voting configuration with the database owner.

Require evidence of a separate database restore and a provider-appropriate control-plane recovery procedure. Compare the last recoverable write and measured restore duration with the agreed recovery point and time objectives. A volume snapshot or an etcd backup alone cannot establish database consistency.

## 7. Lab 4 — Check certificate and admission dependencies

```powershell
Read-Ch050Cluster get csr -o 'custom-columns=NAME:.metadata.name,SIGNER:.spec.signerName,STATE:.status.conditions[*].type'
Read-Ch050Cluster get ingress -A -o 'custom-columns=NAMESPACE:.metadata.namespace,NAME:.metadata.name,TLS-REF:.spec.tls[*].secretName'
Read-Ch050Cluster get apiservices
```

Use [Chapter 049](049-certificate-management-and-rotation.md) to verify the endpoint chain, expected name, issuer, validity and current serving fingerprint. Inventory application TLS through listener and certificate references. Listing Secret objects across namespaces can return private material even when the displayed table omits it.

For each critical webhook, record the configuration and entry names, Service or URL, effective CA trust, failure policy, matching rules, healthy endpoints and renewal owner. A Service-backed certificate must be valid for the service.namespace.svc name. Distinguish kubelet client rotation from kubelet serving certificate issuance. Confirm that authorized staging tests cover both a permitted and an intentionally prohibited request. Flag untested paths.

**Checkpoint.** Decide whether the real change is ready based on evidence from Labs 1–4. An unresolved dependency remains a hold even if the independent exercise below passes.

## 8. Lab 5 — Create a disposable rehearsal cluster and establish a baseline

**Start a new PowerShell session.** The following exercise adapts [Chapter 047](047-cordon-drain-and-node-maintenance.md) for the capstone. Use a fresh cluster exclusively for this exercise. The drain is limited to the demo selector, while the cordon affects the entire worker. This exercise does not reboot a node or change Kubernetes versions.

Use PowerShell on Windows with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session throughout the exercise. Keep the working folder private and outside Git. Use a disposable three-node cluster with access to `nginx:stable-alpine` and `busybox:1.36.1`. Record resolved image IDs because tags may change. Use PowerShell 7.3+ for native argument passing.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch050') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch050 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
  - role: worker
    labels:
      ch050-pool: demo
  - role: worker
    labels:
      ch050-pool: demo
'@ | Set-Content -Encoding ascii .\kind-config.yaml
kind create cluster --name k8s-admin-ch050 --config .\kind-config.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch050-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch050Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch050 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch050Kubectl wait --for=condition=Ready nodes --all --timeout=180s
Invoke-Ch050Kubectl get nodes -o wide
Invoke-Ch050Kubectl version
$clusterUid = Invoke-Ch050Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify `kind-k8s-admin-ch050`, one control plane and two workers. Use the default IPv4 kind network and cluster.local DNS domain. Stop if Docker lacks capacity, images are inaccessible, or the topology differs. Keep this session open through cleanup.

```powershell
$workers = @('k8s-admin-ch050-worker','k8s-admin-ch050-worker2')
$allNames = @('k8s-admin-ch050-control-plane') + $workers
$inventory = Invoke-Ch050Kubectl get nodes -o json | ConvertFrom-Json
if ($inventory.items.Count -ne 3 -or (Compare-Object $allNames $inventory.items.metadata.name)) {
    throw 'Unexpected cluster membership'
}
$workerIds = @{}
foreach ($worker in $workers) {
    $item = $inventory.items | Where-Object { $_.metadata.name -eq $worker }
    if (!$item.metadata.uid -or $item.metadata.labels.'kubernetes.io/hostname' -cne $worker -or
        $item.spec.unschedulable -or $item.metadata.labels.'ch050-pool' -ne 'demo' -or
        $item.metadata.labels.PSObject.Properties.Name -contains 'node-role.kubernetes.io/control-plane') {
        throw 'Expected two schedulable demo workers'
    }
    $workerIds[$worker] = $item.metadata.uid
}
Invoke-Ch050Kubectl create namespace ch050
$nsUid = Invoke-Ch050Kubectl get namespace ch050 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing lab namespace identity' }
$selector = 'app=maintenance-api'
$cordonedHere = $false
```

### Inventory the workers and check eviction support

```powershell
Invoke-Ch050Kubectl auth can-i patch nodes
Invoke-Ch050Kubectl auth can-i create pods --subresource=eviction -n ch050
$api = Invoke-Ch050Kubectl get --raw /api/v1 | ConvertFrom-Json
if (!($api.resources | Where-Object { $_.name -eq 'pods/eviction' -and $_.verbs -contains 'create' })) {
    throw 'Eviction subresource unavailable'
}
Invoke-Ch050Kubectl get pods -A -o wide
Invoke-Ch050Kubectl get pdb -A
Invoke-Ch050Kubectl get pv
Invoke-Ch050Kubectl get storageclass
foreach ($worker in $workers) { Invoke-Ch050Kubectl describe node $worker }
```

For each worker record Ready, pressure, taints, zone, allocatable resources and existing requests. Inspect every resident Pod's owner, termination behavior and volume sources. Review storage topology and node affinity. Use monitoring for actual usage if available. The scheduler also needs room for requests. Either worker must be able to host the entire demo after the other is cordoned.

### Deploy a replicated Service

Save `ch050-workload.yaml`. The label selector identifies the workload and the node selector limits placement to the two workers. The initial replica count deliberately equals the minimum healthy count.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: maintenance-api
  namespace: ch050
spec:
  replicas: 2
  selector:
    matchLabels:
      app: maintenance-api
  template:
    metadata:
      labels:
        app: maintenance-api
    spec:
      automountServiceAccountToken: false
      nodeSelector:
        ch050-pool: demo
      terminationGracePeriodSeconds: 20
      containers:
        - name: web
          image: nginx:stable-alpine
          ports:
            - containerPort: 80
          resources:
            requests:
              cpu: 50m
              memory: 64Mi
            limits:
              memory: 128Mi
          readinessProbe:
            httpGet:
              path: /
              port: 80
            periodSeconds: 5
---
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: maintenance-api
  namespace: ch050
spec:
  minAvailable: 2
  selector:
    matchLabels:
      app: maintenance-api
---
apiVersion: v1
kind: Service
metadata:
  name: maintenance-api
  namespace: ch050
spec:
  selector:
    app: maintenance-api
  ports:
    - port: 80
      targetPort: 80
```

```powershell
Invoke-Ch050Kubectl create --dry-run=server --validate=strict -f .\ch050-workload.yaml
Invoke-Ch050Kubectl create -f .\ch050-workload.yaml
Invoke-Ch050Kubectl -n ch050 rollout status deployment/maintenance-api --timeout=180s
Invoke-Ch050Kubectl -n ch050 get pods -o wide
$deploymentUid = Invoke-Ch050Kubectl -n ch050 get deployment maintenance-api -o jsonpath='{.metadata.uid}'
if (!$deploymentUid) { throw 'Missing workload identity' }
$demo = Invoke-Ch050Kubectl -n ch050 get pods -l $selector -o json | ConvertFrom-Json
$node = ($demo.items | Where-Object { $_.spec.nodeName -in $workers -and !$_.metadata.deletionTimestamp } |
    Select-Object -First 1).spec.nodeName
if (!$node -or $node -notin $workers) { throw 'No demo placement on a lab worker' }
$other = $workers | Where-Object { $_ -ne $node }
"Target $node. Destination $other."
```

Either placement is valid. Both initial replicas might share one worker. The rehearsal can cover one or two sequential evictions. Record the target and confirm the other worker can accommodate **150m CPU and 192Mi memory for the three demo replicas in total**, plus client and system overhead. Count any demo requests already on the destination toward that total. This rehearsal accepts single-worker placement temporarily and does not demonstrate high availability.

Create a separate in-cluster HTTP client on the destination. Its labels exclude it from the Service, PDB and drain selector.

```powershell
$sample = @'
while true
do
    stamp=$(date -u +%Y-%m-%dT%H:%M:%SZ)
    if body=$(wget -T 3 -qO- http://maintenance-api/) && printf '%s\n' "$body" | grep -qi 'Welcome to nginx'
    then
        echo "$stamp pass"
    else
        echo "$stamp fail"
    fi
    sleep 2
done
'@
$sample = $sample.Replace("`r", "")
$client = @{
    apiVersion = 'v1'
    kind = 'Pod'
    metadata = @{ name = 'observer'; namespace = 'ch050' }
    spec = @{
        nodeSelector = @{ 'kubernetes.io/hostname' = $other }
        automountServiceAccountToken = $false
        restartPolicy = 'Never'
        containers = @(@{ name = 'client'; image = 'busybox:1.36.1'; command = @('sh','-c',$sample) })
    }
}
$client | ConvertTo-Json -Depth 12 | Set-Content .\observer.json -Encoding utf8 -ErrorAction Stop
Invoke-Ch050Kubectl create -f .\observer.json
Invoke-Ch050Kubectl -n ch050 wait --for=condition=Ready pod/observer --timeout=180s
function Test-Ch050Http {
    $body = Invoke-Ch050Kubectl -n ch050 exec observer -c client '--' wget -T 5 -qO- http://maintenance-api/
    if (($body -join ' ') -notmatch 'Welcome to nginx') { throw 'Check Service and endpoints' }
    Get-Date -AsUTC -Format o
    'Expected nginx response received'
}
Test-Ch050Http
```

The observer checks the Service repeatedly and writes a timestamp and outcome to its own logs. The interval includes the request time. Record a baseline after startup. A Ready observer alone does not prove the Service works.

```powershell
Invoke-Ch050Kubectl -n ch050 logs observer -c client --tail=5
$observerUid = Invoke-Ch050Kubectl -n ch050 get pod observer -o jsonpath='{.metadata.uid}'
if (!$observerUid) { throw 'Missing observer identity' }
$windowStart = [DateTimeOffset]::UtcNow
$windowStart
```

The kind worker hostname label normally equals its name. If the observer stays Pending, inspect that label and scheduling events. Record the image IDs because the lab tags can change. An HTTP sample validates one request. Use time-series error rate and latency for a real service.

### Check budget convergence and drain scope

```powershell
$budgetUid = Invoke-Ch050Kubectl -n ch050 get pdb maintenance-api -o jsonpath='{.metadata.uid}'
if (!$budgetUid) { throw 'Missing original PDB UID' }
function Wait-Ch050Budget([int]$healthy, [int]$allowed) {
    $limit = (Get-Date).AddSeconds(180)
    do {
        $pdb = Invoke-Ch050Kubectl -n ch050 get pdb maintenance-api -o json | ConvertFrom-Json
        $labels = $pdb.spec.selector.matchLabels
        if (!$budgetUid -or $pdb.metadata.uid -ne $budgetUid -or $pdb.metadata.deletionTimestamp -or
            $labels.app -cne 'maintenance-api' -or @($labels.psobject.Properties).Count -ne 1 -or
            $pdb.spec.selector.matchExpressions -or $pdb.spec.unhealthyPodEvictionPolicy -eq 'AlwaysAllow') {
            throw 'Budget identity, selector or eviction policy changed. Reassess before draining.'
        }
        $s = $pdb.status
        if ((!$s.disruptedPods -or @($s.disruptedPods.psobject.Properties).Count -eq 0) -and $pdb.spec.minAvailable -eq 2 -and $s.observedGeneration -eq $pdb.metadata.generation -and
            $s.currentHealthy -eq $healthy -and $s.desiredHealthy -eq 2 -and
            $s.expectedPods -eq $healthy -and $s.disruptionsAllowed -eq $allowed) {
            $s | Select-Object expectedPods,currentHealthy,desiredHealthy,disruptionsAllowed
            return
        }
        Start-Sleep -Seconds 3
    } while ((Get-Date) -lt $limit)
    throw 'Budget did not converge. Inspect PDB, Pod health and pending disruptions.'
}
function Get-Ch050Worker([string]$name) {
    if ($name -notin $workers) { throw 'Unexpected target' }
    $uid = Invoke-Ch050Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
    $lab = Invoke-Ch050Kubectl get namespace ch050 -o jsonpath='{.metadata.uid}'
    $n = Invoke-Ch050Kubectl get node $name -o json | ConvertFrom-Json
    if (!$workerIds[$name] -or $n.metadata.deletionTimestamp -or
        $uid -ne $clusterUid -or $lab -ne $nsUid -or $n.metadata.uid -ne $workerIds[$name] -or
        $n.metadata.labels.'kubernetes.io/hostname' -cne $name -or
        $n.metadata.labels.'ch050-pool' -ne 'demo') { throw 'Cluster, namespace or worker changed' }
    foreach ($kindName in @('Ready','MemoryPressure','DiskPressure','PIDPressure')) {
        $state = @($n.status.conditions | Where-Object { $_.type -eq $kindName })
        $expected = if ($kindName -eq 'Ready') { 'True' } else { 'False' }
        if ($state.Count -ne 1 -or $state[0].status -ne $expected) { throw "Inspect $kindName on $name" }
    }
    return $n
}
function Get-Ch050Targets {
    $pods = Invoke-Ch050Kubectl get pods -A -l $selector --field-selector "spec.nodeName=$node" -o json | ConvertFrom-Json
    $deployment = Invoke-Ch050Kubectl -n ch050 get deployment maintenance-api -o json | ConvertFrom-Json
    $sets = Invoke-Ch050Kubectl -n ch050 get replicasets -l $selector -o json | ConvertFrom-Json
    if (!$deploymentUid -or $deployment.metadata.uid -ne $deploymentUid -or
        $deployment.metadata.deletionTimestamp) { throw 'Deployment changed during maintenance' }
    $owners = @($sets.items | Where-Object {
        $controller = @($_.metadata.ownerReferences | Where-Object controller -eq $true)
        $controller.Count -eq 1 -and $controller[0].kind -eq 'Deployment' -and
            $controller[0].uid -eq $deploymentUid -and !$_.metadata.deletionTimestamp
    } | ForEach-Object { $_.metadata.uid })
    foreach ($pod in $pods.items) {
        $owner = $pod.metadata.ownerReferences | Where-Object { $_.controller -eq $true }
        if ($pod.metadata.namespace -ne 'ch050' -or $owner.kind -ne 'ReplicaSet' -or
            $owner.uid -notin $owners -or $pod.metadata.deletionTimestamp) { throw 'Unexpected drain target' }
        $pod.metadata.uid
    }
}
Wait-Ch050Budget 2 0
$original = @(Get-Ch050Targets)
if (!$original.Count) { throw 'No eligible demo Pod on target' }
Invoke-Ch050Kubectl get pods -A --field-selector "spec.nodeName=$node" -o wide
Invoke-Ch050Kubectl -n ch050 describe pdb maintenance-api
```

With two healthy replicas and a minimum of two, the allowance is zero. This is the intended starting condition for a **blocked** eviction drill. In ordinary maintenance, stop here until capacity or health improves. The observed allowance is a snapshot, not a reservation.

## 9. Lab 6 — Cordon and demonstrate a blocked drain

Confirm both workers are healthy and were schedulable. The lab requires exclusive use of the cluster. The selector filters the Pods considered for eviction across namespaces. Cordon always affects the entire node.

```powershell
if ((Get-Ch050Worker $node).spec.unschedulable -or (Get-Ch050Worker $other).spec.unschedulable) {
    throw 'Worker already cordoned. Stop.'
}
Invoke-Ch050Kubectl cordon $node
$cordonedHere = $true
if (!(Get-Ch050Worker $node).spec.unschedulable) { throw 'Cordon not confirmed' }
$afterCordon = @(Get-Ch050Targets)
if (!$afterCordon.Count -or (Compare-Object $original $afterCordon)) { throw 'Pod identity changed' }
Test-Ch050Http
```

The original Pod UIDs should still be present. Record the cordon time in UTC. Use a short timeout for the expected rejection. This function captures a nonzero exit separately from ordinary successful commands.

```powershell
function Test-Ch050BlockedDrain {
    $PSNativeCommandUseErrorActionPreference = $false
    Wait-Ch050Budget 2 0
    if (!$cordonedHere -or !(Get-Ch050Worker $node).spec.unschedulable) { throw 'Cordon ownership missing' }
    $targets = @(Get-Ch050Targets)
    if (!$targets.Count -or (Compare-Object $original $targets)) { throw 'Review target inventory' }
    $log = & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch050 drain $node --pod-selector=$selector --ignore-daemonsets --timeout=25s 2>&1
    $code = $LASTEXITCODE
    $detail = $log -join ' '
    $detail
    if ($code -eq 0 -or $detail -notmatch 'disruption budget') { throw 'Expected PDB block not confirmed' }
}
Test-Ch050BlockedDrain
$remaining = @(Get-Ch050Targets)
if (!$remaining.Count -or (Compare-Object $original $remaining)) { throw 'Check for partial eviction' }
Wait-Ch050Budget 2 0
Test-Ch050Http
```

Expect a refusal identifying the disruption budget, followed by timeout. A timeout or HTTP 429 alone cannot identify a PDB issue. Rate limiting can also produce 429. An unexpected result requires investigation before proceeding. Leave the worker cordoned for the next step. If stopping early, review the reopening checks below.

### Restore capacity and evacuate the demo Pods

Scale the disposable Deployment from two to three replicas while retaining minAvailable 2. The cordon directs the additional Pod away from the target. Scaling is appropriate for this stateless example. Adding a database replica may require data synchronization and a separate membership procedure.

```powershell
if ((Get-Ch050Worker $other).spec.unschedulable) { throw 'Destination unavailable' }
Invoke-Ch050Kubectl -n ch050 scale deployment/maintenance-api --current-replicas=2 --replicas=3
Invoke-Ch050Kubectl -n ch050 rollout status deployment/maintenance-api --timeout=180s
Wait-Ch050Budget 3 1
Invoke-Ch050Kubectl -n ch050 get pods -o wide
Invoke-Ch050Kubectl get pods -A --field-selector "spec.nodeName=$node" -o wide
Invoke-Ch050Kubectl get pdb -A
Test-Ch050Http
```

Confirm three healthy Pods, one allowed disruption, no unexpected owners, no conflicting budget and enough room for every replacement. If the third Pod cannot schedule, inspect its events and restore capacity before retrying. Do not lower the PDB.

```powershell
if (!$cordonedHere -or !(Get-Ch050Worker $node).spec.unschedulable -or
    (Get-Ch050Worker $other).spec.unschedulable) { throw 'Worker state changed' }
$beforeDrain = @(Get-Ch050Targets)
if (!$beforeDrain.Count -or (Compare-Object $original $beforeDrain)) { throw 'Review selected Pods' }
Wait-Ch050Budget 3 1
if (!(Get-Ch050Worker $node).spec.unschedulable -or (Get-Ch050Worker $other).spec.unschedulable) {
    throw 'Worker state changed while waiting for the budget'
}
$finalTargets = @(Get-Ch050Targets)
if (!$finalTargets.Count -or (Compare-Object $original $finalTargets)) { throw 'Drain targets changed' }
$drainStart = [DateTimeOffset]::UtcNow
Invoke-Ch050Kubectl drain $node --pod-selector=$selector --ignore-daemonsets --timeout=5m
$drainEnd = [DateTimeOffset]::UtcNow
Invoke-Ch050Kubectl -n ch050 rollout status deployment/maintenance-api --timeout=180s
Wait-Ch050Budget 3 1
$after = Invoke-Ch050Kubectl -n ch050 get pods -l $selector -o json | ConvertFrom-Json
if ($after.items.Count -ne 3) { throw 'Recheck after termination completes' }
foreach ($item in $after.items) {
    $ready = $item.status.conditions | Where-Object { $_.type -eq 'Ready' }
    if ($item.spec.nodeName -ne $other -or $item.metadata.uid -in $original -or
        $item.metadata.deletionTimestamp -or $ready.status -ne 'True') { throw 'Check placement and readiness' }
}
Invoke-Ch050Kubectl get pods -A --field-selector "spec.nodeName=$node" -o wide
Invoke-Ch050Kubectl -n ch050 get endpointslices -l kubernetes.io/service-name=maintenance-api -o wide
Test-Ch050Http
```

If the target hosted two replicas, the second healthy eviction may need to wait until a replacement becomes Ready and the budget recovers. Drain can finish before replacements are healthy. Correlate endpoint addresses with the new Pods. Record remaining agents and any unselected workloads. **This is a partial drain. Do not power down this worker.** A full maintenance drain requires assessment of every workload across namespaces and removal of the lab selector from the maintenance plan.

### Verify and reopen scheduling

Simulate the maintenance interval without patching or rebooting. Confirm the same node is healthy, networking and storage agents are functional where deployed, no new isolation request exists and the Lease advances. A failed check means stop and investigate. A replacement Node with a different UID requires a new assessment.

```powershell
function Restore-Ch050Worker {
    if (!$cordonedHere) { throw 'This session did not cordon the worker' }
    $n = Get-Ch050Worker $node
    if (!$n.spec.unschedulable) { throw 'Unexpected scheduling state' }
    $unexpected = @($n.spec.taints | Where-Object {
        $null -ne $_ -and ($_.key -cne 'node.kubernetes.io/unschedulable' -or $_.effect -cne 'NoSchedule')
    })
    if ($unexpected.Count) { throw 'Inspect additional taints' }
    $one = Invoke-Ch050Kubectl -n kube-node-lease get lease $node -o json | ConvertFrom-Json
    Start-Sleep -Seconds 30
    $two = Invoke-Ch050Kubectl -n kube-node-lease get lease $node -o json | ConvertFrom-Json
    foreach ($lease in @($one,$two)) {
        $owners = @($lease.metadata.ownerReferences | Where-Object kind -eq Node)
        if ($lease.spec.holderIdentity -cne $node -or !$lease.metadata.uid -or $lease.metadata.deletionTimestamp -or $owners.Count -ne 1 -or
            $owners[0].uid -ne $workerIds[$node] -or $owners[0].name -cne $node) {
            throw 'Verify the Lease belongs to this kind worker before reopening it'
        }
    }
    if (!$one.spec.renewTime -or !$two.spec.renewTime -or $one.metadata.uid -ne $two.metadata.uid -or
        ([DateTimeOffset]$two.spec.renewTime) -le ([DateTimeOffset]$one.spec.renewTime)) {
        throw 'Review Lease evidence'
    }
    Test-Ch050Http
    $latest = Get-Ch050Worker $node
    $extra = @($latest.spec.taints | Where-Object {
        $null -ne $_ -and ($_.key -cne 'node.kubernetes.io/unschedulable' -or $_.effect -cne 'NoSchedule')
    })
    if (!$latest.spec.unschedulable -or $extra.Count) { throw 'Cordon or taints changed' }
    Invoke-Ch050Kubectl uncordon $node
    if ((Get-Ch050Worker $node).spec.unschedulable) { throw 'Uncordon not confirmed' }
}
Invoke-Ch050Kubectl get nodes -o wide
Invoke-Ch050Kubectl get pods -A --field-selector "spec.nodeName=$node" -o wide
```

After confirming the worker should accept new Pods, execute the following once. Run it only for a cordon created by this session.

```powershell
Restore-Ch050Worker
$cordonedHere = $false
Invoke-Ch050Kubectl -n ch050 get pods -o wide
Test-Ch050Http
$recoveredAt = [DateTimeOffset]::UtcNow
```

Uncordon does not rebalance existing Pods or reverse completed evictions. If a drain timed out, inventory both nodes and the Deployment before deciding whether to resume or abort. Stop the maintenance change, preserve the current budget, and reconcile any partial movement. If a failed application check prevents reopening the worker, escalate for a reviewed recovery decision. Do not automatically uncordon an unhealthy worker from a cleanup handler.

### Evaluate the observation window

Run this after a successful rehearsal. If it stopped early, preserve the available logs and report incomplete coverage. The sample window assumes synchronized UTC clocks between the workstation and kind nodes.

```powershell
Start-Sleep -Seconds 10
$observer = Invoke-Ch050Kubectl -n ch050 get pod observer -o json | ConvertFrom-Json
$clientState = @($observer.status.containerStatuses | Where-Object name -eq client)
if ($observer.metadata.uid -ne $observerUid -or $observer.metadata.deletionTimestamp -or
    $clientState.Count -ne 1 -or !$clientState[0].state.running -or !$clientState[0].containerID -or
    $clientState[0].restartCount -ne 0) {
    throw 'Observer changed. Mark coverage incomplete.'
}
$lines = @(Invoke-Ch050Kubectl -n ch050 logs observer -c client)
$endPod = Invoke-Ch050Kubectl -n ch050 get pod observer -o json | ConvertFrom-Json
$endClient = @($endPod.status.containerStatuses | Where-Object name -eq client)
if ($endPod.metadata.uid -ne $observerUid -or $endPod.metadata.deletionTimestamp -or
    $endClient.Count -ne 1 -or $endClient[0].containerID -cne $clientState[0].containerID) {
    throw 'Observer changed during log retrieval'
}
$samples = @(foreach ($line in $lines) {
    if ($line -cmatch '^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) (pass|fail)$') {
        $stamp = [DateTimeOffset]::Parse($Matches[1])
        if ($stamp -ge $windowStart) {
            [pscustomobject]@{ Time = $stamp; Result = $Matches[2] }
        }
    } else { throw 'Malformed observer record. Preserve logs and investigate.' }
})
if (!$samples.Count -or !$drainStart -or !$drainEnd -or !$recoveredAt -or
    !$windowStart -or $windowStart -ge $drainStart -or $drainStart -gt $drainEnd -or
    $drainEnd -gt $recoveredAt -or ($samples[0].Time - $windowStart).TotalSeconds -gt 10 -or
    $samples[0].Time -ge $drainStart -or $samples[-1].Time -le $recoveredAt) {
    throw 'Incomplete coverage. Preserve the raw observations.'
}
for ($i = 1; $i -lt $samples.Count; $i++) {
    $gap = ($samples[$i].Time - $samples[$i - 1].Time).TotalSeconds
    if ($gap -le 0 -or $gap -gt 10) { throw 'Check clock changes or gaps in observer logs' }
}
$failed = @($samples | Where-Object { $_.Result -eq 'fail' })
$failed
[pscustomobject]@{
    First = $samples[0].Time
    Last = $samples[-1].Time
    DrainStart = $drainStart
    DrainEnd = $drainEnd
    Attempts = $samples.Count
    Failures = $failed.Count
    SuccessPercent = [math]::Round(100 * ($samples.Count - $failed.Count) / $samples.Count, 2)
}
```

Require samples before drain and after recovery. The ten-second gap limit is a local exercise threshold. If a gap exceeds it, retain the raw evidence and report incomplete coverage. Investigate unexplained gaps, failed samples and clock discrepancies. For example, 118 successes in 120 attempts yield 98.33% sampled success. Two failed attempts cannot establish the outage duration. Even 100% does not prove uninterrupted service between samples. This observer cannot measure p99 latency or transaction correctness.

## 10. Lab 7 — Combined admission and storage incident tabletop

Use this synthetic record independently of the kind exercise. No live certificates or databases are changed.

| UTC | Observation |
|---|---|
| 09:00 | Provider reports the control-plane upgrade complete. Existing API replicas still serve requests. |
| 09:03 | A database replacement already admitted by the API is Pending with a volume node affinity conflict. No eligible worker in its zone has enough capacity. |
| 09:05 | A healthy database member on a cordoned worker cannot be evicted. The matching PDB shows zero allowed disruptions. |
| 09:07 | After a webhook issuer change, a new application ReplicaSet reports FailedCreate with an unknown-authority error. No replacement Pod exists. |
| 09:09 | The maintenance window has 11 minutes left. No recovery evidence has arrived. |

**Decision exercise.** Identify which object never existed, which object failed scheduling and which operation the PDB blocked. Decide whether to continue worker maintenance, uncordon the worker or force storage detachment.

### Worked response

1. Hold the upgrade and preserve healthy serving replicas. The provider's success signal covers only the control-plane step. Assign parallel owners for admission, storage and database health.
2. The application Pod failed admission. Match the ReplicaSet event to the webhook entry, effective CA bundle, expected SAN and chain served by each backend. Confirm the issuer change was authorized and repair trust through the owning operator. Verify both allowed and prohibited requests before resuming.
3. The database replacement exists but has no placement. A volume node affinity conflict precedes attachment. Compare the claim, PV node affinity, candidate zones and effective requests. Restore eligible capacity. Investigate CSI attachment only if a scheduled Pod subsequently reports an attachment failure.
4. The PDB blocked another voluntary eviction. Confirm quorum, replication, writer identity and fencing requirements with the database owner. Do not bypass the budget or detach a potentially active volume to meet the deadline.
5. If aborting, confirm the original cordon owner, current node identity, Lease progress, health and operational restrictions before reopening scheduling. Uncordon cannot undo prior evictions. If the owner or safety state is unknown, keep the hold and escalate.
6. Resume only with healthy replacements, restored disruption allowance for the next operation, verified database transactions and service indicators within the approved observation criteria. The record provides no recovery time. Document the incident as unresolved.

For a failed control-plane change, verify the provider's current rollback eligibility and deadline. Plan a supported forward repair or rebuild if reversal is unavailable. Application rollout undo cannot revert control-plane versions, PKI or stored data.

## 11. Production execution runbook

### Phase A — Preflight

1. Identify cluster, provider, release channel, source/target version and upgrade hop.
2. Review Kubernetes version skew, deprecated APIs, CRDs and add-on compatibility.
3. Confirm backup and restore tests, database quorum and storage topology.
4. Check PDBs, spare capacity, node pool surge and zone placement.
5. Inventory certificates, admission webhooks, workload identities and renewal owners.
6. Define baseline SLOs, error budget, alerting, on-call coverage and rollback authority.
7. Complete staging upgrade and obtain approvals.

### Phase B — Control plane and add-ons

1. Begin the approved maintenance window and change bridge.
2. Complete prerequisite add-on and API migrations before the provider-specific control-plane procedure.
3. Validate API server availability, authentication, RBAC and admission.
4. Complete the remaining add-on changes in the supported order.
5. Confirm networking, storage, DNS, ingress, autoscaling and observability.
6. Stop if admission, storage or application SLOs regress.

### Phase C — Worker node pools

1. Choose one approved worker/pool segment.
2. Confirm PDB allowance, quorum and replacement capacity.
3. Follow the provider’s evacuation procedure for all eligible workloads. Use the Eviction API for manual drains. Never treat the filtered lab command as a full evacuation.
4. Replace or upgrade the worker using the provider's supported workflow.
5. Verify Node Ready, fresh Lease, kubelet/runtime/CNI/CSI and application health.
6. For an in-place change, uncordon only a healthy node cleared for service. For replacement, validate the new identity and scheduling state.
7. Continue gradually, observing SLOs between batches.

### Phase D — Acceptance and closure

1. Verify API server and kubelet versions are within supported skew.
2. Confirm Deployments, StatefulSets, DaemonSets, Jobs and admission.
3. Test DNS, Service routing, ingress, network policies and volume operations.
4. Verify database reads/writes, replication, quorum and backup continuity.
5. Validate TLS, workload identity and security policies.
6. Confirm metrics, logs, tracing and alerts remain available.
7. Observe production SLIs for the agreed period and document actual change results.

## 12. Abort, rollback and recovery decision matrix

| Failure | Immediate action | Safe recovery path |
|---|---|---|
| Control-plane API degraded | Freeze further stages | Provider-supported forward-fix or cluster recovery |
| Webhook blocks Pod admission | Inspect cert/CA, service and controller | Repair webhook trust/controller |
| PDB blocks drain | Do not bypass automatically | Restore healthy replicas/add capacity |
| Stateful quorum at risk | Stop eviction | DB-approved failover/recovery |
| PV cannot attach | Preserve identity and volume ownership | Fix zone/CSI/attach constraints |
| Node NotReady after replacement | Keep node out of scheduling | Runtime/CNI/kubelet/provider investigation |
| Application error budget breached | Halt upgrade | Restore healthy capacity and service |
| Certificate trust mismatch | Stop rotation | Staged trust correction with validation |

**Do not confuse rollback of a Deployment with rollback of Kubernetes control-plane binaries, PKI or etcd state.** These have distinct recovery procedures and may not be reversible in place.

## 13. Capstone evidence package

Keep separate evidence for staging observations, local rehearsal and actual production execution. Include the following items for technical review.

- **Cluster inventory:** version, provider, node pools, topology, runtime, Node conditions and Lease status.
- **Compatibility register:** target release, deprecated APIs, CRDs, CNI/CSI/DNS/admission/ingress versions.
- **Stateful readiness:** backup restore evidence, RPO/RTO, quorum, PV topology and PDB assessment.
- **PKI inventory:** certificate owners, expiry, trust chains, webhook and ingress renewal paths.
- **Maintenance record:** node selection, preflight, cordon/drain output, replacement readiness, uncordon decision.
- **Application acceptance:** Ready replicas, endpoints, customer-facing error/latency metrics, database transactions.
- **Incident report:** failed admission/drain scenario, root-cause hypothesis, mitigation, prevention and ownership.
- **Change closeout:** actual duration, observed impact, exceptions, pending actions and approvals.

## 14. Part 10 acceptance checklist

- [ ] Chapter 046: Node architecture, conditions, Leases and capacity reviewed.
- [ ] Chapter 047: Blocked eviction, capacity increase and selector-limited drain verified.
- [ ] Chapter 048: version-skew, deprecated API and add-on compatibility assessed.
- [ ] Chapter 049: certificate and admission webhook trust reviewed.
- [ ] Supported target version and provider upgrade path verified.
- [ ] Backup and **restore** evidence documented.
- [ ] Stateful quorum and PV zone/attachment safety assessed.
- [ ] Spare capacity and PDB allowance confirmed.
- [ ] Rehearsal node restored to its intended scheduling state.
- [ ] Combined admission and storage incident tabletop completed.
- [ ] Application SLO acceptance and observation plan documented.
- [ ] Independent technical review and actual lab execution completed before marking Lab Validated.

**Part 10 writing milestone:** Chapters 046–050 drafted. Documentation and offline checks complete. Live validation and independent technical review remain pending.

## 15. Cleanup

Labs 1–4 and 7 require no cluster cleanup. Save the observer samples, UTC timestamps and sanitized results outside the disposable cluster. Confirm Docker context, cluster membership, Kubernetes identity and the state of both workers. Deleting this private cluster removes every workload on it. Do not reuse these steps on a shared cluster.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch050)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 3 -or (Compare-Object $allNames $nodes)) {
    throw 'Unexpected membership'
}
foreach ($worker in $workers) {
    if ((Get-Ch050Worker $worker).spec.unschedulable) { throw 'Review scheduling state' }
}
Invoke-Ch050Kubectl get pods -A
Invoke-Ch050Kubectl -n ch050 get 'deployment,pdb,service'
```

Proceed only when the inventory matches this disposable exercise.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch050-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch050 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remainingClusters = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remainingClusters -contains 'k8s-admin-ch050') { throw 'Verify removal' }
```

Keep the lab kubeconfig private. If it remains, confirm the path before removing only that file. A failed or interrupted setup requires a separate inventory check before disposal.

## 16. References

- [kind cluster configuration](https://kind.sigs.k8s.io/docs/user/configuration/)
- [kubectl drain selectors and flags](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_drain/)
- [API-initiated eviction](https://kubernetes.io/docs/concepts/scheduling-eviction/api-eviction/)
- [Admission webhook TLS](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/)
- [Kubernetes Nodes](https://kubernetes.io/docs/concepts/architecture/nodes/)
- [Safely Drain a Node](https://kubernetes.io/docs/tasks/administer-cluster/safely-drain-node/)
- [Disruptions and PodDisruptionBudgets](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Kubernetes Version Skew Policy](https://kubernetes.io/releases/version-skew-policy/)
- [Kubernetes Deprecation Guide](https://kubernetes.io/docs/reference/using-api/deprecation-guide/)
- [Kubernetes PKI](https://kubernetes.io/docs/setup/best-practices/certificates/)
- [Kubeadm Certificate Management](https://kubernetes.io/docs/tasks/administer-cluster/kubeadm/kubeadm-certs/)
- [EKS Update Cluster](https://docs.aws.amazon.com/eks/latest/userguide/update-cluster.html)
- [AKS Upgrade Cluster](https://learn.microsoft.com/en-us/azure/aks/upgrade-options)
- [GKE Cluster Upgrades](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/cluster-upgrades)

---

[← Previous · 049](049-certificate-management-and-rotation.md) · [Chapter index](../README.md) · [Next · Chapter 051 — High Availability Control Plane Design →](051-high-availability-control-plane-design.md)
