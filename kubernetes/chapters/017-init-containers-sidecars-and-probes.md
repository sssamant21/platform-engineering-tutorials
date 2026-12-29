# Chapter 017 — Init Containers, Sidecars and Probes

**Track:** Kubernetes Administration | **Part 04:** Pods and Workload Controllers | **Status:** Draft — first content review complete, runtime validation pending

## 1. Learning objectives

After completing this chapter, you should be able to:

1. Explain ordinary init containers, native sidecars, and application containers, including their startup and shutdown ordering.
2. Select and configure startup, readiness, and liveness probes for realistic application behavior.
3. Distinguish container health, Pod readiness, Service endpoint readiness, and application dependency health.
4. Debug blocked initialization, sidecar failures, probe flapping, and CrashLoopBackOff.
5. Explain the shutdown order and observe the effects of probe thresholds.
6. Design safer production patterns for service meshes, log agents, secrets/bootstrap, and stateful workloads.
7. Complete a repeatable PowerShell lab on Windows and document evidence-based acceptance.

## 2. Architecture and lifecycle

Consider a Pod with a configuration generator, a local proxy and a web server. The kubelet processes the entries in `initContainers` in declaration order. Regular init containers and native sidecars can be interleaved.

| Stage | What allows progress? | What stays running? |
|---|---|---|
| Generator (regular init) | Writes configuration and exits successfully | Nothing from this step |
| Proxy (native sidecar) | Its startup probe succeeds, or the process is running if no startup probe exists | Proxy |
| Web server (app) | Its own startup probe succeeds before its readiness and liveness checks begin | Proxy and web server |
| Traffic eligibility | Containers are ready and any Pod readiness gates are satisfied | Both processes can run even while the Pod is unready |

A sidecar readiness probe contributes to Pod readiness. It cannot enforce startup order. Use a startup probe if the app must wait for the proxy to accept connections. During normal shutdown the kubelet waits for app containers to stop before stopping native sidecars in reverse declaration order. All share the Pod termination budget. If the app uses it up, the proxy may have no time to drain.

A Pod's containers share its network namespace and can share mounted volumes, but do not automatically share a filesystem or process namespace. Sidecars are not a separate top-level Kubernetes resource kind; they are containers in a Pod.

**Kubernetes compatibility:** Native sidecars use an entry under `spec.initContainers` with container-level `restartPolicy: Always`. This feature is stable starting with Kubernetes **v1.33**. Verify the target cluster version and admission support before applying the native sidecar lab. Ordinary multi-container sidecars defined in `spec.containers` work across many earlier Kubernetes versions, but have different lifecycle ordering.

## 3. Ordinary init containers

Ordinary init containers run sequentially before regular application containers. Each must complete successfully before the next ordinary init container or app container can proceed. They are useful for generating configuration, checking prerequisites, or preparing shared files.

Regular init containers do not support lifecycle hooks or startup, readiness and liveness probes. Design their commands to tolerate reruns. An `emptyDir` survives a container restart in the same Pod but a replacement Pod gets a fresh volume.

This Pod spec fragment illustrates shared storage. Run the complete manifests beginning in section 8.

```yaml
spec:
  initContainers:
    - name: prepare
      image: busybox:1.36.1
      command: ["sh", "-c", "echo ready > /shared/status"]
      volumeMounts:
        - name: shared
          mountPath: /shared
  containers:
    - name: app
      image: nginx:stable
      volumeMounts:
        - name: shared
          mountPath: /shared
  volumes:
    - name: shared
      emptyDir: {}
```

**Operational caution:** A network wait loop without a timeout can keep a Pod in initialization indefinitely. Readiness probes and application retry logic are often better than hard-blocking on a downstream service. Avoid putting passwords or access tokens into init-container command lines, logs, or ConfigMaps.

### Init failure behavior

These examples use the Pod restart policy. If the cluster enables `ContainerRestartRules`, inspect individual restart policies and rules on regular init and app containers because they can override the Pod default. With no override and Pod `restartPolicy: Always` or `OnFailure`, failed ordinary init containers are retried with backoff. With `restartPolicy: Never`, a failing init container causes the Pod to fail. Inspect `status.initContainerStatuses`, events, and logs using `kubectl logs pod/<name> -c <init-name>`.

## 4. Sidecars: classic and native

| Aspect | Classic sidecar in `containers` | Native sidecar in `initContainers` |
|---|---|---|
| Declaration | Regular container | Init container with `restartPolicy: Always` |
| Startup ordering | No built-in ordering relative to other app containers | Kubelet starts it during init sequence and advances when started (and startup probe succeeds if present) |
| Lifetime | Runs alongside app containers | Continues running alongside app containers |
| Shutdown ordering | No guaranteed sidecar-last semantics | Native sidecars terminate after main containers, in reverse order |
| Job completion | Running classic sidecar may prevent Pod completion | Native sidecar does not block Job completion after main containers finish |
| Version dependency | Broadly supported | Stable from Kubernetes v1.33 |

Native sidecar containers restart independently according to their special restart policy. Do not confuse `restartPolicy: Always` on a native sidecar with the Pod-wide restart policy.

### Resource planning

For ordinary container-level requests, compare the peak of the initialization stages with steady state for each resource. Include every sidecar that is already running at each stage. For example, a 50m proxy starting before a 400m generator needs 450m during generation. If the app requests 200m, steady state needs 250m. Plan for 450m plus any applicable Pod overhead. Scheduling the generator first would reduce the peak to 400m if it does not need the proxy.

### Production examples

- Service-mesh proxy: intercepts or manages traffic; coordinate readiness and shutdown.
- Log forwarder: tails shared files or forwards stdout-derived logs; ensure backpressure and retention.
- Certificate/secret refresh helper: writes to a shared volume; use approved workload identity and secret management.
- Local adapter/proxy: provides localhost access to an external system.

**Anti-patterns:** sidecars with unbounded CPU/memory use, broad privileges, hidden egress, or no observable health state.

## 5. Startup, readiness and liveness probes

### What each probe controls

| Probe | Purpose | On failure |
|---|---|---|
| Startup | Allow slow initialization without premature liveness/readiness evaluation | Kubelet stops that container after consecutive failures reach the threshold |
| Readiness | Determine whether container is ready for traffic | Pod readiness can become false; Service ready endpoints change |
| Liveness | Detect an irrecoverably unhealthy process | Kubelet stops that container at the failure threshold |

The applicable restart policy determines whether a stopped container restarts. In Labs E and F the Pod defaults to `Always`. A readiness failure does **not** restart the container. A liveness failure does **not** by itself remove the Pod from Service endpoints before termination; configure readiness separately. Startup probes suppress liveness/readiness execution until startup succeeds.

### Probe types

- **HTTP GET:** successful response codes are 200–399.
- **TCP socket:** checks whether a TCP connection can be established; not full application correctness.
- **Exec:** executes a command in the container; can be costly and prone to timeouts.
- **gRPC:** uses the gRPC health checking protocol; requires a numeric port and a server implementing that protocol.

Probe success does not prove that a distributed application is globally healthy. Choose checks that represent the purpose of each probe.

### Timing and failure budget

`successThreshold` must be 1 for startup and liveness. For a flapping readiness signal, requiring two consecutive successes can reduce rapid re-entry into service at the cost of slower recovery.

For a probe with `periodSeconds: 5` and `failureThreshold: 6`, allow roughly 30 seconds for planning. The first and sixth attempts start about 25 seconds apart at a steady cadence, but actual wall-clock timing depends on initial delay, probe duration, scheduling, and startup behavior. `timeoutSeconds` defaults to 1 second unless explicitly set. Avoid treating threshold multiplication as an exact SLA.

## 6. Probe design for production

A typical web workload:

```yaml
startupProbe:
  httpGet:
    path: /startup
    port: 8080
  periodSeconds: 5
  failureThreshold: 24
readinessProbe:
  httpGet:
    path: /ready
    port: 8080
  periodSeconds: 5
  timeoutSeconds: 2
  failureThreshold: 3
livenessProbe:
  httpGet:
    path: /live
    port: 8080
  periodSeconds: 10
  timeoutSeconds: 2
  failureThreshold: 3
```

This is a design example; the endpoints must actually exist in the application. A startup budget of approximately two minutes is appropriate only when supported by measured startup distributions. Avoid liveness checks that depend on transient database/network availability: they can trigger mass restarts during downstream incidents.

### Stateful workload considerations

For PostgreSQL, Elasticsearch, Kafka, and MongoDB, define readiness according to safe service participation, not just process existence. A process can be alive but not ready for reads or writes. Do not automatically restart an instance merely because cluster-wide dependencies are briefly unavailable. Validate operator-specific probe semantics before customizing managed workloads.

## 7. Lab prerequisites and safety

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch017') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch017 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
kind create cluster --name k8s-admin-ch017 --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch017-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch017Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch017 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch017Kubectl wait --for=condition=Ready node/k8s-admin-ch017-control-plane --timeout=180s
Invoke-Ch017Kubectl get nodes -o wide
Invoke-Ch017Kubectl version
$clusterUid = Invoke-Ch017Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify the context is `kind-k8s-admin-ch017` and the only node is the expected Ready control-plane node.

Record the server and kubelet versions for Lab C. Record resolved image IDs as tags such as `nginx:stable` may change. Use approved digests for repeatable deployments.

## 8. Lab A — Ordinary init container and shared volume

### Step A1 — Create namespace and init workload

Create the namespace before validating the Pod. A dry-run Namespace request leaves no stored namespace for the next request.

```powershell
@'
apiVersion: v1
kind: Namespace
metadata:
  name: ch017
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\namespace.yaml
Invoke-Ch017Kubectl create -f .\namespace.yaml
Invoke-Ch017Kubectl wait --for=jsonpath='{.status.phase}'=Active namespace/ch017 --timeout=60s
$namespaceIds = @{}
$namespaceIds['ch017'] = Invoke-Ch017Kubectl get namespace ch017 -o jsonpath='{.metadata.uid}'
if (!$namespaceIds['ch017']) { throw 'Missing namespace identity' }

@'
apiVersion: v1
kind: Pod
metadata:
  name: init-demo
  namespace: ch017
  labels:
    app: init-demo
spec:
  volumes:
    - name: shared
      emptyDir: {}
  initContainers:
    - name: prepare
      image: busybox:1.36.1
      command: ["sh", "-c", "echo initialized > /shared/status"]
      volumeMounts:
        - name: shared
          mountPath: /shared
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits: {cpu: 100m, memory: 64Mi}
  containers:
    - name: reader
      image: busybox:1.36.1
      command: ["sh", "-c", "cat /shared/status && exec sleep 3600"]
      volumeMounts:
        - name: shared
          mountPath: /shared
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits: {cpu: 100m, memory: 64Mi}
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\init-demo.yaml

Invoke-Ch017Kubectl apply --dry-run=server -f .\init-demo.yaml
Invoke-Ch017Kubectl apply -f .\init-demo.yaml
Invoke-Ch017Kubectl -n ch017 wait --for=condition=Ready pod/init-demo --timeout=180s
Invoke-Ch017Kubectl -n ch017 logs init-demo -c prepare
Invoke-Ch017Kubectl -n ch017 logs init-demo -c reader
Invoke-Ch017Kubectl -n ch017 get pod init-demo -o jsonpath='{.status.initContainerStatuses[0].state.terminated.reason}'
```

**Expected:** reader logs `initialized`, init container state is `Completed`, and Pod is Ready.

## 9. Lab B — Diagnose failed initialization

### Step B1 — Create a deliberately failing init container

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: init-failure
  namespace: ch017
spec:
  restartPolicy: Always
  initContainers:
    - name: prerequisite
      image: busybox:1.36.1
      command: ["sh", "-c", "echo prerequisite-unavailable; exit 1"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits: {cpu: 100m, memory: 64Mi}
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sleep", "3600"]
      resources:
        requests: {cpu: 10m, memory: 16Mi}
        limits: {cpu: 100m, memory: 64Mi}
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\init-failure.yaml

Invoke-Ch017Kubectl apply -f .\init-failure.yaml
$deadline = (Get-Date).AddSeconds(180)
do {
    $failed = Invoke-Ch017Kubectl -n ch017 get pod init-failure -o json | ConvertFrom-Json
    $init = $failed.status.initContainerStatuses | Where-Object name -eq prerequisite
    if ($init.restartCount -ge 1 -and $init.lastState.terminated.exitCode -eq 1 -and
        $init.state.waiting.reason -eq 'CrashLoopBackOff') { break }
    if ((Get-Date) -ge $deadline) { throw 'Inspect init status and events before recovery' }
    Start-Sleep 2
} while ($true)
if ($failed.status.containerStatuses | Where-Object { $_.state.running -or $_.state.terminated }) { throw 'Unexpected app container identity' }
$init | Format-List restartCount,lastState,state
Invoke-Ch017Kubectl -n ch017 describe pod init-failure
Invoke-Ch017Kubectl -n ch017 logs init-failure -c prerequisite --previous
```

**Expected:** Pod does not initialize; status may show `Init:Error` or `Init:CrashLoopBackOff` depending on timing. App container does not start.

### Step B2 — Recover safely

Ordinary Pod init-container commands cannot generally be changed in place. Delete this disposable Pod and recreate a corrected copy:

```powershell
(Get-Content .\init-failure.yaml -Raw).Replace('echo prerequisite-unavailable; exit 1','echo prerequisite-restored; exit 0') | Set-Content -ErrorAction Stop -Encoding ascii .\init-recovered.yaml
$fix = Invoke-Ch017Kubectl create --dry-run=client -f .\init-recovered.yaml -o json | ConvertFrom-Json
if ($fix.spec.initContainers[0].command[2] -ne 'echo prerequisite-restored; exit 0') { throw 'Check replacement' }
Invoke-Ch017Kubectl -n ch017 delete pod init-failure --timeout=120s
Invoke-Ch017Kubectl apply --dry-run=server -f .\init-recovered.yaml
Invoke-Ch017Kubectl apply -f .\init-recovered.yaml
Invoke-Ch017Kubectl -n ch017 wait --for=condition=Ready pod/init-failure --timeout=180s
Invoke-Ch017Kubectl -n ch017 logs init-failure -c prerequisite
$recovered = Invoke-Ch017Kubectl -n ch017 get pod init-failure -o json | ConvertFrom-Json
if ($recovered.metadata.uid -eq $failed.metadata.uid -or $recovered.status.initContainerStatuses[0].state.terminated.exitCode -ne 0) { throw 'Verify replacement and init exit' }
```

**Expected:** corrected init completes and app container starts. Confirm the replacement text before applying if the shell command was edited manually.

## 10. Lab C — Native sidecar lifecycle

**Compatibility gate:** Use a server and kubelet at v1.33 or newer for this stable-feature exercise. Some earlier releases support the feature. Record older environments as outside this lab baseline. Stop if server validation rejects the manifest and inspect the admission error.

### Step C1 — Create native sidecar and app

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: native-sidecar-demo
  namespace: ch017
spec:
  volumes:
    - name: shared
      emptyDir: {}
  initContainers:
    - name: sidecar
      image: busybox:1.36.1
      restartPolicy: Always
      command: ["sh", "-c", "echo sidecar-started > /shared/sidecar && exec sleep 3600"]
      startupProbe:
        exec:
          command: ["sh", "-c", "grep -qx sidecar-started /shared/sidecar"]
        periodSeconds: 2
        failureThreshold: 15
      volumeMounts:
        - name: shared
          mountPath: /shared
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits: {cpu: 100m, memory: 64Mi}
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "cat /shared/sidecar && exec sleep 3600"]
      volumeMounts:
        - name: shared
          mountPath: /shared
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits: {cpu: 100m, memory: 64Mi}
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\native-sidecar.yaml

Invoke-Ch017Kubectl apply --dry-run=server -f .\native-sidecar.yaml
Invoke-Ch017Kubectl apply -f .\native-sidecar.yaml
Invoke-Ch017Kubectl -n ch017 wait --for=condition=Ready pod/native-sidecar-demo --timeout=180s
$appLog = Invoke-Ch017Kubectl -n ch017 logs native-sidecar-demo -c app
$appLog
if ($appLog -cnotcontains 'sidecar-started') { throw 'Inspect the marker read by the application' }
$native = Invoke-Ch017Kubectl -n ch017 get pod native-sidecar-demo -o json | ConvertFrom-Json
$helper = $native.status.initContainerStatuses[0]
$helper | Format-List name,started,ready,state,restartCount
if (!$helper.started -or !$helper.state.running -or $helper.restartCount -ne 0 -or
    $native.status.containerStatuses[0].restartCount -ne 0) { throw 'Restarts can leave stale markers. Repeat the ordering test.' }
```

**Expected:** app reads `sidecar-started`; sidecar remains running. A successful native sidecar startup probe allows later init/app containers to proceed; it does not require sidecar termination. The marker demonstrates initial ordering only. A file in a shared volume can outlive a process restart. For a real proxy check its live listener or health API.

## 11. Lab D — Readiness failure during a rolling update

### Step D1 — Deploy healthy app

```powershell
@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch017
spec:
  replicas: 2
  strategy:
    type: RollingUpdate
    rollingUpdate: {maxUnavailable: 0, maxSurge: 1}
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
            periodSeconds: 3
            failureThreshold: 2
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
  namespace: ch017
spec:
  selector:
    app: web
  ports:
    - port: 80
      targetPort: 80
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\web.yaml

Invoke-Ch017Kubectl apply -f .\web.yaml
Invoke-Ch017Kubectl -n ch017 rollout status deployment/web --timeout=180s
# This lab uses a selector-based Service. Require Pod identity for every ready target.
function Wait-Ch017Web {
    $deadline = (Get-Date).AddSeconds(180)
    do {
        $pods = Invoke-Ch017Kubectl -n ch017 get pods -l app=web -o json | ConvertFrom-Json
        $slices = Invoke-Ch017Kubectl -n ch017 get endpointslices -l kubernetes.io/service-name=web -o json | ConvertFrom-Json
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
        if ($ids.Count -eq 2 -and $targets.Count -eq 2 -and
            !(Compare-Object $ids $targets)) { return $ready }
        Start-Sleep 2
    } while ((Get-Date) -lt $deadline)
    throw 'Inspect Ready conditions, selectors and EndpointSlice targetRef values'
}
$baseline = @(Wait-Ch017Web)
$baseline.metadata | Format-Table name,uid
Invoke-Ch017Kubectl -n ch017 exec init-demo -c reader '--' wget -T 5 -t 1 -qO- http://web/
```

**Expected:** the same two unique Pod UIDs appear in both ready sets, and the Service returns the NGINX page. The helper ignores terminating targets and deduplicates UIDs across address families. A single request proves one working route at that instant.

### Step D2 — Break readiness without crashing the process

With two desired replicas, zero allowed unavailable replicas and one surge slot, the Deployment can add a third Pod. It cannot intentionally scale down a healthy replica while the new one stays unready. Use a file to preserve JSON quoting in PowerShell. If a check fails, collect evidence and restore the template in D3.

```powershell
'[{"op":"test","path":"/spec/template/spec/containers/0/readinessProbe/httpGet/path","value":"/"},{"op":"replace","path":"/spec/template/spec/containers/0/readinessProbe/httpGet/path","value":"/not-found"}]' |
    Set-Content -ErrorAction Stop -Encoding ascii .\bad-path.json
Invoke-Ch017Kubectl -n ch017 patch deployment web --type=json --patch-file .\bad-path.json
$deadline = (Get-Date).AddSeconds(180)
do {
    $list = Invoke-Ch017Kubectl -n ch017 get pods -l app=web -o json | ConvertFrom-Json
    $bad = @($list.items | Where-Object {
        $_.spec.containers[0].readinessProbe.httpGet.path -eq '/not-found' -and !$_.metadata.deletionTimestamp
    })
    if ($bad.Count -eq 1 -and $bad[0].status.containerStatuses -and $bad[0].status.containerStatuses[0].state.running) {
        $uid = $bad[0].metadata.uid
        $events = Invoke-Ch017Kubectl -n ch017 get events --field-selector "involvedObject.uid=$uid" -o json | ConvertFrom-Json
        $failure = $events.items | Where-Object { $_.message -match 'Readiness probe failed.*404' }
        if ($failure -and $bad[0].status.containerStatuses[0].ready -eq $false) { break }
    }
    if ((Get-Date) -ge $deadline) { throw 'Inspect surge capacity, image and probe events, then run D3' }
    Start-Sleep 2
} while ($true)
$failure | Format-Table reason,message
$during = @(Wait-Ch017Web)
if ((Compare-Object $baseline.metadata.uid $during.metadata.uid) -or
    $bad[0].status.containerStatuses[0].restartCount -ne 0) { throw 'Inspect unexpected replacement or restart' }
Invoke-Ch017Kubectl -n ch017 exec init-demo -c reader '--' wget -T 5 -t 1 -qO- http://web/
```

**Expected:** the single surge Pod fails readiness (HTTP 404). During rolling update, the original healthy Pods may remain serving because the Deployment will not replace all healthy replicas with unready ones. **Do not expect zero Service endpoints** in this scenario; the key observation is that the unready new Pods are excluded from ready endpoints.

### Step D3 — Restore the declared template

```powershell
Invoke-Ch017Kubectl apply -f .\web.yaml
Invoke-Ch017Kubectl -n ch017 rollout status deployment/web --timeout=180s
$restored = @(Wait-Ch017Web)
$deployment = Invoke-Ch017Kubectl -n ch017 get deployment web -o json | ConvertFrom-Json
if ($deployment.spec.template.spec.containers[0].readinessProbe.httpGet.path -ne '/') { throw 'Check restored path' }
Invoke-Ch017Kubectl -n ch017 exec init-demo -c reader '--' wget -T 5 -t 1 -qO- http://web/
```

**Expected:** two Ready replicas and healthy endpoints. If field ownership prevents apply from restoring the path, inspect managed fields and use an explicitly reviewed patch in this disposable cluster.

## 12. Lab E — Liveness failure and container restarts

Create a standalone Pod whose liveness probe always fails while the NGINX process itself remains healthy:

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: liveness-demo
  namespace: ch017
spec:
  containers:
    - name: nginx
      image: nginx:stable
      livenessProbe:
        httpGet:
          path: /missing-health
          port: 80
        initialDelaySeconds: 3
        periodSeconds: 5
        failureThreshold: 2
      resources:
        requests:
          cpu: 25m
          memory: 32Mi
        limits: {cpu: 250m, memory: 128Mi}
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\liveness-demo.yaml

Invoke-Ch017Kubectl apply -f .\liveness-demo.yaml
$deadline = (Get-Date).AddSeconds(180)
do {
    $live = Invoke-Ch017Kubectl -n ch017 get pod liveness-demo -o json | ConvertFrom-Json
    $uid = $live.metadata.uid
    $events = Invoke-Ch017Kubectl -n ch017 get events --field-selector "involvedObject.uid=$uid" -o json | ConvertFrom-Json
    $probe = $events.items | Where-Object { $_.message -match 'Liveness probe failed.*404' }
    $kill = $events.items | Where-Object { $_.reason -eq 'Killing' -and $_.message -match 'liveness' }
    $nginx = $live.status.containerStatuses | Where-Object name -eq nginx
    if ($probe -and $kill -and $nginx.restartCount -ge 1) { break }
    if ((Get-Date) -ge $deadline) { throw 'Inspect full events and previous logs before attributing the restart' }
    Start-Sleep 2
} while ($true)
$nginx | Format-List restartCount,lastState
$probe,$kill | Format-List reason,message
Invoke-Ch017Kubectl -n ch017 describe pod liveness-demo
Invoke-Ch017Kubectl -n ch017 delete pod liveness-demo --timeout=120s
```

**Expected:** the 404, kubelet kill event and restart count together support a probe-induced restart. Keep the output before the last command stops the loop. Event wording and retention vary. If evidence is missing, mark the cause unverified and clean up the demo. This may take several probe periods. Avoid aggressive liveness settings on production workloads.

## 13. Lab F — Startup probe budget

A startup probe can protect a slow-starting application from premature liveness restarts. Demonstrate the configuration using a disposable Pod with an application that becomes ready after a delay:

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: startup-demo
  namespace: ch017
spec:
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 12 && touch /tmp/started && exec sleep 3600"]
      startupProbe:
        exec:
          command: ["sh", "-c", "test -f /tmp/started"]
        periodSeconds: 3
        failureThreshold: 10
      livenessProbe:
        exec:
          command: ["sh", "-c", "test -f /tmp/started"]
        periodSeconds: 5
      readinessProbe:
        exec:
          command: ["sh", "-c", "test -f /tmp/started"]
        periodSeconds: 3
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits: {cpu: 100m, memory: 64Mi}
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\startup-demo.yaml

Invoke-Ch017Kubectl apply -f .\startup-demo.yaml
Invoke-Ch017Kubectl -n ch017 wait --for=condition=Ready pod/startup-demo --timeout=180s
Invoke-Ch017Kubectl -n ch017 describe pod startup-demo
$slow = Invoke-Ch017Kubectl -n ch017 get pod startup-demo -o json | ConvertFrom-Json
$app = $slow.status.containerStatuses[0]
$uid = $slow.metadata.uid
$history = Invoke-Ch017Kubectl -n ch017 get events --field-selector "involvedObject.uid=$uid" -o json | ConvertFrom-Json
$history.items | Format-Table reason,message
if (!$app.started -or !$app.ready -or $app.restartCount -ne 0) { throw 'Inspect startup and restart history' }
if (!($history.items | Where-Object { $_.message -match 'Startup probe failed' })) {
    Write-Warning 'Initial failure not observed. Leave that acceptance item open.'
}
```

**Expected:** initial startup probe failures, followed by success after the file appears. The nominal 30-second startup allowance exceeds the 12-second delay. Readiness then succeeds with zero restarts. This illustrates gating but does not measure the exact instant of each check.

## 14. Troubleshooting decision matrix

| Symptom | Evidence | Likely cause |
|---|---|---|
| `Init:CrashLoopBackOff` | initContainerStatuses, init logs | Failed prerequisite, invalid command, permissions |
| App never starts | init status and events | Init blocked or sidecar startup probe failing |
| Sidecar starts but app fails | Container logs, shared volume, port conflicts | Incorrect startup dependency |
| Running but not Ready | Readiness failures, Pod conditions | App not accepting traffic |
| Service endpoints missing | EndpointSlices and Pod readiness | Unready Pods or selector mismatch |
| Restart count increases | Liveness events, lastState, logs | Liveness failure or process exit |
| Slow app restarts during initialization | Startup/liveness config | Startup budget too short |
| Job never completes | Container lifecycle | Classic sidecar stays running |
| Shutdown hangs | preStop, grace period, sidecar order | Slow drain or blocked termination |
| Probe success but user errors persist | Application traces, dependencies | Probe not representative of user path |

### Read-only triage commands

```powershell
Invoke-Ch017Kubectl -n ch017 get pods -o wide
Invoke-Ch017Kubectl -n ch017 describe pod init-failure
Invoke-Ch017Kubectl -n ch017 logs init-failure -c prerequisite
Invoke-Ch017Kubectl -n ch017 get events --sort-by=.metadata.creationTimestamp
Invoke-Ch017Kubectl -n ch017 get endpointslices -l kubernetes.io/service-name=web
Invoke-Ch017Kubectl -n ch017 get deployment web -o yaml
```

Capture `--previous` during B1. After B2, the same name refers to a different UID and cannot retrieve the original container logs.

## 15. Production incident response: probe-induced outage

1. **Confirm scope:** context, namespace, workload, image, deployment revision, affected replicas, user-facing error rate.
2. **Separate failure types:** application crash versus probe-driven restart versus readiness-only traffic removal.
3. **Inspect evidence:** Pod conditions, probe events, restart counts, previous logs, EndpointSlices, node pressure.
4. **Check recent changes:** rollout history, probe path/port, thresholds, application startup time, sidecar injection.
5. **Stabilize safely:** roll back a faulty rollout or correct probe configuration through reviewed manifests.
6. **Validate recovery:** Ready endpoints, request success, latency, error rate, restart stability, and logs.
7. **Prevent recurrence:** use startup budgets, readiness contracts, measured thresholds, and alerting on probe failure spikes.

Avoid disabling probes indefinitely as a blanket fix. If a probe is causing harm, document the risk and use a controlled temporary change with rollback and monitoring.

## 16. SRE/DBRE design checklist

- Init tasks should be deterministic, idempotent, bounded, and observable.
- Prefer application retry/backoff to endless init-time dependency waits.
- Give sidecars explicit resource requests and limits appropriate to workload behavior.
- Treat native-sidecar version compatibility as a deployment gate.
- Use startup probes for measured slow initialization.
- Use readiness for traffic eligibility and liveness for genuine local process deadlock.
- Avoid downstream dependency checks in liveness that trigger cascading restarts.
- Monitor probe failures, restarts, Ready endpoint counts, rollout progress, and startup latency.
- Validate graceful shutdown and sidecar termination ordering before production rollout.
- For stateful databases and brokers, follow operator/vendor guidance before changing probes.

## 17. Cleanup and rollback

Save the evidence before cleanup. Verify the local engine, node and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch017)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne 'k8s-admin-ch017-control-plane') {
    throw 'Unexpected cluster membership'
}
Invoke-Ch017Kubectl get nodes
$currentUid = Invoke-Ch017Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
Invoke-Ch017Kubectl get pods -A
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT -or $env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker') { throw 'Check the lab provider' }
$plane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch017-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $plane -cne $originalControlPlane) { throw 'Original control plane not confirmed' }
foreach ($name in @('ch017')) {
    $currentId = Invoke-Ch017Kubectl get namespace $name -o jsonpath='{.metadata.uid}'
    if (!$namespaceIds[$name] -or $currentId -cne $namespaceIds[$name]) { throw 'Namespace changed. Stop cleanup.' }
}
Invoke-Ch017Kubectl delete namespace ch017 --timeout=180s
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch017-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch017 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch017') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 18. Acceptance checklist

- [ ] Verified disposable cluster context and Kubernetes server version.
- [ ] Created an ordinary init container and validated shared-volume output.
- [ ] Reproduced failed init and recovered through Pod recreation.
- [ ] Observed native sidecar startup and shared output on a compatible cluster.
- [ ] Deployed readiness-gated application and inspected ready EndpointSlices.
- [ ] Demonstrated unready new Pods during a rolling update without claiming all endpoints disappear.
- [ ] Restored readiness and completed rollout.
- [ ] Triggered liveness-driven restarts and inspected restartCount.
- [ ] Validated startup probe gating for delayed initialization.
- [ ] Recorded sanitized logs, events, and probe settings.
- [ ] Cleaned up disposable resources.

## 19. Knowledge check

1. What differentiates ordinary init containers from native sidecars?
2. Why might a classic sidecar prevent a Job from completing?
3. What Kubernetes version made native sidecars stable?
4. Why does readiness failure not restart a container?
5. How does a startup probe affect liveness/readiness execution?
6. Why can a bad readiness rollout leave old Pods serving?
7. What evidence distinguishes probe-induced restart from application crash?
8. Why should liveness avoid transient database dependency checks?
9. What risks come from an unbounded init-container wait loop?
10. What must be validated before introducing a sidecar into a production stateful workload?

### Answer key

1. A regular init task must finish successfully. A native sidecar lets initialization proceed once started and continues alongside the app.
2. A classic helper counts as an app container. If it runs indefinitely, the Pod may never reach Succeeded.
3. Native sidecars became stable in Kubernetes v1.33.
4. Readiness reports traffic eligibility. The process can recover in place without losing its state.
5. Startup gates the other two checks for that container until it succeeds. A new container instance starts the sequence again.
6. Lab D allows one extra Pod and zero unavailable replicas. The new Pod cannot become available, so the two old replicas remain while the rollout stalls.
7. Correlate a failed liveness or startup probe with a kubelet termination event and an increased restart count for the same UID. Check the previous exit, logs and memory pressure for alternatives.
8. A shared dependency outage could restart every client at once, discard useful state and overload the database with reconnects.
9. The Pod can hold resources indefinitely and stall a rollout. Bound each attempt, expose the cause and plan for retries.
10. Check version support, access to data and secrets, resource headroom, failure isolation, readiness effects, shutdown order, flush time and recovery under load.

## 20. Status and next chapter

### Primary references

- [Init containers](https://kubernetes.io/docs/concepts/workloads/pods/init-containers/)
- [Native sidecar lifecycle and resources](https://kubernetes.io/docs/concepts/workloads/pods/sidecar-containers/)
- [Probe behavior](https://kubernetes.io/docs/concepts/workloads/pods/probes/)
- [Configuring and timing probes](https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/)
- [Deployment rolling updates](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [EndpointSlice conditions](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [API dry runs](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [Pod lifecycle and termination](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)

### Validation status

**Draft.** Keep a sanitized record for Labs A–F with versions, Pod UIDs, expected and observed behavior, events and cleanup. A skipped sidecar test remains open. The lab does not demonstrate sidecar shutdown order. Validate that separately before relying on it in production. Promote only after live execution and evidence review.

---

[← Previous · 016](016-pod-architecture-and-lifecycle.md) · [Chapter index](../README.md) · [Next · Chapter 018 — Deployments, ReplicaSets and Rollouts →](018-deployments-replicasets-and-rollouts.md)
