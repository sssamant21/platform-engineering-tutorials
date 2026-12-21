# Lab 008 — Read-only PV/PVC, StorageClass and CSI Audit

**Environment:** Authorized isolated non-production OCP 4.22 cluster (verify exact release). **Duration:** 25–30 minutes. **Risk:** Read-only. **Status:** Not executed.

## Prerequisites

An approved namespace, `oc` access, and permission to inspect its PVCs and pods. Cluster-level PV, StorageClass and CSI permissions are optional; record denied results rather than expanding privileges.

Run commands individually after confirming the approved API endpoint, current identity and target against inventory. For each read, require `oc auth can-i` exit 0 and exact `yes`: `list` for collections, `get resource/name` for named objects, and independent checks for extra namespaces or subresources. `describe` may attempt additional related-object/event reads. A denial, missing API or inconclusive check is an evidence gap; skip that operation. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

## Steps

1. Before any API-bearing query, complete the [local context, endpoint and identity gate](016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Use an authorized isolated lab target. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.
2. Confirm namespace permission: `oc auth can-i list pvc -n <namespace>`.
3. Inventory claims: `oc get pvc -n <namespace> -o wide`.
4. Inspect only the resources needed. Prefer named reads below if collection access is not required. For driver inventory, run `oc auth can-i list csidrivers.storage.k8s.io` and only if authorized run `oc get csidriver`. StorageClass and PV collections are not required for the named diagnostic.
5. For one approved claim, use the named PVC read below. Record phase, request, observed capacity, volume/access mode, class, volume name and resize status. For events, require separate `oc auth can-i list events -n <namespace>` permission before `oc get events -n <namespace> --sort-by=.lastTimestamp`. Inspect only relevant event details and redact unrelated identifiers.
6. If bound and permitted, use the named PV and StorageClass reads below. Check capacity, reclaim policy, topology and driver; avoid copying volume handles or other backend identifiers.
7. After `oc auth can-i list pods -n <namespace>` returns exact yes/0, inspect `oc get pods -n <namespace> -o wide`. For a particular consumer, use the named pod read below to verify the claim reference and node assignment.
8. For attachable CSI volumes, have the approved storage owner identify a relevant attachment, then use the named attachment read below. For an existing approved snapshot, verify readiness and bound content if authorized. Snapshot existence does not establish database consistency or recoverability.
9. Explain whether Pending is expected for a WaitForFirstConsumer class, and identify escalation if attach/mount failures appear.

## Named, selected-field evidence (optional by authorization)

The pairs below are **individual commands, not a paste-and-run script**. Use actual approved placeholders, not the literal examples. For each pair, run only the permission check first. Run its following read only on exit 0 and exact `yes`; on denial, ambiguity, missing name/API or read failure record an evidence gap and move only to independently authorized checks. The PV, StorageClass, attachment and snapshot content are cluster-scoped; the PVC, pod and snapshot are namespace-scoped. Names must come from the approved claim/consumer/snapshot evidence, not guesses. Do not use broader collection grants just to read a named object.

```bash
oc auth can-i get persistentvolumeclaims/<claim-name> -n <namespace>
oc get persistentvolumeclaim <claim-name> -n <namespace> -o 'custom-columns=PHASE:.status.phase,REQUEST:.spec.resources.requests.storage,CAPACITY:.status.capacity.storage,MODE:.spec.volumeMode,ACCESS:.spec.accessModes[*],CLASS:.spec.storageClassName,VOLUME:.spec.volumeName,RESIZE:.status.allocatedResourceStatuses.storage,CONDITIONS:.status.conditions[*].type'

oc auth can-i get persistentvolumes/<pv-name>
oc get persistentvolume <pv-name> -o 'custom-columns=CAPACITY:.spec.capacity.storage,RECLAIM:.spec.persistentVolumeReclaimPolicy,DRIVER:.spec.csi.driver,TOPOLOGY:.spec.nodeAffinity.required.nodeSelectorTerms[*].matchExpressions[*].values'

oc auth can-i get storageclasses.storage.k8s.io/<storageclass-name>
oc get storageclass <storageclass-name> -o 'custom-columns=PROVISIONER:.provisioner,BINDING:.volumeBindingMode,EXPANSION:.allowVolumeExpansion'

oc auth can-i get pods/<pod-name> -n <namespace>
oc get pod <pod-name> -n <namespace> -o 'custom-columns=CLAIMS:.spec.volumes[*].persistentVolumeClaim.claimName,NODE:.spec.nodeName,PHASE:.status.phase'

oc auth can-i get volumeattachments.storage.k8s.io/<attachment-name>
oc get volumeattachment <attachment-name> -o 'custom-columns=PV:.spec.source.persistentVolumeName,NODE:.spec.nodeName,ATTACHED:.status.attached'

oc auth can-i get volumesnapshots.snapshot.storage.k8s.io/<snapshot-name> -n <namespace>
oc get volumesnapshot <snapshot-name> -n <namespace> -o 'custom-columns=CLAIM:.spec.source.persistentVolumeClaimName,CONTENT:.status.boundVolumeSnapshotContentName,CREATED:.status.creationTime,READY:.status.readyToUse,SIZE:.status.restoreSize'

oc auth can-i get volumesnapshotcontents.snapshot.storage.k8s.io/<content-name>
oc get volumesnapshotcontent <content-name> -o 'custom-columns=DRIVER:.spec.driver,POLICY:.spec.deletionPolicy,READY:.status.readyToUse'
```

A missing field (often displayed as `<none>`) is not automatically an error. For example, static snapshots may not name a source PVC, and a CSI driver need not require attachment. The topology column shows values only; obtain complete relevant topology constraints privately from the platform/storage owner. Check status over the approved observation window, and record whether each object type applies to the installed driver. Do not attach raw object dumps or identifiers to shared evidence.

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
