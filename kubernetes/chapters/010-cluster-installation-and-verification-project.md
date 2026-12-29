# Chapter 010 — Cluster Installation and Verification Project

**Track:** Kubernetes Administration · **Part:** 02 — Cluster Installation and Setup · **Level:** Intermediate · **Status:** Draft — project execution and acceptance pending

## 1. Project overview

This is the **Part 02 capstone**. Build a reproducible local Kubernetes cluster, verify its control plane, nodes, container runtime, CNI, DNS, scheduling, Service networking, and workload recovery, and produce an evidence-based acceptance report.

**Primary path:** Windows PowerShell + Docker Desktop + kind, with a **one-control-plane, two-worker** topology. This is a local functional lab, **not a highly available production control plane**.

**Optional extension:** Repeat only the applicable read-only checks on the Chapter 008 VMs. That topology has one worker and cannot satisfy this project’s two-worker placement requirements. Do not run failure injection against a shared, staging, or production cluster.

## 2. Learning objectives

1. Define installation acceptance criteria before provisioning.
2. Provision a repeatable multi-node Kubernetes lab and verify cluster identity.
3. Validate control-plane readiness, node conditions, kubelet/runtime metadata, CNI, CoreDNS, Pod DNS, and Service endpoints.
4. Test scheduling, rolling updates, reconciliation, and a controlled worker drain.
5. Capture troubleshooting evidence and identify failed acceptance gates.
6. Cleanly restore cluster state and document rollback.
7. Produce a final installation handover report with pass/fail evidence.

## 3. Architecture and success criteria

The control plane runs the API server and a single etcd member. The two workers each host one web replica. The client stays on worker 2 while you drain worker 1. All three nodes share the Docker host.

**Predict the result.** If worker 1 becomes unschedulable, can the second replica move to worker 2? Required anti-affinity prevents that placement even when worker 2 has free CPU and memory. Record the scheduling evidence before restoring worker 1.

### Acceptance matrix

| ID | Verification | Passing condition |
|---|---|---|
| A01 | Cluster identity | Dedicated context `kind-k8s-admin-ch010` and all three expected node names verified |
| A02 | Node health | 3 nodes report Ready |
| A03 | Control plane | API readiness succeeds; static control-plane Pods healthy |
| A04 | Runtime | Each node reports compatible kubelet and container runtime |
| A05 | CNI | CNI agents healthy; Pods receive IPs |
| A06 | DNS | Internal Service FQDN resolves from a test Pod |
| A07 | Service | ClusterIP Service has ready endpoints and serves HTTP |
| A08 | Scheduling | 2 application replicas placed across 2 worker nodes |
| A09 | Reconciliation | Deleted application Pod replaced; 2/2 Ready restored |
| A10 | Rolling update | Template annotation rolls out and is reverted, with 2/2 Ready and HTTP success after each operation |
| A11 | Planned maintenance | Drain completes, one ready replica remains and a replacement is unschedulable until uncordon |
| A12 | Recovery/cleanup | Worker schedulable again, 2/2 Ready and HTTP verified before cleanup, cluster removal confirmed |

**Note:** This lab does not prove zero downtime, zone-level resilience, control-plane HA, data durability, or production readiness. Those require separate acceptance tests.

## 4. Prerequisites and safety

Use Windows PowerShell with Docker Desktop, `kind`, and `kubectl`. Recommended workstation headroom: approximately 6 CPUs, 10 GiB free RAM, and 20 GiB disk, subject to image size and Docker configuration.

```powershell
docker context show
docker version
docker info --format '{{.OSType}}'
kind version
kubectl version --client
```

**Expected:** Docker reports `linux`; tools are available. Do not proceed if resources are insufficient.

**Safety:** The commands below create and delete Pods, drain a worker, and delete the disposable cluster. Use only the explicitly named kind context. Never substitute a production context or run the drain step on EKS, AKS, GKE, or shared clusters.

Use a local Docker engine and a fresh private directory outside Git. Keep this PowerShell session open. Stop on unexpected errors. Record the kind node image and application image IDs because mutable tags can change between runs. For exact repetition, use approved image digests.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch010') { throw 'Check existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch010 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
function Invoke-Ch010Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch010 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
function Assert-Ch010Cluster {
    if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT -or $env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker') { throw 'Docker environment changed' }
    $plane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch010-control-plane
    if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $plane -cne $originalControlPlane) { throw 'Control plane changed' }
    $current = docker context show
    if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Check Docker context' }
    $expected = @('k8s-admin-ch010-control-plane','k8s-admin-ch010-worker','k8s-admin-ch010-worker2')
    $nodes = @(Invoke-Ch010Kubectl get nodes -o 'custom-columns=NAME:.metadata.name' --no-headers)
    if ($nodes.Count -ne 3 -or (Compare-Object $expected $nodes)) { throw 'Unexpected lab nodes' }
}
```

## 5. Lab A — Provision a reproducible cluster

### Step A1 — Create the kind configuration

```powershell
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
  - role: worker
  - role: worker
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\kind-ch010.yaml
```

### Step A2 — Create and verify identity

```powershell
kind create cluster --name k8s-admin-ch010 --config .\kind-ch010.yaml --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch010-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
kubectl --kubeconfig $labConfig config current-context
Assert-Ch010Cluster
Invoke-Ch010Kubectl wait --for=condition=Ready node/k8s-admin-ch010-control-plane node/k8s-admin-ch010-worker node/k8s-admin-ch010-worker2 --timeout=180s
Invoke-Ch010Kubectl get nodes --show-labels
Invoke-Ch010Kubectl get nodes -o wide
kind get clusters
```

**Expected:** the current context is `kind-k8s-admin-ch010` and three nodes become Ready.

**Stop condition:** If the context is wrong or fewer than three nodes become Ready, capture events and resolve before continuing.

### Step A3 — Capture baseline evidence

```powershell
Invoke-Ch010Kubectl version
docker inspect --format '{{.Config.Image}}' k8s-admin-ch010-control-plane
Invoke-Ch010Kubectl cluster-info
Invoke-Ch010Kubectl get --raw /readyz
Invoke-Ch010Kubectl get nodes -o wide
Invoke-Ch010Kubectl -n kube-system get pods -o wide
Invoke-Ch010Kubectl -n kube-system get daemonsets
Invoke-Ch010Kubectl get nodes -o custom-columns='NAME:.metadata.name,KUBELET:.status.nodeInfo.kubeletVersion,RUNTIME:.status.nodeInfo.containerRuntimeVersion'
```

Expect `ok` and Ready mirror Pods for the API server, scheduler, controller manager and etcd. Compare kubelet versions with the server and record the runtime on each node. In default kind, verify the kindnet and kube-proxy DaemonSets have three ready instances each. Inspect actual networking components if the configuration differs.

For evidence, redirect **non-sensitive** command output to local files as needed. Do not publish kubeconfig credentials or tokens.

## 6. Lab B — Deploy a topology-aware workload

### Step B1 — Create Namespace, Deployment and Service

The Deployment uses required Pod anti-affinity to place its two replicas on **different worker nodes**. Node affinity excludes the labeled control plane. Verify that only the control-plane node has the `node-role.kubernetes.io/control-plane` label. Create the namespace first because a server dry run cannot persist it for subsequent requests. The rolling strategy trades one available replica for room to replace Pods, as explained in Lab E.

```powershell
@'
apiVersion: v1
kind: Namespace
metadata:
  name: ch010
  labels:
    training: kubernetes-admin
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\ch010-namespace.yaml

Invoke-Ch010Kubectl apply --dry-run=server -f .\ch010-namespace.yaml
Invoke-Ch010Kubectl apply -f .\ch010-namespace.yaml
Invoke-Ch010Kubectl wait '--for=jsonpath={.status.phase}=Active' namespace/ch010 --timeout=60s

@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch010
spec:
  replicas: 2
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 0
      maxUnavailable: 1
  selector:
    matchLabels:
      app: web
  template:
    metadata:
      labels:
        app: web
    spec:
      affinity:
        nodeAffinity:
          requiredDuringSchedulingIgnoredDuringExecution:
            nodeSelectorTerms:
              - matchExpressions:
                  - key: node-role.kubernetes.io/control-plane
                    operator: DoesNotExist
        podAntiAffinity:
          requiredDuringSchedulingIgnoredDuringExecution:
            - labelSelector:
                matchLabels:
                  app: web
              topologyKey: kubernetes.io/hostname
      containers:
        - name: nginx
          image: nginx:stable
          ports:
            - name: http
              containerPort: 80
          readinessProbe:
            httpGet:
              path: /
              port: http
            initialDelaySeconds: 2
            periodSeconds: 5
          resources:
            requests:
              cpu: 50m
              memory: 64Mi
            limits:
              cpu: 500m
              memory: 256Mi
---
apiVersion: v1
kind: Service
metadata:
  name: web
  namespace: ch010
spec:
  selector:
    app: web
  ports:
    - name: http
      port: 80
      targetPort: http
  type: ClusterIP
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\ch010-workload.yaml

Invoke-Ch010Kubectl apply --dry-run=server -f .\ch010-workload.yaml
Invoke-Ch010Kubectl apply -f .\ch010-workload.yaml
Invoke-Ch010Kubectl -n ch010 rollout status deployment/web --timeout=240s
Invoke-Ch010Kubectl -n ch010 get pods -o wide
```

**Expected:** two Ready NGINX Pods on separate worker nodes. If a Pod remains Pending, inspect `FailedScheduling` events and confirm the expected node labels and worker capacity.

### Step B2 — Inspect scheduling and endpoints

```powershell
Invoke-Ch010Kubectl -n ch010 describe deployment web
Invoke-Ch010Kubectl -n ch010 get pods -l app=web -o custom-columns='NAME:.metadata.name,NODE:.spec.nodeName,IP:.status.podIP'
Invoke-Ch010Kubectl -n ch010 get endpointslices -l kubernetes.io/service-name=web -o yaml
```

**Expected:** Pod placement spans the two workers, and the Service has two ready endpoints.

## 7. Lab C — Verify CoreDNS, CNI, and Service connectivity

### Step C1 — Inspect cluster networking

```powershell
Invoke-Ch010Kubectl -n kube-system get service kube-dns -o wide
Invoke-Ch010Kubectl -n kube-system get deployment coredns
Invoke-Ch010Kubectl -n kube-system get daemonsets
Invoke-Ch010Kubectl get nodes -o 'custom-columns=NAME:.metadata.name,CIDR:.spec.podCIDR'
```

**Expected:** CoreDNS is healthy, kube-dns has a ClusterIP, and node Pod CIDRs are visible. CNI implementation details vary by kind version.

### Step C2 — Create a test client

Pin the unmanaged client to worker 2. This keeps it off the drain target and lets it test the remote backend on worker 1. Confirm the hostname label in A2 before applying.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: client
  namespace: ch010
spec:
  nodeSelector:
    kubernetes.io/hostname: k8s-admin-ch010-worker2
  containers:
    - name: busybox
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\ch010-client.yaml

Invoke-Ch010Kubectl apply -f .\ch010-client.yaml
Invoke-Ch010Kubectl -n ch010 wait --for=condition=Ready pod/client --timeout=180s
```

### Step C3 — Verify DNS and HTTP

For this selector-based Service, compare the set of ready, non-terminating Pod UIDs across all EndpointSlices with the expected Pods. A target can appear in more than one slice during an update. The helper counts each UID once. It requires an explicit ready condition for this lab. HTTP is a separate check of the actual traffic path.

```powershell
function Assert-Ch010Endpoints([string[]]$ExpectedUids) {
    if (!$ExpectedUids -or $ExpectedUids -contains '') { throw 'Missing expected Pod UID' }
    for ($attempt = 0; $attempt -lt 15; $attempt++) {
        $slices = (Invoke-Ch010Kubectl --request-timeout=10s -n ch010 get endpointslices -l kubernetes.io/service-name=web -o json | ConvertFrom-Json).items
        $ids = @(foreach ($slice in $slices) {
            foreach ($ep in $slice.endpoints) {
                if ($ep.conditions.ready -eq $true -and !$ep.conditions.terminating) {
                    if ($ep.targetRef.kind -ne 'Pod' -or !$ep.targetRef.uid) { throw 'Unexpected web endpoint target' }
                    $ep.targetRef.uid
                }
            }
        })
        $unique = @($ids | Sort-Object -Unique)
        if ($unique.Count -eq $ExpectedUids.Count -and !(Compare-Object $ExpectedUids $unique)) { return }
        Start-Sleep -Seconds 2
    }
    throw 'Ready Service targets did not converge to the expected Pod UIDs. Inspect the slices and repeat the observation.'
}
function Test-Ch010Web {
    Invoke-Ch010Kubectl -n ch010 get deployment web
    Invoke-Ch010Kubectl -n ch010 get pods -l app=web -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,NODE:.spec.nodeName,READY:.status.containerStatuses[0].ready,IMAGE:.status.containerStatuses[0].imageID'
    Invoke-Ch010Kubectl -n ch010 get endpointslices -l kubernetes.io/service-name=web -o yaml
    Invoke-Ch010Kubectl -n ch010 exec client '--' wget -T 8 -S -O - http://web/
}
Invoke-Ch010Kubectl -n ch010 get pods -o wide
Invoke-Ch010Kubectl -n ch010 exec client '--' cat /etc/resolv.conf
Invoke-Ch010Kubectl -n ch010 exec client '--' nslookup web.ch010.svc.cluster.local.
$serviceIP = Invoke-Ch010Kubectl -n ch010 get service web -o jsonpath='{.spec.clusterIP}'
Invoke-Ch010Kubectl -n ch010 exec client '--' wget -T 8 -S -O - "http://$serviceIP/"
$remote = Invoke-Ch010Kubectl -n ch010 get pods -l app=web --field-selector spec.nodeName=k8s-admin-ch010-worker -o jsonpath='{.items[0].status.podIP}'
if (!$remote) { throw 'Check placement on worker 1' }
Invoke-Ch010Kubectl -n ch010 exec client '--' wget -T 8 -S -O - "http://$remote/"
Test-Ch010Web
```

Compare the DNS answer with the ClusterIP. Expect HTTP 200 and the NGINX page on all three paths. The direct request from worker 2 to worker 1 checks one cross-node path. The numeric Service request bypasses DNS. The final request uses both DNS and Service forwarding. In each healthy baseline, match two ready EndpointSlice addresses to the two Pod IPs.

## 8. Lab D — Test reconciliation

Record both UIDs. Delete only a disposable web Pod and wait for two ready replicas with one new UID. A Deployment status read immediately after deletion can still contain the old count.

```powershell
$before = (Invoke-Ch010Kubectl -n ch010 get pods -l app=web -o json | ConvertFrom-Json).items
$stable = @($before | Where-Object {
    $_.metadata.uid -and !$_.metadata.deletionTimestamp -and
    @($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }).Count -eq 1
})
if ($before.Count -ne 2 -or $stable.Count -ne 2) { throw 'Wait for 2 Ready Pods with no deletion in progress, then repeat the baseline.' }
$before.metadata | Select-Object name,uid
$pod = $before[0].metadata.name
Invoke-Ch010Kubectl -n ch010 delete pod $pod --timeout=90s
$restored = $false
for ($i = 0; $i -lt 36; $i++) {
    $after = (Invoke-Ch010Kubectl -n ch010 get pods -l app=web -o json | ConvertFrom-Json).items
    $new = @($after | Where-Object { $_.metadata.uid -notin $before.metadata.uid })
    $ready = @($after | Where-Object { !$_.metadata.deletionTimestamp -and
            @($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }).Count -eq 1 })
    if ($before[0].metadata.uid -notin $after.metadata.uid -and $after.Count -eq 2 -and $new.Count -eq 1 -and $ready.Count -eq 2) {
        $restored = $true
        break
    }
    Start-Sleep -Seconds 5
}
if (!$restored) { throw 'Inspect replacement and scheduling events' }
Test-Ch010Web
```

Record the old and new UIDs and confirm placement remains split. One successful request after recovery cannot establish uninterrupted service.

## 9. Lab E — Controlled rolling update and rollback

### Step E1 — Predict the rollout

For two replicas, the default 25% maximum unavailable rounds **down to zero** and 25% maximum surge rounds **up to one**. A third Pod cannot fit because the two existing Pods occupy both eligible hostnames. The controller cannot remove a healthy replica under that default availability requirement.

Lab B explicitly sets zero surge and one unavailable. The controller can retire an old replica first. Once its hostname becomes available, a replacement can schedule there. This deliberately permits a period with only one ready backend.

```powershell
Invoke-Ch010Kubectl -n ch010 rollout history deployment/web
$baseline = Invoke-Ch010Kubectl -n ch010 get deployment web -o json | ConvertFrom-Json
$revision = $baseline.metadata.annotations.'deployment.kubernetes.io/revision'
if ($revision -notmatch '^[1-9][0-9]*$' -or !$baseline.metadata.uid) { throw 'Check the baseline revision and UID' }
Invoke-Ch010Kubectl -n ch010 get deployment web -o yaml
```

Record the initial template and revision. This exercise assumes no concurrent changes.

### Step E2 — Change the Pod template

Use a patch file to preserve JSON quoting across PowerShell versions. The annotation changes the template without requesting a different image tag.

```powershell
'{"spec":{"template":{"metadata":{"annotations":{"training.example.com/revision":"2"}}}}}' |
    Set-Content -ErrorAction Stop -Encoding ascii .\ch010-patch.json
Invoke-Ch010Kubectl -n ch010 patch deployment web --type=merge --patch-file .\ch010-patch.json
Invoke-Ch010Kubectl -n ch010 rollout status deployment/web --timeout=240s
Invoke-Ch010Kubectl -n ch010 rollout history deployment/web
Invoke-Ch010Kubectl -n ch010 get deployment web -o yaml
Test-Ch010Web
```

Verify the annotation, a new revision, two Ready replicas on different workers and HTTP 200. Compare the actual image IDs with the baseline. The annotation value is independent of the history revision number.

### Step E3 — Rehearse rollback

After recording the change, restore the explicit baseline revision from E1. Stop if the old ReplicaSet was pruned or any other operator has changed the Deployment. If it stalled, capture events and confirm the previous revision is the intended target first.

```powershell
$live = Invoke-Ch010Kubectl -n ch010 get deployment web -o json | ConvertFrom-Json
if (!$baseline.metadata.uid -or $live.metadata.uid -cne $baseline.metadata.uid -or $revision -notmatch '^[1-9][0-9]*$' -or
    $live.spec.template.metadata.annotations.'training.example.com/revision' -cne '2') { throw 'Check the target and intended history entry' }
Invoke-Ch010Kubectl -n ch010 rollout undo deployment/web --to-revision=$revision
Invoke-Ch010Kubectl -n ch010 rollout status deployment/web --timeout=240s
Invoke-Ch010Kubectl -n ch010 get deployment web -o yaml
Test-Ch010Web
```

Verify the template annotation is absent again, both replicas are ready and HTTP succeeds. Rolling back the template can create another history revision. A failed update followed by a successful rollback still requires recording the original failure.

## 10. Lab F — Controlled worker drain and recovery

### Step F1 — Inspect the target

```powershell
Assert-Ch010Cluster
$target = 'k8s-admin-ch010-worker'
Invoke-Ch010Kubectl get nodes
Invoke-Ch010Kubectl get pods -A --field-selector "spec.nodeName=$target" -o wide
Invoke-Ch010Kubectl get pdb -A
$core = Invoke-Ch010Kubectl get --raw /api/v1 | ConvertFrom-Json
$eviction = @($core.resources | Where-Object { $_.name -eq 'pods/eviction' -and $_.verbs -contains 'create' })
if ($eviction.Count -ne 1) { throw 'Eviction subresource not confirmed. Stop before drain.' }
Invoke-Ch010Kubectl -n ch010 get pods -o wide
```

Proceed only if both workers are schedulable, each hosts one ready web Pod, the client is on worker 2 and the target contains only expected disposable workloads. Inspect any disruption budgets and local storage. Stop for unexpected Pods or data. A drain cordons the node and attempts eviction. It does not wait for replacement replicas to become available.

### Step F2 — Observe the capacity limit and restore scheduling

Run this block as a unit. Verify the cluster supports the Eviction API first. Drain uses eviction when supported and can otherwise fall back to deletion, which bypasses disruption budgets. The finally block attempts to restore scheduling even if a check fails. Keep the session open.

```powershell
Assert-Ch010Cluster
if ($target -ne 'k8s-admin-ch010-worker') { throw 'Unexpected drain target' }
$node = Invoke-Ch010Kubectl get node $target -o json | ConvertFrom-Json
if (!$node.metadata.uid -or $node.spec.unschedulable) { throw 'Check worker identity and schedulability' }
$initial = (Invoke-Ch010Kubectl -n ch010 get pods -l app=web -o json | ConvertFrom-Json).items
$ready = @($initial | Where-Object {
    $_.metadata.uid -and !$_.metadata.deletionTimestamp -and
    @($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }).Count -eq 1
})
$workers = @($target,'k8s-admin-ch010-worker2')
if ($initial.Count -ne 2 -or $ready.Count -ne 2 -or (Compare-Object $workers @($ready.spec.nodeName))) { throw 'Check baseline placement' }
$keep = ($ready | Where-Object { $_.spec.nodeName -ne $target }).metadata.uid
Assert-Ch010Endpoints -ExpectedUids @($ready.metadata.uid)
try {
    Invoke-Ch010Kubectl drain $target --ignore-daemonsets --timeout=180s
    for ($i = 0; $i -lt 15; $i++) {
        $items = (Invoke-Ch010Kubectl -n ch010 get pods -l app=web -o json | ConvertFrom-Json).items
        $blocked = @($items | Where-Object { $_.metadata.uid -and $_.metadata.uid -notin $initial.metadata.uid -and
            !$_.spec.nodeName -and $_.status.phase -eq 'Pending' -and !$_.metadata.deletionTimestamp -and
            @($_.status.conditions | Where-Object { $_.type -eq 'PodScheduled' -and $_.status -eq 'False' -and $_.reason -eq 'Unschedulable' }).Count -eq 1 })
        if ($blocked.Count -eq 1 -and $items.Count -eq 2) { break }
        Start-Sleep -Seconds 2
    }
    Invoke-Ch010Kubectl get nodes
    Invoke-Ch010Kubectl -n ch010 get pods -l app=web -o wide
    Invoke-Ch010Kubectl -n ch010 describe pods -l app=web
    Invoke-Ch010Kubectl -n ch010 get events --sort-by=.metadata.creationTimestamp
    $survivors = @($items | Where-Object {
        $_.metadata.uid -ceq $keep -and !$_.metadata.deletionTimestamp -and $_.spec.nodeName -eq 'k8s-admin-ch010-worker2' -and
        @($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }).Count -eq 1
    })
    if ($items.Count -ne 2 -or $blocked.Count -ne 1 -or $survivors.Count -ne 1) {
        throw 'A11 inconclusive. Capture one Ready survivor and one unschedulable replacement before marking a pass.'
    }
    Assert-Ch010Endpoints -ExpectedUids @($survivors[0].metadata.uid)
    Test-Ch010Web
} finally {
    $now = Invoke-Ch010Kubectl get node $target -o json | ConvertFrom-Json
    if ($now.metadata.uid -cne $node.metadata.uid) { throw 'Worker identity changed. Inspect manually.' }
    if ($now.spec.unschedulable) { Invoke-Ch010Kubectl uncordon $target }
}
```

Look for SchedulingDisabled, one ready backend and a Pending replacement with a scheduling reason consistent with anti-affinity and the cordon. The control plane is excluded by node affinity. If the evidence was captured too early, mark A11 inconclusive. If a budget, unmanaged Pod or local storage blocks eviction, record Blocked and investigate. Do not bypass the safeguards.

### Step F3 — Confirm recovery

If the block was interrupted, inspect the node and run the uncordon command in section 14 if the lab left it cordoned.

```powershell
Invoke-Ch010Kubectl get nodes
Invoke-Ch010Kubectl -n ch010 rollout status deployment/web --timeout=240s
Invoke-Ch010Kubectl -n ch010 wait --for=condition=Ready pod -l app=web --timeout=180s
$recovered = (Invoke-Ch010Kubectl -n ch010 get pods -l app=web -o json | ConvertFrom-Json).items
$workers = @('k8s-admin-ch010-worker','k8s-admin-ch010-worker2')
$currentReady = @($recovered | Where-Object {
    $_.metadata.uid -and !$_.metadata.deletionTimestamp -and
    @($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }).Count -eq 1
})
if ($recovered.Count -ne 2 -or $currentReady.Count -ne 2 -or (Compare-Object $workers @($recovered.spec.nodeName))) {
    throw 'A12 requires a web Pod on each worker'
}
Assert-Ch010Endpoints -ExpectedUids @($recovered.metadata.uid)
Test-Ch010Web
```

Confirm both workers are schedulable, two ready endpoints are back on distinct workers and HTTP succeeds. A PodDisruptionBudget can limit voluntary evictions. It cannot add a third eligible hostname.

## 11. Troubleshooting decision tree

| Observation | First investigation |
|---|---|
| API unreachable | Check the configuration file, endpoint, control-plane containers and etcd. |
| Node NotReady | Check kubelet, runtime, CNI and pressure conditions. |
| Pending without a node | Inspect scheduler events, placement constraints and available capacity. |
| Assigned but still starting | Check the sandbox, mounts and image pull events. |
| DNS failure | Compare client resolver settings, the DNS Service and CoreDNS health. |
| DNS succeeds but HTTP fails | Compare Pod IP and ClusterIP results, readiness, selectors and target ports. |
| Drain blocked | Inspect disruption budgets, unmanaged Pods and local data before changing anything. |

Useful commands:

```powershell
Invoke-Ch010Kubectl get nodes -o wide
Invoke-Ch010Kubectl get pods -A -o wide
Invoke-Ch010Kubectl get events -A --sort-by=.metadata.creationTimestamp
Invoke-Ch010Kubectl -n ch010 describe deployment web
Invoke-Ch010Kubectl -n ch010 get endpointslices -l kubernetes.io/service-name=web -o yaml
Invoke-Ch010Kubectl -n kube-system logs deployment/coredns --tail=100
```

Capture evidence before deleting Pods or restarting components. Avoid unreviewed control-plane or CNI changes during diagnosis.

## 12. Evidence and handover report template

Create a local report after executing the project:

```markdown
# Chapter 010 Cluster Installation Acceptance Report

Date/time:
Operator:
Environment: Disposable kind cluster
Cluster/context: kind-k8s-admin-ch010
Kubernetes server version:
kubectl version:
Container runtime:
CNI implementation:
DNS Service IP:

| ID | Test | Pass/Fail/Blocked/Inconclusive | Evidence / command | Notes |
|----|------|-------------------|--------------------|-------|
| A01 | Context | | | |
| A02 | Nodes | | | |
| A03 | Control plane | | | |
| A04 | Runtime | | | |
| A05 | CNI | | | |
| A06 | DNS | | | |
| A07 | Service | | | |
| A08 | Placement | | | |
| A09 | Reconciliation | | | |
| A10 | Rollout | | | |
| A11 | Drain / capacity limitation | | | |
| A12 | Recovery / cleanup | | | |

Findings:
Risks:
Remediation actions:
Rollback performed:
Final acceptance decision:
Reviewer:
```

**Acceptance decision:** The project is accepted only when all mandatory checks pass or documented deviations are explicitly approved. A11 includes an **expected temporary degradation** because this lab deliberately has no spare worker; acceptance means the operator recognizes the limitation, records it, and restores readiness.

## 13. Production readiness gaps

This capstone demonstrates installation and basic operational verification only. A production rollout additionally needs:

- Multiple control-plane nodes and a tested etcd quorum/recovery plan.
- Availability zones, topology spread, and capacity for node failures and drains.
- Proper PodDisruptionBudgets and rollout settings.
- Managed or audited PKI, RBAC, admission policies, secrets encryption, and workload identity.
- CNI policy, ingress, load balancing, persistent storage, and backup/restore.
- Monitoring, alerting, logs, tracing, SLIs/SLOs, and incident runbooks.
- Version-pinned infrastructure as code, patching, upgrade and rollback plans.
- Application and data-specific disaster recovery validation.

Do not label this local kind cluster production-ready.

## 14. Cleanup and rollback

Inspect the three node names and schedulability first.

```powershell
Assert-Ch010Cluster
Invoke-Ch010Kubectl get nodes
Invoke-Ch010Kubectl -n ch010 get pods -o wide
```

Only if the Lab F drain left worker 1 cordoned, run this recovery block and repeat F3.

```powershell
Invoke-Ch010Kubectl uncordon k8s-admin-ch010-worker
```

Save the evidence outside the cluster. Confirm the target contains only your disposable work. Cluster deletion removes every namespace and all cluster-local data.

```powershell
Assert-Ch010Cluster
Invoke-Ch010Kubectl delete namespace ch010 --timeout=180s
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch010-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch010 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch010') { throw 'Check cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the manifests for review. If the private kubeconfig remains, verify its path before removing only that file with `Remove-Item -LiteralPath $labConfig`. Record the cleanup outcome in A12.

## 15. Acceptance checklist

- [ ] Verified tooling and safe context.
- [ ] Created one control-plane and two worker nodes.
- [ ] Verified API readiness, control-plane Pods, kubelet/runtime and CNI.
- [ ] Deployed two replicas across separate workers.
- [ ] Verified DNS and HTTP access from an in-cluster client.
- [ ] Observed Pod reconciliation.
- [ ] Tested a Deployment rollout and understood anti-affinity/surge constraints.
- [ ] Drained one worker and documented the expected lack of spare capacity.
- [ ] Uncordoned worker and restored 2/2 Ready.
- [ ] Completed acceptance report with evidence and deviations.
- [ ] Deleted disposable lab resources.

## 16. Knowledge check

1. What proves a Kubernetes node is Ready, and what does it not prove?
2. Why can DNS succeed while a Service still has no usable endpoints?
3. Why do two workers with required anti-affinity provide no spare placement capacity during a drain?
4. How can a rolling update stall even when all current replicas are healthy?
5. Why should a drain test include both PDB and scheduling analysis?
6. What is the difference between installation verification and production readiness?
7. What evidence belongs in a cluster handover report?

### Answer guide

1. The Ready condition reflects node health. A Ready node can still be cordoned or lack capacity for a particular Pod.
2. The Service name can resolve to a virtual IP even when no backend passes readiness.
3. Each eligible hostname can host only one matching replica. Cordoning one worker leaves one slot for two replicas.
4. Default rounding can permit an unschedulable surge Pod while preventing any healthy replica from being removed.
5. A budget governs whether an eviction is permitted. Scheduling determines whether the replacement can run.
6. This exercise checks a single-host installation. Production acceptance also requires independent failure domains, security, capacity and recovery testing.
7. Include versions, topology, time-stamped results, observed failures, recovery evidence, unresolved risks and reviewer decisions.

### Official references

- [Deployment updates and rounding](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Safe node drains](https://kubernetes.io/docs/tasks/administer-cluster/safely-drain-node/)
- [kubectl drain flags](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_drain/)
- [Affinity and scheduling](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/)
- [Disruption budgets](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [API dry runs](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [EndpointSlice readiness](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Service DNS](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/)
- [Patch files](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_patch/)
- [Rollout undo](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_rollout/kubectl_rollout_undo/)
- [kind topology](https://kind.sigs.k8s.io/docs/user/configuration/)
- [kind kubeconfig handling](https://kind.sigs.k8s.io/docs/user/quick-start/)

## 17. Part 02 completion checkpoint

| Chapter | Title | Writing status |
|---|---|---|
| 006 | kubectl Installation and kubeconfig | Draft |
| 007 | Kubernetes Local Lab with kind and Minikube | Draft |
| 008 | kubeadm Cluster Installation | Draft |
| 009 | Containerd, CNI and CoreDNS Configuration | Draft |
| 010 | Cluster Installation and Verification Project | Draft |

All five chapters have received a first content review. Live execution and independent acceptance remain pending. See the [validation tracker](../PROGRESS-TRACKER.md).

---

[← Previous · 009](009-containerd-cni-and-coredns-configuration.md) · [Chapter index](../README.md) · [Next · Chapter 011 — Kubernetes API and API Resources →](011-kubernetes-api-and-api-resources.md)
