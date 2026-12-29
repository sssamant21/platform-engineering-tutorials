# Chapter 003 — Kubernetes Architecture and Components

**Track:** Kubernetes Administration · **Part:** 01 — Kubernetes Fundamentals · **Level:** Beginner–Intermediate · **Status:** Draft (lab validation pending)

## 1. Learning objectives

After completing this chapter you should be able to:

1. Explain the separation of Kubernetes control plane and worker-node responsibilities.
2. Describe the API server, etcd, scheduler, controller manager, kubelet, container runtime, kube-proxy, CNI, and CoreDNS.
3. Trace the lifecycle of a Deployment from API submission to a running Pod.
4. Inspect architecture and component health using `kubectl` and a disposable kind cluster.
5. Diagnose a scheduling failure using Pod conditions, events, and node state.
6. Distinguish self-managed cluster components from managed EKS, AKS, and GKE responsibilities.

## 2. Architecture overview

Imagine that the API accepts a request for two web replicas, yet neither Pod has started. Which component should you investigate? First find the last change recorded in the API. Each component reads the state it needs and writes back the result of its work.

```mermaid
flowchart TD
    Client["kubectl or CI"] -->|Submits desired state| API["API server"]
    API <-->|Reads and persists state| DB["etcd"]
    Controllers["Controllers"] <-->|Watch and reconcile objects| API
    Scheduler["Scheduler"] <-->|Watch Pods and submit bindings| API
    Kubelet["Kubelet on each node"] <-->|Watch assignments and report status| API
    Kubelet -->|CRI| Runtime["Node runtime"]
    Runtime -->|Starts| App["Application containers"]
```

The **control plane** coordinates the cluster. **Worker nodes** supply compute resources. A single kind node performs both roles. The diagram shows logical interactions, so each box need not occupy its own machine. In a highly available deployment, multiple API servers can share an etcd cluster.

The scheduler records a placement through the API. The kubelet discovers that placement independently. This explains how a Pod can have a node assigned even when an image download prevents startup.

## 3. Control-plane components

### 3.1 kube-apiserver

The API server is the front door to Kubernetes. It authenticates and authorizes requests, validates API objects, runs applicable admission control, and persists supported cluster state. Controllers and clients watch API resources to react to changes.

Lab A checks API discovery and readiness. A successful `/readyz` check tells you that the responding API server is ready to accept traffic. It cannot establish whether the scheduler is making progress or an application can serve requests.

### 3.2 etcd

etcd is a strongly consistent distributed key-value store used to persist Kubernetes API state. Protect etcd access, monitor latency and quorum, and test backup/restore procedures. **Never directly modify etcd keys** to repair an ordinary workload problem.

In kind and kubeadm clusters, etcd commonly runs as a static Pod. In EKS, AKS, and GKE, etcd is normally provider-managed and not exposed for direct administration.

### 3.3 kube-scheduler

The scheduler watches for Pods without a node assignment, filters eligible nodes using constraints and resource requests relative to node allocatable capacity, scores feasible placements, and binds Pods to selected nodes.

A node can show low live CPU usage yet lack room for another request because scheduled Pods have already requested its allocatable CPU. Scheduling constraints include resource requests, taints and tolerations, affinity, topology, volume requirements, and other policies. The scheduler does not run containers itself.

### 3.4 kube-controller-manager

Controllers continuously reconcile actual state toward desired state. Examples include Deployment, ReplicaSet, Node, Job, EndpointSlice, and namespace controllers. The controller manager is not a single monolithic controller; it hosts multiple control loops.

**Example:** If a Deployment requests three replicas but only two exist, its controllers arrange for another Pod. The scheduler chooses a node, and kubelet starts its containers.

### 3.5 cloud-controller-manager

On supported cloud integrations, cloud-controller-manager connects Kubernetes objects and nodes to provider services such as cloud load balancers and node lifecycle information. Its availability and implementation vary by platform; local kind clusters generally do not require a cloud controller manager.

## 4. Node components

### 4.1 kubelet

kubelet runs on nodes, watches Pod assignments, coordinates container creation through CRI, executes probes, mounts volumes through relevant integrations, and reports Pod/node status.

### 4.2 Container runtime and CRI

A CRI implementation such as containerd or CRI-O manages images and containers. The kubelet requests operations via CRI; a low-level OCI runtime such as runc may create the processes.

### 4.3 kube-proxy and service dataplane

kube-proxy commonly programs node networking rules to implement Kubernetes Service forwarding. Some CNI/eBPF solutions replace kube-proxy's dataplane functionality, so do not assume kube-proxy is present in every cluster.

### 4.4 CNI networking

The Container Network Interface ecosystem supplies Pod networking through plugins such as Calico, Cilium, or cloud-provider implementations. Kubernetes specifies networking requirements but does not prescribe one universal CNI implementation.

### 4.5 CoreDNS

CoreDNS typically runs as a cluster add-on and provides DNS-based service discovery, such as `my-service.my-namespace.svc.cluster.local` when the cluster domain is `cluster.local`. It is not a built-in binary of the API server.

## 5. Add-ons versus core components

| Component | Responsibility | Common location |
|---|---|---|
| API server | Kubernetes API and admission | Control plane |
| etcd | Durable API state | Control plane |
| Scheduler | Pod placement | Control plane |
| Controller manager | Reconciliation | Control plane |
| kubelet | Node-level Pod lifecycle | Each node |
| containerd / CRI-O | Container lifecycle | Each node |
| kube-proxy or replacement | Service forwarding | Node dataplane |
| CNI plugin | Pod networking | Node add-on |
| CoreDNS | Cluster DNS | System add-on |
| Metrics Server | Resource metrics API | Optional add-on |
| Ingress controller | HTTP routing | Optional add-on |
| CSI driver | Persistent volume integration | Optional add-on |

**Operational principle:** Not every cluster uses the same implementation or placement. Inspect the actual distribution and managed-service documentation before making assumptions.

## 6. Request flow: Deployment to running Pod

1. Operator applies a Deployment manifest.
2. The API server checks identity and permissions. An accepted write passes applicable admission and validation checks before persistence.
3. Deployment controller reconciles the Deployment and creates or updates a ReplicaSet.
4. ReplicaSet controller creates Pods.
5. Scheduler selects a node for each eligible unscheduled Pod.
6. The kubelet observes the assignment and coordinates volume setup and Pod sandbox creation. In this lab, the runtime invokes CNI plugins to configure Pod networking.
7. Once prerequisites are ready, the runtime obtains the image according to the pull policy and starts the application container at the kubelet’s request.
8. The kubelet reports status as startup progresses and runs any configured probes. For a matching Service, the EndpointSlice controller tracks backend addresses and readiness.
9. Controllers continue watching for changes. A successful API write can precede a usable application by seconds or minutes.

**Important distinction:** A Pod's `Running` phase does not guarantee application readiness. Inspect readiness conditions and the Service's endpoints before claiming the application is serving traffic.

## 7. Prerequisites and lab safety

This chapter uses **Windows PowerShell**, Docker Desktop, `kind`, and `kubectl`. A local kind cluster is disposable and does not represent a production HA architecture.

Use Docker Desktop in Linux container mode and keep the same PowerShell session throughout. Run one block at a time. Confirm the Docker context points to a local engine. Stop on errors. This exercise uses a mutable NGINX tag for convenience and requires access to the node and application images.

```powershell
docker context show
docker version
kind version
kubectl version --client
```

You need a working container engine and sufficient local resources (approximately 2 CPU cores and 4 GiB of free memory is a reasonable starting point; requirements vary). Never run destructive lab steps against EKS, AKS, GKE or production.

## 8. Hands-on lab A — Inspect the control plane

### Step A1 — Create a disposable cluster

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch003') {
    throw 'Check kind and existing clusters before continuing'
}
$labDir = New-Item -ItemType Directory -Path .\k8s-ch003 -ErrorAction Stop
$labConfig = Join-Path $labDir.FullName 'kind.kubeconfig'
$manifest = Join-Path $labDir.FullName 'ch003-unschedulable.yaml'
kind create cluster --name k8s-admin-ch003 --kubeconfig $labConfig --wait 120s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch003-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }

function Invoke-Ch003Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch003 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect the kubectl error before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch003Kubectl wait --for=condition=Ready node/k8s-admin-ch003-control-plane --timeout=120s
Invoke-Ch003Kubectl get nodes -o wide
```

Confirm context `kind-k8s-admin-ch003` and one Ready node named `k8s-admin-ch003-control-plane`. Use the helper for every cluster request. It pins both the private configuration file and the context. Keep the file out of source control. If a lab folder or cluster already exists, inspect it before starting a new exercise.

### Step A2 — Inspect cluster endpoints and API discovery

```powershell
Invoke-Ch003Kubectl cluster-info
Invoke-Ch003Kubectl get --raw /readyz
Invoke-Ch003Kubectl api-versions
Invoke-Ch003Kubectl api-resources --namespaced=true
```

**Expected:** cluster information, readiness response `ok`, and lists of API groups and namespaced resources. API discovery output varies by version and installed add-ons.

### Step A3 — Inspect control-plane Pods

```powershell
Invoke-Ch003Kubectl -n kube-system get pods -o wide
Invoke-Ch003Kubectl -n kube-system get pods -l component=kube-apiserver
Invoke-Ch003Kubectl -n kube-system get pods -l component=kube-scheduler
Invoke-Ch003Kubectl -n kube-system get pods -l component=kube-controller-manager
Invoke-Ch003Kubectl -n kube-system get pods -l component=etcd
```

**Expected:** In a typical kind cluster, the kubelet runs the API server, scheduler, controller manager and etcd as static Pods from local manifests. The API shows mirror Pods. Deleting a mirror object would leave the underlying static Pod running. Label selectors are common in kind/kubeadm but may differ elsewhere.

Inspect a component's logs:

```powershell
Invoke-Ch003Kubectl -n kube-system logs -l component=kube-scheduler --tail=30 --prefix=true
```

If the selector matches nothing, list Pods and use the actual Pod name instead.

### Step A4 — Inspect node details

```powershell
Invoke-Ch003Kubectl describe node k8s-admin-ch003-control-plane
Invoke-Ch003Kubectl get nodes -o 'custom-columns=NAME:.metadata.name,RUNTIME:.status.nodeInfo.containerRuntimeVersion,KUBELET:.status.nodeInfo.kubeletVersion'
Invoke-Ch003Kubectl -n kube-system get daemonsets
```

**Expected:** kubelet version, runtime version, node capacity/allocatable resources and node conditions. The kube-proxy DaemonSet may be present; do not assume all cluster distributions use it.

## 9. Hands-on lab B — Trace workload reconciliation

### Step B1 — Create a namespace and Deployment

```powershell
Invoke-Ch003Kubectl create namespace ch003
Invoke-Ch003Kubectl -n ch003 create deployment architecture-web --image=nginx:stable --replicas=2
Invoke-Ch003Kubectl -n ch003 rollout status deployment/architecture-web --timeout=180s
Invoke-Ch003Kubectl -n ch003 get 'deployments,replicasets,pods' -o wide
```

**Expected:** Deployment `2/2` ready and two running Pods after image pull.

### Step B2 — Trace owner references

```powershell
Invoke-Ch003Kubectl -n ch003 get deployment architecture-web -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid'
Invoke-Ch003Kubectl -n ch003 get replicasets -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,OWNER:.metadata.ownerReferences[0].name,OWNER_UID:.metadata.ownerReferences[0].uid'
Invoke-Ch003Kubectl -n ch003 get pods -l app=architecture-web -o 'custom-columns=NAME:.metadata.name,NODE:.spec.nodeName,OWNER:.metadata.ownerReferences[0].name,OWNER_UID:.metadata.ownerReferences[0].uid'
```

Compare each Pod’s owner UID with the ReplicaSet UID. Then match the ReplicaSet’s owner UID to the Deployment UID. A similar name alone cannot prove ownership because a deleted object can be recreated under the same name. These fresh objects have one owner each. For objects with multiple references, inspect the one with `controller: true`.

### Step B3 — Observe scheduling and readiness

```powershell
Invoke-Ch003Kubectl -n ch003 get events --sort-by=.metadata.creationTimestamp
$pods = (Invoke-Ch003Kubectl -n ch003 get pods -l app=architecture-web -o json | ConvertFrom-Json).items
foreach ($item in $pods) {
    $item.metadata.name
    $item.spec.nodeName
    $item.status.conditions | Select-Object type,status,reason
}
```

Look for `PodScheduled=True` and `Ready=True` for both Pods. Events can expire or repeat. Their creation timestamps are not a complete timeline. The generated Deployment has no HTTP readiness probe, so Ready here does not establish that a browser can fetch the page. Compare with Chapter 002, which tested the response body.

## 10. Hands-on lab C — Diagnose an unschedulable Pod

A healthy scheduler can correctly decline to place a Pod. Predict whether an image pull will occur if no node qualifies. First check that the selector matches zero nodes.

```powershell
$matchesFound = @(Invoke-Ch003Kubectl get nodes -l training.example.com/nonexistent=true -o name)
if ($matchesFound.Count -gt 0) { throw 'A node matches the exercise selector' }
@'
apiVersion: v1
kind: Pod
metadata:
  name: unschedulable-demo
  namespace: ch003
spec:
  nodeSelector:
    training.example.com/nonexistent: "true"
  containers:
    - name: nginx
      image: nginx:stable
      resources:
        requests:
          cpu: 25m
          memory: 32Mi
'@ | Set-Content -Encoding ascii -LiteralPath $manifest -ErrorAction Stop

Invoke-Ch003Kubectl apply --dry-run=server -f $manifest
Invoke-Ch003Kubectl apply -f $manifest
Invoke-Ch003Kubectl -n ch003 wait --for=condition=PodScheduled=False pod/unschedulable-demo --timeout=60s
Invoke-Ch003Kubectl -n ch003 get pod unschedulable-demo -o wide
Invoke-Ch003Kubectl -n ch003 describe pod unschedulable-demo
$failedUid = Invoke-Ch003Kubectl -n ch003 get pod unschedulable-demo -o jsonpath='{.metadata.uid}'
if (!$failedUid) { throw 'Cannot identify the failed Pod' }
Invoke-Ch003Kubectl -n ch003 get events --field-selector "involvedObject.uid=$failedUid" --sort-by=.metadata.creationTimestamp
```

| Evidence | Interpretation |
|---|---|
| API accepts the manifest | Valid syntax and admission do not guarantee placement. |
| Phase is `Pending`, with no assigned node | No kubelet has been assigned this Pod. No image pull for this Pod has begun. |
| `PodScheduled=False` with reason `Unschedulable` | The scheduler evaluated the Pod and found no feasible node. |
| `FailedScheduling` mentions node affinity or selectors | Compare the required label with the node inventory. Adding CPU cannot fix a missing label. |

The wait checks the condition value only. Verify the reason and the failed scheduling event before changing the manifest. A timeout stops the helper. In that case, run the read-only checks after the wait separately. A missing condition alone cannot establish the cause. Check that the scheduler is running and inspect the actual events before attempting recovery.

### Recover safely

The node selector is generally immutable on an already created Pod. Generate a replacement from the original local manifest, preserving the name, image and resource requests. The first command uses a client dry run to produce JSON without saving a Pod. Inspect the replacement before deleting the standalone lab Pod.

```powershell
$replacement = Invoke-Ch003Kubectl create --dry-run=client -f $manifest -o json | ConvertFrom-Json
$replacement.spec.PSObject.Properties.Remove('nodeSelector')
$fixed = Join-Path $labDir.FullName 'ch003-fixed.json'
$replacement | ConvertTo-Json -Depth 30 | Set-Content -LiteralPath $fixed -Encoding ascii -ErrorAction Stop
Get-Content -LiteralPath $fixed
```

Confirm the name is `unschedulable-demo`, the namespace is `ch003` and the selector is absent.

```powershell
$oldUid = Invoke-Ch003Kubectl -n ch003 get pod unschedulable-demo -o jsonpath='{.metadata.uid}'
if (!$failedUid -or $oldUid -cne $failedUid) { throw 'The observed Pod changed. Repeat diagnosis before deletion.' }
Invoke-Ch003Kubectl -n ch003 delete pod unschedulable-demo --timeout=90s
Invoke-Ch003Kubectl -n ch003 create -f $fixed
Invoke-Ch003Kubectl -n ch003 wait --for=condition=Ready pod/unschedulable-demo --timeout=180s
Invoke-Ch003Kubectl -n ch003 get pod unschedulable-demo -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,NODE:.spec.nodeName,PHASE:.status.phase'
$newUid = Invoke-Ch003Kubectl -n ch003 get pod unschedulable-demo -o jsonpath='{.metadata.uid}'
if (!$newUid -or $oldUid -eq $newUid) { throw 'Replacement identity not verified' }
$oldUid
```

Expect a different UID and an assigned node. The name still describes the original failure. If scheduling succeeds but startup stalls, inspect the new Pod’s container state. Events for the old UID may still appear under the reused name. Filter by the involved object UID to separate the two histories. This preflight cannot prevent a concurrent change between the read and delete. No node labels or scheduler settings changed.

## 11. Troubleshooting playbook

| Symptom | First check | Likely next investigation |
|---|---|---|
| `kubectl` cannot connect | Current context and API endpoint | API server reachability, certificates, network |
| API server returns errors | `Invoke-Ch003Kubectl get --raw '/readyz?verbose'` where authorized | API server dependencies and etcd health |
| Pod stays Pending | `kubectl describe pod` and events | Requests, taints, selectors, topology, PVCs |
| Pod assigned but not running | `kubectl describe pod`, container status | Image pull, CRI, volume mount, CNI |
| Pod Running but not Ready | Readiness conditions and application logs | Probe failures, application dependencies |
| Service has no healthy backends | `kubectl get endpointslices` | Selectors, Pod readiness, ports |
| Node NotReady | `kubectl describe node` | kubelet, runtime, disk, memory, CNI |

**Incident workflow:** Record cluster/context, namespace, timestamps, affected workloads, events and node conditions before changing anything. Identify whether failure is in API/control plane, scheduling, node runtime, networking, storage or application readiness. Prefer narrowly scoped remediation with an explicit rollback.

### Useful commands

```powershell
Invoke-Ch003Kubectl get nodes
Invoke-Ch003Kubectl get pods -A -o wide
Invoke-Ch003Kubectl get events -A --sort-by=.metadata.creationTimestamp
$webPod = Invoke-Ch003Kubectl -n ch003 get pods -l app=architecture-web -o jsonpath='{.items[0].metadata.name}'
if (!$webPod) { throw 'Inspect the Deployment and ReplicaSet first' }
Invoke-Ch003Kubectl -n ch003 describe pod $webPod
Invoke-Ch003Kubectl -n ch003 logs $webPod --tail=30
```

Use `--previous` only when a prior container instance exists and its logs remain available. For an unassigned Pod, start with conditions and events.

## 12. Managed Kubernetes: EKS, AKS, GKE

| Area | Self-managed/kubeadm | EKS | AKS | GKE |
|---|---|---|---|---|
| Control-plane lifecycle | Operator responsibility | AWS-managed | Azure-managed | Google-managed |
| etcd operations | Operator responsibility | Provider-managed | Provider-managed | Provider-managed |
| Node operations | Operator responsibility | Shared responsibility, depends on compute mode | Shared responsibility, depends on node mode | Shared responsibility, Standard vs Autopilot |
| CNI/network integration | Operator-selected | AWS VPC CNI or supported alternatives | Azure networking options | GKE-managed networking choices |
| Application reliability | Workload owner | Workload owner | Workload owner | Workload owner |

**Do not infer** that managed control planes eliminate responsibility for RBAC, workload identity, networking policy, resource sizing, observability, backup strategy, or application recovery.

## 13. Production SRE practices

- Use at least the provider-supported HA design for critical workloads; a single-control-plane kind cluster is a learning tool.
- Protect Kubernetes API access with least privilege, audit logging, secure authentication, and approved network controls.
- Monitor API request latency/error rates, node readiness, scheduling latency, Pod restarts, DNS availability and Service-level indicators.
- Distinguish control-plane incidents from workload/node failures; they have different recovery owners.
- Maintain version compatibility across control plane, kubelet, CNI, CSI and add-ons.
- Never directly alter etcd state or restart control-plane services in production without an approved, tested recovery plan.

## 14. Acceptance checklist

- [ ] Tooling verified and disposable cluster created.
- [ ] Dedicated kubeconfig and context confirmed before modifying resources.
- [ ] Control-plane components and API discovery inspected.
- [ ] Node runtime and kubelet versions recorded.
- [ ] Deployment, ReplicaSet and Pod ownership traced.
- [ ] Scheduler-assigned node and Pod readiness verified.
- [ ] Unschedulable Pod failure identified from events.
- [ ] Replacement Pod successfully scheduled and became Ready.
- [ ] Cleanup performed.

## 15. Cleanup

Deleting this kind cluster removes every namespace and all local cluster data. Confirm the Docker engine and the single node belong to this exercise. Skip deletion if you cannot verify ownership.

```powershell
$currentEngine = docker context show
if ($LASTEXITCODE -ne 0 -or !$labEngine -or $currentEngine -ne $labEngine) { throw 'Check Docker context' }
Invoke-Ch003Kubectl get nodes -o wide
```

Only after verifying `k8s-admin-ch003-control-plane`, run the following in the same session.

```powershell
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch003-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch003 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch003') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $labDir.FullName
```

Keep the two manifests for comparison. If the dedicated kubeconfig remains, verify its path in the lab folder before removing only that file with `Remove-Item -LiteralPath $labConfig`.

## 16. Knowledge check

1. Why does the scheduler not directly launch containers?
2. Which component persists Kubernetes API state?
3. What is the relationship between Deployment, ReplicaSet and Pod?
4. What does kubelet do after a Pod is assigned to its node?
5. Why can a Pod be Running but not Ready?
6. Which control-plane responsibilities are typically managed by EKS, AKS and GKE?
7. Why is `kubectl describe pod` often more useful than restarting a Pending Pod?

### Answer guide

1. The scheduler chooses a feasible node and submits a binding. The node’s kubelet manages execution through the runtime.
2. The API server writes the cluster’s API state to etcd. Application files in volumes require separate protection.
3. The Deployment manages ReplicaSets. A ReplicaSet maintains the requested Pods. Use controller owner references and UIDs to trace the chain.
4. The kubelet coordinates local prerequisites, asks the runtime to start containers, runs configured probes and reports status.
5. Running describes lifecycle phase. A running process can still fail a readiness probe or depend on a readiness gate.
6. Managed providers operate the API server and backing control-plane infrastructure. Check your service mode for node maintenance, upgrade choices and recovery responsibilities.
7. Pending covers both placement delays and startup work. Node assignment, conditions and events distinguish the two. Recreating an unchanged Pod repeats an impossible selector.

### Official references

- [Cluster architecture](https://kubernetes.io/docs/concepts/architecture/)
- [Control plane and node communication](https://kubernetes.io/docs/concepts/architecture/control-plane-node-communication/)
- [API health endpoints](https://kubernetes.io/docs/reference/using-api/health-checks/)
- [Static and mirror Pods](https://kubernetes.io/docs/tasks/configure-pod-container/static-pod/)
- [Deployment reconciliation](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Pod lifecycle and conditions](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)
- [Node selection](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/)
- [Owner references](https://kubernetes.io/docs/concepts/overview/working-with-objects/owners-dependents/)
- [kind cluster configuration](https://kind.sigs.k8s.io/docs/user/quick-start/)
- [Amazon EKS security responsibilities](https://docs.aws.amazon.com/eks/latest/userguide/security.html)
- [AKS core concepts](https://learn.microsoft.com/en-us/azure/aks/core-aks-concepts)
- [GKE shared responsibility](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/shared-responsibility)
- [kubectl wait conditions](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_wait/)

## 17. Status and next chapter

**Draft complete; lab execution has not been independently verified.** Mark Lab Validated only after executing the lab, and Complete after review.

---

[← Previous · 002](002-containers-images-and-container-runtimes.md) · [Chapter index](../README.md) · [Next · Chapter 004 — Control Plane, Worker Nodes and etcd →](004-control-plane-worker-nodes-and-etcd.md)
