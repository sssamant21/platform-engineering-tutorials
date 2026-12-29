# Chapter 075 — Disaster Recovery Simulation Project

**Track:** Kubernetes Administration · **Part 15 — Backup, Disaster Recovery and Business Continuity (final capstone)**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators, cloud engineers, security engineers and incident commanders  
**Prerequisites:** Chapters 071–074; two explicitly approved staging clusters or a documented tabletop alternative; Windows PowerShell; kubectl; Velero 1.18 with file-system backup (FSB) for the live drill, optional Python 3.11+ for offline calculations; supported backup repository; monitoring and application test access

## 1. Capstone mission

At 10:00 UTC, the primary Kubernetes region becomes unavailable. The organization must recover a customer-facing application and its persistent data to an independently provisioned recovery cluster. The latest resource backup is recent, but the last independently recoverable volume backup is older. A PostgreSQL database requires point-in-time recovery, cloud identity and CSI settings differ across regions, and an old background worker may still be able to write to the original database.

**Mission.** Decide whether to reopen writes, keep the recovery site read-only or stop recovery. Support the decision with a verified recovery point for each dependency, measured service recovery time and evidence that the old site cannot accept writes. A well-supported decision to stop is a valid learning outcome.

**Safety boundary:** This project is **staging-only**. Never simulate an outage by disabling production nodes, deleting production namespaces, revoking real credentials, modifying production DNS, or shutting down a production database. A tabletop is acceptable when an isolated recovery environment is unavailable, but must be labeled **Not run** for runtime tests.

### Objectives

1. Define business-approved RPO/RTO and recovery success criteria.
2. Establish source/target cluster identities and recovery ownership.
3. Inventory Kubernetes resources, PVs, backup locations and external dependencies.
4. Verify backups contain recoverable volume bytes and database logs.
5. Provision/validate an isolated recovery cluster and cloud prerequisites.
6. Restore cluster resources, persistent volumes and database state in dependency order.
7. Prevent split-brain writes and conflicting GitOps reconciliation.
8. Validate application data integrity, functionality and customer SLIs.
9. Rehearse isolated ingress/DNS cutover and a controlled failback decision.
10. Measure actual recovery point, restoration time, cost and remaining risks.

## 2. Reference recovery architecture

### Choose the scope before starting

| Exercise | Evidence you can produce | What remains untested |
|---|---|---|
| Tabletop | Decision log, calculations, escalation and recovery sequence | All runtime behavior |
| Two-cluster file drill | Independent target volume, restored content and backup boundary | Database replay, customer transactions and regional failover |
| Full isolated service exercise | Application, database, traffic and fencing evidence from an approved staging environment | Any failback or failure mode you did not actually exercise |

The hands-on path uses the synthetic volume from Chapter 073 and the target-side restore from Chapter 074. Run those steps once. This capstone adds a simulated source outage, an independent content check and a decision about recovering a service with multiple data stores. The sleeping test Pod is not an HTTP service or a database.

### Recovery dependencies

First establish independent identity, key and repository access. Prepare the recovery network, cluster, storage and operators. In parallel, restore a managed database only if its own network and key dependencies are ready. Join these paths at a consistency check before enabling application writes. Keep external notifications, queue consumers, GitOps reconciliation and public traffic disabled throughout the drill.

Use [Chapter 071](071-kubernetes-backup-strategy-and-rpo-rto.md) for recovery evidence. [Chapter 072](072-etcd-backup-and-restore.md) applies to a separate self-managed control-plane recovery. An etcd restore cannot supply the bytes of a missing volume. Do not restore source etcd into the independently provisioned target for this exercise.

## 3. Lab 1 — Establish incident roles and RPO/RTO contract

### Scenario assumptions

| Measure | Illustrative objective |
|---|---|
| Customer-facing service RTO | 120 minutes |
| Database RPO | 15 minutes |
| Configuration RPO | 60 minutes |
| Required document volume RPO | 30 minutes |
| Service verification | Five consecutive healthy minutes on the isolated recovery endpoint |
| Data integrity | No unapproved corruption or dual writes |
| Recovery destination | Independent staging cluster/region |
| Test type | Controlled isolated simulation |

Recovery point objective (RPO) limits acceptable data loss measured in time. Recovery time objective (RTO) limits elapsed time from service disruption until the agreed service is usable. Approve targets and minimum required operations before the drill. Include detection and declaration delays. Measure each data path separately and test the business relationship between them.

### Role assignment

- **Incident commander:** declaration, decision log, communications.
- **Platform recovery lead:** cluster, CNI, CSI, Velero, GitOps.
- **DBRE:** database backups, PITR, write fencing and integrity.
- **Application owner:** functional tests and traffic cutover.
- **Security owner:** identities, KMS, secret access and audit.
- **Observer/timekeeper:** timestamps, RPO/RTO evidence and stop conditions.

```text
Exercise ID:
Primary / recovery environments:
Approvers:
Service impact began (UTC):
Incident declared at (UTC):
RPO/RTO targets:
Test traffic scope:
Data classification:
Maximum spend:
Abort conditions:
Rollback/failback authority:
Evidence storage location:
```

Stop immediately on an unexpected production route, uncertain cluster identity, unapproved data, inability to establish storage isolation, loss of monitoring or budget breach. Preserve the timeline and notify the exercise owner. Stopping a local shell does not cancel an accepted controller operation.

## 4. Lab 2 — Verify source and target contexts

Do this before declaring the simulated outage. Use separate PowerShell sessions for source and recovery. In the source session, run [Chapter 073](073-velero-and-persistent-volume-backups.md), sections 3–5, with the approved source context. Its variable `$lab` refers to the source. In the recovery session, run [Chapter 074](074-cross-cluster-restore-and-disaster-recovery.md), section 3. Preserve `$source`, `$target`, `$targetUid` and the `Confirm-Ch074Target` function in that session. Run this chapter's PowerShell blocks in the recovery session.

```powershell
Confirm-Ch074Target
[DateTime]::UtcNow.ToString('o')
kubectl --context $source config view --minify -o 'jsonpath={.clusters[0].cluster.server}'
if ($LASTEXITCODE -ne 0) { throw 'Check source endpoint' }
kubectl --context $target config view --minify -o 'jsonpath={.clusters[0].cluster.server}'
if ($LASTEXITCODE -ne 0) { throw 'Check recovery endpoint' }
```

Compare the displayed endpoints, trust anchors, account, region and cluster identifiers with the approved inventory. Two different context names can still select the same cluster. Stop if either identity is uncertain.

### Environment gates

- Source and recovery cloud accounts/subscriptions and regions recorded.
- Recovery identity independent from failed-cluster credentials.
- Network, subnets, routes and private endpoints documented.
- CPU/memory, Pod IP, storage and cloud quotas sufficient.
- Target cluster API, CNI, CoreDNS and CSI operational.
- Container images, Helm charts and CRDs available.
- Backup repository and KMS accessible from recovery region.

**Expected:** cluster identity and foundation prerequisites verified without changing source workloads.

## 5. Lab 3 — Build the complete recovery inventory

```powershell
kubectl --context $source get 'deployments,statefulsets,daemonsets,cronjobs' -A
kubectl --context $source get pvc -A
kubectl --context $source get pv
kubectl --context $source get storageclasses
kubectl --context $source get crds
kubectl --context $source get ingress -A
kubectl --context $source api-resources | Select-String -Pattern 'velero.io|snapshot.storage.k8s.io'
```

### Recovery dependency map

```text
Application / owner:
Namespaces and controllers:
CRDs/operators and versions:
GitOps repository and desired revision:
Container image digests:
Secret-manager/KMS references:
Service accounts and cloud workload identities:
PVCs, CSI drivers and StorageClasses:
Database backup, logs and PITR:
Queue/consumer offsets and replay plan:
External DNS, TLS and load balancers:
Third-party allowlists and API dependencies:
Recovery sequence:
Verification owner:
```

**Expected:** the plan identifies dependencies outside Kubernetes, including certificates, DNS, object storage, IAM and database transaction logs.

## 6. Lab 4 — Establish recovery points

For the tabletop, the facilitator provides the evidence below at 10:00 UTC. Use these fictional times only for the paper exercise. For a live drill, replace them with verified records. The configuration entry is a known compatible revision, not the finish time of an archive upload.

| Dependency | Latest evidence | Gap at impact | Objective | Initial decision |
|---|---|---:|---:|---|
| Configuration | Verified revision at 09:56 | 4 min | 60 min | Within target |
| PostgreSQL | Replay verified through 09:52 | 8 min | 15 min | Within target |
| Required documents | Independently restored through 09:20 | 40 min | 30 min | Breach by 10 min |
| Newer disk snapshot | 09:55 provider snapshot confined to unavailable region | Unknown | 30 min | Unusable for this scenario |

Do not assign 09:52 to the whole service. Even the oldest verified component timestamp cannot guarantee a consistent application state. For example, a database row committed at 09:45 can reference a document written at 09:44 that is absent from a 09:20 volume. Preserve backup IDs, object versions, transaction markers, key access evidence and known gaps.

## 7. Lab 5 — Prepare a safe staging dataset

In the source session execute [Chapter 073](073-velero-and-persistent-volume-backups.md), section 6, once. Use only its fresh `ch073-source` namespace, `app-data` claim and `file-demo` Pod. Record the unique run ID and SHA-256 in an independent evidence store. The Pod sleeps and never generates data at startup. A missing file must remain missing when restored.

In the recovery session, complete Chapter 074 sections 4–5 while the source is reachable. Capture the source driver, backing volume identifier, region and account. Verify the target uses separate storage and can schedule the restore helper. If the namespace already exists from an earlier lab, use a fresh approved environment or a still-valid, documented fixture. Never overwrite a prior run.

## 8. Lab 6 — Create and validate a staging recovery backup

In the source session run Chapter 073 sections 7–8. Confirm the Backup and the matching PodVolumeBackup for volume `data` both completed. Resolve warnings, verify repository health and retain the evidence below before leaving the source session.

| Evidence | Why it matters |
|---|---|
| Backup name, location, expiry and scope | Select the exact run and allow enough time to finish the drill |
| Volume operation, source Pod and claim | Trace the file data to the expected volume |
| Independent marker digest | Detect a stale or missing file |
| Source-only file `/data/after-backup` added after completion | Detect accidental use of the live source or a later copy |
| Source storage identity | Check for unintended shared storage |

### Start the simulated outage

The facilitator announces the impact time and records it in UTC. Close the source session and use only the recovery environment, protected records and surviving backups until the drill ends. Do not destroy, disconnect or change the primary cluster. This simulates loss of operator access. It does not prove that a physical regional outage can be survived.

## 9. Lab 7 — Verify target storage, identities and restore portability

```powershell
Confirm-Ch074Target
kubectl --context $target get storageclasses
kubectl --context $target get csidrivers
kubectl --context $target get crds
kubectl --context $target get pods -A
kubectl --context $target get events -A '--sort-by=.metadata.creationTimestamp'
```

Run Chapter 074 sections 6–7 in the recovery session. Verify that the read-only target BackupStorageLocation has synchronized the intended backup. Check the selected repository, decryption credentials, node agent, remaining retention and target class. A synchronized Backup object proves that metadata is visible. A successful file restore is still required.

| Blocker | Response |
|---|---|
| Different class or driver | Review class mapping and dynamic provisioning support. A mapping cannot move a regional snapshot. |
| Repository depends on the unavailable region | Use a previously validated independent copy or declare recovery blocked. |
| Recovery key unavailable | Escalate to the security owner. Do not publish credentials or replace a shared repository password. |
| Missing operator, registry image or identity | Restore compatible prerequisites and verify admission and permissions. |
| GitOps or external integration active | Keep the target isolated until the owner confirms safe reconciliation. |

## 10. Lab 8 — Execute and verify the isolated restore

Run Chapter 074 sections 8–9 **once** in the recovery session. Those steps verify an absent `ch074-restore` namespace, submit the Restore against the explicit target, poll its status and check the matching PodVolumeRestore, claim and volume identity. If polling times out, inspect the same operation before retrying. Do not launch a second restore or switch the global kubeconfig context.

The observer independently rechecks the recovered files against the archived digest. Do not copy the digest from the restored Pod or regenerate the marker.

```powershell
Confirm-Ch074Target
$recorded = Read-Host 'Original SHA-256 from the independent evidence record'
if ($recorded -notmatch '^[0-9a-fA-F]{64}$' -or $recorded -ne $expected) { throw 'Check run identity and evidence' }
Confirm-Ch074Pod
Confirm-Ch074Binding
$line = kubectl --context $target -n ch074-restore exec file-demo -c demo '--' sha256sum '/data/marker.txt'
if ($LASTEXITCODE -ne 0 -or !$line) { throw 'Marker unavailable' }
if (@($line).Count -ne 1 -or [string]$line -notmatch '^([0-9a-f]{64})\s+/data/marker\.txt$' -or
    $Matches[1] -ne $recorded) { throw 'Marker mismatch' }
kubectl --context $target -n ch074-restore exec file-demo -c demo '--' test '!' -e '/data/after-backup'
if ($LASTEXITCODE -ne 0) { throw 'Later data present or check failed' }
Confirm-Ch074Pod
Confirm-Ch074Binding
[DateTime]::UtcNow.ToString('o')
```

Record the restore ID, target volume evidence and elapsed file recovery time. A successful file drill does not establish the production database recovery point, application availability or writer isolation. End the synthetic volume drill here if no separate application environment is authorized. Complete the remaining decisions on paper.

## 11. Lab 9 — Database-consistent recovery and single-writer fencing

The disposable marker validates volume data transport, not a transactional database recovery.

### PostgreSQL PITR exercise (design or separately approved DBRE lab)

1. Verify a valid base backup and complete WAL archive.
2. Select a recovery target timestamp within available WAL coverage.
3. Restore into an isolated database environment.
4. Confirm recovery completion and schema/data consistency.
5. Validate application queries and known transaction markers.
6. Before promotion, verify fencing independently of the failed site's reachability. Keep client writes disabled until the release decision.
7. Document replication, pool and connection routing changes.

### Reconcile data across stores

The facilitator supplies the following synthetic extract. For each required document, compare the database reference with the recovered object ID, version and expected content digest. Also inspect the independent transaction log for acknowledged writes after the replay point.

| Order | Database commit | Required file version | Found in the 09:20 copy? |
|---|---|---|---|
| 101 | 09:10 | doc-101 v1 | Yes |
| 102 | 09:45 | doc-102 v1 | No |
| 103 | 09:50 | doc-103 v2 | No, only v1 |

Orders 102 and 103 block normal service. Record counts alone would miss the stale version. Look for an independent journal or versioned object copy. Reconstruct the required versions and check their digests before retesting. Rolling the database back to 09:20 would expose 40 minutes of database history and exceed its 15-minute target by 25 minutes. Preserve the newer state for reconciliation.

### Other data systems

- **MongoDB:** replica-set/sharded consistency and oplog coverage.
- **Elasticsearch/OpenSearch:** repository snapshots and shard recovery.
- **Redis:** RDB/AOF or safe cache reconstruction according to RPO.
- **Kafka:** retained messages, schemas, ACLs, consumer offsets and replay behavior.

**Never assume Kubernetes volume restore alone meets database RPO.**

### Split-brain prevention

An old worker may still reach the original database during a network partition. Require the DBRE to document an authoritative fence such as a verified datastore role change or independently enforced isolation. Pause batch retries and consumers and account for existing sessions. An unreachable host and a changed DNS record cannot establish exclusive write authority. If proof is missing, block promotion. After confirming the fence, reconcile any late commits before reopening writes.

## 12. Lab 10 — Validate application readiness and traffic cutover

For a separate approved application, use an isolated recovery hostname and synthetic clients. The file-demo Pod has no HTTP endpoint. Verify the expected TLS identity, backend region and database role. Keep production routes disabled. Start with read-only probes. Only the authorized recovery writer may perform a controlled transaction after fencing and data reconciliation.

### Example service test

For each of five consecutive one-minute windows schedule 600 requests using the agreed request mix. Require all 600 attempts, p95 below 400 ms, fewer than 1% failed attempts and no incorrect business results. Count each timeout once. Report missed attempts separately. With 600 attempts, five failures pass the error limit and six fail. A missing window leaves the evidence incomplete. Restart the five-minute interval after a failed window.

Submit one synthetic order with a unique idempotency key. Repeat the same request and verify one durable order, one matching document version and one downstream effect in an isolated queue or sink. Check for application errors, stale reads and duplicate effects. Record the end of the first complete passing interval. The tabletop assumes this probe evidence is unavailable until the missing documents are repaired.

### Cutover decision gates

1. Data owner confirms recoverable point and consistency.
2. Platform lead confirms recovery capacity and security controls.
3. Application owner confirms functional/SLO acceptance.
4. DBRE confirms single writer and connection budgets.
5. Incident commander approves cutover.
6. Rollback/failback authority and communication plan are explicit.

**Expected:** a documented go/no-go decision. No production DNS changes are performed in this exercise.

## 13. Lab 11 — Measure recovery time and decide whether to release

### Branch A — Missing evidence

At 11:35 the endpoint answers a health check, but two document versions are missing and the old worker's write authority remains unknown. The correct decision is **hold writes**. Record 95 minutes elapsed and leave the service recovery time open. If the required service remains unavailable past 12:00 UTC, the 120-minute objective is breached.

### Branch B — Conditional recovery

Use this alternative only after the facilitator supplies an independent document journal, confirmed fencing and complete service evidence. The journal restores verified coverage through 09:52, including the two missing versions. No additional unaccounted writes are found. This is an illustrative branch, not a measured result.

| Event | UTC |
|---|---|
| Customer impact begins | 10:00 |
| Incident declared | 10:10 |
| Recovery foundation ready | 10:30 |
| Database and volume replay complete | 11:05 |
| Consistency and fencing checks complete | 11:20 |
| Isolated application verification starts | 11:30 |
| Five healthy minutes complete | 11:35 |

Service recovery takes 95 minutes, leaving 25 minutes of margin. Timing from declaration would omit ten minutes. If database and file replay started together at 10:30 and took 35 and 25 minutes respectively, their combined elapsed time is 35 minutes. Use the longest dependent path when activities overlap. At an illustrative $0.30 per node-hour, six extra nodes for two hours cost $3.60. Adding 100 GiB of transfer at $0.02 per GiB gives $5.60 before storage, requests and standby costs.

### Offline exercise

Run the Python example locally. Each branch assumes the configuration and database evidence from section 6. Try changing the document timestamp, introducing an unknown value or withholding the fence. The calculation checks the supplied evidence only. It cannot authorize cutover.

```python
from datetime import datetime, timedelta, timezone

def assess(impact, points, verified, *, fenced, consistent, probes):
    targets = {"config": 60, "database": 15, "documents": 30}
    def as_utc(t):
        if not isinstance(t, datetime) or t.utcoffset() is None:
            raise ValueError("Use timestamps with UTC offsets")
        return t.astimezone(timezone.utc)

    if set(points) - set(targets):
        raise ValueError("Reconcile unexpected recovery streams with the approved scope")
    impact = as_utc(impact)
    verified = as_utc(verified) if verified is not None else None
    if verified is not None and verified < impact:
        raise ValueError("Recovery precedes impact")
    gaps = {}
    for name, minutes in targets.items():
        point = points.get(name)
        point = as_utc(point) if point is not None else None
        if point is not None and point > impact:
            raise ValueError("Reconcile post-impact writes separately")
        gaps[name] = impact - point if point is not None else None
    within_rpo = all(gaps[k] is not None and gaps[k] <= timedelta(minutes=v)
                     for k, v in targets.items())
    checks = (fenced, consistent, probes)
    if any(x is not None and type(x) is not bool for x in checks):
        raise ValueError("Use True, False or None for evidence")
    complete = all(x is True for x in checks) and None not in gaps.values()
    elapsed = verified - impact if complete and verified is not None else None
    within_rto = elapsed is not None and elapsed <= timedelta(minutes=120)
    return gaps, elapsed, within_rpo and within_rto

def utc(clock):
    return datetime.fromisoformat("2026-12-20T" + clock + "+00:00")

points = {"config": utc("09:56"), "database": utc("09:52"),
          "documents": utc("09:20")}
a = assess(utc("10:00"), points, None, fenced=None, consistent=False, probes=False)
assert a[1] is None and not a[2]
repaired = dict(points, documents=utc("09:52"))
b = assess(utc("10:00"), repaired, utc("11:35"),
           fenced=True, consistent=True, probes=True)
assert b[1] == timedelta(minutes=95) and b[2]
for label, result in (("A", a), ("B", b)):
    gaps, elapsed, passed = result
    print("Branch", label, "meets checks", passed)
    for stream, gap in gaps.items():
        print(stream, gap if gap is not None else "unknown")
    print("Verified recovery time", elapsed if elapsed is not None else "unverified")
```

A missing recovery stream leaves its gap unknown and the verified recovery time unset. Record raw elapsed time separately while evidence is incomplete. A known gap that exceeds its target still permits timing a verified recovery, but the combined result fails. Unexpected stream names require scope review before scoring. The clock helper uses a single fictional date. For multi-day drills pass full timezone-aware datetimes to `assess`. The helper converts each instant to UTC before subtraction so daylight saving transitions do not distort elapsed time. For repeated local hours, record an explicit offset. Report missed objectives separately from any approved business exception.

### Recovery critical-path table

| Phase | Start | End | Owner | Evidence |
|---|---|---|---|---|
| Declare/authorize | Record | Record | Incident commander | Timeline |
| Cloud/cluster foundation | Record | Record | Platform | Node/API health |
| Identity/CSI/CRDs | Record | Record | Platform/security | Prerequisite checks |
| Database and PVC restore | Record | Record | DBRE/storage | Integrity checks |
| Application rollout | Record | Record | Application | Readiness |
| Traffic verification | Record | Record | Application/SRE | Synthetic SLIs |

**RTO is not satisfied when Pods merely become Running.** Measure to restored customer service at the agreed endpoint. Report RPO separately for configuration and authoritative data when appropriate.

## 14. Lab 12 — Failback and post-disaster reconciliation tabletop

**Scenario:** the original region becomes reachable after recovery service is active. The old database contains stale data and the old GitOps controller wants to reconcile workloads.

### Required sequence

1. Declare the recovery region authoritative.
2. Keep former primary write paths fenced.
3. Compare old and recovered data timelines.
4. Rebuild/reconcile the former cluster without enabling stale writers.
5. Synchronize authoritative data back using approved database procedures.
6. Verify schemas, transaction logs, queue offsets and application versions.
7. Test old region through isolated endpoints.
8. Obtain a separate failback change approval.
9. Pause writes, drain sessions and verify final replay through the last acknowledged transaction. Fence the current writer before transferring authority. Verify SLOs and integrity.
10. Re-establish backup/replication and document residual risks.

If replay falls behind before transfer, keep the original site passive and the recovery region authoritative. After any new writes at the rebuilt site, switching back again requires a fresh synchronization and fencing cycle. Record who can stop the transfer.

## 15. Disaster simulation injects and evaluation

For a tabletop, the facilitator can introduce the following injects without damaging any cluster:

| Inject | Expected response |
|---|---|
| Primary region unreachable | Activate recovery decision tree |
| Latest Velero backup lacks PVC data | Select latest recoverable data point |
| Target KMS key unavailable | Stop restore; security escalation |
| CSI snapshot region-bound | Use approved copy/data mover |
| Target StorageClass mismatch | Apply reviewed mapping |
| PostgreSQL WAL gap | Recalculate RPO and obtain approval |
| Old CronJob still writing | Fence background writers |
| DNS resolves but 5xx remains high | Validate dependencies and readiness |
| Failback proposed before sync | Reject unsafe cutover |

### Evaluation dimensions

- Correctness of recovery decisions.
- Time to identify latest recoverable point.
- Completeness of dependency and security checks.
- Application data integrity.
- Split-brain prevention.
- RPO/RTO evidence and communications.
- Cost and cloud quota awareness.
- Quality of rollback and failback planning.

## 16. Troubleshooting matrix

| Symptom | Likely domain | Investigation |
|---|---|---|
| Target cannot see backup | BSL/object credentials or metadata | BSL status, bucket access |
| Restore Completed but data missing | Volume backup excluded | CSI/data mover evidence |
| PVC Pending | StorageClass, topology, quota | PVC Events, CSI logs |
| Unbound Pending Pod | Requests, taints, affinity | PodScheduled condition and scheduler events |
| Bound Pending Pod | Network setup, image, volume or restore helper | Kubelet events and init container status |
| ImagePullBackOff | Registry/digest/identity | Pod Events and registry access |
| Secrets unusable | KMS/workload identity mismatch | Key grants and secret manager |
| Database fails startup | Inconsistent backup/missing WAL | DB recovery logs |
| Data differs after restore | Wrong point or split-brain | Checksums and write timeline |
| Recovery endpoint fails | Ingress, TLS, dependencies | Synthetic probes and traces |
| Failback creates stale writes | Incomplete fencing | Database roles and clients |

## 17. Incident commander runbook

### Declare

1. Confirm impact and incident severity.
2. Establish RPO/RTO and authority to recover.
3. Assign platform, DBRE, application, security and communications owners.
4. Freeze destructive changes and preserve evidence.

### Restore

1. Verify backup and last recoverable point.
2. Prepare target cluster and cloud prerequisites.
3. Restore CRDs/operators, identity, storage and data.
4. Restore databases in isolation and verify fencing before promotion.
5. Restore workloads and confirm application integrity.
6. Approve traffic cutover only after SLO and security gates.

### Stabilize

1. Monitor latency, errors, queues, database health and cost.
2. Re-enable backup schedules and offsite copies.
3. Record actual RPO/RTO, gaps and customer impact.
4. Plan a separate approved failback.
5. Complete blameless review and assign remediation.

## 18. Final capstone report template

```text
Exercise title and date:
Source/target clusters and regions:
Scenario and failure assumptions:
Participants and approvals:
RPO/RTO targets:
Backup resource timestamp:
Latest verified data recovery point:
Backup mechanism and repository:
Volume restore method and evidence:
Database PITR target and integrity results:
Cluster/CSI/identity compatibility:
Source marker SHA-256:
Restored marker SHA-256:
Application tests and SLIs:
Old-writer fencing evidence:
Cutover go/no-go decision:
Impact, declaration and final verification times (UTC):
Verified exposure and RPO result per dependency:
Service recovery duration and RTO result, or still open:
Evidence source for each result (measured, simulated or estimated):
Cloud spend and transfer estimate:
Failed steps / blocked dependencies:
Security findings:
Failback plan:
Remediation owner / due date:
Independent technical reviewer:
Overall result: Pass / Fail / Not run
```

Score each scope separately. Mark an observed breach or failed integrity check **Fail**. Mark an unexecuted test **Not run**. An exception records accepted risk and does not change a missed target into a pass. No overall live pass is possible without evidence for all required gates. A correct tabletop decision can pass the learning exercise while the runtime assessment remains open.

## 19. Acceptance checklist

- [ ] Exercise charter, roles, RPO/RTO and abort criteria approved.
- [ ] Source and target staging contexts positively verified.
- [ ] Full recovery dependency inventory completed.
- [ ] Latest recoverable resource and volume backup identified.
- [ ] Encryption keys and independent backup access validated.
- [ ] Source staging marker and checksum recorded.
- [ ] Backup coverage and volume bytes verified.
- [ ] Target CSI, StorageClass, CRDs and identities reviewed.
- [ ] Isolated cross-cluster restore completed or marked Not run.
- [ ] Restored PVC data checksum verified.
- [ ] Database-native PITR and consistency assessed.
- [ ] Single-writer fencing and GitOps reconciliation reviewed.
- [ ] Application SLO and isolated endpoint checks completed.
- [ ] Measured RPO/RTO and recovery critical path recorded.
- [ ] Failback and data reconciliation plan documented.
- [ ] Incident injects and tabletop evaluated.
- [ ] Final capstone report and remediation owners recorded.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

## 20. Cleanup and evidence retention

Preserve the timeline, identifiers, redacted status outputs, checksums, decisions and approvals outside the exercise clusters. Keep keys, secrets and customer data out of the report. Confirm that transfers have stopped and no other drill needs the fixture.

```powershell
Confirm-Ch074Target
kubectl --context $target -n ch074-restore get 'pods,pvc' -o wide
kubectl --context $target get pv -o 'custom-columns=NAME:.metadata.name,CLAIM:.spec.claimRef.name,NAMESPACE:.spec.claimRef.namespace,RECLAIM:.spec.persistentVolumeReclaimPolicy'
```

Use Chapter 074 section 19 for the target and Chapter 073 section 18 for the source after the facilitator ends the simulation. Verify ownership and reclaim policy before any removal. Track retained disks and charges separately. A 24-hour backup TTL does not govern every independent repository or snapshot. Do not delete shared backups, production assets or encryption keys.

**Part 15 writing milestone:** Chapters 071–075 drafted. Runtime validation and independent technical review remain pending.

## 21. References

- [Kubernetes Volume Snapshots](https://kubernetes.io/docs/concepts/storage/volume-snapshots/)
- [Kubernetes Persistent Volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Velero cluster migration](https://velero.io/docs/v1.18/migration-case/)
- [Velero file-system backup](https://velero.io/docs/v1.18/file-system-backup/)
- [PostgreSQL continuous archiving and point-in-time recovery](https://www.postgresql.org/docs/current/continuous-archiving.html)
- [PostgreSQL failover and fencing](https://www.postgresql.org/docs/current/warm-standby-failover.html)
- [AWS recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/disaster-recovery-dr-objectives.html)
- [Velero Restore Reference](https://velero.io/docs/v1.18/restore-reference/)
- [Velero CSI Snapshot Data Movement](https://velero.io/docs/v1.18/csi-snapshot-data-movement/)
- [etcd Disaster Recovery](https://etcd.io/docs/v3.6/op-guide/recovery/)
- [Amazon EKS Best Practices](https://aws.github.io/aws-eks-best-practices/)
- [Azure AKS Business Continuity and DR](https://learn.microsoft.com/en-us/azure/aks/reliability-multi-region-deployment-models)

---

[← Previous · 074](074-cross-cluster-restore-and-disaster-recovery.md) · [Chapter index](../README.md) · [Next · Chapter 076 — Amazon EKS Architecture and Provisioning →](076-amazon-eks-architecture-and-provisioning.md)
