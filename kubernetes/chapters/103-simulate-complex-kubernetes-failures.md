# Chapter 103 — Simulate Complex Kubernetes Failures

**Track:** Kubernetes Administration · **Part 21 — Final Enterprise Kubernetes Capstone**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** SREs, Kubernetes administrators, DBREs, incident commanders and platform engineers  
**Prerequisites:** Chapters 071–075, 096–102; disposable cluster from Chapter 101, PowerShell 7.4 or newer, kubectl, the PostgreSQL service from Chapter 102, GitOps, metrics/logs/traces, verified test backups and a second cluster for optional regional drills.

## Mission

Conduct a controlled chaos and disaster-recovery exercise across Kubernetes and a highly available stateful service. Diagnose faults using evidence, prevent cascading impact, make safe recovery decisions, verify customer-visible service health and produce an incident review.

**Critical safety rule:** every fault is authorized, scoped to disposable nonproduction resources, time-bounded and reversible. Never disable production control planes, delete production PVCs, corrupt real data, or create a split-brain database scenario for training.

## 1. Fault domains and failure model

Use two independent probes. The static HTTP application in [Chapter 101](101-build-a-production-ready-kubernetes-cluster.md) does **not** access PostgreSQL. Use the database client from [Chapter 102](102-deploy-a-highly-available-stateful-application.md) to measure transaction continuity separately.

| Path | Evidence to collect | Question to answer |
|---|---|---|
| Private HTTP client to web101 | DNS, Service selector, EndpointSlices, response body | Is the request reaching the intended release? |
| Database client to ledger-rw | TLS, server role, commit acknowledgement, independent request log | Can the client safely write and read back a transaction? |
| Primary to two standbys | Sender and receiver state, replay position and retained WAL | Can both copies catch up within the approved window? |
| Operator and GitOps to API | Desired revision, applied revision, status and events | Can a correction reach the workload? |
| Worker to storage | Scheduling, claim binding, volume topology, attach and mount events | At which step did startup stop? |

For each drill separate the injected change, observed symptoms, measured user impact, supporting evidence, mitigation and verified recovery. Simultaneous alerts do not establish a causal chain.

## 2. Lab 01 — Incident charter, scope and safety controls

Create a signed-off experiment plan:

```text
Experiment ID:
Owner and approver:
Primary/secondary clusters:
Namespace and test-only resources:
Affected service:
SLO, RTO, RPO and data-integrity targets:
Fault injection method:
Expected steady state:
Blast radius and duration:
Abort criteria:
Recovery/rollback:
Communication and on-call:
Evidence location:
```

Set a maximum experiment duration and an explicit stop signal. Confirm who has authority to terminate the exercise. If any required control is missing, do not proceed.

**Example limits.** Use one fault at a time except for sections 14 and 18. Assign a safety officer with independent access. Stop adding faults at the first unexpected effect. Limit each application fault to three minutes and reserve a separate recovery window. Stop immediately for uncertain writer ownership, unexpected data loss, affected shared resources, lost monitoring, missed rollback deadline or exhausted budget. On stop, freeze promotion, invoke the approved recovery path and escalate unresolved risk.

Rehearse removal of each fixture and confirm a recent isolated restore before any disruptive test. Record the owning Git path, original values, expiry, recovery operator and independent observer. Start the next drill only after section 19 passes for the previous one.

## 3. Lab 02 — Establish a clean baseline

Run Chapter 101 section 7 in a fresh PowerShell session to establish `Confirm-Ch101` and `Invoke-Ch101`. Verify the approved provider account and cluster identity independently. Retain the three-replica `web101` Deployment and Service in `ch101` and the CloudNativePG `ledger` cluster in `stateful-lab`. Provision a separate empty `ch103` namespace with restricted Pod Security Admission, quotas and appropriate network isolation for disposable fixtures. Keep the three paths under separate ownership.

```powershell
$app103 = 'ch101'
$db103 = 'stateful-lab'
$lab103 = 'ch103'
$uids103 = @{}
foreach ($ns in @($app103,$db103,$lab103)) {
    $uids103[$ns] = Read-Host "Approved provisioning UID for $ns"
}
function Confirm-Ch103 {
    Confirm-Ch101
    foreach ($ns in @('ch101','stateful-lab','ch103')) {
        $uid = Invoke-Ch101 get namespace $ns -o 'jsonpath={.metadata.uid}'
        if (!$uids103[$ns] -or $uid -cne $uids103[$ns]) { throw "Check namespace $ns" }
    }
}
function Show-Ch103Web {
    Confirm-Ch103
    Invoke-Ch101 get deployment/web101 service/web101 -n $app103 -o wide
    Invoke-Ch101 get pods -n $app103 -l app=ch101-demo -o wide
    Invoke-Ch101 get endpointslices -n $app103 -l kubernetes.io/service-name=web101 -o yaml
    Invoke-Ch101 get events -n $app103 '--sort-by=.metadata.creationTimestamp'
}
Show-Ch103Web
Invoke-Ch101 get nodes -L topology.kubernetes.io/zone
Invoke-Ch101 get clusters.postgresql.cnpg.io ledger -n $db103
Invoke-Ch101 get 'pods,svc,pvc,pdb' -n $db103 -o wide
```

Obtain UIDs from independent enrollment records. Stop on mismatches or unavailable evidence. Check that the served response is `ch101-ok`, three application replicas are available, the database has one authorized writer and two current standbys, and backups are recoverable. Check capacity, archive freshness, disk usage, Git revisions, p95/p99 latency, traffic, errors and alert delivery. Event creation time can precede later occurrences. Store observations with UTC timestamps and redact sensitive data.

## 4. Lab 03 — Define observability and experiment metrics

Track detection delay, mitigation time, recovery time, failed requests, latency impact, data loss, replication recovery, alert precision and operational actions. Define measurement boundaries in advance.

Sample evidence fields:

```text
Fault started (UTC):
First failed synthetic request:
Alert fired:
On-call acknowledged:
Mitigation initiated:
Service restored:
Database consistency verified:
Experiment ended:
RTO target vs observed:
RPO target vs observed:
```

Do not infer RPO from Pod restarts; compare committed test transactions with recovered data.

**Worked timeline.** A fault starts at 12:00 UTC. Impact begins at 12:01, detection occurs at 12:03, requests recover at 12:07 and a two-minute verification window ends at 12:09. Detection from impact took two minutes. Verified recovery took eight minutes against a 15-minute RTO. Report per-incident durations here. Compute means such as MTTD only across consistently defined incidents.

If no client failure occurred, report the failed rollout’s duration and zero observed failed requests with the sample count. Do not invent a downtime interval. Measure the recoverable transaction boundary independently. Missing acknowledgements and unknown commit outcomes require separate investigation.

## 5. Lab 04 — Application readiness regression

Verify spare capacity for one surge Pod. In the application Git path change only the new web101 template’s readiness port from 8080 to an unused 18081. Leave startup, Service and container ports unchanged. Observe the new ReplicaSet after sync.

```powershell
Show-Ch103Web
Invoke-Ch101 describe deployment web101 -n $app103
Invoke-Ch101 get replicasets -n $app103 -l app=ch101-demo -o wide
```

With maxUnavailable zero and maxSurge one, old Pods can keep serving while a new Pod fails readiness. Confirm a scheduled, started container with a readiness failure event. If the new Pod remains unscheduled, diagnose capacity or placement first. Readiness failure alone does not restart the container. A progress deadline condition reports a stall without automatically undoing it.

Freeze promotion and revert the probe commit through GitOps. Verify applied revision, observed generation, three updated available replicas, old ReplicaSet scale-down, ready addresses and sustained successful responses. Record whether clients were affected.

## 6. Lab 05 — CPU/memory saturation and eviction risk

Use a dedicated disposable worker pool with one approved, short CPU-only test Job. Before delivery verify an isolated node selector, non-preempting test priority, one completion, parallelism one, backoffLimit zero, activeDeadlineSeconds 60 and restartPolicy Never. Cap the test at 100m CPU and 64 MiB memory and confirm namespace quota. Do not induce memory exhaustion. Use historical or synthetic events to rehearse the memory diagnosis.

```powershell
Confirm-Ch103
Invoke-Ch101 get 'jobs,pods,resourcequota' -n $lab103
Invoke-Ch101 get events -n $lab103 '--sort-by=.metadata.creationTimestamp'
Invoke-Ch101 api-resources '--api-group=metrics.k8s.io'
```

Where supported, sample `Invoke-Ch101 top pods -n $lab103`. A usage sample cannot prove CPU throttling. Check throttled periods against total periods over the same interval in container telemetry. Check container termination reasons for OOMKilled, Pod status for eviction, and node conditions for pressure. A Pending Pod may have consumed no CPU at all.

Stop on any impact outside the test pool. Remove the Job from its owning path, verify no active load remains and confirm restored headroom and service SLOs. A Job reaching its deadline may be marked Failed. Capture the reason.

## 7. Lab 06 — Scheduling conflict and topology pressure

Verify the selector matches no existing node or autoscaler template. Prevent unintended scale-out. Save `scheduling-fault.yaml` and substitute an approved pinned image digest for the unusable placeholder before delivery. This fixture has no database labels or volumes.

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: scheduling-fault
  namespace: ch103
spec:
  automountServiceAccountToken: false
  restartPolicy: Never
  activeDeadlineSeconds: 60
  nodeSelector:
    lab.example.com/ch103: absent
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
Confirm-Ch103
$matchingNodes103 = Invoke-Ch101 get nodes -l lab.example.com/ch103=absent -o name
if ($matchingNodes103) { throw 'Selector already matches a node' }
Invoke-Ch101 create '--dry-run=server' -n $lab103 -f ./scheduling-fault.yaml
```

Server dry-run leaves no object to describe. After approval sync the actual fixture through its dedicated GitOps path. Start an external cleanup timer. The Pod active deadline does not bound time waiting for initial scheduling.

```powershell
Confirm-Ch103
Invoke-Ch101 describe pod scheduling-fault -n $lab103
Invoke-Ch101 get pod scheduling-fault -n $lab103 -o 'jsonpath={.status.conditions}'
```

Expect PodScheduled False, reason Unschedulable and a message identifying the node selector. Pending alone is insufficient. Remove the fixture through its owner. Create a separately named control with identical resource settings and a verified eligible selector. Confirm node assignment, then remove the control. Binding and container startup are separate gates. Do not edit an existing Pod’s nodeSelector in place.

## 8. Lab 07 — Node drain and disruption budgets

Inventory one approved disposable worker before making any scheduling change.

```powershell
Confirm-Ch103
$worker103 = Read-Host 'Approved disposable worker name'
if ($worker103 -notmatch '^[a-z0-9][a-z0-9.-]*$') { throw 'Invalid worker name' }
$workerUid103 = Read-Host 'Approved worker UID from inventory'
$workerState103 = Invoke-Ch101 get node $worker103 -o json | ConvertFrom-Json
if (!$workerUid103 -or $workerState103.metadata.uid -cne $workerUid103 -or
    $workerState103.metadata.deletionTimestamp -or $workerState103.spec.unschedulable) { throw 'Review worker identity and state' }
$workerState103.spec.providerID
Invoke-Ch101 get pods -A "--field-selector=spec.nodeName=$worker103" -o wide
Invoke-Ch101 get pdb -A
```

Record the worker UID, provider ID and original scheduling state. Stop for an already cordoned or shared node, database primary, uncertain ownership, local data risk, insufficient redundancy, unavailable budget or lack of replacement capacity. Check spread constraints and volume zones. For this drill choose a worker without database instances.

Follow the approved sequence in [Chapter 099 section 11](099-production-change-management-and-sre-runbooks.md) using this lab’s verified target. Repeat the UID and scheduling check immediately before cordon. Before draining, verify the same UID and an active cordon owned by this drill. Cordon prevents ordinary new placement. Drain requests evictions. A PDB limits voluntary eviction but cannot guarantee replacement placement. A timeout can leave a partially drained, cordoned node. Inspect affected Pods before continuing. Never bypass eviction safeguards or discard local data. Restore scheduling only for a healthy worker this drill cordoned, after maintenance owner release. Verify replica placement and both client probes.

## 9. Lab 08 — DNS and service discovery failure

Run two distinct tests from the same approved private client. Confirm web101 is a normal ClusterIP Service with a selector. Use the actual cluster DNS suffix. Record positive lookup and HTTP results first.

1. Change only the disposable client’s destination to a verified nonexistent Service name. Expect a negative DNS response from a working resolver. Compare with the valid name immediately. A timeout could be a resolver or network issue. Restore the client setting and verify a fresh successful lookup and request.
2. In Git change only `Service.spec.selector.app` on web101 from `ch101-demo` to an unused `ch103-no-match`. Keep the Service name, allocated IP, Pod labels and Deployment unchanged.

```powershell
Show-Ch103Web
Invoke-Ch101 get service/web101 -n $app103 -o yaml
Invoke-Ch101 get pods -n $app103 --show-labels
```

For the second test expect the name to keep resolving to the Service IP while ready backend addresses disappear after reconciliation. Inspect all matching EndpointSlices. A slice can be empty. Fresh connections should fail even while Pods are Ready. Check cached sessions and alternate routes if requests still succeed.

Revert the selector commit. Verify restored addresses, private frontend TLS, fresh responses and bounded retries. Keep CoreDNS and database Services unchanged.

## 10. Lab 09 — NetworkPolicy isolation regression

Use a dedicated test server in ch103 with label `exercise: ch103-http` listening on TCP 8080. Use two disposable clients in the same namespace labeled `exercise: ch103-allowed` and `exercise: ch103-control`. Verify DNS and permitted egress first. Confirm both can reach the server under the approved lab baseline and inventory all ingress rules selecting it. If the baseline already isolates the server, design the exercise with its owner. Do not weaken tenant controls.

Save `isolation.yaml`. This example assumes the three labels are unique to this exercise.

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: ch103-ingress, namespace: ch103}
spec:
  podSelector:
    matchLabels: {exercise: ch103-http}
  policyTypes: [Ingress]
  ingress:
    - from:
        - podSelector:
            matchLabels: {exercise: ch103-allowed}
      ports:
        - {protocol: TCP, port: 8080}
```

```powershell
Confirm-Ch103
Invoke-Ch101 get pods -n $lab103 --show-labels
Invoke-Ch101 get networkpolicy -n $lab103 -o yaml
Invoke-Ch101 create '--dry-run=server' -n $lab103 -f ./isolation.yaml
```

NetworkPolicies are additive. An existing allow rule can keep the control client connected. Record the namespace UID, server and client Pod UIDs, IPs, labels, container restart counts and the expected response body. Use ordinary Pod networking and a fixed server Pod IP on TCP 8080. With approval sync the fixture. Allow bounded time for policy propagation. Open fresh connections in this order — allowed client, control client, allowed client again. Require the expected body twice. Match the denied flow to the control Pod IP and destination in CNI logs. Recheck identities, labels, IPs and restart counts before accepting the result. Repeat from baseline if a Pod changed or restarted. A timeout or stored policy alone proves nothing about enforcement. Revert only this rule and confirm the original access matrix.

## 11. Lab 10 — Storage provisioning and attachment diagnosis

Use a new unmounted claim in ch103. Confirm the requested class does not exist and there is no matching static volume. Save `missing-class.yaml`.

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata: {name: invalid-class-test, namespace: ch103}
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: ch103-deliberately-missing
  resources:
    requests: {storage: 1Gi}
```

```powershell
Confirm-Ch103
Invoke-Ch101 get storageclass
Invoke-Ch101 get pv
Invoke-Ch101 create '--dry-run=server' -n $lab103 -f ./missing-class.yaml
```

After approval sync only the test claim. Inspect `Invoke-Ch101 describe pvc invalid-class-test -n $lab103`. An admission denial is a separate outcome. With an active volume controller expect an unbound claim and evidence of the missing class. For a valid WaitForFirstConsumer class, Pending before scheduling may be normal.

This tests provisioning. Diagnose an attachment incident separately from recorded evidence for a bound volume. Check the scheduled node, PV topology, attach events and VolumeAttachment status where the driver uses attachment. A successful attach followed by FailedMount points to a later stage. Never detach a live database volume.

Before removing the test claim confirm its UID, ownership, unbound state, absence of consumers and no provisioned asset. Stop for unexpected binding and review the reclaim policy. Use a different claim name for a positive test with an approved class and consumer. Check data persistence and cost before owner-managed cleanup.

## 12. Lab 11 — Database replica degradation

Use Chapter 102’s ledger database with two healthy direct asynchronous standbys. Confirm backup recoverability, available WAL space, slot retention limits and the operator’s approved procedure. Do not proceed if the affected standby is required for write acknowledgement or its loss compromises the approved redundancy floor. Capture results before, during and after the test.

First verify each connection’s role. Use separate short statements with fresh snapshots.

```sql
SELECT current_database(), pg_is_in_recovery() AS standby,
       current_setting('transaction_read_only') AS read_only;
```

On the verified primary only, inspect directly connected senders and physical slots.

```sql
SHOW synchronous_standby_names;
SHOW synchronous_commit;
SELECT application_name, state, sync_state, replay_lsn,
       pg_wal_lsn_diff(pg_current_wal_lsn(), replay_lsn) AS replay_gap_bytes,
       write_lag, flush_lag, replay_lag
FROM pg_stat_replication
ORDER BY application_name;
SELECT slot_name, active, wal_status,
       pg_wal_lsn_diff(pg_current_wal_lsn(), restart_lsn) AS distance_bytes
FROM pg_replication_slots
WHERE slot_type = 'physical';
```

On each reachable standby check its receiver and replay position.

```sql
SELECT status, received_tli, latest_end_lsn, latest_end_time
FROM pg_stat_wal_receiver;
SELECT pg_last_wal_receive_lsn(), pg_last_wal_replay_lsn();
```

Temporarily withdraw **one verified non-primary** through the supported staging procedure. Leave the primary and healthy standby untouched. A disconnected sender can disappear from the view. A missing row or NULL lag is not zero lag. A connected receiver with stalled replay is a different fault. Slot distance measures a WAL position difference, not disk consumption. Check actual free space and archive health independently.

Use one direct session to the verified writer for both statements. Record its system identifier and timeline before and after. Commit one unique marker under autocommit and record the client acknowledgement and subsequent position. Use a fresh ID on each run.

```sql
INSERT INTO ha102.markers (request_id, detail)
VALUES ('ch103-run01', 'replica recovery check');
SELECT pg_current_wal_insert_lsn() AS barrier;
```

Restore the affected standby with the operator. Require two streaming senders again. On the same timeline wait within the agreed deadline for both replay positions to reach the barrier and verify this query independently on each instance.

```sql
SELECT pg_is_in_recovery() AS standby,
       pg_last_wal_replay_lsn() AS replayed;
SELECT request_id, detail
FROM ha102.markers WHERE request_id = 'ch103-run01';
```

On a writer use the marker query only. On each standby require recovery mode, a non-NULL replay position at or beyond the recorded barrier on the same WAL history, and a fresh snapshot for the marker query. Require one matching row on each instance, normal write latency and restored redundancy. On timeline change abandon the old barrier and re-establish roles. Escalate a lost slot or missing WAL to the documented rebuild path. Never remove WAL manually.

## 13. Lab 12 — Primary switchover and fencing

Perform an **operator-supported planned switchover** in disposable staging. Record old/new primary, client errors, reconnection time, replication state and committed transaction continuity.

Do not equate Pod deletion with safe database failover. If operator fencing, quorum or storage safety is uncertain, run a tabletop rather than fault injection. Abort immediately if two writable primaries are suspected.

Before switching, capture both sender positions, the candidate, the approved fencing mechanism and the last independently acknowledged request. Keep a bounded test client using unique request IDs. Confirm the former writer cannot accept new writes, the new writer accepts a fresh transaction through ledger-rw, previous connections have been replaced and both standbys are streaming. Reconcile acknowledged, rejected and unknown outcomes separately. If ownership becomes uncertain, isolate application writes and escalate before any further promotion.

## 14. Lab 13 — Application failure with suspended GitOps reconciliation

Use only web101’s dedicated Flux Kustomization. Keep the management definition, database operator and recovery access outside that reconciliation path. Rehearse suspension and resumption on a harmless change first.

1. Sync the bad selector from section 9. Confirm the live selector, missing backends and observed request failure before suspending anything.
2. Through the separate management path set the application Kustomization’s `spec.suspend` to true and verify the live value. Check the database independently.
3. Revert the bad selector in Git **while suspended**. Verify the source artifact contains the correction, the application’s last applied revision has not advanced and the live fault persists.
4. Restore the original suspension setting. Verify the corrected revision reconciles, ready addresses return and fresh transactions pass. If the repair cannot arrive before the deadline, invoke the approved incident procedure and stop the exercise.

A suspended application reconciler does not establish a database operator outage. Check database reconciliation separately. Leave shared controllers, CRDs and finalizers intact.

## 15. Lab 14 — API access and identity failure

Start with a local selection error. This lookup does not contact the API.

```powershell
Confirm-Ch103
$absent103 = 'missing-' + [guid]::NewGuid().ToString()
kubectl --kubeconfig $file101 --context $absent103 config view --minify -o name
if ($LASTEXITCODE -eq 0) { throw 'Unexpected context match' }
Confirm-Ch103
Invoke-Ch101 auth can-i list pods -n $lab103
```

Check that the error identifies the missing context. A different failure is inconclusive. The final check tests the operator’s list permission. In this same operator session, run the Chapter 101 section 8 reader verification block against the existing lab bindings to define Confirm-Reader101 and Test-ReaderDenial101. Keep the reader kubeconfig separate. Do not recreate the namespace or change grants.

```powershell
Confirm-Ch103
Confirm-Reader101
kubectl @reader101 get pods -n ch101
if ($LASTEXITCODE -ne 0) { throw 'Expected permitted collection read' }
Test-ReaderDenial101 list pods ch103
Test-ReaderList101
```

A missing local context differs from failed authentication, an authenticated authorization denial and an unreachable server. Check the effective principal, TLS and independent probe health. Restore approved credentials through the identity owner. Do not change shared identity services or broaden permissions to clear an expected denial.

## 16. Lab 15 — Backup and point-in-time recovery drill

Before testing, write uniquely timestamped disposable database records, record commit results and verify the backup/WAL archive chain. Restore to an **isolated database instance** using operator-supported PITR.

Compare restored transaction set with the selected recovery point and compute observed RPO/RTO. Validate checksum/row counts and application connectivity. Do not overwrite source data, delete backup objects or claim a snapshot is equivalent to PITR without database-specific evidence.

Follow Chapter 102 section 17 with a fresh marker pair, a unique restore point and the required backup ID. Record the existing section 12 marker if present. Compare the restored set with all expected earlier commits. Require the pre-target marker to survive and the post-target marker to remain only on the source. The selected historical point tests precision. Assess the freshest attainable recovery point separately against RPO. Keep the restore isolated from the original writer and archive destination.

## 17. Lab 16 — Multi-cluster failover simulation

Deploy a disposable stateless application to a secondary test cluster and validate readiness before changing **test-only** traffic routing. Measure DNS caching, TLS, client retries and recovery time.

For PostgreSQL, use a tabletop or operator/database-supported cross-region failover process with replication verification, fencing and split-brain protection. **Never** start an independent writable primary without proving the original primary cannot accept writes.

Use [Chapter 100 section 15](100-advanced-production-recovery-project.md) with site-specific responses and independent frontend logs. Verify the original route, certificate names, DNS TTL and fallback owner before shifting. Confirm sustained health on B and measure failback to A separately. For a stateless shift report transition time and any interruption. Do not assign a database RPO to this routing test. Mark the optional regional drill Not executed when no secondary exists.

## 18. Lab 17 — Cascading incident game day

Begin only after successful standalone recoveries. Use an independent observer for the database. Inject the web101 selector fault first. Add the unschedulable Pod only if the fault is contained and the planned recovery window remains available. Provide a recorded replica-lag alert as a labeled simulation. Do not degrade a live database while the other two faults are active.

| Observation | Decision |
|---|---|
| Wrong selector, healthy Pods, failed HTTP | Restore the selector immediately and check ready addresses |
| Pending fixture alone, healthy application capacity | Assign a second operator to remove the fixture and verify scheduling |
| Historical lag alert, healthy current writers and standbys | Record the alert as simulated and continue independent monitoring |
| Actual loss of writer certainty or real data risk | Stop injections, isolate writes and invoke the database incident procedure |

Have the commander record the order of decisions and the evidence behind them. Do not wait for a second fault to repair the first. Distinguish the recorded alert from live observations during review.

## 19. Lab 18 — Recovery acceptance and evidence

| Failure | Minimum evidence | Recovery gate |
|---|---|---|
| App rollout | Git revision, endpoints, synthetic probes | Service SLO restored |
| Resource pressure | Node/Pod metrics, events | Capacity and SLO restored |
| Scheduling | Scheduler events | Workload placed correctly |
| Node disruption | PDB, placement, availability | Failure tolerance preserved |
| DNS/network | Resolver/flow evidence | Correct paths restored |
| Storage | PVC/CSI events | Provisioning safe and data intact |
| Replication | WAL/role metrics | One primary, healthy replicas |
| GitOps | Reconciliation and status | Desired state converged |
| API identity | Auth diagnostics | Authorized access restored |
| PITR | Restore log, checksum, timestamp | Data integrity verified |
| Regional drill | Traffic logs and applicable fencing evidence | Verified transition and relevant objectives met |

**Final acceptance checklist:**
- [ ] All fault injections approved and scoped to disposable resources.
- [ ] Steady-state baseline and abort thresholds documented.
- [ ] Detection and on-call routing verified.
- [ ] Incidents triaged using evidence rather than guesses.
- [ ] No destructive shortcut or security bypass used.
- [ ] Database single-writer safety preserved.
- [ ] Backup/PITR restoration actually validated.
- [ ] Customer-visible service health measured after recovery.
- [ ] RTO/RPO results compared against original objectives.
- [ ] Independent reviewer evaluates evidence and outstanding risks.

Record Pass, Fail, Blocked or Not executed per drill. Label tabletop and recorded evidence explicitly. A rehearsed decision does not qualify the corresponding live recovery. Include original and recovered revisions, UTC timestamps, probe counts, unresolved risk and an independent verifier.

## 20. Incident command and communication runbook

1. Declare severity and identify incident commander.
2. Freeze unrelated changes and halt fault injection.
3. Identify customer impact and affected failure domains.
4. Gather logs, metrics, events, Git revision and database role.
5. Choose safe mitigation with a documented stop condition.
6. Communicate impact, owner and next checkpoint.
7. Recover through approved GitOps/operator/database procedures.
8. Verify SLOs, data integrity, security and capacity.
9. Preserve evidence and conduct a blameless review.

Maintain a timeline with UTC timestamps, responsible roles, observed effects and recovery decisions. Record both what worked and where documentation or tooling was insufficient.

**Example update.** At 12:03 UTC, the staging HTTP probe is failing. The Service selector changed and no ready backend addresses remain. Database writes are succeeding. The application owner is reverting the selector. The next update is due at 12:06 UTC.

## 21. Cleanup and cost controls

Restore the reviewed baseline through each owning path without replaying earlier faults. Confirm workload and database revisions, active reconciliation, security policies, routing and original node scheduling state. Remove only verified lab fixtures. Apply section 11’s claim checks before cleanup. Verify no orphaned costs for snapshots, disks, load balancers, clusters or GPU pools. Preserve backups, approvals and sanitized evidence under retention rules. Hand off the environment, remaining budget and expiry to Chapter 104 only with owner approval.

## 22. Production takeaways

Close the exercise when both client paths, data consistency, control-plane access and recovery capacity meet their recorded gates. Assign an owner, due date and retest to each gap.

## References

- [Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Resource management](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Node selection](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/)
- [Disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Service DNS](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/)
- [EndpointSlices](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Persistent volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Storage classes](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [Safe node drain](https://kubernetes.io/docs/tasks/administer-cluster/safely-drain-node/)
- [Flux Kustomizations](https://fluxcd.io/flux/components/kustomize/kustomizations/)
- [PostgreSQL statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [PostgreSQL WAL functions](https://www.postgresql.org/docs/18/functions-admin.html)
- [Continuous archiving and PITR](https://www.postgresql.org/docs/18/continuous-archiving.html)
- [CloudNativePG replication](https://cloudnative-pg.io/docs/1.31/replication/)
- [Google SRE Workbook — Incident Response](https://sre.google/workbook/incident-response/)

**Draft.** Isolated scheduler, API and PostgreSQL checks cover selected paths. Live infrastructure exercises and independent acceptance remain pending.

---

[← Previous · 102](102-deploy-a-highly-available-stateful-application.md) · [Chapter index](../README.md) · [Next · Chapter 104 — Upgrade, Recover and Validate a Production Cluster →](104-upgrade-recover-and-validate-a-production-cluster.md)
