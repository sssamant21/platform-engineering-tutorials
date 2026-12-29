# Chapter 016 — Pod Architecture and Lifecycle

**Track:** Kubernetes Administration | **Part 04:** Pods and Workload Controllers | **Status:** Draft — first content review complete, runtime validation pending

## 1. Learning outcomes

By the end of this chapter, you will be able to:

1. Explain the Pod as Kubernetes' smallest deployable unit and distinguish it from a container and a controller.
2. Identify the pause/sandbox infrastructure, shared Pod network namespace, storage, and container runtime interactions.
3. Trace scheduling, Pod conditions, phases, container states, probes, and termination.
4. Investigate Pending, ContainerCreating, Running, CrashLoopBackOff, and Terminating symptoms without confusing phase with kubectl's STATUS column.
5. Configure resource requests/limits, termination grace periods, and application shutdown behavior.
6. Perform controlled Pod failure and recovery exercises and capture operational evidence.
7. Explain why production workloads generally need controllers instead of standalone Pods.

## 2. Pod architecture

A client submits a Pod directly or a controller creates one. For a Deployment, the Deployment controller manages ReplicaSets and a ReplicaSet maintains the desired Pods. These components coordinate through the API server.

On a typical Linux node, the kubelet uses the Container Runtime Interface (CRI) to ask a runtime such as containerd to create a Pod sandbox. The runtime usually invokes CNI plugins for networking. The kubelet coordinates volume setup with storage plugins such as CSI drivers where applicable. A pause container can hold shared namespaces alive across application restarts. Treat that container as a runtime detail.

A **Pod** groups one or more closely coupled containers that share networking and can share mounted volumes. Containers in the same Pod share an IP address and port space and can reach each other using `localhost`. They do **not** automatically share a process namespace or filesystem. Process namespace sharing requires explicit configuration; shared data requires volumes.

The sandbox or infrastructure container establishes the Pod-level execution environment. Its exact implementation varies by runtime and platform. A Pod is scheduled as a unit onto **one node**; its containers are not independently distributed across nodes.

### Pod versus container versus controller

| Concept | Role | SRE implication |
|---|---|---|
| Container | Runs a process/image | Can restart within the same Pod |
| Pod | Scheduling and networking unit | Replacement always has a new UID. IPs can be reused |
| ReplicaSet | Maintains a target count of Pods | Recreates deleted Pods |
| Deployment | Manages ReplicaSets and rollout history | Preferred for stateless applications |
| StatefulSet | Stable identity and ordered management | Common for stateful workloads |
| DaemonSet | Runs Pods across eligible nodes | Agents and node services |
| Job/CronJob | Finite or scheduled execution | Batch semantics differ from long-running services |

**Production rule:** A standalone Pod is suitable for controlled experiments, but is not automatically recreated if deleted. If the desired replica count is unchanged, a ReplicaSet attempts to replace a deleted Pod. Admission, scheduling or startup failures can still prevent recovery.

## 3. Pod specification essentials

Read this example without applying it. The lab creates its own namespace in section 9. The image tag can change, so record the resolved image ID during testing and use reviewed digests for reproducible deployments.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: example
  namespace: training
  labels:
    app: example
spec:
  restartPolicy: Always
  terminationGracePeriodSeconds: 30
  containers:
    - name: web
      image: nginx:stable
      ports:
        - containerPort: 80
      resources:
        requests:
          cpu: 50m
          memory: 64Mi
        limits:
          cpu: 500m
          memory: 256Mi
      readinessProbe:
        httpGet:
          path: /
          port: 80
        periodSeconds: 5
```

A Pod spec describes containers, images, commands, environment, volumes, service account, security context, resources, scheduling constraints, probes, and restart policy. Most Pod spec fields are immutable after creation; controllers generally replace Pods to apply template changes.

### Requests and limits

CPU requests influence scheduling and CPU shares; CPU limits can throttle workloads. Memory requests influence placement and QoS; exceeding memory limits can lead to OOM termination. Node memory pressure may trigger evictions independently of a container's limit. The scheduler evaluates requests against **allocatable** node resources, not observed free memory.

### Restart policies

For ordinary app containers without individual overrides, `Always` restarts even after a clean exit, `OnFailure` restarts after failure and `Never` leaves the container stopped. Native sidecars use their own `Always` policy. Deployment Pod templates use `Always`. A container restart does not mean the Pod object was recreated.

## 4. Lifecycle states: phases, conditions, and container states

### Pod phases

| Phase | Meaning | Common interpretation |
|---|---|---|
| Pending | Accepted, awaiting setup of one or more containers | Scheduling, volumes, image setup |
| Running | Bound to a node, all containers created, at least one running, starting or restarting | Does **not** guarantee application readiness |
| Succeeded | All containers terminated successfully; won't restart | Typical completed batch Pod |
| Failed | All containers terminated and at least one failed | Terminal failure |
| Unknown | Pod state could not be obtained | Node/kubelet communication problems |

The `STATUS` column shown by `kubectl get pods` is a human-oriented summary and may show `CrashLoopBackOff`, `ImagePullBackOff`, `Terminating`, or `ContainerCreating`. These are **not Pod phases**.

### Conditions

Important Pod conditions include `PodScheduled`, `Initialized`, `ContainersReady`, and `Ready`. Some clusters expose additional conditions such as `PodReadyToStartContainers`. Inspect the actual condition list; do not assume every condition exists on every Kubernetes version.

### Container states

- **Waiting:** not currently running; reason can include `ContainerCreating` or `CrashLoopBackOff`.
- **Running:** process started, with a start timestamp.
- **Terminated:** process exited; inspect exit code, reason, start and finish times.

`restartCount` is reported per container and may reset after node state loss. The count is not the number of Pod recreations.

## 5. Scheduling and startup sequence

1. Client creates the Pod through the API server.
2. Admission validates/defaults the object.
3. For a normally scheduled Pod, the scheduler chooses an eligible node and binds the Pod.
4. Kubelet observes the assigned Pod and asks the runtime to establish a sandbox.
5. Network setup, volume mounts, image pulls, and init-container processing occur.
6. Regular init containers must finish successfully before app containers start. Native sidecars can keep running alongside the app.
7. Startup, readiness, and liveness probes run according to their configuration.
8. The kubelet updates status throughout. For a selector-based Service, the EndpointSlice controller tracks matching Pods and publishes readiness.

The sequence can overlap internally; avoid assuming a single universal order for every runtime, volume driver, or init/sidecar configuration.

## 6. Probes and application availability

| Probe | Question answered | Failure effect |
|---|---|---|
| Startup | Has the application finished starting? | Gates readiness and liveness until success. Repeated failure triggers container termination |
| Readiness | Should this Pod receive Service traffic? | Marks the Pod unready after the failure threshold. The endpoint may still be listed |
| Liveness | Should this container be restarted? | Repeated failures trigger container termination |

After a startup or liveness failure, restart behavior depends on the applicable restart policy. A failed readiness check alone leaves the process running. Custom readiness gates can keep a Pod unready even when all containers are ready. Normal Service routing excludes unready endpoints, with exceptions such as `publishNotReadyAddresses`.

**Probe design:** Use a lightweight, reliable readiness endpoint; avoid liveness checks that fail during transient dependency outages. Overaggressive liveness checks can amplify incidents. HTTP 200 alone does not guarantee the application's downstream dependencies are healthy.

## 7. Termination and graceful shutdown

A Pod deletion normally begins a grace period. Kubelet asks the runtime to stop containers (typically SIGTERM followed by forced termination after the grace period). If configured, `preStop` runs before termination signaling and consumes the same grace-period budget. Endpoint readiness and traffic removal can be asynchronous, so applications should stop accepting new work and finish in-flight work appropriately.

Important distinctions:

- A deletion timestamp indicates deletion was requested, not that all cleanup finished.
- Finalizers can block API object removal.
- `kubectl delete pod --force --grace-period=0` bypasses normal graceful termination assumptions and may leave processes running temporarily on an unreachable node. **Do not use it as a default production fix.**
- The Eviction API respects PodDisruptionBudgets. Direct Pod deletion bypasses them. Node failure can also disrupt more replicas than the budget allows.

## 8. Lab prerequisites and safety

Use PowerShell on Windows with Docker Desktop in Linux container mode, kind and kubectl. Confirm the local Docker engine and use one session throughout the exercise. Keep the working folder private and outside Git. Use a disposable single-node cluster with access to the NGINX and BusyBox images. Use PowerShell 7.3 or newer on Windows. When invoking the lab helper, quote the literal `'--'` before a container command so PowerShell forwards the separator to kubectl.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch016') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch016 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
kind create cluster --name k8s-admin-ch016 --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch016-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch016Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch016 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch016Kubectl wait --for=condition=Ready node/k8s-admin-ch016-control-plane --timeout=180s
Invoke-Ch016Kubectl get nodes
$clusterUid = Invoke-Ch016Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify the context is `kind-k8s-admin-ch016` and the only node is the expected Ready control-plane node.

## 9. Lab A — Inspect Pod anatomy and shared networking

### Step A1 — Create namespace and multi-container Pod

Persist the namespace first. A server dry run discards changes, so a dry-run Namespace cannot supply the namespace for a subsequent Pod request.

```powershell
@'
apiVersion: v1
kind: Namespace
metadata:
  name: ch016
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\namespace.yaml
Invoke-Ch016Kubectl create -f .\namespace.yaml
Invoke-Ch016Kubectl wait --for=jsonpath='{.status.phase}'=Active namespace/ch016 --timeout=60s
$namespaceIds = @{}
$namespaceIds['ch016'] = Invoke-Ch016Kubectl get namespace ch016 -o jsonpath='{.metadata.uid}'
if (!$namespaceIds['ch016']) { throw 'Missing namespace identity' }

@'
apiVersion: v1
kind: Pod
metadata:
  name: shared-pod
  namespace: ch016
  labels:
    app: shared-pod
spec:
  containers:
    - name: web
      image: nginx:stable
      ports:
        - containerPort: 80
      resources:
        requests:
          cpu: 25m
          memory: 32Mi
        limits: {cpu: 250m, memory: 128Mi}
      readinessProbe:
        httpGet: {path: /, port: 80}
        periodSeconds: 3
    - name: toolbox
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits: {cpu: 100m, memory: 64Mi}
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\shared-pod.yaml

Invoke-Ch016Kubectl apply --dry-run=server -f .\shared-pod.yaml
Invoke-Ch016Kubectl apply -f .\shared-pod.yaml
Invoke-Ch016Kubectl -n ch016 wait --for=condition=Ready pod/shared-pod --timeout=180s
Invoke-Ch016Kubectl -n ch016 get pod shared-pod -o wide
```

**Expected:** Pod shows `2/2` containers Ready.

### Step A2 — Verify localhost networking

```powershell
Invoke-Ch016Kubectl -n ch016 exec shared-pod -c toolbox '--' wget -qO- http://127.0.0.1:80
Invoke-Ch016Kubectl -n ch016 exec shared-pod -c toolbox '--' hostname
Invoke-Ch016Kubectl -n ch016 get pod shared-pod -o jsonpath='{.status.podIP}'
```

**Expected:** BusyBox retrieves the NGINX welcome page through localhost despite running in a different container. This demonstrates shared Pod networking, not shared filesystem or process namespace.

### Step A3 — Inspect container states

```powershell
Invoke-Ch016Kubectl -n ch016 describe pod shared-pod
$shared = Invoke-Ch016Kubectl -n ch016 get pod shared-pod -o json | ConvertFrom-Json
$shared.status.containerStatuses | Format-Table name,ready,restartCount,imageID
$shared.status.conditions | Format-Table type,status,reason
```

## 10. Lab B — Pod phases and controlled completion

Create a short-lived Pod with `restartPolicy: Never`:

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: completed-task
  namespace: ch016
spec:
  restartPolicy: Never
  containers:
    - name: task
      image: busybox:1.36.1
      command: ["sh", "-c", "echo task-complete; sleep 2; exit 0"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits: {cpu: 100m, memory: 64Mi}
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\completed-task.yaml

Invoke-Ch016Kubectl apply -f .\completed-task.yaml
Invoke-Ch016Kubectl -n ch016 wait --for=jsonpath='{.status.phase}'=Succeeded pod/completed-task --timeout=180s
Invoke-Ch016Kubectl -n ch016 get pod completed-task -o jsonpath='{.status.phase}'
Invoke-Ch016Kubectl -n ch016 logs completed-task
```

**Expected:** `Succeeded` and `task-complete`. A completed standalone Pod remains in the API until deleted or otherwise cleaned up.

## 11. Lab C — Diagnose CrashLoopBackOff versus Pod phase

### Step C1 — Create a deliberately failing container

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: crash-demo
  namespace: ch016
spec:
  restartPolicy: Always
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "echo intentional-failure; exit 1"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits: {cpu: 100m, memory: 64Mi}
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\crash-demo.yaml

Invoke-Ch016Kubectl apply -f .\crash-demo.yaml
$deadline = (Get-Date).AddSeconds(180)
do {
    $crash = Invoke-Ch016Kubectl -n ch016 get pod crash-demo -o json | ConvertFrom-Json
    $state = $crash.status.containerStatuses | Where-Object name -eq app
    if ($state.restartCount -ge 1 -and $state.state.waiting.reason -eq 'CrashLoopBackOff' -and
        $state.lastState.terminated.exitCode -eq 1) { break }
    if ((Get-Date) -ge $deadline) { throw 'Inspect crash-demo events and container state' }
    Start-Sleep 2
} while ($true)
$crash.metadata.uid
$crash.status.phase
$state | Format-List restartCount,state,lastState
Invoke-Ch016Kubectl -n ch016 describe pod crash-demo
Invoke-Ch016Kubectl -n ch016 logs crash-demo -c app --previous
```

**Expected:** container repeatedly exits with code 1 and enters restart backoff. Depending on timing, `kubectl get` may show `Error`, `Running`, or `CrashLoopBackOff`; the Pod phase and container waiting/terminated state are distinct. The previous log should contain `intentional-failure`. Log retention is limited. A missing log requires investigation.

### Step C2 — Inspect precise status

```powershell
Invoke-Ch016Kubectl -n ch016 get pod crash-demo -o jsonpath='{.status.phase}'
Invoke-Ch016Kubectl -n ch016 get pod crash-demo -o jsonpath='{.status.containerStatuses[0].restartCount}'
Invoke-Ch016Kubectl -n ch016 get pod crash-demo -o yaml
```

**Expected:** restart count increases over time; record the actual container state and exit reason.

## 12. Lab D — Scheduling failure and recovery

### Step D1 — Create an unschedulable Pod

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: pending-demo
  namespace: ch016
spec:
  nodeSelector:
    training.example.com/nonexistent-node: "true"
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits: {cpu: 100m, memory: 64Mi}
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\pending-demo.yaml

Invoke-Ch016Kubectl apply -f .\pending-demo.yaml
Invoke-Ch016Kubectl -n ch016 wait --for=condition=PodScheduled=False pod/pending-demo --timeout=120s
$pending = Invoke-Ch016Kubectl -n ch016 get pod pending-demo -o json | ConvertFrom-Json
$scheduled = $pending.status.conditions | Where-Object type -eq PodScheduled
$scheduled | Format-List reason,message
if ($pending.status.phase -ne 'Pending' -or $scheduled.reason -ne 'Unschedulable' -or
    $scheduled.message -notmatch 'selector|affinity') { throw 'Check the actual scheduling constraint' }
Invoke-Ch016Kubectl -n ch016 describe pod pending-demo
```

**Expected:** `Pending` and `FailedScheduling` because no node matches the selector.

### Step D2 — Recover by recreating the standalone Pod

A Pod's nodeSelector is not generally mutable. Delete and recreate the **lab-only** Pod with a corrected manifest:

```powershell
(Get-Content .\pending-demo.yaml -Raw) -replace '(?m)^  nodeSelector:\r?\n    training.example.com/nonexistent-node: "true"\r?\n','' | Set-Content -ErrorAction Stop -Encoding ascii .\pending-fixed.yaml
if (Select-String -Path .\pending-fixed.yaml -Pattern 'nodeSelector|nonexistent-node') { throw 'Selector still present' }
Invoke-Ch016Kubectl create --dry-run=client -f .\pending-fixed.yaml -o yaml
Invoke-Ch016Kubectl -n ch016 delete pod pending-demo --timeout=120s
Invoke-Ch016Kubectl apply --dry-run=server -f .\pending-fixed.yaml
Invoke-Ch016Kubectl apply -f .\pending-fixed.yaml
Invoke-Ch016Kubectl -n ch016 wait --for=condition=Ready pod/pending-demo --timeout=180s
```

**Expected:** Pod schedules and becomes Ready. Compare the UID below with the original. Reusing the name creates a different object.

```powershell
$fixedUid = Invoke-Ch016Kubectl -n ch016 get pod pending-demo -o jsonpath='{.metadata.uid}'
if (!$fixedUid -or $fixedUid -eq $pending.metadata.uid) { throw 'Replacement UID missing or unchanged' }
```

## 13. Lab E — Readiness and Service endpoint behavior

### Step E1 — Deploy a managed application

```powershell
@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch016
spec:
  replicas: 2
  selector:
    matchLabels:
      app: web
  template:
    metadata:
      labels:
        app: web
    spec:
      containers:
        - name: nginx
          image: nginx:stable
          ports:
            - containerPort: 80
          readinessProbe:
            httpGet:
              path: /
              port: 80
            periodSeconds: 5
          resources:
            requests:
              cpu: 25m
              memory: 32Mi
            limits: {cpu: 250m, memory: 128Mi}
---
apiVersion: v1
kind: Service
metadata:
  name: web
  namespace: ch016
spec:
  selector:
    app: web
  ports:
    - port: 80
      targetPort: 80
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\web.yaml

Invoke-Ch016Kubectl apply -f .\web.yaml
Invoke-Ch016Kubectl -n ch016 rollout status deployment/web --timeout=180s
# This lab uses a selector-based Service. Require Pod identity for every ready target.
function Wait-Ch016Web {
    param([string]$ExcludedUid)
    $deadline = (Get-Date).AddSeconds(180)
    do {
        $pods = Invoke-Ch016Kubectl -n ch016 get pods -l app=web -o json | ConvertFrom-Json
        $slices = Invoke-Ch016Kubectl -n ch016 get endpointslices -l kubernetes.io/service-name=web -o json | ConvertFrom-Json
        $ready = @($pods.items | Where-Object {
            !$_.metadata.deletionTimestamp -and ($_.status.conditions | Where-Object {
                $_.type -eq 'Ready' -and $_.status -eq 'True'
            })
        })
        $ids = @($ready | ForEach-Object { $_.metadata.uid } | Sort-Object -Unique)
        $targets = @($slices.items | ForEach-Object { $_.endpoints } | Where-Object {
            $_.conditions.ready -eq $true -and !$_.conditions.terminating
        } | ForEach-Object {
            if ($_.targetRef.kind -ne 'Pod' -or !$_.targetRef.uid) {
                throw 'Ready endpoint lacks an identifiable Pod target. Inspect the lab Service and all slices.'
            }
            $_.targetRef.uid
        } | Sort-Object -Unique)
        if ($ids.Count -eq 2 -and $targets.Count -eq 2 -and $ids -notcontains $ExcludedUid -and
            !(Compare-Object $ids $targets)) { return $ready }
        Start-Sleep 2
    } while ((Get-Date) -lt $deadline)
    throw 'Inspect Ready conditions, selectors and EndpointSlice targetRef values'
}
$before = @(Wait-Ch016Web)
$before.metadata | Format-Table name,uid
Invoke-Ch016Kubectl -n ch016 exec shared-pod -c toolbox '--' wget -T 5 -t 1 -qO- http://web:80/
```

**Expected:** two distinct Ready Pod UIDs match the ready EndpointSlice targets. A dual-stack cluster can list the same Pod twice across address families. The HTTP request also checks DNS and a working Service path, but one request cannot prove both backends served traffic.

### Step E2 — Contrast controller-managed replacement

```powershell
$victim = $before[0]
$owner = $victim.metadata.ownerReferences | Where-Object controller -eq $true
if ($owner.kind -ne 'ReplicaSet') { throw 'Unexpected Pod owner' }
$rs = Invoke-Ch016Kubectl -n ch016 get replicaset $owner.name -o json | ConvertFrom-Json
$parent = $rs.metadata.ownerReferences | Where-Object controller -eq $true
$webUid = Invoke-Ch016Kubectl -n ch016 get deployment web -o jsonpath='{.metadata.uid}'
if (!$webUid -or $parent.uid -ne $webUid -or $rs.metadata.uid -ne $owner.uid -or $parent.kind -ne 'Deployment' -or $parent.name -ne 'web') {
    throw 'Unexpected ownership chain'
}
$currentPod = Invoke-Ch016Kubectl -n ch016 get pod $victim.metadata.name -o json | ConvertFrom-Json -ErrorAction Stop
if (!$victim.metadata.uid -or $currentPod.metadata.uid -cne $victim.metadata.uid -or $currentPod.metadata.deletionTimestamp) {
    throw 'Original Pod changed. Repeat the ownership check.'
}
Invoke-Ch016Kubectl -n ch016 delete pod $victim.metadata.name --timeout=120s
$after = @(Wait-Ch016Web -ExcludedUid $victim.metadata.uid)
$after.metadata | Format-Table name,uid
$new = @($after | Where-Object { $_.metadata.uid -notin $before.metadata.uid })
if ($new.Count -ne 1 -or @($new[0].metadata.ownerReferences | Where-Object {
        $_.controller -and $_.kind -eq 'ReplicaSet' -and $_.uid -ceq $owner.uid
    }).Count -ne 1) {
    throw 'Expected exactly one replacement from the same ReplicaSet'
}
Invoke-Ch016Kubectl -n ch016 exec shared-pod -c toolbox '--' wget -T 5 -t 1 -qO- http://web:80/
```

**Expected:** ReplicaSet creates a replacement with a different UID. Deleting `shared-pod` (standalone) would not cause automatic recreation.

## 14. Lab F — Graceful termination and deletion observation

Create a Pod whose shell traps termination and delays exit briefly. This is a controlled demonstration; actual shutdown behavior varies by image, shell, and runtime.

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: shutdown-demo
  namespace: ch016
spec:
  terminationGracePeriodSeconds: 20
  containers:
    - name: app
      image: busybox:1.36.1
      command:
        - sh
        - -c
        - |
          trap 'echo SIGTERM-received; sleep 5; exit 0' TERM
          echo started
          touch /tmp/armed
          while true; do sleep 1; done
      readinessProbe:
        exec:
          command: ["test", "-f", "/tmp/armed"]
        periodSeconds: 2
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits: {cpu: 100m, memory: 64Mi}
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\shutdown-demo.yaml

Invoke-Ch016Kubectl apply -f .\shutdown-demo.yaml
Invoke-Ch016Kubectl -n ch016 wait --for=condition=Ready pod/shutdown-demo --timeout=180s
```

Readiness now confirms the trap has been installed. In a second terminal in the same private lab directory, start the log stream and wait for `started`.

```powershell
kubectl --kubeconfig .\kind.kubeconfig --context kind-k8s-admin-ch016 -n ch016 logs -f shutdown-demo --timestamps
```

In the original session, request normal deletion and wait for removal.

```powershell
Invoke-Ch016Kubectl -n ch016 delete pod shutdown-demo --wait=false
Invoke-Ch016Kubectl -n ch016 get pod shutdown-demo --ignore-not-found -o yaml
Invoke-Ch016Kubectl -n ch016 wait --for=delete pod/shutdown-demo --timeout=90s
```

**Expected:** the stream shows `SIGTERM-received` when the handler starts. If missing, record signal handling as unverified. The message alone cannot prove a clean exit. If inspected before removal, `deletionTimestamp` is visible. It is also valid for the Pod to disappear before the inspection. Container logs may not remain accessible after deletion; capture logs beforehand or use centralized logging when evidence is required.

**Do not** use `--force --grace-period=0` to speed up this exercise.

## 15. Troubleshooting decision matrix

| Symptom | First evidence | Likely area |
|---|---|---|
| Pod Pending, no node | `describe pod` / FailedScheduling | Selectors, affinity, taints, requests |
| Pod Pending, node assigned | Events, init status, image and volume details | Image, CSI, CNI, runtime |
| ContainerCreating | Events, kubelet/runtime logs | Sandbox, network, volume |
| ImagePullBackOff | Events and imagePullSecrets | Registry, credentials, image tag |
| CrashLoopBackOff | `logs --previous`, exit code, restart count | Process crash, configuration, probes |
| Running but not Ready | Conditions, readiness probe, EndpointSlices | App readiness |
| OOMKilled | Container lastState, memory limit | Memory pressure/limit |
| Evicted | Pod reason/message, node conditions | Node resource pressure |
| Terminating too long | deletionTimestamp, finalizers, node reachability | Cleanup and shutdown |
| Pod deleted but reappears | OwnerReferences, ReplicaSet | Expected controller reconciliation |

### Production-safe read-only triage

```powershell
Invoke-Ch016Kubectl -n ch016 get pods -o wide
Invoke-Ch016Kubectl -n ch016 describe pod crash-demo
Invoke-Ch016Kubectl -n ch016 get events --sort-by=.metadata.creationTimestamp
Invoke-Ch016Kubectl -n ch016 logs crash-demo -c app --previous --tail=100
Invoke-Ch016Kubectl -n ch016 get pods -o json
Invoke-Ch016Kubectl get nodes -o wide
```

Always capture context, namespace, Pod name/UID, node, image, timestamps, container state, exit code, events, and relevant logs before remediation. Redact credentials and sensitive application data.

## 16. Production SRE/DBRE considerations

- Use Deployments for stateless services; use StatefulSets/Jobs where their semantics fit.
- Set resource requests based on observed workloads and capacity; review limits for CPU throttling and OOM risk.
- Design readiness and graceful shutdown for connection draining and in-flight requests.
- Keep liveness independent of transient downstream failures where possible.
- Use PodDisruptionBudgets and topology spread to reduce voluntary disruption, while ensuring spare capacity.
- Monitor restart rates, Pending time, readiness, OOM kills, evictions, and Pod startup latency.
- For PostgreSQL, Kafka, Elasticsearch, and other stateful systems, understand data ownership and storage attachment before deleting Pods.
- Never assume `Running` means healthy or `CrashLoopBackOff` is a Pod phase.

## 17. Cleanup and rollback

Save the evidence before cleanup. Verify the local engine, node and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch016)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne 'k8s-admin-ch016-control-plane') {
    throw 'Unexpected cluster membership'
}
Invoke-Ch016Kubectl get nodes
$currentUid = Invoke-Ch016Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
Invoke-Ch016Kubectl get pods -A
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT -or $env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker') { throw 'Check the lab provider' }
$plane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch016-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $plane -cne $originalControlPlane) { throw 'Original control plane not confirmed' }
foreach ($name in @('ch016')) {
    $currentId = Invoke-Ch016Kubectl get namespace $name -o jsonpath='{.metadata.uid}'
    if (!$namespaceIds[$name] -or $currentId -cne $namespaceIds[$name]) { throw 'Namespace changed. Stop cleanup.' }
}
Invoke-Ch016Kubectl delete namespace ch016 --timeout=180s
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch016-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch016 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch016') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 18. Acceptance checklist

- [ ] Created disposable kind cluster and verified context.
- [ ] Deployed a two-container Pod and demonstrated localhost networking.
- [ ] Inspected Pod phases, conditions, and container states.
- [ ] Ran a finite Pod to Succeeded.
- [ ] Reproduced a container restart/backoff and inspected previous logs.
- [ ] Reproduced FailedScheduling and recovered with a corrected manifest.
- [ ] Deployed a two-replica Deployment and verified Service endpoints.
- [ ] Deleted a managed Pod and verified controller replacement and new UID.
- [ ] Captured the TERM handler message and confirmed removal without force deletion.
- [ ] Captured sanitized diagnostic evidence.
- [ ] Cleaned up disposable resources.

## 19. Knowledge check

1. Why are all containers in a Pod scheduled to one node?
2. What do containers in the same Pod share automatically?
3. Why is CrashLoopBackOff not a Pod phase?
4. What is the difference between a container restart and a Pod replacement?
5. Why can a Running Pod be unavailable to Service traffic?
6. How do requests and limits affect scheduling and runtime behavior?
7. Why should liveness and readiness checks serve different purposes?
8. What happens when a standalone Pod is deleted versus a Deployment-managed Pod?
9. What are the risks of force-deleting a Pod on an unreachable node?
10. What evidence should an SRE capture before changing a failing Pod?

### Answer key

1. The scheduler binds the entire Pod to a node. Its containers depend on the same local sandbox and mounted resources.
2. Ordinary Pods share a network namespace, including loopback and ports. Mount a common volume for shared files. Process namespace sharing is opt-in.
3. CrashLoopBackOff describes a delay before another container start. Inspect the Pod phase separately.
4. A container can restart under the same Pod UID. A replacement Pod has a different UID, even when the name is reused.
5. A failed readiness probe or an unmet readiness gate can leave a running Pod outside normal Service routing. Also verify the Service selector.
6. Requests inform placement. CPU limits can cause throttling and memory limits can lead to OOM kills. For example, the two containers in Lab A request 35m CPU and 48Mi memory together.
7. Readiness controls traffic eligibility. Liveness should detect a fault that restarting can fix. Restarting every client during a database outage can make recovery harder.
8. A standalone Pod stays deleted. A ReplicaSet attempts to restore its desired count for the Deployment.
9. The API object can disappear while the original process continues writing. Verify node isolation and storage ownership before allowing a replacement writer.
10. Capture time, cluster, namespace, UID, ownership, node, phase, conditions, image ID, previous exit, restart count, events and redacted logs.

## 20. Chapter status and next

### Primary references

- [Pods and shared resources](https://kubernetes.io/docs/concepts/workloads/pods/)
- [Pod lifecycle and termination](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)
- [Startup, readiness and liveness probes](https://kubernetes.io/docs/concepts/workloads/pods/probes/)
- [EndpointSlice conditions](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Container resource management](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [API dry runs](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [ReplicaSet reconciliation](https://kubernetes.io/docs/concepts/workloads/controllers/replicaset/)
- [Disruptions and eviction](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [kubectl wait](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_wait/)
- [kind quick start](https://kind.sigs.k8s.io/docs/user/quick-start/)

### Validation status

**Draft.** Lab commands and acceptance outcomes are **not yet runtime-verified**. Promote to Lab Validated only after execution and evidence review.

---

[← Previous · 015](015-resource-management-and-administration-lab.md) · [Chapter index](../README.md) · [Next · Chapter 017 — Init Containers, Sidecars and Probes →](017-init-containers-sidecars-and-probes.md)
