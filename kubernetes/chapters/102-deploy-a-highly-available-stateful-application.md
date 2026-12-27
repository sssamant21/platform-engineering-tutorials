# Chapter 102 — Deploy a Highly Available Stateful Application

**Track:** Kubernetes Administration · **Part 21 — Final Enterprise Kubernetes Capstone**  
**Status:** Draft — runtime validation and independent technical review pending  
**Audience:** Kubernetes administrators, SREs, DBREs, platform engineers  
**Prerequisites:** Chapters 016–020, 036–045, 071–075, 096, 101; an approved disposable multi-zone Kubernetes cluster, kubectl, PowerShell 7.4 or newer, psql, GitOps, a supported CSI driver and VolumeSnapshot implementation where available.

## Mission

Build a three-instance PostgreSQL service, identify the writer, check both replicas and recover a known set of transactions. The worked example uses the postgresql.cnpg.io/v1 API from CloudNativePG 1.31 and PostgreSQL 18. These are reproducibility references. Select a currently supported, patched combination for your deployment and revalidate the installed schema and operator behavior.

**Safety:** execute on disposable, non-sensitive data. No exercise authorizes a production primary failover, PVC deletion, unsafe finalizer removal or destructive storage test.

## 1. Stateful HA architecture

| Path | Purpose | What to verify |
|---|---|---|
| Client to writer | The read/write Service routes new connections to the primary | Role, write permissions and a committed transaction |
| Client to replicas | The replica Service distributes eligible read connections | Recovery state, replay position and permitted staleness |
| Primary to standbys | Each direct standby streams write-ahead log (WAL) records | Two distinct senders, receiver status and replay progress |
| Instance to CSI | Each instance owns its own durable data volume | Claim, volume, node and zone mapping |
| Backup to recovery site | Base backups and archived WAL reconstruct database state | Independent restore and application invariants |
| Operator to Kubernetes | Reconcile instance roles, resources and Services | Controller health, observed state and single-writer safety |

A StatefulSet can provide stable identity and storage. Database replication, promotion, fencing and backup need database-aware coordination. CloudNativePG manages instance Pods directly. Do not expect a StatefulSet per database. Replication can propagate a mistaken deletion quickly, so maintain independent recovery copies.

## 2. Requirements and acceptance contract

Define before installation:
- Availability and p95 latency SLO.
- RTO and RPO targets.
- Consistency requirements and acceptable transaction loss.
- Write/read workload profile, peak connections and data growth.
- Failure domains and minimum healthy replicas.
- Backup retention, encryption, restore location and ownership.
- Supported operator/database/Kubernetes versions.
- Change window, rollback plan, cost budget and escalation.

For PostgreSQL, asynchronous replication can lose acknowledged transactions during an unplanned failover; synchronous replication changes availability/latency tradeoffs. **Do not promise zero data loss without an architecture and test evidence that supports it.**

**Example contract.** Use three zones with one instance each. Require two streaming standbys before a drill, exactly one authorized writer and no missing acknowledged writes after planned switchover. For the unplanned drill set a five-minute recovery point objective (RPO) and 15-minute recovery time objective (RTO). Count from first service impact through two minutes of sustained successful transactions. Document write latency, traffic rate and maximum error rate before testing. Replace illustrative targets with approved values.

## 3. Lab 01 — Inventory the target cluster

Run section 7 of [Chapter 101](101-build-a-production-ready-kubernetes-cluster.md) in a fresh PowerShell session. Keep the verified operator context and helpers. Use a dedicated staging cluster with independently confirmed account, endpoint, identity and cluster marker.

```powershell
Confirm-Ch101
$ns102 = 'stateful-lab'
Invoke-Ch101 get nodes -L topology.kubernetes.io/zone
Invoke-Ch101 get storageclass
Invoke-Ch101 get csidrivers
Invoke-Ch101 get pdb -A
```

Require three eligible zones, compatible storage topology, schedulable capacity, healthy CSI components and enough quota for recovery. An API response with no nodes fails the placement prerequisite. Record a single-zone environment as a limited exercise. Keep the same session and stop if the target changes.

## 4. Lab 02 — Design the database topology

The example uses one primary and two directly connected asynchronous standbys. Record the effective settings after deployment. Three instances alone do not imply synchronous replication or a majority acknowledgement policy.

With asynchronous replication a primary can acknowledge a commit before either standby has it. With configured synchronous standbys and synchronous_commit set to on, a commit waits for the required remote WAL flush as well as local durability. With remote_apply it waits for replay on the required standbys. Neither setting makes every replica current. Check per-session overrides, the operator’s fallback behavior and the impact of losing required standbys on write latency and availability.

Document candidate selection, old-writer isolation, behavior during API partitions, WAL retention, slot limits and the expected response to storage failure. Separate election safety from commit durability. Require an independent way to block writes if primary ownership is uncertain.

## 5. Lab 03 — Namespace, identity and resource governance

Have the platform owner create a dedicated `stateful-lab` namespace through GitOps. Record its UID independently. Scope operator watch access, workload identities, resource limits and network policies before deploying. Allow required DNS, replication, management, monitoring and backup traffic. Confirm denied tenant access using a separate identity.

```powershell
Confirm-Ch101
$uid102 = Read-Host 'Approved stateful-lab namespace UID'
function Confirm-Ch102 {
    Confirm-Ch101
    $live = Invoke-Ch101 get namespace $ns102 -o 'jsonpath={.metadata.uid}'
    if (!$uid102 -or $live -cne $uid102) { throw 'Namespace identity mismatch' }
}
Confirm-Ch102
Invoke-Ch101 get 'resourcequota,limitrange,networkpolicy' -n $ns102
```

Do not grant blanket Secret reads. Confirm Pod Security compatibility, external secret delivery and sufficient quota for replacement instances and backup jobs.

## 6. Lab 04 — Install a supported PostgreSQL operator

Verify the Kubernetes, PostgreSQL, operator, image architecture, storage and backup plugin compatibility matrix. Install the approved signed operator release and matching CRDs through the platform pipeline. Record the exact version and digests. Avoid overlapping controllers for this namespace.

```powershell
Confirm-Ch102
Invoke-Ch101 get crd clusters.postgresql.cnpg.io
Invoke-Ch101 explain cluster.spec.affinity '--api-version=postgresql.cnpg.io/v1'
Invoke-Ch101 auth can-i get clusters.postgresql.cnpg.io -n $ns102
Invoke-Ch101 get deployments -A
Invoke-Ch101 get 'validatingwebhookconfigurations,mutatingwebhookconfigurations'
```

Require an established CRD, available controller, correct watch scope, functioning webhooks and healthy certificates. Check controller permissions, leader election, logs and metrics. CRD discovery alone cannot prove reconciliation.

## 7. Lab 05 — Deploy the HA database custom resource

Save `postgres-cluster.yaml`. This is a CloudNativePG example for a new empty database. Replace the placeholder image with a reviewed PostgreSQL 18 operand image and digest accepted by the selected operator. Replace the StorageClass with a verified encrypted class. Confirm the image meets operator requirements. The zero digest is deliberately unusable.

```yaml
apiVersion: postgresql.cnpg.io/v1
kind: Cluster
metadata:
  name: ledger
  namespace: stateful-lab
spec:
  instances: 3
  imageName: ghcr.io/cloudnative-pg/postgresql:18.7@sha256:0000000000000000000000000000000000000000000000000000000000000000
  bootstrap:
    initdb:
      database: ledger
      owner: ledger_app
  storage:
    storageClass: lab-encrypted
    size: 20Gi
  affinity:
    enablePodAntiAffinity: true
    podAntiAffinityType: required
    topologyKey: topology.kubernetes.io/zone
  resources:
    requests:
      cpu: "500m"
      memory: 1Gi
    limits:
      memory: 1Gi
```

These lab requests total 1.5 CPU, 3 GiB memory and 60 GiB of requested data storage before overhead, backups, rebuilds and restores. Size production resources from workload measurements. Required anti-affinity can leave an instance Pending when only two eligible zones remain.

```powershell
Confirm-Ch102
Invoke-Ch101 create -n $ns102 '--dry-run=server' '--validate=strict' -f ./postgres-cluster.yaml
```

Use the preview before first creation. Inspect defaulted fields under the actual admission chain and stop on conflicts. This manifest does not configure a backup repository or synchronous replication. Add the approved backup integration from section 17, TLS trust, application credential delivery and monitoring through the reviewed pipeline. Sync the complete configuration. Do not begin disruptive drills until a separate restore has passed.

```powershell
Confirm-Ch102
Invoke-Ch101 get clusters.postgresql.cnpg.io ledger -n $ns102 -o yaml
Invoke-Ch101 get 'pods,pvc,svc' -n $ns102 -o wide
Invoke-Ch101 get events -n $ns102 '--sort-by=.metadata.creationTimestamp'
```

Expect a healthy reported cluster, one identified primary and three ready instances. Check actual Service endpoints and database roles. Event creation order can differ from recent repeat occurrences. Redact sensitive details in evidence.

## 8. Lab 06 — Verify storage and placement

```powershell
Confirm-Ch102
Invoke-Ch101 get pods -n $ns102 -l cnpg.io/cluster=ledger -o wide
Invoke-Ch101 get pvc -n $ns102 -o wide
Invoke-Ch101 get nodes -L topology.kubernetes.io/zone
Invoke-Ch101 get pv
```

Map each instance to its mounted data claim, bound PV, driver volume identifier, node and zone. Require three independent data volumes across three zones. Inventory separate WAL and tablespace claims if configured. Verify encryption and key access at the provider. Check reclaim policy before changing any claim. With WaitForFirstConsumer investigate Pod scheduling and eligible topology before treating a Pending claim as failed provisioning.

## 9. Lab 07 — Database replication and role verification

Use approved TLS connections to database `ledger`. Use a scoped observer for statistics and a separate lab owner for section 10. In psql use `-X -v ON_ERROR_STOP=1` with an approved service profile. Keep credentials outside command lines. Identify each instance independently through the operator. Run this first on every connection.

```sql
SELECT current_database(), current_user, inet_server_addr(),
       pg_is_in_recovery() AS is_standby,
       current_setting('transaction_read_only') AS read_only;
```

Expect one server outside recovery and two in recovery. A server outside recovery can still be read-only for this session. Reconcile identity with operator status, routing and fencing evidence. Stop if roles are ambiguous.

On the confirmed primary only, run the following in a fresh transaction snapshot.

```sql
SHOW synchronous_commit;
SHOW synchronous_standby_names;
SELECT application_name, state, sync_state, sent_lsn, flush_lsn, replay_lsn,
       pg_wal_lsn_diff(pg_current_wal_lsn(), replay_lsn) AS replay_gap_bytes,
       write_lag, flush_lag, replay_lag
FROM pg_stat_replication
ORDER BY application_name;
```

Expect two distinct streaming rows with sync_state async for this topology. The view shows directly connected WAL senders. Exclude backup senders and investigate missing or hidden statistics. The byte gap is a sampled distance, not a count of lost transactions. Lag intervals describe recent acknowledgement delay and can become NULL when idle. They cannot predict catch-up time.

On each standby, use these recovery functions.

```sql
SELECT status, sender_host, received_tli, flushed_lsn, latest_end_lsn
FROM pg_stat_wal_receiver;
SELECT pg_last_wal_receive_lsn() AS received,
       pg_last_wal_replay_lsn() AS replayed,
       pg_last_xact_replay_timestamp() AS last_replayed_commit;
```

An idle source can leave an old transaction timestamp on a caught-up standby. Confirm the expected upstream and timeline. Do not call pg_current_wal_lsn() on a standby.

## 10. Lab 08 — Seed test data and validate consistency

Run once as the lab object owner through the verified writer. The dedicated schema deliberately fails on reuse to protect previous evidence. Use a new isolated database for a fresh run. Stop after any error.

```sql
BEGIN;
CREATE SCHEMA ha102;
CREATE TABLE ha102.sample (
    id integer PRIMARY KEY,
    payload text NOT NULL
);
CREATE TABLE ha102.markers (
    request_id text PRIMARY KEY,
    detail text NOT NULL
);
INSERT INTO ha102.sample (id, payload)
SELECT g, 'record-' || g FROM generate_series(1, 1000) AS g;
INSERT INTO ha102.markers VALUES ('seed', 'initial load');
COMMIT;
SELECT pg_current_wal_insert_lsn() AS after_commit;
```

Use a direct session on the same writer for the transaction and position query. Save the returned position after the client observes COMMIT. Record the PostgreSQL system identifier and timeline from the database operator’s inventory. A numeric LSN is comparable only on the same WAL history. It can include unrelated WAL. The insert position alone cannot prove that WAL reached durable storage, a standby or the backup archive. With a quiet source, allow time for WAL transmission and inspect sender flush and receiver progress if replay stalls. On the same primary timeline wait until **each** standby’s replay position reaches or passes this position. Poll with fresh statements and a preapproved deadline. Stop and re-establish the baseline if promotion occurs. A replica Service can select the same instance twice.

Run the following on the writer and each standby in a fresh snapshot after replay.

```sql
SELECT count(*) AS rows_seen,
       min(id) AS first_id, max(id) AS last_id,
       count(*) FILTER (WHERE payload <> 'record-' || id) AS mismatches,
       sum(id) AS id_sum
FROM ha102.sample;
SELECT request_id, detail FROM ha102.markers ORDER BY request_id;
```

Expect 1,000 rows, IDs 1 through 1,000, zero mismatches, sum 500500 and only the seed marker at this stage. Count alone misses changed values. Save client-observed acknowledgements independently of the database under test.

## 11. Lab 09 — Connection routing and application integration

For the default CloudNativePG Services, connect to `ledger-rw` for writes and `ledger-ro` for replica reads within the namespace. The `ledger-r` Service may include the primary. Verify actual names, DNS suffixes and TLS certificate names. Use libpq sslmode=verify-full with a trusted CA and matching hostname. Require fresh writer reads for read-after-write consistency unless an explicit replay barrier is satisfied.

```powershell
Confirm-Ch102
foreach ($name in @('ledger-rw','ledger-ro','ledger-r')) {
    Invoke-Ch101 get endpointslices -n $ns102 -l "kubernetes.io/service-name=$name" -o wide
}
```

For the lab client generate one durable request ID per logical operation. Submit this transaction twice with the same values to rehearse a retry. The returned flag compares the stored payload with the requested one, including when a conflicting ID prevents insertion. Use the same input value for both parameters in client code.

```sql
BEGIN;
SET LOCAL statement_timeout = '5s';
INSERT INTO ha102.markers (request_id, detail)
VALUES ('retry-001', 'sample request')
ON CONFLICT (request_id) DO NOTHING;
SELECT detail, detail = 'sample request' AS same_request
FROM ha102.markers WHERE request_id = 'retry-001';
COMMIT;
```

Require exactly one row with same_request true and an acknowledged COMMIT before reporting success. ON CONFLICT DO NOTHING alone cannot distinguish a legitimate retry from a conflicting payload. Treat a reused ID with different content as an error. If the connection drops during commit, record the outcome as unknown and reconcile against the current writer before retrying. Bound retries, use jitter, discard stale pooled sessions and re-resolve the writer endpoint. External side effects require their own deduplication.

## 12. Lab 10 — Probes, PDBs and disruption handling

```powershell
Confirm-Ch102
Invoke-Ch101 get pods -n $ns102 -o wide
Invoke-Ch101 get pdb -n $ns102 -o wide
Invoke-Ch101 get events -n $ns102 '--sort-by=.metadata.creationTimestamp'
```

Inspect operator-owned probe configuration and PDB selectors, healthy counts and allowed disruptions. Check which Pods actually back each Service. A TCP connection alone cannot identify the writer. Respect operator maintenance procedures and stop if a required eviction is blocked. A PDB constrains voluntary eviction through the eviction API. It cannot prevent a zone loss or guarantee database quorum.

## 13. Lab 11 — Observability and baseline

Collect PostgreSQL connection saturation, transaction throughput, query latency, WAL generation, replication lag, replication slot retention, checkpoints, disk IOPS/latency, storage free space, CPU, memory, failover count and backup freshness.

Where the resource metrics API is available, use `Invoke-Ch101 top pods -n $ns102` for a recent sample. Compare WAL generation with replay progress under load. Inspect inactive replication slots and archive failures when disk usage rises. Record each alert’s threshold, duration, owner and response. Test delivery to a lab receiver for lost writer access, sustained lag, failed reconciliation and stale backups. Never drop a slot or delete WAL files just to clear an alert.

## 14. Lab 12 — Planned switchover

Using the selected operator's **documented switchover command or CR mechanism**, move primary ownership in disposable staging. Record initial primary, operator events, client errors, transaction continuity and the new primary.

**Acceptance:** exactly one writable primary, replicas rejoin, clients reconnect, and measured downtime meets the defined objective. Do not substitute `kubectl delete pod` for a supported planned switchover procedure.

Complete section 17 first. Keep a low-rate synthetic writer running with unique IDs and an independent acknowledgement log. Check both standbys, any synchronous dependencies and the approved candidate. Pause unrelated changes. After the transition, verify connection turnover, exactly one authorized writer, the former primary rejoining as a standby, two streaming senders and every acknowledged ID. Separate connection interruption from time to full redundancy.

## 15. Lab 13 — Unplanned primary failure

After confirming backups and an approved stop plan, simulate failure of the primary **only using the operator's supported staging fault-injection procedure**. Measure detection, election/failover, fencing, application reconnection and any acknowledged writes missing after recovery.

**Stop immediately** if more than one writable primary is observed or data integrity becomes uncertain. Never run an unplanned primary kill against production as a tutorial exercise.

If old-writer isolation cannot be proven, block application writes and escalate to the database owner. A missing Service endpoint cannot fence existing sessions. Reconcile committed IDs, unknown outcomes and confirmed losses separately. Report any lost acknowledged writes even within the time-based RPO. If the operator has no safe documented injection path, run a tabletop and leave the live test open.

## 16. Lab 14 — Node and zone failure scenarios

Review scheduling and replica placement. In disposable staging, drain a single noncritical node only if operator documentation and PDBs permit it. For zone failure, use a controlled simulation or tabletop if cloud infrastructure disruption is unsafe.

Repeat the placement checks in section 8 and budget checks in section 12 before and after the drill. Record the original worker state and confirm surviving database capacity before each change.

Distinguish node recovery, volume reattachment, replica rebuild and true zone loss. Zone-bound volumes may not attach in another zone. A surviving replica in a different zone may be required.

## 17. Lab 15 — Backups, PITR and restore validation

**Run before sections 14–16.** Configure a version-compatible continuous WAL archive and scheduled physical base backup, for example through the supported Barman Cloud plugin. Use separate repository prefixes, workload identity, encryption, retention and recoverable keys. Confirm archive continuity and a completed base backup ending before the target. Preserve the required timeline history and WAL until the exercise is signed off.

1. After sections 10–11, confirm the base backup completed. On the verified writer commit the marker below with autocommit enabled.

```sql
INSERT INTO ha102.markers VALUES ('before-target', 'must survive');
```

2. Have an authorized database operator create a unique named restore point in a separate statement. This writes a WAL record and requires appropriate privileges. Do not elevate the application role. Use a fresh name per run and retain the returned LSN and source timeline.

```sql
SELECT pg_create_restore_point('ha102_run01') AS target_lsn;
```

3. Commit a later marker. Verify both markers on the source and confirm WAL containing the target and later transaction has reached the archive.

```sql
INSERT INTO ha102.markers VALUES ('after-target', 'source only');
SELECT request_id, detail FROM ha102.markers ORDER BY request_id;
```

4. Use the operator’s supported recovery bootstrap for a **new** cluster with distinct storage, identity, client routing and archive destination. Specify the source backup, correct timeline and named target using the version-matched recovery configuration. For CloudNativePG 1.31 object-store recovery set `spec.bootstrap.recovery.source` to the configured external cluster and supply both `recoveryTarget.backupID` and `recoveryTarget.targetName` under that recovery stanza. A named target requires the explicit backup ID. Use the actual completed backup ID and the identical restore point name. If named targets are unavailable, redesign the test around a supported target before starting. Isolate clients, outbound side effects and source archive writes.
5. Check recovery logs for the target, repeat section 10’s read-only checks and compare the independent request log. For this initial run, pause other marker writers before step 1. Require the source to contain all four rows including after-target with detail `source only`. Require exactly seed, retry-001 and before-target with their original details on the restored copy. For subsequent drills record any earlier markers and use new IDs for both boundary writes. The after-target marker must be absent there and still present on the source. Verify business invariants and a sandbox transaction. Stop on a missing WAL segment, an unreached target or any mismatch.
6. Time recovery from simulated impact through verified application service. Compare the latest consistent recoverable commit to the simulated loss time for RPO. A deliberately earlier target tests historical recovery precision. It cannot by itself establish the freshest achievable recovery point.

Storage snapshots require application-aware consistency and a verified restore path. A successful backup job alone does not demonstrate PITR.

## 18. Lab 16 — Rolling upgrade and version compatibility

Review the operator's supported PostgreSQL minor/major upgrade paths, container images, extension compatibility and rollback restrictions. Test a minor-version rolling update in disposable staging and verify replication, query correctness and service availability.

**Major upgrades** can require logical migration or a vendor-specific procedure and may be irreversible without a restore. A Helm rollback of the operator does not automatically downgrade PostgreSQL data files.

Freeze unrelated releases. Verify both replicas are current, the newest backup is recoverable and the approved version supports the deployed extensions. Observe one replacement at a time where supported, checking client errors and replication before continuing. Stop on an unavailable standby, version mismatch, rising WAL retention or lost writer safety. Recheck the actual database versions on all instances and refresh recovery evidence after the change.

## 19. Lab 17 — Security, secrets and access recovery

Test TLS certificate validation, workload identity, network restrictions, RBAC, secret rotation and audit logging. Verify that a test identity without privileges cannot read database Secrets or execute arbitrary operator actions. Confirm recovery procedures do not expose passwords in terminal history or Git.

Use the restricted reader to check authorization for a named lab Secret without printing Secret content. Confirm a connection with an untrusted CA fails for the expected TLS reason. Rotate through the owning secret manager, establish a fresh connection and verify old credentials are rejected after the agreed overlap. Existing sessions can survive password changes. Verify pool turnover separately.

## 20. Lab 18 — Incident response and acceptance

| Scenario | Evidence | Acceptance |
|---|---|---|
| Pod restart | Role and PVC continuity | Data preserved |
| Planned switchover | Timeline and client errors | One writable primary |
| Primary failure | Election, fencing, RTO/RPO | Single writer verified and recovery objectives met |
| Replica lag | WAL/LSN metrics | Lag alert and recovery |
| Node/zone loss | Placement and storage behavior | Failure-domain objective met |
| Backup restore | PITR and checksums | Restored data correct |
| Rolling upgrade | Versions and query checks | Supported upgrade path |
| Secret rotation | Connection and authorization tests | Secure access maintained |

**Final acceptance checklist:**
- [ ] Operator and PostgreSQL versions pinned and reviewed.
- [ ] Multi-zone placement verified or limitation explicitly recorded.
- [ ] Replication, failover and fencing behavior demonstrated.
- [ ] Client reconnect and write safety validated.
- [ ] Data integrity checked before and after failures.
- [ ] Backup restore and PITR executed successfully.
- [ ] Observability and alert routing tested.
- [ ] Security controls and least privilege validated.
- [ ] Measured RTO/RPO compared with approved targets.
- [ ] Evidence independently reviewed and signed off.

Record each scenario as Pass, Fail, Blocked or Not executed. Supply cluster identity, UTC timestamps, exact versions, expected and actual results, redacted evidence, owner and outstanding risks. A tabletop cannot satisfy a live acceptance gate.

## 21. Troubleshooting runbook

| Symptom | First checks | Recovery principle |
|---|---|---|
| No writable primary | Operator status, leader election, logs | Restore quorum/fencing before writes |
| Two primaries suspected | Role queries, connectivity, operator state | Stop writes and prevent split brain |
| Replica lag growing | WAL receiver, slots, IOPS, network | Fix bottleneck and protect WAL retention |
| PVC Pending | CSI, StorageClass, zone, quotas | Correct topology/provisioning |
| WAL storage filling | Replication slots, archiving, retention | Restore replication/archive safely |
| Failover succeeds but app errors | Pool, DNS, TLS, retries | Reconnect and validate transactions |
| Restore incomplete | Base backup, WAL, keys, timestamps | Retry from verified recovery chain |
| Operator unhealthy | RBAC, CRD versions, webhook, logs | Repair controller without deleting CRD |

## 22. Cleanup and handoff

Remove test workloads through GitOps, retain approved recovery evidence, and verify snapshots, object storage, disks and load balancers do not incur unwanted cost. Delete only explicitly disposable resources after confirming no shared PVCs or backups are affected. Preserve operator and application runbooks, ownership and change history.

If the next capstone uses this cluster, hand off the approved target, remaining budget and expiry before teardown. Otherwise verify reclaim policies, retained volumes and archive retention with the data owner. Preserve restore access until the end of the agreed retention period.

## 23. Production takeaways

Kubernetes can schedule and restart stateful Pods, but database availability requires application-aware replication, durable storage, single-writer safety, backup/restore and client resilience. **A highly available StatefulSet is not automatically a highly available database.**

## References

- [CloudNativePG quickstart](https://cloudnative-pg.io/docs/1.31/quickstart/)
- [Architecture](https://cloudnative-pg.io/docs/1.31/architecture/)
- [Service management](https://cloudnative-pg.io/docs/1.31/service_management/)
- [Replication](https://cloudnative-pg.io/docs/1.31/replication/)
- [Scheduling](https://cloudnative-pg.io/docs/1.31/scheduling/)
- [Backup](https://cloudnative-pg.io/docs/1.31/backup/)
- [Recovery](https://cloudnative-pg.io/docs/1.31/recovery/)
- [CloudNativePG kubectl plugin](https://cloudnative-pg.io/docs/1.31/kubectl-plugin/)
- [PostgreSQL statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [WAL and recovery functions](https://www.postgresql.org/docs/18/functions-admin.html)
- [Standby servers](https://www.postgresql.org/docs/18/warm-standby.html)
- [Continuous archiving and PITR](https://www.postgresql.org/docs/18/continuous-archiving.html)
- [libpq TLS verification](https://www.postgresql.org/docs/18/libpq-ssl.html)
- [WAL durability settings](https://www.postgresql.org/docs/18/runtime-config-wal.html)
- [Kubernetes disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Storage classes](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [CloudNativePG 1.31.0 Cluster CRD](https://github.com/cloudnative-pg/cloudnative-pg/blob/v1.31.0/config/crd/bases/postgresql.cnpg.io_clusters.yaml)

**Draft.** Local PostgreSQL and API tests cover part of the chapter. Operator-managed recovery, live infrastructure and independent acceptance remain pending.

---

[← Previous · 101](101-build-a-production-ready-kubernetes-cluster.md) · [Chapter index](../README.md) · [Next · Chapter 103 — Simulate Complex Kubernetes Failures →](103-simulate-complex-kubernetes-failures.md)
