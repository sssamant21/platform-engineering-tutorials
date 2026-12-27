# Chapter 104 — Upgrade, Recover and Validate a Production Cluster

**Track:** Kubernetes Administration · **Part 21 — Final Enterprise Kubernetes Capstone**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** Kubernetes administrators, SREs, platform engineers, DBREs and change approvers  
**Prerequisites:** Chapters 071–075, 076–090, 096–103; the disposable cluster and HA PostgreSQL lab from Chapters 101–102; PowerShell 7.4 or newer, kubectl, GitOps, monitoring, approved backups, IaC and a provider-supported Kubernetes upgrade path.

## Mission

Plan, execute and validate a controlled Kubernetes cluster upgrade in a **production-like, nonproduction environment**. Demonstrate compatibility assessment, safe control-plane/node sequencing, add-on updates, workload and data protection, recovery from upgrade faults, measurable SLO validation and formal operational handoff.

**Important:** This chapter does not authorize an upgrade on a live production cluster. Managed control-plane downgrades are commonly unsupported. A recovery plan may require forward-fix, node rollback, workload rollback or cluster rebuild and restore. Record the recovery method for each layer before starting.

## 1. Upgrade architecture and change boundaries

Run this project on an approved staging clone. Rehearse each transition the selected provider supports. Complete the backup, compatibility and recovery checks before the first change.

| Wave | Decision owner | Required evidence before continuing |
|---|---|---|
| Preparation | Platform and application owners | Supported intermediate versions, verified restore and approved plan |
| Prerequisites | Add-on owners | Bridge releases work with both source and target APIs |
| Control plane | Provider or control-plane operator | Operation complete, API reachable, admission and controllers functional |
| Add-ons | Network, storage and security owners | Connectivity, storage and enforcement tests pass |
| Canary workers | Node pool owner | New nodes accept representative workloads, including storage and identity checks |
| Remaining pools | Platform and DBRE | Redundancy, single-writer safety and client SLOs hold after each batch |
| Handoff | Independent verifier | Sustained service health, recovery proof and reconciled configuration |

An add-on may require an update before the API change or after a specific node transition. Follow the dependency matrix for the chosen distribution. If an intermediate combination lacks support, stop and redesign the route.

## 2. Lab 01 — Define upgrade scope and acceptance

Document source/target Kubernetes versions, provider/region, current node images, add-ons, operator versions, workloads, maintenance window, expected impact, owners, approvals, SLOs, RPO/RTO and budget.

```text
Change ID:
Provider cluster ID / account / region:
Source version:
Target supported version:
Change owner / approver:
Upgrade waves:
Dependency matrix:
Backups and recovery evidence:
Stop/go criteria:
Rollback or forward-fix:
SLO verification:
Communication and escalation:
```

Use current vendor/provider support matrices. Do not assume any target minor version is available in all cloud regions.

**Worked gate.** Carry forward the [Chapter 101](101-build-a-production-ready-kubernetes-cluster.md) HTTP test. At 20 attempts per second for 30 minutes, 36 failures out of 36,000 meet 99.9% success. A 37th fails. Include timeouts, require p95 below 300 ms and record individual wave intervals. Separately require a successful database transaction, a single authorized writer and both standbys caught up before promotion. Use the approved service targets if different.

Stop on missing telemetry, uncertain writer ownership, failed security controls or unexpected production impact. For a window ending at 22:00 UTC with 25 minutes for recovery, 15 for verification and five for contingency, decide by 21:15 UTC. Move the decision earlier for irreversible steps. Do not start a new wave unless its full observation period fits.

## 3. Lab 02 — Establish baseline and inventory

In a fresh PowerShell session run Chapter 101 section 7 against the approved lab. Keep `Invoke-Ch101` and `Confirm-Ch101`. Compare cloud account, provider resource ID and endpoint with the signed change record. Use a separate session and enrollment for any target-version clone. Verify namespace identities against independently recorded provisioning values.

```powershell
$uids104 = @{
    ch101 = Read-Host 'Approved ch101 namespace UID'
    'stateful-lab' = Read-Host 'Approved stateful-lab namespace UID'
    ch104 = Read-Host 'Approved ch104 namespace UID'
}
function Confirm-Ch104 {
    Confirm-Ch101
    foreach ($name in $uids104.Keys) {
        $observed = Invoke-Ch101 get namespace $name -o 'jsonpath={.metadata.uid}'
        if (!$uids104[$name] -or $observed -cne $uids104[$name]) { throw "Check namespace $name" }
    }
}
function Show-Ch104 {
    Confirm-Ch104
    [DateTimeOffset]::UtcNow.ToString('o')
    Invoke-Ch101 version
    Invoke-Ch101 get nodes -o wide
    Invoke-Ch101 get 'deployments,statefulsets,daemonsets' -A
    Invoke-Ch101 get pdb -A
    Invoke-Ch101 get clusters.postgresql.cnpg.io ledger -n stateful-lab
    Invoke-Ch101 get events -n ch101 '--sort-by=.metadata.creationTimestamp'
}
Show-Ch104
```

Have the platform owner provision the empty, restricted `ch104` namespace before running the block. Preserve the Chapter 101 web101 workload and [Chapter 102](102-deploy-a-highly-available-stateful-application.md) ledger database. Missing objects or empty node inventory block the rehearsal. Collect sanitized output before and after each wave. Event creation order may differ from recent repeats.

Capture client attempts, errors, p95/p99 latency, database role and replay positions, archive freshness, DNS, TLS, storage, GitOps revision, node pressure and cost. Establish a working independent access path and test the alert receiver.

## 4. Lab 03 — Kubernetes version skew and API compatibility

Inventory all API server minors that clients can reach. A load-balanced `kubectl version` samples one endpoint. Use provider operation status or individual control-plane inventory to confirm the full set. For modern upstream 1.x releases with kubelets at least 1.25, apply these rules before stricter distribution requirements.

- HA API servers may differ by at most one minor. Move through supported intermediate releases.
- A kubelet cannot be newer than any API server it uses or more than three minors behind one. Apply the same API bounds to modern kube-proxy. A kube-proxy at version 1.25 or newer must also be within three minors of its local kubelet in either direction.
- Keep kubectl within one minor of every reachable API server. Check scheduler, controller-manager and cloud-controller-manager separately. They must not lead the servers they use and generally may trail by one minor.

This helper checks API server spread, kubelet bounds and kubectl bounds. Pass integer minors for a single major. It excludes historical kubelets and does not evaluate patch support or provider restrictions.

```powershell
function Test-Ch104Skew {
    param(
        [Parameter(Mandatory)][int[]]$Api,
        [Parameter(Mandatory)][int[]]$Kubelet,
        [Parameter(Mandatory)][int]$Client
    )
    $range = $Api | Measure-Object -Minimum -Maximum
    $lo = $range.Minimum
    $hi = $range.Maximum
    if ($lo -lt 25 -or ($Kubelet | Measure-Object -Minimum).Minimum -lt 25) {
        throw 'Use version-specific historical rules'
    }
    $invalid = @($Kubelet | Where-Object { $_ -gt $lo -or $_ -lt ($hi - 3) })
    [pscustomobject]@{
        ApiSpreadOK = ($hi - $lo -le 1)
        ClientOK = ($Client -ge ($hi - 1) -and $Client -le ($lo + 1))
        InvalidKubeletMinors = $invalid
        Hold = (($hi - $lo -gt 1) -or ($Client -lt ($hi - 1)) -or
                ($Client -gt ($lo + 1)) -or ($invalid.Count -gt 0))
    }
}
Test-Ch104Skew -Api 33,34 -Kubelet 31,33 -Client 34
Test-Ch104Skew -Api 33,34 -Kubelet 30,34 -Client 35
```

The first illustrative case passes the arithmetic. In the second, kubelet 30 trails 34 by four minors, kubelet 34 leads 33, and client 35 leads 33 by two. A clear result cannot certify support.

```powershell
Confirm-Ch104
$crds104 = Invoke-Ch101 get crds -o json | ConvertFrom-Json
foreach ($crd in $crds104.items) {
    [pscustomobject]@{
        Name = $crd.metadata.name
        Served = ($crd.spec.versions | Where-Object served).name -join ','
        Storage = ($crd.spec.versions | Where-Object storage).name -join ','
        Stored = $crd.status.storedVersions -join ','
        Conversion = $crd.spec.conversion.strategy
    }
}
Invoke-Ch101 get 'validatingwebhookconfigurations,mutatingwebhookconfigurations'
Invoke-Ch101 get apiservices
```

Changing a CRD storage version does not rewrite existing objects. Migrate stored resources and verify old versions have been retired through the supported procedure before removing a version. Exercise conversion with representative objects. Render manifests and charts, examine audit or deprecated API request metrics over a representative interval, and check controller clients too.

In a separate enrolled **target-version** session run server dry-run with the deployment identity against reviewed nonsecret manifests. Check webhooks, defaults and field ownership. A source-server preview cannot establish target compatibility. A target preview cannot prove runtime reconciliation.

## 5. Lab 04 — Dependency and add-on matrix

Create a compatibility matrix:

| Component | Current | Target | Validation owner |
|---|---|---|---|
| Kubernetes control plane | Observed | Provider-supported | Platform |
| Node OS / kubelet | Observed | Compatible | Platform |
| CNI / kube-proxy | Observed | Supported | Network |
| CoreDNS | Observed | Supported | Platform |
| CSI / snapshots | Observed | Supported | Storage |
| Autoscaler / Karpenter | Observed | Supported | Platform |
| GitOps controller | Observed | Supported | Platform |
| Admission / policy | Observed | Supported | Security |
| PostgreSQL operator | Observed | Supported | DBRE |
| Ingress / Gateway API | Observed | Supported | Network |

Replace every placeholder with observed and approved versions. Add the exact compatibility source, review date, supported intermediate state, update order, owner and recovery method per row. For example, if an old CNI supports only the source API, find a bridge release supporting both APIs and test it on the old cluster first. Missing evidence blocks that wave.

## 6. Lab 05 — Preflight capacity and disruption safety

```powershell
Confirm-Ch104
Invoke-Ch101 get nodes -L topology.kubernetes.io/zone
Invoke-Ch101 get 'pdb,hpa,pvc' -A
Invoke-Ch101 get pods -A '--field-selector=status.phase=Pending'
Invoke-Ch101 api-resources '--api-group=metrics.k8s.io'
```

When the resource metrics API is available use `Invoke-Ch101 top nodes` for recent usage. Model placement using requests and eligible allocatable capacity after system and DaemonSet overhead. Check surge quotas, subnet IPs, registry throughput, taints, volume zones, topology constraints and allowed disruptions. Inspect the reason for each Pending Pod.

**Example.** Six workers with 3 CPU and 12 GiB each available for applications leave 15 CPU and 60 GiB after one is removed. A 13 CPU and 56 GiB workload leaves 2 CPU and 4 GiB. A 5 GiB surge Pod cannot fit even in aggregate. Add approved capacity before maintenance and verify each Pod fits an individual eligible worker. A positive PDB budget cannot create capacity.

## 7. Lab 06 — Backup and recovery readiness

Validate current backups for:
- Kubernetes configuration and GitOps repositories.
- Control-plane/etcd state where self-managed.
- PostgreSQL database-native backups and WAL archive.
- Persistent volumes/snapshots when appropriate.
- Secrets, encryption keys, DNS/ingress configuration.
- IaC state and node group definitions.

Restore disposable test data to an isolated instance and verify checksums. A successful backup job without a tested restore is not a recovery guarantee.

Record backup ID, consistent recovery point, archive timeline, key access and the elapsed time through a verified transaction. For self-managed etcd follow the release-specific snapshot verification and isolated restore procedure. Preserve encryption configuration and keys separately. For managed services document the provider’s restore boundary. Control-plane state cannot reconstruct external volume contents. Require the Chapter 102 section 17 recovery exercise before the first irreversible operation.

## 8. Lab 07 — GitOps freeze and change-control readiness

Freeze unrelated releases while keeping repair and monitoring paths functional. Run these checks from the approved Git checkout with a full, independently verified commit ID.

```powershell
$expected104 = Read-Host 'Approved full Git commit ID'
$head104 = git rev-parse --verify HEAD
if ($LASTEXITCODE -ne 0 -or $head104 -cne $expected104) { throw 'Revision mismatch' }
$dirty104 = git status --porcelain
if ($LASTEXITCODE -ne 0 -or $dirty104) { throw 'Require a clean checkout' }
$base104 = Read-Host 'Full previous release commit ID'
if ($base104 -cnotmatch '^(?:[0-9a-f]{40}|[0-9a-f]{64})$') { throw 'Invalid baseline' }
git diff --check $base104 $head104 '--'
if ($LASTEXITCODE -ne 0) { throw 'Review baseline and whitespace errors' }
Confirm-Ch104
Invoke-Ch101 get deployments -A
```

Compare the reconciler’s actual applied revision, image digests, chart versions and IaC plan with the record. A clean checkout says nothing about remote sync. Assign a decision owner, operator, independent verifier and communications lead. Record emergency access expiry and how any temporary repair will be reconciled into Git.

## 9. Lab 08 — Staging upgrade rehearsal

Create or select a disposable clone with representative CNI, CSI, admission, operator and workload configurations. Use the cloud provider's **current supported upgrade mechanism** or self-managed cluster lifecycle tooling. Do not invent generic `kubectl upgrade` commands: Kubernetes has no universal API command to upgrade managed control planes.

Record each command, provider operation ID, duration, node replacement, errors and recovery actions. Validate the exact target version in the test environment before planning production waves.

Use the approved lifecycle tool to reproduce the source configuration with synthetic data and isolated DNS, identity, Git destinations and backup prefixes. Never let a clone reconcile production objects or write to a source archive. Compare storage classes, node images, policies and quotas with the intended deployment. Record any nonrepresentative conditions. Rehearse the supported repair or rebuild path and time it before approving a wider change.

## 10. Lab 09 — Control-plane upgrade

Choose the row matching the actual lifecycle owner. Record the version-specific procedure, cluster identifier, operation ID and recovery contact before starting.

| Environment | Staging operation | Verification |
|---|---|---|
| Amazon EKS | Review upgrade insights and node prerequisites. Request one supported minor step through the cluster update workflow. | Wait for a successful update and active cluster. Check add-on and node versions separately. |
| Azure AKS | Check available upgrades and use a control-plane-only operation when supported by the change plan. | Confirm provisioning success and inventory each pool before its own wave. |
| GKE | Check regional availability, release channel, maintenance and automatic upgrade settings. Use the supported control-plane workflow for the selected mode. | Verify operation completion and any provider-managed pool changes. |
| kubeadm | Use the target minor’s package and upgrade instructions. Run `kubeadm upgrade plan` on the first control-plane node. | Follow the approved first-node apply and remaining-node procedure one at a time. Protect etcd quorum and verify each member. |

Do not issue a second upgrade because a local client timed out. Query the original operation first. Monitor independent authenticated requests, scheduling, admission, operators and client traffic. Recheck section 4 against the transition state. Pause worker promotion until the control-plane operation is complete, all reachable API servers support the proposed workers and critical transactions meet the agreed gate. Escalate a stalled managed operation to the provider.

## 11. Lab 10 — Core add-on validation

```powershell
Confirm-Ch104
Invoke-Ch101 get pods -n kube-system -o wide
Invoke-Ch101 get daemonsets -A
Invoke-Ch101 get apiservices
Invoke-Ch101 get events -n kube-system '--sort-by=.metadata.creationTimestamp'
```

Compare desired, scheduled, ready and unavailable DaemonSet counts per eligible pool. Account for intentional exclusions. Check each required APIService’s Available condition and query the actual API. Repeat Chapter 101’s authorized and denied connections, TLS, DNS, PVC persistence and admission tests. Verify autoscaling and certificate renewal paths separately. Record which components the provider manages. Stop on a broken dataplane even if every DaemonSet reports Ready.

## 12. Lab 11 — Canary node pool and replacement

Provision a small isolated worker pool at the approved kubelet, OS and runtime versions. Apply `lab.example.com/pool=ch104-canary` through the pool definition. Verify only the intended nodes match. Reserve the pool for test workloads with approved placement controls. If the pool has a dedicated taint, add only its reviewed toleration to the test fixture.

Save `canary.yaml`. Replace the zero digest with an approved architecture-compatible pause image digest before delivery. This short-lived Pod checks placement and startup. Use separate representative clients to test networking, identity and storage.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: wave-canary
  namespace: ch104
  labels: {app: wave-canary}
spec:
  restartPolicy: Never
  activeDeadlineSeconds: 300
  automountServiceAccountToken: false
  nodeSelector:
    lab.example.com/pool: ch104-canary
  securityContext:
    runAsNonRoot: true
    runAsUser: 65535
    seccompProfile: {type: RuntimeDefault}
  containers:
    - name: pause
      image: registry.k8s.io/pause@sha256:0000000000000000000000000000000000000000000000000000000000000000
      securityContext:
        allowPrivilegeEscalation: false
        capabilities: {drop: ["ALL"]}
      resources:
        requests: {cpu: 10m, memory: 16Mi}
        limits: {cpu: 100m, memory: 64Mi}
```

```powershell
Confirm-Ch104
$pool104 = @(Invoke-Ch101 get nodes -l lab.example.com/pool=ch104-canary -o name)
if (!$pool104.Count) { throw 'No canary workers found' }
$pool104
Invoke-Ch101 get nodes -o wide
Invoke-Ch101 create -n ch104 '--dry-run=server' '--validate=strict' -f ./canary.yaml
```

Review the returned node identities. Dry-run does not create or schedule anything. Deliver the reviewed fixture through its dedicated GitOps path. Confirm assignment, readiness and image ID before expiry. The Pod deadline does not bound unscheduled time. Use an independent cleanup timer. Remove this standalone Pod before draining its worker. Run the full section 2 soak on persistent test workloads, not this short-lived fixture. Expand one failure domain at a time after the gates pass.

## 13. Lab 12 — Controlled node drain and PDB verification

For provider-managed replacements, let the lifecycle controller own eviction. Do not run a competing drain. For a separate manual rehearsal use one disposable, previously schedulable worker without database Pods. Require current approval, verified replacement capacity and an independent operator.

```powershell
Confirm-Ch104
$node104 = Read-Host 'Approved worker name'
$nodeUid104 = Read-Host 'Expected worker UID'
function Confirm-Worker104 {
    param([Parameter(Mandatory)][bool]$Cordoned)
    Confirm-Ch104
    if ($node104 -notmatch '^[a-z0-9][a-z0-9.-]*$' -or !$nodeUid104) { throw 'Invalid worker record' }
    $node = Invoke-Ch101 get node $node104 -o json | ConvertFrom-Json
    if ($node.metadata.uid -cne $nodeUid104 -or $node.metadata.deletionTimestamp) { throw 'Worker identity changed' }
    if ([bool]$node.spec.unschedulable -ne $Cordoned) { throw 'Unexpected cordon state' }
    $node
}
$worker104 = Confirm-Worker104 -Cordoned $false
Invoke-Ch101 get pods -A "--field-selector=spec.nodeName=$node104" -o wide
Invoke-Ch101 get pdb -A
```

1. Resolve Pod owners, local data, attached volumes, PDB selectors, healthy counts, allowed disruptions and quorum. Stop for uncertain ownership, critical singletons, node pressure or insufficient placement capacity. A budget is a current observation, not a reservation.
2. Follow [Chapter 099 section 11](099-production-change-management-and-sre-runbooks.md) with the Chapter 101 helpers. Coordinate exclusive maintenance with the pool owner. Run `Confirm-Worker104 -Cordoned $false` immediately before `Invoke-Ch101 cordon $node104`. These separate commands cannot prevent a concurrent change. Stop on an already cordoned response, conflicting maintenance or uncertain ownership. Confirm the transition with `Confirm-Worker104 -Cordoned $true` and record the change ID and owner.
3. Immediately before drain run `$worker104 = Confirm-Worker104 -Cordoned $true` and stop unless the same node is still cordoned by this exercise. For this approved manual exercise run `kubectl @target101 drain $node104 --ignore-daemonsets --timeout=5m` and immediately check `$LASTEXITCODE`. A nonzero result stops the wave. Inspect remaining Pods, eviction responses and replacement readiness. A timeout can leave a partially drained worker cordoned. Do not force deletion, discard local data or bypass eviction protection.
4. If retaining the same worker, verify identity, Ready status, networking, storage and maintenance release before `Invoke-Ch101 uncordon $node104`. Run `Confirm-Worker104 -Cordoned $true` immediately before release. Only release a cordon owned by this exercise. Verify `Confirm-Worker104 -Cordoned $false` afterward. For a retired worker leave replacement to its owner and validate the new node’s independent identity. A reused name is insufficient.

A PDB limits voluntary disruption through the eviction API. It cannot guarantee placement or prevent involuntary failures. Verify service health, zone redundancy and database continuity after each batch.

## 14. Lab 13 — Stateful PostgreSQL continuity

Run these checks before, during and after each worker wave using the Chapter 102 test database. Use authorized TLS connections and an independent acknowledgement log. Verify the current role of every instance first.

```sql
SELECT current_database(), pg_is_in_recovery() AS standby,
       current_setting('transaction_read_only') AS read_only;
```

On the verified writer, inspect replication and archive evidence with a scoped observer.

```sql
SELECT application_name, state, sync_state, replay_lsn,
       pg_wal_lsn_diff(pg_current_wal_lsn(), replay_lsn) AS gap_bytes,
       write_lag, flush_lag, replay_lag
FROM pg_stat_replication ORDER BY application_name;
SELECT archived_count, last_archived_wal, last_archived_time,
       failed_count, last_failed_time, stats_reset
FROM pg_stat_archiver;
```

Expect two direct streaming standbys for this design. Investigate a missing sender. Lag can be NULL when idle. Check archive progress against actual WAL generation, repository objects and operator backup status. A cumulative failure count alone does not establish a current incident.

Through ledger-rw as the approved lab writer, use a fresh marker for every observation, including separate checks before, during and after each wave. Replace ch104-wave01 in both statements each time. Run the final position query on the same writer after the acknowledged commit.

```sql
BEGIN;
SET LOCAL statement_timeout = '5s';
INSERT INTO ha102.markers (request_id, detail)
VALUES ('ch104-wave01', 'canary verified');
COMMIT;
SELECT pg_current_wal_insert_lsn() AS barrier;
```

On each standby use a fresh snapshot and compare with the recorded barrier on the same timeline. Recheck until the agreed deadline.

```sql
SELECT pg_last_wal_replay_lsn() AS replayed;
```

After replay, run on the writer and independently on both standbys.

```sql
SELECT request_id, detail FROM ha102.markers WHERE request_id = 'ch104-wave01';
SELECT count(*) AS rows_seen, min(id) AS first_id, max(id) AS last_id,
       sum(id) AS id_sum,
       count(*) FILTER (WHERE payload <> 'record-' || id) AS mismatches
FROM ha102.sample;
```

Require the expected request ID **and** detail `canary verified` on each instance. Reject a NULL replay position or a changed writer during the barrier check. Expect exactly one matching marker, 1,000 sample rows, minimum ID 1, maximum ID 1000, sum 500500 and zero mismatches. The primary key enforces uniqueness. Count and sum alone can miss offsetting changes to the ID set. Keep the ID consistent across the insert and checks. On a connection loss during commit, reconcile the ID before retry. On a timeline change re-establish roles and evidence before comparing positions. Stop if fencing is uncertain. Check actual PVC attachments, client pool reconnection, operator health and the absence of lost acknowledged requests before continuing.

## 15. Lab 14 — Failure during upgrade: node pool regression

Simulate a pool-label mismatch without changing worker labels. Copy section 12’s Pod to `mismatch.yaml`. Change the name to `wave-mismatch` and the pool selector value to `ch104-absent`. Confirm the value matches neither existing workers nor autoscaler templates. Set an external removal deadline.

```powershell
Confirm-Ch104
$unexpected104 = Invoke-Ch101 get nodes -l lab.example.com/pool=ch104-absent -o name
if ($unexpected104) { throw 'Unexpected matching pool' }
Invoke-Ch101 create -n ch104 '--dry-run=server' '--validate=strict' -f ./mismatch.yaml
```

Sync the actual negative fixture only after approval. Then inspect it.

```powershell
Confirm-Ch104
Invoke-Ch101 describe pod wave-mismatch -n ch104
Invoke-Ch101 get pod wave-mismatch -n ch104 -o 'jsonpath={.status.conditions}'
```

Require PodScheduled False with reason Unschedulable and a selector-specific diagnostic. An image pull failure occurs after assignment and tests a different path. Remove the negative fixture through its owner. Run the positive canary under a fresh name and confirm placement, startup and client checks. Document a simulated selector failure separately from a real node image regression.

## 16. Lab 15 — Failure during upgrade: incompatible webhook

Use an isolated staging webhook scoped to a dedicated namespace and resource type, or conduct a tabletop. Never make a shared webhook unreachable. For the live exercise have the platform owner prepare a separate validating webhook matching only ConfigMap creation in the dedicated ch104 namespace, with failurePolicy Fail, sideEffects None and a short timeout. Verify its rule and namespace selection before introducing a missing test backend. Retain an independent recovery path.

```powershell
Confirm-Ch104
Invoke-Ch101 get 'validatingwebhookconfigurations,mutatingwebhookconfigurations'
Invoke-Ch101 get apiservices
Invoke-Ch101 get events -n ch104 '--sort-by=.metadata.creationTimestamp'
```

Run this preview before the fault, during it and after restoring the reviewed configuration.

```powershell
Confirm-Ch104
kubectl @target101 '--request-timeout=15s' create configmap admission-probe -n ch104 '--from-literal=probe=ok' '--dry-run=server'
$probeExit104 = $LASTEXITCODE
"Admission preview exit=$probeExit104"
```

Require success before and after, and a diagnostic naming the intended failed webhook during the fault. Check a permitted control namespace separately. A timeout, RBAC denial or unrelated invalid manifest cannot establish this failure. Inspect the backend Service, EndpointSlices, port, DNS, trust bundle and certificate names. Revert only the lab registration or repair its backend. Repeat a required security denial to verify protection remains effective.

An aggregated APIService’s Available condition does not test admission or CRD conversion. For conversion failures inspect the CRD webhook and compare reads through its supported served versions in a controlled clone. Preserve CRDs, finalizers and security controls.

## 17. Lab 16 — Upgrade rollback, forward-fix and rebuild decision

Distinguish:
1. **Workload rollback:** revert application Git revision.
2. **Node rollback:** replace canary nodes with a supported prior image/version when permitted.
3. **Add-on rollback:** use vendor-supported version compatibility and migration procedures.
4. **Control-plane forward-fix:** repair compatible components when downgrade is unsupported.
5. **Cluster rebuild:** provision a new supported cluster, restore configuration and data, then validate traffic cutover.

**Provider checks.** For EKS, verify eligibility for a control-plane rollback to the preceding minor version and initiate it within seven days of upgrade completion. For AKS, check the recorded previous node pool version and the seven-day window after that pool’s upgrade. A pool rollback leaves the AKS control plane in place. Check the current provider restrictions before selecting either path.

For each path, document decision owner, last safe rollback point, data/schema compatibility, RTO/RPO and expected impact. **Do not claim `terraform apply` or Helm rollback can reverse a completed managed control-plane or database data-format upgrade.**

**Decision exercise.** The API upgrade completed and a canary cannot mount its test volume. Pause the remaining pools. Inspect claim binding, attachment events, node driver registration and the compatibility matrix. If an approved driver release supports both states, repair the canary and repeat persistence tests. If no supported bridge exists, preserve the healthy pool and escalate to the rebuild owner. Keep the old database writer fenced before allowing writes at a recovery site.

## 18. Lab 17 — Post-upgrade reliability and security validation

Run the same synthetic transactions and load profile used in the baseline. Compare p95/p99 latency, error rate, throughput, CPU throttling, memory, storage latency, replication lag and capacity. Validate:
- TLS/certificates and workload identity.
- RBAC, Pod Security Admission and NetworkPolicy enforcement.
- DNS/ingress, CNI and CSI behavior.
- GitOps convergence and operator status.
- Backups, alerts, logs and traces.
- Node topology and failover behavior.

An upgrade is not accepted until user-visible health and security checks pass.

Use the same traffic mix, client locations, duration and timeout policy. Include missing samples as an evidence gap. At 36,000 attempts, 42 failures give about 99.883% success and fail the section 2 gate even if p95 improves. Review per-wave results so a brief outage is not hidden by the aggregate.

## 19. Lab 18 — Disaster recovery and operational handoff

Execute a controlled restore test to an isolated recovery environment. Confirm the new cluster version can read restored manifests, secrets and data. Validate PostgreSQL recovery compatibility and application transactions. Record recovery times and remaining gaps.

Prepare:
- Final change record and version matrix.
- IaC/Git revisions and cloud operation IDs.
- Before/after dashboards and test results.
- Backup/restore evidence.
- Runbook and escalation updates.
- Known issues, remediation owners and due dates.
- Cost and temporary-resource cleanup.

Restore into separate storage and isolate outbound side effects. Compare the latest recoverable transaction with simulated loss time for RPO. Measure RTO through verified client service. Require marker and sample checks from section 14 and evidence that the original writer was protected. Record who can authorize a real cutover.

## 20. Upgrade acceptance matrix

| Domain | Minimum evidence | Pass condition |
|---|---|---|
| Versions | API, kubelet, add-on inventory | Supported combinations |
| Control plane | API/auth/admission health | Operations functional |
| Networking | DNS, ingress, policy tests | Correct routing/isolation |
| Storage | PVC and snapshot tests | Durable operations |
| Scheduling | PDB, topology, canary drain | Capacity and resilience |
| Stateful service | Primary/replicas and transactions | Single-writer integrity |
| GitOps/operators | Reconciliation and CR status | Intended state converged |
| Observability | Synthetic alerts and telemetry | Detection operational |
| Security | RBAC, TLS, admission, identities | No regression |
| Recovery | Restore test, RTO/RPO | Approved targets met |
| FinOps | Node hours and cloud resource inventory | Cost accounted for |

**Final acceptance checklist:**
- [ ] Source and target versions confirmed provider-supported.
- [ ] Deprecated API and CRD compatibility reviewed.
- [ ] Add-on and operator matrix approved.
- [ ] Preflight capacity, PDBs and backups validated.
- [ ] Staging rehearsal completed with evidence.
- [ ] Control-plane and node waves executed safely.
- [ ] PostgreSQL single-writer safety and data integrity preserved.
- [ ] Failure simulations detected and recovered.
- [ ] Application SLOs and security controls revalidated.
- [ ] Restore and recovery path independently tested.
- [ ] Change record and runbooks updated.
- [ ] Independent reviewer signed off on acceptance.

Record Pass, Fail, Blocked or Not executed for every gate. Separate simulated evidence from live results. A missing mandatory test keeps acceptance open.

## 21. Troubleshooting runbook

| Symptom | First checks | Response |
|---|---|---|
| API errors after upgrade | Version, auth, webhooks, provider events | Halt waves and repair supported dependencies |
| Nodes fail to join | IAM, image, bootstrap, CNI, quotas | Repair canary pool |
| Pods Pending | Events, requests, taints, affinity, volume binding | Restore scheduling/capacity |
| DNS/ingress regression | CoreDNS, CNI, endpoints, TLS | Roll back supported add-on/config |
| PVC attach failure | CSI, topology, driver logs | Restore storage compatibility |
| PostgreSQL unhealthy | Operator, role, replication, WAL, storage | Protect data and follow DBRE runbook |
| GitOps drift | Repo revision, controller logs | Reconcile approved state |
| SLO degradation | App metrics, traces, dependencies | Pause and choose a supported repair |
| Cost spike | Surge nodes, LB, disks, logs | Remove only approved temporary resources |

## 22. Cleanup and lessons learned

Remove test-only canary resources and old node pools **only after** workloads, volumes and backups are confirmed safe. Verify no unexpected public IPs, disks, load balancers or billable nodes remain. Preserve logs, change records and recovery evidence. Conduct a blameless review of technical and process gaps.

Retain a supported fallback pool until the owner releases it. Check change freezes, maintenance exclusions and temporary access have been removed. Hand off the evidence and outstanding risks to the final assessment.

## 23. Production takeaways

Keep a separate decision record for each upgrade wave. A successful version change closes the API operation. Application health, database continuity, security and recoverability determine whether the next wave can start.

## References

- [Kubernetes version skew](https://kubernetes.io/releases/version-skew-policy/)
- [Deprecated API migration](https://kubernetes.io/docs/reference/using-api/deprecation-guide/)
- [CRD version migration](https://kubernetes.io/docs/tasks/extend-kubernetes/custom-resources/custom-resource-definition-versioning/)
- [Admission webhooks](https://kubernetes.io/docs/reference/access-authn-authz/extensible-admission-controllers/)
- [EKS control-plane rollback](https://docs.aws.amazon.com/eks/latest/userguide/rollback-cluster.html)
- [AKS node pool rollback](https://learn.microsoft.com/en-us/azure/aks/roll-back-node-pool-version)
- [EKS upgrades](https://docs.aws.amazon.com/eks/latest/userguide/update-cluster.html)
- [AKS control-plane-only upgrade](https://learn.microsoft.com/en-us/azure/aks/upgrade-aks-control-plane)
- [GKE upgrades](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/upgrading-a-cluster)
- [kubeadm upgrades](https://kubernetes.io/docs/tasks/administer-cluster/kubeadm/kubeadm-upgrade/)
- [Safe node drain](https://kubernetes.io/docs/tasks/administer-cluster/safely-drain-node/)
- [Eviction API](https://kubernetes.io/docs/concepts/scheduling-eviction/api-eviction/)
- [Node selection](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/)
- [kubectl top](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_top/)
- [PostgreSQL monitoring](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [PostgreSQL WAL functions](https://www.postgresql.org/docs/18/functions-admin.html)
- [CloudNativePG replication](https://cloudnative-pg.io/docs/1.31/replication/)
- [etcd operations](https://kubernetes.io/docs/tasks/administer-cluster/configure-upgrade-etcd/)

**Draft.** Local API, scheduler and database checks cover selected exercises. Actual upgrade, recovery qualification and independent acceptance remain pending.

---

[← Previous · 103](103-simulate-complex-kubernetes-failures.md) · [Chapter index](../README.md) · [Next · Chapter 105 — Kubernetes Administrator and SRE Final Assessment →](105-kubernetes-administrator-and-sre-final-assessment.md)
