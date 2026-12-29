# Chapter 072 — etcd Backup and Restore

**Track:** Kubernetes Administration · **Part 15 — Backup, Disaster Recovery and Business Continuity**  
**Status:** Draft — documentation reviewed, full runtime validation and independent review pending  
**Audience:** Kubernetes administrators, SRE, DBRE, platform and security engineers  
**Prerequisites:** Chapter 071; understanding of control-plane architecture, kubeadm, TLS and storage; Windows PowerShell for kubectl, Linux Bash and GNU coreutils for etcd, approved isolated self-managed Kubernetes recovery lab

## 1. Production incident scenario

A self-managed Kubernetes cluster loses etcd quorum after a storage failure. The API server cannot reliably process writes, controllers stop reconciling, and operators must determine whether the original majority can be recovered. If quorum is permanently lost, restore verified Kubernetes state into a **new logical etcd cluster**. A restore replaces etcd member and cluster IDs. The snapshot still carries Kubernetes object identities and references to external resources, so an isolated clone could affect live systems if given production access.

**Mission:** inventory etcd topology, take a consistent authenticated snapshot, verify snapshot integrity, rehearse an isolated restore, validate Kubernetes API recovery, and compare measured data exposure and recovery time with approved objectives.

**Scope.** Sections 4–9 cover inventory and backup while the source lab is healthy. Sections 10–12 use a separate offline recovery VM to reconstruct member files. Section 13 requires a separately bootstrapped recovery control plane. Use synthetic training data throughout. These examples target etcd 3.6.x with matching tools. Verify the exact version supported by your Kubernetes distribution before the drill.

**Managed-cluster boundary:** Amazon EKS and Azure AKS operate their managed control-plane etcd. Customers generally cannot run `etcdctl snapshot save` against that managed etcd or directly restore it. Use provider-supported cluster recovery, GitOps/IaC, workload/PVC backups and service-specific data recovery instead. This chapter's direct etcd procedures apply to authorized self-managed clusters.

### Learning objectives

1. Explain etcd's role as Kubernetes' consistent control-plane key-value store.
2. Distinguish etcd quorum, replication, snapshots, WAL and disaster recovery.
3. Locate etcd endpoints, TLS certificates and data directories in self-managed deployments.
4. Capture and verify snapshots using compatible `etcdctl` and `etcdutl` tooling.
5. Plan a **new logical cluster** restore rather than mixing restored and live members.
6. Understand revision bump and compaction marking for Kubernetes watch clients.
7. Validate API availability, controllers, node readiness and application dependencies.
8. Implement secure off-host storage, retention, encryption and restore drills.

## 2. What the snapshot contains

etcd stores Kubernetes API state, including Deployments, StatefulSets, Secrets, ConfigMaps, RBAC, CRDs and cluster metadata. A snapshot preserves the key-value state at a particular revision.

Objects such as PersistentVolumeClaims and VolumeSnapshots can be present even when their backing data is gone. Protect these dependencies separately.

- Persistent volume contents and storage-provider snapshots.
- Container images and external registries.
- Cloud load balancers, IAM, VPC/VNet or DNS configuration.
- External database content and Kafka messages.
- Local node files, container runtime state or kubelet configuration.
- Encryption-at-rest keys that may be needed to decrypt stored Kubernetes Secrets.

A Kubernetes API resource snapshot is also not equivalent to an application-consistent database backup. Use the layered approach from Chapter 071.

## 3. etcd topology, quorum and recovery decisions

In a stacked kubeadm deployment, a control-plane host typically runs one API server and one local etcd member. External etcd runs on separate hosts. Count voting members in the actual membership list. Learners do not vote. Neither API server count nor the number of reachable hosts determines the configured majority.

| Voting members | Required votes | Simultaneous voter failures tolerated |
|---:|---:|---:|
| 1 | 1 | 0 |
| 3 | 2 | 1 |
| 4 | 3 | 1 |
| 5 | 3 | 2 |

Quorum is floor(n / 2) + 1. A replicated write-ahead log (WAL) supports recovery of a member’s local state. Replication also propagates accidental deletions. A separately retained snapshot provides an earlier recovery point. The Raft log index tracks consensus progress. The key-value revision tracks changes to the store. Neither number is a wall-clock timestamp.

### Decision tree

| Condition | Preferred approach |
|---|---|
| One member failed; quorum healthy | Replace/repair the failed member using documented member-replacement procedure |
| Temporary connectivity issue | Diagnose network/TLS and restore quorum without overwriting data |
| Quorum irrecoverably lost | Approved disaster-recovery procedure from verified snapshot |
| Snapshot integrity unknown | Verify before any restore attempt |
| Managed EKS/AKS control plane | Provider-supported recovery; no direct etcd manipulation |
| External etcd topology | Follow external-etcd ownership, certificates and membership plan |

**Never use snapshot restore as the first response to an ordinary unhealthy member.** It can discard newer state and require a coordinated control-plane recovery.

## 4. Lab 1 — Establish authority and topology (read-only)

From the administrator workstation, identify the source lab. If the API is unavailable during an incident, continue through approved host access and independent inventory. A failed readiness check alone cannot diagnose quorum loss.

```powershell
kubectl config get-contexts
$sourceLab = Read-Host 'Approved self-managed source lab context'
if ([string]::IsNullOrWhiteSpace($sourceLab)) { throw 'Source context required' }
[DateTime]::UtcNow.ToString('o')
kubectl --context $sourceLab cluster-info
if ($LASTEXITCODE -ne 0) { throw 'Verify API access and context' }
kubectl --context $sourceLab get nodes -o wide
kubectl --context $sourceLab -n kube-system get pods -o wide
kubectl --context $sourceLab get '--raw=/readyz?verbose'
```

On an authorized Linux host for **stacked kubeadm only**, inspect selected configuration paths. Keep credentials and manifest contents out of tickets.

```bash
sudo grep -E -- '--(name|data-dir|listen-client-urls|advertise-client-urls|initial-advertise-peer-urls|initial-cluster|cert-file|key-file|trusted-ca-file|peer-trusted-ca-file|client-cert-auth|peer-client-cert-auth)(=|[[:space:]]*$)' /etc/kubernetes/manifests/etcd.yaml
sudo grep -E -- '--(etcd-servers|etcd-cafile|etcd-certfile|etcd-keyfile|encryption-provider-config)=' /etc/kubernetes/manifests/kube-apiserver.yaml
```

Check `--client-cert-auth` for incoming client connections and `--peer-client-cert-auth` for member connections. Match each to its own trusted CA setting. This filter assumes one unquoted flag per line. If output is missing or ambiguous, inspect the effective configuration locally before relying on mutual TLS.

Trace volume mounts to host paths. Distinguish client URLs (typically 2379) from member peer URLs (typically 2380). A serving certificate is not the operator's client credential. Verify the running membership separately from bootstrap flags.

## 5. Lab 2 — Verify etcd health and membership

Use one dedicated Bash session for sections 5–8. Start with no inherited `ETCDCTL_*` options. Explicit flags and matching environment settings can conflict. Use approved client credentials with the required permissions. The sample assumes the local client listener certificate covers 127.0.0.1. Replace paths and endpoint values with the actual lab inventory. Never disable TLS verification to make a check pass.

```bash
set -euo pipefail
umask 077
if compgen -A variable ETCDCTL_ >/dev/null; then
  echo 'Start a clean lab shell without ETCDCTL_ overrides' >&2
  exit 1
fi
source_endpoint=https://127.0.0.1:2379
all_endpoints=https://lab-a.example.test:2379,https://lab-b.example.test:2379,https://lab-c.example.test:2379
tls=(--cacert=/etc/kubernetes/pki/etcd/ca.crt
     --cert=/etc/kubernetes/pki/etcd/healthcheck-client.crt
     --key=/etc/kubernetes/pki/etcd/healthcheck-client.key)
etcdctl "${tls[@]}" --endpoints="$source_endpoint" member list -w table
etcdctl "${tls[@]}" --endpoints="$all_endpoints" endpoint status -w table
etcdctl "${tls[@]}" --endpoints="$all_endpoints" endpoint status -w json
etcdctl "${tls[@]}" --endpoints="$all_endpoints" endpoint health
etcdctl "${tls[@]}" --endpoints="$source_endpoint" alarm list
```

Record each header cluster ID from JSON with a parser preserving unsigned 64-bit integers. Compare advertised URLs and member IDs with the approved inventory. Record the leader, voting status, version, term, applied index, database size and any alarms. Investigate lag and unexpected members. A client unable to reach an endpoint may have a routing or TLS issue even when peers can communicate. Stop the routine backup walkthrough on a failed check or unresolved alarm. Membership changes require quorum. Do not try to remove failed voters to repair a lost majority.

## 6. Lab 3 — Prepare backup safety controls

Before snapshotting:

1. Verify sufficient free space for the snapshot and temporary files.
2. Confirm a dedicated backup destination **outside the etcd data directory**.
3. Ensure encryption, permissions and off-host transfer.
4. Confirm snapshot cadence meets RPO.
5. Identify Kubernetes encryption-at-rest configuration and protected key recovery.
6. Confirm tool version compatibility with the etcd server.
7. Record UTC timestamp, cluster identity, member endpoint and backup owner.

The example assumes an operator-owned private directory on an encrypted filesystem at `$HOME/etcd-lab-backups`, already provisioned with mode 0700. Confirm that it is outside every member data directory. Use the same authorized account throughout. Adapt the data path below to the actual host mount.

```bash
backup_root="$HOME/etcd-lab-backups"
[[ -d "$backup_root" && ! -L "$backup_root" && -O "$backup_root" && -w "$backup_root" &&
   "$(stat -c %a "$backup_root")" == 700 ]] || { echo 'Check private backup directory' >&2; exit 1; }
etcdctl version
etcdutl version
df -h /var/lib/etcd "$backup_root"
date -u +%Y-%m-%dT%H:%M:%SZ
```

Review versions, space and the backup destination before continuing. Prefer matching patch versions for this exercise. Use `etcdctl` for the live snapshot API and `etcdutl` for offline inspection and restoration.

## 7. Lab 4 — Capture a consistent etcd snapshot

Choose **one** healthy, up-to-date member from the verified cluster. This call reads the keyspace and consumes server, network and disk resources. Schedule it accordingly. Avoid copying a running member's backend file because entries may still reside only in its WAL.

```bash
capture_dir=$(mktemp -d "$backup_root/capture.XXXXXXXX")
snapshot="$capture_dir/snapshot.db"
date -u +%Y-%m-%dT%H:%M:%SZ
etcdctl "${tls[@]}" --endpoints="$source_endpoint" snapshot save "$snapshot"
test -s "$snapshot"
chmod 0600 "$snapshot"
date -u +%Y-%m-%dT%H:%M:%SZ
printf 'Capture directory: %s\n' "$capture_dir"
```

A new directory avoids overwriting an earlier backup. Record both timestamps and the member ID. Completion time alone cannot prove which API writes are included. On failure quarantine partial files and start again in a new directory.

## 8. Lab 5 — Verify snapshot metadata and recoverability

```bash
etcdutl snapshot status "$snapshot" -w table
sha256sum "$snapshot"
stat -c '%s bytes' "$snapshot"
```

Record the status hash, key-value revision, key count and size. Store the file SHA-256 digest in a separately protected evidence record linked to the immutable backup version. Compare it with the downloaded file in section 11. The status hash and file digest serve different purposes. During restoration, `etcdutl` also checks the embedded integrity hash from `snapshot save`. Keep that check enabled. None of these checks demonstrates API or application recovery.

### Evidence worksheet

```text
Source cluster ID and member ID:
Snapshot ID/path:
Cluster/environment:
Captured UTC:
etcd server version:
etcdutl version:
Snapshot revision:
Total keys:
Snapshot size:
SHA-256:
Off-host copy:
Encryption/key reference:
Last successful restore drill:
```

**Expected:** snapshot status is readable and checksum is recorded. Do not call a snapshot validated until an isolated restore succeeds.

## 9. Lab 6 — Transfer and protect the backup

A local snapshot on the failed control-plane host may be lost during the incident. Transfer through an approved encrypted channel to protected object storage or backup infrastructure.

### Required controls

- Encrypt in transit and at rest.
- Use dedicated backup writer and separate restore reader permissions.
- Restrict deletion and enforce retention/immutability where available.
- Maintain cross-zone or cross-region copies according to the disaster scenario.
- Protect encryption keys independently from the cluster.
- Verify uploaded object size/hash and restore accessibility.
- Audit access, failed backups and unusual deletions.

**Never include plaintext Secrets, credentials, etcd certificates or snapshot content in a public repository.** An etcd snapshot can contain sensitive Kubernetes Secret data, even when the cluster uses encryption-at-rest mechanisms.

## 10. Lab 7 — Design an isolated restore plan

**High-risk boundary:** restore into a new, isolated data directory and an approved **nonproduction** recovery control plane. Never point a restored member at a live cluster's data directory or reuse live cluster membership without a coordinated disaster-recovery plan.

### Preflight

```text
Recovery cluster ID:
Source snapshot revision:
New etcd member names:
New peer URLs:
New client URLs:
New data directories:
Kubernetes version:
etcd version:
API server configuration:
Encryption-at-rest keys:
Expected RPO/RTO:
Rollback strategy:
Network isolation:
Approver:
```

Keep the recovery VM off production networks. Deny production credentials, cloud metadata access, live storage attachment, public ingress and outbound integrations. Restored controllers may try to reconcile cloud assets, consume messages or publish DNS. Keep them stopped until safe test equivalents exist. Record the source identity separately from the new cluster ID observed after startup.

For a multi-member restoration use the same verified snapshot, membership map, revision settings and new cluster token on every restored member. Each member needs its own name, advertised peer URL, certificates and fresh directory. Do not copy one restored directory to the other hosts. Do not force a new cluster from a member that might still see old peers.

## 11. Lab 8 — Restore member files on a disposable VM

**Offline exercise only.** Use a dedicated Linux VM with Python 3 and no running etcd, kubelet or API server. Bring in only a synthetic lab snapshot using the approved transfer process. Place it at `$HOME/etcd-lab-input/snapshot.db` inside a private encrypted workspace. Use an operator-owned input directory with mode 0700, a regular snapshot file with mode 0600 and no concurrent writers. The digest check cannot lock a path against replacement. Retrieve the expected lowercase SHA-256 from the independent record in section 8. Read section 12 before accepting the example bump.

```bash
set -euo pipefail
umask 077
input_dir="$HOME/etcd-lab-input"
[[ -d "$input_dir" && ! -L "$input_dir" && -O "$input_dir" && "$(stat -c %a "$input_dir")" == 700 ]] ||
  { echo 'Use a private, operator-owned input directory' >&2; exit 1; }
input="$input_dir/snapshot.db"
[[ -f "$input" && -s "$input" && ! -L "$input" && -O "$input" && "$(stat -c %a "$input")" == 600 ]] || { echo 'Check lab input' >&2; exit 1; }
read -r -p 'Expected SHA-256 from trusted inventory: ' expected
[[ "$expected" =~ ^[0-9a-f]{64}$ ]] || { echo 'Invalid digest format' >&2; exit 1; }
actual=$(sha256sum "$input")
[[ "${actual%% *}" == "$expected" ]] || { echo 'Digest mismatch' >&2; exit 1; }
etcdutl version
etcdutl snapshot status "$input" -w table
etcdutl snapshot restore --help
```

Stop if version, snapshot ID, revision or expected markers differ from the drill plan, or if the tool lacks either revision flag. Continue in the same VM shell. The HTTPS peer URL is metadata for this offline example. No listener starts. A subsequent TLS-enabled lab would require matching peer certificates and configuration.

```bash
work=$(mktemp -d "$HOME/ch072-restore.XXXXXXXX")
peer=https://127.0.0.1:32380
bump=3600000
[[ -f "$input" && -s "$input" && ! -L "$input" && -O "$input" && "$(stat -c %a "$input")" == 600 ]] || { echo 'Recheck lab input' >&2; exit 1; }
verified=$(sha256sum "$input")
[[ -n ${expected:-} && "${verified%% *}" == "$expected" ]] || { echo 'Input changed' >&2; exit 1; }
etcdutl snapshot status "$input" -w json > "$work/source.json"
etcdutl snapshot restore "$input" \
  --name recovery-1 \
  --data-dir "$work/member-1" \
  --initial-cluster "recovery-1=$peer" \
  --initial-advertise-peer-urls "$peer" \
  --initial-cluster-token "ch072-${work##*/}" \
  --bump-revision "$bump" \
  --mark-compacted
test -s "$work/member-1/member/snap/db"
etcdutl snapshot status "$work/member-1/member/snap/db" -w json > "$work/restored.json"
python3 - "$work/source.json" "$work/restored.json" "$bump" <<'PYTHON'
import json, sys

def revision(path):
    with open(path, encoding="utf-8") as stream:
        value = json.load(stream)["revision"]
    if type(value) is not int or value < 0:
        raise ValueError("Unexpected snapshot revision")
    return value

before, after = map(revision, sys.argv[1:3])
if after != before + int(sys.argv[3]):
    raise SystemExit("Restored revision differs from the expected increment")
print("Source revision", before, "restored revision", after)
PYTHON
printf 'Offline member directory: %s\n' "$work/member-1"
```

Record the exit status and location. If the restore fails, preserve diagnostic output and retry only after investigating, with a fresh workspace. This step demonstrates reconstruction of a single member's files. It cannot establish quorum health, high availability, decryption or Kubernetes readiness.

## 12. Lab 9 — Kubernetes revision and watch safety

An informer can retain a cached object and a watch position newer than the snapshot. If the restored store starts behind that position, the controller can continue acting on stale information. A revision bump moves the revision forward. Marking it compacted makes requests for old watch history fail so clients can relist current objects and resume watching.

### Size the increment

Suppose a snapshot has revision 8,000,000. The interval from capture until the old cluster is fenced is at most two hours. The drill assumes a conservative upper bound of 250 **revision increments** per second, including bursts.

| Calculation | Result |
|---|---:|
| Possible advance, 7200 × 250 | 1,800,000 |
| Highest estimated previous revision | 9,800,000 |
| Example increment with a 2× margin | 3,600,000 |
| Restored revision before further writes | 11,600,000 |

Compare the offline database revision reported in section 11 with the source snapshot revision plus the selected bump. File inspection alone cannot establish watch recovery. The flag takes an increment, not the final revision. Compare the proposed result with the highest previously observed revision and any uncertainty in the estimate. If the assumptions fail, stop and recompute. Do not substitute Raft indexes for revisions. The bump cannot restore any lost objects. Compare independent audit and deployment records with the restored state before resuming automation.

## 13. Lab 10 — Validate control-plane and workload recovery

Complete this only under an approved, distribution-specific startup plan. Section 11 alone leaves no running endpoint. Use the recovery topology's new paths, peer and client URLs, TLS trust, file ownership and service configuration. In a stacked kubeadm topology verify the host volume mapping as well as the container data path.

1. Keep API servers and controllers stopped while restoring the target. Start the restored etcd members. Repeat the membership, alarm and endpoint checks from section 5 using **recovery-only** endpoints and credentials. Verify a new cluster ID using endpoint status JSON and confirm expected membership and leadership.
2. Restore access to the required encryption configuration and historical keys or test KMS. Point recovery API servers only at the restored client endpoints. Verify access to an encrypted synthetic canary without printing its value.
3. Confirm the recovery context's API URL and trust anchor independently. A different context name alone cannot prove isolation. Use a dedicated recovery kubeconfig with no source credentials.

```powershell
$recovery = Read-Host 'Isolated recovery context'
if ([string]::IsNullOrWhiteSpace($recovery) -or $recovery -eq $sourceLab) { throw 'Verify recovery context' }
kubectl --context $recovery config view --minify -o 'jsonpath={.clusters[0].cluster.server}'
if ($LASTEXITCODE -ne 0) { throw 'Check target kubeconfig' }
```

After matching the displayed endpoint to the approved target, check readiness. Bring up controllers, schedulers, recovery nodes and operators in the approved sequence. Keep external writers and GitOps paused. Verify that controllers relist and converge on restored objects.

```powershell
kubectl --context $recovery get '--raw=/readyz?verbose'
if ($LASTEXITCODE -ne 0) { throw 'Check API server and etcd readiness' }
kubectl --context $recovery get nodes -o wide
kubectl --context $recovery get namespaces
kubectl --context $recovery get crds
kubectl --context $recovery get 'deployments,statefulsets,daemonsets' -A
kubectl --context $recovery get pvc -A
kubectl --context $recovery get events -A '--sort-by=.metadata.creationTimestamp'
```

### Acceptance gates

| Gate | Evidence |
|---|---|
| Recovery point | A synthetic ConfigMap recorded before capture exists with the expected UID. A second marker created only after snapshot completion is absent before reconciliation. |
| API and access | Readiness passes, the test identity can perform an allowed action and an unauthorized action is denied. |
| Controller freshness | A disposable workload created by the drill owner reconciles to fresh Ready Pods on recovery nodes. Old Node and Pod records alone are insufficient. |
| Storage and applications | Verify isolated backing volumes, known database records, queue boundaries and representative transactions through a private endpoint. |
| Service recovery | Record service indicators over the agreed window and compare with approved objectives. |

If only the file restore ran, mark all live gates untested. Keep customer traffic out of the training environment.

## 14. Lab 11 — RPO/RTO measurement

Assume a verified Kubernetes state marker at 09:50 UTC, incident at 10:00 UTC, API recovery at 10:35 UTC and customer service recovery at 11:10 UTC.

```text
Potential etcd state loss = 10 minutes
API control-plane recovery = 35 minutes
Customer-facing service recovery = 70 minutes
```

For a 15-minute control-plane recovery point objective and a 60-minute service recovery time objective, the marker gap meets its target. The service misses its target by 10 minutes. API readiness precedes service recovery by 35 minutes. Recoverability of database transactions remains a separate measurement. Use UTC timestamps and evidence from [Chapter 071](071-kubernetes-backup-strategy-and-rpo-rto.md).

### Measurement worksheet

```text
Incident timestamp:
Last verified recoverable snapshot:
Snapshot revision:
etcd restore started:
etcd quorum healthy:
API server ready:
Controllers healthy:
Application ready:
Customer traffic restored:
Measured etcd state loss:
Elapsed time to customer service recovery:
Exceptions and data divergence:
```

## 15. Lab 12 — Incident tabletop: quorum lost and stale snapshot

**Scenario:** a three-member etcd cluster loses two members. A snapshot from 45 minutes earlier is verified. One API server still has cached objects, and an automation controller is attempting to reconcile resources against the unavailable API. The approved control-plane RPO is 15 minutes.

### Tasks

1. Confirm quorum loss and exclude a transient network partition.
2. Determine whether member recovery is possible without snapshot restore.
3. Calculate whether the latest verified snapshot satisfies RPO.
4. Escalate the 30-minute RPO gap to the incident commander and business owner.
5. Protect encryption keys and off-host snapshot copy.
6. Plan isolated restoration with revision/watch safeguards.
7. Freeze conflicting automation until recovery sequencing is approved.
8. Validate API state, workloads, PVCs and external data dependencies.
9. Record customer impact, measured RTO and residual data loss.
10. Produce preventive actions for snapshot frequency and restore drills.

### Worked decision

One of three voters cannot commit changes alone. Preserve the surviving data and investigate whether a second original voter can safely return. Cached API responses cannot establish a newer durable recovery point. If the only verified point is 45 minutes old, it exceeds the target by 30 minutes. Escalate before accepting rollback. Record the missing or uncertain changes and reconcile external state before restarting writers.

## 16. Troubleshooting matrix

| Symptom | Likely cause | Investigation |
|---|---|---|
| `snapshot save` connection refused | Wrong endpoint, etcd down | Manifest, listener, network |
| TLS handshake/auth failure | Wrong cert/key/CA or SAN | TLS paths and certificate validity |
| `snapshot status` fails | Corrupt/incompatible file | Hash, file copy, tool version |
| Restore fails on existing directory | Data directory already populated | Use clean isolated target |
| Recovered member cannot form cluster | Peer URLs/membership mismatch | Initial cluster configuration |
| etcd healthy but API down | API server TLS/config or encryption | API logs and manifests |
| Controllers behave inconsistently | Stale revision/watch state | Revision bump/compaction review |
| Secrets unreadable | Missing encryption provider key | Protected key recovery |
| Pods Running but application broken | Missing PVC/external dependency | Data and dependency validation |
| Backup job succeeded but no restore | Untested procedure | Isolated recovery drill |

## 17. Production runbook

### Detect and classify

1. Record customer impact and incident timeline.
2. Inspect API readiness and etcd member health.
3. Confirm network/TLS/storage conditions and quorum.
4. Determine repair versus disaster-recovery decision.
5. Assign incident commander, etcd operator and security owner.

### Recover (approved self-managed clusters only)

1. Preserve evidence and stop destructive/competing automation.
2. Verify backup integrity, timestamp and encryption keys.
3. Calculate RPO gap and obtain business approval if exceeded.
4. For a real replacement, stop all API server instances using the affected datastore and ensure they stay stopped, including static Pods supervised by kubelet. Fence old members and clients. Preserve the original data directories. Keep a separate drill independent of the source cluster.
5. Restore with appropriate revision/watch safeguards.
6. Verify restored quorum before starting API servers. Confirm endpoints, encryption access and readiness before restarting dependent components.
7. Validate API, controllers, workloads, data dependencies and SLIs.
8. Obtain cutover approval and document measured gaps and elapsed time. If validation fails, keep the target isolated. Once new writes begin, reconcile them before considering failback. Never switch between divergent clusters as a routine rollback.

### Prevent

- Scheduled encrypted snapshots and off-host copies.
- Restore drills at defined cadence.
- Quorum, disk, WAL, TLS and backup-age monitoring.
- Version-controlled runbooks and key recovery tests.
- Periodic review of failure-domain separation and RPO requirements.

## 18. Security and operational safeguards

- Restrict etcd client certificates to authorized operators.
- Protect snapshot files as sensitive cluster data.
- Do not copy `/etc/kubernetes/pki` to unsecured locations.
- Keep backup deletion privileges separate from backup creation.
- Validate encryption-at-rest provider keys and rotation recovery.
- Avoid direct production changes from unreviewed tutorials.
- Never perform a live production etcd restore without approved disaster declaration and topology-specific runbook.

## 19. Chapter acceptance checklist

- [ ] Managed versus self-managed etcd boundary established.
- [ ] Cluster topology and quorum model documented.
- [ ] Member health, endpoint and TLS inventory completed.
- [ ] Snapshot procedure and off-host protection reviewed.
- [ ] Snapshot metadata and hash verification documented.
- [ ] Isolated restore design approved.
- [ ] Version-specific revision bump/compaction behavior assessed.
- [ ] Control-plane and application recovery gates defined.
- [ ] Encryption keys and sensitive snapshot handling reviewed.
- [ ] RPO/RTO measured or explicitly marked not tested.
- [ ] Quorum-loss tabletop completed.
- [ ] Restore drill evidence and independent review recorded.
- [ ] Runtime validation completed before marking Lab Validated.

## 20. Cleanup

The read-only diagnostics require no cleanup. The offline restore starts no process. In a separate startup drill, stop only lab-owned services, preserve evidence as required, and remove temporary restored data directories **only after verifying their location and owner approval**. Never delete a production etcd data directory or snapshot as tutorial cleanup.

**Status:** Draft — documentation reviewed, full runtime validation and independent review pending.

## 21. References

- [etcd Disaster Recovery](https://etcd.io/docs/v3.6/op-guide/recovery/)
- [etcd Backup and Restore](https://etcd.io/docs/v3.6/tasks/operator/how-to-save-database/)
- [etcd endpoint checks](https://etcd.io/docs/v3.6/tasks/operator/how-to-check-cluster-status/)
- [etcd transport security](https://etcd.io/docs/v3.6/op-guide/security/)
- [etcd Runtime Reconfiguration](https://etcd.io/docs/v3.6/op-guide/runtime-configuration/)
- [Kubernetes Operating etcd Clusters](https://kubernetes.io/docs/tasks/administer-cluster/configure-upgrade-etcd/)
- [Kubernetes Encryption at Rest](https://kubernetes.io/docs/tasks/administer-cluster/encrypt-data/)
- [Kubernetes High Availability Topologies](https://kubernetes.io/docs/setup/production-environment/tools/kubeadm/ha-topology/)
- [Amazon EKS Documentation](https://docs.aws.amazon.com/eks/)
- [Azure AKS Documentation](https://learn.microsoft.com/en-us/azure/aks/)

---

[← Previous · 071](071-kubernetes-backup-strategy-and-rpo-rto.md) · [Chapter index](../README.md) · [Next · Chapter 073 — Velero and Persistent Volume Backups →](073-velero-and-persistent-volume-backups.md)
