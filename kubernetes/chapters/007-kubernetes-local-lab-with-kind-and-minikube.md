# Chapter 007 — Kubernetes Local Lab with kind and Minikube

**Track:** Kubernetes Administration · **Part:** 02 — Cluster Installation and Setup · **Level:** Beginner–Intermediate · **Status:** Draft — hands-on validation pending

## 1. Learning objectives

By the end of this chapter, you will be able to:

1. Explain how kind and Minikube differ in architecture, use cases, and operational tradeoffs.
2. Install and validate both tools in a Windows PowerShell environment.
3. Provision isolated Kubernetes clusters using each tool.
4. Inspect contexts, nodes, system Pods, runtime and networking components.
5. Deploy and verify an application through a Service and local access.
6. Simulate a workload failure and demonstrate Kubernetes reconciliation.
7. Safely target separate contexts, clean up resources, and troubleshoot local-cluster problems.

## 2. Local Kubernetes architecture

### kind (Kubernetes IN Docker)

In this exercise Docker Desktop runs two Linux node containers. One hosts the control plane, including etcd and the API server. The worker supplies the usual placement target for application Pods. Each node runs a kubelet and a container runtime. The two nodes share the same physical host. Losing that host takes down both nodes.

### Minikube

Minikube uses a driver to create nodes. The Docker driver runs a node as a container. Other drivers can use a virtual machine. This lab uses one Docker-backed Minikube node for both control-plane and application work. A **profile** identifies the Minikube cluster to manage. A **context** selects a Kubernetes API endpoint and credentials for kubectl. They usually share a name but serve different purposes.

**Prediction.** If both labs reach two Ready replicas, how many different workers can fail without losing both replicas? Check actual Pod placement before answering. Two replicas on one node share its failure risk.

### Comparison

| Area | kind | Minikube |
|---|---|---|
| Primary focus | Kubernetes testing and reproducible clusters | Local development and learning |
| Node model | Containerized Kubernetes nodes | Driver-backed nodes |
| Multi-node support | Yes, via cluster config | Yes, via node configuration |
| Local image workflow | `kind load docker-image` | `minikube image load` |
| Add-on management | Kubernetes manifests/Helm | `minikube addons` for supported add-ons |
| Common access workflow | `kubectl port-forward` | `minikube service` or `kubectl port-forward` |
| Cleanup | `kind delete cluster` | `minikube delete -p <profile>` |

Neither is a substitute for production EKS, AKS, GKE, or a properly managed self-hosted cluster. Both are appropriate for practicing administration without cloud costs.

## 3. Prerequisites

This chapter targets **Windows PowerShell**. You need:

- Docker Desktop with a functioning Linux-container engine.
- `kubectl` compatible with your Kubernetes server.
- `kind` and `minikube` executables.
- Sufficient local CPU, memory, and disk. For running both clusters sequentially, start with approximately 4 available CPUs, 8 GiB free RAM, and 15–20 GiB free disk; actual needs vary.
- Access to node images, `nginx:stable` and `busybox:1.36` unless cached. The mutable tags are for this exercise. Record the image IDs if you need to compare runs.

Run these checks after installation. Verify that Docker points to the local engine. Reserve ports 18087 and 18088.

```powershell
docker context show
docker version
docker info --format '{{.OSType}}'
kubectl version --client
kind version
minikube version
```

**Expected:** Docker reports `linux` as its OS type; CLI version commands succeed.

### Install kind and Minikube (if missing)

With Windows Package Manager, inspect the packages first:

```powershell
winget search kind
winget search minikube
```

Install using the exact package identifiers returned by your approved package source, or use the official installation instructions:

- kind: https://kind.sigs.k8s.io/docs/user/quick-start/
- Minikube: https://minikube.sigs.k8s.io/docs/start/
- kubectl: https://kubernetes.io/docs/tasks/tools/

Avoid running unverified download scripts with elevated privileges.

## 4. Lab safety rules

Use a private working directory outside source control and cloud sync. Keep terminal 1 open for the entire exercise. Terminal 2 only sends HTTP requests. Stop after any unexpected error. The helpers below pin kubectl to separate files and contexts. The Minikube helper temporarily points `KUBECONFIG` at its own file, then restores the previous setting.

**Choose a route.** For a smaller workstation, run Labs A and B, record the kind observations, complete section 11.1, then run Lab C. For a side-by-side comparison, keep kind running until Lab D. Both routes use the same session variables.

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
$labEngine = docker context show
if ($LASTEXITCODE -ne 0 -or !$labEngine) { throw 'Check Docker context' }
$existing = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch007') { throw 'Check existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch007 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$kindFile = Join-Path $folder.FullName 'kind.kubeconfig'
$miniFile = Join-Path $folder.FullName 'mini.kubeconfig'
$miniProfile = 'ch007-' + [guid]::NewGuid().ToString('N').Substring(0,8)
$miniProfile

function Assert-Ch007Engine {
    if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT -or $env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker') { throw 'Docker environment changed' }
    $engine = docker context show
    if ($LASTEXITCODE -ne 0 -or !$labEngine -or $engine -ne $labEngine) { throw 'Check Docker context' }
}
function Invoke-Ch007Kind {
    if (!(Test-Path -LiteralPath $kindFile -PathType Leaf)) { throw 'Missing kind file' }
    & kubectl --kubeconfig $kindFile --context kind-k8s-admin-ch007 @args
    if ($LASTEXITCODE -ne 0) { throw 'Check kind kubectl output' }
}
function Invoke-Ch007Mini {
    if (!$miniProfile -or !(Test-Path -LiteralPath $miniFile -PathType Leaf)) { throw 'Missing Minikube file' }
    & kubectl --kubeconfig $miniFile --context $miniProfile @args
    if ($LASTEXITCODE -ne 0) { throw 'Check Minikube kubectl output' }
}
function Invoke-Ch007Profile {
    Assert-Ch007Engine
    if (!$miniProfile -or $miniProfile -notmatch '^ch007-[0-9a-f]{8}$' -or !$miniFile) { throw 'Missing lab profile' }
    $prior = $env:KUBECONFIG
    if ((Test-Path Env:KUBECONFIG) -and !$prior) { throw 'Start with an unset or nonempty KUBECONFIG' }
    try {
        $env:KUBECONFIG = $miniFile
        & minikube -p $miniProfile @args
        if ($LASTEXITCODE -ne 0) { throw 'Check Minikube output' }
    } finally {
        if ($null -eq $prior) { Remove-Item Env:KUBECONFIG -ErrorAction SilentlyContinue }
        else { $env:KUBECONFIG = $prior }
    }
}
```

Record the generated profile name for cleanup. It is different on each run. The profile can also store certificates and state outside this folder. Deleting only the kubeconfig would leave the cluster and profile behind.

## 5. Hands-on Lab A — Create a two-node kind cluster

### Step A1 — Define topology

```powershell
@'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
  - role: worker
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\kind-ch007.yaml
```

### Step A2 — Create and verify

```powershell
Assert-Ch007Engine
kind create cluster --name k8s-admin-ch007 --config .\kind-ch007.yaml --kubeconfig $kindFile --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch007-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
kubectl --kubeconfig $kindFile config get-contexts
Invoke-Ch007Kind wait --for=condition=Ready node/k8s-admin-ch007-control-plane node/k8s-admin-ch007-worker --timeout=180s
Invoke-Ch007Kind get nodes -o wide
Invoke-Ch007Kind -n kube-system get pods -o wide
```

**Expected:** two nodes eventually become `Ready`; the API server, etcd, scheduler, controller manager, and CoreDNS appear in `kube-system`. Image pulls and initialization may take several minutes.

**Safety gate:** Do not proceed unless `kind-k8s-admin-ch007` is a listed context and the explicit-context commands reach the intended local cluster.

### Step A3 — Inspect runtime and node topology

```powershell
Invoke-Ch007Kind get nodes --show-labels
Invoke-Ch007Kind get nodes -o 'custom-columns=NAME:.metadata.name,RUNTIME:.status.nodeInfo.containerRuntimeVersion,KUBELET:.status.nodeInfo.kubeletVersion'
Invoke-Ch007Kind -n kube-system get daemonsets
docker ps --filter name=k8s-admin-ch007
```

**Expected:** Docker shows the kind node containers; Kubernetes shows the cluster's two nodes. Inspect labels to identify the control-plane node. Record the node runtime, kubelet version and networking DaemonSets.

## 6. Hands-on Lab B — Deploy, expose, and reconcile a kind workload

### Step B1 — Create the namespace and application

```powershell
Invoke-Ch007Kind create namespace ch007-kind
Invoke-Ch007Kind -n ch007-kind create deployment web --image=nginx:stable --replicas=2
Invoke-Ch007Kind -n ch007-kind rollout status deployment/web --timeout=180s
Invoke-Ch007Kind -n ch007-kind expose deployment web --port=80 --target-port=80 --type=ClusterIP
Invoke-Ch007Kind -n ch007-kind get 'deployment,replicaset,pods,service' -o wide
```

**Expected:** two Ready replicas and a ClusterIP Service. Pod names and IPs vary.

### Step B2 — Verify HTTP traffic

First test from inside the namespace. The short DNS name `web` resolves to the Service in that namespace. Look for two ready addresses across the EndpointSlices. Wait for them before running the client.

```powershell
Invoke-Ch007Kind -n ch007-kind get endpointslices -l kubernetes.io/service-name=web -o yaml
```

Check that two distinct backend addresses have `conditions.ready: true`. Repeat the read if the Service has just been created. Run the next block only after the endpoints are ready.

```powershell
Invoke-Ch007Kind -n ch007-kind run http-check --image=busybox:1.36 --restart=Never --command '--' wget -T 10 -O - http://web/
Invoke-Ch007Kind -n ch007-kind wait '--for=jsonpath={.status.phase}=Succeeded' pod/http-check --timeout=120s
Invoke-Ch007Kind -n ch007-kind logs http-check
```

Expect the client Pod to finish successfully and its logs to contain the NGINX welcome page. A single response tests one request through Service DNS and routing. It cannot demonstrate even load distribution. The completed client remains for inspection. If you need to repeat this test, first inspect its logs and delete only the disposable `http-check` Pod in this namespace.

Next test from Windows. Port-forwarding selects one Pod behind the Service and bypasses the ClusterIP. In **PowerShell terminal 1**:

```powershell
Invoke-Ch007Kind -n ch007-kind port-forward --address 127.0.0.1 service/web 18087:80
```

In **PowerShell terminal 2**:

```powershell
(Invoke-WebRequest http://127.0.0.1:18087 -UseBasicParsing).StatusCode
```

**Expected:** `200`. Stop port-forward with Ctrl+C in terminal 1.

### Step B3 — Observe reconciliation

```powershell
$before = (Invoke-Ch007Kind -n ch007-kind get pods -l app=web -o json | ConvertFrom-Json).items
$stable = @($before | Where-Object {
    $_.metadata.uid -and !$_.metadata.deletionTimestamp -and
    @($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }).Count -eq 1
})
if ($before.Count -ne 2 -or $stable.Count -ne 2) { throw 'Wait for 2 Ready Pods with no deletion in progress, then repeat the baseline.' }
$before.metadata | Select-Object name,uid
$pod = $before[0].metadata.name
Invoke-Ch007Kind -n ch007-kind delete pod $pod --timeout=90s
$restored = $false
for ($i = 0; $i -lt 36; $i++) {
    $after = (Invoke-Ch007Kind --request-timeout=10s -n ch007-kind get pods -l app=web -o json | ConvertFrom-Json).items
    $new = @($after | Where-Object { $_.metadata.uid -notin $before.metadata.uid })
    $ready = @($after | Where-Object { !$_.metadata.deletionTimestamp -and
            @($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }).Count -eq 1 })
    if ($before[0].metadata.uid -notin $after.metadata.uid -and $after.Count -eq 2 -and $new.Count -eq 1 -and $ready.Count -eq 2) {
        $restored = $true
        break
    }
    Start-Sleep -Seconds 5
}
if (!$restored) { throw 'Inspect replacement UID, readiness and scheduling events' }
Invoke-Ch007Kind -n ch007-kind get pods -l app=web -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,NODE:.spec.nodeName,READY:.status.containerStatuses[0].ready'
```

Compare the UIDs. Expect one surviving UID, one new UID and two Ready Pods. A Pod deletion leaves the Deployment template unchanged. A rollout status check alone can return before the replacement exists. Pod deletion can interrupt live requests. Use this drill only on disposable replicas.

### Step B4 — Save kind observations

```powershell
$kindEvidence = Invoke-Ch007Kind get nodes -o wide
$kindEvidence
Invoke-Ch007Kind get namespace ch007-kind
Invoke-Ch007Kind get namespace ch007-mini --ignore-not-found -o name
Invoke-Ch007Kind -n ch007-kind get pods -l app=web -o wide
```

Expect the first namespace to exist and no name from the second request. The helper stops on API errors. Record the placement and both HTTP results. On the sequential route, now complete **section 11.1 only**, then return here. The saved node output stays in this session.

## 7. Hands-on Lab C — Create a Minikube cluster

### Step C1 — Start Minikube using the Docker driver

Check that the generated name is unused. If Minikube reports no profiles, that is expected on a new installation. Stop on other inventory errors or a name collision.

```powershell
$miniProfile
minikube profile list
```

```powershell
Invoke-Ch007Profile start --driver=docker --nodes=1 --cpus=2 --memory=3072
kubectl --kubeconfig $miniFile config get-contexts
Invoke-Ch007Mini wait --for=condition=Ready node --all --timeout=180s
Invoke-Ch007Mini get nodes -o wide
$miniUid = Invoke-Ch007Mini get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$miniUid) { throw 'Missing cluster identity' }
$startedProfile = $miniProfile
$startedHome = $env:MINIKUBE_HOME
Invoke-Ch007Mini -n kube-system get pods
Invoke-Ch007Mini -n kube-system get daemonsets
```

Expect the generated profile name as the context, one Ready node and healthy system Pods after initialization. Compare the node runtime with kind. Docker is the host driver and the runtime reported inside the node may differ. If the context is missing, inspect the dedicated file and profile status before proceeding.

### Step C2 — Inspect add-ons

```powershell
Invoke-Ch007Profile addons list
Invoke-Ch007Profile status
```

**Expected:** supported add-ons and cluster component status. Do not enable unrelated add-ons merely to complete this lab.

### Step C3 — Deploy an application

```powershell
Invoke-Ch007Mini create namespace ch007-mini
Invoke-Ch007Mini -n ch007-mini create deployment web --image=nginx:stable --replicas=2
Invoke-Ch007Mini -n ch007-mini rollout status deployment/web --timeout=180s
Invoke-Ch007Mini -n ch007-mini expose deployment web --port=80 --target-port=80 --type=ClusterIP
Invoke-Ch007Mini -n ch007-mini get 'deployment,pods,service' -o wide
```

**Expected:** two Ready Pods and a ClusterIP Service.

### Step C4 — Access the Minikube application

Repeat the internal test after confirming two ready endpoints. The completed client and NGINX response should match Lab B.

```powershell
Invoke-Ch007Mini -n ch007-mini get endpointslices -l kubernetes.io/service-name=web -o yaml
```

Check that two distinct backend addresses have `conditions.ready: true`. Repeat the read if the Service has just been created. Run the next block only after the endpoints are ready.

```powershell
Invoke-Ch007Mini -n ch007-mini run http-check --image=busybox:1.36 --restart=Never --command '--' wget -T 10 -O - http://web/
Invoke-Ch007Mini -n ch007-mini wait '--for=jsonpath={.status.phase}=Succeeded' pod/http-check --timeout=120s
Invoke-Ch007Mini -n ch007-mini logs http-check
```

In **PowerShell terminal 1**:

```powershell
Invoke-Ch007Mini -n ch007-mini port-forward --address 127.0.0.1 service/web 18088:80
```

In **PowerShell terminal 2**:

```powershell
(Invoke-WebRequest http://127.0.0.1:18088 -UseBasicParsing).StatusCode
```

**Expected:** HTTP `200`. Stop port-forward with Ctrl+C.

For Minikube-specific Service access, `minikube service` is also available, but behavior differs by Service type and driver; port-forward is the portable approach used here.

## 8. Hands-on Lab D — Context isolation and comparison

### Step D1 — Compare the two runs

```powershell
$miniEvidence = Invoke-Ch007Mini get nodes -o wide
$kindEvidence
$miniEvidence
Invoke-Ch007Mini get namespace ch007-mini
Invoke-Ch007Mini get namespace ch007-kind --ignore-not-found -o name
Invoke-Ch007Mini -n ch007-mini get pods -l app=web -o wide
```

Expect two nodes in the saved kind output and one in Minikube. The final namespace lookup should print no name. On the sequential route these observations describe separate runs. They do not prove simultaneous isolation.

| Record for each tool | What to look for |
|---|---|
| Node count, version and runtime | Compare actual node details with the topology you requested. |
| Pod placement | If both replicas share a node, losing it removes both backends. |
| Networking and DNS | Record the system Pods and DaemonSets, ready endpoints and in-cluster response. |
| Windows access | Record the loopback port and HTTP status independently of the in-cluster result. |

### Step D2 — Check simultaneous isolation when both clusters are running

Skip this block if you already removed kind. Otherwise, confirm each namespace exists in its own cluster and is absent from the other at the same time.

```powershell
Invoke-Ch007Kind get namespace ch007-kind
Invoke-Ch007Mini get namespace ch007-mini
Invoke-Ch007Kind get namespace ch007-mini --ignore-not-found -o name
Invoke-Ch007Mini get namespace ch007-kind --ignore-not-found -o name
```

The final two commands should succeed without printing names. A connection or authorization error is inconclusive. These checks compare API inventories. They do not establish network isolation or tenant security.

## 9. Troubleshooting runbook

| Symptom | First check | Likely remediation |
|---|---|---|
| kind cluster creation fails | `docker info`, `kind version` | Start Docker Desktop, free resources, inspect kind logs |
| Minikube driver failure | `Invoke-Ch007Profile logs` | Verify Docker driver and available resources |
| Node NotReady | `kubectl describe node` | Check runtime, kubelet, CNI, disk and memory |
| CoreDNS Pending | `kubectl -n kube-system describe pod` | Inspect node capacity and networking |
| `ImagePullBackOff` | Pod events | Check registry access, DNS, image reference |
| Service not reachable | Pod readiness, endpoints, port-forward | Check selectors, targetPort and local port |
| Wrong cluster | Dedicated kubeconfig and context | Check file, API address and profile |
| Insufficient resources | Docker Desktop CPU/memory and disk | Stop other clusters, increase resources cautiously |
| Port-forward bind failure | Local port already used | Choose another local port |

### Diagnostic commands

Run only the lines for a cluster that still exists. If the HTTP client timed out, inspect `describe pod http-check` and `logs http-check` with the appropriate helper and namespace. A failed image pull means the client never tested the Service. If the Pod ran but DNS failed, check CoreDNS and the namespace. If the name resolved but the request timed out, inspect endpoints, target ports and network policy.

```powershell
kind get clusters
minikube profile list
Invoke-Ch007Kind get events -A --sort-by=.metadata.creationTimestamp
Invoke-Ch007Mini get events -A --sort-by=.metadata.creationTimestamp
Invoke-Ch007Profile logs
```

For kind cluster creation failures, rerun with increased verbosity or export logs using `kind export logs --name k8s-admin-ch007 <directory>`. Avoid collecting sensitive kubeconfig data in public logs.

## 10. Production SRE perspective

- **Local clusters:** excellent for validating YAML, controllers, scheduling, network basics, and controlled failure experiments.
- **Not production-equivalent:** local networking, storage, load balancers, HA, IAM, managed upgrades, node autoscaling, and failure domains differ materially from cloud platforms.
- **Version alignment:** reproduce the relevant Kubernetes and add-on versions when testing production behavior.
- **Change validation:** use local labs for early testing, then staging for platform-specific acceptance.
- **Security:** never import production credentials or real patient/customer data into a local lab.
- **Cost:** kind and Minikube avoid cloud compute charges, but still consume workstation resources.

## 11. Cleanup and rollback

Stop both tunnels before deleting their clusters. Each deletion removes all workloads and cluster-local data for that target. If startup failed, inspect the inventory first. Never delete an unrelated profile or use a global purge.

### 11.1 Remove kind

Verify the original engine and confirm the two node names from A2. If you already removed kind after B4, skip to 11.2.

```powershell
Assert-Ch007Engine
kind get nodes --name k8s-admin-ch007
Invoke-Ch007Kind get nodes
```

Only after confirming ownership, run the following block.

```powershell
Assert-Ch007Engine
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch007-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch007 --kubeconfig $kindFile
if ($LASTEXITCODE -ne 0) { throw 'Check kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch007') { throw 'Verify kind removal' }
```

On the sequential route, return to **Lab C** now. Leave the PowerShell session open.

### 11.2 Remove Minikube

Check the generated name against your original record. Compare the profile status and dedicated kubeconfig endpoint. The kube-system UID is a lab continuity check, not an immutable Minikube profile identifier. If the API is unavailable, stop and inventory the profile manually. Confirm this profile contains only your lab.

```powershell
$miniProfile
Invoke-Ch007Profile status
Invoke-Ch007Mini get nodes
Invoke-Ch007Mini -n ch007-mini get pods
```

```powershell
if (!$startedProfile -or $miniProfile -cne $startedProfile -or $env:MINIKUBE_HOME -cne $startedHome) { throw 'Minikube target changed' }
$currentUid = Invoke-Ch007Mini get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$miniUid -or $currentUid -cne $miniUid) { throw 'Check the original Minikube cluster' }
Invoke-Ch007Profile delete
minikube profile list
```

Confirm the generated name is absent. If the inventory is empty, Minikube may report that no profiles exist. Other errors require investigation.

### 11.3 Remove remaining credentials

After confirming both clusters are gone, inspect the private folder. If the dedicated files remain, remove just those two files. Keep the kind topology for reuse.

```powershell
Get-ChildItem -LiteralPath $folder.FullName -Force
```

```powershell
foreach ($name in @('kind.kubeconfig','mini.kubeconfig')) {
    $file = Join-Path $folder.FullName $name
    if (Test-Path -LiteralPath $file -PathType Leaf) {
        Remove-Item -LiteralPath $file -ErrorAction Stop
    }
}
```

## 12. Acceptance checklist

- [ ] Verified Docker Desktop, kubectl, kind and Minikube.
- [ ] Created two-node kind cluster and inspected system components.
- [ ] Deployed two-replica kind application and received HTTP 200.
- [ ] Deleted a managed Pod and observed successful reconciliation.
- [ ] Created one-node Minikube cluster with Docker driver.
- [ ] Deployed Minikube application and received HTTP 200.
- [ ] Used explicit contexts to inspect both clusters.
- [ ] Recorded both namespace inventories and marked the simultaneous comparison as observed or skipped.
- [ ] Verified the in-cluster HTTP clients succeeded on both clusters.
- [ ] Recorded node/runtime and network differences.
- [ ] Cleaned up both disposable clusters.

## 13. Knowledge check

1. Why does kind use Docker containers to represent Kubernetes nodes?
2. How does Minikube's driver selection affect networking and service access?
3. Why should you pass `--context` when operating multiple clusters?
4. Why does deleting a Deployment-managed Pod usually result in a replacement?
5. Why might a local Service work with port-forward but not be reachable by ClusterIP from Windows?
6. What production behaviors cannot be reliably reproduced with a single-machine local cluster?
7. What are the tradeoffs between running both labs simultaneously versus sequentially?

### Answer guide

1. Node containers let kind build disposable multi-node topologies without provisioning separate machines. They share host resources.
2. The driver determines how the node connects to the host. With Docker Desktop on Windows the Minikube node IP may be unreachable directly.
3. The context selects the API target and credentials. Pinning the file as well prevents ambiguity when names recur in different configurations.
4. The ReplicaSet controller sees fewer replicas than requested and creates a Pod with a new UID.
5. ClusterIP is for in-cluster clients. A port-forward tunnels to a selected Pod via the API. A working tunnel can coexist with broken Service DNS or routing.
6. A single host cannot establish independent failure zones, cloud IAM behavior, cloud load balancer provisioning or managed storage failover.
7. Sequential runs conserve resources and allow comparison of saved evidence. Simultaneous runs allow direct cross-checks but compete for the same CPU, memory and disk.

### Official references

- [Minikube start options](https://minikube.sigs.k8s.io/docs/commands/start/)
- [Delete a Minikube profile](https://minikube.sigs.k8s.io/docs/commands/delete/)
- [Docker driver on Windows](https://minikube.sigs.k8s.io/docs/drivers/docker/)
- [Accessing Minikube applications](https://minikube.sigs.k8s.io/docs/handbook/accessing/)
- [Minikube profiles](https://minikube.sigs.k8s.io/docs/commands/profile/)
- [Minikube add-ons](https://minikube.sigs.k8s.io/docs/commands/addons/)
- [Minikube installation](https://minikube.sigs.k8s.io/docs/start/)
- [kind quick start](https://kind.sigs.k8s.io/docs/user/quick-start/)
- [kind cluster configuration](https://kind.sigs.k8s.io/docs/user/configuration/)
- [Port-forwarding behavior](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_port-forward/)
- [Services and ClusterIP](https://kubernetes.io/docs/concepts/services-networking/service/)
- [ReplicaSets](https://kubernetes.io/docs/concepts/workloads/controllers/replicaset/)
- [DNS for Services and Pods](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/)
- [Kubernetes tools](https://kubernetes.io/docs/tasks/tools/)
- [kubectl run](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_run/)
- [kubectl wait](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_wait/)

## 14. Chapter status and next chapter

**Draft written; lab execution has not been independently verified.** Promote to **Lab Validated** only after completing the acceptance checklist, and to **Complete** after review.

---

[← Previous · 006](006-kubectl-installation-and-kubeconfig.md) · [Chapter index](../README.md) · [Next · Chapter 008 — kubeadm Cluster Installation →](008-kubeadm-cluster-installation.md)
