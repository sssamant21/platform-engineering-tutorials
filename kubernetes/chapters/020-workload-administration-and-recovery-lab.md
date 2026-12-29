# Chapter 020 — Workload Administration and Recovery Lab

**Track:** Kubernetes Administration · **Part 04:** Pods and Workload Controllers · **Type:** Integrated capstone · **Status:** Draft — first content review complete, runtime acceptance pending

## 1. Mission and scenario

You are the on-call platform engineer for a Kubernetes application namespace. A web application has a stalled rollout, a batch workload is failing, and a node-level telemetry agent needs a coverage check. A stateful service must retain its data through a Pod replacement. Your job is to diagnose each condition, recover service without unsafe deletion, and produce a reproducible incident report.

This capstone integrates Chapters **016–019**: Pod architecture and lifecycle; init containers, sidecars and probes; Deployments, ReplicaSets and rollouts; StatefulSets, DaemonSets, Jobs and CronJobs.

**Important:** This lab intentionally introduces faults. Run it **only** on the dedicated disposable kind cluster defined below. No lab in this chapter is a substitute for a production database recovery drill.

## 2. Outcomes

You should be able to:

1. Verify cluster/context safety, workload inventory, owner references and Pod lifecycle state.
2. Establish a baseline of Deployment replicas, readiness, Service EndpointSlices and request success.
3. Reproduce and recover a stalled rolling update without destroying healthy endpoints.
4. Diagnose an init-container failure and a liveness-induced restart.
5. Distinguish a standalone Pod from a controller-managed Pod during replacement.
6. Validate StatefulSet ordinal identity and persistence across Pod recreation.
7. Evaluate DaemonSet coverage on eligible nodes.
8. Diagnose a failed Job, rerun a corrected task without external writes, and manage CronJob scheduling.
9. Preserve evidence, document incident timeline and apply explicit acceptance criteria.

## 3. Reference architecture

| Workload | Question for the operator | Evidence to retain |
|---|---|---|
| Deployment and Service | Can a release stall while requests still succeed? | Revision, Pod UIDs, ready EndpointSlice targets, HTTP samples |
| Standalone Pods | Was startup blocked or did the kubelet restart a container? | Init exit, probe events and container state |
| StatefulSet | What survived replacement? | Ordinal, old and new Pod UIDs, optional PVC UID and file marker |
| DaemonSet | Which eligible nodes have a ready agent? | Node placement and controller counts |
| Job and CronJob | Was work retried, scheduled or launched manually? | Attempt logs, exit codes, scheduled timestamp and owner UID |

The cluster is intentionally small. It does not test multi-zone HA, production CSI recovery, cross-node quorum, autoscaling or security multi-tenancy.

## 4. Lab prerequisites and safety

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch020') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch020 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
kind create cluster --name k8s-admin-ch020 --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch020-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch020Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch020 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch020Kubectl wait --for=condition=Ready node/k8s-admin-ch020-control-plane --timeout=180s
Invoke-Ch020Kubectl get nodes -o wide
Invoke-Ch020Kubectl version
$clusterUid = Invoke-Ch020Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify the context is `kind-k8s-admin-ch020` and the only node is the expected Ready control-plane node.

Record the server and kubelet versions. Record resolved image IDs as tags such as `nginx:stable` may change. Stop on an unexpected registry, context or admission error. Use approved digests for repeatable deployments.

Use Kubernetes v1.32 or newer for the scheduled timestamp check in Phase 9. The optional PVC exercise requires a disposable local storage provisioner. Keep the same PowerShell session for cleanup.

```powershell
Invoke-Ch020Kubectl get storageclasses
$claimUid = $null
$pvName = $null
```

## 5. Acceptance matrix

| ID | Test | Expected evidence |
|---|---|---|
| A01 | Isolation | Correct disposable context and Ready node |
| A02 | Baseline | 3/3 Deployment Ready; three ready endpoints |
| A03 | Application access | In-cluster HTTP to Service succeeds |
| A04 | Failed rollout | New revision unready, old endpoints remain available |
| A05 | Rollback | 3/3 Ready and HTTP restored/maintained |
| A06 | Init failure | Init container fails; main container does not start |
| A07 | Init recovery | Recreated Pod becomes Ready |
| A08 | Liveness failure | Liveness 404, kubelet termination event and increased restart count |
| A09 | Pod reconciliation | Managed Pod replaced with new UID |
| A10 | Stateful identity | Ordinal name stable; UID changes after recreation |
| A11 | Stateful persistence | Same bound claim and marker after replacement (optional) |
| A12 | DaemonSet coverage | Desired and Ready match eligible nodes |
| A13 | Failed batch | Failure reason, exit code and retries captured |
| A14 | Batch recovery | Corrected new Job completes and output verified |
| A15 | CronJob | Scheduled and manual runs verified separately, suspension confirmed |
| A16 | Handover | Evidence, timeline, remediation and cleanup documented |

An acceptance item passes only after observed execution. A blocked optional PVC test must be documented, not marked passed. All items except A11 are mandatory for the training score. Full acceptance requires all 16 passes.

## 6. Phase 1 — Establish the application baseline

### 6.1 Create the namespace and application

Start the report in section 15 now. Record UTC timestamps and save each observation before recovery. Persist the namespace first because a dry run leaves no namespace for subsequent resources.

```powershell
@'
apiVersion: v1
kind: Namespace
metadata:
  name: ch020
  labels:
    environment: lab
    team: platform
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\namespace.yaml
Invoke-Ch020Kubectl create -f .\namespace.yaml
Invoke-Ch020Kubectl wait --for=jsonpath='{.status.phase}'=Active namespace/ch020 --timeout=60s
$nsUid = Invoke-Ch020Kubectl get namespace ch020 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing namespace identity' }

@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch020
  labels:
    app: web
spec:
  replicas: 3
  revisionHistoryLimit: 5
  minReadySeconds: 3
  progressDeadlineSeconds: 120
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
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
            - name: http
              containerPort: 80
          startupProbe:
            httpGet:
              path: /
              port: http
            periodSeconds: 3
            failureThreshold: 20
          readinessProbe:
            httpGet:
              path: /
              port: http
            periodSeconds: 3
            failureThreshold: 2
          livenessProbe:
            httpGet:
              path: /
              port: http
            periodSeconds: 10
            failureThreshold: 3
          resources:
            requests:
              cpu: 25m
              memory: 32Mi
            limits:
              memory: 128Mi
---
apiVersion: v1
kind: Service
metadata:
  name: web
  namespace: ch020
spec:
  selector:
    app: web
  ports:
    - port: 80
      targetPort: http
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\baseline.yaml

Invoke-Ch020Kubectl apply --dry-run=server -f .\baseline.yaml
Invoke-Ch020Kubectl apply -f .\baseline.yaml
Invoke-Ch020Kubectl -n ch020 rollout status deployment/web --timeout=180s
Invoke-Ch020Kubectl -n ch020 get 'deployment,replicaset,pod,service' -o wide
Invoke-Ch020Kubectl -n ch020 get endpointslices -l kubernetes.io/service-name=web
```

**Expected:** three Ready web Pods, one active ReplicaSet and three ready Service endpoints. Capture the Deployment UID and revision before changes.

### 6.2 Create an in-cluster HTTP client

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: client
  namespace: ch020
spec:
  containers:
    - name: toolbox
      image: busybox:1.36.1
      command: ["sh", "-c", "sleep 3600"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\client.yaml

Invoke-Ch020Kubectl apply -f .\client.yaml
Invoke-Ch020Kubectl -n ch020 wait --for=condition=Ready pod/client --timeout=180s
Invoke-Ch020Kubectl -n ch020 exec client '--' nslookup web.ch020.svc.cluster.local.
# This lab uses a selector-based Service. Require Pod identity for every ready target.
function Wait-Ch020Web {
    param([int]$Count = 3)
    $deadline = (Get-Date).AddSeconds(180)
    do {
        $pods = Invoke-Ch020Kubectl -n ch020 get pods -l app=web -o json | ConvertFrom-Json
        $slices = Invoke-Ch020Kubectl -n ch020 get endpointslices -l kubernetes.io/service-name=web -o json | ConvertFrom-Json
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
        if ($ids.Count -eq $Count -and $targets.Count -eq $Count -and
            !(Compare-Object $ids $targets)) {
            Invoke-Ch020Kubectl -n ch020 exec client '--' wget -T 5 -t 1 -qO- http://web/ | Out-Host
            return $ready
        }
        Start-Sleep 2
    } while ((Get-Date) -lt $deadline)
    throw 'Inspect Ready conditions, selectors and EndpointSlice targetRef values'
}
function Get-Ch020Deployment {
    Invoke-Ch020Kubectl -n ch020 get deployment web --show-managed-fields -o json | ConvertFrom-Json
}
function Get-Ch020Sets {
    $sets = Invoke-Ch020Kubectl -n ch020 get replicasets -l app=web -o json | ConvertFrom-Json
    $sets.items | Where-Object {
        $_.metadata.ownerReferences | Where-Object { $_.controller -and $_.uid -eq $deploymentUid }
    }
}
$initial = Get-Ch020Deployment
$deploymentUid = $initial.metadata.uid
$revisionKey = 'deployment.kubernetes.io/revision'
$initial.metadata.managedFields | Format-Table manager,operation,time
$initialSets = @(Get-Ch020Sets)
$first = @(Wait-Ch020Web)
if ($initialSets.Count -ne 1 -or $initial.status.availableReplicas -ne 3) { throw 'Check initial rollout' }
foreach ($pod in $first) {
    $owner = $pod.metadata.ownerReferences | Where-Object controller
    if ($owner.kind -ne 'ReplicaSet' -or $owner.uid -ne $initialSets[0].metadata.uid) { throw 'Unexpected owner' }
    $pod.metadata.name, $pod.metadata.uid, $owner.uid, $deploymentUid, $pod.status.containerStatuses[0].imageID
}
Invoke-Ch020Kubectl -n ch020 rollout history deployment/web
$healthyPods = $first
$goodSets = $initialSets
$goodRevision = [int]$initial.metadata.annotations.$revisionKey
if ($goodRevision -le 0 -or $goodSets[0].metadata.annotations.$revisionKey -ne "$goodRevision") { throw 'Check baseline revision' }
Invoke-Ch020Kubectl -n ch020 rollout history deployment/web --revision=$goodRevision
```

**Expected:** DNS resolves the Service and HTTP returns NGINX content. The helper compares distinct Ready Pod UIDs with ready, non-terminating target UIDs. A request samples one route at one instant. Record results at each checkpoint without claiming continuous availability.

## 7. Phase 2 — Simulate a stalled Deployment rollout

### 7.1 — Introduce a bad readiness probe

```powershell
'[{"op":"test","path":"/spec/template/spec/containers/0/readinessProbe/httpGet/path","value":"/"},{"op":"replace","path":"/spec/template/spec/containers/0/readinessProbe/httpGet/path","value":"/missing-health"}]' | Set-Content -ErrorAction Stop -Encoding ascii .\bad.json
Invoke-Ch020Kubectl -n ch020 patch deployment web --type=json --patch-file .\bad.json
$deadline = (Get-Date).AddSeconds(180)
do {
    $list = Invoke-Ch020Kubectl -n ch020 get pods -l app=web -o json | ConvertFrom-Json
    $bad = @($list.items | Where-Object {
        $_.spec.containers[0].readinessProbe.httpGet.path -eq '/missing-health' -and !$_.metadata.deletionTimestamp
    })
    if ($bad.Count -eq 1 -and $bad[0].status.containerStatuses -and $bad[0].status.containerStatuses[0].state.running) {
        $uid = $bad[0].metadata.uid
        $events = Invoke-Ch020Kubectl -n ch020 get events --field-selector "involvedObject.uid=$uid" -o json | ConvertFrom-Json
        $failure = $events.items | Where-Object { $_.message -match 'Readiness probe failed.*404' }
        if ($failure -and $bad[0].status.containerStatuses[0].ready -eq $false) { break }
    }
    if ((Get-Date) -ge $deadline) { throw 'Inspect surge capacity, image and probe events, then review section 7.3' }
    Start-Sleep 2
} while ($true)
$failure | Format-Table reason,message
$during = @(Wait-Ch020Web)
if ((Compare-Object $healthyPods.metadata.uid $during.metadata.uid) -or
    $bad[0].status.containerStatuses[0].restartCount -ne 0) { throw 'Inspect unexpected replacement or restart' }
$during.metadata | Format-Table name,uid
```

**Expected:** the new Pod template's readiness check fails. Because `maxUnavailable: 0`, healthy old Pods are expected to remain available while new unready Pods cannot advance the rollout. The new ReplicaSet may have one extra Pod from `maxSurge: 1`. The Service should retain ready old endpoints; **do not claim total outage**.

### 7.2 — Confirm the failure mode

```powershell
Invoke-Ch020Kubectl -n ch020 describe deployment web
Invoke-Ch020Kubectl -n ch020 get events --sort-by=.metadata.creationTimestamp
$deadline = (Get-Date).AddSeconds(180)
do {
    $stalled = Get-Ch020Deployment
    $progress = $stalled.status.conditions | Where-Object type -eq Progressing
    if ($stalled.status.observedGeneration -eq $stalled.metadata.generation -and
        $progress.status -eq 'False' -and $progress.reason -eq 'ProgressDeadlineExceeded') { break }
    if ((Get-Date) -ge $deadline) { throw 'Record deadline result as unverified and inspect before recovery' }
    Start-Sleep 3
} while ($true)
$stalled.metadata.annotations.$revisionKey
$stalled.status.conditions | Format-Table type,status,reason,lastUpdateTime
$stalled.status | Format-List availableReplicas,updatedReplicas,readyReplicas
$confirmed = @(Wait-Ch020Web)
if (Compare-Object $healthyPods.metadata.uid $confirmed.metadata.uid) { throw 'Check for unexpected Pod changes' }
```

**Expected.** The negative test waits for the controller's 120-second progress deadline. The Deployment can report both Available=True and Progressing=False because the old replicas still serve traffic. A client-side timeout only ends the wait. It cannot establish the failure reason. Waiting for the deadline is a teaching exercise for this isolated cluster. In an incident, act on customer impact and agreed rollback criteria.

### 7.3 Recover with a reviewed rollback

#### Identify revisions

Compare the retained template with the image and readiness path recorded in Phase 1. Stop if the workload changed unexpectedly or the healthy revision is missing.

```powershell
Invoke-Ch020Kubectl -n ch020 rollout history deployment/web
Invoke-Ch020Kubectl -n ch020 get replicasets -l app=web -o wide
Invoke-Ch020Kubectl -n ch020 rollout history deployment/web --revision=$goodRevision
$now = Get-Ch020Deployment
$target = @(Get-Ch020Sets | Where-Object { $_.metadata.annotations.$revisionKey -eq "$goodRevision" })
if ($now.metadata.uid -ne $deploymentUid -or $now.spec.paused -or
    $now.spec.template.spec.containers[0].readinessProbe.httpGet.path -ne '/missing-health' -or
    $target.Count -ne 1 -or $target[0].metadata.uid -ne $goodSets[0].metadata.uid -or
    $target[0].spec.template.spec.containers[0].readinessProbe.httpGet.path -ne '/') { throw 'Reassess rollback target' }
```

#### Roll back the bad template

```powershell
Invoke-Ch020Kubectl -n ch020 rollout undo deployment/web --to-revision=$goodRevision
Invoke-Ch020Kubectl -n ch020 rollout status deployment/web --timeout=180s
$restored = Get-Ch020Deployment
if (!$deploymentUid -or $restored.metadata.uid -cne $deploymentUid -or
    $restored.status.observedGeneration -ne $restored.metadata.generation -or
    $restored.spec.replicas -ne 3 -or $restored.status.updatedReplicas -ne 3 -or
    $restored.spec.template.spec.containers[0].image -cne $target[0].spec.template.spec.containers[0].image -or
    $restored.spec.template.spec.containers[0].readinessProbe.httpGet.path -ne '/' -or
    $restored.status.availableReplicas -ne 3) { throw 'Review restored template and availability' }
$recoveredPods = @(Wait-Ch020Web)
Invoke-Ch020Kubectl -n ch020 rollout history deployment/web
```

**Expected:** the prior healthy Pod template returns, three replicas become Available, and Service endpoints are ready at the recovery check. Undo can reuse a retained ReplicaSet and assign a newer revision number. Compare the template and image IDs before concluding recovery.

**Production lesson:** Confirm error rate, latency, request success, and dependencies after rollback. A successful rollout status is only one recovery signal.

## 8. Phase 3 — Init-container failure and recovery

### 8.1 Create a failing init container

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: init-demo
  namespace: ch020
spec:
  restartPolicy: Always
  initContainers:
    - name: prepare
      image: busybox:1.36.1
      command: ["sh", "-c", "echo prerequisite-failed; exit 1"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
  containers:
    - name: app
      image: busybox:1.36.1
      command: ["sh", "-c", "echo app-started; sleep 3600"]
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\init-demo.yaml

Invoke-Ch020Kubectl apply -f .\init-demo.yaml
$deadline = (Get-Date).AddSeconds(180)
do {
    $failed = Invoke-Ch020Kubectl -n ch020 get pod init-demo -o json | ConvertFrom-Json
    $init = $failed.status.initContainerStatuses | Where-Object name -eq prepare
    if ($init.restartCount -ge 1 -and $init.lastState.terminated.exitCode -eq 1 -and
        $init.state.waiting.reason -eq 'CrashLoopBackOff') { break }
    if ((Get-Date) -ge $deadline) { throw 'Inspect init status and events before recovery' }
    Start-Sleep 2
} while ($true)
if ($failed.status.containerStatuses | Where-Object { $_.state.running -or $_.state.terminated }) { throw 'Unexpected app container identity' }
$init | Format-List restartCount,lastState,state
Invoke-Ch020Kubectl -n ch020 describe pod init-demo
Invoke-Ch020Kubectl -n ch020 logs init-demo -c prepare --previous
```

**Expected:** Pod reports an init failure/backoff; the app container has not started. Record `initContainerStatuses` and restart count.

### 8.2 Correct the immutable init command

```powershell
(Get-Content .\init-demo.yaml -Raw).Replace('echo prerequisite-failed; exit 1','echo prerequisite-ready; exit 0') | Set-Content -ErrorAction Stop -Encoding ascii .\init-fixed.yaml
$fixed = Invoke-Ch020Kubectl create --dry-run=client -f .\init-fixed.yaml -o json | ConvertFrom-Json
if ($fixed.spec.initContainers[0].command[2] -ne 'echo prerequisite-ready; exit 0') { throw 'Check command replacement' }
Invoke-Ch020Kubectl -n ch020 delete pod init-demo --timeout=120s
if (Invoke-Ch020Kubectl -n ch020 get pod init-demo --ignore-not-found -o name) { throw 'Unexpected Pod' }
Invoke-Ch020Kubectl apply --dry-run=server -f .\init-fixed.yaml
Invoke-Ch020Kubectl apply -f .\init-fixed.yaml
Invoke-Ch020Kubectl -n ch020 wait --for=condition=Ready pod/init-demo --timeout=180s
Invoke-Ch020Kubectl -n ch020 logs init-demo -c prepare
Invoke-Ch020Kubectl -n ch020 logs init-demo -c app
$fixedPod = Invoke-Ch020Kubectl -n ch020 get pod init-demo -o json | ConvertFrom-Json
if ($fixedPod.metadata.uid -eq $failed.metadata.uid -or $fixedPod.status.initContainerStatuses[0].state.terminated.exitCode -ne 0) { throw 'Review init recovery' }
```

**Expected:** init completes and the application starts. The standalone Pod reappeared because you applied a new manifest. Compare this with Phase 5.

## 9. Phase 4 — Liveness failure versus application crash

### 9.1 Reproduce a probe-induced restart

```powershell
@'
apiVersion: v1
kind: Pod
metadata:
  name: liveness-demo
  namespace: ch020
spec:
  containers:
    - name: nginx
      image: nginx:stable
      livenessProbe:
        httpGet:
          path: /not-found
          port: 80
        initialDelaySeconds: 3
        periodSeconds: 5
        failureThreshold: 2
      resources:
        requests:
          cpu: 25m
          memory: 32Mi
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\liveness-demo.yaml

Invoke-Ch020Kubectl apply -f .\liveness-demo.yaml
$deadline = (Get-Date).AddSeconds(180)
do {
    $live = Invoke-Ch020Kubectl -n ch020 get pod liveness-demo -o json | ConvertFrom-Json
    $uid = $live.metadata.uid
    $events = Invoke-Ch020Kubectl -n ch020 get events --field-selector "involvedObject.uid=$uid" -o json | ConvertFrom-Json
    $probe = $events.items | Where-Object { $_.message -match 'Liveness probe failed.*404' }
    $kill = $events.items | Where-Object { $_.reason -eq 'Killing' -and $_.message -match 'liveness' }
    $nginx = $live.status.containerStatuses | Where-Object name -eq nginx
    if ($probe -and $kill -and $nginx.restartCount -ge 1) { break }
    if ((Get-Date) -ge $deadline) { throw 'Inspect full events and previous logs before attributing the restart' }
    Start-Sleep 2
} while ($true)
$nginx | Format-List restartCount,lastState
$probe,$kill | Format-List reason,message
Invoke-Ch020Kubectl -n ch020 describe pod liveness-demo
```

**Expected:** after several probe intervals, restartCount increases. NGINX can be healthy while the **incorrect probe path** forces restarts. Distinguish this from a process crash by reviewing probe events and previous container termination details.

If events are missing or use different wording, inspect the full event stream. Leave A08 open without evidence of the restart cause. Stop the failure loop with the next step.

### 9.2 Remove the disposable failure Pod

```powershell
Invoke-Ch020Kubectl -n ch020 delete pod liveness-demo
```

## 10. Phase 5 — Controller reconciliation and Pod identity

### 10.1 Trace owner references

```powershell
$before = @(Wait-Ch020Web)
$victim = $before[0]
$owner = $victim.metadata.ownerReferences | Where-Object controller
$active = @(Get-Ch020Sets | Where-Object { $_.metadata.uid -eq $owner.uid })
if ($owner.kind -ne 'ReplicaSet' -or $active.Count -ne 1) { throw 'Check controlling ReplicaSet and Deployment UID' }
$victim.metadata.name, $victim.metadata.uid, $owner.uid, $deploymentUid
```

### 10.2 Delete one managed Pod

```powershell
$currentPod = Invoke-Ch020Kubectl -n ch020 get pod $victim.metadata.name -o json | ConvertFrom-Json -ErrorAction Stop
if (!$victim.metadata.uid -or $currentPod.metadata.uid -cne $victim.metadata.uid -or $currentPod.metadata.deletionTimestamp) {
    throw 'Original Pod changed. Repeat the ownership check.'
}
Invoke-Ch020Kubectl -n ch020 delete pod $victim.metadata.name --timeout=120s
$after = @(Wait-Ch020Web)
$added = @($after | Where-Object { $_.metadata.uid -notin $before.metadata.uid })
if ($victim.metadata.uid -in $after.metadata.uid -or $added.Count -ne 1 -or
    @($added[0].metadata.ownerReferences | Where-Object {
        $_.controller -and $_.kind -eq 'ReplicaSet' -and $_.uid -ceq $owner.uid
    }).Count -ne 1) { throw 'Review replacement and owner' }
$after.metadata | Format-Table name,uid
```

**Expected:** a replacement Pod has a new UID and the Deployment returns to three Ready replicas. A standalone Pod such as `init-demo` has no ReplicaSet owner and would not be automatically recreated after deletion.

## 11. Phase 6 — StatefulSet identity and persistence

### 11.1 Verify identity without a storage provisioner (A10)

Use a separate one-replica StatefulSet and an ephemeral scratch volume. The helper tolerates the brief interval when the old Pod has disappeared and the replacement does not yet exist.

```powershell
@'
apiVersion: v1
kind: Service
metadata:
  name: identity
  namespace: ch020
spec:
  clusterIP: None
  selector:
    app: identity
  ports:
    - name: http
      port: 80
      targetPort: 80
---
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: identity
  namespace: ch020
spec:
  serviceName: identity
  replicas: 1
  selector:
    matchLabels:
      app: identity
  template:
    metadata:
      labels:
        app: identity
    spec:
      containers:
        - name: nginx
          image: nginx:stable
          ports:
            - containerPort: 80
          readinessProbe:
            httpGet: {path: /, port: 80}
            periodSeconds: 3
          resources:
            requests:
              cpu: 25m
              memory: 32Mi
          volumeMounts:
            - name: scratch
              mountPath: /scratch
      volumes:
        - name: scratch
          emptyDir: {}
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\stateful-identity.yaml

Invoke-Ch020Kubectl apply --dry-run=server -f .\stateful-identity.yaml
Invoke-Ch020Kubectl apply -f .\stateful-identity.yaml
Invoke-Ch020Kubectl -n ch020 rollout status statefulset/identity --timeout=180s
Invoke-Ch020Kubectl -n ch020 get pods -l app=identity -o wide
Invoke-Ch020Kubectl -n ch020 get service identity -o yaml
function Replace-Ch020Pod {
    param([ValidateSet('identity-0','stateful-0')][string]$Name)
    $old = Invoke-Ch020Kubectl -n ch020 get pod $Name -o json | ConvertFrom-Json
    $controller = $old.metadata.ownerReferences | Where-Object controller
    $expectedSet = $Name -replace '-[0-9]+$', ''
    $expectedUid = Invoke-Ch020Kubectl -n ch020 get statefulset $expectedSet -o jsonpath='{.metadata.uid}'
    if (!$expectedUid -or $controller.kind -ne 'StatefulSet' -or $controller.name -ne $expectedSet -or
        $controller.uid -ne $expectedUid -or !$old.metadata.uid -or $old.metadata.deletionTimestamp) {
        throw 'Verify the original Pod and current StatefulSet before deletion'
    }
    Invoke-Ch020Kubectl -n ch020 delete pod $Name --timeout=120s
    $deadline = (Get-Date).AddSeconds(180)
    do {
        $new = Invoke-Ch020Kubectl -n ch020 get pod $Name --ignore-not-found -o json | ConvertFrom-Json
        if ($new.metadata.uid -and !$new.metadata.deletionTimestamp -and $new.metadata.uid -ne $old.metadata.uid -and
            ($new.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' })) {
            $owner = $new.metadata.ownerReferences | Where-Object controller
            if ($owner.kind -ne 'StatefulSet' -or $owner.uid -ne $controller.uid) { throw 'StatefulSet identity changed' }
            Write-Output "$Name old=$($old.metadata.uid) new=$($new.metadata.uid)"
            return
        }
        Start-Sleep 2
    } while ((Get-Date) -lt $deadline)
    throw 'Check Pod events, readiness and volume attachment'
}
Invoke-Ch020Kubectl -n ch020 exec identity-0 '--' touch /scratch/before
Invoke-Ch020Kubectl -n ch020 exec identity-0 '--' test -f /scratch/before
Replace-Ch020Pod -Name identity-0
Invoke-Ch020Kubectl -n ch020 exec identity-0 '--' sh -c 'test -d /scratch && test ! -e /scratch/before'
```

Record the unchanged name, changed UID and missing scratch marker. The StatefulSet preserves identity while the new Pod receives a fresh `emptyDir`.

#### Storage compatibility gate for A11

```powershell
Invoke-Ch020Kubectl get storageclasses -o yaml
```

Continue only with a known disposable local default provisioner. Inspect its binding mode and reclaim policy. If unavailable, record A11 as Blocked and proceed to Phase 7. A pending claim after submission requires diagnosis before cleanup.

### 11.2 Create a PVC-backed StatefulSet

The governing Service supplies identity. The BusyBox container exercises file storage only and does not serve HTTP.

```powershell
@'
apiVersion: v1
kind: Service
metadata:
  name: stateful
  namespace: ch020
spec:
  clusterIP: None
  selector:
    app: stateful
  ports:
    - port: 80
      name: service
---
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: stateful
  namespace: ch020
spec:
  serviceName: stateful
  replicas: 1
  selector:
    matchLabels:
      app: stateful
  template:
    metadata:
      labels:
        app: stateful
    spec:
      containers:
        - name: app
          image: busybox:1.36.1
          command: ["sh", "-c", "sleep 3600"]
          volumeMounts:
            - name: data
              mountPath: /data
          resources:
            requests:
              cpu: 10m
              memory: 16Mi
  volumeClaimTemplates:
    - metadata:
        name: data
      spec:
        accessModes: ["ReadWriteOnce"]
        resources:
          requests:
            storage: 100Mi
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\stateful.yaml

Invoke-Ch020Kubectl apply -f .\stateful.yaml
Invoke-Ch020Kubectl -n ch020 rollout status statefulset/stateful --timeout=180s
Invoke-Ch020Kubectl -n ch020 get pod stateful-0
$claim = Invoke-Ch020Kubectl -n ch020 get pvc data-stateful-0 -o json | ConvertFrom-Json
$claimUid = $claim.metadata.uid
$pvName = $claim.spec.volumeName
if (!$claimUid -or !$pvName -or $claim.status.phase -ne 'Bound') { throw 'Inspect claim events' }
Invoke-Ch020Kubectl get pv $pvName -o wide
```

**Expected:** `stateful-0` Ready and PVC Bound.

### 11.3 Verify persistence after Pod replacement

```powershell
$marker = [guid]::NewGuid().ToString()
Invoke-Ch020Kubectl -n ch020 exec stateful-0 '--' sh -c "echo $marker > /data/check.txt"
Replace-Ch020Pod -Name stateful-0
$after = Invoke-Ch020Kubectl -n ch020 get pvc data-stateful-0 -o json | ConvertFrom-Json
$readBack = Invoke-Ch020Kubectl -n ch020 exec stateful-0 '--' cat /data/check.txt
if (!$claimUid -or !$pvName -or $after.metadata.deletionTimestamp -or $after.status.phase -ne 'Bound' -or
    $after.metadata.uid -ne $claimUid -or $after.spec.volumeName -ne $pvName -or
    @($readBack).Count -ne 1 -or [string]$readBack -cne $marker) { throw 'Check claim identity, binding and file contents' }
Write-Output "Verified claim $claimUid on $pvName"
```

**Expected:** stable name `stateful-0`, different UID, and the same unique marker from the same PVC. This proves persistence across a Pod replacement in the lab, **not** multi-node disaster recovery or backup correctness.

## 12. Phase 7 — DaemonSet node coverage

```powershell
@'
apiVersion: apps/v1
kind: DaemonSet
metadata:
  name: node-agent
  namespace: ch020
spec:
  selector:
    matchLabels:
      app: node-agent
  template:
    metadata:
      labels:
        app: node-agent
    spec:
      containers:
        - name: agent
          image: busybox:1.36.1
          command: ["sh", "-c", "while true; do echo node-agent-alive; sleep 30; done"]
          resources:
            requests:
              cpu: 10m
              memory: 16Mi
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\daemonset.yaml

Invoke-Ch020Kubectl apply -f .\daemonset.yaml
Invoke-Ch020Kubectl -n ch020 rollout status daemonset/node-agent --timeout=180s
$ds = Invoke-Ch020Kubectl -n ch020 get daemonset node-agent -o json | ConvertFrom-Json
$ds.status | Format-List desiredNumberScheduled,currentNumberScheduled,numberReady,numberAvailable,numberMisscheduled
if ($ds.status.desiredNumberScheduled -ne 1 -or $ds.status.currentNumberScheduled -ne 1 -or
    $ds.status.numberReady -ne 1 -or $ds.status.numberAvailable -ne 1 -or
    $ds.status.numberMisscheduled -ne 0) { throw 'Inspect node eligibility and coverage' }
Invoke-Ch020Kubectl -n ch020 get pods -l app=node-agent -o wide
Invoke-Ch020Kubectl -n ch020 logs daemonset/node-agent --tail=20
```

**Expected:** desired/current/ready agent counts reflect eligible nodes. On a typical one-node kind cluster, one node is eligible. Check selectors, affinity and taints before concluding a missing Pod indicates failure.

## 13. Phase 8 — Failed Job and controlled retry

### 13.1 Run a deliberately failing batch task

```powershell
@'
apiVersion: batch/v1
kind: Job
metadata:
  name: batch-failure
  namespace: ch020
spec:
  backoffLimit: 1
  activeDeadlineSeconds: 90
  template:
    spec:
      restartPolicy: Never
      containers:
        - name: task
          image: busybox:1.36.1
          command: ["sh", "-c", "echo validation-failed; exit 2"]
          resources:
            requests:
              cpu: 10m
              memory: 16Mi
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\batch-failure.yaml

Invoke-Ch020Kubectl apply -f .\batch-failure.yaml
function Get-Ch020Attempts {
    param([string]$JobName)
    $job = Invoke-Ch020Kubectl -n ch020 get job $JobName -o json | ConvertFrom-Json
    $pods = Invoke-Ch020Kubectl -n ch020 get pods -l "batch.kubernetes.io/job-name=$JobName" -o json | ConvertFrom-Json
    foreach ($pod in $pods.items) {
        $owner = $pod.metadata.ownerReferences | Where-Object controller
        if (!$job.metadata.uid -or $owner.kind -ne 'Job' -or $owner.uid -ne $job.metadata.uid) { throw 'Check Job UID' }
        $end = ($pod.status.containerStatuses | Where-Object name -eq task).state.terminated
        $lines = Invoke-Ch020Kubectl -n ch020 logs $pod.metadata.name -c task
        [pscustomobject]@{Pod=$pod.metadata.name; Phase=$pod.status.phase; ExitCode=$end.exitCode;
            Started=$end.startedAt; Finished=$end.finishedAt; Output=($lines -join ' ')}
    }
}
Invoke-Ch020Kubectl -n ch020 wait --for=condition=Failed job/batch-failure --timeout=150s
$failed = Invoke-Ch020Kubectl -n ch020 get job batch-failure -o json | ConvertFrom-Json
$condition = $failed.status.conditions | Where-Object { $_.type -eq 'Failed' -and $_.status -eq 'True' }
$failures = @(Get-Ch020Attempts batch-failure)
$failures | Format-Table -AutoSize
if ($condition.reason -ne 'BackoffLimitExceeded' -or $failures.Count -lt 2 -or
    ($failures | Where-Object { $_.ExitCode -ne 2 -or $_.Output -notmatch 'validation-failed' })) {
    throw 'Check deadline, image and actual failure reason'
}
Invoke-Ch020Kubectl -n ch020 describe job batch-failure
Invoke-Ch020Kubectl -n ch020 get pods -l batch.kubernetes.io/job-name=batch-failure
```

**Expected:** failed Pods with exit code 2; Job ultimately fails after its backoff policy. A deadline or image pull error cannot substitute for retry exhaustion.

### 13.2 Create a corrected new Job

```powershell
@'
apiVersion: batch/v1
kind: Job
metadata:
  name: batch-recovered
  namespace: ch020
spec:
  completions: 2
  parallelism: 1
  backoffLimit: 2
  activeDeadlineSeconds: 180
  template:
    spec:
      restartPolicy: Never
      containers:
        - name: task
          image: busybox:1.36.1
          command: ["sh", "-c", "echo validation-passed; exit 0"]
          resources:
            requests:
              cpu: 10m
              memory: 16Mi
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\batch-recovered.yaml

Invoke-Ch020Kubectl apply -f .\batch-recovered.yaml
Invoke-Ch020Kubectl -n ch020 wait --for=condition=complete job/batch-recovered --timeout=240s
Invoke-Ch020Kubectl -n ch020 get job batch-recovered
Invoke-Ch020Kubectl -n ch020 get pods -l batch.kubernetes.io/job-name=batch-recovered
$results = @(Get-Ch020Attempts batch-recovered)
$results | Format-Table -AutoSize
$ok = @($results | Where-Object { $_.Phase -eq 'Succeeded' -and $_.ExitCode -eq 0 -and $_.Output -eq 'validation-passed' })
if ($ok.Count -ne 2) { throw 'Check both task results' }
```

**Expected:** Job completes 2/2; output shows `validation-passed`. This checks two successful executions with no external writes. For a real export, inspect committed output first. Reuse a stable export key across retries and prevent duplicate commits in the destination. A new Job name alone offers no such protection.

## 14. Phase 9 — CronJob scheduling and controlled execution

```powershell
@'
apiVersion: batch/v1
kind: CronJob
metadata:
  name: periodic-check
  namespace: ch020
spec:
  schedule: "*/5 * * * *"
  timeZone: "Etc/UTC"
  concurrencyPolicy: Forbid
  startingDeadlineSeconds: 120
  successfulJobsHistoryLimit: 2
  failedJobsHistoryLimit: 2
  jobTemplate:
    spec:
      activeDeadlineSeconds: 120
      backoffLimit: 1
      template:
        spec:
          restartPolicy: Never
          containers:
            - name: check
              image: busybox:1.36.1
              command: ["sh", "-c", "date -u; echo periodic-check-ok"]
              resources:
                requests:
                  cpu: 10m
                  memory: 16Mi
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\cronjob.yaml

Invoke-Ch020Kubectl apply -f .\cronjob.yaml
Invoke-Ch020Kubectl -n ch020 get cronjob periodic-check
```

Allow the controller to reach a five-minute UTC boundary. Verify both ownership and the original scheduled timestamp before running the manual comparison. This timestamp requires Kubernetes v1.32 or newer.

```powershell
$cron = Invoke-Ch020Kubectl -n ch020 get cronjob periodic-check -o json | ConvertFrom-Json
$stampKey = 'batch.kubernetes.io/cronjob-scheduled-timestamp'
$deadline = (Get-Date).AddSeconds(450)
do {
    $jobs = Invoke-Ch020Kubectl -n ch020 get jobs -o json | ConvertFrom-Json
    $scheduled = @($jobs.items | Where-Object {
        $_.metadata.uid -and !$_.metadata.deletionTimestamp -and $_.metadata.annotations.$stampKey -and
        $_.metadata.annotations.'cronjob.kubernetes.io/instantiate' -ne 'manual' -and ($_.metadata.ownerReferences | Where-Object {
            $_.controller -and $_.uid -eq $cron.metadata.uid
        })
    })
    if ($scheduled.Count -gt 0) {
        $duplicates = @($scheduled | Group-Object { $_.metadata.annotations.$stampKey } | Where-Object Count -gt 1)
        if ($duplicates.Count) { throw 'Multiple Jobs for one scheduled instant. Review execution history and task idempotency.' }
        break
    }
    if ((Get-Date) -ge $deadline) { throw 'Inspect CronJob events, version and scheduling' }
    Start-Sleep 5
} while ($true)
# Compare the original schedule with the manifest, independently of actual Job start time.
$occurrence = $scheduled | Sort-Object { $_.metadata.annotations.$stampKey } -Descending | Select-Object -First 1
$run = $occurrence.metadata.name
$rawStamp = $occurrence.metadata.annotations.$stampKey
if ($rawStamp -is [datetime]) {
    $stamp = $rawStamp.ToUniversalTime()
} else {
    $stamp = [DateTimeOffset]::Parse([string]$rawStamp, [Globalization.CultureInfo]::InvariantCulture).UtcDateTime
}
if (($stamp.Minute % 5) -ne 0 -or $stamp.Second -ne 0) { throw 'Check the original scheduled time against the five-minute UTC schedule' }
$stamp.ToString('o')
Invoke-Ch020Kubectl -n ch020 wait --for=condition=Complete "job/$run" --timeout=180s
$finished = Invoke-Ch020Kubectl -n ch020 get job $run -o json | ConvertFrom-Json -ErrorAction Stop
if (!$occurrence.metadata.uid -or $finished.metadata.uid -cne $occurrence.metadata.uid) { throw 'Scheduled Job changed' }
$scheduledLog = Invoke-Ch020Kubectl -n ch020 logs "job/$run"
$scheduledLog
if ($scheduledLog -notcontains 'periodic-check-ok') { throw 'Check scheduled output' }
```

For these unannotated Job templates, kubectl 1.37 adds `cronjob.kubernetes.io/instantiate: manual` and a CronJob controller reference to a manual Job. The owner alone cannot establish a scheduled run. Compare the controller timestamp, manual annotation and Job UIDs. Reassess this test for other clients or templates that supply either annotation.

The timestamp records the intended trigger. Job creation and Pod startup can occur later. This check can detect duplicates only among Jobs still present in the same sample. Use an idempotent task and durable execution records for production.

Suspend future starts before the manual test. Suspension leaves existing Jobs running. A manually created Job can still run from the template.

```powershell
'{"spec":{"suspend":true}}' | Set-Content -ErrorAction Stop -Encoding ascii .\suspend.json
Invoke-Ch020Kubectl -n ch020 patch cronjob periodic-check --type=merge --patch-file .\suspend.json
Invoke-Ch020Kubectl -n ch020 wait --for=jsonpath='{.spec.suspend}'=true cronjob/periodic-check --timeout=30s
Invoke-Ch020Kubectl -n ch020 create job manual-check --from=cronjob/periodic-check
Invoke-Ch020Kubectl -n ch020 wait --for=condition=Complete job/manual-check --timeout=180s
$manual = Invoke-Ch020Kubectl -n ch020 get job manual-check -o json | ConvertFrom-Json -ErrorAction Stop
if (!$manual.metadata.uid -or $manual.metadata.uid -ceq $occurrence.metadata.uid -or
    $manual.metadata.annotations.'cronjob.kubernetes.io/instantiate' -cne 'manual' -or
    $manual.metadata.annotations.$stampKey) { throw 'Inspect manual Job provenance and client version' }
$manualLog = Invoke-Ch020Kubectl -n ch020 logs job/manual-check
$manualLog
if ($manualLog -notcontains 'periodic-check-ok') { throw 'Check manual output' }
Invoke-Ch020Kubectl -n ch020 get cronjob periodic-check
```

**Expected.** Record the scheduled Job name, timestamp, manual Job name, outputs and suspension state. One successful schedule does not exercise overlapping or missed runs.

## 15. Phase 10 — Evidence collection and operational assessment

### 15.1 Read-only diagnostic snapshot

```powershell
Invoke-Ch020Kubectl get nodes -o wide
Invoke-Ch020Kubectl -n ch020 get 'deployment,replicaset,statefulset,daemonset,job,cronjob,pod,service' -o wide
Invoke-Ch020Kubectl -n ch020 get endpointslices
Invoke-Ch020Kubectl -n ch020 get pvc
Invoke-Ch020Kubectl -n ch020 get events --sort-by=.metadata.creationTimestamp
Invoke-Ch020Kubectl -n ch020 rollout history deployment/web
Invoke-Ch020Kubectl -n ch020 describe deployment web
```

Capture context, namespace, timestamp, affected object names and UIDs, revisions, probe events, exit codes, ready endpoints, storage claims, Job status and recovery results. Avoid collecting Secret contents or customer data.

### 15.2 Incident report template

Create `CH020-ACCEPTANCE-REPORT.md` locally:

```markdown
# Chapter 020 — Workload Administration and Recovery Acceptance

Operator:
Reviewer:
Date/time:
Cluster/context: kind-k8s-admin-ch020
Namespace: ch020
Kubernetes server version:

## Timeline
| Time | Event | Impact | Evidence |
|---|---|---|---|
| | Baseline | | |
| | Failed rollout | | |
| | Rollback | | |
| | Init failure/recovery | | |
| | Probe failure | | |
| | Stateful test | | |
| | Batch failure/recovery | | |
| | Scheduled and manual checks | | |
| | Cleanup | | |

## Acceptance
| ID | Pass / Fail / Blocked / Not Run | Evidence |
|---|---|---|
| A01 | | |
| A02 | | |
| A03 | | |
| A04 | | |
| A05 | | |
| A06 | | |
| A07 | | |
| A08 | | |
| A09 | | |
| A10 | | |
| A11 | | |
| A12 | | |
| A13 | | |
| A14 | | |
| A15 | | |
| A16 | | |

Root causes:
Actions and rollback:
Residual risks:
Cleanup confirmation:
Final reviewer decision:
```

### 15.3 Scoring and pass criteria

| Category | Points |
|---|---:|
| Safety, isolation, baseline | 15 |
| Rollout incident and rollback | 25 |
| Init/probe and Pod reconciliation | 20 |
| StatefulSet and DaemonSet | 15 |
| Job/CronJob operations | 15 |
| Evidence, handover and cleanup | 10 |
| **Total** | **100** |

Award the category points for observed passes. Allocate five points each to A10, A11 and A12. A blocked A11 earns zero points and caps the score at 95. Record the result as provisional until A11 passes.

**Pass threshold:** 85 points with all mandatory tests passed, no safety violations, and no unreviewed data-loss operations. A11 can be Blocked only when storage prerequisites are unavailable; a full capstone validation then requires a later PVC-capable environment. This is a training assessment rubric, not an industry certification.

## 16. Production incident-response runbook

### Step 1 — Establish scope

Confirm context, namespace, incident start time, service SLO impact, affected workload and recent changes. Avoid making changes before collecting the initial state.

### Step 2 — Distinguish failure domains

- **Deployment:** revision, ReplicaSets, readiness, progress deadline, surge capacity.
- **Pod:** phase, conditions, init statuses, container states, restarts, exit codes.
- **Service:** selector, ready EndpointSlices, DNS versus HTTP reachability.
- **StatefulSet:** ordinals, PVC binding, volume attachment, quorum/application membership.
- **DaemonSet:** desired/ready eligible-node coverage.
- **Job/CronJob:** retries, deadlines, schedule, time zone, idempotency and side effects.

### Step 3 — Stabilize

Prefer rollback of a bad stateless rollout; restore the correct init/probe configuration through approved manifests; protect stateful data and quorum; pause harmful scheduled jobs when appropriate.

### Step 4 — Validate recovery

Confirm Ready replicas, endpoint health, request success, application error rate and latency, restart stability, storage health, data integrity and batch output correctness. A Kubernetes `Ready` status alone is insufficient.

### Step 5 — Prevent recurrence

Document root cause, change ownership, test gaps, guardrail failures, rollback criteria, monitoring improvements, and runbook updates.

## 17. Production safeguards and common anti-patterns

- Do not force-delete stateful Pods to bypass a stuck rollout or storage issue.
- Do not equate a successful Pod restart with application recovery.
- Do not let liveness depend on transient downstream outages.
- Do not assume a failed Job is safe to rerun without idempotency.
- Do not assume CronJob provides exactly-once execution.
- Do not scale StatefulSets without considering quorum and data placement.
- Do not use DaemonSet Pod count alone to prove complete telemetry coverage.
- Do not trust a successful backup Job without a tested restore.
- Do not use mutable image tags as the only record of a production release.
- Do not mark training labs complete before collecting observed evidence.

## 18. Cleanup and rollback

Save the evidence before cleanup. Verify the local engine, node and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch020)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne 'k8s-admin-ch020-control-plane') {
    throw 'Unexpected cluster membership'
}
Invoke-Ch020Kubectl get nodes
$currentUid = Invoke-Ch020Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
$currentNs = Invoke-Ch020Kubectl get namespace ch020 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace identity changed' }
Invoke-Ch020Kubectl get pods -A
Invoke-Ch020Kubectl -n ch020 get pvc
Invoke-Ch020Kubectl get pv
```

Proceed only when the entire cluster belongs to this exercise. Deleting a PVC can destroy the underlying data. Check the current PV reclaim policy. Retained storage may require separate recovery or disposal. If Phase 6 storage testing was skipped, no claim should exist. If it failed before recording the claim UID, stop and inspect the claim, provisioner and binding before proceeding.

```powershell
if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT -or $env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker') { throw 'Check the lab provider' }
$plane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch020-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $plane -cne $originalControlPlane) { throw 'Original control plane not confirmed' }
$currentId = Invoke-Ch020Kubectl get namespace ch020 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentId -cne $nsUid) { throw 'Namespace changed. Stop cleanup.' }
$claims = Invoke-Ch020Kubectl -n ch020 get pvc -o json | ConvertFrom-Json
if ($claimUid -and $claims.items.Count -eq 0) { throw 'Expected claim missing. Account for the PV before cleanup.' }
if ($claims.items.Count -gt 0) {
    if ($claims.items.Count -ne 1 -or !$claimUid -or $claims.items[0].metadata.uid -ne $claimUid -or
        $claims.items[0].metadata.name -ne 'data-stateful-0' -or $claims.items[0].spec.volumeName -ne $pvName) {
        throw 'Unexpected claim or binding'
    }
}
Invoke-Ch020Kubectl -n ch020 delete cronjob periodic-check --ignore-not-found --cascade=foreground --timeout=120s
Invoke-Ch020Kubectl -n ch020 delete statefulset stateful --ignore-not-found --cascade=foreground --timeout=180s
if ($claims.items.Count -eq 1) {
    $currentClaim = Invoke-Ch020Kubectl -n ch020 get pvc data-stateful-0 -o json | ConvertFrom-Json
    $volume = Invoke-Ch020Kubectl get pv $pvName -o json | ConvertFrom-Json -ErrorAction Stop
    if ($currentClaim.metadata.uid -ne $claimUid -or $currentClaim.spec.volumeName -ne $pvName -or
        $currentClaim.metadata.deletionTimestamp -or $currentClaim.status.phase -ne 'Bound' -or
        $volume.spec.claimRef.uid -cne $claimUid -or $volume.metadata.deletionTimestamp) { throw 'Claim or PV binding changed' }
    Invoke-Ch020Kubectl -n ch020 delete pvc data-stateful-0 --timeout=180s
    Invoke-Ch020Kubectl get pv $pvName --ignore-not-found
}
```

Account for any remaining volume before deleting the cluster. Never strip protection finalizers to bypass a timeout.

```powershell
if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT -or $env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker') { throw 'Check the lab provider' }
$plane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch020-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $plane -cne $originalControlPlane) { throw 'Original control plane not confirmed' }
$currentId = Invoke-Ch020Kubectl get namespace ch020 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentId -cne $nsUid) { throw 'Namespace changed. Stop cleanup.' }
Invoke-Ch020Kubectl delete namespace ch020 --timeout=180s
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch020-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch020 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch020') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 19. Final acceptance checklist

- [ ] Disposable cluster and context verified.
- [ ] Baseline web Deployment healthy at three replicas.
- [ ] Service DNS and HTTP verified.
- [ ] Stalled rollout reproduced with old ready endpoints preserved.
- [ ] Rollback restored healthy revision.
- [ ] Init failure diagnosed and corrected by Pod recreation.
- [ ] Probe-driven container restart demonstrated.
- [ ] Controller-managed Pod recreated with new UID.
- [ ] StatefulSet ordinal identity verified.
- [ ] PVC data survived Pod replacement, or compatibility block recorded.
- [ ] DaemonSet eligible-node coverage verified.
- [ ] Failed Job diagnosed and new corrected Job completed.
- [ ] CronJob scheduled run, suspension and manual execution verified.
- [ ] Incident timeline, evidence, and root causes documented.
- [ ] Disposable resources cleaned up safely.

## 20. Part 04 writing milestone and next chapter

| Chapter | Topic | Writing status |
|---|---|---|
| 016 | Pod Architecture and Lifecycle | Draft |
| 017 | Init Containers, Sidecars and Probes | Draft |
| 018 | Deployments, ReplicaSets and Rollouts | Draft |
| 019 | StatefulSets, DaemonSets, Jobs and CronJobs | Draft |
| 020 | Workload Administration and Recovery Lab | Draft |

All five chapters have received a first content review. Hands-on execution and acceptance evidence remain pending.

### Debrief

1. **Why did the Service still answer during the failed rollout?** The new Pod failed readiness. The old three remained eligible, and the surge slot let the controller try a fourth Pod. The HTTP samples alone cannot rule out brief interruptions.
2. **How do we distinguish restarts from replacement?** A restart increments a container counter under the same Pod UID. Both the ReplicaSet and StatefulSet exercises require a changed UID. Only the StatefulSet preserves the ordinal name.
3. **What survived the storage test?** The scratch marker disappeared. If A11 passed, the unique data marker survived under the original claim UID and PV binding. This exercise does not test volume loss or restoration.
4. **Why collect both Job attempts and scheduled timestamps?** Each attempt records what the process did. The timestamp and owner identify a scheduled occurrence. Neither proves exactly-once business effects.

### Primary references

- [Deployment progress and rollback](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [EndpointSlice readiness](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Targeted rollout undo](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_rollout/kubectl_rollout_undo/)
- [Init container behavior](https://kubernetes.io/docs/concepts/workloads/pods/init-containers/)
- [Probe behavior](https://kubernetes.io/docs/concepts/workloads/pods/probes/)
- [Stateful identity and claim retention](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/)
- [DaemonSet placement](https://kubernetes.io/docs/concepts/workloads/controllers/daemonset/)
- [Job retry limits](https://kubernetes.io/docs/concepts/workloads/controllers/job/)
- [CronJob scheduling](https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/)
- [Persistent volumes and reclaim policy](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [API dry runs](https://kubernetes.io/docs/reference/using-api/api-concepts/)

---

[← Previous · 019](019-statefulsets-daemonsets-jobs-and-cronjobs.md) · [Chapter index](../README.md) · [Next · Chapter 021 — Kubernetes Scheduler Internals →](021-kubernetes-scheduler-internals.md)
