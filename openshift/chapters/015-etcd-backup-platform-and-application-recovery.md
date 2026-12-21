# Chapter 015 — etcd Backup, Platform Recovery and Application Data Protection

**Audience:** Platform administrators, SREs and DBREs · **Duration:** ~60 minutes · **Baseline:** OpenShift Container Platform 4.22 · **Status:** Drafted; not runtime-tested or production-approved.

## Objectives and prerequisites (10 minutes)
Explain the boundary between an etcd control-plane snapshot and workload data protection; identify supported recovery choices; build an auditable RPO/RTO decision. Prerequisites: approved read-only access to cluster status, nodes and ClusterOperators; knowledge of cluster installation type and control-plane topology; a documented backup owner and protected storage destination. Recovery execution requires separate elevated privileges, change approval and a Red Hat-supported procedure for the **exact installed release**.

**Safety:** An etcd snapshot is not a backup of persistent volume contents, external databases, container registries or application secrets stored outside etcd. A snapshot can contain sensitive Kubernetes resources, including Secrets: treat snapshot archives and accompanying static resources as highly confidential. Do not download, print, commit, or attach snapshots to tickets. Never execute `cluster-backup.sh`, `cluster-restore.sh`, force-quorum recovery, node deletion, or etcd member operations as part of this read-only chapter.

## Architecture and recovery boundaries (15 minutes)
etcd holds the control plane's durable API object state; the API server uses that state to manage resources and controllers reconcile desired state. In a conventional voting-member etcd cluster, a majority is required for consensus (three members require two; five require three). A single member failure with quorum intact is not a cluster disaster. Node Ready counts alone do not establish etcd membership or quorum; verify with approved platform monitoring and topology-specific support guidance. For two-node with fencing and single-node deployments, do not blindly apply a conventional replicated topology model; use the dedicated documented recovery path. Hosted or managed control planes can require provider-owned recovery rather than tenant-run etcd operations.

### Protection layers and owners

| Layer | Protects | Does not guarantee | Accountable engineering owner |
| --- | --- | --- | --- |
| etcd/control-plane snapshot and static resources | API objects (including PVC/PV metadata and potentially sensitive Secrets), with required static-pod resources | PV bytes, external stores, registry contents, application transaction consistency or version downgrade | Platform/SRE |
| OADP (OpenShift API for Data Protection), where supported | Selected application resources and eligible persistent volume data via supported snapshot or file-system backup mechanisms | Whole control-plane recovery, database-consistent snapshot of an active multi-volume database, universal volume/provider compatibility | Platform/storage and application owners |
| Database-native protection | Engine-specific backups, transaction log or oplog retention as supported, recovery to an accepted point | Kubernetes/platform configuration, external dependencies or a proven restore merely because logs exist | DBRE and data owner |
| External recovery dependencies | Image registries, identity/DNS, secrets manager and encryption-key recovery, external services | Automatic consistency with restored API/database timestamps | Security, application and dependency owners |

Red Hat lists OADP 1.6 for OCP 4.22 in its compatibility table; recheck the installed OADP patch, provider and lifecycle at change time. OADP does not provide a supported full-cluster restore or disaster recovery for etcd and platform Operators. CSI snapshots require a compatible driver and snapshot class; OADP version, provider/driver capabilities, backup repository, data movement and restore portability must be validated (see [Chapter 008](008-persistent-storage-pv-pvc-storageclass-and-csi.md)). File-system backups can be an option where storage snapshots are unavailable, subject to supported volume types. A snapshot is often crash-consistent, not necessarily application-consistent; coordinate quiescing/hooks or a database-native method as appropriate and test recovery. For PostgreSQL, MongoDB, Kafka or Redis, use product- and deployment-specific backup/replay or replication procedures approved by DBRE, not a generic copy of a live data directory. Replication/HA increases availability but can replicate accidental deletes or corruption, so it does not replace independent recovery copies.

### Supported platform backup design (planning only)

- The documented OCP backup workflow produces an etcd snapshot (`snapshot_<datetimestamp>.db`) and static-pod resource archive (`static_kuberesources_<datetimestamp>.tar.gz`) from **one** control-plane host per backup. Maintain a paired backup manifest with cluster alias, exact release, timestamp and integrity/verification status; an arbitrary `etcdctl snapshot save` omits the required OCP recovery resources. The actual backup procedure is separately authorized and referenced below, not executed in this chapter.
- Schedule regular backups outside peak I/O, only after the initial certificate rotation has completed (about 24 hours after installation per the 4.22 guide), and take a verified backup before an update. Establish new verified coverage for the updated release once stable. A snapshot and static archive from different operations/releases are not a valid recovery pair.
- Store protected copies outside the cluster's failure domain; require encryption, scoped access, monitored retention, integrity checks, tested retrieval and a documented key-recovery owner. When etcd encryption is enabled, follow Red Hat's guidance to segregate the key-bearing static-resource archive from the snapshot, while retaining their linkage and ability to retrieve both for recovery. Keep contents, paths, keys and backup access credentials out of tickets. Security reviews access, auditability, retention and separation of duties.
- The built-in automated etcd backup CR/feature-gate workflow is classified as **Technology Preview** in OCP 4.22; do not enable it as a production standard or turn on `TechPreviewNoUpgrade` (which inhibits minor updates). Use the documented supported backup mechanism and separately approved scheduling/operational controls. Recheck the exact installed release's support status at change time.

### Restore decision boundaries

A degraded etcd member with healthy quorum should be addressed through the appropriate member recovery/replacement or control-plane-machine-set procedure with Platform/Support; a full snapshot restore is a last resort for unrecoverable quorum loss or critical state loss. Network, DNS, certificate, auth and API failures must be diagnosed independently; an unavailable API alone does not prove quorum loss. With control-plane machine sets, confirm the documented machine-set-specific recovery flow. For fenced two-node and single-node clusters use the corresponding 4.22 procedures and verify actual support scope. In the update context Red Hat's 4.22 guide specifically warns that single-node etcd backup restoration is not officially supported as update recovery; a topology-specific disaster-recovery procedure is not a blanket guarantee of upgrade rollback.

Restore eligibility requires the matched artifacts and identical OCP z-stream release (for example, a 4.22.2 backup corresponds to 4.22.2, not 4.22.3). Changing OCP to an earlier release is unsupported as an in-place downgrade. For a failing update, follow supported diagnosis/forward recovery with Red Hat Support. Red Hat permits consideration of destructive etcd restoration only as a last resort in a catastrophic unrecoverable update; it requires matching release, topology-specific eligibility and Support guidance, not a routine rollback. See [Chapter 014](014-upgrade-planning-gates-and-post-checks.md).

A restored etcd state can diverge from actual disks, storage objects, controllers and external services. Investigate identity/ownership, PV attachment and data consistency before admitting workload traffic; do not assume that a successfully restored PVC definition means its contents were restored. See [Chapter 017](017-stateful-services-ha-and-data-safety.md) for DBRE safety gates.

### RPO/RTO example (fictional, not a service commitment)

RPO measures the maximum acceptable loss of recoverable state; RTO measures the maximum acceptable outage until the agreed service is usable. Set separate environment-specific targets for platform API and each data service; account for failed backup jobs, backup retrieval, restore, dependency recovery and data validation time. Example: an incident at 12:00 UTC, latest verified API snapshot at 11:30, and API acceptance at 12:45 imply a 30-minute potential API-state recovery gap and 45-minute recovery interval. With an agreed platform RPO of 15 minutes and RTO of 60 minutes, the hypothetical platform RPO misses and RTO meets its target. A database with an independently verified recoverable point at 11:55 and business acceptance at 13:10 has a 5-minute potential data recovery gap and 70-minute interval. For a DB RPO of 10 minutes and RTO of 60 minutes, data RPO meets while DB RTO misses. Actual loss and recovery time require restoration and reconciliation evidence, not just file timestamps. These numerical values are illustrative only.

## Read-only assessment (15 minutes)
Use [Lab 015](../labs/015-recovery-read-only-readiness-audit.md) as the canonical Bash/PowerShell endpoint and read-authorization guard. Compare the local API server value to the independently approved HTTPS endpoint **before** sending identity/version/authorization/resource requests. Use a controlled kubeconfig and normal certificate validation; the URL check alone proves neither TLS trust, principal identity nor backup integrity. Obtain the five scoped read checks from the lab (named `get` for ClusterVersion/version and Infrastructure/cluster, collection `list` for ClusterOperators, selected nodes and MCPs). Never treat missing/denied node or provider data as proof of outage or healthy quorum.

In the console, authorized owners can observe **Administration → Cluster Settings** for platform/update conditions and **Observe → Dashboards** for available time-series monitoring. Console access is not proof of access to snapshots or database backups. If API or telemetry is unavailable, use approved independent monitoring/provider evidence, not speculative recovery.

**Backup inventory worksheet (do not include secrets):** cluster alias; installed OCP release and last backup release; platform/topology; snapshot time/age and matching static-resource pair (yes/no only); integrity/retrieval attestation; encrypted off-cluster retention and security/access owner; most recent restore rehearsal with actual timings; application/database recoverable point and consistency checks; separate RPO/RTO targets; change ID; gaps.

## Decision exercise (10 minutes)
Scenario A: one worker node NotReady, control plane healthy — investigate node; **do not restore etcd**.
Scenario B: ClusterOperator degraded but API reachable — triage root cause; **do not assume restore**.
Scenario C: confirmed loss of etcd quorum — declare incident, preserve evidence, contact platform owner/Red Hat support, determine exact supported recovery path and impact before any state change.
Scenario D: PostgreSQL PVC lost but OCP control plane healthy — application/storage recovery, **not** etcd restore.
Scenario E: snapshot older than accepted RPO — document unmet recovery objective; do not assert recoverability.
Scenario F: pre-update snapshot at 4.22.2, installed release 4.22.3 — do not use the snapshot as a downgrade procedure; escalate supported recovery to Red Hat.
Scenario G: snapshot exists but static resources, compatible release or protected decryption-key access cannot be verified — NO-GO until evidence is established.

## Change gates and validation (10 minutes)
Before any restore: incident commander and change approval, supported release-specific recovery guide, quorum/topology diagnosis, verified backup artifact integrity and compatible release, protected credentials, data-owner sign-off, business-impact assessment, workload recovery sequencing, communications and stop conditions. A restore is not a simple reversible rollback; recovering the previous state may require separate backups and can lose newer API changes. Rehearse only in isolated, explicitly authorized environments.

After an approved recovery, independently validate API availability, ClusterVersion/ClusterOperators, nodes/MCPs, etcd health, RBAC and certificate trust, storage ownership/attachment, Routes/DNS, monitoring and application/database consistency. Platform approves control-plane health and safe reconciliation, Security confirms access/identity and artifact custody, application owners validate traffic/latency/error SLOs, DBRE verifies engine-native replication/consistency and agreed data-loss bounds, and the incident/change authority approves opening traffic and closure. Establish the acceptable recovery gap, service acceptance time and stop thresholds for the actual environment; escalate immediately on failed integrity, missing artifacts, unsupported topology, unknown backup age, lost quorum or database consistency uncertainty.

## Expected observations and common errors
- `oc get co`: Available/Progressing/Degraded conditions vary by cluster; investigate abnormal values rather than assuming all outputs are identical.
- `Error from server (Forbidden)`: request authorized read-only role; do not elevate yourself.
- `Unable to connect to the server`: confirm context/network/API availability before drawing conclusions.
- No backup inventory: **backup assurance unknown**, not “backup passed”.
- Snapshot exists but no restore rehearsal: **restore not validated**.

## Further reading
- [OCP 4.22 documentation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22)
- [OCP 4.22 etcd backup, member replacement and recovery](https://docs.redhat.com/de/documentation/openshift_container_platform/4.22/html/backup_and_restore/control-plane-backup-and-restore)
- [OCP 4.22 OADP application backup and restore](https://docs.redhat.com/it/documentation/openshift_container_platform/4.22/html/backup_and_restore/oadp-application-backup-and-restore)
- [OCP 4.22 update preparation and last-resort recovery](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/updating_clusters/preparing-to-update-a-cluster)
- [OCP 4.22 cluster update (SNO recovery limitation)](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/pdf/updating_clusters/index)
- [Kubernetes fundamentals in this repository](../../kubernetes/README.md)

Continue with [Lab 015](../labs/015-recovery-read-only-readiness-audit.md) and [Recovery readiness runbook](../runbooks/etcd-backup-recovery-readiness-triage.md).
