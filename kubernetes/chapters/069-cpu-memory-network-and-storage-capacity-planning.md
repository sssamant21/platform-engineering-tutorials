# Chapter 069 — CPU, Memory, Network and Storage Capacity Planning

**Track:** Kubernetes Administration · **Part 14 — Autoscaling and Capacity Management**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, cloud and platform engineers  
**Prerequisites:** Chapters 024–025 and 066–068; kubectl; Windows PowerShell; Prometheus/Grafana or equivalent monitoring; approved read-only cluster access

## 1. Production scenario

A Kubernetes platform hosts API services, background workers and stateful data services. During a traffic spike, HPA increases API replicas but several Pods remain Pending. Node CPU usage appears moderate, yet the scheduler reports insufficient CPU. Some nodes experience memory pressure; a data pipeline encounters high disk latency; and a cluster running AWS VPC CNI approaches its Pod IP capacity.

**Goal:** create a defensible, multi-dimensional capacity plan that translates observed workloads, Kubernetes scheduling requests, failure-zone resilience and cloud infrastructure limits into actionable headroom and scaling decisions.

### Learning objectives

1. Distinguish node capacity, allocatable resources, requests, limits and observed usage.
2. Model CPU scheduling, throttling, overcommit and burst capacity.
3. Plan memory headroom, eviction thresholds, OOM risk and working-set growth.
4. Calculate Pod density, CNI IP/ENI constraints and network bandwidth needs.
5. Evaluate storage capacity, IOPS, throughput, latency and volume topology.
6. Forecast demand, define SLO-driven headroom and model zone/node failures.
7. Connect HPA, VPA and node autoscaling to real capacity constraints.
8. Design safe capacity controls for PostgreSQL, MongoDB, Elasticsearch, Redis and Kafka.
9. Produce an auditable capacity report and acceptance checklist.

## 2. Capacity dimensions and failure modes

Start with three separate questions. Can the scheduler place each Pod? Can the running system meet its service level objective (SLO)? Can it still do so during the agreed failure scenario? A positive answer to one does not establish the others.

| Decision | Evidence | Common mistake |
|---|---|---|
| Admit a Pod | ReplicaSet events, quota, LimitRange and admitted spec | Assuming a rejected creation will appear as a Pending Pod |
| Place a Pod | Effective requests, allocatable, slots, topology and taints | Pooling free resources across nodes |
| Start a Pod | CNI allocation, volume attachment and image pulls | Interpreting every Pending Pod as a CPU shortage |
| Sustain traffic | Latency, errors, working set, throttling, I/O and connections | Using average CPU as a proxy for service health |
| Survive disruption | Surviving placements, data availability, quotas and recovery time | Counting replacement nodes before they become usable |

## 3. Lab 1 — Inventory cluster and node capacity

Use one PowerShell session. Select a read-only context and verify the API endpoint and namespace before collecting evidence. Skip cluster-wide queries outside your permissions and record missing data. The worked examples are independent scenarios unless explicitly linked.

```powershell
kubectl config get-contexts
$lab = Read-Host 'Approved cluster context'
$ns = Read-Host 'Workload namespace'
if ([string]::IsNullOrWhiteSpace($lab) -or [string]::IsNullOrWhiteSpace($ns)) { throw 'Context and namespace required' }
kubectl --context $lab cluster-info
if ($LASTEXITCODE -ne 0) { throw 'Check cluster access' }
Get-Date -Format o
kubectl --context $lab get nodes -L topology.kubernetes.io/zone -o wide
kubectl --context $lab top nodes
kubectl --context $lab -n $ns get pods -o wide
kubectl --context $lab -n $ns get events '--sort-by=.metadata.creationTimestamp'
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
```

`kubectl top` needs a working resource metrics API. Missing samples mean unknown usage. Events expire and can combine repeated occurrences. Keep time-series history for trends.

### Node capacity versus allocatable

| Concept | Meaning |
|---|---|
| Capacity | Total resource capacity reported by kubelet |
| Allocatable | Resource budget available for Pods after reservations |
| Requests | Scheduler reservation used for placement |
| Limits | Runtime enforcement ceilings where applicable |
| Usage | Measured consumption at a specific time |
| Headroom | Remaining usable capacity after policy and failure reserve |

```powershell
kubectl --context $lab get nodes -o 'custom-columns=NAME:.metadata.name,CPU_CAP:.status.capacity.cpu,CPU_ALLOC:.status.allocatable.cpu,MEM_CAP:.status.capacity.memory,MEM_ALLOC:.status.allocatable.memory,PODS_ALLOC:.status.allocatable.pods'
```

Record individual nodes by pool and zone. Start with allocatable. Kubelet reservations already reflected there must not be subtracted again. Subtract effective requests for all assigned active Pods, including system Pods and DaemonSets, exactly once. Track cordoned and unhealthy nodes separately from capacity eligible for new placements.

## 4. Lab 2 — Calculate CPU requests and utilization

```powershell
$node = Read-Host 'Node name from inventory'
if ([string]::IsNullOrWhiteSpace($node)) { throw 'Node required' }
kubectl --context $lab -n $ns get 'deployments,statefulsets,daemonsets' -o wide
kubectl --context $lab -n $ns get pods -o 'custom-columns=NAME:.metadata.name,NODE:.spec.nodeName,PHASE:.status.phase'
kubectl --context $lab -n $ns top pods --containers
kubectl --context $lab describe node $node
```

### Which request counts?

Use admitted Pod specs, including injected containers and defaults. For each resource, compute the largest concurrent request during initialization and compare it with the sum for the steady state. Add Pod overhead to the larger value. A restartable init sidecar continues running alongside later init containers and the application. Where supported, an explicit Pod-level request replaces the container aggregation for that resource before overhead.

For example, a 100m sidecar starts before an 800m migration init container. The app requests 500m and Pod overhead is 20m. Initialization requires 900m and normal operation requires 600m. The effective request remains 920m after startup. A CPU request of 1000m equals one CPU. Use the same phase comparison independently for memory.

### CPU capacity model

```text
Node allocatable CPU: 7.5 cores
System / DaemonSet Pod requests: 0.8 cores
Application Pod requests: 5.9 cores
Remaining schedulable request headroom: 0.8 cores
```

A node may show 40% actual CPU usage but still be unable to schedule a Pod requesting 1 core because the scheduler evaluates requests and placement constraints.

The 920m example also fails to fit by 120m. Check the node's Allocated resources table against the following optional scheduler metric. It sums bound Pod CPU requests in cores. The Kubernetes 1.37 scheduler uses the plural unit "cores" here. The kube-state-metrics allocatable query in Chapter 068 uses "core". Check the scheduler resource metrics endpoint and scrape coverage separately from kube-state-metrics. An absent series could mean missing telemetry. Inspect the exported resource and unit labels before use.

```promql
sum by (node) (kube_pod_resource_request{resource="cpu",unit="cores",node!=""})
```

### Check a placement decision

For a second check, use integer millicores from the same admitted workload and Node snapshot. The result is a CPU-only fit test for the next Pod. It assumes the existing 6,700m excludes the candidate. If the Pod is already assigned, remove its existing request from the baseline before testing a replacement.

```powershell
$allocatableMilli = 7500
$assignedMilli = 800 + 5900
$initPeakMilli = 100 + 800
$steadyMilli = 100 + 500
$podMilli = [Math]::Max($initPeakMilli, $steadyMilli) + 20
$freeBeforeMilli = $allocatableMilli - $assignedMilli
$remainingMilli = $freeBeforeMilli - $podMilli
[pscustomobject]@{
    FreeBeforeMilli = $freeBeforeMilli
    RequestMilli = $podMilli
    AdditionalIdenticalPodsByCPU = [Math]::Floor([Math]::Max(0, $freeBeforeMilli) / $podMilli)
    FitsCPU = ($remainingMilli -ge 0)
    ShortfallMilli = [Math]::Max(0, -$remainingMilli)
}
```

Expect 800m free before placement, 920m requested, zero additional identical Pods by CPU and a 120m shortfall. For several nodes, sum the per-node whole-Pod counts after filtering eligibility. Pooling free millicores before rounding can overstate capacity. If the old and new Pods overlap during a rollout, include both in the peak calculation. Repeat the check for memory and available Pod slots on each eligible node.

### CPU throttling investigation

Record the observation time and node identity. Separate allocatable inventory from capacity currently usable for new Pods. Exclude cordoned, unavailable and ineligible nodes when modeling new placements. For all queries, select a single cluster with deduplicated sources. Filter to the relevant scrape job if several jobs export the same metrics. The first expression below gives average cores over five minutes. The second gives the fraction of enforcement periods with throttling. For example, 30 throttled periods out of 200 means 15% of periods saw throttling. Inspect only series with positive period rates.

CPU throttling is associated with CPU quota enforcement, not simply high CPU utilization. Compare CPU demand, limits and throttling metrics.

```promql
sum by (namespace, pod, container) (
  rate(container_cpu_usage_seconds_total{namespace!="",pod!="",container!="",container!="POD"}[5m])
)
```

```promql
sum by (namespace, pod, container) (
  rate(container_cpu_cfs_throttled_periods_total{namespace!="",pod!="",container!="",container!="POD"}[5m])
)
/
(
  sum by (namespace, pod, container) (
    rate(container_cpu_cfs_periods_total{namespace!="",pod!="",container!="",container!="POD"}[5m])
  ) > 0
)
```

Metric availability and labels depend on the container runtime and monitoring pipeline. Throttled-period ratio alone does not quantify lost CPU time or prove customer impact.

**Expected:** separate request saturation, actual CPU saturation and CPU limit throttling.

## 5. Lab 3 — Model memory capacity and eviction risk

```powershell
kubectl --context $lab top nodes
kubectl --context $lab -n $ns top pods --containers
kubectl --context $lab describe node $node
kubectl --context $lab get nodes -o wide
kubectl --context $lab -n $ns get events '--sort-by=.metadata.creationTimestamp'
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
```

### Memory model

```text
Node allocatable memory: 30 GiB
System / DaemonSet requests: 2 GiB
Application requests: 24 GiB
Schedulable request headroom: 4 GiB

Observed concurrent Pod working set peak: 28 GiB
Eviction risk: requires node-level evidence
```

The 4 GiB is request headroom. Subtracting 28 GiB from allocatable gives no reliable eviction margin. For a simplified Linux example without hugepages, take node capacity of 32 GiB and a node-wide working set of 31.25 GiB at the same instant, including host activity. The kubelet's `memory.available` signal is about 768 MiB. With a hypothetical hard threshold of 1 GiB, the signal is 256 MiB below that threshold. Check actual kubelet settings, event timing and reclamation. The signal alone cannot tell you which Pod will be evicted.

### Memory-specific cautions

- A process can wait for CPU time. A failed memory allocation can lead to an OOM kill.
- Requests affect scheduling and eviction priority; limits can trigger container OOM.
- Page cache and reclaimable memory require careful interpretation.
- `kubectl top` is a point-in-time snapshot, not peak usage history.
- Node-level `MemoryPressure` and container `OOMKilled` are different failure modes.
- Bursty workloads need peak-aware sizing and sufficient failover reserve.

### Prometheus example

```promql
sum by (namespace, pod, container) (
  container_memory_working_set_bytes{namespace!="",pod!="",container!="",container!="POD"}
)
```

The query returns a current working-set estimate in bytes. To capture a concurrent node peak, first sum the relevant Pod series at each timestamp and then take the maximum over time. Adding independent container peaks can exaggerate demand. Use a separate node-level signal for host pressure. Inspect termination reasons, memory limits and node events to distinguish a container limit breach from a node-wide OOM or eviction.

## 6. Lab 4 — Pod density and scheduling fragmentation

```powershell
kubectl --context $lab get nodes -o 'custom-columns=NAME:.metadata.name,PODS_ALLOC:.status.allocatable.pods'
kubectl --context $lab get pods -A -o wide
kubectl --context $lab -n $ns get events '--sort-by=.metadata.creationTimestamp'
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
kubectl --context $lab get daemonsets -A
```

### Pod density constraints

1. Kubelet `maxPods` and node allocatable Pod count.
2. CNI IP address allocation and per-instance interface limits.
3. CPU/memory request fragmentation.
4. DaemonSet overhead on each additional node.
5. Taints, selectors, topology spread and affinity.
6. PVC/volume attachment limits and zone placement.
7. OS and runtime limits, including PID and conntrack capacity.

### Placement exercise

A replica requests 500m and 2 GiB. Node A has 1500m and 1 GiB free in its request budget. Node B has 400m and 6 GiB free. Neither fits. If a new node offers 3200m, 12 GiB, eight Pod slots and five usable Pod addresses after overhead, the simple upper bound is min(6, 6, 8, 5) = 5 replicas. Twelve replicas require at least three such nodes. Recheck per-zone rules. IP readiness here is an operational constraint that the scheduler may not directly observe.

## 7. Lab 5 — Network bandwidth, packets and IP capacity

### Network capacity checklist

| Dimension | Measurement |
|---|---|
| Throughput | Bytes/s ingress and egress |
| Packet rate | Packets/s and drops |
| Connections | Active connections and conntrack usage |
| Latency | Pod-to-Pod, Pod-to-Service, external dependencies |
| Errors | Retransmits, interface drops, CNI failures |
| IP capacity | Available subnet IPs and Pod IP allocation |
| DNS | CoreDNS queries, latency, errors and upstream timeouts |

```powershell
kubectl --context $lab -n kube-system get pods -o wide
kubectl --context $lab get nodes -o wide
kubectl --context $lab get pods -A -o wide
kubectl --context $lab -n $ns get events '--sort-by=.metadata.creationTimestamp'
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
```

### Estimate the traffic envelope

At 2500 requests/s with a 40 KiB response, egress payload is 102,400,000 bytes/s or 819.2 Mbit/s in decimal units. A hypothetical 20% allowance for overhead and retries raises the estimate to 983.04 Mbit/s. On a measured 1 Gbit/s path that leaves only 16.96 Mbit/s. Validate with the real traffic mix. Model ingress, replication and recovery traffic separately. At 1000 payload bytes per packet the response stream alone would need about 102,400 packets/s before overhead.

### Prometheus network examples

Read the results as receive bytes/s, transmit bytes/s and receive errors/s respectively. Inspect interface labels before summing. Select the intended data interfaces and exclude duplicate network namespace observations. Host-network Pods may share node counters. Summing both ends of an internal transfer counts the same payload twice.

```promql
sum by (namespace, pod) (
  rate(container_network_receive_bytes_total{namespace!="",pod!="",interface!="lo"}[5m])
)
```

```promql
sum by (namespace, pod) (
  rate(container_network_transmit_bytes_total{namespace!="",pod!="",interface!="lo"}[5m])
)
```

```promql
sum by (namespace, pod) (
  rate(container_network_receive_errors_total{namespace!="",pod!="",interface!="lo"}[5m])
)
```

### EKS and AKS notes

- **EKS** with VPC CNI IPv4 prefix delegation needs contiguous /28 blocks. Sixteen scattered free addresses need not form a usable prefix. Budget node addresses, warm allocations, rollout surge and zone recovery separately.
- **AKS** with Azure CNI Overlay uses a separate Pod address space. Check both the Pod CIDR and node subnet, plus VM scale set limits and routing. Determine the actual networking mode before using any per-Pod subnet calculation.
- Network bandwidth is instance-dependent and shared across workload traffic, storage and cluster operations.
- High packet rate or conntrack exhaustion can degrade services even below nominal byte-throughput limits.

**Expected:** network capacity assessment includes IP availability, packets and connections, not bandwidth alone.

## 8. Lab 6 — Storage capacity, IOPS, throughput and latency

```powershell
kubectl --context $lab get storageclasses
kubectl --context $lab get pv
kubectl --context $lab get pvc -A
kubectl --context $lab get pods -A -o wide
kubectl --context $lab -n $ns get events '--sort-by=.metadata.creationTimestamp'
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
```

### Storage capacity dimensions

| Dimension | Impact |
|---|---|
| Volume bytes | Data retention and free-space reserve |
| IOPS | Small random reads/writes |
| Throughput | Sequential transfer, snapshots, merges |
| Latency | Query/transaction response time |
| Queue depth | Storage saturation and waiting I/O |
| Volume attachments | Pod scheduling and failover |
| Zone topology | Stateful placement and recovery |
| Snapshot/backup capacity | Recovery and data protection |

### Space and time to exhaustion

A 1000 GiB volume holds 650 GiB. Reserve 150 GiB for operational headroom and 80 GiB for temporary merge files. At 10 GiB/day net growth, (1000 − 650 − 150 − 80) / 10 = 12 days until the planned boundary. With five days to expand and verify, start by day seven at the latest under these assumptions. Recalculate for growth spikes and recovery. PVC requested capacity alone cannot tell you filesystem free space.

Track local ephemeral storage separately. Container logs, writable layers and disk-backed `emptyDir` consume node storage. A memory-backed `emptyDir` counts toward memory usage. Inspect inode availability, DiskPressure and ephemeral-storage requests. For supported storage drivers, `WaitForFirstConsumer` can align initial provisioning with Pod placement. It cannot move an existing zonal disk to another zone.

### Throughput and IOPS illustration

```text
Average I/O size = 16 KiB
Demand = 4,000 IOPS
Approximate data rate = 4,000 × 16 KiB = 62.5 MiB/s

A disk rated for 5,000 IOPS but only 50 MiB/s throughput
may saturate throughput before reaching its IOPS limit.
```

At fixed 16 KiB per operation, 50 MiB/s permits only 3200 IOPS, 800 below demand. Check the lower of volume and instance throughput, then correlate queue depth with p99 latency. These are illustrative figures. Real storage limits vary by cloud volume, provisioned performance, instance caps, queueing and workload pattern.

**Expected:** identify which resource is the binding constraint rather than interpreting free disk space as sufficient storage capacity.

## 9. Lab 7 — Stateful datastore capacity planning

### PostgreSQL

- CPU, memory and shared buffers versus OS page cache.
- Connection pool size and query concurrency.
- WAL generation, retention and replication slots.
- Storage latency, checkpoints, vacuum and failover reserve.
- PVC topology and recovery time.

### MongoDB

- WiredTiger cache, working set and memory headroom.
- Oplog retention, replication lag and disk capacity.
- Journal and checkpoint I/O.
- Replica set quorum and failover placement.

### Elasticsearch / OpenSearch

- Heap versus filesystem cache.
- Shard count/size, merge and recovery I/O.
- Query concurrency and thread-pool rejections.
- Disk watermark headroom and replica placement.
- Capacity to recover after a node/zone failure.

### Redis

- Memory fragmentation, eviction policy and persistence overhead.
- CPU saturation on command execution paths.
- Replica/sentinel/cluster topology and failover.
- Headroom for fork, snapshot or AOF rewrite.

### Kafka

- Partition count, broker CPU/network and disk throughput.
- Replication factor and inter-broker replication bandwidth.
- Retention, ISR health and recovery capacity.
- Zone-aware placement and broker failure reserve.

### Dependency gate

Suppose a database allows 500 connections. Reserve 50 for operations and 90 for other clients. At 24 API replicas, four surge Pods and two terminating Pods still connected, 360 / 30 = 12 connections per Pod. Two independent worker pools per Pod get six each with an equal split. Treat this as a ceiling. Test queue waits, transaction latency and failover capacity before approving higher concurrency.

## 10. Lab 8 — Forecast growth and reserve headroom

### Forecasting model

```text
Current peak demand = 60 vCPU
Expected growth over 6 months = 30%
Forecast peak = 60 × 1.30 = 78 vCPU

Planned usable capacity = 110 vCPU
Headroom after forecast peak = 110 - 78 = 32 vCPU
Headroom fraction = 32 / 110 = 29.1%
```

This is a runtime forecast using tested sustainable throughput expressed in equivalent CPU cores. Build a separate placement forecast using requests. Do not subtract the same failure reserve twice.

| Six-month growth | Peak CPU demand | Spare out of 110 | Spare fraction |
|---|---:|---:|---:|
| 10% | 66 | 44 | 40.0% |
| 30% | 78 | 32 | 29.1% |
| 50% | 90 | 20 | 18.2% |

A policy requiring 25% spare after forecast demand needs at least 78 / 0.75 = 104 usable cores in the central case and 120 in the high case. Round up to feasible node shapes and repeat for memory and other constraints. The growth rates are examples. Use measured trends, known launches, batch schedules and confidence ranges.

### Required forecasts

1. Normal weekday demand.
2. Peak hour and burst demand.
3. Batch/ingestion overlap.
4. Rolling upgrade surge.
5. One-node and one-zone failure.
6. Seasonal or release-driven growth.
7. Backup, reindex and recovery operations.
8. Cloud quota and budget constraints.

**Expected:** a forecast with assumptions, sensitivity analysis and refresh cadence.

## 11. Lab 9 — Zone failure and N+1 resilience planning

Assume a three-zone cluster with 30 vCPU usable per zone and peak demand of 55 vCPU.

```text
Normal total usable capacity = 3 × 30 = 90 vCPU
After one zone fails = 2 × 30 = 60 vCPU
Peak demand = 55 vCPU
Remaining after zone loss = 5 vCPU
```

The arithmetic indicates potential capacity, but workload placement, Pod IPs, storage zone constraints, PDBs and actual node allocatable resources still determine recoverability.

### Compare failure scenarios

Assume each zone has three nodes providing 10 usable cores each. Losing one node leaves 80 cores and 25 spare at peak. Losing a zone leaves only 5 / 60 = 8.3% spare. If the service requires 15% spare during zone loss, the two surviving zones need 55 / 0.85 ≈ 64.71 cores together. For equal zones and whole 10-core nodes, round up to four nodes per zone. If a concurrent rollout adds 8 cores of load, the original 60-core plan falls short by 3 cores. Decide whether rollouts must stop during failover.

### Resilience checks

- Can replacement Pods schedule in surviving zones?
- Do anti-affinity/topology rules block placement?
- Are subnet IPs and cloud quotas sufficient?
- Can stateful PVCs attach or replicate across zones?
- Does the load balancer rebalance traffic?
- Can databases preserve quorum and write durability?
- Does the autoscaler provision quickly enough for the SLO?

**Expected:** failure headroom is validated through placement and dependency constraints, not only aggregate CPU.

## 12. Lab 10 — HPA, VPA and node autoscaler coordination

```powershell
kubectl --context $lab get hpa -A
kubectl --context $lab get vpa -A
kubectl --context $lab get nodes -o wide
kubectl --context $lab get pods -A '--field-selector=status.phase=Pending'
kubectl --context $lab -n $ns get events '--sort-by=.metadata.creationTimestamp'
if ($LASTEXITCODE -ne 0) { Write-Warning "Event query failed. Record missing evidence instead of an empty history." }
```

The VPA command requires the VPA CRD; skip if not installed.

### Control-loop interactions

| Controller | Changes | Capacity implication |
|---|---|---|
| HPA | Replica count | More Pods and dependency connections |
| VPA | Resource requests | Changes Pod scheduling footprint |
| Cluster Autoscaler | Node group size | Adds/removes nodes |
| Karpenter | NodeClaims and nodes | Dynamic instance provisioning |

A Deployment at 24 desired replicas with 25% maxSurge permits six surge replicas. At 500m each, budget 15 cores for 30 Pods. A VPA adjustment to 750m raises that to 22.5 cores once all 30 use the new request. Track terminating Pods separately while they still consume resources. During transition, sum the actual old and new requests. Recheck HPA utilization targets when requests change and compare node startup time against the burst duration.

## 13. Lab 11 — Capacity incident tabletop

**Scenario:** an application rollout coincides with a batch ingestion job. HPA scales from 12 to 24 Pods. CPU usage averages 55%, but eight Pods remain Pending due to memory requests. Redis memory usage is near its limit, Elasticsearch merges saturate disk throughput, and a zone has only a few remaining subnet IPs.

### Investigation tasks

1. Capture customer SLIs and incident scope.
2. Compare CPU requests/usage and memory requests/usage.
3. Identify scheduler constraints for Pending Pods.
4. Inspect network IP availability and CNI health.
5. Correlate storage IOPS, throughput and latency.
6. Evaluate Redis and Elasticsearch bottlenecks.
7. Model capacity after a node/zone failure.
8. Choose safe mitigation with approver and rollback.
9. Verify recovery across applications and data services.
10. Document preventive headroom and alert thresholds.

### Worked decision

Confirm the eight Pods have an unschedulable condition and inspect their effective requests. At 2 GiB each, they need 16 GiB across eligible nodes with at least 2 GiB per placement. Check address availability in those same zones. Additional CPU alone cannot address either constraint.

With the batch owner, reduce ingestion concurrency in a reversible step if replay and lag budgets permit. Hold rollout expansion while checking Redis evictions, Elasticsearch merge backlog, volume latency and the API error budget. If memory requests remain committed after batch throttling, reducing traffic alone will not release scheduler capacity. Evaluate approved node expansion or controlled batch scale-down. Restore ingestion gradually once placement and customer latency recover. Reverse the last increase if dependency latency or backlog crosses the agreed limit.

## 14. Lab 12 — Build the capacity report

### Capacity report template

```text
Report date / owner:
Cluster / region / environment:
Measurement window:
Current node count and instance types:
CPU capacity / allocatable / requested / p95 usage:
Memory capacity / allocatable / requested / peak working set:
Pod count limits and peak density:
Network throughput / packet rate / conntrack:
Subnet and Pod IP headroom:
Storage bytes / IOPS / throughput / p99 latency:
Cloud quotas / autoscaler bounds:
Workload growth forecast:
One-node / one-zone failure scenario:
Stateful dependency bottlenecks:
SLO and cost implications:
Recommended changes:
Change owner / target date:
Validation and rollback plan:
```

### Example decision record

For the independent zone exercise in section 11, record **fails the 15% reserve target**. The platform owner should price one extra node per zone before the next release and verify that the proposed shape fits quotas and address space. Compare the extra three node-hours per hour with the cost of an approved reduced-service plan. Validate recovery time and workload placement in staging. Retain existing capacity until the new plan passes. Record each untested assumption explicitly.

### Acceptance evidence

- Source dashboards and timestamps.
- Per-zone and per-node breakdowns.
- Forecast assumptions and sensitivity range.
- Explicit bottleneck ranking.
- Approved action owners and verification criteria.

## 15. Production troubleshooting matrix

| Symptom | Capacity dimension | First check |
|---|---|---|
| Pending despite low CPU usage | CPU/memory requests, placement | `describe pod`, allocatable |
| CPU throttling and high latency | CPU limits | CFS metrics and SLO |
| OOMKilled during peak | Memory limits/working set | Termination reason and memory peaks |
| Node MemoryPressure | Node memory | Node conditions, evictions |
| CNI IP allocation failure | Network IP capacity | CNI logs and subnet IPs |
| High retransmits | Network congestion/path | Interface and network metrics |
| High disk latency with free space | Storage IOPS/throughput | Volume metrics and queueing |
| PVC attach failures | Storage topology/limits | Events, CSI, zone |
| HPA maxed but latency high | App/dependency capacity | HPA and downstream metrics |
| Cloud spend spike | Autoscaling/capacity policy | Node claims, instance mix |

## 16. Operational runbook

### Detect

- SLO breach, sustained Pending Pods or throttling.
- Node pressure, Pod IP exhaustion or network drops.
- Disk I/O saturation, PVC pressure or datastore backlogs.
- Node autoscaler limits or cloud quota exhaustion.

### Diagnose

1. Confirm blast radius and measurement window.
2. Compare requests, allocatable and usage by node/zone.
3. Identify the binding resource and placement constraints.
4. Evaluate cloud and network limits.
5. Inspect downstream dependencies and storage.
6. Model failure reserve and rollout surge.

### Mitigate

1. Choose a low-risk, reversible action.
2. Avoid blind limit increases or unbounded autoscaling.
3. Preserve stateful quorum, replication and backup safety.
4. Confirm cloud quota, cost and security approvals.
5. Verify customer SLIs and resource headroom after the change.

### Prevent

- Quarterly capacity review plus release-triggered reforecast.
- Alerts on resource headroom, not only usage.
- SLO-aware scaling and dependency capacity budgets.
- Per-zone resilience tests and node provisioning drills.
- Storage performance acceptance before production migrations.

## 17. Capacity acceptance checklist

- [ ] Capacity versus allocatable understood.
- [ ] CPU requests, usage and throttling evaluated.
- [ ] Memory requests, limits, OOM and eviction risk evaluated.
- [ ] Pod density and scheduling fragmentation reviewed.
- [ ] Network bandwidth, packet rate, conntrack and IP headroom assessed.
- [ ] Storage bytes, IOPS, throughput and latency evaluated.
- [ ] Stateful datastore bottlenecks documented.
- [ ] Growth forecast with assumptions completed.
- [ ] One-node and one-zone failure headroom modeled.
- [ ] HPA/VPA/node autoscaler interactions reviewed.
- [ ] Capacity incident tabletop completed.
- [ ] Capacity report, action owners and verification plan produced.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

## 18. Cleanup

This chapter uses read-only commands and paper-based modeling; no cluster resources need to be created or deleted. If additional diagnostics are deployed in a dedicated staging environment, remove only those approved temporary resources after collecting evidence.

**Status:** Draft — full runtime validation and independent review pending.

## 19. References

- [Resource Management for Pods and Containers](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Node Allocatable Resources](https://kubernetes.io/docs/tasks/administer-cluster/reserve-compute-resources/)
- [Node-pressure Eviction](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/)
- [Horizontal Pod Autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [Scheduling, Preemption and Eviction](https://kubernetes.io/docs/concepts/scheduling-eviction/)
- [Persistent Volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Cluster Autoscaler](https://github.com/kubernetes/autoscaler/tree/master/cluster-autoscaler)
- [Karpenter Documentation](https://karpenter.sh/docs/)
- [Effective Pod requests and limits](https://kubernetes.io/docs/concepts/resource-management/effective-pod-requests-limits/)
- [Kubernetes metrics reference](https://kubernetes.io/docs/reference/instrumentation/metrics/)
- [cAdvisor Prometheus metrics](https://raw.githubusercontent.com/google/cadvisor/master/docs/storage/prometheus.md)
- [AWS VPC CNI prefix mode](https://docs.aws.amazon.com/eks/latest/best-practices/prefix-mode-linux.html)
- [Azure CNI Overlay](https://learn.microsoft.com/en-us/azure/aks/azure-cni-overlay)
- [StorageClass binding modes](https://kubernetes.io/docs/concepts/storage/storage-classes/)

---

[← Previous · 068](068-cluster-autoscaler-and-karpenter.md) · [Chapter index](../README.md) · [Next · Chapter 070 — Kubernetes Performance and Scaling Project →](070-kubernetes-performance-and-scaling-project.md)
