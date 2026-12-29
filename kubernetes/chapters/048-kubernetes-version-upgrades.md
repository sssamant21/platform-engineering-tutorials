# Chapter 048 — Kubernetes Version Upgrades

**Track:** Kubernetes Administration · **Part 10 — Node Operations and Troubleshooting**  
**Status:** Draft — documentation and offline checks complete, live validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, platform engineers  
**Prerequisites:** Chapters 041–047, kubectl, PowerShell 7.3+, read access to an approved staging cluster and the relevant platform documentation.

## 1. Production scenario

A Kubernetes cluster must move to a supported minor release before its current version reaches end of support. The cluster hosts Deployments, StatefulSets, ingress controllers, CNI/CSI add-ons, admission policies and critical databases. A successful upgrade must maintain availability, preserve persistent data, avoid deprecated API failures and establish a verified recovery plan.

**Goal:** build a reproducible upgrade-readiness and execution process, with a safe lab that does not change cluster versions. Real upgrades require separate change approval, backups and platform-specific runbooks.

### Learning objectives

1. Understand control-plane, kubelet, kubectl and add-on version relationships.
2. Inventory current versions, node pools, API resources and critical components.
3. Detect deprecated or removed API usage before upgrading.
4. Assess compatibility of CNI, CSI, CoreDNS, kube-proxy, ingress and policy controllers.
5. Plan compatibility fixes, a control-plane transition and rolling node maintenance.
6. Validate availability, data safety, security controls and observability after upgrade.
7. Distinguish rollback, recovery and forward-fix strategies.

## 2. Plan every intermediate version

An upgrade has a source state, one or more transition states and a target state. Check compatibility at each step. An old node image can work today but fall outside the allowed range as soon as the first new API server starts. An admission webhook that cannot handle the target API may need a compatible release before the control plane changes.

### Upstream version skew

Version skew is the permitted difference between component versions. These rules summarize contemporary upstream Kubernetes 1.x components at 1.25 or later. Check the [version skew policy](https://kubernetes.io/releases/version-skew-policy/) for your releases and use the narrower range allowed by the installation tool, provider and component vendor. A skew allowance does not extend a release's support lifetime.

| Component | Constraint during a rolling change |
|---|---|
| kube-apiserver | The oldest and newest instances may differ by at most one minor. Plan consecutive minor upgrades. |
| kubelet | Cannot be newer than any API server it uses. At most three minors older than each. |
| kube-proxy, where deployed | Same API-server bounds as kubelet. Also stay within three minors of the node's kubelet. |
| kube-controller-manager, kube-scheduler and cloud-controller-manager | Match the API servers they use or run at most one minor older. Never run newer. |
| kubectl | Within one minor in either direction of every API server it can reach. |
| Other controllers, CNI, CSI, admission and observability components | Obtain their own supported matrices and migration instructions. |

### Worked example — one minor hop

Suppose an HA cluster moves from 1.35 to 1.36. These numbers illustrate arithmetic only. They are not a recommendation to deploy either version. Assume clients can reach all API servers.

| API servers | Kubelet range | kubectl range | Scheduler and controller manager range |
|---|---|---|---|
| All 1.35 | 1.32–1.35 | 1.34–1.36 | 1.34–1.35 |
| Mixed 1.35 and 1.36 | 1.33–1.35 | 1.35–1.36 | 1.35 only |
| All 1.36 | 1.33–1.36 | 1.35–1.37 | 1.35–1.36 |

Take the intersection of each server's allowed range. During the mixed phase, the newer server sets the kubelet floor at 1.33 and the older one sets the ceiling at 1.35. A 1.32 worker therefore blocks the first control-plane step. A 1.36 worker is premature while it can still contact 1.35. Treat these bounds as an initial screen. Follow release-specific upgrade prerequisites even when a combination fits this table.

**Decision exercise.** A cluster has kubectl 1.34, kubelets at 1.35 and a webhook supported only through 1.35. Can the mixed phase start? Hold. Move the client to a compatible version and test a webhook release that supports both minors. Confirm every node pool and other dependency before proceeding.

## 3. Lab safety and environment

All seven labs are read-only inventory or tabletop exercises. No commands here upgrade a cluster, drain a node or change admission. Use a staging context with approved read access. Use a separate approved procedure for execution. Record the cluster identifier, provider, region, release channel, current patch, proposed target patch, change owner and review date.

```powershell
kubectl config get-contexts
$ctx = (Read-Host 'Exact approved staging context').Trim()
if (!$ctx) { throw 'Context required' }
function Invoke-Ch048Kubectl {
    & kubectl --context $ctx --request-timeout=30s @args
    if ($LASTEXITCODE -ne 0) { throw 'Record the API or permission failure before continuing' }
}
Invoke-Ch048Kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}'
```

Compare the endpoint with the intended environment before continuing. Keep the kubeconfig unchanged and never export raw credentials. Run each inventory query separately. A missing API, access denial or timeout is an evidence gap. Record which checks are unavailable and use authorized provider or monitoring evidence instead. Do not count missing results as a pass.

## 4. Lab 1 — Inventory versions and node pools

```powershell
Get-Date -AsUTC -Format o
$versions = Invoke-Ch048Kubectl version -o json | ConvertFrom-Json
$versions.clientVersion.gitVersion
$versions.serverVersion.gitVersion
$nodes = Invoke-Ch048Kubectl get nodes -o json | ConvertFrom-Json
foreach ($node in $nodes.items) {
    $info = $node.status.nodeInfo
    $ready = @($node.status.conditions | Where-Object { $_.type -eq 'Ready' })
    $eligible = $node.metadata.uid -and !$node.metadata.deletionTimestamp -and
        $ready.Count -eq 1 -and $ready[0].status -eq 'True' -and !$node.spec.unschedulable -and
        ![string]::IsNullOrWhiteSpace($info.kubeletVersion)
    [pscustomobject]@{
        Name = $node.metadata.name
        UID = $node.metadata.uid
        Zone = $node.metadata.labels.'topology.kubernetes.io/zone'
        Kubelet = $info.kubeletVersion
        Runtime = $info.containerRuntimeVersion
        OS = $info.osImage
        Architecture = $info.architecture
        Ready = $ready.status
        ReviewRequired = !$eligible
        Deleting = [bool]$node.metadata.deletionTimestamp
        Cordoned = ($node.spec.unschedulable -eq $true)
    }
}
```

Reconcile missing workers against the expected pool inventory. Investigate every ReviewRequired row, including intentionally cordoned workers. A clear row still requires pressure, capacity, disruption and compatibility checks. A server version response identifies the API endpoint that answered. It cannot prove every HA replica has converged. Consult provider operation status or the self-managed control-plane inventory. Map nodes to pools using provider metadata and include pools scaled to zero, node templates and autoscaler launch settings. A Node list alone omits those pools.

### Record an upgrade inventory

| Component | Current | Target | Owner | Compatibility evidence |
|---|---|---|---|---|
| API server | From cluster | Approved release | Platform team | Official skew policy |
| Kubelet/node image | Per node pool | Approved release | Node team | OS/runtime support |
| CNI | Installed version | Supported version | Network team | Vendor compatibility |
| CSI | Installed version | Supported version | Storage team | Driver support |
| CoreDNS/kube-proxy | Installed version | Supported version | Platform team | Provider matrix |
| Ingress/controller | Installed version | Supported version | Application platform | Release notes |
| Admission/policy | Installed version | Supported version | Security team | API/CEL/webhook support |

For every row record the exact build, supported source and target, compatibility during mixed operation, required change order, test result and recovery owner. Unknown compatibility for a critical component blocks approval.

## 5. Lab 2 — Separate served APIs from APIs in use

```powershell
Invoke-Ch048Kubectl api-versions
Invoke-Ch048Kubectl api-resources -o wide
Invoke-Ch048Kubectl get apiservices
$crds = Invoke-Ch048Kubectl get crds -o json | ConvertFrom-Json
foreach ($crd in $crds.items) {
    [pscustomobject]@{
        Name = $crd.metadata.name
        Served = ($crd.spec.versions | Where-Object { $_.served } | ForEach-Object { $_.name }) -join ','
        Storage = ($crd.spec.versions | Where-Object { $_.storage } | ForEach-Object { $_.name }) -join ','
        StoredHistory = $crd.status.storedVersions -join ','
        Conversion = $crd.spec.conversion.strategy
    }
}
```

Discovery lists what the current server serves. A live object may be returned in a newer representation even while an old client still submits requests to a deprecated endpoint. Build an evidence record for each removal between the source and target.

1. Read the target release notes and [API migration guide](https://kubernetes.io/docs/reference/using-api/deprecation-guide/). Identify removals, replacement fields and behavior changes.
2. Render every Helm and Kustomize environment using release inputs. Include operators, scheduled jobs, rollback manifests and external clients. A text search of templates can miss generated API versions.
3. Correlate client warnings, audit events and monitoring across a window that includes scheduled and infrequent jobs. Identify the caller, resource, verb and owner.
4. For CRDs, compare served versions, the version used for new writes and storedVersions. Changing the storage flag does not rewrite old objects. Test conversion webhooks and use the supported storage migration process before retiring an old version. Never clear storedVersions merely to suppress a warning.
5. Validate migrated resources against a representative target-version staging API. Check reconciliation and application behavior. A current-cluster dry run cannot prove target compatibility.

If the API server metric is collected in Prometheus, use this discovery query.

```promql
max by (group, version, resource, subresource, removed_release) (
  apiserver_requested_deprecated_apis
) == 1
```

The gauge flags use observed by an API server process. It does not count calls, identify the client or preserve complete history across restarts. Review a range covering the change cycle and use audit evidence for attribution. An empty result may indicate missing telemetry.

**Historical example.** Kubernetes 1.22 stopped serving extensions/v1beta1 Ingress. Migration to networking.k8s.io/v1 also requires a pathType per path and the nested service name and port structure. Replacing only apiVersion can leave an invalid manifest. Use the removal list for your actual target.

## 6. Lab 3 — Sequence add-ons and admission dependencies

```powershell
Invoke-Ch048Kubectl -n kube-system get 'deployments,daemonsets' -o wide
Invoke-Ch048Kubectl get storageclasses
Invoke-Ch048Kubectl get csidrivers
Invoke-Ch048Kubectl get ingressclasses
Invoke-Ch048Kubectl get validatingwebhookconfigurations
Invoke-Ch048Kubectl get mutatingwebhookconfigurations
Invoke-Ch048Kubectl get validatingadmissionpolicies
Invoke-Ch048Kubectl get validatingadmissionpolicybindings
```

Include controllers outside kube-system and provider-managed components that are not visible through these queries. Match live image references to release records. For each dependency, decide whether it must change before the control plane, during a provider-managed step or afterward. Where no release supports both source and target, stop and obtain a supported migration path.

| Dependency | What to test in target staging |
|---|---|
| CNI, DNS and Service routing | Start a new Pod, allocate its IP, resolve DNS and reach a Service across nodes. |
| CSI and snapshot components | Provision, attach and mount isolated storage. Verify write, read and restore. |
| Ingress and Gateway controllers | Exercise a real test route, TLS and backend health. |
| Admission and conversion webhooks | Test new object shapes, supported review versions, TLS, backend readiness, expected allow and deny decisions. |
| Autoscaler and node agents | Bring up a canary node using the intended image and confirm agents become healthy. |
| Metrics, logging and tracing | Confirm fresh test telemetry reaches the backend and a test alert reaches the intended route. |

Existing Pods can keep serving while every replacement fails admission. Test creation as well as steady-state traffic.

## 7. Lab 4 — Prove recovery for cluster state and application data

```powershell
Invoke-Ch048Kubectl get statefulsets -A
Invoke-Ch048Kubectl get pvc -A
Invoke-Ch048Kubectl get pv
Invoke-Ch048Kubectl get pdb -A
```

Run the following only if the CSI snapshot APIs are installed and accessible.

```powershell
Invoke-Ch048Kubectl get volumesnapshotclasses.snapshot.storage.k8s.io
Invoke-Ch048Kubectl get volumesnapshots.snapshot.storage.k8s.io -A
```

| Recovery layer | Evidence required before the change |
|---|---|
| Kubernetes state | For self-managed clusters, tested etcd and control-plane recovery with required certificates and encryption configuration. For managed clusters, document provider responsibilities and the customer rebuild or restore procedure. |
| Application data | Database-consistent backup, retained logs where required, restore to an isolated target and verified application reads and writes. |
| Storage | Volume topology, snapshot readiness where applicable, ability to mount restored volumes and consistency across dependent volumes. |
| Configuration and identity | GitOps revision, chart inputs, registry availability, recovery of required keys and identities without disclosing credentials. |

An etcd snapshot does not contain application data stored on external volumes. A ready volume snapshot alone cannot prove database consistency. Verify quorum, replication lag, leader placement and backup continuity with the database owner.

**Restore exercise.** A simulated outage starts at 14:00 UTC. The latest verified recoverable write is from 13:52 and service validation finishes at 14:37. The potential data-loss interval is eight minutes and recovery takes 37 minutes. Against a five-minute recovery point objective (RPO) and a 45-minute recovery time objective (RTO), the time objective passes and the recovery point fails. Hold the change until the recovery gap is addressed and retested.

## 8. Lab 5 — Decide whether the next worker can leave service

```powershell
Invoke-Ch048Kubectl get nodes -o wide
Invoke-Ch048Kubectl get pdb -A -o wide
Invoke-Ch048Kubectl get 'deployments,statefulsets,daemonsets' -A
Invoke-Ch048Kubectl get pods -A --field-selector=status.phase=Pending -o wide
Invoke-Ch048Kubectl get volumeattachments.storage.k8s.io
```

Select the proposed canary worker from the recorded pool. This query is read-only. It does not cordon the node.

```powershell
$worker = (Read-Host 'Exact canary worker name from inventory').Trim()
if (!$worker -or $worker -cnotin $nodes.items.metadata.name) { throw 'Check worker identity' }
Invoke-Ch048Kubectl describe node $worker
Invoke-Ch048Kubectl get pods -A --field-selector "spec.nodeName=$worker" -o wide
```

For each displaced Pod, identify the owner, effective requests, eligible destinations, volume zone, local data and matching disruption budget. Include DaemonSet overhead, maximum Pod counts, subnet addresses, compute quotas and device requirements. Use current consumption to assess performance risk and resource requests to assess placement.

**Capacity exercise.** Three healthy replicas have minAvailable 2, so one voluntary disruption is normally permitted. A replacement requests 1500m CPU. Its only storage-compatible worker has 1000m unrequested CPU. Another zone has 4000m available. The first eviction could succeed while the replacement stays Pending, exhausting the disruption allowance. Hold the drain and secure at least 500m additional eligible headroom plus any unaccounted overhead. Verify the actual placement constraints again.

Use Chapter 047 to rehearse eviction behavior. Its selector-limited drain cannot establish that a production worker is empty. Coordinate with provider automation and avoid a competing manual drain. For node replacement, verify the new node's UID, Lease progress, agent health and workload placement. For in-place upgrades, follow the platform procedure for draining and reopening scheduling.

## 9. Lab 6 — Design a staging rehearsal

Record a baseline for the same workload mix and observation period used after each step. Define stop conditions in advance with the service owner. The following values are illustrative training criteria, not universal Kubernetes thresholds.

| Signal | Example decision rule | Evidence |
|---|---|---|
| Customer transactions | Hold if success drops below 99.9% over five minutes with representative traffic | Request counts and error classification |
| Tail latency | Hold if p99 exceeds 300 ms for five minutes | Comparable traffic and latency distributions |
| Admission | Stop on an unexpected denial or an allowed prohibited request | Positive and negative test outcomes and policy identity |
| Data safety | Stop on lost quorum, unverified writer identity or failed consistency check | Database owner verification |
| Telemetry | Pause if a required signal stops reporting | Last sample, ingestion delay and alert delivery |

### Rehearsal sequence

1. Verify the supported hop, restore results, spare capacity and owners. Identify the last reversible action and the recovery route after it.
2. Rehearse required pre-upgrade fixes, including a compatible controller or webhook release. Verify existing behavior on the source version.
3. Use the supported control-plane procedure. Check every intermediate skew state and follow the platform's required add-on order.
4. Validate API readiness, RBAC, identity, controller reconciliation and creation of a fresh test workload before risking more capacity.
5. Upgrade a canary worker or pool. Test replacement scheduling, cross-node traffic, DNS, storage, data consistency and monitoring.
6. Advance only after the agreed observation window passes. Recheck before each batch and repeat for each required minor hop.

**Decision record.** For every stage, record UTC time, observed versions, evidence location, owner, pass or hold decision, unresolved risk and recovery action. A tabletop plan is a deliverable from this lab. Mark actual execution pending until a staging change has been performed and assessed.

## 10. Lab 7 — Diagnose a webhook failure after the control-plane change

A Deployment still serves requests from existing Pods. A new ReplicaSet reports FailedCreate after the API server upgrade. No Pending replacement appears. One worker pool still uses the previous minor version.

**First decision** — Pause worker rotation. Removing the existing replicas could exhaust the only serving capacity. A failed Pod admission leaves no new Pod to find with a Pending filter.

Run the following against an authorized staging reproduction or use equivalent sanitized incident evidence. Choose the affected namespace and ReplicaSet from the observed workload.

```powershell
$ns = (Read-Host 'Affected namespace').Trim()
if ($ns -cnotmatch '^[a-z0-9][a-z0-9-]*$') { throw 'Check namespace' }
Invoke-Ch048Kubectl -n $ns get 'deployment,replicaset,pods' -o wide
$rs = (Read-Host 'ReplicaSet name from the affected rollout').Trim()
if ($rs -cnotmatch '^[a-z0-9][a-z0-9.-]*$') { throw 'Check ReplicaSet name' }
$rsUid = Invoke-Ch048Kubectl -n $ns get replicaset $rs -o jsonpath='{.metadata.uid}'
if (!$rsUid) { throw 'Missing ReplicaSet UID' }
Invoke-Ch048Kubectl -n $ns get events --field-selector "involvedObject.uid=$rsUid" --sort-by=.metadata.creationTimestamp
```

Events can expire or aggregate repeated failures. Correlate them with API audit and controller logs. Match the webhook name in the error to an entry in the configuration. The webhook name and configuration name may differ.

```powershell
$configs = Invoke-Ch048Kubectl get validatingwebhookconfigurations -o json | ConvertFrom-Json
foreach ($config in $configs.items) {
    foreach ($hook in $config.webhooks) {
        [pscustomobject]@{
            Configuration = $config.metadata.name
            Webhook = $hook.name
            FailurePolicy = $hook.failurePolicy
            TimeoutSeconds = $hook.timeoutSeconds
            ReviewVersions = $hook.admissionReviewVersions -join ','
            ServiceNamespace = $hook.clientConfig.service.namespace
            ServiceName = $hook.clientConfig.service.name
            URLBased = ($null -ne $hook.clientConfig.url)
        }
    }
}
```

| Observed evidence | Interpretation and response |
|---|---|
| Webhook returned a deliberate denial | Review the violated rule and submitted object. Changing failurePolicy does not override a successful denial response. |
| Failed calling webhook, timeout or TLS error | Check Service endpoints, API-server connectivity, CA trust, certificate names and expiry. Fail can reject a request on a call error. Ignore can skip that failed check. |
| Request or response version error | Review AdmissionReview versions, supported object fields, matching rules and webhook release compatibility. |
| Pod exists with FailedScheduling | Admission succeeded for that Pod. Check capacity and placement before blaming the webhook. |

For a Service-backed webhook, check EndpointSlices in the **webhook Service namespace**. A URL-backed webhook needs its own endpoint checks. Repair the dependency using a tested compatible version. Do not globally disable policy to make the upgrade proceed. If the failed webhook also blocks its own repair, escalate to the documented emergency recovery procedure.

**Resume only after** new approved Pods are created and Ready, prohibited requests are still denied, traffic is healthy and the remaining pool fits the provider's skew policy. A worker one minor behind is not by itself evidence of the webhook failure.

## 11. Managed and self-managed recovery paths

| Platform | Upgrade checks | Recovery planning |
|---|---|---|
| [Amazon EKS](https://docs.aws.amazon.com/eks/latest/userguide/update-cluster.html) | Verify the next supported minor, node group prerequisites, upgrade insights, networking and add-on builds. | AWS documents a [conditional rollback](https://docs.aws.amazon.com/eks/latest/userguide/rollback-cluster.html) to the previous minor. Initiate within seven days of upgrade completion. Require an ACTIVE cluster after an in-place upgrade, a supported target and compatible features. An end-of-extended-support auto-upgrade is ineligible. An extended-support target requires the EXTENDED policy. Review rollback insights first. Return upgraded managed node groups to the previous version before rolling back the control plane. Check add-on and other compute responsibilities separately. |
| [Azure AKS](https://learn.microsoft.com/en-us/azure/aks/upgrade-options) | Confirm offered upgrades, node pool versions, surge quota, subnet capacity, PDBs and zone-bound disks. | Record the supported repair or replacement path. Surge capacity in the wrong zone may not help the affected workload. |
| [Google GKE](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/cluster-upgrades) | Check release channel, maintenance policy, cluster mode and node pool strategy. | Verify the specific recovery options for that operation and mode. Do not infer control-plane reversibility from a node pool option. |
| [kubeadm](https://kubernetes.io/docs/tasks/administer-cluster/kubeadm/kubeadm-upgrade/) | Use the exact release instructions. Plan the first control-plane node separately, then additional control-plane nodes, then workers. Follow per-node package, kubeadm, drain and kubelet instructions. | Preserve etcd, configuration and key recovery evidence. Rehearse recovery outside production before relying on it. |

A Deployment rollout undo changes a workload revision. It cannot reverse a cluster upgrade, restore a database or reconcile incompatible CRD storage. A provider rollback can leave add-ons, node images and application state requiring separate action. Recheck supported versions immediately before each step.

## 12. Upgrade failure patterns

| Symptom | Likely cause | Investigation |
|---|---|---|
| API resource no longer recognized | Removed or unserved API, missing CRD or discovery failure | Manifests, release notes, CRDs |
| Admission denies new Pods | Webhook/policy incompatibility | API errors, webhook endpoints |
| Node NotReady after upgrade | Kubelet/runtime/CNI incompatibility | Node conditions, kubelet logs |
| Pods stuck ContainerCreating | CNI/CSI/runtime issue | Pod events and node agents |
| StatefulSet stuck | PVC attach, quorum, topology | PV, CSI, DB replication |
| DNS failures | CoreDNS/network mismatch | CoreDNS logs, DNS tests |
| Service routing errors | kube-proxy/eBPF/CNI issue | Dataplane and endpoint health |
| PDB blocks drain | Insufficient healthy replicas | PDB status, readiness |
| Cluster autoscaler fails | Unsupported controller version | Autoscaler logs and API compatibility |
| Monitoring gaps | Agent/version mismatch | Metrics/log pipelines |

## 13. Production upgrade runbook

### Phase A — Prepare

1. Record cluster/provider, current versions, target release and supported upgrade path.
2. Inventory all node pools, zones, OS images, workloads and add-ons.
3. Review version-skew policy and API deprecation reports.
4. Test backup and restore. Document RPO/RTO and rollback constraints.
5. Confirm capacity, PDBs, storage topology and application failover.
6. Run a complete staging upgrade and acceptance suite.
7. Approve change window, owners, communications and abort thresholds.

### Phase B — Execute

1. Establish SLI baseline and incident bridge.
2. Complete prerequisite compatibility changes and upgrade the control plane with the supported procedure.
3. Validate API, authentication, RBAC, admission and core controllers.
4. Complete remaining add-on changes in the vendor-supported order.
5. Roll worker pools gradually with safe drain and capacity checks.
6. Validate each node Ready/Lease, Pod scheduling, CNI/CSI and workload health.
7. Stop immediately on unexpected error-budget consumption or data risk.

### Phase C — Validate

1. Confirm desired control-plane and kubelet versions within supported skew.
2. Verify Deployments, StatefulSets, DaemonSets and Jobs.
3. Check ingress, DNS, Service endpoints, networking and volume mounts.
4. Verify database replication, quorum, reads/writes and backup continuity.
5. Test admission, workload identity and security controls.
6. Confirm logging, metrics, tracing and alerts remain functional.
7. Record customer-facing SLIs and observation-window stability.

### Phase D — Recover or close

For failure, freeze subsequent upgrades, preserve evidence and choose a **provider-supported** forward-fix, node-pool rollback/replacement or cluster recovery plan. Do not promise a control-plane downgrade without explicit provider support. For success, close the change with actual times, versions, exceptions and outstanding risks.

## 14. Upgrade acceptance checklist

- [ ] Current and target versions verified against provider support.
- [ ] Kubernetes version-skew policy checked.
- [ ] Deprecated APIs and CRDs reviewed.
- [ ] CNI/CSI/CoreDNS/kube-proxy compatibility documented.
- [ ] Admission, ingress and autoscaler compatibility reviewed.
- [ ] etcd/control-plane and application backups verified through restore.
- [ ] Stateful quorum, storage topology and PDBs assessed.
- [ ] Staging upgrade and rollback/recovery rehearsal completed.
- [ ] Node pool surge and safe drain plan approved.
- [ ] Security and workload identity tested post-upgrade.
- [ ] Production SLI acceptance and observation plan documented.
- [ ] Actual lab execution and independent review completed before marking Lab Validated.

**Status:** Draft. Live testing and independent technical review remain pending.

## 15. References

- [Kubernetes Version Skew Policy](https://kubernetes.io/releases/version-skew-policy/)
- [Kubernetes Deprecation Guide](https://kubernetes.io/docs/reference/using-api/deprecation-guide/)
- [Upgrading kubeadm Clusters](https://kubernetes.io/docs/tasks/administer-cluster/kubeadm/kubeadm-upgrade/)
- [Kubernetes deprecation signals](https://kubernetes.io/docs/reference/deprecation-policy/)
- [CRD versions and stored data](https://kubernetes.io/docs/tasks/extend-kubernetes/custom-resources/custom-resource-definition-versioning/)
- [Admission webhook behavior](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/)
- [EKS rollback responsibilities](https://docs.aws.amazon.com/eks/latest/best-practices/rollback-cluster-upgrades.html)
- [Safely Drain a Node](https://kubernetes.io/docs/tasks/administer-cluster/safely-drain-node/)
- [Amazon EKS Update Cluster Version](https://docs.aws.amazon.com/eks/latest/userguide/update-cluster.html)
- [Azure AKS Upgrade Cluster](https://learn.microsoft.com/en-us/azure/aks/upgrade-options)
- [GKE Cluster Upgrades](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/cluster-upgrades)

---

[← Previous · 047](047-cordon-drain-and-node-maintenance.md) · [Chapter index](../README.md) · [Next · Chapter 049 — Certificate Management and Rotation →](049-certificate-management-and-rotation.md)
