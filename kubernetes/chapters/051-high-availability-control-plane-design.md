# Chapter 051 — High Availability Control Plane Design

**Track:** Kubernetes Administration · **Part 11 — High Availability and Disaster Recovery**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes platform architects, cluster administrators  
**Prerequisites:** Chapters 006–010, 021–025, 046–050; kubectl, PowerShell 7.3+, Python 3.11+ and approved staging read access. Provider monitoring can substitute for hidden control-plane data.

## 1. Production scenario

A healthcare application platform must tolerate the loss of a control-plane VM or availability zone. The existing architecture has one stable API endpoint and three control-plane instances, but the team has not verified load-balancer health checks, etcd quorum placement, leader election, zone distribution or recovery procedures. A single control-plane outage must not turn into a prolonged management-plane outage or unsafe etcd recovery.

**Goal:** design, inspect and validate a highly available Kubernetes control plane with clearly defined failure domains, capacity assumptions, SLOs and recovery boundaries.

### Learning objectives

1. Explain redundant API servers, load balancing, scheduler and controller-manager leader election.
2. Compare stacked etcd and external etcd topologies.
3. Calculate quorum and fault tolerance for common etcd cluster sizes.
4. Assess availability-zone and network failure domains.
5. Inspect API health, component placement, leases and control-plane access.
6. Distinguish management-plane availability from application and data availability.
7. Build an HA acceptance plan, incident runbook and design decision record.

## 2. How requests reach cluster state

A stable endpoint gives clients one address even as API server instances change. The address can be backed by redundant load balancers. One DNS name alone says nothing about how many independent paths serve it.

```mermaid
flowchart TD
    Clients["Operators and kubelets"] --> LB["Stable API endpoint"]
    LB --> A["API server A"]
    LB --> B["API server B"]
    LB --> C["API server C"]
    A --> EA["etcd voter A"]
    B --> EB["etcd voter B"]
    C --> EC["etcd voter C"]
    EA <--> EB
    EB <--> EC
    EA <--> EC
```

This example shows the request path for three stacked kubeadm hosts, one per zone. Each API server uses its local etcd endpoint. The peer links carry consensus traffic. A successful state change needs a communicating majority of voters. Clients contact the API endpoint and do not participate in the etcd vote.

API servers normally serve requests concurrently. The scheduler and controller manager are separate API clients. In a typical HA installation, replicas of each component elect a leader for their own work. They observe and update objects through the API server. The scheduler does not write its bindings directly to etcd. The etcd Raft leader is a third, independent role.

**Follow one failure.** If the scheduler leader stops, a healthy API server may still accept a Pod. That Pod may wait for scheduling until a successor takes over. A failed API readiness probe, a growing unscheduled backlog and a lost etcd majority therefore call for different evidence.

## 3. Architecture choices and failure domains

| Dimension | Stacked etcd | External etcd |
|---|---|---|
| Placement | etcd co-located with control plane | Separate etcd hosts |
| Host count | Smaller footprint | More infrastructure |
| Failure coupling | Control-plane host and etcd member share fate | Separate fault domains possible |
| Operations | Simpler bootstrap, coupled maintenance | Independent etcd maintenance, more complexity |
| Recovery | Must consider both local control plane and etcd | Separate etcd and API tiers |
| Suitability | Common kubeadm HA pattern | Specialized large/strict isolation requirements |

A common stacked kubeadm design uses three control-plane hosts. An external design with three control-plane hosts and three separate etcd hosts uses six machines. Separate hosts reduce coupling only when their network, power, storage and maintenance dependencies are also understood. Moving etcd off the API hosts cannot compensate for a shared failing network.

Choose failure boundaries that match the requirement. A rack, zone and region are distinct design units. Measure peer round-trip time and disk synchronization latency under load. Cross-region consensus can increase commit latency and trigger election instability. Require a measured, supported design before stretching a cluster.

### Quorum arithmetic

For a stable membership of N voting members, the majority is `floor(N / 2) + 1`. The failure allowance is N minus that majority. Exclude non-voting learners. Do not recalculate N using only currently reachable members.

| Voting members | Quorum | Failures tolerated |
|---:|---:|---:|
| 1 | 1 | 0 |
| 2 | 2 | 0 |
| 3 | 2 | 1 |
| 4 | 3 | 1 |
| 5 | 3 | 2 |
| 7 | 4 | 3 |

A fourth voter raises quorum from two to three but leaves the failure allowance at one. A fifth raises the allowance to two. These counts assume the survivors can communicate and make progress. Three healthy processes split into three isolated groups cannot form a majority.

## 4. Lab prerequisites and guardrails

The seven labs combine read-only staging queries, an offline calculation and a tabletop. They do not stop services, disconnect zones, alter membership or restore snapshots. A live resilience test requires a separate controlled environment and recovery plan.

```powershell
kubectl config get-contexts
$ctx = (Read-Host 'Exact approved staging context').Trim()
if (!$ctx) { throw 'Context required' }
function Read-Ch051Cluster {
    & kubectl --context $ctx --request-timeout=15s @args
    if ($LASTEXITCODE -ne 0) { throw 'Record the failed query and inspect the cause' }
}
Read-Ch051Cluster config view --minify -o jsonpath='{.clusters[0].cluster.server}'
```

Confirm the endpoint against your cluster inventory. The wrapper stops on any nonzero exit. A denied auth can-i check therefore stops its block. Record the denial and run only independently authorized checks. Keep the context unchanged. Record UTC timestamps, client network, cluster type and evidence source. Redact private addresses and sensitive object details from shared reports. An unavailable query is an evidence gap. Continue with independent monitoring if the API is unavailable.

## 5. Lab 1 — Build a topology inventory

```powershell
Get-Date -AsUTC -Format o
Read-Ch051Cluster version
Read-Ch051Cluster get nodes -L topology.kubernetes.io/zone
Read-Ch051Cluster get nodes -l node-role.kubernetes.io/control-plane -o wide
Read-Ch051Cluster get nodes -l node-role.kubernetes.io/master -o wide
Read-Ch051Cluster -n kube-system get pods -o wide
```

The two label queries are discovery hints for modern and legacy naming. In self-managed clusters, corroborate static Pod mirror objects with the operator's host inventory and configured etcd endpoints. One mirror Pod does not prove a healthy voting member. External etcd hosts may never register as Kubernetes Nodes.

Managed control planes often hide hosts, Leases or etcd internals. Record the provider's documented availability model, tier, region, service commitments and incident escalation route. Mark unobservable details as provider-managed. Never infer the number of voters from the worker count or an empty query.

**Deliverable.** Map each API backend and voter to a host, zone and shared dependencies, with a source and date for each entry. Flag any zone assignment inferred only from a naming convention.

## 6. Lab 2 — Separate reachability, readiness and capacity

```powershell
Read-Ch051Cluster auth can-i get /livez
Read-Ch051Cluster auth can-i get /readyz
Read-Ch051Cluster get --raw=/livez
Read-Ch051Cluster get --raw=/readyz
Read-Ch051Cluster get --raw=/version
```

These raw requests use the chosen Kubernetes client connection. They do not disable TLS verification. For automated health probes, use the HTTP status code. Kubernetes reports 200 for a successful health check. Avoid exposing verbose diagnostics publicly.

| Observation | What it establishes | What remains unknown |
|---|---|---|
| TCP connection succeeds | A listener accepted the connection | TLS identity, readiness and ability to persist changes |
| Successful livez response | The responding API process passed its liveness checks | Whether it should receive traffic |
| Successful readyz response | The responding backend passed readiness at that time | Other backends, failover time and end-to-end write success |
| 401 or 403 | The check encountered an authentication or authorization boundary | Backend readiness |
| Timeout | The request did not complete in the available window | Whether DNS, routing, the load balancer, API server or a dependency was responsible |

Kubeadm's HA setup documents a TCP forwarding load balancer with a TCP check. Where the platform supports it, evaluate authenticated, TLS-verified readiness checks for routing. If the load balancer checks only TCP, add separate readiness and request monitoring. Verify target removal and re-entry thresholds, DNS resilience, endpoint certificate SANs and connectivity from worker and operator networks. Repeated calls through one endpoint can hit the same backend.

**Capacity exercise.** Three equal API servers each sustain 400 requests per second at the agreed latency target. Peak demand is 700 requests per second. Losing one leaves 800, giving 100 requests per second of spare capacity. If the design requires 20% above peak, the required capacity is 840. Hold the design despite surviving quorum. Validate these illustrative assumptions with representative traffic, retries, watches and shared etcd performance.

## 7. Lab 3 — Observe leader election and useful work

```powershell
Read-Ch051Cluster auth can-i list leases.coordination.k8s.io -n kube-system
Read-Ch051Cluster -n kube-system get leases
```

Confirm the lock names from the installation. The following common names may be unavailable on hosted clusters. Run only for visible locks.

```powershell
function Get-Ch051Election($lockName) {
    $lease = Read-Ch051Cluster -n kube-system get lease $lockName -o json | ConvertFrom-Json
    if (!$lease.metadata.uid -or $lease.metadata.deletionTimestamp -or
        $lease.metadata.name -cne $lockName -or !$lease.spec.holderIdentity -or !$lease.spec.renewTime) {
        throw "Incomplete election sample. Check the lock configuration and reacquisition."
    }
    [pscustomobject]@{
        ObservedUTC = [DateTimeOffset]::UtcNow
        Name = $lease.metadata.name
        UID = $lease.metadata.uid
        Holder = $lease.spec.holderIdentity
        Renewed = $lease.spec.renewTime
        DurationSeconds = $lease.spec.leaseDurationSeconds
        Transitions = $lease.spec.leaseTransitions
    }
}
$locks = @('kube-scheduler','kube-controller-manager')
$first = foreach ($lockName in $locks) { Get-Ch051Election $lockName }
Start-Sleep -Seconds 30
$second = foreach ($lockName in $locks) { Get-Ch051Election $lockName }
@($first) + @($second) | Format-List
foreach ($a in $first) {
    $b = @($second | Where-Object Name -CEQ $a.Name)
    if ($b.Count -ne 1 -or $b[0].UID -cne $a.UID) { throw 'Election lock replaced or missing. Rebaseline.' }
    $delta = ([DateTimeOffset]$b[0].Renewed - [DateTimeOffset]$a.Renewed).TotalSeconds
    if ($delta -le 0 -or $b[0].Holder -cne $a.Holder -or $b[0].Transitions -ne $a.Transitions) {
        Write-Warning "Investigate $($a.Name) timing or leadership changes before accepting continuity"
    }
}
Read-Ch051Cluster get pods -A --field-selector=status.phase=Pending -o wide
Read-Ch051Cluster get deployments -A
```

Compare each lock with its own earlier sample. A changed UID starts a new history. A different holder or an increased transition count warrants checking election logs and the duration of interrupted work. A renewal timestamp that advances under the same holder is evidence of lock renewal. Use the configured timings, clock synchronization and peer observations before declaring a failure. Thirty seconds is a sample interval only.

Look for recent successful scheduling and controller convergence. Distinguish Pods with no assigned node from already scheduled Pods waiting for images or storage. A healthy leader can still face unsatisfiable placement constraints. Node heartbeat Leases in kube-node-lease and API server identity Leases are different from these election locks. None identifies the etcd Raft leader.

## 8. Lab 4 — Test voter placement against zone loss

For a self-managed cluster, obtain an authorized membership inventory from the etcd operator. Match voting member IDs to infrastructure zones. Ask for evidence of leader stability, peer reachability, replication progress, disk latency and alarms. Protect TLS credentials and snapshots. Do not change membership for this exercise.

### Worksheet

| Voters in zones A, B, C | Quorum | Survivors after losing A, B, C respectively | Tolerates loss of any one zone? |
|---|---:|---|---|
| 1, 1, 1 | 2 | 2, 2, 2 | Yes |
| 2, 1, 0 | 2 | 1, 2, 3 | No, losing A breaks quorum |
| 2, 2, 1 | 3 | 3, 3, 4 | Yes |
| 3, 1, 1 | 3 | 2, 4, 4 | No, losing A breaks quorum |

Save the following as `zone_check.py`. Enter counts for independent zones including any zero-count zone in the design. It models a complete zone outage with all other voters healthy and mutually reachable.

```python
import argparse


def evaluate(counts):
    if not counts or any(type(n) is not int or n < 0 for n in counts) or sum(counts) == 0:
        raise ValueError("Supply nonnegative integer counts with at least one voter")
    total = sum(counts)
    quorum = total // 2 + 1
    remaining = [total - lost for lost in counts]
    return quorum, remaining, min(remaining) >= quorum


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Check one-zone voter loss")
    parser.add_argument("counts", type=int, nargs="+")
    args = parser.parse_args()
    try:
        quorum, survivors, safe = evaluate(args.counts)
    except ValueError as error:
        parser.error(str(error))
    print("Quorum", quorum)
    for index, count in enumerate(survivors, 1):
        print("Zone", index, "lost, survivors", count, "margin", count - quorum)
    print("PASS" if safe else "HOLD")
    raise SystemExit(0 if safe else 1)
```

```powershell
python .\zone_check.py 2 2 1
python .\zone_check.py 3 1 1
```

Run separately. The first prints PASS and the second intentionally prints HOLD. Exit 0 means the arithmetic passes, 1 means a modeled zone loss breaks quorum and 2 indicates invalid input. Verify the printed result too. A zero margin leaves no room for another unavailable voter.

### Reason through three additional cases

1. **Partition.** In a two-versus-one split of three voters, only the connected pair can commit after establishing a leader. In a two-versus-two-versus-one split of five, no group reaches three. A client reaching only the minority can experience an outage even when another partition has quorum.
2. **Concurrent maintenance.** With one voter already unavailable in a three-voter cluster, taking either survivor offline leaves one. Stop maintenance. In a five-voter cluster with one unavailable, losing two additional healthy voters in another zone leaves two. The worksheet assumed no prior failures.
3. **Loss of majority.** Distinguish a temporary connectivity loss from permanent loss of member data. Recover communication among the original majority where possible. If a majority cannot be recovered, escalate to the approved disaster recovery plan in [Chapter 052](052-etcd-operations-quorum-and-recovery.md). A normal membership change itself requires quorum.

Snapshot restore can discard writes after the recovery point. Plan for Kubernetes watches and informer caches using the version-specific etcd recovery guidance. Reconcile external resources and databases separately. With a healthy majority and one failed member, follow the member repair procedure.

## 9. Lab 5 — Evaluate application availability independently

```powershell
Read-Ch051Cluster get 'deployments,statefulsets' -A
Read-Ch051Cluster get pdb -A -o wide
Read-Ch051Cluster get pods -A -o wide
Read-Ch051Cluster get nodes -L topology.kubernetes.io/zone
Read-Ch051Cluster get pvc -A
Read-Ch051Cluster get pv
Read-Ch051Cluster get storageclasses
```

Select a critical Service. Compare its ready backends with their actual node zones and test the application's external route using approved monitoring.

```powershell
$ns = (Read-Host 'Application namespace').Trim()
$service = (Read-Host 'Service name').Trim()
if ($ns -cnotmatch '^[a-z0-9][a-z0-9-]*$' -or $service -cnotmatch '^[a-z0-9][a-z0-9-]*$') {
    throw 'Review namespace and Service name'
}
Read-Ch051Cluster -n $ns get service $service -o wide
Read-Ch051Cluster -n $ns get endpointslices -l "kubernetes.io/service-name=$service" -o wide
Read-Ch051Cluster -n $ns get pods -o wide
```

For each zone, remove its capacity on paper. Account for topology spread, anti-affinity, DaemonSet overhead, available IPs and volume node affinity. A PodDisruptionBudget can constrain voluntary eviction but cannot prevent zone failure. Existing traffic may continue during API loss while failed Pods cannot be replaced and routing information becomes stale.

**Database checkpoint.** If all three etcd voters occupy separate zones but the database has a single writer and only a zone-local volume, the Kubernetes majority does not supply a database failover path. Ask the database owner for independent replication, quorum, writer fencing, restore tests and recovery targets.

## 10. Lab 6 — Write the architecture decision

Use one row per failure objective. Mark a result unverified when it relies on unavailable information. Include the tested release, date, responsible owner and evidence location.

| Question | Required answer |
|---|---|
| Failure objective | Single host, single AZ or region failure? |
| Control-plane topology | Number of API servers and etcd voting members |
| API endpoint | LB, DNS, health check, TLS, client routing |
| etcd placement | Stacked/external, zones, quorum and latency |
| Component election | Scheduler/controller-manager redundancy |
| Capacity | Headroom after losing one component or zone |
| State protection | Snapshot frequency, restore test, RPO/RTO |
| Security | PKI ownership, API access, secrets and audit |
| Observability | API error rate, etcd leader changes, disk latency |
| Recovery | Runbook, owner, approvals and rollback limitations |

**Example decision.** Hold the proposed three-zone design. In the 1,1,1 layout the two surviving voters meet quorum, but the measured-capacity assumption in Lab 2 leaves a 40 requests-per-second shortfall against the design target. The platform owner must demonstrate sufficient surviving capacity and load-balancer failover. The database owner must independently validate writer recovery. Regional recovery remains outside this single-zone objective.

## 11. Lab 7 — Diagnose an intermittent outage

**Tabletop.** At 10:00 UTC zone A becomes unreachable in a three-zone stacked design. At 10:02 both surviving API backends report ready, while the load balancer still lists the failed target as healthy. The etcd operator confirms a stable leader and advancing committed revisions on the surviving pair. Existing requests mostly succeed, but deployment automation intermittently times out.

Before reading the response, identify the leading hypothesis, an alternative explanation and the action most likely to worsen the incident.

### Worked response

1. Freeze discretionary maintenance and record the customer impact. Two voters provide the required majority with no spare voter. Restarting either survivor risks losing quorum.
2. Prioritize the endpoint path. Compare target selection and connection failures from affected clients with DNS, load-balancer and backend data. A stale target is plausible. Check survivor saturation and zone-specific routing before assigning a root cause.
3. If the API responds, repeat the endpoint and election observations in Labs 2–3. If it does not, use independent telemetry, provider status and approved host logs. A failed kubectl query cannot establish that existing workloads have stopped.
4. Have the endpoint owner restore healthy routing through the supported process. Preserve the working etcd majority. Recover the failed member under the topology-specific procedure once the failure domain is understood.
5. Verify sustained API success from multiple client locations, scheduling and controller progress, restored redundancy, actual application transactions and data consistency. Escalate lost majority or suspected corruption to the etcd recovery owner.

The timeline has no verified recovery timestamp. Record recovery as pending. Do not equate the two-minute observation point with the recovery time objective (RTO) or infer a recovery point objective (RPO) from the voter count.

## 12. Control-plane HA monitoring and SLOs

| Signal | Why it matters | Example action |
|---|---|---|
| API server request success/latency | User and controller API availability | Investigate LB/API saturation |
| API server ready endpoints | Redundancy remaining | Restore unhealthy instance |
| etcd quorum/leader changes | Cluster state availability | Investigate member/network health |
| etcd disk fsync/commit latency | Consensus performance | Storage latency remediation |
| etcd DB size and alarms | Space exhaustion risk | Review compaction/defrag plan |
| Unscheduled Pod backlog | Placement control-loop health | Inspect leader and constraints |
| Controller reconciliation errors | Desired-state convergence | Controller logs/queues |
| Certificate expiration | API/component trust | Approved rotation |
| Node Lease freshness | Node-control communication | Node/API connectivity |
| App transaction SLIs | Customer availability | Workload-specific response |

**Illustrative API availability objective.** Over a rolling 30-day window, require at least 99.95% of scheduled authenticated readiness probes from the worker network to return HTTP 200 within two seconds. With one scheduled probe per minute there are 43,200 opportunities. The allowance is 21.6 failed probes, so 21 failures pass and 22 fail. For this example count missing probes as failures and separately alert on telemetry loss. Do not round the observed percentage before comparison.

Report by client location so a healthy zone cannot mask a failed one. A sampled probe objective cannot measure every request or prove successful persistence. Pair it with authorized write-path evidence, admission success, scheduling delay, reconciliation time and a separate customer transaction objective. Managed clusters may expose only provider-level signals. State the resulting limits.

## 13. Production incident runbook

### Detect and scope

1. Confirm API request failures, LB health, component alerts and user impact.
2. Identify affected zone/host and whether failures are isolated or regional.
3. Correlate API, etcd, controller-manager, scheduler and network metrics.
4. Determine whether applications continue serving despite management-plane disruption.

### Contain

1. Freeze nonessential cluster changes and maintenance.
2. Protect surviving etcd quorum. Do not restart healthy voters.
3. Avoid broad node deletions, forced Pod deletion or unreviewed etcd member edits.
4. Ensure incident communications distinguish API unavailability from application outage.

### Recover

1. Restore LB target health or API server connectivity if the API tier is at fault.
2. For etcd issues, follow the **topology-specific** member recovery or disaster-recovery procedure.
3. Reestablish controller/scheduler leadership and API readiness.
4. Validate Pod scheduling, Node health and reconciliation.
5. Check workload SLIs, storage, ingress and data consistency.

### Close

Record failure domain, quorum evidence, measured recovery and data loss against RTO/RPO, API error budget, component versions, configuration changes, rollback decisions and follow-up architecture actions.

## 14. Failure and recovery matrix

| Failure | Expected HA behavior | Risk / recovery |
|---|---|---|
| One API server fails | LB routes to healthy servers | Check remaining capacity and readiness |
| Scheduler leader fails | New leader elected | Temporary scheduling delay |
| Controller-manager leader fails | New leader elected | Temporary reconciliation delay |
| One of three etcd voters fails | Quorum remains with two | Protect both survivors and restore redundancy |
| Two of three etcd voters fail | Quorum lost | Recover the original majority if possible, otherwise assess disaster recovery |
| One of three zones fails with one voter per zone | Two connected healthy voters retain quorum | Worker and storage capacity still required |
| LB fails | API endpoint unavailable | Redundant LB design/recovery |
| API server cert expires | Clients may reject TLS | Approved PKI rotation |
| Region fails | Regional cluster unavailable | Separate multi-region DR design |

## 15. Acceptance checklist

- [ ] Control-plane ownership and topology documented.
- [ ] Stable API endpoint and LB HA design reviewed.
- [ ] API server readiness and connectivity inspected.
- [ ] Scheduler/controller-manager leader election assessed.
- [ ] Stacked versus external etcd tradeoffs documented.
- [ ] Quorum arithmetic and AZ failure tolerance validated.
- [ ] etcd backup and restore test requirements recorded.
- [ ] Worker, storage and application HA assessed separately.
- [ ] HA monitoring signals and escalation ownership defined.
- [ ] Control-plane outage tabletop completed.
- [ ] RTO/RPO, runbook and design decision record produced.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft — full runtime validation and independent technical review pending.

## 16. References

- [Kubernetes HA Topology Options](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/ha-topology/)
- [Creating Highly Available Clusters with kubeadm](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/high-availability/)
- [Operating etcd Clusters](https://kubernetes.io/docs/tasks/administer-cluster/configure-upgrade-etcd/)
- [Kubernetes Components](https://kubernetes.io/docs/concepts/overview/components/)
- [Kubernetes Leases](https://kubernetes.io/docs/concepts/architecture/leases/)
- [Kubernetes API health checks](https://kubernetes.io/docs/reference/using-api/health-checks/)
- [etcd quorum and failure tolerance](https://etcd.io/docs/v3.6/faq/)
- [etcd failure modes](https://etcd.io/docs/v3.6/op-guide/failures/)
- [etcd disaster recovery and revision handling](https://etcd.io/docs/v3.6/op-guide/recovery/)

---

[← Previous · 050](050-cluster-upgrade-and-maintenance-project.md) · [Chapter index](../README.md) · [Next · Chapter 052 — etcd Operations, Quorum and Recovery →](052-etcd-operations-quorum-and-recovery.md)
