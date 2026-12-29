# Chapter 001 — What Is Kubernetes? Architecture and Use Cases

**Track:** Kubernetes Administration · **Part:** 01 — Kubernetes Fundamentals · **Level:** Beginner · **Status:** Draft — lab execution pending

## 1. Learning objectives

By the end of this chapter you should be able to:
- Explain why container orchestration exists and when Kubernetes is appropriate.
- Distinguish a cluster, node, Pod, Deployment and Service.
- Describe declarative desired state and the reconciliation loop.
- Start a disposable Kubernetes cluster, deploy an application, scale it, expose it locally and clean up safely.
- Identify common startup and scheduling failures using `kubectl`.

## 2. What is Kubernetes?

Kubernetes (often abbreviated K8s) is an open-source platform for orchestrating containerized workloads. It schedules application Pods onto cluster nodes and continuously works to reconcile observed state with the desired state declared through the Kubernetes API.

Kubernetes provides workload scheduling, health-based restart/replacement, service discovery, rollout/rollback controls, resource management and extensible APIs. It does **not** automatically make an application highly available, back up its data, secure an insecure image, or fix application defects.

### Why orchestration?

Running one container with a container engine is straightforward. Operating hundreds of containers across hosts requires repeatable placement, health checks, updates, recovery, configuration and networking. Kubernetes provides common primitives to manage these tasks.

### When to use it

Kubernetes fits teams running multiple services, requiring automated scheduling, standardized deployment controls and consistent operations. A simple application may be better served by a managed application platform or a smaller deployment model: Kubernetes introduces real operational complexity.

## 3. Architecture and terminology

| Term | Meaning | Operational note |
|---|---|---|
| Cluster | Control plane plus worker nodes | The administrative boundary |
| API server | Front door for Kubernetes API operations | `kubectl` talks to this endpoint |
| etcd | Persistent key-value store for cluster state | Protect access and backups |
| Scheduler | Selects nodes for unscheduled Pods | Uses resource and scheduling constraints |
| Controller manager | Runs reconciliation controllers | Works toward desired state |
| Kubelet | Node agent that manages Pods | Reports node and Pod status |
| Container runtime | Runs containers through CRI | Commonly containerd |
| Pod | Smallest schedulable workload unit | Can contain multiple containers |
| Node | Machine registered with the cluster | A single kind node can host both control-plane components and application Pods |
| ReplicaSet | Maintains the requested number of matching Pods | Usually managed by a Deployment |
| Deployment | Manages ReplicaSets, typically for stateless applications | Supports rolling updates |
| Service | Named network abstraction, usually backed by Pods | Usually selects Pods by labels |

**Typical Deployment flow** (controllers run independently and retry) — An operator applies YAML → API server stores desired state → controllers create/update objects → scheduler assigns Pods → kubelet starts containers → status is reported back to API server.

### Predict what happens when a Pod disappears

Suppose you request two web replicas. The Deployment controller sets the size of a ReplicaSet. Its controller creates two Pods from the template. The scheduler selects a node for each Pod, and the kubelet asks the runtime to start the containers. These steps happen asynchronously. An accepted API request can still leave you with zero ready replicas while the node pulls the image.

If a container exits, the kubelet can restart it inside the same Pod. If you delete the Pod, the ReplicaSet controller creates a new Pod with a different unique identifier (UID). A Service follows matching labels as the set of Pods changes. In the lab, compare UIDs to tell these two recovery mechanisms apart.

## 4. Prerequisites and safety

Use a **non-production local machine** with Docker Desktop running Linux containers, `kubectl` and `kind`. Allocate enough resources for a local cluster (approximately 2 CPUs and 4 GiB of available RAM is a practical starting point; requirements vary).

Commands below use PowerShell syntax on Windows, but most `kubectl` commands are cross-platform. Install `kind` and `kubectl` from their official documentation and ensure your container engine is running. Do not execute cleanup commands against an unrelated cluster.

Use one PowerShell session throughout, except for the HTTP request. Run each block separately and stop on errors. Use a local Docker context and a fresh cluster name. The lab uses a mutable NGINX tag for convenience, so image contents can change between runs.

Verify tooling and check that Docker points to your local engine.

```powershell
docker context show
docker version
kind version
kubectl version --client
```

The first command prints a context name. Inspect its endpoint before creating anything. A name alone cannot establish locality. The version commands should show both Docker client and server details and the installed kind and kubectl versions. If Docker cannot reach its daemon, start Docker Desktop before proceeding.

## 5. Hands-on lab — Your first Kubernetes cluster

### Lab 5.1 — Create a disposable kind cluster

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
if ($LASTEXITCODE -ne 0 -or !$labEngine) { throw 'Check the local Docker context' }
$labName = 'k8s-admin-ch001'
$labConfig = Join-Path $HOME 'k8s-admin-ch001.kubeconfig'
$clusters = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $clusters -contains $labName -or (Test-Path $labConfig)) {
    throw 'Check kind and any existing lab resources. Do not reuse an existing cluster or file.'
}
kind create cluster --name $labName --kubeconfig $labConfig --wait 120s
if ($LASTEXITCODE -ne 0) { throw 'Cluster creation failed. Inspect the kind output.' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch001-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }

function Invoke-Ch001Kubectl {
    if (-not (Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch001 @args
    if ($LASTEXITCODE -ne 0) { throw 'kubectl failed. Inspect the error before continuing.' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch001Kubectl get nodes -o wide
Invoke-Ch001Kubectl get pods -A
```

Quote comma-separated resource lists when calling this PowerShell function. Otherwise PowerShell splits the list into an array and kubectl can treat later resource types as object names.

The helper runs kubectl with a dedicated configuration file and explicit context for every request. Keep this file private. Confirm the context is `kind-k8s-admin-ch001`, the node reports `Ready` and system Pods settle before continuing. If creation fails, inspect `kind get clusters` before retrying.

### Lab 5.2 — Create an isolated namespace and Deployment

```powershell
Invoke-Ch001Kubectl create namespace ch001
Invoke-Ch001Kubectl -n ch001 create deployment web --image=nginx:stable --replicas=2
Invoke-Ch001Kubectl -n ch001 rollout status deployment/web --timeout=180s
Invoke-Ch001Kubectl -n ch001 get 'deployments,replicasets,pods' -o wide
```

Expected: the Deployment shows **2/2** ready replicas and two running Pods. The first image pull may take time depending on network access.

Inspect desired versus observed state:

```powershell
Invoke-Ch001Kubectl -n ch001 describe deployment web
Invoke-Ch001Kubectl -n ch001 get deployment web -o yaml
Invoke-Ch001Kubectl -n ch001 get pods -l app=web
```

Notice the Deployment's `spec.replicas` (desired) and `status.readyReplicas` (observed).

### Lab 5.3 — Expose the application locally

```powershell
Invoke-Ch001Kubectl -n ch001 expose deployment web --port=80 --target-port=80 --name=web-service
Invoke-Ch001Kubectl -n ch001 get service web-service
Invoke-Ch001Kubectl -n ch001 get endpointslices -l kubernetes.io/service-name=web-service -o yaml
Invoke-Ch001Kubectl -n ch001 port-forward service/web-service 8080:80
```

Leave port-forward running in that terminal. In **another** PowerShell terminal:

```powershell
Invoke-WebRequest http://localhost:8080 -UseBasicParsing | Select-Object -ExpandProperty StatusCode
```

Expect the command to print **200**. Stop the tunnel with Ctrl+C in the first terminal. If PowerShell reports an interruption, verify the tunnel has stopped before continuing.

**What did you test?** Look for two Pod addresses with `conditions.ready: true` across the EndpointSlices. If they are missing, compare the Service selector with the Pod labels and check readiness. Port-forward selects one Pod through the Service and tunnels to its target port. A 200 confirms that one backend answered. Cluster DNS, routing through the Service IP and distribution across replicas still need separate in-cluster tests.

### Lab 5.4 — Scale and observe reconciliation

```powershell
Invoke-Ch001Kubectl -n ch001 scale deployment/web --replicas=3
Invoke-Ch001Kubectl -n ch001 rollout status deployment/web --timeout=180s
Invoke-Ch001Kubectl -n ch001 get deployment web
Invoke-Ch001Kubectl -n ch001 get pods -l app=web -o wide
```

Expect **3/3** ready replicas. Scaling alone does not create a Deployment revision. The status command follows the latest rollout by default. Check the actual Pod count and readiness below before deleting anything.

Delete one disposable replica. This interrupts any connections to that Pod and discards its writable layer. Never use this exercise on a shared workload.

```powershell
$before = (Invoke-Ch001Kubectl -n ch001 get pods -l app=web -o json | ConvertFrom-Json).items
$before | Select-Object -ExpandProperty metadata | Select-Object name,uid
$stable = @($before | Where-Object {
    $_.metadata.uid -and !$_.metadata.deletionTimestamp -and
    @($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }).Count -eq 1
})
if ($before.Count -ne 3 -or $stable.Count -ne 3) { throw 'Wait for 3 Ready Pods with no deletion in progress, then repeat the baseline.' }
$pod = $before[0].metadata.name
Invoke-Ch001Kubectl -n ch001 delete pod $pod --timeout=90s
Invoke-Ch001Kubectl -n ch001 get pods -l app=web -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,CONTAINER_READY:.status.containerStatuses[0].ready'
```

Repeat the final command for up to three minutes. Stop and inspect events if three containers do not become ready. Then check the Pod condition separately. A readiness gate can keep a Pod unready even when all containers are ready.

```powershell
Invoke-Ch001Kubectl -n ch001 wait --for=condition=Ready pod -l app=web --timeout=180s
$after = (Invoke-Ch001Kubectl -n ch001 get pods -l app=web -o json | ConvertFrom-Json).items
$healthy = @($after | Where-Object {
    $_.metadata.uid -and !$_.metadata.deletionTimestamp -and
    @($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }).Count -eq 1
})
$new = @($healthy | Where-Object { $_.metadata.uid -notin $before.metadata.uid })
if ($after.Count -ne 3 -or $healthy.Count -ne 3 -or $new.Count -ne 1 -or $before[0].metadata.uid -in $after.metadata.uid) {
    throw 'Replacement is inconclusive. Inspect readiness and UIDs before proceeding.'
}
Invoke-Ch001Kubectl -n ch001 get pods -l app=web -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,DELETING:.metadata.deletionTimestamp'
```

The wait command checks the selected objects. It cannot enforce a replica count. Confirm three current Pods with no deletion timestamps. Verify that the deleted UID is absent, the two other original UIDs remain and exactly one UID is new. If all three UIDs changed, check for a concurrent rollout. If a replacement stays Pending, inspect its events before changing anything.

### Lab 5.5 — View events and logs

```powershell
Invoke-Ch001Kubectl -n ch001 get events --sort-by=.metadata.creationTimestamp
Invoke-Ch001Kubectl -n ch001 logs deployment/web --tail=30
Invoke-Ch001Kubectl -n ch001 describe pods -l app=web
```

Events can expire. Deployment logs here come from one Pod, which may differ from the one that handled your request. A freshly started NGINX Pod may have little or no access-log output until it receives a request.

## 6. Troubleshooting practice

| Symptom | Investigate | Likely remediation |
|---|---|---|
| `kind create cluster` fails | `docker info`, Docker Desktop status | Start the container engine, check available memory |
| `kubectl` cannot connect | `kubectl --kubeconfig $labConfig config current-context` | Check the lab file and that kind is running |
| Pod is `Pending` | `Invoke-Ch001Kubectl -n ch001 describe pods -l app=web` | Check PodScheduled and events. If already assigned, inspect image pulls, volume mounts and initialization |
| Container is waiting with `ImagePullBackOff` | Pod events, image name, registry reachability | Fix image reference or registry access |
| Port 8080 is in use | Port-forward error | Use `8081:80` and test port 8081 |
| Ready replicas below desired | `Invoke-Ch001Kubectl -n ch001 get pods`, `describe`, `logs` | Diagnose readiness, startup or scheduling |

**Incident drill:** Explain why deleting one Deployment-managed Pod is usually recoverable but deleting the Deployment itself removes the controller's desired state. Do not try this in production.

## 7. Production operations perspective

- Treat Kubernetes YAML and access policies as version-controlled infrastructure.
- Set resource requests/limits and health probes deliberately; defaults alone are not a production standard.
- Use least-privilege RBAC, approved images, secret management and network segmentation.
- Monitor control-plane health, node conditions, workload readiness, restarts and service-level indicators.
- Spread replicas across available failure domains. A PodDisruptionBudget limits voluntary disruptions through the Eviction API. Direct Pod deletion in Lab 5.4 bypasses that protection, and a budget cannot prevent node failure.
- Establish backup, recovery, upgrade and rollback procedures before critical workloads go live.

## 8. Validation and acceptance checklist

- [ ] Cluster created and intended context verified.
- [ ] Node reported Ready and system Pods were inspected.
- [ ] Deployment reached 2/2 replicas.
- [ ] EndpointSlices showed two ready backends and one forwarded Pod returned HTTP 200.
- [ ] Deployment scaled to 3/3 replicas.
- [ ] Deleting a managed Pod caused a replacement.
- [ ] Events, describe output and logs were inspected.
- [ ] Cleanup completed.

## 9. Cleanup

Only delete the cluster you created in Lab 5.1. Verify the local Docker engine and node name before running the second block. Deleting the cluster removes the entire namespace along with all other data on that cluster.

```powershell
docker context show
Invoke-Ch001Kubectl get nodes
```

```powershell
if ($labName -ne 'k8s-admin-ch001' -or -not $labConfig) { throw 'Missing lab session' }
$currentEngine = docker context show
if ($LASTEXITCODE -ne 0 -or !$labEngine -or $currentEngine -ne $labEngine) { throw 'Docker context changed' }
$members = @(kind get nodes --name k8s-admin-ch001)
if ($LASTEXITCODE -ne 0 -or $members.Count -ne 1 -or $members[0] -ne 'k8s-admin-ch001-control-plane') { throw 'Verify the lab node' }
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch001-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch001 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect the cluster before retrying cleanup.' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains $labName) { throw 'Cluster removal could not be verified' }
$remaining
```

Confirm the listing succeeded and the name is absent. If the dedicated kubeconfig remains, remove only that lab file after checking its path.

## 10. Knowledge check

1. What is the difference between a Pod and a Deployment?
2. Which components schedule Pods and run containers on nodes?
3. Why does Kubernetes replace a deleted Deployment-managed Pod?
4. What is the purpose of a ClusterIP Service?
5. Why is a successful local NGINX deployment not proof of production readiness?

### Check your reasoning

1. A Pod runs one or more containers together. A Deployment manages the desired replica count and updates through ReplicaSets.
2. The scheduler chooses a node. The kubelet on that node directs the container runtime.
3. The ReplicaSet still requires three replicas. A new UID identifies a different Pod. Check its owner reference to attribute it to the same ReplicaSet.
4. A typical ClusterIP Service gives clients a stable internal IP while backend Pods change.
5. All three replicas share one node. Node failure can take down all three, and the default lab has no application-specific readiness probe.

### Official references

- [Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Pod lifecycles and identity](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)
- [Port forwarding](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_port-forward/)
- [Services](https://kubernetes.io/docs/concepts/services-networking/service/)
- [Cluster components](https://kubernetes.io/docs/concepts/architecture/)
- [Install kubectl on Windows](https://kubernetes.io/docs/tasks/tools/install-kubectl-windows/)
- [ReplicaSets](https://kubernetes.io/docs/concepts/workloads/controllers/replicaset/)
- [kind quick start](https://kind.sigs.k8s.io/docs/user/quick-start/)
- [EndpointSlice conditions](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)

## 11. Chapter completion status

**Draft complete; hands-on execution not independently verified.** Run the acceptance checklist in your local lab before updating the tracker to **Lab Validated** or **Complete**.

---

[Chapter index](../README.md) · [Next · Chapter 002 — Containers, Images and Container Runtimes →](002-containers-images-and-container-runtimes.md)
