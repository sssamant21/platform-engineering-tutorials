# Chapter 053 — PodDisruptionBudgets and Graceful Shutdown

**Track:** Kubernetes Administration · **Part 11 — High Availability and Disaster Recovery**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, platform engineers  
**Prerequisites:** Chapters 017–020, 046–047, 051–052; kubectl and Windows PowerShell; isolated multi-node lab cluster for eviction tests

## 1. Production scenario

During a planned worker-node upgrade, an application Deployment has three replicas, but only two are Ready. Its PodDisruptionBudget (PDB) requires at least two available replicas. A drain targeting a Ready Pod stalls because another eviction would violate the budget. Separately, a stateful application has a 30-second termination grace period but needs time to relinquish leadership and flush writes.

**Goal:** design and test disruption budgets, graceful termination, readiness and safe maintenance so that node operations do not turn expected voluntary disruption into an avoidable outage.

### Learning objectives

1. Distinguish voluntary and involuntary disruptions.
2. Configure `minAvailable` and `maxUnavailable` PDBs and understand selector scope.
3. Read PDB `disruptionsAllowed`, `currentHealthy` and `desiredHealthy`.
4. Explain the Eviction API, drain behavior and when PDBs do not apply.
5. Understand SIGTERM, `preStop`, termination grace, readiness and endpoint draining.
6. Design shutdown for HTTP services, workers and stateful applications.
7. Troubleshoot blocked drains, stuck terminating Pods and replacement scheduling.

## 2. Availability and eviction architecture

The disruption controller computes PDB status in the background. When drain requests eviction, the API server checks the applicable budget and records an accepted disruption before deletion proceeds. A denied eviction leaves the Pod in place. A successful response only means eviction was accepted.

Three activities can overlap after deletion starts.

- The kubelet starts graceful shutdown. The hook and application share the grace period.
- EndpointSlice controllers update routing information. Proxies and external load balancers learn about the change asynchronously.
- The ReplicaSet can create a replacement while the old Pod is still terminating. Scheduling, startup and readiness take additional time.

In the opening incident, assume the target is **Ready**. Evicting it would leave only one healthy replica. Stop maintenance and find out why the third replica is unavailable.

## 3. PDB semantics and limitations

| Feature | Meaning | Operational caution |
|---|---|---|
| `minAvailable: 2` | At least two matching Pods should remain healthy during allowed evictions | May block maintenance if only two are Ready |
| `maxUnavailable: 1` | At most one disruption relative to expected replicas | Requires correct controller and replica expectations |
| `disruptionsAllowed` | Current permitted voluntary evictions | Can change rapidly; check immediately before drain |
| `unhealthyPodEvictionPolicy` | How unhealthy Pods are treated during eviction | `AlwaysAllow` can help remove already unhealthy Pods; review version/support |
| Eviction API | Checks PDB before deleting eligible Pod | Direct delete and some controllers do not honor PDB the same way |
| Involuntary failure | Node crash, hardware loss, zone failure | PDB cannot prevent the failure |
| Deployment rolling update | Controlled by Deployment rollout strategy | PDB does not directly limit Deployment controller's rollout deletions |

A PDB does not create capacity or guarantee replicas land in separate zones. For a single-replica critical workload, `minAvailable: 1` can intentionally block voluntary eviction indefinitely; this protects availability but may make maintenance impossible without an application-specific failover or downtime plan.

### Selector and health rules

Choose exactly one budget field. In `policy/v1`, an omitted or null selector matches no Pods and `{}` selects every Pod in the namespace. Avoid overlapping budgets. Use `maxUnavailable` only for Pods governed by the same scalable controller. For unmanaged Pods use an integer `minAvailable`.

A healthy Pod has condition Ready=True. For a **Running but unready** Pod, the default `IfHealthyBudget` permits eviction when current health meets or exceeds desired health. With two healthy replicas and a floor of two, the third unready Pod can therefore be evicted even when the healthy eviction allowance is zero. `AlwaysAllow` permits eviction of Running unready Pods even below that floor. Check recovery and data safety first. Both policies still protect Ready Pods.

## 4. Lab prerequisites and safety

Labs 1, 3 and 7 inspect state. Lab 2 creates resources, Labs 4–5 exercise eviction and shutdown, and Lab 6 changes node scheduling. Use a disposable Linux cluster with Kubernetes 1.31 or newer, compatible kubectl, PowerShell, access to the Python image and space for replacement Pods. Use the same PowerShell session for setup, eviction and cleanup. Keep the selected context fixed.

```powershell
$labContext = kubectl config current-context
if ($LASTEXITCODE -ne 0 -or !$labContext) { throw "No context" }
$labContext
kubectl --context $labContext get nodes -o wide
kubectl --context $labContext auth can-i create namespaces
kubectl --context $labContext auth can-i create deployments.apps -n ch053
kubectl --context $labContext auth can-i create services -n ch053
kubectl --context $labContext auth can-i create poddisruptionbudgets.policy -n ch053
kubectl --context $labContext auth can-i create pods --subresource=eviction -n ch053
# Check the verbs used by the approved streaming client and server. Record any denial.
kubectl --context $labContext auth can-i create pods --subresource=exec -n ch053
kubectl --context $labContext auth can-i get pods --subresource=exec -n ch053
```

Verify that the displayed context is the intended sandbox. Stop on missing permissions or unexpected output. You also need read access to the listed resources and logs, and permission to remove the disposable namespace. Never bypass a PDB for this exercise.

## 5. Lab 1 — Inventory disruption and availability risks

```powershell
kubectl --context $labContext get deployments -A
kubectl --context $labContext get statefulsets -A
kubectl --context $labContext get pdb -A -o wide
kubectl --context $labContext get pods -A -o wide
kubectl --context $labContext get nodes -L topology.kubernetes.io/zone
kubectl --context $labContext get events -A --sort-by=.lastTimestamp
```

**Expected:** identify single replicas, PDB coverage gaps, unhealthy replicas, concentrated placement and Pending workloads.

### Assessment questions

- Which workloads have only one Ready replica?
- Does each PDB selector match the intended Pods, and only those Pods?
- Do topology constraints place replicas on different nodes/zones?
- Can surviving nodes schedule replacements?
- Are database quorum and storage attachments protected?
- Are there long-running requests or in-flight jobs requiring graceful shutdown?

## 6. Lab 2 — Create a replicated service with a PDB

Create a new namespace. If it already exists, stop. Save the manifest below as `ch053-app.yaml`. The embedded Python server is for synthetic traffic only. A slow request takes 12 seconds. On TERM the server stops accepting new work and waits for active request threads to finish.

```powershell
$created = kubectl --context $labContext create namespace ch053 -o json
if ($LASTEXITCODE -ne 0) { throw "Namespace creation failed" }
$labUid = ($created | ConvertFrom-Json).metadata.uid
if (!$labUid) { throw "Missing namespace UID" }
```

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: graceful-web
  namespace: ch053
spec:
  replicas: 3
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxUnavailable: 1
      maxSurge: 1
  selector:
    matchLabels:
      app: graceful-web
  template:
    metadata:
      labels:
        app: graceful-web
    spec:
      automountServiceAccountToken: false
      terminationGracePeriodSeconds: 40
      containers:
        - name: web
          image: python:3.12-slim
          command: ["python", "-u", "-c"]
          args:
            - |
              import signal, threading, time
              from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

              stopping = threading.Event()
              class Server(ThreadingHTTPServer):
                  daemon_threads = False

              class Handler(BaseHTTPRequestHandler):
                  def do_GET(self):
                      if stopping.is_set():
                          self.send_error(503)
                          return
                      if self.path == "/slow":
                          print("slow started")
                          time.sleep(12)
                      self.send_response(200)
                      self.end_headers()
                      self.wfile.write(b"ok\n")
                      if self.path == "/slow":
                          print("slow completed")

              signal.signal(signal.SIGTERM, lambda *_: stopping.set())
              with Server(("0.0.0.0", 8080), Handler) as server:
                  server.timeout = 0.2
                  while not stopping.is_set():
                      server.handle_request()
                  print("draining")
              print("stopped")
          ports:
            - containerPort: 8080
          resources:
            requests:
              cpu: 50m
              memory: 64Mi
          readinessProbe:
            httpGet:
              path: /
              port: 8080
            periodSeconds: 5
          lifecycle:
            preStop:
              exec:
                command: ["/bin/sh", "-c", "sleep 5"]
---
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: graceful-web
  namespace: ch053
spec:
  minAvailable: 2
  selector:
    matchLabels:
      app: graceful-web
---
apiVersion: v1
kind: Service
metadata:
  name: graceful-web
  namespace: ch053
spec:
  selector:
    app: graceful-web
  ports:
    - port: 80
      targetPort: 8080
```

```powershell
kubectl --context $labContext create -f .\ch053-app.yaml
if ($LASTEXITCODE -ne 0) { throw "Inspect partial setup before continuing" }
kubectl --context $labContext -n ch053 rollout status deployment/graceful-web --timeout=180s
if ($LASTEXITCODE -ne 0) { throw "Inspect rollout and scheduling before continuing" }
$demoUid = kubectl --context $labContext --request-timeout=10s -n ch053 get deployment graceful-web -o jsonpath='{.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$demoUid) { throw 'Cannot pin the lab Deployment' }
kubectl --context $labContext -n ch053 get pods -o wide
kubectl --context $labContext -n ch053 get pdb graceful-web -o wide
if ($LASTEXITCODE -ne 0) { throw "Cannot verify disruption budget" }
kubectl --context $labContext -n ch053 get endpointslices -l kubernetes.io/service-name=graceful-web
```

**Expected:** three Ready Pods and normally one allowed disruption. The `sleep 5` hook is **only a timing demonstration**; production applications need an application-aware shutdown protocol, not a blind sleep.

## 7. Lab 3 — Inspect PDB calculations and endpoint readiness

```powershell
kubectl --context $labContext -n ch053 describe pdb graceful-web
kubectl --context $labContext -n ch053 get pdb graceful-web -o jsonpath='{.status.currentHealthy}'
kubectl --context $labContext -n ch053 get pdb graceful-web -o jsonpath='{.status.desiredHealthy}'
kubectl --context $labContext -n ch053 get pdb graceful-web -o jsonpath='{.status.disruptionsAllowed}'
kubectl --context $labContext -n ch053 get deployment graceful-web
kubectl --context $labContext -n ch053 get pods -o wide
```

**Expected:** `currentHealthy=3`, `desiredHealthy=2`, and `disruptionsAllowed` commonly 1 after reconciliation. If fewer than three Pods are Ready, actual values differ.

### Worked examples

| Ready replicas | minAvailable | Allowed evictions (simplified) |
|---:|---:|---:|
| 3 | 2 | 1 |
| 2 | 2 | 0 |
| 1 | 2 | 0 |

Percentages round **up**. With three desired replicas, `minAvailable: "67%"` requires all three because 2.01 rounds to three. In contrast, `maxUnavailable: "33%"` permits one unavailable replica because 0.99 rounds to one. A singleton with `maxUnavailable: "30%"` can lose its only Pod. Account for rollout failures and disruptions in progress. Check that `status.observedGeneration` equals `metadata.generation` before using the status. The API server decides each request.

## 8. Lab 4 — Prepare one voluntary eviction

Run this block in the setup terminal. The first three output lines give the client Pod name, target IPv4 address and target Pod name in order. Use an IPv4 lab network that permits Pod-to-Pod HTTP. The isolated namespace must contain only this demo. Inspect the selected Pod and confirm its ReplicaSet belongs to graceful-web.

```powershell
function Test-Ch053Owners($items) {
    $raw = kubectl --context $labContext --request-timeout=10s -n ch053 get deployment graceful-web -o json
    if ($LASTEXITCODE -ne 0) { throw 'Cannot read Deployment' }
    $dep = $raw | ConvertFrom-Json
    if (!$demoUid -or $dep.metadata.uid -cne $demoUid -or $dep.metadata.deletionTimestamp -or
        $dep.spec.replicas -ne 3) { throw 'Deployment replaced, terminating or scaled' }
    $raw = kubectl --context $labContext --request-timeout=10s -n ch053 get replicasets -l app=graceful-web -o json
    if ($LASTEXITCODE -ne 0) { throw 'Cannot read ReplicaSets' }
    $owners = @(($raw | ConvertFrom-Json).items | Where-Object {
        $ref = @($_.metadata.ownerReferences | Where-Object controller -eq $true)
        !$_.metadata.deletionTimestamp -and $_.metadata.uid -and $ref.Count -eq 1 -and
            $ref[0].kind -ceq 'Deployment' -and $ref[0].uid -ceq $demoUid
    } | ForEach-Object { $_.metadata.uid })
    foreach ($item in $items) {
        $ref = @($item.metadata.ownerReferences | Where-Object controller -eq $true)
        if ($item.metadata.namespace -cne 'ch053' -or !$item.metadata.uid -or $ref.Count -ne 1 -or
            $ref[0].kind -cne 'ReplicaSet' -or $ref[0].uid -cnotin $owners) { throw 'Unverified Pod owner' }
    }
}
function Get-Ch053Target {
    $raw = kubectl --context $labContext -n ch053 get pods -l app=graceful-web -o json
    if ($LASTEXITCODE -ne 0) { throw "Cannot read Pods" }
    $all = @(($raw | ConvertFrom-Json).items)
    Test-Ch053Owners $all
    if ($all.Count -ne 3) { throw "Wait for exactly three matching Pods" }
    $ready = @($all | Where-Object {
        !$_.metadata.deletionTimestamp -and
        ($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' })
    })
    if ($ready.Count -ne 3) { throw "Wait for three Ready Pods" }
    $ids = @($ready | ForEach-Object { $_.metadata.uid })
    if (@($ids | Where-Object { !$_ }).Count -or @($ids | Sort-Object -Unique).Count -ne 3) {
        throw "Expected three distinct Pod UIDs"
    }
    $ready
}
$budgetUid = kubectl --context $labContext -n ch053 get pdb graceful-web -o jsonpath='{.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$budgetUid) { throw 'Cannot identify the PDB' }
$readyPods = @(Get-Ch053Target)
$target = $readyPods[0]
$readyPods[1].metadata.name
$target.status.podIP
$pod = $target.metadata.name
$pod
$target.metadata.ownerReferences
kubectl --context $labContext -n ch053 get rs -o wide
$payload = @{
    apiVersion = 'policy/v1'
    kind = 'Eviction'
    metadata = @{ name = $pod; namespace = 'ch053' }
    deleteOptions = @{ preconditions = @{ uid = $target.metadata.uid } }
} | ConvertTo-Json -Depth 6 -Compress
```

Prepare the next block but **wait for the slow request in Lab 5 before running it**. The UID precondition binds the request to the selected Pod. The explicit UTF-8 encoding avoids a Windows PowerShell byte-order mark.

```powershell
$uid = kubectl --context $labContext get namespace ch053 -o jsonpath='{.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$labUid -or $uid -ne $labUid) { throw "Namespace changed" }
$fresh = @(Get-Ch053Target)
if (Compare-Object $readyPods.metadata.uid $fresh.metadata.uid) { throw "Pod set changed" }
$raw = kubectl --context $labContext -n ch053 get pdb graceful-web -o json
if ($LASTEXITCODE -ne 0) { throw "Cannot read PDB" }
$pdb = $raw | ConvertFrom-Json
if (!$budgetUid -or $pdb.metadata.uid -cne $budgetUid -or $pdb.metadata.deletionTimestamp -or !$pdb.metadata.generation -or
    $pdb.spec.minAvailable -ne 2 -or $pdb.spec.selector.matchLabels.app -cne 'graceful-web' -or
    @($pdb.spec.selector.matchLabels.PSObject.Properties.Name).Count -ne 1 -or
    $pdb.spec.selector.matchExpressions) {
    throw "Inspect the lab budget and selector before proceeding"
}
if (($pdb.status.disruptedPods -and @($pdb.status.disruptedPods.PSObject.Properties).Count) -or
    $pdb.metadata.generation -ne $pdb.status.observedGeneration -or
    $pdb.status.expectedPods -ne 3 -or $pdb.status.currentHealthy -ne 3 -or $pdb.status.desiredHealthy -ne 2 -or
    $pdb.status.disruptionsAllowed -ne 1) { throw "Budget is not ready" }
$file = [IO.Path]::GetTempFileName()
try {
    [IO.File]::WriteAllText($file, $payload, [Text.UTF8Encoding]::new($false))
    kubectl --context $labContext create --raw "/api/v1/namespaces/ch053/pods/$pod/eviction" -f $file
    if ($LASTEXITCODE -ne 0) { throw "Check the response and Pod state before retrying" }
} finally {
    Remove-Item -LiteralPath $file
}
```

A 429 can indicate a PDB denial or API throttling. Inspect the response. For 403 check eviction permissions, for 409 recheck the target identity, and for 500 check for overlapping budgets. If a request times out, establish whether deletion started before considering another attempt.

## 9. Lab 5 — Verify a request survives termination

In each additional terminal set $labContext to the exact verified context from setup and confirm it before running kubectl. In the second terminal, replace the placeholder with the printed Pod name and follow its logs. In a third terminal watch EndpointSlices. Stop the watches with Ctrl+C after collecting evidence.

```powershell
kubectl --context $labContext -n ch053 logs -f TARGET_POD -c web
```

```powershell
kubectl --context $labContext -n ch053 get endpointslices -l kubernetes.io/service-name=graceful-web -w -o yaml
```

In another terminal substitute the client Pod name and target IP from Lab 4. This sends a request directly to the target from a surviving replica. Prepare the eviction block in the first terminal for immediate execution.

```powershell
kubectl --context $labContext -n ch053 exec CLIENT_POD -c web -- python -u -c "import urllib.request as u; print(u.urlopen('http://TARGET_IP:8080/slow',timeout=20).read().decode())"
```

When the log shows `slow started`, run the eviction block once. The hook waits five seconds, leaving roughly 35 seconds of the 40-second grace period. Look for `draining` **before** `slow completed`, followed by `stopped`. If completion precedes draining, the request missed the overlap. Require the independent client to print `ok`. If the stream ends early or logs are incomplete, mark the test inconclusive and inspect retained logs.

```powershell
kubectl --context $labContext -n ch053 get pods -o wide
kubectl --context $labContext -n ch053 get pdb graceful-web -o yaml
kubectl --context $labContext -n ch053 get endpointslices -l kubernetes.io/service-name=graceful-web -o yaml
kubectl --context $labContext -n ch053 get events --sort-by=.lastTimestamp
```

Confirm the original UID is gone, the replacement and both survivors are Ready, three ready endpoints serve the Service and the allowance returns to one before any further disruption. The terminating endpoint normally shows `terminating: true` and `ready: false`. Its `serving` condition can still indicate readiness during termination. A short transition can be missed. A direct request does not exercise Service routing. Separately sample real client traffic through the normal ingress path before, during and after maintenance and compare errors and latency with baseline.

### Application shutdown design

1. Mark the instance unavailable for new work through application/controller mechanisms.
2. Stop accepting new connections/jobs.
3. Allow existing requests or jobs to complete within a bounded deadline.
4. Release leases/leadership and flush durable state.
5. Exit cleanly before `terminationGracePeriodSeconds` expires.
6. Verify client retries, load balancer draining and idempotency behavior.

**Caution:** `preStop` and SIGTERM are not a substitute for correct database failover or transactional guarantees.

## 10. Lab 6 — Optional node-drain acceptance rehearsal

This lab is **optional and disruptive**. Only run on a disposable worker where **all assigned workloads** are approved for eviction.

```powershell
$node = "REPLACE_WITH_APPROVED_DISPOSABLE_WORKER"
kubectl --context $labContext get node $node -o wide
kubectl --context $labContext get pods -A --field-selector spec.nodeName=$node -o wide
kubectl --context $labContext get pods -A -l app=graceful-web -o wide
kubectl --context $labContext get pdb -A
kubectl --context $labContext -n ch053 get pods -o wide
```

Verify the worker hosts a demo Pod, has enough replacement capacity elsewhere, and does not host unapproved workloads or irreplaceable local storage. Record its original schedulability. Keep the original setup session for the Deployment UID and owner checks. Discovery is a point-in-time test. Stop if eviction becomes unavailable because drain can fall back to direct deletion. Stop if the selector matches any unrelated Pod or the API lacks eviction support.

```powershell
$before = kubectl --context $labContext get node $node -o json
if ($LASTEXITCODE -ne 0) { throw "Cannot verify node" }
$worker = $before | ConvertFrom-Json
if (!$worker.metadata.uid -or $worker.metadata.deletionTimestamp -or
    $worker.metadata.labels.PSObject.Properties.Name -match '^node-role[.]kubernetes[.]io/(master|control-plane)$' -or
    !($worker.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' })) {
    throw "Confirm a healthy disposable worker"
}
if ($worker.spec.unschedulable) { throw "Already cordoned" }
$discovery = kubectl --context $labContext get --raw /api/v1
if ($LASTEXITCODE -ne 0) { throw 'Eviction discovery failed' }
$evict = @(($discovery | ConvertFrom-Json).resources | Where-Object {
    $_.name -ceq 'pods/eviction' -and $_.group -ceq 'policy' -and $_.version -ceq 'v1' -and 'create' -in $_.verbs
})
if ($evict.Count -ne 1) { throw 'Cannot confirm policy/v1 eviction support' }
$raw = kubectl --context $labContext get pods -A -l app=graceful-web --field-selector "spec.nodeName=$node" -o json
if ($LASTEXITCODE -ne 0) { throw 'Cannot determine drain scope' }
$targets = @(($raw | ConvertFrom-Json).items)
if (!$targets.Count) { throw 'No matching Pod on this worker' }
Test-Ch053Owners $targets
kubectl --context $labContext drain $node --ignore-daemonsets --pod-selector=app=graceful-web --timeout=5m
if ($LASTEXITCODE -ne 0) { throw "Check partial eviction and cordon state" }
```

Drain cordons the **whole node**. This filtered exercise only targets matching Pods across namespaces. This leaves other workloads in place and cannot certify a node for shutdown. A timeout can leave the node cordoned with evictions in progress. Inspect actual state before recovery. Drain can fail due to unmanaged Pods, `emptyDir`, PDBs, topology or storage constraints. Do **not** automatically add `--force`, `--delete-emptydir-data` or `--disable-eviction`.

These checks and the later node update are separate operations. Stop if another operator is changing the worker. After verifying workloads, confirming the cordon still belongs to this exercise and obtaining approval to return the node to service:

```powershell
kubectl --context $labContext -n ch053 rollout status deployment/graceful-web --timeout=180s
if ($LASTEXITCODE -ne 0) { throw "Inspect rollout and scheduling before continuing" }
kubectl --context $labContext -n ch053 get pdb graceful-web -o wide
if ($LASTEXITCODE -ne 0) { throw "Cannot verify disruption budget" }
$current = kubectl --context $labContext get node $node -o json
if ($LASTEXITCODE -ne 0) { throw "Cannot verify worker" }
$current = $current | ConvertFrom-Json
if ($current.metadata.uid -ne $worker.metadata.uid -or $current.metadata.deletionTimestamp -or
    !$current.spec.unschedulable -or !($current.status.conditions | Where-Object {
        $_.type -eq 'Ready' -and $_.status -eq 'True'
    })) { throw "Reassess worker state and cordon ownership" }
foreach ($kindName in 'MemoryPressure','DiskPressure','PIDPressure') {
    $states = @($current.status.conditions | Where-Object type -eq $kindName)
    if ($states.Count -ne 1 -or $states[0].status -ne 'False') { throw "Review $kindName before uncordon" }
}
$extra = @($current.spec.taints | Where-Object {
    $null -ne $_ -and ($_.key -cne 'node.kubernetes.io/unschedulable' -or $_.effect -cne 'NoSchedule')
})
if ($extra.Count) { throw 'Review additional isolation before reopening the worker' }
kubectl --context $labContext uncordon $node
if ($LASTEXITCODE -ne 0) { throw "Verify actual scheduling state" }
kubectl --context $labContext get node $node -o wide
```

Never uncordon a node that was already intentionally cordoned before the lab.

## 11. Lab 7 — Blocked drain and stateful shutdown incident

**Scenario:** a three-replica API has only two Ready Pods under `minAvailable: 2`. A node drain is blocked. The same node hosts a database leader that needs 90 seconds to transfer leadership, but its Pod has a 30-second grace period. Even before hook and flush time, the transfer exceeds the grace period by 60 seconds. Complete and verify a planned handoff before eviction. A template change will not extend the deadline of a Pod already terminating.

### Read-only evidence

```powershell
kubectl --context $labContext get pdb -A -o wide
kubectl --context $labContext get pods -A -o wide
kubectl --context $labContext get statefulsets -A
kubectl --context $labContext get events -A --sort-by=.lastTimestamp
kubectl --context $labContext get nodes -o wide
```

### Required response

1. Stop drain escalation; do not bypass the PDB.
2. Identify why the third API replica is not Ready (capacity, probes, image, network or storage).
3. Restore healthy API capacity and wait for PDB allowance.
4. Confirm database leader transfer, replication health, quorum and backup state.
5. Increase grace period only through an approved workload change and validated shutdown test.
6. Consider DB-specific maintenance/failover procedures rather than relying on Kubernetes eviction alone.
7. Resume maintenance only when SLOs, PDB and data-safety checks pass.
8. Validate API request success, latency and database reads/writes after maintenance.

**Expected:** an explicit no-go decision until both application availability and stateful safety are satisfied.

## 12. Graceful shutdown mechanics and failure patterns

### Pod termination sequence

The API marks the Pod for deletion; the kubelet initiates termination. When configured, `preStop` executes and consumes grace-period time. On Linux the usual stop signal is SIGTERM, as handled by this lab. Check the image STOPSIGNAL and any supported container override. Allow time for hooks, in-flight work, flushing and a safety margin. If the process remains after the grace period, it can be forcibly terminated. EndpointSlice and traffic routing changes occur asynchronously.

### Common problems

| Symptom | Cause | Remediation |
|---|---|---|
| Drain waits indefinitely | PDB allowance zero | Restore healthy replicas/capacity |
| Pod remains Terminating | Slow shutdown, finalizer, volume issue | Events, app logs, finalizers |
| Requests fail during drain | Inflight requests cut off | Application drain + LB behavior |
| Database leader killed | Grace too short/no failover | DB-aware leadership handoff |
| New Pods Pending | Taints, affinity, quotas, PVCs | Scheduler events |
| PDB matches no Pods | Incorrect selector | Verify labels and namespace |
| PDB matches too many Pods | Broad selector | Narrow labels and ownership |
| Eviction bypasses protection | Direct deletion/unsafe flag | Use Eviction API and approval |
| Jobs duplicate work | Missing lease/idempotency | Safe worker shutdown protocol |

## 13. PDB policy design patterns

### Stateless API

Use at least two or three replicas, topology spread, readiness probes and a PDB aligned with SLO. Ensure enough spare capacity for maintenance. Test real traffic during eviction.

### Stateful quorum service

Base PDB on **application quorum and replication**, not only Kubernetes Pod count. For a three-voter database, a PDB may limit voluntary disruption to one Pod, but the application must verify the remaining voters are healthy before leadership handoff.

### Singleton or local-storage workload

A PDB cannot create redundancy. A singleton with `minAvailable: 1` blocks eviction by design. Schedule a planned outage or implement application-level HA/storage migration rather than bypassing the budget.

### Background worker

Implement job leasing, graceful stop-accepting-work, completion checkpointing and idempotent retries. A PDB protects Pod count but does not guarantee in-flight task correctness.

## 14. Production disruption runbook

### Before maintenance

1. Inventory workloads, controllers, PDBs, storage and node topology.
2. Confirm healthy replicas, `disruptionsAllowed` and replacement capacity.
3. Verify readiness, graceful termination and application failover behavior.
4. Establish error-rate/latency baseline, owner and abort thresholds.
5. For stateful services, confirm backups, quorum and leader transfer.

### During maintenance

1. Cordon the approved node.
2. Drain through the Eviction API and respect PDBs.
3. Monitor terminating Pods, EndpointSlices and replacement scheduling.
4. Verify application transactions and customer-facing SLIs.
5. Stop if error budgets or data-safety gates are violated.

### After maintenance

1. Verify node health, Pod readiness, endpoints and storage.
2. Uncordon only when intended and approved.
3. Confirm application and database health.
4. Record disruption duration, PDB behavior and incident follow-ups.

## 15. Cleanup

Confirm this is still the dedicated disposable namespace with no unrelated resources. Deletion removes everything in it.

```powershell
kubectl --context $labContext -n ch053 get deployment,pdb,service,pods
$uid = kubectl --context $labContext get namespace ch053 -o jsonpath='{.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$labUid -or $uid -ne $labUid) { throw "Check namespace identity" }
kubectl --context $labContext delete namespace ch053 --timeout=120s
```

If the optional drain lab cordoned a node, confirm it is restored to the intended scheduling state. Do not delete or uncordon unrelated nodes as cleanup.

## 16. Acceptance checklist

- [ ] Voluntary versus involuntary disruptions explained.
- [ ] PDB selector and `minAvailable`/`maxUnavailable` understood.
- [ ] `disruptionsAllowed` and healthy replica status inspected.
- [ ] Eviction API exercised in an isolated namespace.
- [ ] Grace period, `preStop` and SIGTERM sequence understood.
- [ ] Endpoint and application request-drain behavior assessed.
- [ ] Stateful quorum and leadership handoff reviewed.
- [ ] Blocked drain incident resolved without bypassing safety.
- [ ] Optional node-drain rehearsal completed only with approval.
- [ ] Production runbook and application SLI acceptance documented.
- [ ] Actual runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft — full runtime validation and independent technical review pending.

## 17. References

- [Termination of Pods](https://kubernetes.io/docs/concepts/workloads/pods/pod-termination/)
- [Budget configuration and rounding](https://kubernetes.io/docs/tasks/run-application/configure-pdb/)
- [API-initiated eviction](https://kubernetes.io/docs/concepts/scheduling-eviction/api-eviction/)
- [PDB API fields](https://kubernetes.io/docs/reference/kubernetes-api/policy/pod-disruption-budget-v1/)
- [kubectl drain options](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_drain/)
- [kubectl authorization checks](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [Disruptions and PodDisruptionBudgets](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Pod Lifecycle and Termination](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)
- [Container Lifecycle Hooks](https://kubernetes.io/docs/concepts/containers/container-lifecycle-hooks/)
- [Safely Drain a Node](https://kubernetes.io/docs/tasks/administer-cluster/safely-drain-node/)
- [EndpointSlices](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [StatefulSets](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/)

---

[← Previous · 052](052-etcd-operations-quorum-and-recovery.md) · [Chapter index](../README.md) · [Next · Chapter 054 — Multi-Zone Availability and Failure Domains →](054-multi-zone-availability-and-failure-domains.md)
