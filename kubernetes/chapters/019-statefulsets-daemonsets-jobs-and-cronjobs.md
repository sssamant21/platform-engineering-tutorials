# Chapter 019 — StatefulSets, DaemonSets, Jobs and CronJobs

**Track:** Kubernetes Administration | **Part 04:** Pods and Workload Controllers | **Level:** Intermediate–Advanced | **Status:** Draft — first content review complete, hands-on validation pending

## 1. Learning objectives

By completing this chapter, you will be able to:

1. Choose between Deployments, StatefulSets, DaemonSets, Jobs, and CronJobs based on workload semantics.
2. Explain StatefulSet identity, ordered operations, stable storage claims, and headless Service discovery.
3. Diagnose DaemonSet node eligibility, scheduling constraints, and agent coverage.
4. Design bounded batch execution with Job completions, parallelism, backoff, and deadlines.
5. Configure CronJob scheduling, time zones, concurrency policy, history limits, and missed-run behavior.
6. Investigate common failure modes without losing persistent data or duplicating non-idempotent work.
7. Complete disposable kind labs with operational evidence, cleanup, and acceptance criteria.

## 2. Workload controller decision guide

| Controller | Desired behavior | Common use cases | Key risk |
|---|---|---|---|
| Deployment | Replaceable replicas, rolling updates | Web/API services | Assumes replicas are interchangeable |
| StatefulSet | Stable Pod identity, ordered rollout, stable PVCs | Databases, brokers, clustered systems | Persistent data and quorum implications |
| DaemonSet | Pod on each eligible node | Logging, metrics, CNI/CSI agents | Node coverage gaps and privileged agents |
| Job | Run finite work to completion | Migrations, exports, batch processing | Duplicate execution or partial completion |
| CronJob | Create Jobs on a schedule | Periodic maintenance, backups | Overlap, missed runs, timezone errors |

**Operational principle:** The controller ensures Kubernetes execution semantics, not application correctness. StatefulSet does not automatically provide database replication, backup, leader election, or failover. CronJob does not provide exactly-once execution.

## 3. StatefulSet architecture

Suppose a StatefulSet named `database` uses a headless Service named `database` and a claim template named `data`. With the default starting ordinal, the mapping in namespace `ch019` is as follows.

| Pod | DNS name with the default cluster domain | PVC |
|---|---|---|
| database-0 | database-0.database.ch019.svc.cluster.local | data-database-0 |
| database-1 | database-1.database.ch019.svc.cluster.local | data-database-1 |
| database-2 | database-2.database.ch019.svc.cluster.local | data-database-2 |

A replacement gets a new UID and may get a different IP. Clients should rediscover peers by name and handle DNS caching. By default, unready Pods are withheld from these DNS records. Publishing unready addresses can aid peer discovery but exposes peers before they are ready to serve requests.

StatefulSet Pods have stable ordinal identities such as `database-0` and `database-1`. A headless Service (`clusterIP: None`) provides DNS records for stable discovery when the appropriate readiness and DNS conditions are met. A StatefulSet's `serviceName` identifies the governing Service.

### Key fields

- `replicas`: desired number of Pods.
- `selector` and `template`: workload identity and Pod specification.
- `serviceName`: governing Service name.
- `volumeClaimTemplates`: per-Pod persistent volume claims.
- `podManagementPolicy: OrderedReady|Parallel`: controls ordering for scaling operations; Parallel relaxes creation and scale-down order. For updates, check the strategy and feature gates separately.
- `updateStrategy: RollingUpdate|OnDelete`: the two strategies used for comparison here. The v1.38 documentation also describes the beta `Recreate` strategy. Check server support and the `StatefulSetRecreateStrategy` gate before considering it. It terminates all old Pods before rebuilding according to the Pod management policy, so expect downtime.
- `persistentVolumeClaimRetentionPolicy`: configures PVC retention/deletion behavior for scale-down and StatefulSet deletion on supported clusters.

### Which policy controls data loss?

A claim template yields a claim named `<template>-<statefulset>-<ordinal>`. StatefulSet `whenScaled` and `whenDeleted` both default to `Retain`. Those settings govern claim removal on scale-down and StatefulSet deletion. Deleting the namespace can still delete those claims. Once a PVC is deleted, the bound PV's reclaim policy determines whether storage is retained for manual recovery or scheduled for deletion.

`ReadWriteOnce` allows read-write mounting on one node, potentially by several Pods there. For single-Pod access, check CSI support for `ReadWriteOncePod`. Database fencing and backup recovery still need application-specific safeguards.

### StatefulSet operational hazards

- Scaling down does not imply safe data removal or cluster rebalancing.
- Deleting a Pod does not delete its PVC by default.
- PVC retention policy may be configured to delete PVCs; verify the actual policy and owner references before scaling or deleting.
- An unhealthy Pod can block an ordered rollout.
- A forced Pod deletion on an unreachable node can create split-brain risks if the original process still accesses storage.
- Stable identity is not equivalent to highly available storage or application-level quorum.

For PostgreSQL, MongoDB, Kafka, and Elasticsearch, follow operator-specific procedures for membership changes and failover.

## 4. StatefulSet rollout and failure recovery

With the default OrderedReady management, Pods are created in ordinal order, and each preceding Pod must become Ready before the next is started. Rolling updates generally proceed from the highest ordinal toward the lowest.

An important recovery trap: when a StatefulSet RollingUpdate becomes stuck because a new template never becomes Ready, reverting the template alone may not be sufficient. Depending on the failure state, you may need to manually delete Pods created with the bad template **after** restoring the known-good template, following the documented StatefulSet forced rollback process. Do not force-delete stateful production Pods without quorum and storage safety checks.

For example, if ordinal 2 is stuck, first verify the restored template and the affected Pod's controller revision. Confirm leader placement, healthy quorum, replication lag and exclusive storage access. Use the operator's recovery procedure. The term “forced rollback” in the documentation does not require a zero-grace force deletion.

## 5. DaemonSet architecture and placement

A DaemonSet ensures a Pod runs on each **eligible** node. Eligibility depends on selectors, affinity, taints/tolerations, and controller/scheduler behavior. It is not a guarantee that every cluster node always has a Ready DaemonSet Pod.

Consider three nodes, two of which match the agent's Linux selector and have no blocking taints. A desired count of two with one Ready indicates a coverage gap on an eligible node. A desired count of two with both Ready can still leave the third node unmonitored. Compare the selected population with the intended monitoring inventory.

Common DaemonSets include log forwarders, metrics collectors, node security agents, and networking/storage plugins. Agents may need host mounts or privileges; use least privilege and review their security posture carefully.

### Important status fields

- `desiredNumberScheduled`: eligible nodes where a Pod should run.
- `currentNumberScheduled`: eligible nodes with at least one DaemonSet Pod scheduled.
- `numberReady`: nodes with Ready DaemonSet Pods.
- `numberAvailable`: nodes with Available DaemonSet Pods.
- `numberMisscheduled`: nodes running DaemonSet Pods that should not run them.

Node taints and DaemonSet tolerations matter during maintenance. Drain normally stops when it encounters DaemonSet Pods. `--ignore-daemonsets` lets drain proceed while leaving them in place. DaemonSet Pods automatically tolerate certain taints, including unschedulable nodes.

## 6. Job architecture and execution guarantees

A Job manages one or more Pods until the specified completion criteria are met. Sections 6 and 7 are reading examples. Run the scoped manifests beginning in Lab A.

```yaml
apiVersion: batch/v1
kind: Job
metadata:
  name: sample
spec:
  completions: 3
  parallelism: 2
  backoffLimit: 3
  activeDeadlineSeconds: 180
  ttlSecondsAfterFinished: 300
  template:
    spec:
      restartPolicy: Never
      containers:
        - name: worker
          image: busybox:1.36.1
          command: ["sh", "-c", "echo batch-task"]
```

- `completions`: successful Pod completions required for a non-indexed Job.
- `parallelism`: maximum desired concurrent active Pods.
- `backoffLimit`: retry budget. With `Never`, a failed task normally gets a replacement Pod. With `OnFailure`, container restarts inside Pods can also count toward the budget.
- `activeDeadlineSeconds`: bounds active time across retries and takes precedence over retries remaining. Put it at Job level to bound the whole run.
- `ttlSecondsAfterFinished`: requests cleanup of a completed/failed Job and dependents after TTL, when the TTL controller is active.
- `completionMode: Indexed`: assigns completion indexes for workloads that need stable per-task identities.

**Duplicate execution risk.** Even with `parallelism: 1` and `completions: 1`, duplicate Pod starts or overlapping execution can occur under failure conditions. Make external writes idempotent, use transaction keys or leases when appropriate, and do not assume exactly-once semantics.

## 7. CronJob scheduling and policy

A CronJob creates Jobs according to a cron schedule interpreted in the configured time zone.

```yaml
apiVersion: batch/v1
kind: CronJob
metadata:
  name: daily-report
spec:
  schedule: "0 2 * * *"
  timeZone: "Etc/UTC"
  concurrencyPolicy: Forbid
  startingDeadlineSeconds: 600
  successfulJobsHistoryLimit: 2
  failedJobsHistoryLimit: 2
  jobTemplate:
    spec:
      template:
        spec:
          restartPolicy: Never
          containers:
            - name: report
              image: busybox:1.36.1
              command: ["sh", "-c", "date; echo report"]
```

The example targets 02:00 UTC daily. A controller recovering at 02:07 could still start the missed run under its 600-second deadline. At 02:12 that run is too late. The deadline limits how late the controller can create the Job for that occurrence. It cannot guarantee when the Pod starts. Use a Job-level `activeDeadlineSeconds` to bound running time.

### Concurrency policies

| Policy | Behavior | Tradeoff |
|---|---|---|
| Allow | Overlapping Jobs allowed | Requires idempotency/concurrency safety |
| Forbid | Skip overlapping starts. A missed run may still start within its deadline | Can miss schedules |
| Replace | Replace the currently running Job with a new one | May interrupt work; external effects may persist |

These policies apply to Jobs created by the **same CronJob**; they do not coordinate different CronJobs or external systems.

### Scheduling details

- `timeZone` uses an IANA time-zone name; `Etc/UTC` is predictable for labs.
- `startingDeadlineSeconds` bounds how late a missed schedule may be started.
- `suspend: true` prevents future schedules while suspended; it does not stop already running Jobs.
- History limits control retained completed/failed Jobs, not necessarily all data they created.
- The controller checks roughly every ten seconds. Deadlines below ten seconds can miss runs. Resuming can trigger eligible missed runs immediately. With more than 100 missed schedules in the lookback window, the controller records a `TooManyMissedTimes` warning and still considers the most recent missed schedule. Earlier runs are not replayed. The start deadline, suspension and concurrency policy can still prevent a launch.
- Daylight-saving time and missed schedule behavior require explicit production testing.
- Backups and migrations must not rely solely on CronJob scheduling as a correctness guarantee.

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
if ($LASTEXITCODE -ne 0 -or $existing -contains 'k8s-admin-ch019') { throw 'Inspect existing clusters' }
$folder = New-Item -ItemType Directory -Path .\k8s-ch019 -ErrorAction Stop
Set-Location -LiteralPath $folder.FullName -ErrorAction Stop
$labConfig = Join-Path $folder.FullName 'kind.kubeconfig'
kind create cluster --name k8s-admin-ch019 --kubeconfig $labConfig --wait 180s
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind creation errors' }
$originalControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch019-control-plane
if ($LASTEXITCODE -ne 0 -or $originalControlPlane -cnotmatch '^[0-9a-f]{64}$') { throw 'Cannot identify the lab control plane' }
function Invoke-Ch019Kubectl {
    if (!(Test-Path -LiteralPath $labConfig -PathType Leaf)) { throw 'Missing lab configuration' }
    & kubectl --kubeconfig $labConfig --context kind-k8s-admin-ch019 @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect kubectl output before continuing' }
}
kubectl --kubeconfig $labConfig config current-context
Invoke-Ch019Kubectl wait --for=condition=Ready node/k8s-admin-ch019-control-plane --timeout=180s
Invoke-Ch019Kubectl get nodes -o wide
Invoke-Ch019Kubectl version
$clusterUid = Invoke-Ch019Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid) { throw 'Missing cluster identity' }
```

Verify the context is `kind-k8s-admin-ch019` and the only node is the expected Ready control-plane node.

Record the server and kubelet versions. Record resolved image IDs as tags such as `nginx:stable` may change. Stop on an unexpected registry, context or admission error. Use approved digests for repeatable deployments.

Use Kubernetes v1.32 or newer for the scheduled timestamp check in Lab F. Lab B requires a disposable local storage provisioner. Keep the same PowerShell session for cleanup.

```powershell
Invoke-Ch019Kubectl get storageclasses
$claimUid = $null
$pvName = $null
```

## 9. Lab A — StatefulSet identity and headless Service

This first lab uses `emptyDir` to demonstrate identity without relying on storage provisioning. **emptyDir is ephemeral and not persistent storage.**

### Step A1 — Create namespace, headless Service and StatefulSet

```powershell
@'
apiVersion: v1
kind: Namespace
metadata:
  name: ch019
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\namespace.yaml
Invoke-Ch019Kubectl create -f .\namespace.yaml
Invoke-Ch019Kubectl wait --for=jsonpath='{.status.phase}'=Active namespace/ch019 --timeout=60s
$nsUid = Invoke-Ch019Kubectl get namespace ch019 -o jsonpath='{.metadata.uid}'
if (!$nsUid) { throw 'Missing namespace identity' }

@'
apiVersion: v1
kind: Pod
metadata: {name: client, namespace: ch019}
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
apiVersion: v1
kind: Service
metadata:
  name: identity
  namespace: ch019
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
  namespace: ch019
spec:
  serviceName: identity
  replicas: 2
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

Invoke-Ch019Kubectl apply --dry-run=server -f .\stateful-identity.yaml
Invoke-Ch019Kubectl apply -f .\stateful-identity.yaml
Invoke-Ch019Kubectl -n ch019 rollout status statefulset/identity --timeout=180s
Invoke-Ch019Kubectl -n ch019 get pods -l app=identity -o wide
Invoke-Ch019Kubectl -n ch019 get service identity -o yaml
```

**Expected:** `identity-0` and `identity-1` are Ready, with stable ordinal names.

### Step A2 — Inspect DNS and ownership

```powershell
Invoke-Ch019Kubectl -n ch019 wait --for=condition=Ready pod/client --timeout=180s
$setUid = Invoke-Ch019Kubectl -n ch019 get statefulset identity -o jsonpath='{.metadata.uid}'
foreach ($name in 'identity-0','identity-1') {
    $pod = Invoke-Ch019Kubectl -n ch019 get pod $name -o json | ConvertFrom-Json
    $owner = $pod.metadata.ownerReferences | Where-Object controller
    if (!$setUid -or $owner.kind -ne 'StatefulSet' -or $owner.uid -ne $setUid) { throw 'Check controlling UID' }
    $pod.status.podIPs | Format-Table ip
    Invoke-Ch019Kubectl -n ch019 exec client '--' nslookup "$name.identity.ch019.svc.cluster.local."
    Invoke-Ch019Kubectl -n ch019 exec client '--' wget -T 5 -t 1 -qO- "http://$name.identity.ch019.svc.cluster.local/"
}
Invoke-Ch019Kubectl -n ch019 get endpointslices -l kubernetes.io/service-name=identity -o yaml
```

**Expected:** both Pods are owned by StatefulSet `identity`; compare each DNS answer with its Pod IPs and EndpointSlice target. Expect an NGINX response from each name. If lookup fails, check readiness, the cluster domain and negative DNS caching before retrying.

### Step A3 — Delete a Pod and observe stable name, new UID

```powershell
function Replace-Ch019Pod {
    param([ValidateSet('identity-1','persistent-0')][string]$Name)
    $old = Invoke-Ch019Kubectl -n ch019 get pod $Name -o json | ConvertFrom-Json
    $controller = $old.metadata.ownerReferences | Where-Object controller
    $expectedSet = $Name -replace '-[0-9]+$', ''
    $expectedUid = Invoke-Ch019Kubectl -n ch019 get statefulset $expectedSet -o jsonpath='{.metadata.uid}'
    if (!$expectedUid -or $controller.kind -ne 'StatefulSet' -or $controller.name -ne $expectedSet -or
        $controller.uid -ne $expectedUid -or !$old.metadata.uid -or $old.metadata.deletionTimestamp) {
        throw 'Verify the original Pod and current StatefulSet before deletion'
    }
    Invoke-Ch019Kubectl -n ch019 delete pod $Name --timeout=120s
    $deadline = (Get-Date).AddSeconds(180)
    do {
        $new = Invoke-Ch019Kubectl -n ch019 get pod $Name --ignore-not-found -o json | ConvertFrom-Json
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
Invoke-Ch019Kubectl -n ch019 exec identity-1 '--' touch /scratch/before
Invoke-Ch019Kubectl -n ch019 exec identity-1 '--' test -f /scratch/before
Replace-Ch019Pod -Name identity-1
Invoke-Ch019Kubectl -n ch019 exec identity-1 '--' sh -c 'test -d /scratch && test ! -e /scratch/before'
```

**Expected:** name remains `identity-1`, UID changes. The scratch directory exists but its marker is gone.

## 10. Lab B — StatefulSet persistent volume claims

**Compatibility gate:** Run only when a working default StorageClass/provisioner exists. If no default StorageClass exists, mark this lab **Blocked** and do not guess a provider-specific storage class.

Inspect the default class, provisioner, binding mode and reclaim policy. Use only the disposable kind cluster's local storage. Skip B if the default is ambiguous or points to external storage. With WaitForFirstConsumer, binding can wait for Pod placement.

```powershell
Invoke-Ch019Kubectl get storageclass -o yaml
```

### Step B1 — Create a PVC-backed StatefulSet

This BusyBox process only exercises storage. Its governing Service supplies identity. No HTTP server runs in this Pod.

```powershell
@'
apiVersion: v1
kind: Service
metadata:
  name: persistent
  namespace: ch019
spec:
  clusterIP: None
  selector:
    app: persistent
  ports:
    - name: http
      port: 80
---
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: persistent
  namespace: ch019
spec:
  serviceName: persistent
  replicas: 1
  selector:
    matchLabels:
      app: persistent
  template:
    metadata:
      labels:
        app: persistent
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
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\stateful-pvc.yaml

Invoke-Ch019Kubectl apply -f .\stateful-pvc.yaml
Invoke-Ch019Kubectl -n ch019 rollout status statefulset/persistent --timeout=180s
Invoke-Ch019Kubectl -n ch019 get pvc
$claim = Invoke-Ch019Kubectl -n ch019 get pvc data-persistent-0 -o json | ConvertFrom-Json
$claimUid = $claim.metadata.uid
$pvName = $claim.spec.volumeName
if (!$claimUid -or !$pvName -or $claim.status.phase -ne 'Bound') { throw 'Inspect claim events' }
Invoke-Ch019Kubectl get pv $pvName -o wide
```

**Expected:** PVC `data-persistent-0` is Bound and Pod `persistent-0` Ready.

### Step B2 — Write data, replace Pod, verify persistence

```powershell
$marker = [guid]::NewGuid().ToString()
Invoke-Ch019Kubectl -n ch019 exec persistent-0 '--' sh -c "echo $marker > /data/check.txt"
Replace-Ch019Pod -Name persistent-0
$after = Invoke-Ch019Kubectl -n ch019 get pvc data-persistent-0 -o json | ConvertFrom-Json
$readBack = Invoke-Ch019Kubectl -n ch019 exec persistent-0 '--' cat /data/check.txt
if (!$claimUid -or !$pvName -or $after.metadata.deletionTimestamp -or $after.status.phase -ne 'Bound' -or
    $after.metadata.uid -ne $claimUid -or $after.spec.volumeName -ne $pvName -or
    @($readBack).Count -ne 1 -or [string]$readBack -cne $marker) { throw 'Check claim identity, binding and file contents' }
Write-Output "Verified claim $claimUid on $pvName"
```

**Expected:** The unique marker survives Pod replacement because the PVC is reused. This does not prove storage availability after node loss or provide a backup.

### Step B3 — Inspect retention and cleanup deliberately

```powershell
Invoke-Ch019Kubectl -n ch019 get statefulset persistent -o yaml
Invoke-Ch019Kubectl -n ch019 get pvc data-persistent-0 -o yaml
```

**Safety:** Deleting a StatefulSet does not necessarily delete PVCs. The final cleanup section explicitly deletes the disposable PVC **only after** removing the StatefulSet and verifying the context.

## 11. Lab C — DaemonSet coverage and node eligibility

### Step C1 — Deploy a minimal agent

```powershell
@'
apiVersion: apps/v1
kind: DaemonSet
metadata:
  name: node-agent
  namespace: ch019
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
          command: ["sh", "-c", "while true; do echo agent-alive; sleep 30; done"]
          resources:
            requests:
              cpu: 10m
              memory: 16Mi
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\daemonset.yaml

Invoke-Ch019Kubectl apply -f .\daemonset.yaml
Invoke-Ch019Kubectl -n ch019 rollout status daemonset/node-agent --timeout=180s
$ds = Invoke-Ch019Kubectl -n ch019 get daemonset node-agent -o json | ConvertFrom-Json
$ds.status | Format-List desiredNumberScheduled,currentNumberScheduled,numberReady,numberAvailable,numberMisscheduled
if ($ds.status.desiredNumberScheduled -ne 1 -or $ds.status.currentNumberScheduled -ne 1 -or
    $ds.status.numberReady -ne 1 -or $ds.status.numberAvailable -ne 1 -or
    $ds.status.numberMisscheduled -ne 0) { throw 'Inspect node eligibility and coverage' }
Invoke-Ch019Kubectl -n ch019 get pods -l app=node-agent -o wide
```

**Expected:** agent Pods on eligible nodes. A one-node kind cluster generally has one eligible node, but check actual `DESIRED`, `CURRENT`, and `READY` counts.

### Step C2 — Inspect scheduling

```powershell
Invoke-Ch019Kubectl -n ch019 describe daemonset node-agent
Invoke-Ch019Kubectl get nodes --show-labels
Invoke-Ch019Kubectl -n ch019 logs daemonset/node-agent --tail=20
```

**Expected:** logs show `agent-alive`; desired coverage matches eligible node count. Do not infer full cluster coverage from a one-node lab.

## 12. Lab D — Job completions, parallelism and TTL

### Step D1 — Run a bounded Job

```powershell
@'
apiVersion: batch/v1
kind: Job
metadata:
  name: batch-demo
  namespace: ch019
spec:
  completions: 3
  parallelism: 2
  backoffLimit: 2
  activeDeadlineSeconds: 180
  ttlSecondsAfterFinished: 600
  template:
    spec:
      restartPolicy: Never
      containers:
        - name: task
          image: busybox:1.36.1
          command: ["sh", "-c", "echo started; sleep 3; echo completed"]
          resources:
            requests:
              cpu: 10m
              memory: 16Mi
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\job.yaml

Invoke-Ch019Kubectl apply -f .\job.yaml
Invoke-Ch019Kubectl -n ch019 wait --for=condition=complete job/batch-demo --timeout=240s
Invoke-Ch019Kubectl -n ch019 get job batch-demo
Invoke-Ch019Kubectl -n ch019 get pods -l batch.kubernetes.io/job-name=batch-demo
function Get-Ch019Attempts {
    param([string]$JobName)
    $job = Invoke-Ch019Kubectl -n ch019 get job $JobName -o json | ConvertFrom-Json
    $pods = Invoke-Ch019Kubectl -n ch019 get pods -l "batch.kubernetes.io/job-name=$JobName" -o json | ConvertFrom-Json
    foreach ($pod in $pods.items) {
        $owner = $pod.metadata.ownerReferences | Where-Object controller
        if (!$job.metadata.uid -or $owner.kind -ne 'Job' -or $owner.uid -ne $job.metadata.uid) { throw 'Check Job UID' }
        $end = ($pod.status.containerStatuses | Where-Object name -eq task).state.terminated
        $lines = Invoke-Ch019Kubectl -n ch019 logs $pod.metadata.name -c task
        [pscustomobject]@{Pod=$pod.metadata.name; Phase=$pod.status.phase; ExitCode=$end.exitCode;
            Started=$end.startedAt; Finished=$end.finishedAt; Output=($lines -join ' ')}
    }
}
$attempts = @(Get-Ch019Attempts batch-demo)
$attempts | Format-Table -AutoSize
$successes = @($attempts | Where-Object { $_.Phase -eq 'Succeeded' -and $_.ExitCode -eq 0 -and $_.Output -match 'completed' })
if ($successes.Count -ne 3) { throw 'Review individual completions' }
```

**Expected:** Job completes 3/3. Compare start and finish times for overlap. Parallelism two permits two concurrent tasks but cannot guarantee simultaneous execution. Capture evidence before TTL cleanup.

### Step D2 — Inspect status

```powershell
Invoke-Ch019Kubectl -n ch019 get job batch-demo -o jsonpath='{.status.succeeded}'
Invoke-Ch019Kubectl -n ch019 describe job batch-demo
```

**Expected:** succeeded count is 3. TTL cleanup may remove the Job later; do not depend on it for immediate lab cleanup.

## 13. Lab E — Job failure and controlled retry

```powershell
@'
apiVersion: batch/v1
kind: Job
metadata:
  name: failed-batch
  namespace: ch019
spec:
  backoffLimit: 1
  activeDeadlineSeconds: 90
  template:
    spec:
      restartPolicy: Never
      containers:
        - name: task
          image: busybox:1.36.1
          command: ["sh", "-c", "echo intentional-failure; exit 2"]
          resources:
            requests:
              cpu: 10m
              memory: 16Mi
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\job-failure.yaml

Invoke-Ch019Kubectl apply -f .\job-failure.yaml
Invoke-Ch019Kubectl -n ch019 wait --for=condition=Failed job/failed-batch --timeout=150s
$failed = Invoke-Ch019Kubectl -n ch019 get job failed-batch -o json | ConvertFrom-Json
$condition = $failed.status.conditions | Where-Object { $_.type -eq 'Failed' -and $_.status -eq 'True' }
$failures = @(Get-Ch019Attempts failed-batch)
$failures | Format-Table -AutoSize
if ($condition.reason -ne 'BackoffLimitExceeded' -or $failures.Count -lt 2 -or
    ($failures | Where-Object { $_.ExitCode -ne 2 -or $_.Output -notmatch 'intentional-failure' })) {
    throw 'Check deadline, image and actual failure reason'
}
Invoke-Ch019Kubectl -n ch019 describe job failed-batch
Invoke-Ch019Kubectl -n ch019 get pods -l batch.kubernetes.io/job-name=failed-batch
```

**Expected:** With `Never` and `backoffLimit: 1`, expect an initial failure and one retry in this controlled case. A deadline failure or registry error does not demonstrate retry exhaustion.

**Recovery pattern:** Correct the Job template and create a **new** Job with a new name; do not assume a failed Job's Pod template is mutable. Ensure external writes are safe to retry before rerunning real batch work.

## 14. Lab F — CronJob schedule, history and manual trigger

### Step F1 — Create a safe UTC CronJob

```powershell
@'
apiVersion: batch/v1
kind: CronJob
metadata:
  name: periodic-report
  namespace: ch019
spec:
  schedule: "*/5 * * * *"
  timeZone: "Etc/UTC"
  concurrencyPolicy: Forbid
  startingDeadlineSeconds: 120
  successfulJobsHistoryLimit: 2
  failedJobsHistoryLimit: 2
  jobTemplate:
    spec:
      backoffLimit: 1
      activeDeadlineSeconds: 120
      template:
        spec:
          restartPolicy: Never
          containers:
            - name: report
              image: busybox:1.36.1
              command: ["sh", "-c", "date -u; echo periodic-report"]
              resources:
                requests:
                  cpu: 10m
                  memory: 16Mi
'@ | Set-Content -ErrorAction Stop -Encoding ascii .\cronjob.yaml

Invoke-Ch019Kubectl apply -f .\cronjob.yaml
Invoke-Ch019Kubectl -n ch019 get cronjob periodic-report
Invoke-Ch019Kubectl -n ch019 describe cronjob periodic-report
```

**Expected:** the CronJob is active. Observe a controller-created Job before the manual test. Allow time for the next five-minute boundary. On v1.32+ check the original scheduled timestamp and the owner UID together.

```powershell
$cron = Invoke-Ch019Kubectl -n ch019 get cronjob periodic-report -o json | ConvertFrom-Json
$stampKey = 'batch.kubernetes.io/cronjob-scheduled-timestamp'
$deadline = (Get-Date).AddSeconds(450)
do {
    $jobs = Invoke-Ch019Kubectl -n ch019 get jobs -o json | ConvertFrom-Json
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
Invoke-Ch019Kubectl -n ch019 wait --for=condition=Complete "job/$run" --timeout=180s
$finished = Invoke-Ch019Kubectl -n ch019 get job $run -o json | ConvertFrom-Json -ErrorAction Stop
if (!$occurrence.metadata.uid -or $finished.metadata.uid -cne $occurrence.metadata.uid) { throw 'Scheduled Job changed' }
$reportLines = Invoke-Ch019Kubectl -n ch019 logs "job/$run"
$reportLines
if ($reportLines -notcontains 'periodic-report') { throw 'Check report output' }
```

For these unannotated Job templates, kubectl 1.37 adds `cronjob.kubernetes.io/instantiate: manual` and a CronJob controller reference to a manual Job. The owner alone cannot establish a scheduled run. Compare the controller timestamp, manual annotation and Job UIDs. Reassess this test for other clients or templates that supply either annotation.

The timestamp records the intended trigger. Job creation and Pod startup can occur later. This check can detect duplicates only among Jobs still present in the same sample. Use an idempotent task and durable execution records for production.

Compare the scheduled UTC time with the five-minute cadence and inspect the report output. One trigger demonstrates scheduling only for that occurrence. It does not test overlap prevention or history pruning.

### Step F2 — Trigger a Job manually

```powershell
Invoke-Ch019Kubectl -n ch019 create job manual-report --from=cronjob/periodic-report
Invoke-Ch019Kubectl -n ch019 wait --for=condition=complete job/manual-report --timeout=180s
$manual = Invoke-Ch019Kubectl -n ch019 get job manual-report -o json | ConvertFrom-Json -ErrorAction Stop
if (!$manual.metadata.uid -or $manual.metadata.uid -ceq $occurrence.metadata.uid -or
    $manual.metadata.annotations.'cronjob.kubernetes.io/instantiate' -cne 'manual' -or
    $manual.metadata.annotations.$stampKey) { throw 'Inspect manual Job provenance and client version' }
$reportLines = Invoke-Ch019Kubectl -n ch019 logs job/manual-report
$reportLines
if ($reportLines -notcontains 'periodic-report') { throw 'Check report output' }
Invoke-Ch019Kubectl -n ch019 get jobs
```

**Expected:** manually created Job completes and prints UTC time and `periodic-report`. A manual Job does **not** validate the CronJob controller's scheduled trigger or concurrency policy.

### Step F3 — Suspend future schedules

```powershell
'{"spec":{"suspend":true}}' | Set-Content -ErrorAction Stop -Encoding ascii .\suspend.json
Invoke-Ch019Kubectl -n ch019 patch cronjob periodic-report --type=merge --patch-file .\suspend.json
Invoke-Ch019Kubectl -n ch019 wait --for=jsonpath='{.spec.suspend}'=true cronjob/periodic-report --timeout=30s
Invoke-Ch019Kubectl -n ch019 get cronjob periodic-report
```

**Expected:** `SUSPEND=True`; already running Jobs are not automatically stopped.

## 15. Production troubleshooting matrix

| Symptom | Evidence | Likely cause |
|---|---|---|
| StatefulSet Pod Pending | PVC, events, node and volume constraints | Storage provisioner, attachment, scheduling |
| StatefulSet rollout stuck | Pod readiness, ControllerRevision, status | Bad template, ordered update blockage |
| Stable Pod name but data missing | PVC UID, mounts, retention policy | Wrong volume or ephemeral storage |
| DaemonSet DESIRED less than node count | Node selectors, affinity, taints | Ineligible nodes |
| DaemonSet Pods unready | Agent logs, host dependencies | Runtime/permissions/configuration |
| Job stays Active | Pod logs, deadlines, external service | Hung process or dependency |
| Job fails repeatedly | Failed Pod logs, exit codes | Application error or retry policy |
| Job duplicates external writes | Retries, logs, transaction IDs | Non-idempotent execution |
| CronJob not running | schedule, suspend, deadline, controller events | Missed schedule or configuration |
| CronJobs overlap | concurrency policy, active Jobs | Allow policy or separate CronJobs |
| Backup Job reports success but restore fails | Artifact checks, restore test | Missing validation of backup integrity |

## 16. SRE/DBRE operational runbooks

### StatefulSet scale or restart

1. Confirm workload owner/operator, cluster membership, quorum, backup state, and data replication health.
2. Inspect StatefulSet strategy, ordinal identities, PVC names, VolumeAttachments, and readiness.
3. Verify maintenance window and application-level failover procedure.
4. Change one thing at a time; watch membership and storage recovery.
5. Never force-delete a database Pod solely to clear `Terminating`.
6. Validate application consistency, lag, and read/write service after recovery.

### DaemonSet coverage incident

1. Compare eligible nodes with `desiredNumberScheduled` and `numberReady`.
2. Check node labels, taints, tolerations, affinity, resource pressure and admission.
3. Inspect failing agent logs and host dependencies.
4. Restore the agent or scheduling policy through reviewed manifests.
5. Confirm per-node coverage and telemetry ingestion, not only Pod status.

### Job/CronJob missed or duplicate execution

1. Capture CronJob schedule, timezone, suspend flag, lastScheduleTime and Jobs.
2. Inspect concurrency policy, deadlines, Job failures, and controller events.
3. Determine whether external side effects occurred before retry.
4. Re-run only with idempotency or explicit business approval.
5. Verify final output, not merely Job completion.
6. Document whether missed scheduled work must be backfilled.

## 17. Production best practices

- Use StatefulSets only when stable identity/storage semantics are needed; prefer a proven operator for complex databases.
- Verify PVC retention, backup, restore, storage topology and recovery before stateful changes.
- Keep DaemonSet agents minimal, least-privileged, and observable.
- Use resource requests/limits and node eligibility rules for critical agents.
- Bound Jobs with deadlines and retry limits appropriate to the business task.
- Design idempotent Job execution and unique external transaction identifiers.
- Use explicit CronJob time zones, overlap policies and history limits.
- Alert on missed schedules, failed Jobs, overdue work and absent DaemonSet coverage.
- Test restores for backup CronJobs; a successful exit code is not proof of recoverability.
- Treat Kubernetes controller health as one signal among application-level correctness and SLOs.

## 18. Cleanup and rollback

Save the evidence before cleanup. Verify the local engine, node and original kube-system namespace UID.

```powershell
$current = docker context show
if ($LASTEXITCODE -ne 0 -or !$engine -or $current -ne $engine) { throw 'Docker context changed' }
$nodes = @(kind get nodes --name k8s-admin-ch019)
if ($LASTEXITCODE -ne 0 -or $nodes.Count -ne 1 -or $nodes[0] -ne 'k8s-admin-ch019-control-plane') {
    throw 'Unexpected cluster membership'
}
Invoke-Ch019Kubectl get nodes
$currentUid = Invoke-Ch019Kubectl get namespace kube-system -o jsonpath='{.metadata.uid}'
if (!$clusterUid -or $currentUid -ne $clusterUid) { throw 'Cluster identity changed' }
$currentNs = Invoke-Ch019Kubectl get namespace ch019 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentNs -ne $nsUid) { throw 'Namespace identity changed' }
Invoke-Ch019Kubectl get pods -A
Invoke-Ch019Kubectl -n ch019 get pvc
Invoke-Ch019Kubectl get pv
```

Proceed only when the entire cluster belongs to this exercise. Deleting a PVC can destroy the underlying data. Check the current PV reclaim policy. Retained storage may require separate recovery or disposal. If Lab B was skipped, no claim should exist. If it failed before recording the claim UID, stop and inspect the claim, provisioner and binding before proceeding.

```powershell
if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT -or $env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker') { throw 'Check the lab provider' }
$plane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch019-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $plane -cne $originalControlPlane) { throw 'Original control plane not confirmed' }
$currentId = Invoke-Ch019Kubectl get namespace ch019 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentId -cne $nsUid) { throw 'Namespace changed. Stop cleanup.' }
$claims = Invoke-Ch019Kubectl -n ch019 get pvc -o json | ConvertFrom-Json
if ($claimUid -and $claims.items.Count -eq 0) { throw 'Expected claim missing. Account for the PV before cleanup.' }
if ($claims.items.Count -gt 0) {
    if ($claims.items.Count -ne 1 -or !$claimUid -or $claims.items[0].metadata.uid -ne $claimUid -or
        $claims.items[0].metadata.name -ne 'data-persistent-0' -or $claims.items[0].spec.volumeName -ne $pvName) {
        throw 'Unexpected claim or binding'
    }
}
Invoke-Ch019Kubectl -n ch019 delete cronjob periodic-report --ignore-not-found --cascade=foreground --timeout=120s
Invoke-Ch019Kubectl -n ch019 delete statefulset persistent --ignore-not-found --cascade=foreground --timeout=180s
if ($claims.items.Count -eq 1) {
    $currentClaim = Invoke-Ch019Kubectl -n ch019 get pvc data-persistent-0 -o json | ConvertFrom-Json
    $volume = Invoke-Ch019Kubectl get pv $pvName -o json | ConvertFrom-Json -ErrorAction Stop
    if ($currentClaim.metadata.uid -ne $claimUid -or $currentClaim.spec.volumeName -ne $pvName -or
        $currentClaim.metadata.deletionTimestamp -or $currentClaim.status.phase -ne 'Bound' -or
        $volume.spec.claimRef.uid -cne $claimUid -or $volume.metadata.deletionTimestamp) { throw 'Claim or PV binding changed' }
    Invoke-Ch019Kubectl -n ch019 delete pvc data-persistent-0 --timeout=180s
    Invoke-Ch019Kubectl get pv $pvName --ignore-not-found
}
```

Account for any remaining volume before deleting the cluster. Never strip protection finalizers to bypass a timeout.

```powershell
if ($env:DOCKER_HOST -or $env:DOCKER_CONTEXT -or $env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker') { throw 'Check the lab provider' }
$plane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch019-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $plane -cne $originalControlPlane) { throw 'Original control plane not confirmed' }
$currentId = Invoke-Ch019Kubectl get namespace ch019 -o jsonpath='{.metadata.uid}'
if (!$nsUid -or $currentId -cne $nsUid) { throw 'Namespace changed. Stop cleanup.' }
Invoke-Ch019Kubectl delete namespace ch019 --timeout=180s
if ($env:KIND_EXPERIMENTAL_PROVIDER -cne 'docker' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT) { throw 'Check the original provider and Docker environment' }
$currentControlPlane = docker inspect --type container --format '{{.Id}}' k8s-admin-ch019-control-plane
if ($LASTEXITCODE -ne 0 -or !$originalControlPlane -or $currentControlPlane -cne $originalControlPlane) { throw 'Control plane missing or replaced. Stop cleanup.' }
kind delete cluster --name k8s-admin-ch019 --kubeconfig $labConfig
if ($LASTEXITCODE -ne 0) { throw 'Inspect kind cleanup' }
$remaining = @(kind get clusters)
if ($LASTEXITCODE -ne 0 -or $remaining -contains 'k8s-admin-ch019') { throw 'Verify cluster removal' }
Get-ChildItem -LiteralPath $folder.FullName -Force
```

Keep the report and manifests. If the private kubeconfig remains after deletion, verify its lab path and remove just that file with `Remove-Item -LiteralPath $labConfig`.

## 19. Acceptance checklist

- [ ] Created kind cluster and verified context.
- [ ] Created StatefulSet with stable ordinal names and headless Service.
- [ ] Deleted and recreated a StatefulSet Pod, confirming same name and new UID.
- [ ] Verified persistent data survives replacement on a working PVC-backed StatefulSet. Leave open if blocked.
- [ ] Deployed DaemonSet and inspected eligible-node coverage.
- [ ] Completed Job with 3 successful completions and parallelism 2.
- [ ] Reproduced a failed Job and inspected retry/failure evidence.
- [ ] Created UTC CronJob with Forbid concurrency and history limits.
- [ ] Verified a scheduled Job UID relationship, UTC timestamp and output.
- [ ] Manually triggered a Job from CronJob and confirmed output.
- [ ] Suspended future CronJob schedules.
- [ ] Captured sanitized evidence and failure/recovery notes.
- [ ] Cleaned up disposable namespace, PVC and cluster.

## 20. Knowledge check

1. What guarantees does StatefulSet provide, and what does it not provide?
2. Why can deleting a StatefulSet Pod be risky for a database cluster?
3. What is the relationship between `volumeClaimTemplates` and per-Pod PVCs?
4. How do DaemonSet node eligibility and desiredNumberScheduled differ from total node count?
5. Why is a Job not an exactly-once execution mechanism?
6. What are the tradeoffs between CronJob Allow, Forbid and Replace?
7. Why does a manually triggered Job not prove the CronJob schedule works?
8. What happens when a CronJob is suspended while Jobs are active?
9. Why must backup Jobs be validated with restore tests?
10. What evidence is required before re-running a failed migration or data export Job?

### Answer key

1. A StatefulSet gives replicas stable ordinal identities and can reconnect each to its claim. The application or operator manages replication, quorum and failover.
2. Losing one member may break quorum or interrupt a leader. An unreachable node may still be writing, so verify fencing before replacement.
3. Each template maps to one claim per ordinal. The replacement at that ordinal can reuse a retained claim.
4. A DaemonSet targets eligible nodes. Compare desired coverage with the intended node inventory and Ready count.
5. A task may commit its output before a failure triggers another attempt. Use the same business key across retries so duplicate writes can be detected.
6. Allow permits overlap. Forbid can miss starts. Replace can interrupt work after partial writes. None coordinates independent schedules.
7. A manual trigger copies a template and bypasses the scheduling decision. Inspect a controller-created Job and its scheduled timestamp.
8. Active Jobs continue. New starts pause, and missed schedules can be reconsidered on resume.
9. A successful process can write an incomplete or unusable archive. Restore in isolation, check consistency and measure recovery time.
10. Inspect all attempts, transaction or export IDs, committed output and checkpoints. Reconcile partial work and establish a safe retry boundary before replay.

## 21. Status and next chapter

### Primary references

- [StatefulSet identity and rollback](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/)
- [DaemonSet scheduling](https://kubernetes.io/docs/concepts/workloads/controllers/daemonset/)
- [Jobs and retry behavior](https://kubernetes.io/docs/concepts/workloads/controllers/job/)
- [CronJobs and missed schedules](https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/)
- [Persistent volumes and reclaim policies](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [DNS for Services and Pods](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/)
- [Finished Job cleanup](https://kubernetes.io/docs/concepts/workloads/controllers/ttlafterfinished/)
- [Creating a Job from a CronJob](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_create/kubectl_create_job/)
- [Pod volumes and emptyDir](https://kubernetes.io/docs/concepts/storage/volumes/)
- [Draining nodes](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_drain/)

### Validation status

**Draft.** Keep sanitized evidence for each exercise, including the Pod and claim UIDs, binding, node coverage, Job attempts, schedule timestamps and cleanup. Runtime acceptance remains open.

---

[← Previous · 018](018-deployments-replicasets-and-rollouts.md) · [Chapter index](../README.md) · [Next · Chapter 020 — Workload Administration and Recovery Lab →](020-workload-administration-and-recovery-lab.md)
