# Chapter 055 — High Availability Failure Simulation Project

**Track:** Kubernetes Administration · **Part 11 — High Availability and Disaster Recovery (final capstone)**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, platform engineers  
**Prerequisites:** Chapters 051–054; kubectl, Windows PowerShell; an approved multi-worker staging cluster; isolated namespace for controlled evictions

## 1. Production scenario and objective

A regional Kubernetes cluster runs across three availability zones. In the tabletop, a zone failure removes one worker pool, an application replica and one database voter. The Kubernetes API remains reachable, but application readiness degrades and the web replacement lacks capacity and a database replacement needs zonal storage. The incident team must determine whether control-plane/etcd quorum remains intact, restore safe application availability and demonstrate recovery against SLO, RPO and RTO targets.

**Goal:** integrate control-plane HA, etcd quorum, PodDisruptionBudgets, graceful shutdown, topology spread, storage and application recovery into a measurable acceptance project.

### Project deliverables

1. HA topology and failure-domain inventory.
2. Control-plane and etcd quorum decision worksheet.
3. Stateful backup, replication and failover readiness checklist.
4. Isolated replicated workload with PDB and topology spread.
5. Controlled Eviction API test and request/availability evidence.
6. Zone-failure tabletop with recovery decisions.
7. SLI/SLO, RPO/RTO and post-incident acceptance package.

## 2. Reference architecture

Trace three independent paths. A green result on one path cannot establish the health of the others.

| Path | Follow the request | Evidence |
|---|---|---|
| Management | kubectl → API endpoint → API server → etcd for persisted changes | Readiness, request latency and consensus evidence |
| Application | In-cluster probe → Service DNS and virtual IP → selected web Pod | Response content, status and elapsed time |
| Data | Application → database leader → replication peers and storage | Acknowledged transactions, replication position and recoverability |

Only the application path is exercised by the eviction lab. Its static page has no database dependency. External DNS, ingress, zone loss and database recovery need separate evidence. For managed control planes use published provider guarantees and incident telemetry. Record inaccessible internals as unknown.

### Explicit failure objectives

| Failure | Desired outcome | Separate dependency |
|---|---|---|
| One application Pod | Remaining replicas serve traffic | Readiness, endpoint routing |
| One worker node | Replacement Pod becomes Ready | Capacity, placement, storage |
| One availability zone | Critical application continues | Cross-zone placement and capacity |
| One of three etcd voters | Quorum remains | Surviving voter health |
| Two of three etcd voters | Quorum lost | Recover original majority if possible |
| Regional outage | Not covered by zonal HA | Multi-region DR |

## 3. Safety, approvals and environment

**No destructive control-plane or etcd fault injection is performed in this chapter.** The lab creates and later removes one disposable namespace. All workload changes stay inside it. The optional Eviction API test terminates only a named demo Pod. Do not stop etcd members, shut down cloud zones, delete worker nodes or disrupt production infrastructure for this tutorial.

```powershell
$ctx = kubectl config current-context
if ($LASTEXITCODE -ne 0 -or !$ctx) { throw "Missing context" }
$ctx
kubectl --context $ctx version
kubectl --context $ctx cluster-info
kubectl --context $ctx get nodes -o wide
kubectl --context $ctx get nodes -L topology.kubernetes.io/zone
kubectl --context $ctx auth can-i create namespaces
kubectl --context $ctx auth can-i delete namespaces
foreach ($kind in 'deployments.apps','services','poddisruptionbudgets.policy','pods') {
    kubectl --context $ctx auth can-i create $kind -n ch055
}
# Check the verbs used by the approved streaming client and server. Record any denial.
kubectl --context $ctx auth can-i create pods --subresource=exec -n ch055
kubectl --context $ctx auth can-i get pods --subresource=exec -n ch055
kubectl --context $ctx auth can-i create pods --subresource=eviction -n ch055
```

Use a dedicated Linux staging cluster on Kubernetes 1.33 or newer with three eligible zones, cluster DNS and compatible kubectl. Keep the original PowerShell session for all changes. Stop on unexpected context, denied lab permissions, missing read access to the demo resources or an existing incident. Record approval, owner, stop criteria and the targets in Section 11 before starting. With fewer zones use only the tabletop and local probe tests.

## 4. Lab 1 — Inventory HA topology and failure domains

```powershell
kubectl --context $ctx get nodes -L topology.kubernetes.io/zone
kubectl --context $ctx get pods -A -o wide
kubectl --context $ctx get deployments,statefulsets -A
kubectl --context $ctx get pdb -A -o wide
kubectl --context $ctx get pv
kubectl --context $ctx get storageclasses
kubectl --context $ctx get ingress -A
```

**Expected:** document zone placement, replicas, storage topology, disruption budgets, ingress and shared dependencies. For managed control planes, note that control-plane Nodes and etcd members may not be visible.

### Required worksheet

| Component | Current topology | Single-zone-loss risk | Owner |
|---|---|---|---|
| Kubernetes API | Provider/self-managed | Endpoint/LB or quorum | Platform |
| etcd | Provider/3 voters/etc. | Majority placement | Platform |
| Application API | Replicas per zone | Insufficient survivors | Application |
| Database | Voters/replicas per zone | Quorum, leader, RPO | DBRE |
| Storage | Zonal/regional PV | Attachment and restore | Storage |
| Ingress | Controller/LB zones | Routing after failure | Networking |
| Autoscaling | Node pools/subnets/quotas | No spare capacity | Platform |

## 5. Lab 2 — Validate API and leader-election evidence

```powershell
kubectl --context $ctx get --raw /livez
kubectl --context $ctx get --raw /readyz
kubectl --context $ctx get --raw /version
kubectl --context $ctx -n kube-system get leases
kubectl --context $ctx get nodes -o wide
```

Compare repeated observations. The live check concerns API server liveness. Readiness concerns whether it can accept traffic. Version identifies the server. Inspect the holder and renewal time of scheduler and controller-manager Leases where accessible. These elections are separate from etcd leadership. One successful response through a load balancer can come from a single healthy backend.

### Control-plane acceptance

- API endpoint and load balancer have documented redundancy.
- Control-plane health checks use appropriate readiness semantics.
- Scheduler/controller-manager leader election is understood.
- etcd voting-member placement and quorum guarantees are documented.
- Backup and provider recovery responsibilities are identified.
- API errors, latency and leader-change monitoring are available.

## 6. Lab 3 — etcd quorum and disaster-recovery tabletop

**Scenario A:** a three-member etcd cluster loses one voter. Two remain healthy. **Decision:** preserve quorum and recover the failed member; do not restore a snapshot unnecessarily.

**Scenario B:** a second voter fails before the first returns. Only one remains. **Decision:** freeze maintenance. Distinguish client connectivity loss from loss of consensus. If a majority is temporarily unreachable, restore connectivity or recover original voters with intact state. Membership changes require quorum. If a majority is permanently lost, escalate to the approved Chapter 052 recovery plan. Fence old members, stop API servers and verify snapshot provenance, revision handling and decryption access before restoration. A control-plane snapshot excludes application volume data.

### Quorum worksheet

| Voting members | Majority | Failures tolerated |
|---:|---:|---:|
| 1 | 1 | 0 |
| 3 | 2 | 1 |
| 5 | 3 | 2 |

**Required evidence:** latest verified snapshot age, encryption/access controls, restore-test date, RPO/RTO, application data consistency requirements, etcd topology and authorized recovery owner.

For managed EKS/AKS/GKE, etcd is provider-managed; do not attempt to run etcdctl against inaccessible managed control-plane infrastructure.

## 7. Lab 4 — Deploy a multi-zone HA demo

Create a fresh namespace. Retain its identity. Save the four resources below as `ch055-ha.yaml`. The independent probe Pod has a different label so it is excluded from the Service and budget. The mutable training tags require recording resolved image IDs. Use approved pinned images for repeatable qualification.

```powershell
$created = kubectl --context $ctx create namespace ch055 -o json
if ($LASTEXITCODE -ne 0) { throw "Namespace creation failed" }
$labUid = ($created | ConvertFrom-Json).metadata.uid
if (!$labUid) { throw "Namespace UID missing" }
```

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: ha-web
  namespace: ch055
spec:
  replicas: 3
  selector:
    matchLabels:
      app: ha-web
  template:
    metadata:
      labels:
        app: ha-web
    spec:
      automountServiceAccountToken: false
      nodeSelector:
        kubernetes.io/os: linux
      terminationGracePeriodSeconds: 30
      topologySpreadConstraints:
        - maxSkew: 1
          minDomains: 3
          nodeAffinityPolicy: Honor
          nodeTaintsPolicy: Honor
          topologyKey: topology.kubernetes.io/zone
          whenUnsatisfiable: DoNotSchedule
          labelSelector:
            matchLabels:
              app: ha-web
      containers:
        - name: web
          image: nginx:stable-alpine
          command: ["/bin/sh", "-ec"]
          args:
            - |
              echo ch055-ok > /usr/share/nginx/html/index.html
              exec nginx -g 'daemon off;'
          ports:
            - containerPort: 80
          resources:
            requests:
              cpu: 50m
              memory: 64Mi
          readinessProbe:
            httpGet:
              path: /
              port: 80
            periodSeconds: 5
---
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: ha-web
  namespace: ch055
spec:
  minAvailable: 2
  selector:
    matchLabels:
      app: ha-web
---
apiVersion: v1
kind: Service
metadata:
  name: ha-web
  namespace: ch055
spec:
  selector:
    app: ha-web
  ports:
    - port: 80
      targetPort: 80
---
apiVersion: v1
kind: Pod
metadata:
  name: observer
  namespace: ch055
  labels:
    app: observer
spec:
  automountServiceAccountToken: false
  nodeSelector:
    kubernetes.io/os: linux
  restartPolicy: Never
  containers:
    - name: observer
      image: python:3.12-slim
      command: ["python", "-c", "import time; time.sleep(3600)"]
      resources:
        requests:
          cpu: 25m
          memory: 32Mi
```

```powershell
kubectl --context $ctx create -f .\ch055-ha.yaml
if ($LASTEXITCODE -ne 0) { throw "Inspect partial setup" }
kubectl --context $ctx -n ch055 wait --for=condition=Ready pod/observer --timeout=180s
if ($LASTEXITCODE -ne 0) { throw "Observer unavailable" }
kubectl --context $ctx -n ch055 rollout status deployment/ha-web --timeout=180s
if ($LASTEXITCODE -ne 0) { throw "Inspect scheduling events" }
$demoUid = kubectl --context $ctx --request-timeout=10s -n ch055 get deployment ha-web -o jsonpath='{.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$demoUid) { throw 'Cannot pin the lab Deployment' }
kubectl --context $ctx -n ch055 get pods -o wide
kubectl --context $ctx -n ch055 get pdb ha-web -o wide
kubectl --context $ctx -n ch055 get endpointslices -l kubernetes.io/service-name=ha-web
kubectl --context $ctx get nodes -L topology.kubernetes.io/zone
```

Match each web Pod's node to its zone. Require three Ready web Pods in three distinct zones and three ready endpoint identities. With `minDomains: 3`, two eligible zones give a global minimum of zero. Once each holds one matching Pod, the third cannot fit under skew one. This deliberate policy prioritizes separation and can delay recovery. Diagnose Pending Pods before proceeding.

## 8. Lab 5 — Measure one voluntary eviction

### Start the observer first

Save as `probe.py` in plain ASCII or UTF-8 without BOM. The script makes 420 sequential attempts, starting roughly once per second. Each uses a fresh connection without retries. A timeout, bad body or non-200 response counts as a failure. Latency includes DNS, connection and response time. The socket timeout does not impose a wall-clock deadline on DNS.

```python
import http.client
import math
import time
from datetime import datetime, timezone


def sample(host):
    start = time.monotonic()
    conn = http.client.HTTPConnection(host, timeout=2)
    try:
        conn.request("GET", "/")
        response = conn.getresponse()
        # Read past the expected body and reject a truncated declared length.
        expected = b"ch055-ok\n"
        declared = response.length
        body = response.read(len(expected) + 1)
        result = "ok" if response.status == 200 and declared in (None, len(expected)) and body == expected else "bad_response"
    except (OSError, http.client.HTTPException):
        result = "transport_error"
    finally:
        conn.close()
    return result, (time.monotonic() - start) * 1000


def summarize(rows):
    if not rows:
        raise ValueError("No samples")
    if any(result not in ("ok", "bad_response", "transport_error") or
           not math.isfinite(ms) or ms < 0 for result, ms in rows):
        raise ValueError("Invalid result or elapsed time")
    good = sorted(ms for result, ms in rows if result == "ok")
    p95 = good[math.ceil(0.95 * len(good)) - 1] if good else None
    return len(good), len(rows), p95


if __name__ == "__main__":
    rows = []
    print("attempt,start_utc,result,ms")
    for n in range(1, 421):
        start = time.monotonic()
        stamp = datetime.now(timezone.utc).isoformat()
        result, ms = sample("ha-web")
        rows.append((result, ms))
        print(f"{n},{stamp},{result},{ms:.3f}", flush=True)
        if n < 420:
            time.sleep(max(0, 1 - (time.monotonic() - start)))
    good, total, p95 = summarize(rows)
    print(f"summary good={good} total={total} success={100*good/total:.5f}% p95_ms={p95}")
```

In a second PowerShell window, verify the exact context from Section 3. The observer shares the Service namespace, so the short name resolves through cluster DNS. The observer exits after an hour. Complete the exercise within that time.

```powershell
$probeContext = 'REPLACE_WITH_VERIFIED_SANDBOX_CONTEXT'
$log = Join-Path $PWD ("ch055-" + [guid]::NewGuid().ToString() + ".log")
Get-Content -Raw .\probe.py -ErrorAction Stop | kubectl --context $probeContext -n ch055 exec -i observer -c observer -- python -u - | Tee-Object -FilePath $log -ErrorAction Stop
if ($LASTEXITCODE -ne 0) { throw "Probe interrupted" }
```

Wait for at least 30 consecutive baseline successes with latency inside the agreed limit. Confirm clocks agree, the stream is current and at least 330 seconds of sampling remain. If any baseline request failed, fix the cause and start a new run. Keep this window open during eviction and recovery. An interrupted stream, missing attempts or a gap covering the event makes the result inconclusive.

### Check the target and budget

In the original session use the following helper before and after the request. Check the ReplicaSet ownership against the Deployment and inspect the zone mapping before proceeding.

```powershell
function Test-Ch055Owners($items) {
    $raw = kubectl --context $ctx --request-timeout=10s -n ch055 get deployment ha-web -o json
    if ($LASTEXITCODE -ne 0) { throw 'Cannot read Deployment' }
    $dep = $raw | ConvertFrom-Json
    if (!$demoUid -or $dep.metadata.uid -cne $demoUid -or $dep.metadata.deletionTimestamp -or
        $dep.spec.replicas -ne 3) { throw 'Deployment replaced, terminating or scaled' }
    $raw = kubectl --context $ctx --request-timeout=10s -n ch055 get replicasets -l app=ha-web -o json
    if ($LASTEXITCODE -ne 0) { throw 'Cannot read ReplicaSets' }
    $owners = @(($raw | ConvertFrom-Json).items | Where-Object {
        $ref = @($_.metadata.ownerReferences | Where-Object controller -eq $true)
        !$_.metadata.deletionTimestamp -and $_.metadata.uid -and $ref.Count -eq 1 -and
            $ref[0].kind -ceq 'Deployment' -and $ref[0].uid -ceq $demoUid
    } | ForEach-Object { $_.metadata.uid })
    foreach ($item in $items) {
        $ref = @($item.metadata.ownerReferences | Where-Object controller -eq $true)
        if ($item.metadata.namespace -cne 'ch055' -or !$item.metadata.uid -or $ref.Count -ne 1 -or
            $ref[0].kind -cne 'ReplicaSet' -or $ref[0].uid -cnotin $owners) { throw 'Unverified Pod owner' }
    }
}
function Get-Ch055State {
    $raw = kubectl --context $ctx --request-timeout=10s -n ch055 get pods -l app=ha-web -o json
    if ($LASTEXITCODE -ne 0) { throw "Cannot read Pods" }
    $pods = @(($raw | ConvertFrom-Json).items)
    Test-Ch055Owners $pods
    $ready = @($pods | Where-Object {
        !$_.metadata.deletionTimestamp -and
        ($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' })
    })
    $raw = kubectl --context $ctx --request-timeout=10s -n ch055 get pdb ha-web -o json
    if ($LASTEXITCODE -ne 0) { throw "Cannot read budget" }
    $pdb = $raw | ConvertFrom-Json
    if (!$pdb.metadata.uid -or $pdb.metadata.deletionTimestamp -or !$pdb.metadata.generation -or
        $pdb.spec.minAvailable -ne 2 -or $pdb.spec.selector.matchLabels.app -cne 'ha-web' -or
        @($pdb.spec.selector.matchLabels.PSObject.Properties.Name).Count -ne 1 -or
        $pdb.spec.selector.matchExpressions) {
        throw "Inspect the lab budget and selector before proceeding"
    }
    $ok = ((!$pdb.status.disruptedPods -or @($pdb.status.disruptedPods.PSObject.Properties).Count -eq 0) -and
        $pods.Count -eq 3 -and $ready.Count -eq 3 -and
        $pdb.status.observedGeneration -eq $pdb.metadata.generation -and
        $pdb.status.expectedPods -eq 3 -and $pdb.status.currentHealthy -eq 3 -and $pdb.status.desiredHealthy -eq 2 -and
        $pdb.status.disruptionsAllowed -eq 1)
    [pscustomobject]@{ Healthy = $ok; Pods = $pods; BudgetUID = $pdb.metadata.uid }
}
kubectl --context $ctx -n ch055 get rs,pods -o wide
$before = Get-Ch055State
if (!$before.Healthy) { throw "Wait for baseline" }
$baselineIds = @($before.Pods | ForEach-Object { $_.metadata.uid })
if (($baselineIds | Sort-Object -Unique).Count -ne 3 -or $baselineIds -contains $null) { throw "Check Pod UIDs" }
$target = $before.Pods[0].metadata
$survivors = @($baselineIds | Where-Object { $_ -ne $target.uid })
$target.name
$target.uid
$target.ownerReferences
```

### Submit once and time recovery

Proceed only if the baseline and application checks still pass. The UID precondition prevents a request from evicting a different Pod that later takes the same name. The API server evaluates the current PDB at admission.

```powershell
$uid = kubectl --context $ctx get namespace ch055 -o jsonpath='{.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$labUid -or $uid -ne $labUid) { throw "Namespace changed" }
$body = @{
    apiVersion = 'policy/v1'
    kind = 'Eviction'
    metadata = @{ name = $target.name; namespace = 'ch055' }
    deleteOptions = @{ preconditions = @{ uid = $target.uid } }
} | ConvertTo-Json -Depth 6 -Compress
$file = [IO.Path]::GetTempFileName()
try {
    [IO.File]::WriteAllText($file, $body, [Text.UTF8Encoding]::new($false))
    $fresh = Get-Ch055State
    $freshIds = @($fresh.Pods | ForEach-Object { $_.metadata.uid })
    if (!$fresh.Healthy -or $fresh.BudgetUID -ne $before.BudgetUID -or
        (Compare-Object $baselineIds $freshIds)) { throw "Baseline changed. Reassess before eviction." }
    $start = [DateTime]::UtcNow
    $clock = [Diagnostics.Stopwatch]::StartNew()
    kubectl --context $ctx --request-timeout=15s create --raw "/api/v1/namespaces/ch055/pods/$($target.name)/eviction" -f $file
    if ($LASTEXITCODE -ne 0) { throw "Inspect admission and Pod state before any retry" }
} finally {
    Remove-Item -LiteralPath $file
}
do {
    Start-Sleep -Seconds 2
    $after = Get-Ch055State
    if ($after.BudgetUID -ne $before.BudgetUID) { throw "Budget replaced. Reassess recovery." }
    $ids = @($after.Pods | ForEach-Object { $_.metadata.uid })
    if (@($survivors | Where-Object { $_ -notin $ids }).Count) { throw "Additional baseline Pod lost" }
    $newIds = @($ids | Where-Object { $_ -and $_ -notin $baselineIds })
    $recovered = $after.Healthy -and ($ids -notcontains $target.uid) -and ($newIds.Count -eq 1)
} until ($recovered -or $clock.Elapsed.TotalSeconds -ge 300)
$clock.Stop()
$start.ToString('o')
[DateTime]::UtcNow.ToString('o')
$clock.Elapsed.TotalSeconds
$ids
if (!$recovered -or $clock.Elapsed.TotalSeconds -gt 300) { throw "Recovery target missed" }
```

The last read cannot freeze the other Pods or the budget. The checks reject foreign ReplicaSets and outstanding disruptions. Separate reads can race a rollout, so pause any concurrent changes for this exercise. The UID precondition protects the target, and admission evaluates the actual eviction. A 429 can mean a budget denial or throttling. A timeout leaves the outcome uncertain. Inspect the target UID, events and budget before deciding what happened. Stop further changes on probe errors, additional Pod loss or unexpected placement. Keep monitoring and let the Deployment reconcile. Never bypass the budget. Resolve image, probe, capacity or scheduling failures before another exercise.

```powershell
kubectl --context $ctx -n ch055 get pods -o wide
kubectl --context $ctx -n ch055 get endpointslices -l kubernetes.io/service-name=ha-web -o yaml
kubectl --context $ctx -n ch055 get events --sort-by=.lastTimestamp
```

Compare the before and after UID sets. Require both original survivors and one new UID. Match ready EndpointSlice target references to these Pod UIDs, deduplicating across address families. Verify three distinct zones again. Record at least 30 seconds of successful requests after recovery. This measures short HTTP requests through one Service client. Use Chapter 053 for long-running request completion and shutdown signal evidence.

## 9. Lab 6 — Zone-loss capacity and stateful recovery assessment

This is a **tabletop**; do not stop a zone.

### Example capacity

| Zone | Allocatable cores | Movable workload requests |
|---|---:|---:|
| A | 16 | 10 |
| B | 16 | 10 |
| C | 16 | 10 |
| Total | 48 | 30 |

After losing B, 32 allocatable cores remain. Subtract one core of DaemonSet requests in each surviving zone. That leaves exactly 30 for the original movable requests. A two-core surge now has a two-core deficit. Do not subtract system reservations already reflected in allocatable. Check per-node fit, memory, volume limits and subnet addresses. With fixed, balanced demand each of the two web survivors must sustain 1.5 times its previous traffic.

### Stateful failure exercise

A three-voter database has one voter per zone. Zone B fails, leaving two voters. Evaluate:
1. Whether a leader remains or can be elected.
2. Whether replication is healthy enough for safe writes.
3. Whether a lost zonal PV can be reattached elsewhere (often it cannot).
4. Whether replacement requires a fresh PV and database-native replica rebuild.
5. Whether a second zone failure would lose quorum.
6. Whether backup/restore evidence meets RPO and RTO.

**Decision** — verify that both survivors can communicate and sustain quorum. If a new leader is needed, follow the database's fencing and election procedure. Confirm the last acknowledged transaction is present on the authoritative timeline. A new PVC alone carries no prior data. Rebuild a missing member from a trusted replica or restore using the database runbook. Block further voter maintenance until redundancy returns.

## 10. Lab 7 — Combined HA incident simulation tabletop

**Scenario:** Zone B is unavailable. One API replica and one database voter are lost. The Kubernetes API remains reachable, but a replacement API Pod is Pending due to topology constraints, the node autoscaler cannot add capacity due to subnet IP exhaustion, and application latency increases.

### Read-only incident diagnostics

```powershell
kubectl --context $ctx get nodes -L topology.kubernetes.io/zone
kubectl --context $ctx get pods -A -o wide
kubectl --context $ctx get pdb -A -o wide
kubectl --context $ctx get pvc -A
kubectl --context $ctx get pv
kubectl --context $ctx get events -A --sort-by=.lastTimestamp
kubectl --context $ctx get --raw /readyz
```

### Required incident actions

1. Establish incident command and measure customer-facing SLI impact.
2. Confirm surviving API endpoint and control-plane/etcd quorum.
3. Identify impacted zones, Pods, volumes, ingress targets and database members.
4. Freeze unrelated maintenance and avoid evicting additional quorum members.
5. Resolve capacity/IP blockers or activate preapproved standby node pools.
6. Allow stateless replicas to recover only where topology constraints permit.
7. Verify leadership and replication. Use the database recovery procedure only if needed.
8. Verify application HTTP success, latency and database transactions.
9. Confirm remaining redundancy and ability to tolerate further failures.
10. Record RTO, RPO, data loss (if any), and corrective actions.

**Expected:** a response that distinguishes control-plane health, application availability and data consistency, with no unsafe etcd or database mutations.

## 11. SLO and recovery acceptance

Define objectives **before** running the exercise. Example targets below are illustrative and must be adapted to business requirements.

| Measure | Example target | Evidence |
|---|---|---|
| API server reachability | Remains reachable during one-zone loss | Independent synthetic API checks |
| Application request success | At least 99.9% during test window | HTTP probe time series |
| Application p95 latency | At most 250 ms | Probe samples and monitoring |
| Replica recovery time | Within 5 minutes | Pod and event timestamps |
| Database RPO | No acknowledged-write loss | DB replication/transaction evidence |
| Database RTO | Within approved recovery objective | DB service health timestamps |
| etcd quorum | Majority preserved for single-voter failure | Provider/etcd member evidence |
| Backup recoverability | Verified restore within defined cadence | Restore-test record |

A successful controlled Pod eviction is **not** proof that a zone outage or etcd disaster recovery will meet these targets. Record which tests were actually executed versus tabletop only.

### Score the evidence

Require exactly 420 sequential attempts with advancing UTC timestamps. Check that the stream spans submission through recovery and inspect gaps against request durations. Mark coverage inconclusive if the stream stalls, ends early or clocks disagree. Use the full probe log, including failures. Divide successful responses by attempts. With 420 attempts, one failure gives 99.76190%, below 99.9%. All 420 must succeed for this short test. The nearest-rank p95 uses only successful durations. For 420 successes, use the 399th fastest result. If none succeed, latency is undefined. Compare the unrounded results with the target. A low request rate can miss brief outages.

The stopwatch measures time from submission until the old UID disappears and replica and budget checks recover, including polling delay. Record endpoint recovery separately. For a database outage, measure from service disruption until verified transactions resume. If the last recoverable point is 10:07 UTC, disruption starts at 10:10 and service returns at 10:28, the potential loss window is three minutes and downtime is 18 minutes. Compare those observations with the agreed objectives. Backup age alone cannot prove zero lost acknowledgments.

| Evidence | Mark as passed only when |
|---|---|
| Eviction | Accepted request, original UID gone, both survivors and one replacement confirmed |
| Placement and routing | Three zones, ready endpoint identities and complete probe coverage |
| Recovery | Measured duration and both HTTP objectives met |
| Tabletop | Team explains the decision, stop conditions and owner for each failure |
| Live zone or database recovery | Separate approved exercise supplies evidence. Otherwise mark untested. |

## 12. Production HA incident runbook

### Prepare

1. Inventory failure domains, replicas, etcd voters, PDBs, PVs and capacity.
2. Define API, application and database SLIs plus RPO/RTO.
3. Verify backup/restore, DB failover and control-plane recovery ownership.
4. Ensure monitoring remains available outside the affected zone.
5. Confirm change approvals and abort criteria.

### Detect and contain

1. Determine whether the failure is Pod, node, zone, control-plane or regional.
2. Freeze unrelated upgrades and disruptive maintenance.
3. Preserve etcd and database quorum; avoid force deletion and unsafe member changes.
4. Identify customer impact and communicate degraded-mode expectations.

### Recover

1. Restore API/LB connectivity if required.
2. Recover worker capacity and subnet/IP availability.
3. Restore stateless replicas and verify ingress/Service routing.
4. Recover databases using approved replication, failover and storage procedures.
5. Confirm SLO recovery, data consistency and monitoring coverage.

### Close

Record fault scope, detection delay, actual recovery duration, RPO/RTO, residual risk, corrective actions, owners and next test date.

## 13. Failure and recovery decision matrix

| Failure | Expected behavior | Safe recovery |
|---|---|---|
| One API server fails | Other API servers continue | LB/instance remediation |
| One of three etcd voters fails | Quorum remains | Quorum-preserving member recovery |
| Two of three etcd voters fail | Quorum lost | Recover original majority or escalate permanent loss |
| One app Pod evicted | PDB permits if healthy capacity exists | Replacement and readiness |
| Zone outage | Surviving replicas serve if correctly distributed | Capacity and traffic recovery |
| Zonal PV unavailable | Pod may remain Pending | DB-native replica rebuild/restore |
| PDB blocks eviction | Maintenance pauses | Restore healthy replicas |
| Autoscaler cannot provision | Replacement capacity unavailable | Quota/subnet/node pool remediation |
| Regional outage | Regional cluster unavailable | Separate multi-region DR |

## 14. Capstone evidence package

Create a review package containing:

- HA architecture and failure-domain map.
- Cluster version, node/zone inventory and control-plane ownership.
- etcd quorum worksheet and disaster recovery decision tree.
- PDB, topology spread and application placement evidence.
- Staging deployment, eviction request and recovery timestamps.
- Synthetic request success and latency evidence.
- Database quorum, replication, PV topology and backup/restore evidence.
- Zone-loss capacity and autoscaling constraints.
- Incident tabletop timeline and runbook decisions.
- RPO/RTO/SLO acceptance results, exceptions and review sign-off.

## 15. Part 11 acceptance checklist

- [ ] Chapter 051: HA control-plane design and leader election assessed.
- [ ] Chapter 052: etcd quorum, member recovery and snapshot DR distinguished.
- [ ] Chapter 053: PDB and graceful termination behavior reviewed.
- [ ] Chapter 054: multi-zone placement, storage and capacity assessed.
- [ ] Control-plane and application availability measured separately.
- [ ] Staging HA workload deployed and Pod-to-zone placement verified.
- [ ] Controlled Eviction API test performed safely.
- [ ] Application synthetic monitoring collected during eviction.
- [ ] Database quorum and zonal PV recovery decisions documented.
- [ ] Zone outage tabletop completed without production fault injection.
- [ ] RPO, RTO, SLIs, monitoring and runbook acceptance documented.
- [ ] Independent technical review and runtime validation completed before marking Lab Validated.

**Part 11 milestone** — Chapters 051–055 have undergone a first content review. Runtime validation and independent review remain pending.

## 16. Cleanup

Save the probe log and evidence first. Delete only the namespace created for this run after confirming it contains no unrelated resources.

```powershell
kubectl --context $ctx -n ch055 get deployment,pdb,service,pods
$uid = kubectl --context $ctx get namespace ch055 -o jsonpath='{.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$labUid -or $uid -ne $labUid) { throw "Check namespace identity" }
kubectl --context $ctx delete namespace ch055 --timeout=120s
```

This chapter does not cordon, drain or delete worker nodes and does not mutate etcd or production control-plane resources. Confirm no demo resources remain after the lab.

## 17. References

- [Kubernetes HA Topology Options](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/ha-topology/)
- [Kubernetes etcd Operations](https://kubernetes.io/docs/tasks/administer-cluster/configure-upgrade-etcd/)
- [PodDisruptionBudgets](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Pod Topology Spread Constraints](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/)
- [Pod Lifecycle](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)
- [Persistent Volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [etcd Disaster Recovery](https://etcd.io/docs/v3.6/op-guide/recovery/)
- [etcd 3.6 failure modes](https://etcd.io/docs/v3.6/op-guide/failures/)
- [API-initiated eviction](https://kubernetes.io/docs/concepts/scheduling-eviction/api-eviction/)
- [EndpointSlice conditions](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [API health endpoints](https://kubernetes.io/docs/reference/using-api/health-checks/)
- [Leases](https://kubernetes.io/docs/concepts/architecture/leases/)
- [Service DNS](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/)

---

[← Previous · 054](054-multi-zone-availability-and-failure-domains.md) · [Chapter index](../README.md) · [Next · Chapter 056 — Kubernetes Metrics, Logs and Events →](056-kubernetes-metrics-logs-and-events.md)
