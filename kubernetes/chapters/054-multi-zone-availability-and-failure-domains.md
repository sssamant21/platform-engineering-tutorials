# Chapter 054 — Multi-Zone Availability and Failure Domains

**Track:** Kubernetes Administration · **Part 11 — High Availability and Disaster Recovery**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, platform engineers  
**Prerequisites:** Chapters 021–025 and 046–053, kubectl, Windows PowerShell and an approved staging cluster with at least two zones for comparison or three for the placement target

## 1. Production scenario

A Kubernetes platform runs across three availability zones. A cloud-networking failure removes one zone from service. The control plane remains available, but application replicas were concentrated on nodes in the affected zone, persistent volumes are zone-bound, and the cluster autoscaler cannot provision enough replacement capacity. Some applications become unavailable despite having multiple replicas.

**Goal:** design, inspect and validate multi-zone workload resilience while understanding the boundaries of Kubernetes scheduling, storage topology, networking, database quorum and capacity.

### Learning objectives

1. Identify node, rack, zone and region failure domains.
2. Understand zone labels and scheduler topology spread constraints.
3. Apply Pod anti-affinity and topology spread to replicated workloads.
4. Distinguish hard and soft placement requirements and scheduling tradeoffs.
5. Evaluate zone-local PVs, CSI topology, and StatefulSet failover.
6. Assess zone-loss capacity, autoscaling and traffic routing.
7. Build a zone-failure tabletop and production recovery runbook.

## 2. Failure-domain architecture

Assume a regional cluster with one API replica and one voting database member in each of three zones. Each voter writes to a separate zonal disk. If zone B becomes unreachable, a request succeeds only if the client can reach a healthy ingress, the ingress can route to a surviving API replica, and that replica can reach the database. A working Kubernetes API proves none of those paths.

**Design target for this chapter** — retain at least two Ready application replicas immediately after losing any single zone, before replacements start. The two remaining database voters must also be able to communicate, elect a leader and commit writes. Check these conditions separately. The stateless lab measures placement. Database recovery and regional disaster recovery require separate exercises.

### Failure domains

| Failure domain | Examples | Typical mitigation |
|---|---|---|
| Container / Pod | Crash, OOM, liveness restart | Multiple healthy replicas |
| Worker node | Hardware, OS, kubelet, runtime | Replicas on different nodes |
| Availability zone | Power/network/storage impairment | Replicas and capacity across zones |
| Region | Regional cloud outage | Separate regional DR architecture |
| Shared dependency | DNS, ingress, database, identity | Redundant dependency design |
| Human/change | Misconfiguration, bad rollout | Progressive delivery, backups, change gates |

**Key point:** multiple replicas on one worker or one zone do not provide protection against that worker or zone failing.

## 3. Scheduling primitives and design tradeoffs

### Topology spread constraints

A domain groups nodes with the same value for a topology key. For example, `topology.kubernetes.io/zone` groups nodes by zone. The scheduler counts Pods matching the constraint selector in the incoming Pod's namespace. Include the incoming Pod's labels in that selector. Scheduling counts and Ready replica counts answer different questions.

- With `DoNotSchedule`, add the incoming matching Pod to the candidate domain's count and subtract the **pre-placement global minimum**. Reject the candidate if this exceeds `maxSkew`. Other scheduling filters must also pass.
- With `ScheduleAnyway`, reducing skew is one scoring preference. Other scores can outweigh it.
- `minDomains` is valid only with `DoNotSchedule`. It defaults to one. When fewer eligible domains exist than requested, the global minimum becomes zero. Otherwise use the smallest matching count across eligible domains, including empty ones.
- `nodeAffinityPolicy` defaults to `Honor` for node selectors and required node affinity. `nodeTaintsPolicy` defaults to `Ignore` for spread calculations. Setting it to `Honor` accounts for tolerations. Ignoring taints for counting never grants permission to schedule onto a tainted node.

An eligible domain can have no free CPU. A failed zone may still have Node objects and count toward skew. Conversely, a pool scaled to zero can disappear from the scheduler's view. Check actual nodes, labels, taints and events. Scheduling rules do not move existing Pods back into balance after recovery.

### Pod anti-affinity

`requiredDuringSchedulingIgnoredDuringExecution` prevents placement alongside selected Pods in a topology domain. `preferredDuringSchedulingIgnoredDuringExecution` expresses a preference. For example, required hostname anti-affinity against the same application needs three distinct hostnames for three replicas. Three hosts can still share one zone. A surge replica may need a fourth host. The lab uses hard zone spread and preferred hostname anti-affinity so host separation can yield when capacity is tight.

### Storage topology

A dynamically provisioned PV may be tied to one zone. `WaitForFirstConsumer` volume binding helps coordinate scheduling and volume provisioning, but it **does not** make a zonal volume portable during a zone outage. Stateful HA typically requires application-level replication, appropriately designed storage, and a safe failover process.

## 4. Lab prerequisites and safety

Labs 1–3 and 5 inspect resources. Lab 4 creates a dedicated namespace and workloads. Labs 6–7 use local calculations and a tabletop. No lab deliberately interrupts a node or zone. Use an approved sandbox with Linux workers, Kubernetes 1.33 or newer for stable node inclusion policies, compatible kubectl and a single PowerShell session. Python 3 is optional for Lab 6.

```powershell
$ctx = kubectl config current-context
if ($LASTEXITCODE -ne 0 -or !$ctx) { throw "No cluster context" }
$ctx
kubectl --context $ctx version
kubectl --context $ctx get nodes -L topology.kubernetes.io/zone
kubectl --context $ctx auth can-i create namespaces
kubectl --context $ctx auth can-i create deployments.apps -n ch054
kubectl --context $ctx auth can-i create services -n ch054
kubectl --context $ctx auth can-i create poddisruptionbudgets.policy -n ch054
```

Verify the context against the sandbox inventory before continuing. Confirm permission to read the listed resources and delete the lab namespace. Stop before creating resources if permissions are missing. Verify zone labels against provider placement. Two usable zones allow a comparison. Three are needed for three replicas to meet the stated target. In a single zone, use the offline worksheet only.

## 5. Lab 1 — Inventory nodes, zones and workloads

```powershell
kubectl --context $ctx get nodes -L topology.kubernetes.io/zone
kubectl --context $ctx get nodes -L topology.kubernetes.io/region
function Get-Ch054Items {
    param([string[]]$Query)
    $raw = kubectl --context $ctx @Query -o json
    if ($LASTEXITCODE -ne 0) { throw "Inventory failed" }
    ($raw | ConvertFrom-Json).items
}
$nodes = @(Get-Ch054Items -Query @('get','nodes'))
foreach ($n in $nodes) {
    $ready = $n.status.conditions | Where-Object { $_.type -eq 'Ready' }
    [pscustomobject]@{
        Node = $n.metadata.name
        Zone = $n.metadata.labels.'topology.kubernetes.io/zone'
        Ready = $ready.status
        Cordoned = [bool]$n.spec.unschedulable
    }
}
kubectl --context $ctx get pods -A -o wide
kubectl --context $ctx get deployments,statefulsets -A
```

A missing Ready condition or zone is unknown. Verify labels, taints, worker-pool membership and allocatable resources before counting usable workers. Keep the helper function for Lab 5.

### Record

- number of Ready worker nodes in each zone;
- critical workloads with all replicas in one zone;
- singleton controllers or ingress endpoints;
- worker pools and instance-type availability;
- zone-specific storage and network dependencies.

## 6. Lab 2 — Review topology spread and anti-affinity

```powershell
kubectl --context $ctx get deployments,statefulsets -A
kubectl --context $ctx get pods -A -o wide
kubectl --context $ctx get pdb -A -o wide
```

For a selected workload, inspect just its scheduling fields. Substitute the namespace, kind and name.

```powershell
$raw = kubectl --context $ctx -n LAB_NAMESPACE get deployment WORKLOAD_NAME -o json
if ($LASTEXITCODE -ne 0) { throw "Check workload identity" }
$template = ($raw | ConvertFrom-Json).spec.template.spec
$template | Select-Object topologySpreadConstraints,affinity,nodeSelector,tolerations | ConvertTo-Json -Depth 20
$template.containers | Select-Object name,resources
```

### Predict where the third matching Pod can go

Assume hard zone spread with skew one, no other matching Pods beyond those shown and no competing scheduling restrictions.

| Existing counts | Minimum domains | Global minimum | Result |
|---|---:|---:|---|
| A=1, B=1, C=0 | 1 | 0 | Only C passes. If C is full the Pod waits. |
| A=1, B=1, C absent | 1 | 1 | A or B passes. A 2–1 split leaves one survivor in the worst case. |
| A=1, B=1, C absent | 3 | 0 | Neither passes. Adding to either gives skew two. |

With three eligible zones and one Pod in each, losing any zone leaves two. A PDB with `minAvailable: 2` can restrict subsequent voluntary evictions. It cannot prevent an outage or choose where a replacement lands.

## 7. Lab 3 — Inventory zonal storage and StatefulSet constraints

```powershell
kubectl --context $ctx get storageclasses -o wide
kubectl --context $ctx get pv -o wide
kubectl --context $ctx get pvc -A
kubectl --context $ctx get statefulsets -A -o wide
kubectl --context $ctx get csinodes
kubectl --context $ctx get csidrivers
```

For a selected PV, inspect `spec.nodeAffinity`, access modes, reclaim policy and CSI driver:

```powershell
$pv = "REPLACE_WITH_SELECTED_PV"
kubectl --context $ctx describe pv $pv
```

**Expected:** understand which volumes can attach only in specific zones and which applications depend on them. Do not detach, delete or rebind production PVs as a lab.

### DBRE acceptance questions

1. Does the database replicate across independent zones?
2. Can a surviving replica be safely promoted?
3. What happens to quorum if a zone is lost?
4. Are backups and restore targets available outside the affected zone?
5. Which replica or verified backup supplies the data for a new volume, and how much committed state could be lost?
6. What are the application's actual RPO and RTO?

Trace a StatefulSet ordinal to its PVC, bound PV, driver and allowed zones. Compare those with the storage provider's attachment rules. A replacement Pod normally reuses its claim. An empty new volume cannot recover existing data. Before promotion, verify the database's own membership, replication position and fencing of an isolated former writer.

## 8. Lab 4 — Deploy a topology-aware stateless service

Create the namespace once. Stop if it already exists. Keep its UID for cleanup. Save the following three resources as `ch054-app.yaml`.

```powershell
$created = kubectl --context $ctx create namespace ch054 -o json
if ($LASTEXITCODE -ne 0) { throw "Namespace creation failed" }
$labUid = ($created | ConvertFrom-Json).metadata.uid
if (!$labUid) { throw "Missing namespace UID" }
```

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: zone-aware-api
  namespace: ch054
spec:
  replicas: 3
  selector:
    matchLabels:
      app: zone-aware-api
  template:
    metadata:
      labels:
        app: zone-aware-api
    spec:
      automountServiceAccountToken: false
      nodeSelector:
        kubernetes.io/os: linux
      affinity:
        podAntiAffinity:
          preferredDuringSchedulingIgnoredDuringExecution:
            - weight: 100
              podAffinityTerm:
                topologyKey: kubernetes.io/hostname
                labelSelector:
                  matchLabels:
                    app: zone-aware-api
      topologySpreadConstraints:
        - maxSkew: 1
          minDomains: 1
          nodeAffinityPolicy: Honor
          nodeTaintsPolicy: Honor
          topologyKey: topology.kubernetes.io/zone
          whenUnsatisfiable: DoNotSchedule
          labelSelector:
            matchLabels:
              app: zone-aware-api
      containers:
        - name: web
          image: nginx:stable-alpine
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
  name: zone-aware-api
  namespace: ch054
spec:
  minAvailable: 2
  selector:
    matchLabels:
      app: zone-aware-api
---
apiVersion: v1
kind: Service
metadata:
  name: zone-aware-api
  namespace: ch054
spec:
  selector:
    app: zone-aware-api
  ports:
    - port: 80
      targetPort: 80
```

```powershell
kubectl --context $ctx create -f .\ch054-app.yaml
if ($LASTEXITCODE -ne 0) { throw "Inspect partial setup" }
kubectl --context $ctx -n ch054 rollout status deployment/zone-aware-api --timeout=180s
if ($LASTEXITCODE -ne 0) { throw "Inspect scheduling before scoring placement" }
$demoUid = kubectl --context $ctx --request-timeout=10s -n ch054 get deployment zone-aware-api -o jsonpath='{.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$demoUid) { throw 'Cannot pin the lab Deployment' }
kubectl --context $ctx -n ch054 get pods -o wide
kubectl --context $ctx -n ch054 get pdb zone-aware-api -o wide
kubectl --context $ctx -n ch054 get endpointslices -l kubernetes.io/service-name=zone-aware-api
```

The lab deliberately permits a 2–1 split on two zones. The image tag is mutable. Record the resolved image ID and pin an approved digest for repeatable runs. A successful rollout shows readiness at that moment. Verify the failure target separately. Continue in the original session. The owner check rejects lookalike Pods even if their labels match.

## 9. Lab 5 — Verify distribution and diagnose Pending replicas

```powershell
kubectl --context $ctx -n ch054 get pods -o wide
kubectl --context $ctx -n ch054 describe deployment zone-aware-api
kubectl --context $ctx -n ch054 get events --sort-by=.lastTimestamp
kubectl --context $ctx get nodes -L topology.kubernetes.io/zone
```

Refresh the node map and count only nonterminating Ready Pods on Ready nodes. Investigate missing labels or unknown nodes before using the result.

```powershell
function Test-Ch054Owners($items) {
    $raw = kubectl --context $ctx --request-timeout=10s -n ch054 get deployment zone-aware-api -o json
    if ($LASTEXITCODE -ne 0) { throw 'Cannot read Deployment' }
    $dep = $raw | ConvertFrom-Json
    if (!$demoUid -or $dep.metadata.uid -cne $demoUid -or $dep.metadata.deletionTimestamp -or
        $dep.spec.replicas -ne 3) { throw 'Deployment replaced, terminating or scaled' }
    $raw = kubectl --context $ctx --request-timeout=10s -n ch054 get replicasets -l app=zone-aware-api -o json
    if ($LASTEXITCODE -ne 0) { throw 'Cannot read ReplicaSets' }
    $owners = @(($raw | ConvertFrom-Json).items | Where-Object {
        $ref = @($_.metadata.ownerReferences | Where-Object controller -eq $true)
        !$_.metadata.deletionTimestamp -and $_.metadata.uid -and $ref.Count -eq 1 -and
            $ref[0].kind -ceq 'Deployment' -and $ref[0].uid -ceq $demoUid
    } | ForEach-Object { $_.metadata.uid })
    foreach ($item in $items) {
        $ref = @($item.metadata.ownerReferences | Where-Object controller -eq $true)
        if ($item.metadata.namespace -cne 'ch054' -or !$item.metadata.uid -or $ref.Count -ne 1 -or
            $ref[0].kind -cne 'ReplicaSet' -or $ref[0].uid -cnotin $owners) { throw 'Unverified Pod owner' }
    }
}
$zones = @{}
foreach ($n in (Get-Ch054Items -Query @('get','nodes'))) {
    $condition = @($n.status.conditions | Where-Object { $_.type -eq 'Ready' })
    if (!$n.metadata.deletionTimestamp -and $condition.Count -eq 1 -and $condition[0].status -eq 'True') {
        $zones[$n.metadata.name] = $n.metadata.labels.'topology.kubernetes.io/zone'
    }
}
$pods = @(Get-Ch054Items -Query @('-n','ch054','get','pods','-l','app=zone-aware-api'))
Test-Ch054Owners $pods
$rows = @(foreach ($p in $pods) {
    $node = $p.spec.nodeName
    $web = @($p.status.containerStatuses | Where-Object name -eq web)
    $zone = if ($node) { $zones[$node] } else { $null }
    $condition = @($p.status.conditions | Where-Object { $_.type -eq 'Ready' })
    [pscustomobject]@{
        Pod = $p.metadata.name
        Node = $node
        Zone = $zone
        ImageID = if ($web.Count -eq 1) { $web[0].imageID }
        Counted = [bool]($zone -and $web.Count -eq 1 -and $web[0].ready -and !$p.metadata.deletionTimestamp -and $condition.Count -eq 1 -and $condition[0].status -eq 'True')
    }
})
$rows | Format-Table Pod,Node,Zone,Counted
$rows | Select-Object Pod,ImageID
$healthy = @($rows | Where-Object { $_.Counted })
$healthy | Group-Object Zone -CaseSensitive | Select-Object Name,Count
if ($rows.Count -ne 3 -or $healthy.Count -ne 3) { throw "Investigate before scoring" }
$largest = ($healthy | Group-Object Zone -CaseSensitive | Measure-Object Count -Maximum).Maximum
$survivors = $healthy.Count - $largest
"Worst-case immediate survivors = $survivors"
if ($survivors -lt 2) { throw "Placement misses the two-survivor objective" }
```

A 1–1–1 placement passes this placement check. Repeat after rollout settles because the two API reads are separate snapshots. Include zones with zero replicas in the capacity worksheet. Verify EndpointSlice readiness, ingress health and client success separately.

### Troubleshooting

| Symptom | Likely cause | Investigation |
|---|---|---|
| Pods Pending | Hard spread cannot be satisfied | Scheduler events and eligible zones |
| All Pods in one zone | Missing labels or constraints | Node labels, Pod selector |
| Replicas not Ready | Image/probe/network issue | Pod describe, logs |
| No replacement capacity | Autoscaler/pool limit | Node groups, quotas, cloud capacity |
| Pod stuck attaching volume | Zonal PV restriction | PV node affinity and CSI |
| PDB blocks maintenance | Healthy replicas below minimum | PDB status and readiness |
| Traffic still fails | Ingress or endpoint routing | Service/EndpointSlice and LB health |

**Do not remove hard spread rules blindly.** Decide whether temporary concentration is acceptable under an approved degraded-mode policy.

## 10. Lab 6 — Calculate zone-loss capacity

Use **allocatable** CPU from the surviving nodes. Kubelet reservations already reflected in allocatable must not be deducted twice. For this simplified example, each zone has 16 allocatable cores. One core per zone is reserved in the worksheet for DaemonSet requests, leaving 15 for movable workloads. Assume all 30 cores of movable requests must be restored.

| State | Allocatable cores | DaemonSet requests | Movable requests | Margin |
|---|---:|---:|---:|---:|
| All three zones | 48 | 3 | 30 | +15 |
| Any two zones | 32 | 2 | 30 | 0 |
| Two zones plus 2 cores of rollout surge | 32 | 2 | 32 | −2 |

The two surviving API Pods must each handle 50% more traffic if demand stays fixed and traffic was and remains evenly balanced. Measure whether each can do so within the latency objective. CPU requests alone cannot establish that.

### Offline worksheet

Save as `zone_check.py` and run `python zone_check.py`. Each tuple gives the zone name, Ready replicas of the service, and net CPU in millicores after fixed local overhead. Demand covers all required movable workloads, including this service. The model assumes immediate loss of all replicas in one zone, no secondary failures and no scale-up.

```python
def zone_check(zones, demand, minimum=2, surge=0):
    if len(zones) < 2:
        raise ValueError("Use at least two zones")
    names = [z[0] for z in zones]
    if any(not isinstance(n, str) or not n.strip() or n != n.strip() for n in names) or len(set(names)) != len(names):
        raise ValueError("Use distinct nonempty zone names without surrounding spaces")
    values = [demand, minimum, surge]
    for _, ready, cpu in zones:
        values.extend([ready, cpu])
    if any(type(v) is not int or v < 0 for v in values) or minimum == 0:
        raise ValueError("Use nonnegative integers and a positive survivor target")
    total_ready = sum(z[1] for z in zones)
    total_cpu = sum(z[2] for z in zones)
    results = []
    for name, ready, cpu in zones:
        left = total_ready - ready
        margin = total_cpu - cpu - demand - surge
        results.append((name, left, margin, left >= minimum, margin >= 0))
    return results


if __name__ == "__main__":
    zones = [("A", 1, 15000), ("B", 1, 15000), ("C", 1, 15000)]
    for surge in (0, 2000):
        print("surge", surge, "lost zone, survivors, margin mCPU, survivor count met, CPU fits")
        for row in zone_check(zones, 30000, surge=surge):
            print(*row)
```

Expect two survivors in every row. The first run has zero margin and the surge run is short by 2,000 millicores. Change the replica counts to 2, 1 and 0. Losing A now fails the immediate survivor target even without surge. Zero margin means the arithmetic just fits. Require measured operating headroom and repeat the analysis for memory, per-node fit, Pod slots, volume limits, network capacity and IPs before approving maintenance.

### Capacity questions

1. Can surviving zones run the **required critical workload**, not necessarily every low-priority Pod?
2. Can the autoscaler add nodes in surviving zones quickly enough?
3. Are cloud quotas, instance types and subnet IPs sufficient?
4. Can affinity, spread and PV topology be satisfied on the remaining nodes? Which voluntary evictions are now blocked?
5. Are ingress, NAT, DNS, databases and storage independently resilient?
6. Does the cluster preserve latency and throughput SLOs at degraded capacity?

**Expected:** a capacity worksheet with normal, one-zone-loss and recovery states, plus an explicit degraded-mode policy.

## 11. Lab 7 — Availability-zone outage tabletop

**Scenario:** Zone B becomes unavailable. One of three API Pods, one of three database voters, and a zonal PV are lost. The remaining API Pods are Ready, but the autoscaler cannot provision replacement nodes because a subnet is out of IP addresses. A database client reports timeouts.

### Read-only investigation

```powershell
kubectl --context $ctx get nodes -L topology.kubernetes.io/zone
kubectl --context $ctx get pods -A -o wide
kubectl --context $ctx get pdb -A -o wide
kubectl --context $ctx get pvc -A
kubectl --context $ctx get pv
kubectl --context $ctx get events -A --sort-by=.lastTimestamp
```

If the API endpoint is impaired, use independent provider metrics and monitoring rather than assuming all applications have stopped.

### Response sequence

1. Declare incident and identify affected zone and customer SLIs.
2. Confirm surviving control-plane and etcd quorum separately from application health.
3. Identify unavailable Pods, zonal PVs, ingress endpoints and database voters.
4. Freeze unnecessary maintenance and preserve surviving database quorum.
5. Resolve subnet IP/capacity blockers or activate preapproved standby capacity.
6. Allow stateless replicas to recover within safe placement constraints.
7. For stateful workloads, execute DB-approved promotion/recovery; do not force-mount unavailable volumes.
8. Verify database reads/writes, replication and application request success.
9. Assess whether the recovered cluster can withstand another failure.
10. Document actual RTO, RPO, capacity gaps and prevention actions.

**Decision** — pause further disruptions. Two reachable voters out of three can retain majority only if they can communicate and commit. If the leader was lost, check election progress and database client routing before considering intervention. Verify the subnet used by the failed provisioning request and distinguish node addressing from CNI Pod address exhaustion. Free CPU cannot solve an address shortage. Require successful application transactions, replication within the agreed loss limit and restored spare capacity before resuming maintenance. Record unknowns rather than claiming zero data loss.

## 12. Multi-zone design patterns

### Stateless APIs

Deploy multiple replicas, topology spread, readiness probes, safe shutdown, PDBs and adequate surviving capacity. Validate load balancer health and cross-zone traffic routing.

### Stateful databases

Use database-native replication and quorum across zones, anti-affinity where feasible, verified backups and documented promotion. PV topology must match the database's recovery design.

### Ingress and networking

Ensure ingress controllers and load balancers span failure domains, backend endpoints update correctly, network policies remain functional, and DNS dependencies are not concentrated in one zone.

### Cluster autoscaler and node pools

Maintain capacity options in multiple zones, sufficient quotas/subnet IPs, compatible node images, and a defined time-to-recover objective. A scale-up mechanism is not a substitute for guaranteed spare capacity when recovery time is strict.

### Multi-region disaster recovery

A multi-zone regional cluster does not meet a regional disaster recovery objective. Cross-region replication, backups, DNS failover, infrastructure recreation and application consistency require a separate design.

## 13. Production zone-failure runbook

### Prepare

1. Map critical workloads, storage and node pools to zones.
2. Define tolerated failure domain and degraded-mode SLOs.
3. Verify placement policies, PDBs, replacement capacity and quotas.
4. Confirm DB quorum, failover and backup/restore procedures.
5. Validate ingress, DNS and observability independence.

### Respond

1. Identify zone failure and freeze maintenance.
2. Verify control-plane/etcd quorum and surviving nodes.
3. Check application readiness, endpoints and data replication.
4. Restore capacity in surviving zones if possible.
5. Recover stateful services through application-approved procedures.
6. Monitor error rate, latency, replication lag and resource pressure.

### Recover and close

1. Rebalance workloads only after the zone and storage are stable.
2. Validate data consistency and safe return of database members.
3. Confirm PDBs, topology spread and spare capacity are restored.
4. Record incident RTO/RPO, lost capacity, customer impact and corrective actions.

## 14. Acceptance checklist

- [ ] Node, zone, region and shared-dependency failure domains mapped.
- [ ] Worker nodes and critical Pods inventoried by zone.
- [ ] Topology spread and anti-affinity policies reviewed.
- [ ] Hard versus soft scheduling tradeoffs documented.
- [ ] Zonal PV and StatefulSet recovery constraints assessed.
- [ ] Staging Deployment and PDB created.
- [ ] Actual Pod-to-zone distribution verified.
- [ ] One-zone-loss capacity and autoscaler limits calculated.
- [ ] Zone outage tabletop and database recovery decisions completed.
- [ ] Application SLI, RPO and RTO acceptance criteria documented.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

## 15. Cleanup

Only run this for the dedicated namespace created in Lab 4. Verify no unrelated resources have been added. Namespace deletion removes all contents.

```powershell
kubectl --context $ctx -n ch054 get deployment,pdb,service,pods
$uid = kubectl --context $ctx get namespace ch054 -o jsonpath='{.metadata.uid}'
if ($LASTEXITCODE -ne 0 -or !$labUid -or $uid -ne $labUid) { throw "Check namespace identity" }
kubectl --context $ctx delete namespace ch054 --timeout=120s
```

Do not remove node zone labels, PVs, StorageClasses or shared node-pool settings as part of this lab. The read-only exercises created no resources.

**Status:** Draft — full runtime validation and independent technical review pending.

## 16. References

- [Running in multiple zones](https://kubernetes.io/docs/setup/best-practices/multiple-zones/)
- [Node allocatable and system reservations](https://kubernetes.io/docs/tasks/administer-cluster/reserve-compute-resources/)
- [Pod Topology Spread Constraints](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/)
- [Assigning Pods to Nodes](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/)
- [Storage Classes and Volume Binding](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [Persistent Volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [PodDisruptionBudgets](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [StatefulSets](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/)
- [Kubernetes Cluster Autoscaling](https://kubernetes.io/docs/concepts/cluster-administration/node-autoscaling/)

---

[← Previous · 053](053-poddisruptionbudgets-and-graceful-shutdown.md) · [Chapter index](../README.md) · [Next · Chapter 055 — High Availability Failure Simulation Project →](055-high-availability-failure-simulation-project.md)
