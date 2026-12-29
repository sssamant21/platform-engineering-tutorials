# Chapter 052 — etcd Operations, Quorum and Recovery

**Track:** Kubernetes Administration · **Part 11 — High Availability and Disaster Recovery**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** SRE, DBRE, Kubernetes administrators and platform engineers  
**Prerequisites:** Chapter 051, kubectl and PowerShell for discovery, an isolated Linux VM with Bash and etcd 3.6.x for the rehearsal

## 1. Production incident scenario

A three-voter etcd cluster backs a highly available Kubernetes control plane. One member becomes unhealthy as disk fsync latency rises. Another control-plane host is scheduled for maintenance. The SRE must preserve quorum, diagnose the degraded member, verify backup integrity, and choose between member recovery and disaster recovery without creating split-brain or losing Kubernetes state.

**Goal:** operate etcd safely, understand Raft quorum and failure modes, perform an isolated snapshot-and-restore rehearsal, and produce an evidence-based recovery runbook. **No production etcd mutations are performed by this tutorial.**

### Learning objectives

1. Explain etcd's role as the Kubernetes API server's persistent state store.
2. Calculate Raft voting quorum and failure tolerance.
3. Identify etcd membership, leadership, latency, storage and alarms.
4. Distinguish member recovery with quorum from full-cluster disaster recovery.
5. Create, verify and restore snapshots in a disposable environment.
6. Evaluate compaction, defragmentation and space-quota operations safely.
7. Build alerting, backup, RPO/RTO and incident acceptance criteria.

## 2. etcd architecture and Kubernetes integration

When you create a Deployment, the API server validates and admits the request and persists the object in etcd. Controllers watch the API and create related objects through it. During an etcd outage existing containers may keep serving traffic while scheduling and reconciliation stall. A running application alone cannot establish control-plane health.

In a stacked topology, losing one host can cost both an API endpoint and an etcd voter. External etcd separates those roles. Count voting identities and map shared failure domains before scheduling maintenance.

The API server normally mediates access. Direct etcd access can bypass Kubernetes RBAC. Secret objects are stored in etcd even when encryption at rest protects their values. Protect snapshots, TLS keys and data directories. Preserve the encryption configuration and historical decryption keys or KMS access separately. Persistent volume contents and external databases require their own recovery plans.

### Raft fundamentals

An etcd cluster elects a leader; committed writes require agreement by a majority of voting members. The leader may change during faults. A minority partition must not continue committing writes. Network latency and durable disk writes affect proposal and commit latency.

| Voting members | Majority quorum | Simultaneous voter failures tolerated |
|---:|---:|---:|
| 1 | 1 | 0 |
| 2 | 2 | 0 |
| 3 | 2 | 1 |
| 4 | 3 | 1 |
| 5 | 3 | 2 |
| 7 | 4 | 3 |

**Formula:** quorum = floor(N/2) + 1; tolerated failures = N - quorum. Adding a fourth voting member to three does not increase tolerated failures. Learner/nonvoting members have different semantics and must not be counted as voters.

## 3. Safety prerequisites and access boundaries

Core cluster labs are read-only. The snapshot/restore lab is **strictly limited to a disposable etcd instance or isolated training environment**. Do not expose etcd ports to the public internet. Never copy live etcd TLS private keys into shell history, chat, tickets or repositories.

```powershell
$ctx = kubectl config current-context
if ($LASTEXITCODE -ne 0 -or !$ctx) { throw "No active context" }
$ctx
# Confirm this context against the approved inventory before proceeding.
kubectl --context $ctx cluster-info
kubectl --context $ctx get nodes -o wide
kubectl --context $ctx -n kube-system get pods -o wide
kubectl --context $ctx get --raw /readyz
```

Managed EKS/AKS/GKE control-plane etcd is not generally exposed to customers. Use provider-managed recovery guarantees and metrics; do not assume host access or run etcdctl against provider infrastructure.

## 4. Lab 1 — Determine etcd ownership and topology

```powershell
kubectl --context $ctx get nodes -l node-role.kubernetes.io/control-plane -o wide
kubectl --context $ctx -n kube-system get pods -o wide
kubectl --context $ctx get nodes -L topology.kubernetes.io/zone
kubectl --context $ctx get --raw /readyz
```

**Expected:** self-managed clusters may expose static etcd Pods and control-plane Nodes; managed clusters may expose neither. Record cluster type, stacked/external etcd topology, voting members, AZ placement, backup ownership and monitoring sources. **Absence of etcd Pods in a managed cluster does not mean etcd is absent.**

## 5. Lab 2 — Inspect etcd endpoint and member health

Use Bash and matching etcd 3.6 tools on an authorized self-managed host. Check the actual manifest, certificate permissions and endpoint identity first. Start with a clean shell without inherited etcd settings. These example kubeadm paths may differ. Run each check independently and record failures.

```bash
tls=(--cacert=/etc/kubernetes/pki/etcd/ca.crt
     --cert=/etc/kubernetes/pki/etcd/healthcheck-client.crt
     --key=/etc/kubernetes/pki/etcd/healthcheck-client.key)
local_client=(etcdctl --endpoints=https://127.0.0.1:2379 "${tls[@]}" --dial-timeout=3s --command-timeout=8s)
"${local_client[@]}" member list --write-out=table
"${local_client[@]}" endpoint status --write-out=table
"${local_client[@]}" endpoint status --write-out=json
"${local_client[@]}" endpoint health
"${local_client[@]}" alarm list
```

Match member IDs to the inventory and exclude learners. Repeat status and health for each approved voter using its certificate-valid URL. Compare the leader, term and applied index over time. A member list describes configuration. A healthy endpoint can still be a follower. Compare endpoint status with the expected cluster and member IDs before relying on the result. Use the JSON header for cluster_id and member_id. Compare like representations because the table prints hexadecimal member IDs and JSON uses decimal integers. Preserve 64-bit precision when parsing these identifiers. A successful health probe indicates a working consensus path at that instant. Neither proves all voters can communicate or normal writes can proceed under quota. A TLS error may affect only this client.

### Interpret evidence

- One failed endpoint but quorum healthy: investigate host, network, TLS, disk and member state.
- No leader / quorum lost: freeze maintenance and initiate approved disaster recovery assessment.
- High leader changes: investigate latency, packet loss, CPU scheduling and disk stalls.
- NOSPACE alarm: inspect backend quota and fragmentation before a reviewed remediation.
- High applied/committed index lag: investigate member performance and network.

## 6. Lab 3 — Analyze storage, WAL and performance

On an authorized Linux etcd host, use read-only OS checks:

```bash
df -h
df -i
sudo journalctl -u etcd --since '30 minutes ago' --no-pager
sudo iostat -xz 1 3
```

**Expected:** disk usage, inode usage, service logs and I/O latency where tools/services exist. In kubeadm stacked-etcd installations, etcd may run as a static Pod rather than a systemd service; use approved container runtime or logging access instead.

### Important performance signals

| Signal | Risk | Investigation |
|---|---|---|
| WAL fsync latency | Slow durable writes | Disk IOPS/latency, noisy neighbors |
| Backend commit latency | Delayed state persistence | Disk throughput and stalls |
| Leader changes | Instability | Network, CPU, disk and timeouts |
| Proposal failures | Write availability | Quorum and member health |
| Database size/quota | NOSPACE alarms | Compaction and fragmentation |
| Network RTT | Consensus delays | Cross-AZ links and packet loss |
| CPU/memory saturation | Slow member responses | Node and container metrics |

Do not assume a low average disk latency rules out damaging p99 fsync spikes. etcd is sensitive to durable storage latency and reliable networking.

## 7. Lab 4 — Verify snapshot backup design

Use the backup owner’s approved process. For etcd 3.6, use `etcdctl snapshot save` against **one** healthy, current endpoint. A file copied from a running data directory can omit writes still in the write-ahead log. The lab below demonstrates the client workflow with synthetic data.

| Evidence | What it establishes |
|---|---|
| Source cluster ID, member, UTC recovery point, version and revision | Which state you intend to recover |
| Encrypted off-site copy and digest compared with a separately protected manifest | Whether the retrieved bytes match the trusted backup |
| `etcdutl snapshot status` | Readable metadata including database hash, revision and key count |
| `etcdutl snapshot restore` with default hash verification | Integrity check for a snapshot saved by the client. Reject mismatches and investigate provenance |
| Isolated recovery with application checks | Whether the required data can be decrypted and services can recover |

### Recovery objectives

The recovery point objective (RPO) limits acceptable data loss in time. The recovery time objective (RTO) limits acceptable service interruption. If the latest usable snapshot represents 09:48 UTC and service fails at 10:00, the potential loss window is 12 minutes. Service accepted at 10:37 means 37 minutes of downtime. Against a 15-minute RPO and 30-minute RTO, the recovery point passes and recovery time misses by seven minutes. Include retrieval, key access and reconciliation in the clock. Alert on the age of the latest usable copy and rehearse regularly.

## 8. Lab 5 — Prove the recovery point

Use a fresh, single-user disposable Linux VM with no cluster credentials, no other etcd processes, free ports 12379–12380 and 22379–22380, Bash, GNU core utilities and matching 3.6.x releases of etcd, etcdctl and etcdutl. Verify versions before starting. Run this only in a fresh training VM. Check all four ports are unused and prevent other processes from starting on them during the exercise. Neither endpoint health nor the empty-keyspace check proves process ownership. Confirm exclusive use before starting. Plain HTTP is limited to this isolated loopback exercise. Save the block as `rehearse.sh` and run `env -i PATH="$PATH" bash rehearse.sh` with a trusted PATH.

Predict which value will survive. The script writes a second value after the snapshot and verifies that the live store changed before stopping it.

```bash
set -euo pipefail
if compgen -e | grep -E '^ETCD(CTL|UTL)?_' >/dev/null; then
  echo 'Remove inherited etcd settings and restart in a clean training shell' >&2
  exit 1
fi
umask 077
lab=$(mktemp -d /tmp/ch052.XXXXXXXX)
echo "Lab directory $lab"
pid=
stop_member() {
  if [[ -n $pid ]]; then
    kill -TERM "$pid" || return 1
    local rc=0
    wait "$pid" || rc=$?
    pid=
    [[ $rc == 0 || $rc == 143 ]] || return 1
  fi
}
trap stop_member EXIT

start_member() {
  local name=$1 peer=http://127.0.0.1:$3
  local url=http://127.0.0.1:$2
  client=(etcdctl --endpoints="$url" --dial-timeout=1s --command-timeout=3s)
  etcd --name "$name" --data-dir "$lab/$name" \
    --listen-client-urls "$url" --advertise-client-urls "$url" \
    --listen-peer-urls "$peer" --initial-advertise-peer-urls "$peer" \
    --initial-cluster "$name=$peer" >"$lab/$name.log" 2>&1 &
  pid=$!
  for ((i=0; i<15; i++)); do
    kill -0 "$pid" || return 1
    if "${client[@]}" endpoint health >/dev/null 2>&1; then
      kill -0 "$pid" && return 0
      return 1
    fi
    sleep 1
  done
  echo "Readiness failed. Inspect $lab/$name.log" >&2
  return 1
}
key=/training/ch052
expect_value() {
  local observed
  observed=$("${client[@]}" get "$key" --print-value-only)
  [[ $observed == "$1" ]] || { echo "Expected $1, got $observed" >&2; return 1; }
}

start_member live 12379 12380
# A fresh member must have no application keys, including empty-valued keys.
key_bytes=$("${client[@]}" get "" --prefix --keys-only --limit=1 | wc -c)
if (( key_bytes != 0 )); then
  echo "Unexpected data. Stop and verify the isolated lab." >&2
  exit 1
fi
"${client[@]}" put "$key" before
expect_value before
"${client[@]}" snapshot save "$lab/snapshot.db"
etcdutl snapshot status "$lab/snapshot.db" --write-out=table
"${client[@]}" put "$key" after
expect_value after
stop_member

etcdutl snapshot restore "$lab/snapshot.db" --name restored \
  --data-dir "$lab/restored" \
  --initial-cluster restored=http://127.0.0.1:22380 \
  --initial-advertise-peer-urls http://127.0.0.1:22380
start_member restored 22379 22380
expect_value before
# The restored key has the older value. A new write must also commit.
"${client[@]}" put "$key" recovered
expect_value recovered
stop_member
echo "PASS restored before and excluded after"
```

A pass demonstrates point-in-time rollback for one synthetic key and a successful subsequent write to the restored member. A failed check stops the script. Inspect the logs and process state before retrying in a fresh VM. This exercise has no Kubernetes watchers, TLS, multiple voters or application data. Section 13 covers the additional controls for Kubernetes.

## 9. Lab 6 — Compaction, defragmentation and quota tabletop

**No mutation is executed in this lab.**

### Key distinctions

- **Compaction:** removes obsolete historical revisions, subject to etcd retention semantics.
- **Defragmentation:** reclaims physical backend space after compaction; can temporarily block member operations and requires careful sequencing.
- **NOSPACE alarm:** prevents normal writes; remediation requires identifying backend size, compaction/defrag needs and safe alarm disarm procedure.
- **Snapshot:** captures etcd data at a point in time; does not replace ongoing quorum health.

Compare total backend bytes with bytes in use. A large difference suggests reusable space. If live data dominates, defragmentation alone offers little relief. Compaction affects history across the cluster. Defragmentation blocks reads and writes on the member being serviced. A quota error can accompany a committed operation, so verify the outcome before retrying.

### Decision exercise

A three-member etcd cluster has quorum but one member is slow and the backend is near quota. Document the safe sequence: confirm backup, capture alarms and metrics, inspect disk latency, assess compaction state, perform approved per-member maintenance without losing quorum, validate health between members, and clear alarms only after resolving the underlying condition. Never defragment all members concurrently during a production incident.

## 10. Lab 7 — Quorum-loss incident simulation tabletop

**Scenario:** one of three etcd members is down. A second member shows severe fsync latency and is about to be rebooted for patching. A team member suggests removing the failed member and immediately restoring a snapshot.

### Required response

1. Freeze patching and any action that could remove another voter.
2. Verify the two surviving voters can still elect/maintain a leader and commit proposals.
3. Determine whether the unhealthy member has disk, network, CPU or TLS issues.
4. Preserve logs, member IDs, cluster IDs, leader/term and backup metadata.
5. Recover the failed member using the **quorum-preserving** member replacement procedure if required.
6. Do not use snapshot restore when quorum is healthy and normal member recovery is possible.
7. If the original majority cannot be recovered safely, invoke the reviewed disaster-recovery procedure with RPO/RTO approval and verified snapshots.
8. Validate API server state, workloads, certificates, controllers and reconciliation after recovery.

**Expected:** a decision record that differentiates a degraded but quorate cluster from a lost-quorum disaster. Never force new cluster formation from stale data without explicit recovery authorization.

## 11. Member recovery versus disaster recovery

| Condition | Preferred approach | Key guardrail |
|---|---|---|
| One voter down, quorum healthy | Repair or replace member | Keep majority online |
| Slow voter, quorum healthy | Diagnose I/O/network | Do not restart another voter |
| Leader changes but majority available | Stabilize infrastructure | Avoid disruptive member churn |
| Temporary loss of quorum | Restore network or original voters | Membership changes also require quorum |
| Permanent majority loss | Approved disaster recovery | Fence old members and assess data loss |
| Corrupt member data, quorum healthy | Replace damaged member | Never copy arbitrary peer data directories |
| All data lost | Rebuild from trusted backup | RPO/RTO and external reconciliation |

With two responsive voters out of three, adding a fourth voter immediately raises quorum to three. The change may be rejected by strict reconfiguration checks. Keep those checks enabled. If a failed voter is permanently gone, confirm its ID and fence it. Under the approved replacement procedure remove that failed voter while quorum exists. Both remaining voters are now essential. Add the replacement as a learner where supported, start it against the existing cluster, verify catch-up, then promote it. Verify membership and health after each change. Stop if the surviving majority becomes unstable.

**Do not equate an etcd member replacement with a snapshot restore.** Member replacement uses surviving cluster state when quorum remains; disaster recovery may reset membership and restore historical state.

## 12. Monitoring and alert design

| Signal | Purpose |
|---|---|
| etcd server has leader | Detect missing consensus leader |
| etcd leader changes | Detect election instability |
| etcd WAL fsync duration | Detect durable I/O bottleneck |
| etcd backend commit duration | Detect persistence delays |
| etcd DB total size / quota | Predict NOSPACE risk |
| etcd proposal failures | Detect write failures |
| Peer RTT and network errors | Diagnose partitions/latency |
| Snapshot age and restore-test age | Measure recoverability |
| API server write latency/errors | Detect user-visible control-plane impact |

Metric names and availability vary by etcd/Kubernetes/provider version. Use documented metrics for the deployed release and tune thresholds against measured baseline and SLOs.

## 13. Production incident runbook

### Detect and scope

1. Confirm API error rates, etcd leader/health, disk latency and member status.
2. Identify voting member count, healthy voters, current leader and zone topology.
3. Determine whether quorum is preserved; freeze planned maintenance if uncertain.

### Contain

1. Protect surviving voting members and block concurrent restarts.
2. Capture diagnostics and snapshot inventory without exposing credentials.
3. Escalate storage/network infrastructure if fsync/RTT indicates a shared failure.

### Recover with quorum

1. Repair infrastructure or replace the failed member through a reviewed version-specific procedure.
2. Validate membership, leader stability, proposal commits and API server health.
3. Confirm control-plane reconciliation and application health.

### Recover after quorum loss

First distinguish a client failure or temporary partition from permanent loss. Restore connectivity or restart recoverable original members with intact state under the incident procedure. If a majority returns, verify election and progress and resume the quorum-preserving path. If a majority cannot be recovered safely, follow these steps.

1. Obtain incident approval for the recovery point and expected data loss. Validate backup identity, integrity, version compatibility, certificates and decryption material.
2. Stop all API server instances and prevent automatic restart. Fence the old cluster from clients and peers. Preserve original data for investigation.
3. Plan the restore and revision settings in step 4 together. Restore each intended member into a fresh directory from the same snapshot. Use a consistent new cluster token and peer map with distinct names and matching peer URLs. Restore creates a new logical cluster with new identities.
4. During restore, plan for Kubernetes watches. A controller may have cached state newer than the snapshot. Use the etcd 3.6 restore options `--bump-revision` and `--mark-compacted` consistently across members. Choose a bump that takes the restored revision beyond any previously observed revision, allowing for peak revision growth, snapshot age and uncertainty. Marking the range compacted forces stale watchers to relist. A bump cannot recover missing writes.
5. Verify new membership, consensus, alarms and TLS before restarting API servers with the correct endpoints. Check readiness, decryption and an approved canary write. Follow the platform restart plan for controllers, schedulers and kubelets.
6. Compare desired state with actual cloud resources and volume contents. Check controller convergence, application consistency and service objectives before reopening traffic. Escalate unexpected drift or decryption failures.

### Close

Document incident timeline, member IDs, quorum state, backup timestamp, possible data loss, recovered API SLIs and corrective actions.

## 14. Troubleshooting matrix

| Symptom | Candidate cause | Safe next check |
|---|---|---|
| No leader | Quorum/network partition | Member and peer reachability |
| Frequent elections | Disk/network stalls | WAL fsync, RTT, CPU |
| API writes slow | etcd backend latency | Commit duration, disk |
| NOSPACE alarm | Backend quota | DB size, compaction state |
| TLS handshake failure | Cert expiry/SAN/CA | Public cert metadata and trust |
| Snapshot save fails | Disk/access/connectivity | Filesystem, endpoint, permissions |
| Restore starts but API broken | Revision/config mismatch | Restore runbook and API logs |
| Member health fails | Host/network/etcd process | Host logs and peer metrics |

## 15. Cleanup

Confirm both lab processes have exited and retain only sanitized evidence. Destroy the disposable VM through its training environment. Never remove production data directories or PKI as part of this exercise.

## 16. Acceptance checklist

- [ ] etcd ownership and topology identified.
- [ ] Voting quorum calculated correctly.
- [ ] Member health, leader and alarms interpreted.
- [ ] WAL fsync, backend commit and network signals assessed.
- [ ] Snapshot confidentiality, retention and restore requirements documented.
- [ ] Disposable snapshot restore rehearsed without touching production.
- [ ] Compaction, defrag and NOSPACE operations distinguished.
- [ ] Member recovery and lost-quorum disaster recovery distinguished.
- [ ] Incident runbook, RPO/RTO and monitoring ownership recorded.
- [ ] Runtime validation and independent technical review completed before marking Lab Validated.

**Status:** Draft — full runtime validation and independent technical review pending.

## 17. References

- [Operating etcd Clusters for Kubernetes](https://kubernetes.io/docs/tasks/administer-cluster/configure-upgrade-etcd/)
- [Kubernetes HA Topology](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/ha-topology/)
- [etcd 3.6 — Disaster recovery](https://etcd.io/docs/v3.6/op-guide/recovery/)
- [etcd 3.6 — Maintenance and quotas](https://etcd.io/docs/v3.6/op-guide/maintenance/)
- [etcd 3.6 — Runtime reconfiguration](https://etcd.io/docs/v3.6/op-guide/runtime-configuration/)
- [etcd 3.6 — Failure modes](https://etcd.io/docs/v3.6/op-guide/failures/)
- [etcd 3.6 — Metrics](https://etcd.io/docs/v3.6/metrics/)

---

[← Previous · 051](051-high-availability-control-plane-design.md) · [Chapter index](../README.md) · [Next · Chapter 053 — PodDisruptionBudgets and Graceful Shutdown →](053-poddisruptionbudgets-and-graceful-shutdown.md)
