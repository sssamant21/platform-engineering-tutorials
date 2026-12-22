# Chapter 008 — OpenShift Persistent Storage: PV, PVC, StorageClass and CSI

**Audience:** OpenShift platform administrators, SREs and DBREs  
**Duration:** Approximately 60 minutes  
**Baseline:** Red Hat OpenShift Container Platform 4.22; verify the exact deployed release, topology and support.  
**Status:** Educational release; authorized for documentation publication only. Scoped source/static review complete; real-cluster validation, independent review and production approval pending. Live cluster testing and independent review are deferred for educational publication only; not production-certified.

[Lab 008](../labs/008-persistent-storage-read-only-audit.md) · [Runbook](../runbooks/pvc-csi-storage-triage.md) · [Learning path](../README.md)

## Learning objectives

Understand the distinction between PV, PVC, StorageClass and CSI; audit storage provisioning without mutations; diagnose Pending claims, attach/mount errors and stateful workload impact; and design a safe change request.

**Prerequisite:** [Chapter 006](006-projects-pods-deployments-and-workload-lifecycle.md) and [Kubernetes storage fundamentals](../../kubernetes/chapters/031-kubernetes-volumes-pvs-and-pvcs.md). This chapter focuses on OCP platform administration rather than repeating Kubernetes basics.

## 1. Storage control path

A workload requests storage through a PersistentVolumeClaim (PVC). A matching pre-provisioned PV can satisfy the claim, or the StorageClass can select a provisioner to create storage dynamically. For CSI-backed dynamic provisioning, the driver and backend create the storage asset and a PersistentVolume (PV) represents it. The PV is cluster-scoped; the PVC is namespaced. Binding is not the same as successful node attachment, mounting, filesystem health or application consistency.

- **PV:** PersistentVolume object representing a storage resource, with capacity, access modes, reclaim policy and claim reference.
- **PVC:** Namespaced request for storage; status typically Pending, Bound or Lost.
- **StorageClass:** Provisioner, reclaim policy, volume binding mode, expansion setting and backend parameters. The default class can differ by cluster and platform.
- **CSI:** Controller/node driver components used to provision, attach and mount volumes. OCP operators may manage platform CSI drivers.
- **VolumeAttachment:** Kubernetes attachment object for attachable CSI volumes; its presence depends on driver capabilities and mode.
- **VolumeSnapshot:** Requires installed snapshot APIs/controller and compatible CSI snapshot support. A snapshot alone is not a complete, application-consistent backup; snapshot retention and deletion policy are separate from PV reclaim policy.

Important: `ReadWriteOnce` describes node-level mount eligibility, not an exclusive single-pod guarantee. `ReadWriteOncePod` is a separate mode with driver and Kubernetes compatibility requirements. `ReadWriteMany` is not universally available.

**Design tradeoffs:** Immediate binding may allocate storage in a topology unsuitable for the future consumer; WaitForFirstConsumer lets provisioning consider scheduling constraints. Inspect topology and supported access modes per driver. Retain preserves the storage asset for manual recovery/reclamation; Delete can remove the backing asset after claim release. Neither policy is a substitute for an independent backup. Expansion requires a compatible driver and class with allowVolumeExpansion; change the PVC request, not PV capacity, only under an approved procedure.

## 2. Access and context verification (read-only)

Never paste a token, password, or kubeconfig into an incident ticket. Replace placeholders with authorized values. The cluster may deny cluster-scoped PV/StorageClass inspection to tenant users; record the RBAC limitation instead of requesting broad privileges.

Run commands individually after confirming the approved API endpoint, current identity and target against inventory. For each read, require `oc auth can-i` exit 0 and exact `yes`: `list` for collections, `get resource/name` for named objects, and independent checks for extra namespaces or subresources. `describe` may attempt additional related-object/event reads. A denial, missing API or inconclusive check is an evidence gap; skip that operation. See [Chapter 001 authorization pattern](001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

Start from the approved claim and consumer names; cluster-wide PV, StorageClass, CSI and snapshot inventories are not a prerequisite. Keep namespace explicit and check permission for every named or collection read independently. Do not change the active project.

## 3. Safe inventory

Follow the [Lab 008 named, selected-field permission/read pairs](../labs/008-persistent-storage-read-only-audit.md#named-selected-field-evidence-optional-by-authorization). The PVC identifies the bound PV (if any) and StorageClass (if named); check the PV's claim reference against the same namespace, claim name and UID. Do not guess an attachment name or read unrelated PVs; request the specific reference from the storage owner. Verify any snapshot's bound content and reverse reference before interpreting readiness. If references are missing, mismatched or unauthorized, stop the dependent read and route to the owner. Never assume a reused name is the same resource.

For the consumer, use the named pod projection and the [Lab 016 scoped project pod/event fields](../labs/016-incident-read-only-triage.md#project-workload-and-event-follow-up). Correlate resource UID, node placement, event reason/time and the incident window; request sanitized message/driver details when required. The optional snapshot API may be absent; absence or denied access is not a healthy result. Selected fields limit display, not permission; keep identifiers private and do not fall back to wide, raw YAML/JSON or unrestricted describes if quoting fails.

## 4. Interpret conditions

| Symptom | Plausible causes | First safe check |
| --- | --- | --- |
| PVC Pending | No matching class/capacity, missing provisioner, unsupported access mode, WaitForFirstConsumer with no scheduled consumer | Named PVC, selected event reasons and StorageClass binding mode |
| PVC Bound but pod Pending | Scheduling, affinity, quota, topology or other pod constraints | Named pod and node evidence; verify topology through owner |
| Pod ContainerCreating with mount error | CSI node plugin, credentials, backend connectivity, volume attachment or filesystem | Pod events; driver/VolumeAttachment diagnostics |
| Multi-attach error | Existing attachment to another node, node fencing/recovery, backend behavior | Pod events and safe attachment inventory; do not force detach |
| PVC expansion not complete | Unsupported expansion, backend resize failure, filesystem resize pending | PVC conditions, StorageClass allowVolumeExpansion, CSI events |
| Data unavailable after recovery | Missing backup consistency, reclaim/delete, backend fault, wrong claim | Stop mutation and engage storage/database owners |

**WaitForFirstConsumer:** `Pending` can be expected before the scheduler evaluates a consumer. A pod may remain unschedulable due to incompatible topology, taints, requests, or unavailable CSI capacity. Setting `spec.nodeName` directly bypasses normal scheduler volume binding; use approved scheduling constraints instead. Do not force a bind or force a pod onto a node. Compare the actual StorageClass, allowed topology, PV node affinity, scheduler events and consumer placement.

### Expansion: distinguish the requested size from usable capacity

Inspect the PVC request (`spec.resources.requests.storage`), observed PVC capacity (`status.capacity.storage`), PV capacity, volume mode and resize status separately. Red Hat's 4.22 PVC API defines the JSON field `status.allocatedResourceStatuses.storage` (plural **Statuses**). A missing value means no resize is reported in progress, not proof that the filesystem or database has adopted the new capacity.

| Evidence | Meaning and next owner |
| --- | --- |
| `ControllerResizeInProgress` / `ControllerResizeFailed` | Backend/controller expansion underway or failed; storage owner checks capacity, quotas, driver and backend limits. |
| `NodeResizePending` / `NodeResizeInProgress` / `NodeResizeFailed` | Node-side resize pending, in progress or failed; platform/storage owner checks kubelet and CSI node driver. |
| `FileSystemResizePending` condition | For filesystem volumes, the backend can have expanded before the filesystem reflects new capacity. Check driver/filesystem online expansion support; do not restart a stateful pod just to clear the condition. Raw block volumes have no mounted filesystem to resize. |
| Target capacity reported | DBRE and application owner still confirm usable capacity, service health, replication and application-level consistency under the approved validation plan. |

Use the selected-field commands in [Lab 008](../labs/008-persistent-storage-read-only-audit.md) to compare these values. In the web console's Administrator perspective, use the storage inventory and authorized PVC/PV/StorageClass detail views where available. Confirm the selected project and compare the same fields; navigation and visibility depend on the installed console and role.

A failed expansion is not a rollback by shrinking the volume. The 4.22 storage guide describes retrying a failed request with a feasible smaller requested target still larger than the original capacity. This is **failed-request recovery**, not reduction of an already expanded backend volume. Only the platform/storage owner may assess feasibility against actual backend state, driver support, quota and an approved recovery change. If recovery needs manual rebinding under Retain or deletion/recreation, treat that as a separate high-risk procedure with independent backup and DBRE fencing/consistency approval; never perform it from this lab.

### Snapshot readiness is not restore evidence

A namespaced VolumeSnapshot references a cluster-scoped VolumeSnapshotContent. Check source, creation time, restore size, binding and `status.readyToUse`. A ready snapshot can be used to provision a new claim when supported by the driver; it does not show that buffered writes were flushed, multiple disks are consistent, or that the database can recover. Check the bound content's actual `spec.deletionPolicy`, not just the class default: Delete can remove the underlying snapshot on deletion of the snapshot object, while Retain leaves content and the backend snapshot for controlled lifecycle management. The generic 4.22 snapshot procedure assumes no pod is using the source claim; a supported database-aware online backup workflow may have its own quiescence and consistency contract. Review that contract, key access, separate failure-domain retention, and a proven restore with DBRE and storage owners. Do not stop a database or create/delete snapshots on the basis of this read-only exercise.

## 5. Storage and database reliability

For Kafka, PostgreSQL, MongoDB, Redis and other stateful workloads, distinguish **application replication** from **volume durability** and **recoverable backups**. Confirm RPO/RTO, CSI topology, AZ/zone placement, StorageClass reclaim policy, retention, backup verification and database consistency. A replicated StatefulSet is not by itself a backup. An etcd backup preserves API objects (including PVC metadata), not their backing volumes or database transaction state. DBRE owns application-consistent backup/PITR and recovery validation; storage/platform own CSI/backend durability and fencing; application owner owns user-facing availability. Set environment-specific thresholds for free space, growth, I/O latency, replication lag, RPO/RTO and alert windows; correlate time/impact rather than treating a single utilization percentage as a universal trigger.

Before changing a StorageClass, deleting a PVC/PV, expanding storage, moving a pod, draining a node or force-detaching a volume, require a change ticket with owner approvals, current state capture, restore point and tested rollback/recovery plan. PV/PVC deletion and reclaim behavior may be irreversible. Never assume an in-place volume shrink or rollback is supported.

## 6. Guided diagnostic scenario

**Incident:** PostgreSQL pod remains in `ContainerCreating` after a node replacement, and its PVC is `Bound`.

1. Verify cluster identity, namespace, claim name and incident impact.
2. Use the named consumer pod and selected project event evidence in section 3.
3. Check the approved named PVC/PV pair; verify matching claim identity, driver, topology and access modes.
4. If attachment applies and the storage owner supplies the relevant approved name, use the separately authorized named attachment projection.
5. Correlate recent node changes, zone placement, CSI Operator health and storage-backend alerts.
6. Escalate to platform/storage/DBRE with sanitized evidence; **do not** force detach, delete the PVC, edit PV claim references, or restart the database without a coordinated recovery plan.

## 7. Lab and acceptance

Perform [Lab 008 — Read-only storage audit](../labs/008-persistent-storage-read-only-audit.md) and use the [Storage triage runbook](../runbooks/pvc-csi-storage-triage.md) for incidents.

Pass criteria: identify at least one namespace PVC, distinguish Bound from mounted, record binding mode/reclaim policy, classify one expected versus anomalous Pending condition, and produce an owner/escalation decision. No live execution has been performed for this draft.

## References

- [Kubernetes Persistent Volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Kubernetes CSI volumes](https://kubernetes.io/docs/concepts/storage/volumes/#csi)

- [OCP 4.22 persistent storage](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/storage/understanding-persistent-storage)
- [OCP 4.22 expansion](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/storage/expanding-persistent-volumes)
- [OCP 4.22 PVC API and resize status](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/storage_apis/persistentvolumeclaim-v1)
- [OCP 4.22 CSI and volume snapshots](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/storage/using-container-storage-interface-csi)
- [OCP 4.22 dynamic provisioning](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/storage/dynamic-provisioning)
- [Kubernetes StorageClass binding behavior](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [OCP 4.22 PV API](https://docs.redhat.com/es/documentation/openshift_container_platform/4.22/html/storage_apis/persistentvolume-v1)
- [OCP 4.22 Storage APIs (snapshot content reference)](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/storage_apis/volumesnapshotcontent-snapshot-storage-k8s-io-v1)
