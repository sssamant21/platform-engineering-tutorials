# Chapter 094 — Kubernetes Cost Management and FinOps

**Track:** Kubernetes Administration · **Part 19 — GitOps and Platform Automation**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** Kubernetes administrators, SREs, platform engineers, FinOps practitioners  
**Prerequisites:** Chapters 021–025, 046–050, 076–090, 091–093; PowerShell for offline exercises. Live checks require kubectl, approved staging access, historical telemetry and read-only billing exports.

## Learning outcomes

Reconcile a cluster cost model, allocate shared spend, interpret resource metrics, forecast three scenarios and decide whether an optimization preserved reliability. Sections 4, 7, 14 and 15 use synthetic inputs. Run them without a cluster. No command here changes live resources.

## 1. FinOps operating model

A team lowers CPU requests by 30% and reports a 30% saving. Finance sees the same VM charges. Both observations can coexist because reducing requests can free scheduling capacity without reducing a single billable node-hour.

Use the FinOps phases **Inform, Optimize and Operate** as an iterative process. Engineering validates the workload and failure capacity. Finance confirms the cost basis. The service owner defines the business outcome and reliability gates.

| Measure | Question it answers | Evidence |
|---|---|---|
| Billed cost | What was charged for the billing period? | Invoice and matching detailed charges, including scoped adjustments |
| Effective cost | What cost belongs to this usage period? | Usage plus applicable amortized commitments, including any unused portion in scope |
| Allocated cost | Who is assigned each portion? | A documented split of one chosen basis |
| Requests and usage | What affects placement and what was consumed? | Admitted resource requirements and time-series measurements |
| Unit cost | What did one comparable unit of work cost? | Scoped cost divided by successful units for the same window |

Reconcile billed charges to the invoice first. Document timing and amortization adjustments separately to reach the effective basis. Never add the two columns together. Avoid counting a prepaid commitment purchase again after assigning its amortized cost to usage. Distinguish a realized spend reduction from avoided future growth or a shift in who pays.

## 2. Kubernetes cost anatomy

| Driver | Typical billing unit | Important caveat |
|---|---|---|
| Worker nodes / VM instances | Instance-hours or seconds | Reserved/committed discounts change effective cost |
| Pod-based or serverless compute | Billable CPU and memory duration | Check minimums, rounding, platform defaults and billable resource definitions |
| Managed control plane | Cluster-hour | Varies by cloud and cluster type |
| Persistent storage | Provisioned GiB-month, IOPS, throughput | PVC request is not necessarily actual billed disk size |
| Load balancers | Hours, capacity units, data | Idle LBs may still cost money |
| NAT gateways and egress | Hours, processed data, transferred GiB | Cross-zone and cross-region traffic can dominate |
| Logging and metrics | Ingested/stored volume, retention | High-cardinality metrics amplify cost |
| Registry, backups, snapshots | Storage, transfer, operations | Retention and orphaned assets matter |
| GPUs | Accelerated node-hours | Utilization and scheduling fragmentation are major risks |

Use the provider export, contract and current SKU definitions for real decisions. Record the currency, region, pricing unit and rate basis. For a node-billed pool, allocation of VM cost to Pods is an internal split. Adding it on top of the same VM charges double counts compute. For a Pod-billed service a request change can affect charges without changing visible node count.

## 3. Lab 01 — Establish a trustworthy baseline

Choose matched UTC intervals with the same duration, comparable demand, workload mix and day-of-week coverage. Include month-end batches, seasonal peaks and recovery events when relevant. Use a half-open interval such as 1 November 00:00 through, but excluding, 1 December 00:00 UTC. Record billing export freshness, currency, discounts, credit and tax treatment, support allocation and exclusions.

**Optional read-only inventory.** Use a trusted dedicated kubeconfig with TLS verification. Match the endpoint and username to independent staging records. Reuse this PowerShell session for later cluster commands. Stop on access errors and record gaps as unknown. Never publish raw account identifiers, labels, logs or credentials.

```powershell
$ErrorActionPreference = 'Stop'
$kube = Read-Host 'Absolute path to approved kubeconfig'
$ctx = Read-Host 'Approved staging context'
$server = Read-Host 'Expected API URL'
$subject = Read-Host 'Expected Kubernetes username'
if (!(Test-Path -LiteralPath $kube -PathType Leaf) -or !$ctx -or !$subject -or $server -notlike 'https://*') { throw 'Check target' }
function Invoke-Ch094Kube {
    kubectl --kubeconfig $kube --context $ctx @args
    if ($LASTEXITCODE -ne 0) { throw 'kubectl failed' }
}
function Confirm-Ch094Target {
    $view = Invoke-Ch094Kube config view --minify -o json | ConvertFrom-Json
    $remote = $view.clusters[0].cluster
    if ($remote.'insecure-skip-tls-verify') { throw 'TLS certificate verification is disabled' }
    $url = $remote.server
    if ($url -cne $server) { throw 'Unexpected endpoint' }
    $who = Invoke-Ch094Kube auth whoami -o 'jsonpath={.status.userInfo.username}'
    if ($who -cne $subject) { throw 'Unexpected identity' }
}
Confirm-Ch094Target
$apis = Invoke-Ch094Kube api-resources -o name
Invoke-Ch094Kube get nodes -o wide
Invoke-Ch094Kube get 'deployments,statefulsets,daemonsets,pvc,services' -A
if ($apis -contains 'nodes.metrics.k8s.io') { Invoke-Ch094Kube top nodes }
if ($apis -contains 'pods.metrics.k8s.io') { Invoke-Ch094Kube top pods -A }
```

kubectl top reads recent samples from the resource metrics API, commonly served by Metrics Server. Historical percentiles require retained telemetry. Current inventory misses deleted nodes and completed workloads. Reconstruct lifetimes using historical inventory and provider resource IDs.

**Baseline evidence.** Attach billed and effective spend, node-hours by SKU, usage percentiles, throughput, latency, error budget, missing intervals and business volume.

## 4. Lab 02 — Build tenant ownership and allocation

Use [Chapter 093](093-multi-tenancy-and-namespace-governance.md) ownership labels. Join workload identity and ownership to the time of usage. A namespace can be recreated or reassigned. Preserve cluster identity, namespace UID and ownership history.

```powershell
Confirm-Ch094Target
Invoke-Ch094Kube get namespaces -L 'platform.example.com/team,platform.example.com/environment,platform.example.com/cost-center'
Invoke-Ch094Kube get pods -A -o 'custom-columns=NS:.metadata.namespace,POD:.metadata.name,UID:.metadata.uid,NODE:.spec.nodeName'
```

### Worked allocation for a 30-day period

Assume a synthetic USD 4,000 effective total. Ten identical nodes each run for 720 hours at USD 0.40 per node-hour. The compute pool is USD 2,880. This example assigns 60% of compute cost to CPU and 40% to memory. These weights are an internal choice.

Divide each team's requested core-hours by pool allocatable core-hours. Do the same in GiB-hours for memory. Assume system workloads are already attributed to the teams in this example. Otherwise keep them in a shared bucket. For heterogeneous fleets first compute shares per node or homogeneous price pool and time slice.

| Owner | CPU share | Memory share | Compute USD | Storage USD | Transfer USD | Platform USD | Total USD |
|---|---:|---:|---:|---:|---:|---:|---:|
| Alpha | 50% | 25% | 1,152 | 300 | 300 | 0 | 1,752 |
| Beta | 25% | 50% | 1,008 | 120 | 0 | 0 | 1,128 |
| Idle capacity | 25% | 25% | 720 | 0 | 0 | 0 | 720 |
| Shared platform | — | — | 0 | 0 | 0 | 300 | 300 |
| Unassigned transfer | — | — | 0 | 0 | 100 | 0 | 100 |
| Total | 100% | 100% | 2,880 | 420 | 400 | 300 | 4,000 |

The total can reconcile even when tenant shares are wrong because idle is the residual. Test each share independently. Alpha receives 2,880 × (0.60 × 0.50 + 0.40 × 0.25) = 1,152 of compute. Idle here means allocatable capacity without requests. Requested but unused CPU stays with its owner. Missing telemetry is unknown and must never be silently classified as idle.

```powershell
$pool = [decimal]2880
$alphaCompute = $pool * (0.60d * 0.50d + 0.40d * 0.25d)
$betaCompute = $pool * (0.60d * 0.25d + 0.40d * 0.50d)
$idle = $pool - $alphaCompute - $betaCompute
$alphaTotal = $alphaCompute + 300 + 300
$betaTotal = $betaCompute + 120
$allocated = $alphaTotal + $betaTotal + $idle + 300 + 100
if ($alphaCompute -ne 1152 -or $betaCompute -ne 1008 -or $idle -ne 720 -or
    $alphaTotal -ne 1752 -or $betaTotal -ne 1128 -or $allocated -ne 4000) { throw 'Review allocation inputs' }
[pscustomobject]@{ Alpha=$alphaTotal; Beta=$betaTotal; Idle=$idle; Shared=300; Unassigned=100; Total=$allocated }
```

If finance redistributes the USD 300 platform charge equally, add USD 150 to each tenant and zero the shared row. The total stays USD 4,000. Do not split it again in a downstream report.

## 5. Lab 03 — Install or evaluate a cost visibility tool

Evaluate OpenCost, Kubecost or a provider dashboard against the same export. Use a reviewed chart and application version if installation is needed. Check workload history, price source, currency, node identity mapping and retention. Inspect allocatable capacity separately from machine size.

```powershell
Confirm-Ch094Target
Invoke-Ch094Kube get storageclasses
Invoke-Ch094Kube get nodes -o 'custom-columns=NODE:.metadata.name,CPU:.status.allocatable.cpu,MEMORY:.status.allocatable.memory'
```

For an existing approved OpenCost API, start with a namespace aggregation, explicit UTC window and `shareIdle=false`. Record the separate idle result and the tool's treatment of shared assets. Its allocation method can differ from section 4. Compare total coverage before comparing tenants.

Compute signed variance as 100 × (estimate − comparable export) / comparable export. USD 3,900 against USD 4,000 gives −2.5%. Investigate the USD 100 difference by SKU. Do not assign it to idle without evidence. If the export is zero or negative, show the absolute currency difference and investigate adjustments instead of a percentage.

**Acceptance.** Record data freshness, matched scope, residual variance, owner and agreed tolerance. A balanced internal table alone cannot verify a bill.

## 6. Lab 04 — CPU and memory request-to-usage analysis

Review per-container and per-replica behavior during startup, peak traffic, failover and batch processing. Inspect CPU throttling, memory peaks, OOM events, replica count and pending time. Include sidecars, off-heap allocations and caches.

```powershell
Confirm-Ch094Target
if ($apis -contains 'pods.metrics.k8s.io') { Invoke-Ch094Kube top pods -A '--containers' }
Invoke-Ch094Kube get hpa -A
Invoke-Ch094Kube get events -A '--sort-by=.metadata.creationTimestamp'
```

Run each expression independently. Assume one authoritative cAdvisor scrape and one deduplicated kube-state-metrics source per cluster. Replace lab and demo with verified labels. If cluster is absent, isolate a single cluster at the data source and adjust the matchers. Confirm sample coverage, scrape intervals and label consistency before interpreting empty results.

**CPU in cores.** Take the rate of each counter before adding containers so individual resets are handled.

```promql
sum by (cluster, namespace, pod) (
  rate(container_cpu_usage_seconds_total{cluster="lab",namespace="demo",pod!="",container!="",container!="POD"}[5m])
)
```

**Declared CPU requests in cores.**

```promql
sum by (cluster, namespace, pod) (
  kube_pod_container_resource_requests{cluster="lab",namespace="demo",resource="cpu",unit="core"}
)
```

**Working set in bytes.**

```promql
sum by (cluster, namespace, pod) (
  container_memory_working_set_bytes{cluster="lab",namespace="demo",pod!="",container!="",container!="POD"}
)
```

**Declared memory requests in bytes.**

```promql
sum by (cluster, namespace, pod) (
  kube_pod_container_resource_requests{cluster="lab",namespace="demo",resource="memory",unit="byte"}
)
```

**Seven-day p95 of five-minute Pod CPU rates.** Aggregate each time slice first. The subquery samples the sum every five minutes.

```promql
quantile_over_time(0.95, (
  sum by (cluster, namespace, pod) (
    rate(container_cpu_usage_seconds_total{cluster="lab",namespace="demo",pod!="",container!="",container!="POD"}[5m])
  )
)[7d:5m])
```

The usage selectors exclude empty Pod names and infrastructure containers. Match the same workload population and timestamps before comparing sums. Regular-container request gauges can exclude init containers that still appear in usage data. These queries group by Pod name. Recreated Pods can share a name and short-lived replicas can have incomplete histories. For a release comparison use historical owner and revision metadata. Do not add replica percentiles to estimate fleet p95. Aggregate by workload at each timestamp first.

A measured 0.30 cores against 0.50 requested equals 60% request utilization. Treat missing or zero denominators as unavailable. These regular-container sums omit scheduling details such as init requirements and Pod overhead. Prefer the scheduler's kube_pod_resource_request metric for placement analysis when available. Working set alone cannot establish a safe memory limit.

## 7. Lab 05 — Right-size one noncritical workload

**Offline decision exercise.** A staging API runs four replicas, each with a 500m CPU request. Under comparable load each uses 300m. An HPA targets 60% CPU utilization, with a minimum of four replicas and a maximum of eight. The proposed Git change lowers only the CPU request to 350m.

```powershell
function Get-Ch094Scale {
    param(
        [Parameter(Mandatory)][ValidateRange(1,10000)][int]$Replicas,
        [Parameter(Mandatory)][ValidateRange(1,1000000)][int]$RequestMilli,
        [Parameter(Mandatory)][ValidateRange(0,1000000)][int]$UsageMilli,
        [Parameter(Mandatory)][ValidateRange(1,100)][int]$TargetPercent
    )
    $raw = [math]::Ceiling(($Replicas * [double]$UsageMilli * 100) / ($RequestMilli * $TargetPercent))
    $desired = [math]::Min(8.0,[math]::Max(4.0,$raw))
    [pscustomobject]@{
        UtilizationPct = [math]::Round(100.0 * $UsageMilli / $RequestMilli,2)
        Desired = $desired
        RequestedMilli = $desired * $RequestMilli
    }
}
Get-Ch094Scale -Replicas 4 -RequestMilli 500 -UsageMilli 300 -TargetPercent 60
Get-Ch094Scale -Replicas 4 -RequestMilli 350 -UsageMilli 300 -TargetPercent 60
```

| Scenario | Current utilization | Simplified next desired replicas | CPU requested at that count |
|---|---:|---:|---:|
| Baseline | 60% | 4 | 2,000m |
| Proposed | 85.71% | 6 | 2,100m |

The simplified HPA calculation rounds up current replicas × observed utilization / target utilization, then applies the example bounds. A 30% reduction per replica can produce 5% more total requested CPU at the next decision. This is a one-step estimate. Traffic redistribution, missing metrics, readiness, tolerance, stabilization and scaling policies affect the actual trajectory.

**Controlled staging plan.** Check the workload's real scaling metric and admitted requests. Agree on p95 latency, error rate, saturation and recovery limits before rollout. Use [Chapter 091](091-gitops-with-argo-cd-and-flux.md) to review one change, a canary and the known-good revision. Hold traffic and limits comparable. Stop on new OOMs, failed placement, sustained throttling with impact or breached SLOs. Revert the owning revision, verify admitted resources and repeat client and scaling checks. Do not claim savings until billing evidence arrives.

## 8. Lab 06 — Node utilization, bin packing and consolidation

```powershell
Confirm-Ch094Target
Invoke-Ch094Kube get pods -A -o wide
Invoke-Ch094Kube get pdb -A
Invoke-Ch094Kube get nodes -L 'topology.kubernetes.io/zone'
```

Use allocatable CPU and memory. Avoid subtracting system reservations twice. Deduct per-node DaemonSet requests and other resident workloads once. Check Pod slots, volume attachment limits, taints, affinity, topology spread, local storage and disruption budgets.

**Failure case.** Each of three nodes has 4 allocatable cores and 0.5 cores of resident requests. Available application capacity is 10.5 cores. Eight 1-core Pods need 8 cores. Each node fits only three whole Pods. After losing one node, only six fit, even before memory and placement constraints. Removing capacity fails the single-node-loss requirement. Repeat by zone and during upgrades. A PDB can constrain voluntary eviction but cannot guarantee recovery after a failure.

For VM billing, verify actual node termination, stopped billing and any remaining commitments. A lower request total alone is a capacity opportunity.

## 9. Lab 07 — Autoscaling economics

| Mechanism | Primary effect | Check before counting savings |
|---|---|---|
| HPA | Replica count | CPU utilization targets depend on requests. External queue metrics have a different denominator. |
| VPA | Recommendations or resource changes by configured mode | Inspect restart or eviction risk and interaction with HPA. |
| Cluster Autoscaler | Size of configured node groups | Verify eligible pending Pods, group bounds and whether existing Pods can move. |
| Karpenter or provider autoscaling | Provisioning and retirement within configured constraints | Check allowed instance types, disruption policy, minimum capacity and ownership. |

```powershell
Confirm-Ch094Target
Invoke-Ch094Kube get hpa -A
Invoke-Ch094Kube get pdb -A
if ($apis -contains 'verticalpodautoscalers.autoscaling.k8s.io') {
    Invoke-Ch094Kube get verticalpodautoscalers.autoscaling.k8s.io -A
}
```

Use recommendation-only VPA during initial review if HPA uses the same resource utilization. Avoid competing managers on the same capacity. Measure the time from demand increase through replica creation, node provisioning, image pull and readiness. Include the cost of warm capacity needed to meet the startup SLO.

## 10. Lab 08 — Spot/preemptible and commitment strategy

Classify workloads by interruption tolerance. A checkpointable batch job can retry from durable state. A database replica needs a quorum and recovery review before displacement. Model correlated interruptions, retry storms, topology and a tested fallback. A PDB cannot prevent involuntary loss.

For a single comparison period, assume synthetic baseline effective spend of USD 1,000, projected spend of USD 700, migration effort valued at USD 80 and expected incremental retry impact of USD 60. The modeled net benefit is USD 160. Keep one-time migration costs separate from recurring estimates and avoid counting retries already included in projected spend.

Check actual contract coverage and utilization. A lower list price may increase unused commitments if covered usage disappears. Compare the marginal cost that will actually change with the fully allocated rate used for reporting.

## 11. Lab 09 — Storage, snapshots and data lifecycle

```powershell
Confirm-Ch094Target
Invoke-Ch094Kube get pv
Invoke-Ch094Kube get pvc -A
Invoke-Ch094Kube get storageclasses
if ($apis -contains 'volumesnapshots.snapshot.storage.k8s.io') {
    Invoke-Ch094Kube get volumesnapshots.snapshot.storage.k8s.io -A
}
if ($apis -contains 'volumesnapshotcontents.snapshot.storage.k8s.io') {
    Invoke-Ch094Kube get volumesnapshotcontents.snapshot.storage.k8s.io
}
```

Join PVC UID to PV claimRef, actual volume handle and provider disk records. Check provisioned size, tier, IOPS, throughput, replica model, backups and snapshot lineage. Missing APIs cannot rule out cloud snapshots. A Released PV or detached disk may be retained for recovery. Check the PV reclaim policy and snapshot content deletion policy separately.

Require a storage owner, retention and legal-hold review, recovery point and recovery time targets, and verified restore evidence before proposing disposition. This exercise deletes nothing.

## 12. Lab 10 — Network, ingress and observability cost

```powershell
Confirm-Ch094Target
Invoke-Ch094Kube get services -A -o wide
Invoke-Ch094Kube get ingress -A
if ($apis -contains 'gateways.gateway.networking.k8s.io') {
    Invoke-Ch094Kube get gateways.gateway.networking.k8s.io -A
}
Invoke-Ch094Kube get daemonsets -A
```

Trace a sampled request through its frontend, backend zones, NAT or external destination. Match provider resource IDs, direction, bytes, pricing unit and time window. Several routes can share one load balancer. A single request can incur distinct processing and transfer charges. Count each billed line once.

Separate log ingestion from retention and export charges. Measure active series and sample ingestion before changing metrics. Test lower-volume collection against incident diagnostics and alert delivery. Preserve security audit coverage.

## 13. Lab 11 — Budgets, alerts and governance

Define a monthly budget, forecast thresholds, owner and escalation path per team and environment. For a synthetic USD 4,000 monthly budget, a 75% alert triggers review at USD 3,000. An independent forecast alert should flag a projected overrun even before that threshold. Account for billing lag. Alerts alone cannot cap spend.

**Review-only alternative quota.** This hypothetical namespace is independent of Chapter 093. Do not stack overlapping quotas without checking all of them.

```yaml
apiVersion: v1
kind: ResourceQuota
metadata:
  name: staging-budget
  namespace: finops-staging
spec:
  hard:
    requests.cpu: "4"
    requests.memory: 8Gi
    pods: "20"
```

ResourceQuota constrains admitted requests and counts. It cannot set a dollar ceiling. At 500m and 512Mi each, eight Pods consume 4 cores and 4Gi of requests. A ninth Pod exceeds CPU quota even though memory and Pod count still fit. Include other workloads, rollout surge and emergency scaling in the budget. Use [Chapter 092](092-policy-as-code-with-kyverno-and-gatekeeper.md) to stage admission controls before enforcement.

## 14. Lab 12 — Forecast growth and capacity

Use the same 720-hour window and USD basis as section 4. Assume every changed node-hour is avoidable at the modeled rate. A real commitment floor can invalidate that assumption. Storage includes the modeled performance charges. Network and platform stay separate. Include other in-scope costs explicitly in a real forecast.

```powershell
function Get-Ch094Forecast {
    param(
        [Parameter(Mandatory)][string]$Scenario,
        [Parameter(Mandatory)][decimal]$NodeHours,
        [Parameter(Mandatory)][decimal]$Rate,
        [Parameter(Mandatory)][decimal]$Storage,
        [Parameter(Mandatory)][decimal]$Network,
        [Parameter(Mandatory)][decimal]$Platform,
        [Parameter(Mandatory)][long]$SuccessfulJobs
    )
    foreach ($value in @($NodeHours,$Rate,$Storage,$Network,$Platform,$SuccessfulJobs)) {
        if ($value -lt 0) { throw 'Use nonnegative scenario inputs' }
    }
    $compute = $NodeHours * $Rate
    $total = $compute + $Storage + $Network + $Platform
    $unit = $null
    if ($SuccessfulJobs -gt 0) { $unit = [decimal]::Round($total * 1000 / $SuccessfulJobs,4) }
    [pscustomobject]@{
        Scenario = $Scenario
        ComputeUSD = $compute
        TotalUSD = $total
        USDPer1000Jobs = $unit
    }
}
$empty = Get-Ch094Forecast 'No successes' 7200 0.40d 420 400 300 0
if ($empty.TotalUSD -ne 4000 -or $null -ne $empty.USDPer1000Jobs) { throw 'Undefined unit cost expected' }
$base = Get-Ch094Forecast 'Current' 7200 0.40d 420 400 300 1000000
$opt = Get-Ch094Forecast 'Consolidated' 6480 0.40d 420 400 300 1000000
$peak = Get-Ch094Forecast 'Peak' 8640 0.40d 500 600 300 1200000
if ($base.TotalUSD -ne 4000 -or $opt.TotalUSD -ne 3712 -or $peak.TotalUSD -ne 4856 -or
    $base.USDPer1000Jobs -ne 4d -or $opt.USDPer1000Jobs -ne 3.712d -or
    $peak.USDPer1000Jobs -ne 4.0467d) { throw 'Check scenario totals and denominators' }
@($base,$opt,$peak) | Format-Table -Property @('Scenario','ComputeUSD','TotalUSD',
    @{Label='USDPer1000Jobs'; Expression={ if ($null -ne $_.USDPer1000Jobs) { $_.USDPer1000Jobs.ToString('F4') } } })
```

| Scenario | Node-hours | Compute USD | Total USD | USD per 1,000 successful jobs |
|---|---:|---:|---:|---:|
| Current | 7,200 | 2,880 | 4,000 | 4.0000 |
| Consolidated | 6,480 | 2,592 | 3,712 | 3.7120 |
| Peak | 8,640 | 3,456 | 4,856 | 4.0467 |

The d suffix keeps the rate in decimal arithmetic. Round only the reported unit cost. The consolidated scenario removes one continuously billed node for 720 hours. The modeled reduction is USD 288 or 7.2% of total spend. This is an independent scenario, not a recommendation to remove a node from section 8. With only 360 avoidable hours, the reduction falls to USD 144. With a fully binding commitment and no alternative use, immediate bill reduction can be zero.

Count each completed business job once, including the cost of retries in the numerator. A blank unit cost means no successful jobs. Match job complexity and service quality before comparing periods. The calculator models nonnegative forecast inputs. Reconcile actual signed credits and refunds in the billing ledger separately.

## 15. Lab 13 — Cost regression incident simulation

**Offline tabletop.** No live scaling or chargeable resources are required. A release doubles CPU requests from 500m to 1,000m across eight replicas. Total requested CPU rises from four to eight cores. Assume the change results in two extra nodes for six hours. The incremental forecast is 2 × 6 × USD 0.40 = USD 4.80 before other changes. If the requests fit existing nodes, incremental VM spend may be zero.

| UTC | Synthetic observation | Owner action |
|---|---|---|
| 09:00 | GitOps revision changes requests | Release owner records the diff and previous revision |
| 09:10 | Node count and requested CPU rise while throughput stays flat | Platform checks scale events, workload placement and whether this was planned |
| 09:30 | Owner approves the revert and GitOps applies it | Verify admitted requests, health and HPA targets |
| 09:45 | Client SLOs stable | Record 45 minutes to service verification and 10 minutes to detection |
| 15:00 | Additional nodes leave the billable pool | FinOps checks the export after it settles and accounts for commitment effects |

Use the actual resource lifetime for cost measurement. A healthy rollout at 09:45 does not end charges at that time.

| Symptom | Check first | Common explanation |
|---|---|---|
| Bill rises while CPU stays flat | Node-hours, LB, NAT, disks | Non-CPU cost drivers |
| Requests fall but bill does not | Actual node count, commitments | No capacity removed |
| No new Pod object | ReplicaSet events and quota | Admission rejection |
| Pod Pending without node | Scheduler events, requests and affinity | Placement constraints |
| Latency rises after savings change | Throttling, OOM, saturation | Underprovisioning |
| Cost dashboard differs from bill | Time zone, discounts, idle allocation | Different accounting model |
| Autoscaler fails to consolidate | PDBs, topology, DaemonSets, reservations | Safe disruption constraints |

## 16. Lab 14 — FinOps acceptance and executive reporting

Use matched periods and attach the evidence for each measure. A drop in spend during lower traffic is insufficient evidence of an optimization. Record the change, owner, scope, demand adjustment, confidence and unresolved risks.

| Measure | Baseline | After | Source |
|---|---|---|---|
| Billed cost | Record | Record | Invoice and detailed export |
| Effective cost | Record | Record | Amortization and allocation ledger |
| Node-hours | Record | Record | Cloud inventory/billing |
| Requested CPU/memory | Record | Record | kube-state-metrics |
| p95 latency / error rate | Record | Record | Application monitoring |
| Pending Pods / OOMs | Record | Record | Kubernetes and telemetry |
| Unallocated spend | Record | Record | Allocation model |
| Cost per business unit | Record | Record | Billing + business metrics |

### Acceptance checklist

- [ ] Baseline and comparison windows are equivalent and documented.
- [ ] Effective billing rates, discounts, currency and shared costs reconciled.
- [ ] Every optimization has an owner, hypothesis and rollback.
- [ ] Production SLOs, resilience and DR capacity preserved.
- [ ] Idle/shared/unallocated costs reported honestly.
- [ ] Node, storage, network and observability costs included.
- [ ] Alerts, anomaly response and governance approvals verified.
- [ ] Actual savings are distinguished from estimates.
- [ ] Runtime lab evidence and independent technical review recorded.

## Cleanup and recovery

The supplied commands are read-only or local calculations. If a separate staging canary was authorized, restore the approved Git revision and verify replicas, requests, autoscaler settings, availability and residual charges. Leave storage, nodes and network resources under their owners’ lifecycle procedures.

## Monthly cost review runbook

1. Reconcile cloud invoice and cost-allocation report for the same time window.
2. Review top spend changes by service, team, environment and billing SKU.
3. Identify idle resources, overrequests, orphaned storage and data-transfer anomalies.
4. Rank opportunities by verified dollar impact, engineering effort and SLO risk.
5. Approve one controlled change at a time and preserve rollback.
6. Validate node-hours/billed savings and service reliability after the change.
7. Update budget forecast, exceptions, ownership and the incident backlog.

## References

- [FinOps phases](https://www.finops.org/framework/phases/)
- [Cost allocation](https://www.finops.org/framework/capabilities/allocation/)
- [FOCUS billed cost](https://focus.finops.org/docs/specification/v1-5/columns/cost-and-usage/billed-cost/)
- [FOCUS effective cost](https://focus.finops.org/docs/specification/v1-5/columns/cost-and-usage/effective-cost/)
- [OpenCost specification](https://opencost.io/docs/specification/)
- [OpenCost allocation API](https://opencost.io/docs/integrations/api/)
- [Kubernetes resource management](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Horizontal Pod Autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/)
- [Node autoscaling](https://kubernetes.io/docs/concepts/cluster-administration/node-autoscaling/)
- [kubectl top](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_top/)
- [Resource quotas](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [Persistent volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [PromQL functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [kube-state-metrics Pod metrics](https://github.com/kubernetes/kube-state-metrics/blob/main/docs/metrics/workload/pod-metrics.md)
- [Disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Kubernetes metrics reference](https://kubernetes.io/docs/reference/instrumentation/metrics/)

**Status — Draft.** Live billing reconciliation, cluster experiments and independent technical review remain pending.

---

[← Previous · 093](093-multi-tenancy-and-namespace-governance.md) · [Chapter index](../README.md) · [Next · Chapter 095 — GitOps and Governance Project →](095-gitops-and-governance-project.md)
