# Runbook — OpenShift PVC, PV and CSI Storage Triage

**Scope:** OCP 4.x, storage provisioning and mount/attachment incidents. **Change class:** Read-only diagnosis; all remediation requires separate approved change. **Status:** Draft, not runtime validated.

## Trigger and impact

PVC Pending, failed dynamic provisioning, mount/attach errors, stalled filesystem expansion, unexpected volume loss or database pod unavailability.

Identify affected namespace, application, PV/PVC, cluster, incident severity, recovery objective, business owner and storage/DBRE on-call.

Run commands individually after confirming the approved API endpoint, current identity and target against inventory. For each read, require `oc auth can-i` exit 0 and exact `yes`: `list` for collections, `get resource/name` for named objects, and independent checks for extra namespaces or subresources. `describe` may attempt additional related-object/event reads. A denial, missing API or inconclusive check is an evidence gap; skip that operation. See [Chapter 001 authorization pattern](../chapters/001-ocp-architecture-and-cluster-health.md#2-privileges-and-safe-access).

## Read-only triage

Before any API-bearing query, complete the [local context, endpoint and identity gate](../labs/016-incident-read-only-triage.md#1-local-target-gate--before-any-api-call) using independently approved context, HTTPS endpoint, principal and version. Stop on mismatch or failure. Production incident reads require separate approval. Read only after the exact permission check returns exit 0 and `yes`. Denial or failure is an evidence gap.

```bash
oc get pvc -n <namespace> -o wide
oc describe pvc <claim-name> -n <namespace>
oc get pods -n <namespace> -o wide
oc describe pod <pod-name> -n <namespace>
oc get events -n <namespace> --sort-by=.lastTimestamp
```

If permitted and applicable:

```bash
oc get sc
oc get pv
oc get csidriver
oc get volumeattachments.storage.k8s.io
oc get clusteroperators
```

`VolumeAttachment` is relevant only to attachable CSI volumes; absence alone does not imply a fault. Confirm the StorageClass `volumeBindingMode` before interpreting a Pending PVC. A `Bound` claim is not proof of successful attachment/mount or database health.

## Decision tree

| Observation | Next action |
| --- | --- |
| `Forbidden` | Record missing RBAC, request scoped investigation by authorized owner |
| Pending PVC + WaitForFirstConsumer | Verify consumer pod, scheduler events, topology; do not provision blindly |
| Pending PVC + provisioner failure | Check StorageClass, CSI Operator/driver availability, backend capacity |
| Bound PVC + pod mount failure | Check pod events, node/zone, CSI driver and backend telemetry |
| Multi-attach or stale attachment | Escalate to storage and workload owners; assess fencing and data corruption risk |
| Expansion blocked | Check class support, PVC conditions and filesystem state; do not attempt shrink |
| Data loss or accidental deletion | Preserve evidence; invoke approved application-consistent restore plan |

## Production guardrails

Do not execute `oc delete pvc`, `oc delete pv`, `oc patch pv`, force detach, manual VolumeAttachment deletion, node drain or database restart as an initial response. Those operations can cause irreversible loss or split-brain. Coordinate with platform, storage and DBRE owners. Confirm the environment-specific RPO/RTO and latency/free-space/replication thresholds, quorum, application replication, backend snapshots and independently tested restore. Never rely on a volume snapshot as proof of a consistent database backup. etcd recovery alone does not recover underlying PV or database contents.

## Escalation package

Record sanitized context, time window, impacted service, PVC/PV and StorageClass identifiers, event messages, CSI/Operator health, node/zone, known changes, current data protection state, and proposed next step. Exclude kubeconfig, credentials and secret values.

## Recovery and rollback

This runbook makes no changes, so rollback is not applicable. A separate approved remediation plan must define success criteria, data-consistency checks, recovery point, change authority and rollback feasibility before any state-changing command.

## References

- [Red Hat OpenShift 4.22 persistent storage](https://docs.redhat.com/fr/documentation/openshift_container_platform/4.22/html/storage/understanding-persistent-storage)
- [Kubernetes persistent volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
