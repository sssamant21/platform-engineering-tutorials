# Lab 008 — Read-only PV/PVC, StorageClass and CSI Audit

**Environment:** Authorized isolated non-production OCP 4.22 cluster (verify exact release). **Duration:** 25–30 minutes. **Risk:** Read-only. **Status:** Not executed.

## Prerequisites

An approved namespace, `oc` access, and permission to inspect its PVCs and pods. Cluster-level PV, StorageClass and CSI permissions are optional; record denied results rather than expanding privileges.

Run commands individually after confirming the approved API endpoint, current identity and target against inventory. For each read, require `oc auth can-i` exit 0 and exact `yes`: `list` for collections, `get resource/name` for named objects, and independent checks for extra namespaces or subresources. `describe` may attempt additional related-object/event reads. A denial, missing API or inconclusive check is an evidence gap; skip that operation. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

## Steps

1. Before any API-bearing query, complete the [local context, endpoint and identity gate](016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.
2. Obtain the approved claim and consumer from project inventory; use named pairs below rather than listing all PVs or driver resources. If no approved names are available, complete the tabletop and record the gap.
3. Inspect the named PVC first. Record UID, phase, request, observed capacity, volume/access mode, class, volume name and resize status. Do not assume a Pending claim is bound.
4. If applicable and permitted, use the named PV and StorageClass reads below. Verify claimRef namespace/name/UID matches the PVC, then evaluate capacity, reclaim policy, topology and driver. Do not follow a mismatched or missing reference into another project.
5. For the approved consumer, use the named pod read and the [Lab 016 project-only pod/event projections](016-incident-read-only-triage.md#project-workload-and-event-follow-up). Correlate event UID/reason/time to the actual PVC or pod and incident window; ask the owner for specific sanitized message details.
6. For attachable CSI volumes, have the approved storage owner identify the relevant attachment, then use its named pair and match PV and node. For an approved snapshot, confirm snapshot/content binding and matching reverse identity if available, then readiness. Snapshot existence does not establish database consistency or recoverability.
7. Explain whether Pending is expected for WaitForFirstConsumer, and identify escalation for attach/mount failures. Record driver capability and missing/denied evidence separately.

## Named, selected-field evidence (optional by authorization)

The pairs below are **individual commands, not a paste-and-run script**. Use actual approved placeholders, not the literal examples. For each pair, run only the permission check first. Run its following read only on exit 0 and exact `yes`; on denial, ambiguity, missing name/API or read failure record an evidence gap and move only to independently authorized checks. The PV, StorageClass, attachment and snapshot content are cluster-scoped; the PVC, pod and snapshot are namespace-scoped. Names must come from the approved claim/consumer/snapshot evidence, not guesses. Do not use broader collection grants just to read a named object.

```bash
oc auth can-i get persistentvolumeclaims/<claim-name> -n <namespace>
oc get persistentvolumeclaim <claim-name> -n <namespace> -o 'custom-columns=UID:.metadata.uid,PHASE:.status.phase,REQUEST:.spec.resources.requests.storage,CAPACITY:.status.capacity.storage,MODE:.spec.volumeMode,ACCESS:.spec.accessModes[*],CLASS:.spec.storageClassName,VOLUME:.spec.volumeName,RESIZE:.status.allocatedResourceStatuses.storage,CONDITIONS:.status.conditions[*].type'

oc auth can-i get persistentvolumes/<pv-name>
oc get persistentvolume <pv-name> -o 'custom-columns=CLAIM_NS:.spec.claimRef.namespace,CLAIM:.spec.claimRef.name,CLAIM_UID:.spec.claimRef.uid,CAPACITY:.spec.capacity.storage,RECLAIM:.spec.persistentVolumeReclaimPolicy,DRIVER:.spec.csi.driver,TOPOLOGY:.spec.nodeAffinity.required.nodeSelectorTerms[*].matchExpressions[*].values'

oc auth can-i get storageclasses.storage.k8s.io/<storageclass-name>
oc get storageclass <storageclass-name> -o 'custom-columns=PROVISIONER:.provisioner,BINDING:.volumeBindingMode,EXPANSION:.allowVolumeExpansion'

oc auth can-i get pods/<pod-name> -n <namespace>
oc get pod <pod-name> -n <namespace> -o 'custom-columns=UID:.metadata.uid,CLAIMS:.spec.volumes[*].persistentVolumeClaim.claimName,NODE:.spec.nodeName,PHASE:.status.phase'

oc auth can-i get volumeattachments.storage.k8s.io/<attachment-name>
oc get volumeattachment <attachment-name> -o 'custom-columns=PV:.spec.source.persistentVolumeName,NODE:.spec.nodeName,ATTACHED:.status.attached'

oc auth can-i get volumesnapshots.snapshot.storage.k8s.io/<snapshot-name> -n <namespace>
oc get volumesnapshot <snapshot-name> -n <namespace> -o 'custom-columns=UID:.metadata.uid,CLAIM:.spec.source.persistentVolumeClaimName,CONTENT:.status.boundVolumeSnapshotContentName,CREATED:.status.creationTime,READY:.status.readyToUse,SIZE:.status.restoreSize'

oc auth can-i get volumesnapshotcontents.snapshot.storage.k8s.io/<content-name>
oc get volumesnapshotcontent <content-name> -o 'custom-columns=SNAP_NS:.spec.volumeSnapshotRef.namespace,SNAP:.spec.volumeSnapshotRef.name,SNAP_UID:.spec.volumeSnapshotRef.uid,DRIVER:.spec.driver,POLICY:.spec.deletionPolicy,READY:.status.readyToUse'
```

Verify reciprocal claim/PV and snapshot/content references for the intended objects. Missing or conflicting required binding evidence is a gap, not permission to attach or restore; an optional snapshot reference UID may not yet be populated. Ask the storage owner to reconcile identity before any recovery decision. A missing field (often displayed as `<none>`) is not automatically an error. For example, static snapshots may not name a source PVC, and a CSI driver need not require attachment. The topology column shows values only; obtain complete relevant topology constraints privately from the platform/storage owner. Check status over the approved observation window, and record whether each object type applies to the installed driver. Do not attach raw object dumps or identifiers to shared evidence.

## Expected observations (illustrative, not actual output)

- A PVC may be `Bound` while its consumer pod is unable to mount it.
- A StorageClass with `WaitForFirstConsumer` may legitimately defer binding until consumer scheduling is evaluated.
- A tenant user may receive `Forbidden` when listing cluster-scoped PVs or CSI drivers.
- Snapshot resources may be unavailable if the snapshot APIs are not installed. A ready snapshot is usable as a restore source, not proof that application data can be restored consistently.
- A 100Gi request with 80Gi observed PVC capacity and `NodeResizePending` is an incomplete expansion, not 100Gi of confirmed usable storage. Do not modify the claim or restart the pod; route to storage/platform and DBRE.
- `Forbidden`, `NotFound`, or a missing optional field must be recorded separately from a healthy observation. A node with unknown power/fencing state is not safe to detach.

## Evidence worksheet

| Evidence | Actual result |
| --- | --- |
| Timestamp and sanitized cluster ID | Not executed |
| OCP server and CLI versions | Not executed |
| Context / namespace verified | Not executed |
| PVC status, access/volume mode, requested/observed capacity and resize status | Not executed |
| StorageClass provisioner / binding mode | Not executed |
| PV reclaim policy (if authorized) | Not executed |
| CSI driver and attachment status (if applicable) | Not executed |
| Snapshot readiness, bound content and actual deletion policy (if applicable) | Not executed |
| Backup/restore evidence and applicable service/RPO/RTO targets (owner supplied) | Pending |
| Workload and incident impact | Not executed |
| RBAC / missing API limitations | Not executed |
| Reviewer | Pending |

## Safety and acceptance

No PVC/PV creation, deletion, patching, forced detach, pod restart, node drain or resize is permitted in this lab. Do not include secret values or storage credentials in evidence. Completion requires actual sanitized observations and a reviewer; a written procedure is not a passed lab.
