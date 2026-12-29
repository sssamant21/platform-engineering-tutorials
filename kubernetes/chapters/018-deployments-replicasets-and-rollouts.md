# Chapter 018 — Deployments, ReplicaSets and Rollouts

**Track:** Kubernetes Administration | **Part 04:** Pods and Workload Controllers | **Level:** Intermediate–Advanced | **Status:** Draft — first content review complete, hands-on validation pending

## 1. Learning objectives

By the end of this chapter, you should be able to:

1. Explain how a Deployment manages ReplicaSets and how ReplicaSets reconcile Pods.
2. Design RollingUpdate and Recreate strategies with appropriate availability and capacity tradeoffs.
3. Interpret `maxSurge`, `maxUnavailable`, `minReadySeconds`, and `progressDeadlineSeconds`.
4. Plan image updates and perform rollout pauses/resumes, status checks, and safe rollback.
5. Diagnose stuck rollouts, bad readiness probes, image pull failures, and quota/capacity constraints.
6. Use `kubectl rollout history`, revision annotations, events, and managed fields as change evidence.
7. Execute a disposable kind-based SRE incident lab with acceptance criteria and cleanup.

## 2. Controller architecture

Suppose a three-replica web service is moving from v1 to v2. You change the Deployment's Pod template to v2. The Deployment controller finds or creates a ReplicaSet for that template, then adjusts the old and new ReplicaSet targets. Each ReplicaSet controller creates or deletes Pods to match its target. The scheduler places new Pods and the kubelet starts their containers.

| Example snapshot | v1 Pods | v2 Pods | Available replicas |
|---|---:|---:|---:|
| Before change | 3 | 0 | 3 |
| First surge Pod starting | 3 | 1 | 3 |
| New Pod available, first old Pod removed | 2 | 1 | 3 |
| Update complete | 0 | 3 | 3 |

These are possible observations with one surge slot and zero planned unavailability. The table omits terminating Pods. A Service selecting a stable label shared by both versions can route to both during the transition.

A Deployment describes the desired state of a stateless workload. Its controller creates and scales ReplicaSets as the Pod template changes. A ReplicaSet ensures that a target number of matching Pods exist. Pod replacement is **controller reconciliation**, not a guarantee that a failed container is replaced with a new Pod: containers can restart inside an existing Pod under its restart policy.

### Responsibility boundaries

| Resource | Responsibility | Operational implication |
|---|---|---|
| Deployment | Desired replica count, Pod template, rollout strategy and history | Preferred controller for stateless services |
| ReplicaSet | Maintains replica count for a Pod template | Typically owned and managed by Deployment |
| Pod | Scheduled execution unit | Replacement always has a new UID. IPs may be reused |
| Service | Stable discovery/routing to selected ready endpoints | Traffic can continue during rollout when old Pods remain ready |
| HPA | Can change Deployment replica count | Manual scale may be overwritten by autoscaling |
| PDB | Limits some voluntary evictions | Does not enforce Deployment rolling-update availability |

Do not edit Deployment-owned ReplicaSets directly in normal operations; the Deployment controller may overwrite or supersede changes.

## 3. Deployment manifest anatomy

Read this example without applying it. Lab A uses its own namespace, labels and smaller requests.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: application
  labels:
    app.kubernetes.io/name: web
spec:
  replicas: 3
  revisionHistoryLimit: 5
  minReadySeconds: 5
  progressDeadlineSeconds: 120
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
  selector:
    matchLabels:
      app.kubernetes.io/name: web
  template:
    metadata:
      labels:
        app.kubernetes.io/name: web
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
              cpu: 50m
              memory: 64Mi
            limits:
              memory: 256Mi
```

A Deployment's selector must match Pod template labels and is immutable in `apps/v1` after creation. Changes to **`spec.template`** create a new rollout revision; changes only to top-level Deployment metadata generally do not.

For production use immutable image digests where practical. Mutable tags can produce different images across nodes or restarts and make rollback harder to reason about.

## 4. ReplicaSet ownership and revision tracking

Trace the controlling owner by UID, starting at a Pod. A matching label is useful for discovery but cannot establish ownership. Lab A walks the chain in a disposable namespace.

A Deployment-owned ReplicaSet has an owner reference to the Deployment UID. Pods have owner references to their ReplicaSet. The `deployment.kubernetes.io/revision` annotation helps identify revisions, but the Deployment rollout history is not a substitute for Git change history or an artifact registry.

`revisionHistoryLimit` controls retained old ReplicaSets after cleanup. Setting it too low reduces rollback options; setting it high increases retained objects. A rollback to a revision whose ReplicaSet has been pruned may not be possible.

## 5. RollingUpdate mechanics

For a Deployment with desired replicas **N**, `maxSurge` allows extra Pods above N during rollout, while `maxUnavailable` allows a number of desired replicas to be unavailable during the update.

| Desired replicas | maxSurge | maxUnavailable | Expected planning bound |
|---|---:|---:|---|
| 3 | 1 | 0 | 4 planned non-terminating Pods at peak, target at least 3 available |
| 4 | 25% | 25% | Surge rounded up to 1; unavailable rounded down to 1 |
| 10 | 30% | 20% | Surge 3; unavailable 2 |

Percentages are rounded **up** for maxSurge and **down** for maxUnavailable. Both cannot be zero. Availability is influenced by readiness and `minReadySeconds`; the controller's planned bounds do not protect against node failure, runtime crashes, or other external disruptions.

Terminating Pods can keep consuming resources beyond the planned surge. In Lab A each web Pod requests 25m CPU and 32Mi memory. Three need 75m and 96Mi. Four need 100m and 128Mi. Also budget for termination overlap, the test client, system workloads and any injected containers. A quota rejection can prevent Pod creation entirely. Look for FailedCreate events on the ReplicaSet before assuming a scheduling problem.

### Operational tradeoffs

- **maxSurge > 0** requires spare scheduling capacity and possibly quota headroom.
- **maxUnavailable = 0** reduces planned unavailability but can stall a rollout if surge Pods cannot schedule or become ready.
- **minReadySeconds** requires a newly Ready Pod to remain Ready for a minimum time before being counted Available. Service traffic may arrive earlier because ready endpoints do not wait for this timer.
- **progressDeadlineSeconds** must exceed `minReadySeconds`. It limits time without reported progress during an active rollout, rather than total deployment duration. The controller reports failure and continues retrying. It does **not** automatically roll back the Deployment.

A successful `kubectl rollout status` reports the controller's rollout completion, not end-to-end application SLO compliance. Validate request success, latency, errors, and dependencies separately.

## 6. RollingUpdate versus Recreate

| Strategy | Behavior | Best fit | Risk |
|---|---|---|---|
| RollingUpdate | Incrementally adds/removes Pods | Most stateless services | Requires capacity; mixed versions coexist |
| Recreate | Terminates old Pods before creating new Pods | Workloads that cannot overlap versions | Deliberate downtime window |

Recreate orders replacement during a template update. If someone deletes an individual Pod, its ReplicaSet can create a replacement while the old Pod is terminating. Never use Recreate as a single-writer lock or storage fencing mechanism. For schema migrations or protocol changes, plan backward/forward compatibility instead of relying solely on Deployment settings.

## 7. Rollout commands and safety

Use this as a reference. Run the scoped examples in sections 8–15 in order.

| Intent | Command family | Check |
|---|---|---|
| Inspect history | `kubectl rollout history` | Inspect a retained revision with `--revision` |
| Change an image | `kubectl set image` | Review the container name and new digest. Reusing the same image string may leave the template unchanged |
| Replace Pods without changing the image field | `kubectl rollout restart` | Inspect the restart annotation and resulting ReplicaSet |
| Observe progress | `kubectl rollout status` | By default follows the latest rollout. Pin a known revision with `--revision` if another update might supersede it |
| Stage changes | `kubectl rollout pause` and `resume` | Deadline checks are suspended while paused. Resume before undo |
| Recover | `kubectl rollout undo` | Inspect the target and specify `--to-revision` |

**Guardrails:**

- Check the exact context and namespace before every mutation.
- Confirm the container name before `set image`; a wrong container name fails.
- `rollout restart` triggers a Pod template change; it is not an application repair guarantee.
- Paused Deployments do not complete new Pod template rollouts until resumed.
- `rollout undo` restores a prior Pod template; it does not roll back external databases, ConfigMaps, Secrets, migrations, or network changes.
- Avoid simultaneous imperative changes and GitOps reconciliation without clear ownership.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch018') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch018 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
kind create cluster --name k8s-admin-ch018 --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch018-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch018Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch018 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch018Kubectl wait --for=condition=Ready node/k8s-admin-ch018-control-plane --timeout=180s
Invoke-Ch018Kubectl get nodes -o wide
Invoke-Ch018Kubectl version
$clusterUid = Invoke-Ch018Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify the context is `kind-k8s-admin-ch018` and the only node is the expected Ready control-plane node.

Record the server and kubelet versions. Record resolved image IDs as tags such as `nginx:stable` may change. Stop on an unexpected registry, context or admission error. Use approved digests for repeatable deployments.

## 9. Lab A — Deploy, inspect and trace ownership

### Step A1 — Create namespace, Deployment and Service

Persist the namespace before server validation. A dry run of the Namespace alone would leave no namespace for subsequent requests. The client Pod has no `app: web` label and stays outside the Service.

```powershell
@'
apiVersion: v1
kind: Namespace
metadata:
  name: ch018
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\namespace.yaml
Invoke-Ch018Kubectl create -f .\namespace.yaml
Invoke-Ch018Kubectl wait --for=jsonpath='{.status.phase}'=Active namespace/ch018 --timeout=60s
$namespaceIds = @{}
$namespaceIds['ch018'] = Invoke-Ch018Kubectl get namespace ch018 -o jsonpath='{.metadata.uid}'
if (!$namespaceIds['ch018']) { throw 'Missing namespace identity' }

@'
apiVersion: v1
kind: Pod
metadata:
  name: client
  namespace: ch018
spec:
  automountServiceAccountToken: false
  containers:
    - name: client
      image: busybox:1.36.1
      command: ["sleep", "3600"]
      resources:
        requests: {cpu: 10m, memory: 16Mi}
        limits: {cpu: 100m, memory: 64Mi}
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: ch018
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
            - containerPort: 80
          readinessProbe:
            httpGet:
              path: /
              port: 80
            periodSeconds: 3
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
  namespace: ch018
spec:
  selector:
    app: web
  ports:
    - port: 80
      targetPort: 80
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\web.yaml

Invoke-Ch018Kubectl apply --dry-run=server -f .\web.yaml
Invoke-Ch018Kubectl apply -f .\web.yaml
Invoke-Ch018Kubectl -n ch018 wait --for=condition=Ready pod/client --timeout=180s
Invoke-Ch018Kubectl -n ch018 rollout status deployment/web --timeout=180s
Invoke-Ch018Kubectl -n ch018 get 'deployment,replicaset,pod' -o wide
Invoke-Ch018Kubectl -n ch018 get endpointslices -l kubernetes.io/service-name=web
```

**Expected:** Deployment 3/3 Available, a ReplicaSet owning three Pods, and three ready endpoints.

### Step A2 — Verify owner references and revision

```powershell
# This lab uses a selector-based Service. Require Pod identity for every ready target.
function Wait-Ch018Web {
    param([int]$Count = 3)
    $deadline = (Get-Date).AddSeconds(180)
    do {
        $pods = Invoke-Ch018Kubectl -n ch018 get pods -l app=web -o json | ConvertFrom-Json
        $slices = Invoke-Ch018Kubectl -n ch018 get endpointslices -l kubernetes.io/service-name=web -o json | ConvertFrom-Json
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
            Invoke-Ch018Kubectl -n ch018 exec client '--' wget -T 5 -t 1 -qO- http://web/ | Out-Host
            return $ready
        }
        Start-Sleep 2
    } while ((Get-Date) -lt $deadline)
    throw 'Inspect Ready conditions, selectors and EndpointSlice targetRef values'
}
function Get-Ch018Deployment {
    Invoke-Ch018Kubectl -n ch018 get deployment web --show-managed-fields -o json | ConvertFrom-Json
}
function Get-Ch018Sets {
    $sets = Invoke-Ch018Kubectl -n ch018 get replicasets -l app=web -o json | ConvertFrom-Json
    $sets.items | Where-Object {
        $_.metadata.ownerReferences | Where-Object { $_.controller -and $_.uid -eq $deploymentUid }
    }
}
$initial = Get-Ch018Deployment
$deploymentUid = $initial.metadata.uid
$revisionKey = 'deployment.kubernetes.io/revision'
$initial.metadata.managedFields | Format-Table manager,operation,time
$initialSets = @(Get-Ch018Sets)
$first = @(Wait-Ch018Web)
if ($initialSets.Count -ne 1 -or $initial.status.availableReplicas -ne 3) { throw 'Check initial rollout' }
foreach ($pod in $first) {
    $owner = $pod.metadata.ownerReferences | Where-Object controller
    if ($owner.kind -ne 'ReplicaSet' -or $owner.uid -ne $initialSets[0].metadata.uid) { throw 'Unexpected owner' }
    $pod.metadata.name, $pod.metadata.uid, $owner.uid, $deploymentUid, $pod.status.containerStatuses[0].imageID
}
Invoke-Ch018Kubectl -n ch018 rollout history deployment/web
```

**Expected:** ReplicaSet owned by `web`; Pods owned by the ReplicaSet. Record revision number and UIDs. The helper compares distinct Ready Pod UIDs with ready, non-terminating EndpointSlice target UIDs and sends one HTTP request. This samples one route. Managed fields identify field managers, not authenticated human identities.

## 10. Lab B — Trigger and observe a successful rolling update

Instead of relying on a mutable image tag, change a Pod template annotation to create a deterministic new revision.

```powershell
'{"spec":{"template":{"metadata":{"annotations":{"training.example.com/revision":"v2"}}}}}' | Set-Content -ErrorAction Stop -Encoding ascii .\v2.json
Invoke-Ch018Kubectl -n ch018 patch deployment web --type=merge --patch-file .\v2.json
Invoke-Ch018Kubectl -n ch018 rollout status deployment/web --timeout=180s
Invoke-Ch018Kubectl -n ch018 get replicasets -l app=web -o wide
Invoke-Ch018Kubectl -n ch018 rollout history deployment/web
$healthy = Get-Ch018Deployment
$goodRevision = [int]$healthy.metadata.annotations.$revisionKey
$healthyPods = @(Wait-Ch018Web)
$goodSets = @(Get-Ch018Sets | Where-Object { $_.metadata.annotations.$revisionKey -eq "$goodRevision" })
if ($goodRevision -le 0 -or $goodSets.Count -ne 1 -or $goodSets[0].metadata.uid -eq $initialSets[0].metadata.uid -or
    $healthy.status.availableReplicas -ne 3 -or $goodSets[0].spec.template.metadata.annotations.'training.example.com/revision' -ne 'v2' -or
    $goodSets[0].spec.template.spec.containers[0].readinessProbe.httpGet.path -ne '/') { throw 'Check healthy revision' }
$goodRevision
Invoke-Ch018Kubectl -n ch018 rollout history deployment/web --revision=$goodRevision
```

**Expected:** a second ReplicaSet is created; new revision reaches three Available replicas and the old ReplicaSet scales to zero.

For a live view, run `kubectl --kubeconfig .\kind.kubeconfig --context kind-k8s-admin-ch018 -n ch018 get pods -l app=web -w` from the lab directory in a separate terminal before applying the patch. Exit the watch with Ctrl+C.

## 11. Lab C — Reproduce a stalled rollout

### Step C1 — Introduce a bad readiness probe

```powershell
'[{"op":"test","path":"/spec/template/spec/containers/0/readinessProbe/httpGet/path","value":"/"},{"op":"replace","path":"/spec/template/spec/containers/0/readinessProbe/httpGet/path","value":"/does-not-exist"}]' | Set-Content -ErrorAction Stop -Encoding ascii .\bad.json
Invoke-Ch018Kubectl -n ch018 patch deployment web --type=json --patch-file .\bad.json
$deadline = (Get-Date).AddSeconds(180)
do {
    $list = Invoke-Ch018Kubectl -n ch018 get pods -l app=web -o json | ConvertFrom-Json
    $bad = @($list.items | Where-Object {
        $_.spec.containers[0].readinessProbe.httpGet.path -eq '/does-not-exist' -and !$_.metadata.deletionTimestamp
    })
    if ($bad.Count -eq 1 -and $bad[0].status.containerStatuses -and $bad[0].status.containerStatuses[0].state.running) {
        $uid = $bad[0].metadata.uid
        $events = Invoke-Ch018Kubectl -n ch018 get events --field-selector "involvedObject.uid=$uid" -o json | ConvertFrom-Json
        $failure = $events.items | Where-Object { $_.message -match 'Readiness probe failed.*404' }
        if ($failure -and $bad[0].status.containerStatuses[0].ready -eq $false) { break }
    }
    if ((Get-Date) -ge $deadline) { throw 'Inspect surge capacity, image and probe events, then review Lab D' }
    Start-Sleep 2
} while ($true)
$failure | Format-Table reason,message
$during = @(Wait-Ch018Web)
if ((Compare-Object $healthyPods.metadata.uid $during.metadata.uid) -or
    $bad[0].status.containerStatuses[0].restartCount -ne 0) { throw 'Inspect unexpected replacement or restart' }
$during.metadata | Format-Table name,uid
```

**Expected:** the new Pod template's readiness check fails. Because `maxUnavailable: 0`, healthy old Pods are expected to remain available while new unready Pods cannot advance the rollout. The new ReplicaSet may have one extra Pod from `maxSurge: 1`. The Service should retain ready old endpoints; **do not claim total outage**.

### Step C2 — Confirm the failure mode

```powershell
Invoke-Ch018Kubectl -n ch018 describe deployment web
Invoke-Ch018Kubectl -n ch018 get events --sort-by=.metadata.creationTimestamp
$deadline = (Get-Date).AddSeconds(180)
do {
    $stalled = Get-Ch018Deployment
    $progress = $stalled.status.conditions | Where-Object type -eq Progressing
    if ($stalled.status.observedGeneration -eq $stalled.metadata.generation -and
        $progress.status -eq 'False' -and $progress.reason -eq 'ProgressDeadlineExceeded') { break }
    if ((Get-Date) -ge $deadline) { throw 'Record deadline result as unverified and inspect before recovery' }
    Start-Sleep 3
} while ($true)
$stalled.status.conditions | Format-Table type,status,reason,lastUpdateTime
$stalled.status | Format-List availableReplicas,updatedReplicas,readyReplicas
$confirmed = @(Wait-Ch018Web)
if (Compare-Object $healthyPods.metadata.uid $confirmed.metadata.uid) { throw 'Check for unexpected Pod changes' }
```

**Expected.** The negative test waits for the controller's 120-second progress deadline. The Deployment can report both Available=True and Progressing=False because the old replicas still serve traffic. A client-side timeout only ends the wait. It cannot establish the failure reason. Waiting for the deadline is a teaching exercise for this isolated cluster. In an incident, act on customer impact and agreed rollback criteria.

## 12. Lab D — Recover by rollback

### Step D1 — Identify revisions

Compare the retained template with the image, annotation and readiness path recorded in Lab B. Stop if the workload changed unexpectedly or the healthy revision is missing.

```powershell
Invoke-Ch018Kubectl -n ch018 rollout history deployment/web
Invoke-Ch018Kubectl -n ch018 get replicasets -l app=web -o wide
Invoke-Ch018Kubectl -n ch018 rollout history deployment/web --revision=$goodRevision
$now = Get-Ch018Deployment
$target = @(Get-Ch018Sets | Where-Object { $_.metadata.annotations.$revisionKey -eq "$goodRevision" })
if ($now.metadata.uid -ne $deploymentUid -or $now.spec.paused -or
    $now.spec.template.spec.containers[0].readinessProbe.httpGet.path -ne '/does-not-exist' -or
    $target.Count -ne 1 -or $target[0].metadata.uid -ne $goodSets[0].metadata.uid -or
    $target[0].spec.template.spec.containers[0].readinessProbe.httpGet.path -ne '/') { throw 'Reassess rollback target' }
```

### Step D2 — Roll back the bad template

```powershell
Invoke-Ch018Kubectl -n ch018 rollout undo deployment/web --to-revision=$goodRevision
Invoke-Ch018Kubectl -n ch018 rollout status deployment/web --timeout=180s
$restored = Get-Ch018Deployment
if (!$deploymentUid -or $restored.metadata.uid -cne $deploymentUid -or
    $restored.status.observedGeneration -ne $restored.metadata.generation -or
    $restored.spec.replicas -ne 3 -or $restored.status.updatedReplicas -ne 3 -or
    $restored.spec.template.spec.containers[0].image -cne $target[0].spec.template.spec.containers[0].image -or
    $restored.spec.template.spec.containers[0].readinessProbe.httpGet.path -ne '/' -or
    $restored.spec.template.metadata.annotations.'training.example.com/revision' -ne 'v2' -or
    $restored.status.availableReplicas -ne 3) { throw 'Review restored template and availability' }
$recoveredPods = @(Wait-Ch018Web)
Invoke-Ch018Kubectl -n ch018 rollout history deployment/web
```

**Expected:** the prior healthy Pod template returns, three replicas become Available, and Service endpoints are ready at the recovery check. Undo can reuse a retained ReplicaSet and assign a newer revision number. Compare the template and image IDs before concluding recovery.

**Production lesson:** Confirm error rate, latency, request success, and dependencies after rollback. A successful rollout status is only one recovery signal. Check custom Deployment annotations too. When undoing a rollout, kubectl can restore annotations from the target ReplicaSet.

## 13. Lab E — Pause, stage, resume and inspect rollout

### Step E1 — Pause and stage a change

```powershell
Invoke-Ch018Kubectl -n ch018 rollout pause deployment/web
'{"spec":{"template":{"metadata":{"annotations":{"training.example.com/change":"paused-stage"}}}}}' | Set-Content -ErrorAction Stop -Encoding ascii .\stage.json
Invoke-Ch018Kubectl -n ch018 patch deployment web --type=merge --patch-file .\stage.json
$staged = Get-Ch018Deployment
Invoke-Ch018Kubectl -n ch018 wait "--for=jsonpath={.status.observedGeneration}=$($staged.metadata.generation)" deployment/web --timeout=90s
$premature = @(Get-Ch018Sets | Where-Object { $_.spec.template.metadata.annotations.'training.example.com/change' -eq 'paused-stage' })
if (!$staged.spec.paused -or $staged.spec.template.metadata.annotations.'training.example.com/change' -ne 'paused-stage' -or
    $premature.Count -ne 0) { throw 'Check pause and staged template' }
Invoke-Ch018Kubectl -n ch018 rollout history deployment/web
```

**Expected:** Deployment is paused; the staged Pod template change does not proceed as a normal rollout while paused.

### Step E2 — Resume

```powershell
Invoke-Ch018Kubectl -n ch018 rollout resume deployment/web
Invoke-Ch018Kubectl -n ch018 rollout status deployment/web --timeout=180s
Invoke-Ch018Kubectl -n ch018 rollout history deployment/web
$resumed = Get-Ch018Deployment
$active = @(Get-Ch018Sets | Where-Object { $_.spec.replicas -gt 0 })
if ($resumed.spec.paused -or $active.Count -ne 1 -or
    $active[0].spec.template.metadata.annotations.'training.example.com/change' -ne 'paused-stage') { throw 'Check resumed ReplicaSet' }
$resumedPods = @(Wait-Ch018Web)
```

**Expected:** rollout resumes and reaches Available state. Never leave a production Deployment paused unintentionally.

## 14. Lab F — Scale and inspect capacity behavior

```powershell
foreach ($count in 4,3) {
    $priorCount = if ($count -eq 4) { 3 } else { 4 }
    Invoke-Ch018Kubectl -n ch018 scale deployment/web --current-replicas=$priorCount --replicas=$count
    Invoke-Ch018Kubectl -n ch018 rollout status deployment/web --timeout=180s
    $scaledPods = @(Wait-Ch018Web -Count $count)
    $scaled = Get-Ch018Deployment
    $scaled.status | Format-List replicas,readyReplicas,availableReplicas
    if ($scaled.metadata.uid -cne $deploymentUid -or $scaled.status.observedGeneration -ne $scaled.metadata.generation -or
        $scaled.spec.replicas -ne $count -or $scaled.status.readyReplicas -ne $count -or
        $scaled.status.availableReplicas -ne $count -or
        $scaled.metadata.annotations.$revisionKey -ne $resumed.metadata.annotations.$revisionKey) {
        throw 'Inspect scaling and revision history'
    }
}
```

**Expected:** desired replica count changes from three to four and back to three. `kubectl rollout status` checks rollout status; separately verify the desired and ready replica counts when evaluating a scale operation.

If HPA manages replicas in production, avoid fighting it with repeated manual scaling. Investigate autoscaler target and metric behavior first.

## 15. Lab G — Recreate strategy and downtime tradeoff

Use a separate Deployment to avoid disrupting `web`.

```powershell
@'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: recreate-demo
  namespace: ch018
spec:
  replicas: 1
  strategy:
    type: Recreate
  selector:
    matchLabels:
      app: recreate-demo
  template:
    metadata:
      labels:
        app: recreate-demo
    spec:
      containers:
        - name: nginx
          image: nginx:stable
          resources:
            requests:
              cpu: 25m
              memory: 32Mi
            limits: {cpu: 250m, memory: 128Mi}
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\recreate.yaml

Invoke-Ch018Kubectl apply -f .\recreate.yaml
Invoke-Ch018Kubectl -n ch018 rollout status deployment/recreate-demo --timeout=180s
$oldDemo = Invoke-Ch018Kubectl -n ch018 get pods -l app=recreate-demo -o json | ConvertFrom-Json
$oldDemo.items.metadata | Format-Table name,uid,creationTimestamp
'{"spec":{"template":{"metadata":{"annotations":{"training.example.com/revision":"v2"}}}}}' | Set-Content -ErrorAction Stop -Encoding ascii .\v2.json
Invoke-Ch018Kubectl -n ch018 patch deployment recreate-demo --type=merge --patch-file .\v2.json
Invoke-Ch018Kubectl -n ch018 rollout status deployment/recreate-demo --timeout=180s
Invoke-Ch018Kubectl -n ch018 get replicasets -l app=recreate-demo
$newDemo = Invoke-Ch018Kubectl -n ch018 get pods -l app=recreate-demo -o json | ConvertFrom-Json
$newDemo.items.metadata | Format-Table name,uid,creationTimestamp
if ($oldDemo.items.Count -ne 1 -or $newDemo.items.Count -ne 1 -or
    $oldDemo.items[0].metadata.uid -eq $newDemo.items[0].metadata.uid -or
    $newDemo.items[0].metadata.annotations.'training.example.com/revision' -ne 'v2') { throw 'Check Recreate replacement' }
Invoke-Ch018Kubectl -n ch018 describe deployment recreate-demo
```

**Expected:** compare the scale-down and scale-up events and confirm the new Pod UID. The two snapshots alone cannot establish exact termination timing. Because this lab has no Service or continuous traffic generator for `recreate-demo`, **do not claim a measured downtime duration**. The strategy can introduce downtime by design.

## 16. Production troubleshooting matrix

| Symptom | First evidence | Likely issue |
|---|---|---|
| Deployment stuck progressing | `describe deployment`, conditions | Readiness, image, quota, scheduling |
| New Pods Pending | Pod events, requests, node allocatable | Insufficient surge capacity |
| New Pods ImagePullBackOff | Pod events, imagePullSecrets | Invalid tag, registry or credentials |
| New Pods CrashLoopBackOff | Previous logs, exit code | Startup/configuration failure |
| New Pods Running but not Ready | Probe events and EndpointSlices | Readiness failure |
| Rollout exceeds deadline | `Progressing=False`, reason | ProgressDeadlineExceeded |
| Rollback revision unavailable | ReplicaSet history | Pruned history or missing prior revision |
| Scale repeatedly overwritten | HPA events and status | Autoscaler ownership |
| Revisions grow unexpectedly | Pod template diffs | Frequent restart/annotation mutations |
| Availability drops unexpectedly | Node health, Pod events, topology | External failure outside rollout bounds |

### Incident evidence commands

```powershell
Invoke-Ch018Kubectl -n ch018 get deployment web --show-managed-fields -o yaml
Invoke-Ch018Kubectl -n ch018 rollout history deployment/web
Invoke-Ch018Kubectl -n ch018 get replicasets -l app=web -o wide
Invoke-Ch018Kubectl -n ch018 get pods -l app=web -o wide
Invoke-Ch018Kubectl -n ch018 get events --sort-by=.metadata.creationTimestamp
Invoke-Ch018Kubectl -n ch018 get endpointslices -l kubernetes.io/service-name=web
Invoke-Ch018Kubectl -n ch018 logs -l app=web -c nginx --prefix --tail=100 --timestamps
```

Capture cluster/context, namespace, Deployment UID, revision, ReplicaSet UIDs, Pod image/digest, readiness results, node assignments, rollout conditions, relevant logs and change timestamps. Redact secrets and customer data.

## 17. Production rollout and rollback runbook

### Pre-change

1. Confirm change ticket, target cluster, namespace, maintenance window and ownership.
2. Verify SLOs, current error rate, latency, capacity, quota and ready endpoints.
3. Review image digest, security scan, configuration and database compatibility.
4. Review `maxSurge`, `maxUnavailable`, readiness, startup and grace periods.
5. Confirm rollback revision or artifact availability, including external dependencies.
6. Run `kubectl diff` and server-side dry-run where supported.

### Execute

1. Apply the reviewed Deployment manifest through the approved delivery process.
2. Watch rollout conditions, ReplicaSet scaling, Pod scheduling, readiness and endpoints.
3. Monitor application request success, latency, errors and resource saturation.
4. Stop or roll back if guardrail thresholds are breached; do not wait blindly for deadline expiration.

### Recover

1. Capture current revision and evidence before changes.
2. Use `rollout undo` only when the previous template is known to be compatible.
3. Verify available replicas, ready endpoints and application SLO recovery.
4. Record residual risks and investigate root cause.

### Post-change

Confirm stable revision, desired replica count, no unexpected restarts, no stale paused Deployment, and sufficient capacity. Update incident/change records with exact commands and outcomes.

## 18. Common mistakes to avoid

- Treating a ReplicaSet as the primary configuration interface for a Deployment-managed workload.
- Assuming `Running` means Ready or that rollout status proves business-level availability.
- Using `maxUnavailable: 0` without surge headroom.
- Expecting `progressDeadlineSeconds` to trigger automatic rollback.
- Assuming a PDB prevents all rolling-update disruption.
- Rolling back a Pod template while ignoring irreversible schema or data changes.
- Using mutable tags without traceable image digests.
- Making simultaneous manual and GitOps changes without field ownership discipline.
- Leaving Deployments paused after emergency changes.

## 19. Cleanup and rollback

Save the evidence before cleanup. Verify the local engine, node and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch018)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne 'k8s-admin-ch018-control-plane') {
    throw 'Unexpected cluster membership'
}
Invoke-Ch018Kubectl get nodes
$currentUid = Invoke-Ch018Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
Invoke-Ch018Kubectl get pods -A
```

Proceed only when the entire cluster belongs to this exercise. Deletion removes all cluster-local workloads.

```powershell
if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT -or $env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker') { throw 'Check the lab provider' }
$plane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch018-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $plane -cne $originalControlPlane) { throw 'Original control plane not confirmed' }
foreach ($name in @('ch018')) {
    $currentId = Invoke-Ch018Kubectl get namespace $name -o jsonpath='{.metadata.uid}'
    if (!$namespaceIds[$name] -or $currentId -cne $namespaceIds[$name]) { throw 'Namespace changed. Stop cleanup.' }
}
Invoke-Ch018Kubectl delete namespace ch018 --timeout=180s
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch018-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch018 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch018') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 20. Acceptance checklist

- [ ] Created disposable kind cluster and verified context.
- [ ] Deployed three-replica RollingUpdate Deployment and Service.
- [ ] Traced Deployment → ReplicaSet → Pod owner references.
- [ ] Observed revision history and successful new ReplicaSet rollout.
- [ ] Reproduced bad-readiness rollout and recorded conditions/events.
- [ ] Verified healthy old endpoints were retained during the stalled rollout.
- [ ] Rolled back and confirmed three Available replicas.
- [ ] Paused, staged and resumed a Deployment rollout.
- [ ] Scaled replicas up and down and inspected counts.
- [ ] Exercised Recreate strategy in a separate Deployment.
- [ ] Captured sanitized evidence and operational conclusions.
- [ ] Cleaned up all disposable resources.

## 21. Knowledge check

1. How do Deployments, ReplicaSets and Pods divide responsibilities?
2. What triggers creation of a new Deployment revision?
3. How are percentage maxSurge and maxUnavailable values rounded?
4. Why can a zero-unavailable rollout stall?
5. Does progressDeadlineSeconds automatically roll back a Deployment?
6. Why can healthy old endpoints remain during a bad readiness rollout?
7. What is the difference between Recreate and RollingUpdate?
8. What does rollout undo restore, and what does it not restore?
9. Why might manual scaling conflict with an HPA?
10. What evidence and SLOs should be verified after a rollback?

### Answer key

1. The Deployment sets the rollout plan and ReplicaSet targets. Each ReplicaSet maintains its Pods. The kubelet runs the containers on their assigned node.
2. A changed Pod template triggers a rollout when reconciliation is active. Scaling alone leaves the revision unchanged. Returning to a previous template can reuse its ReplicaSet.
3. Round surge up and unavailability down. For three replicas at 25% each, this allows one extra and zero planned unavailable replicas.
4. If no new Pod can become available, the controller cannot safely retire an old replica. Check creation, scheduling and readiness in that order.
5. No. The controller reports a failed progress condition and keeps retrying. Separate automation may intervene.
6. The stable Service selector still matches the old Ready Pods. The new Pod may appear in an EndpointSlice with readiness false.
7. RollingUpdate permits overlap. Recreate removes the old version first during a template update and can interrupt service.
8. Undo restores a retained Pod template. It leaves replica count, external configuration contents, schema and stored data unchanged.
9. The autoscaler adjusts the same desired replica count from its metrics. A manual change can be short-lived.
10. Compare the template and resolved image IDs with the healthy release, then check availability, endpoint UIDs, request success, tail latency, error rate and dependency health.

## 22. Status and next chapter

### Primary references

- [Deployment strategies, revisions and conditions](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [ReplicaSet ownership](https://kubernetes.io/docs/concepts/workloads/controllers/replicaset/)
- [EndpointSlice conditions](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Rollout undo](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_rollout/kubectl_rollout_undo/)
- [Rollout status](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_rollout/kubectl_rollout_status/)
- [API dry runs](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [Disruptions and budgets](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Field ownership](https://kubernetes.io/docs/reference/using-api/server-side-apply/)
- [Horizontal Pod autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)

### Validation status

**Draft.** Record actual results for Labs A–G, including the healthy revision, failing probe event, progress condition and recovery evidence. Runtime acceptance remains pending.

---

[← Previous · 017](017-init-containers-sidecars-and-probes.md) · [Chapter index](../README.md) · [Next · Chapter 019 — StatefulSets, DaemonSets, Jobs and CronJobs →](019-statefulsets-daemonsets-jobs-and-cronjobs.md)
